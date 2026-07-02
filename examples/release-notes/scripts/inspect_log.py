"""Sanity-check a commit log file: exists, non-empty, no blank noise."""
import sys
from pathlib import Path

path = Path(sys.argv[1])
if not path.is_file():
    sys.exit(f"commit log not found: {path}")

lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()]
commits = [ln for ln in lines if ln]
if not commits:
    sys.exit(f"commit log is empty: {path}")

tagged = sum(1 for c in commits if ":" in c.split(" ", 1)[0] or c.split(":", 1)[0] in
             ("feat", "fix", "docs", "chore", "refactor", "perf", "test"))
print(f"{path}: {len(commits)} commits ({tagged} with a conventional prefix)")
