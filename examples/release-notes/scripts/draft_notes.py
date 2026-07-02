"""Group commit messages by conventional-commit prefix and draft markdown notes."""
import sys
from collections import defaultdict
from pathlib import Path

SECTIONS = {
    "feat": "New features",
    "fix": "Bug fixes",
    "perf": "Performance",
    "docs": "Documentation",
    "refactor": "Internal changes",
    "chore": "Internal changes",
    "test": "Internal changes",
}

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
groups = defaultdict(list)

for line in src.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line:
        continue
    prefix, _, rest = line.partition(":")
    prefix = prefix.split("(")[0].strip().lower()
    if rest and prefix in SECTIONS:
        groups[SECTIONS[prefix]].append(rest.strip())
    else:
        groups["Other"].append(line)

order = ["New features", "Bug fixes", "Performance", "Documentation", "Internal changes", "Other"]
out = ["# Release notes (draft)", ""]
for section in order:
    if section in groups:
        out.append(f"## {section}")
        out.extend(f"- {item}" for item in groups[section])
        out.append("")

dst.write_text("\n".join(out), encoding="utf-8")
print(f"drafted {dst} with {sum(len(v) for v in groups.values())} entries "
      f"across {len(groups)} sections")
