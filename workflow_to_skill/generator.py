"""Compile a validated workflow into a self-contained skill package.

Layout of the generated package::

    <out_dir>/<workflow-name>/
        SKILL.md                # frontmatter + step-by-step instructions
        workflow.json           # the spec, kept alongside for regeneration
        scripts/                # copied scripts + a standalone runner
            run_workflow.py
            ...
        <resources...>          # any declared data files

SKILL.md follows the common agent-skill convention: YAML frontmatter with
``name`` and ``description`` (what agents use to decide when to load the
skill), then a body the agent reads only after loading. Deterministic steps
become exact commands; prompt steps become instructions for the agent itself.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .model import Workflow

RUNNER_SOURCE = '''#!/usr/bin/env python
"""Standalone runner: executes this skill's deterministic steps in order.

Inputs are read from environment variables (falling back to the defaults
declared in workflow.json). Prompt steps are printed for the agent/human.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = re.compile(r"\\$\\{([A-Z][A-Z0-9_]*)\\}")


def main() -> None:
    wf = json.loads((ROOT / "workflow.json").read_text(encoding="utf-8"))
    values = {}
    for spec in wf.get("inputs", []):
        value = os.environ.get(spec["name"], spec.get("default"))
        if value is None:
            sys.exit(f"missing input {spec['name']}: set it as an environment variable")
        values[spec["name"]] = value

    def sub(text: str) -> str:
        return PLACEHOLDER.sub(lambda m: values[m.group(1)], text)

    for step in wf["steps"]:
        if step["kind"] == "prompt":
            print(f"[{step['id']}] agent step - see SKILL.md:")
            print(f"  >>> {step['instruction']}")
            continue
        if step["kind"] == "python":
            cmd = [sys.executable, str(ROOT / step["script"])]
            cmd += [sub(a) for a in step.get("args", [])]
            shell = False
            shown = " ".join(cmd)
        else:
            cmd = sub(step["run"])
            shell = True
            shown = cmd
        print(f"[{step['id']}] running: {shown}")
        result = subprocess.run(cmd, shell=shell, cwd=ROOT)
        if result.returncode != 0:
            sys.exit(f"step {step['id']} failed with exit code {result.returncode}")
    print("workflow complete")


if __name__ == "__main__":
    main()
'''


def render_skill_md(workflow: Workflow) -> str:
    lines = [
        "---",
        f"name: {workflow.name}",
        f"description: {workflow.description}",
        "---",
        "",
        f"# {workflow.name.replace('-', ' ').title()}",
        "",
        workflow.description,
        "",
    ]

    if workflow.inputs:
        lines += ["## Inputs", "", "| Name | Description | Default |", "| --- | --- | --- |"]
        for spec in workflow.inputs:
            default = f"`{spec.default}`" if spec.default is not None else "(required)"
            lines.append(f"| `{spec.name}` | {spec.description} | {default} |")
        lines += [
            "",
            "Set inputs as environment variables before running any command below.",
            "",
        ]

    lines += ["## Steps", ""]
    for i, step in enumerate(workflow.steps, 1):
        title = step.description or step.id
        lines.append(f"### {i}. {title}")
        lines.append("")
        if step.kind == "prompt":
            lines.append("Do this yourself (judgment required, nothing to execute):")
            lines.append("")
            lines.append(f"> {step.instruction}")
        elif step.kind == "python":
            args = " ".join(step.args)
            lines.append("Run:")
            lines.append("")
            lines.append("```bash")
            lines.append(f"python {step.script} {args}".rstrip())
            lines.append("```")
        else:
            lines.append("Run:")
            lines.append("")
            lines.append("```bash")
            lines.append(step.run)
            lines.append("```")
        lines.append("")

    lines += [
        "## One-shot execution",
        "",
        "All deterministic steps can be executed in order with:",
        "",
        "```bash",
        "python scripts/run_workflow.py",
        "```",
        "",
        "Prompt steps are printed for you to handle; everything else runs as-is.",
        "",
    ]
    return "\n".join(lines)


def build_skill(workflow: Workflow, out_dir: str | Path) -> Path:
    """Write the skill package and return its directory."""
    dest = Path(out_dir) / workflow.name
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "scripts").mkdir(parents=True)

    (dest / "SKILL.md").write_text(render_skill_md(workflow), encoding="utf-8")

    # Keep the spec alongside so the skill can be regenerated or re-run.
    spec_src = workflow.source_dir / "workflow.json"
    shutil.copy2(spec_src, dest / "workflow.json")

    # Copy the whole scripts/ directory (covers python steps and any helper
    # scripts referenced from shell commands).
    scripts_src = workflow.source_dir / "scripts"
    if scripts_src.is_dir():
        for item in scripts_src.iterdir():
            if item.is_file() and not item.name.startswith("."):
                shutil.copy2(item, dest / "scripts" / item.name)

    # Copy declared resources, preserving relative paths.
    for res in workflow.resources:
        src = workflow.source_dir / res
        target = dest / res
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)

    (dest / "scripts" / "run_workflow.py").write_text(RUNNER_SOURCE, encoding="utf-8")
    return dest
