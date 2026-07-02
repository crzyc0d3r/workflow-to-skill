"""Run a workflow locally.

This is the verification half of the pipeline: before a workflow is compiled
into a skill and handed to an agent, you run it here to prove the
deterministic steps actually work. Prompt steps are printed, not executed —
they are the parts that stay with the agent.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Dict, Optional

from .model import PLACEHOLDER, Workflow


class ExecutionError(RuntimeError):
    """Raised when input resolution or a step fails."""


def resolve_inputs(workflow: Workflow, overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Resolve declared inputs from overrides > environment > defaults."""
    overrides = overrides or {}
    values: Dict[str, str] = {}
    for spec in workflow.inputs:
        if spec.name in overrides:
            values[spec.name] = overrides[spec.name]
        elif spec.name in os.environ:
            values[spec.name] = os.environ[spec.name]
        elif spec.default is not None:
            values[spec.name] = spec.default
        else:
            raise ExecutionError(
                f"missing input {spec.name}: pass --set {spec.name}=VALUE "
                f"or export it as an environment variable"
            )
    return values


def substitute(text: str, values: Dict[str, str]) -> str:
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], text)


def run_workflow(
    workflow: Workflow,
    overrides: Optional[Dict[str, str]] = None,
    dry_run: bool = False,
) -> None:
    """Execute all steps in order, from the workflow's own directory."""
    values = resolve_inputs(workflow, overrides)
    total = len(workflow.steps)

    for i, step in enumerate(workflow.steps, 1):
        print(f"\n[{i}/{total}] {step.id} ({step.kind})")
        if step.description:
            print(f"    {step.description}")

        if step.kind == "prompt":
            print("    agent/human step - not executed locally:")
            print(f"    >>> {step.instruction}")
            continue

        if step.kind == "python":
            cmd = [sys.executable, str(workflow.source_dir / step.script)]
            cmd += [substitute(a, values) for a in step.args]
            shell = False
            shown = " ".join(cmd)
        else:  # shell
            cmd = substitute(step.run, values)
            shell = True
            shown = cmd

        if dry_run:
            print(f"    would run: {shown}")
            continue

        print(f"    running: {shown}")
        result = subprocess.run(cmd, shell=shell, cwd=workflow.source_dir)
        if result.returncode != 0:
            raise ExecutionError(
                f"step {step.id!r} failed with exit code {result.returncode}"
            )

    print(f"\nworkflow '{workflow.name}' finished.")
