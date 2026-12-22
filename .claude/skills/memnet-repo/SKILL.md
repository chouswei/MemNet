---
name: memnet-repo
description: Use when working in the MemNet repository: build and test commands, layout pointers, SysML source of truth and standing conventions. Read first, then add the task delta.
---

# MemNet repo context

Repo context lives in the repo (owner rule t275u). This file points; it does not copy. Authority: `AGENTS.md`.

## Build and test
- Install: `uv sync --all-extras` (or `pip install -e ".[dev,mcp]"`).
- Test: `uv run pytest -q`. `tests/conftest.py` runs everything in-process; no serve daemon needed.
- Lint: `ruff check` and `ruff format --check` over the paths in `.github/workflows/ci.yml` (that file is the authority).
- Delete any generated, untracked `uv.lock` before committing.

## Layout
- `LAYOUT.md`: layout authority.
- `parts/common/memnet/`: engine. `parts/memnet-mcp/`: MCP server.
- `tests/`: test suite. `docs/README.md`: docs catalogue. `ops/`: operations sidecars.
- `sysml-models/`: models (`sysml-models/models/requirements.sysml`, `sysml-models/models/verify.sysml`, `sysml-models/models/deploy.sysml`).

## SysML source of truth
The SysMLEdge desk `memnet` (https://sysmledge.inkmirage.xyz/, MCP `sysmledge`) is the model truth for this repo: `AGENTS.md` policy 6. Changes are staged and checked there (`stageDelta` dryRun, `validateModel`); a desk Save needs the owner's own yes. `sysml-models/` holds only the desk export (the 8 exported `models/*.sysml` plus the stamp `.desk-rev`): nobody hand-edits it. Every desk Save is followed by an export PR that replaces `sysml-models/` with the new export and updates `.desk-rev`; `tests/test_desk_export_stamp.py` checks byte identity. The repo lags the desk between a Save and its export PR merge: say so when citing either. The desk's `working_ssot=graph` label does not apply here. Implementation tracking: `.cursor/skills/sysml-ssot-to-code/`.

## Standing conventions
- Ids are opaque: never read meaning from an id's value, order or sequence; only uniqueness and never-reuse count. No range comparisons on ids (equality lookup is fine).
- Link and relation types are camelCase (e.g. `inFile`).
- Every change ends in a PR from a branch; only the owner merges. No push to master, no force-push.
- British English in new docs (`AGENTS.md` policy 4).
- Part-based folders; novel-writer stays dropped (`AGENTS.md` policies 1 and 2).

## Vendored skills
Routing: `.cursor/skills/SKILL-GRAPH.md`.
