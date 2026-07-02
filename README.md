# workflow-to-skill

Turn any step-based workflow into an agent's skill.

If you can break a process into steps — "check the input, run the script,
then use judgment to polish the result" — an agent can execute it. The catch
is packaging: agents don't consume flowcharts, they consume **skills**
(a folder with a `SKILL.md` whose frontmatter tells the agent *when* to load
it and whose body tells it *how* to do the job, plus any scripts and data the
job needs).

This tool closes that gap with a three-stage pipeline:

1. **Capture** — describe the workflow once, declaratively, in a
   `workflow.json`: named inputs (resolved from environment variables, never
   hard-coded), and an ordered list of steps. Steps are `shell` commands,
   `python` scripts, or `prompt` steps — the judgment calls that stay with
   the agent instead of being automated away.
2. **Verify** — `run` executes the deterministic steps locally (with
   `--dry-run` support), so you prove the workflow works *before* an agent
   ever touches it.
3. **Compile** — `build` emits a self-contained skill package: a rendered
   `SKILL.md`, the copied scripts and data files, and a standalone
   `run_workflow.py` so the whole workflow is one command for the agent.

Standard library only — no dependencies, no API keys. Related projects: the
skill format follows the convention popularized by
[Agent Skills](https://code.claude.com/docs/en/skills); if you want a visual,
hosted way to build and deploy workflows as agent tools, see the open-source
[Sim](https://github.com/simstudioai/sim). This repo is the minimal,
inspectable, local version of the same idea. It is a *converter/generator* —
for the complementary problem of loading and progressively disclosing
already-built skills at runtime, see a skill loader instead.

## Code map

| Path | What it does |
| --- | --- |
| `workflow_to_skill/model.py` | Workflow/Step/Input dataclasses, JSON loading, strict validation (kinds, kebab-case ids, undeclared `${PLACEHOLDER}` detection, missing scripts/resources). |
| `workflow_to_skill/executor.py` | Local runner: resolves inputs (overrides → env vars → defaults), substitutes placeholders, executes shell/python steps, prints prompt steps. |
| `workflow_to_skill/generator.py` | Compiles a validated workflow into a skill package: renders `SKILL.md`, copies scripts/resources, writes a standalone runner. |
| `workflow_to_skill/cli.py` | `init` / `validate` / `run` / `build` subcommands. |
| `examples/release-notes/` | Complete example: commit log → grouped release-notes draft → agent polishing pass. |

## Pipeline

```mermaid
flowchart LR
    A[workflow.json<br/>inputs + steps] --> B[validate]
    B --> C[run locally<br/>shell + python steps]
    C -->|works| D[build]
    D --> E[skill package<br/>SKILL.md + scripts/ + data]
    E --> F[agent runtime<br/>loads by description,<br/>follows steps,<br/>handles prompt steps]
    C -->|fails| A
```

## Run it

```bash
# no dependencies to install (standard library only)

# 1. validate and dry-run the example workflow
python -m workflow_to_skill validate examples/release-notes/workflow.json
python -m workflow_to_skill run examples/release-notes/workflow.json --dry-run

# 2. actually run it (writes examples/release-notes/release_notes.md)
python -m workflow_to_skill run examples/release-notes/workflow.json

# 3. compile it into a skill package under skills/release-notes/
python -m workflow_to_skill build examples/release-notes/workflow.json -o skills

# 4. start your own workflow from a scaffold
python -m workflow_to_skill init my-workflow
```

Inputs can be overridden per run without editing the spec:

```bash
python -m workflow_to_skill run examples/release-notes/workflow.json \
  --set COMMITS_FILE=input/commits.txt --set NOTES_FILE=out.md
```

The generated `skills/<name>/` directory is drop-in installable wherever your
agent looks for skills; `SKILL.md` carries the machine-readable frontmatter,
exact commands for the deterministic steps, and explicit instructions for the
judgment steps.
