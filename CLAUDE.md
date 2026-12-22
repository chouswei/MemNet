# CLAUDE.md

Follow **AGENTS.md** in this repository for skill routing, layout policy, and where to look.

Doctrine entry points: `README.md` (Net of Memory, **GQL** agent wire, shaped pin map, in-process first) → `docs/grammar/gql-wire-profile.md` → `sysml-models/`. Do not restore novel-writer. Do not teach Layer / Tier A.

The SysMLEdge desk memnet is the model truth; `sysml-models/` is a desk export only (never hand-edit; each desk Save is followed by an export PR that updates `.desk-rev`; the repo lags until it merges).

## Repo skills

Start with the repo skill `.claude/skills/memnet-repo/SKILL.md` (Cursor: `.cursor/rules/memnet-repo.mdc`); it holds build/test, layout, SysML source of truth and standing conventions. Vendored skills: `.cursor/skills/SKILL-GRAPH.md`.
