# AGENTS.md — MemNet

LLM hub for this system repo. Prefer in-repo skills and docs over ad-hoc invention. Layout authority: `LAYOUT.md`. Docs catalogue and load order: [`docs/README.md`](docs/README.md). Release history and version: [`CHANGELOG.md`](CHANGELOG.md).

## Mission

**MemNet** (Net of Memory) is **mission working memory** — a session graph (GQL **node**/vertex, **edge**/relationship, **property**) **between** LLM call pipelines and data search, not the corpus and not GraphRAG. Agents read a bounded **live pin map** when a turn needs memory (real cue, not every turn) and write in the same **GQL (openCypher-shaped)** family — redefined **Write = display** via shaped subgraph emit ([`docs/grammar/gql-wire-profile.md`](docs/grammar/gql-wire-profile.md)). In-session recall is **serial**: kind/keyword cue, then `pin_map` neighbourhood. Primary read: MCP `pin_map` / CLI `query pin-map`. Aims (MN-REQ-00): save wall-clock time and tokens while keeping factual accuracy. Transport: **in-process first** (single-agent; TCP fallback). **Multitask** requires TCP serve or streamable-http MCP (policy 5). This repo is **engine + generic memnet-mcp** only — novel-writer dropped. **1.0** = 0.5–0.8 claimed (unclaimed). See `README.md`, [`docs/SHAPE.md`](docs/SHAPE.md), `docs/grammar/`.

## Repo skills

Repo context for Claude Code and Cursor (build/test, layout, SysML SSOT, conventions): `.claude/skills/memnet-repo/SKILL.md`, `.cursor/rules/memnet-repo.mdc`.

Vendored MemNet skills live in `.cursor/skills/`; routing: [`.cursor/skills/SKILL-GRAPH.md`](.cursor/skills/SKILL-GRAPH.md). This folder wins over the optional [cursor-user-skills](https://github.com/chouswei/cursor-user-skills) pack.

| Intent | Path |
|--------|------|
| **Use MemNet** (goldfish) | `.cursor/skills/memnet-use/` |
| MCP tools, session, export | `.cursor/skills/mcp-memnet/` |
| GQL / shaped pin_map wire | `.cursor/skills/memnet-format/` |
| Nested sessions / look loop | `.cursor/skills/memnet-nested-sessions/` |
| Multitask Mode + MemNet | `.cursor/skills/memnet-multitask/`, `docs/operations/multi-agent-sessions.md`, `.cursor/rules/memnet-multitask.mdc` |
| Code MOD/SYM | `.cursor/skills/memnet-codebase-snap/` |
| SysML design memory | `.cursor/skills/sysml-modeling-workflow/` (checklist / cache / documentation / gql) |
| SSOT → code (implementation tracker) | `.cursor/skills/sysml-ssot-to-code/` |
| Develop MemNet engine / MCP / grammar | `.cursor/skills/memnet-reference/` |
| MN-REQ-12 SysML + verify | `sysml-models/models/requirements.sysml`, `sysml-models/models/verify.sysml`, `docs/case-studies/multitask-case-study.md` |

## Policy

1. **Part-based folders** — do not recreate top-level `src/` or `applications/`.
2. **Novel-writer is dropped** — do not restore `parts/novel-writer/` or novel MCP extras; see `DROP-NOVEL-WRITER.md`.
3. Keep `AGENT-CONTEXT.md` thin; durable state lives in MemNet sessions when used.
4. British English in new docs written for this repo.
5. **Multitask + MemNet** — when Multitask Mode is on or Task sub-agents run: **MUST** follow `docs/operations/multi-agent-sessions.md`. One shared session id per mission; chat is never SSOT. **MUST** use TCP serve or streamable-http MCP (not default in-process). Parent owns `TSK_*` / `USR_*` settle and ends turn after delegate; workers cue then `pin_map` first and mutate only under assigned scope. **MUST NOT** poll workers, redo worker investigation from chat, Snap-on-session, or assume full ACL modes / `session_token` (CapsPolicy applies only when ACL is enabled).
6. **Model host** — prefix is the host. **`modelbasedPrj-*`** is **repo-based** (`sysml-models/` is model SSOT; **MUST NOT** use SysMLEdge as model SSOT there). This engine checkout is **desk-based**: the SysMLEdge desk `memnet` (https://sysmledge.inkmirage.xyz/, MCP `sysmledge`) is the model truth. Changes are staged and checked there (`stageDelta` dryRun, `validateModel`); a desk Save needs the owner's own yes. `sysml-models/` here is a **desk export only** (the exported `models/*.sysml` plus the stamp `.desk-rev`): never hand-edit it. Every desk Save is followed by an export PR that replaces `sysml-models/` with the new export and updates `.desk-rev`; `tests/test_desk_export_stamp.py` checks byte identity offline. Between a Save and its export PR merge the repo lags the desk, so say so when citing either. Case studies live in `docs/case-studies/`. The desk's own `working_ssot=graph` label does not apply to this repo. **`SysMLEdgePrj-*`** and bound: the working model SSOT is hosted by SysMLEdge; MemNet stays shared working memory. Two `pin_map` tools MUST NOT substitute. Detail: `docs/application-notes/system/llm-system-dev-multitask.md`.

## Cursor Cloud specific instructions

Standard lint/test/build commands: `.github/workflows/ci.yml`; quick start: `README.md`.

- **Virtualenv**: activate `.venv` first each session (`source .venv/bin/activate`); `memnet`, `memnet-mcp`, `pytest` and `ruff` exist only there. System Python is externally managed: do not `pip install` into it.
- **CLI path**: every `memnet` subcommand except `serve` needs a running serve process (`memnet serve`). Serve proxies argv, not your shell env: pass the minted `--session mn_...` explicitly (do not rely on `MEMNET_SESSION`).
- **MCP path**: single-agent `memnet-mcp` (stdio) is in-process and needs no serve. Product write is **`mutate`**.
- **Tip access portal**: ops sidecar `ops/tip_access_portal` (`memnet-tip-portal`), not the Hatch wheel. Keyed tip MCP only. nginx `auth_request` teach: `docs/operations/tip-memnet-access-portal.md`. tip≠face.
- **SysML:** MemNet keeps no SysML reader (#377); a SysML tool opens a session with its own map (the game map fails `unknown_tag`) and writes with `mutate`. Cue a returned `qname=` / `requirementId=`. Big load trees: nested sessions, never one session of the whole tree (`.cursor/skills/memnet-nested-sessions/`). **`SysMLEdgePrj-*`** and bound: MemNet stays campaign working memory; the bound desk hosts the model graph.
