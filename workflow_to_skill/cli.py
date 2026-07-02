"""Command-line interface: init, validate, run, build."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .executor import ExecutionError, run_workflow
from .generator import build_skill
from .model import NAME_RE, WorkflowError, load_workflow

TEMPLATE_WORKFLOW = {
    "name": "REPLACED",
    "description": (
        "Describe what this workflow produces and when an agent should use it."
    ),
    "inputs": [
        {
            "name": "INPUT_FILE",
            "description": "Example input; replace or remove.",
            "default": "input/example.txt",
        }
    ],
    "resources": ["input/example.txt"],
    "steps": [
        {
            "id": "process",
            "kind": "python",
            "description": "Replace with your first deterministic step.",
            "script": "scripts/process.py",
            "args": ["${INPUT_FILE}"],
        },
        {
            "id": "review",
            "kind": "prompt",
            "description": "The judgment step that stays with the agent.",
            "instruction": "Review the output of the previous step and summarize it.",
        },
    ],
}

TEMPLATE_SCRIPT = '''"""Template step: replace with real logic."""
import sys
from pathlib import Path

path = Path(sys.argv[1])
print(f"processing {path} ({len(path.read_text().splitlines())} lines)")
'''


def cmd_init(args: argparse.Namespace) -> int:
    name = args.name
    if not NAME_RE.match(name):
        print(f"error: workflow name must be kebab-case (got {name!r})", file=sys.stderr)
        return 2
    root = Path(args.out) / name
    if root.exists():
        print(f"error: {root} already exists", file=sys.stderr)
        return 2
    (root / "scripts").mkdir(parents=True)
    (root / "input").mkdir()

    spec = dict(TEMPLATE_WORKFLOW, name=name)
    (root / "workflow.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    (root / "scripts" / "process.py").write_text(TEMPLATE_SCRIPT, encoding="utf-8")
    (root / "input" / "example.txt").write_text("hello\nworld\n", encoding="utf-8")
    print(f"scaffolded {root}")
    print(f"next: edit {root / 'workflow.json'}, then")
    print(f"  python -m workflow_to_skill run {root / 'workflow.json'}")
    print(f"  python -m workflow_to_skill build {root / 'workflow.json'} -o skills")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    wf = load_workflow(args.workflow)
    kinds = ", ".join(f"{s.id}({s.kind})" for s in wf.steps)
    print(f"OK: '{wf.name}' with {len(wf.steps)} steps: {kinds}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    wf = load_workflow(args.workflow)
    overrides = {}
    for item in args.set or []:
        if "=" not in item:
            print(f"error: --set expects NAME=VALUE (got {item!r})", file=sys.stderr)
            return 2
        key, _, value = item.partition("=")
        overrides[key] = value
    run_workflow(wf, overrides=overrides, dry_run=args.dry_run)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    wf = load_workflow(args.workflow)
    dest = build_skill(wf, args.out)
    print(f"skill package written to {dest}")
    print(f"  {dest / 'SKILL.md'}")
    print("Drop the directory into your agent's skills folder to install it.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="workflow_to_skill",
        description="Capture a workflow as JSON, verify it locally, compile it into an agent skill.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="scaffold a new workflow directory")
    p_init.add_argument("name", help="kebab-case workflow name")
    p_init.add_argument("-o", "--out", default=".", help="parent directory (default: .)")
    p_init.set_defaults(func=cmd_init)

    p_val = sub.add_parser("validate", help="check a workflow.json without running it")
    p_val.add_argument("workflow", help="path to workflow.json")
    p_val.set_defaults(func=cmd_validate)

    p_run = sub.add_parser("run", help="execute the workflow locally to verify it")
    p_run.add_argument("workflow", help="path to workflow.json")
    p_run.add_argument("--set", action="append", metavar="NAME=VALUE", help="override an input")
    p_run.add_argument("--dry-run", action="store_true", help="print commands without executing")
    p_run.set_defaults(func=cmd_run)

    p_build = sub.add_parser("build", help="compile the workflow into a skill package")
    p_build.add_argument("workflow", help="path to workflow.json")
    p_build.add_argument("-o", "--out", default="skills", help="output directory (default: skills)")
    p_build.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (WorkflowError, ExecutionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
