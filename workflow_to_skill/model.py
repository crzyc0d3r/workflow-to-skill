"""Workflow spec: dataclasses, JSON loading, and validation.

A workflow is a named, ordered list of steps plus declared inputs. Steps come
in three kinds:

- ``shell``  : a command line to execute (``run``)
- ``python`` : a script file to execute with the current interpreter
               (``script`` + optional ``args``)
- ``prompt`` : an instruction meant for the agent (or a human) — the part of
               the workflow that needs judgment rather than execution

Inputs are referenced anywhere in commands/args as ``${NAME}`` placeholders
and are resolved from CLI overrides, environment variables, or declared
defaults — never hard-coded secrets.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

PLACEHOLDER = re.compile(r"\$\{([A-Z][A-Z0-9_]*)\}")
NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")
STEP_KINDS = {"shell", "python", "prompt"}


class WorkflowError(ValueError):
    """Raised when a workflow spec is malformed."""


@dataclass
class InputSpec:
    name: str
    description: str = ""
    default: Optional[str] = None


@dataclass
class Step:
    id: str
    kind: str
    description: str = ""
    run: Optional[str] = None          # shell steps
    script: Optional[str] = None       # python steps
    args: List[str] = field(default_factory=list)
    instruction: Optional[str] = None  # prompt steps

    def placeholder_names(self) -> List[str]:
        text = " ".join(filter(None, [self.run, self.script, *self.args]))
        return PLACEHOLDER.findall(text)


@dataclass
class Workflow:
    name: str
    description: str
    inputs: List[InputSpec]
    steps: List[Step]
    resources: List[str]
    source_dir: Path  # directory containing workflow.json; scripts/resources are relative to it


def load_workflow(path: str | Path) -> Workflow:
    """Load and validate a workflow.json file."""
    path = Path(path)
    if not path.is_file():
        raise WorkflowError(f"workflow file not found: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise WorkflowError(f"{path} is not valid JSON: {exc}") from exc

    name = raw.get("name", "")
    if not NAME_RE.match(name or ""):
        raise WorkflowError(f"'name' must be kebab-case (got {name!r})")
    description = (raw.get("description") or "").strip()
    if not description:
        raise WorkflowError("'description' is required (agents pick skills by it)")

    inputs = [
        InputSpec(
            name=spec.get("name", ""),
            description=spec.get("description", ""),
            default=spec.get("default"),
        )
        for spec in raw.get("inputs", [])
    ]
    for spec in inputs:
        if not re.match(r"^[A-Z][A-Z0-9_]*$", spec.name):
            raise WorkflowError(
                f"input name {spec.name!r} must be UPPER_SNAKE_CASE "
                "(it doubles as an environment variable)"
            )

    steps_raw = raw.get("steps", [])
    if not steps_raw:
        raise WorkflowError("'steps' must contain at least one step")

    steps: List[Step] = []
    seen_ids = set()
    for i, s in enumerate(steps_raw):
        step = Step(
            id=s.get("id", ""),
            kind=s.get("kind", ""),
            description=s.get("description", ""),
            run=s.get("run"),
            script=s.get("script"),
            args=list(s.get("args", [])),
            instruction=s.get("instruction"),
        )
        where = f"steps[{i}]"
        if not NAME_RE.match(step.id or ""):
            raise WorkflowError(f"{where}: 'id' must be kebab-case (got {step.id!r})")
        if step.id in seen_ids:
            raise WorkflowError(f"{where}: duplicate step id {step.id!r}")
        seen_ids.add(step.id)
        if step.kind not in STEP_KINDS:
            raise WorkflowError(f"{where}: 'kind' must be one of {sorted(STEP_KINDS)}")
        if step.kind == "shell" and not step.run:
            raise WorkflowError(f"{where}: shell steps require 'run'")
        if step.kind == "python":
            if not step.script:
                raise WorkflowError(f"{where}: python steps require 'script'")
            script_path = path.parent / step.script
            if not script_path.is_file():
                raise WorkflowError(f"{where}: script not found: {script_path}")
        if step.kind == "prompt" and not step.instruction:
            raise WorkflowError(f"{where}: prompt steps require 'instruction'")
        steps.append(step)

    declared = {spec.name for spec in inputs}
    for step in steps:
        for ph in step.placeholder_names():
            if ph not in declared:
                raise WorkflowError(
                    f"step {step.id!r} references ${{{ph}}} but it is not a declared input"
                )

    resources = list(raw.get("resources", []))
    for res in resources:
        if not (path.parent / res).exists():
            raise WorkflowError(f"resource not found: {path.parent / res}")

    return Workflow(
        name=name,
        description=description,
        inputs=inputs,
        steps=steps,
        resources=resources,
        source_dir=path.parent.resolve(),
    )
