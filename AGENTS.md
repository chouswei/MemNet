# AGENTS.md — MemNet

LLM hub for this system repo. Prefer in-repo skills and docs over ad-hoc invention. Layout authority: `LAYOUT.md` + `C:\Projects\SYSTEM-REPO-LAYOUT.md`.

## Mission

**MemNet** (Net of Memory) is **mission working memory** — a session graph (GQL **node**/vertex, **edge**/relationship, **property**) **between** LLM call pipelines and data search, not the corpus and not GraphRAG. Agents read a bounded **live pin map** when a turn needs memory (real cue, not every turn) and write in the same **GQL (openCypher-shaped)** family — redefined **Write = display** via shaped subgraph emit ([`docs/grammar/gql-wire-profile.md`](docs/grammar/gql-wire-profile.md)). In-session recall is **serial**: kind/keyword cue, then `pin_map` neighbourhood. Primary read: MCP `pin_map` / CLI `query pin-map`. Aims (MN-REQ-00): save wall-clock time and tokens while keeping factual accuracy. Aids **system**, **programme**, **software**, **firmware**, **hardware**, and **documentation**. Transport: **in-process first** (single-agent; TCP fallback). **Multitask** requires TCP serve or streamable-http MCP — see Multitask policy below. This repo is **engine + generic memnet-mcp** only — novel-writer dropped. Repo product **0.22.8** (Hatch SSOT; published as `memnet-llm==0.22.8`). Release history: [`CHANGELOG.md`](CHANGELOG.md). **1.0** = 0.5–0.8 claimed (unclaimed). See `README.md`, [`docs/SHAPE.md`](docs/SHAPE.md), and `docs/grammar/`.

## Where to look

Catalog and load order: [`docs/README.md`](docs/README.md) (identity / `grammar/` / `cabinet/` / `extras/` / `operations/` / `application-notes/`).

| Need | Path |
|------|------|
| Doctrine / quick start | `README.md` |
| Product shape / version map | `docs/SHAPE.md`, `docs/ROADMAP.md` |
| GQL wire / 0.5 math | `docs/grammar/` |
| Durable cabinet (retired) | `docs/cabinet/` |
| Numbered extras / ACL design | `docs/extras/` |
| Multitask ops | `docs/operations/multi-agent-sessions.md` |
| Applications | `docs/application-notes/` (`system/`, `domains/`, `examples/`) |
| SysML models + MN-REQ-12 | `sysml-models/` |
| Engine / MCP | `parts/common/memnet/`, `parts/memnet-mcp/` |
| Identity / packaging / layout | `project.toml`, `pyproject.toml`, `LAYOUT.md` |
| Session stub / novel drop / vendor pins | `AGENT-CONTEXT.md`, `DROP-NOVEL-WRITER.md`, `refs/README.md` |

## Repo skills

Repo-held context for Claude Code and Cursor: `.claude/skills/memnet-repo/SKILL.md` and `.cursor/rules/memnet-repo.mdc` (build/test, layout, SysML SSOT, conventions).

## Skill routing

**Repo skills** (`.cursor/skills/`): this checkout **vendors** the MemNet stack. **Core:** `memnet-use` + `mcp-memnet` + `memnet-format` + `memnet-nested-sessions` + `memnet-multitask`. **Build:** `memnet-reference`. SysML / codebase are specialists. Routing: [`.cursor/skills/SKILL-GRAPH.md`](.cursor/skills/SKILL-GRAPH.md). Optional human-machine pack: [cursor-user-skills](https://github.com/chouswei/cursor-user-skills) — this folder wins here.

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
| MN-REQ-12 SysML + verify | `sysml-models/models/requirements.sysml`, `sysml-models/models/verify.sysml`, `sysml-models/outputs/multitask-case-study.md` |

## Policy

1. **Part-based folders** — do not recreate top-level `src/` or `applications/`.
2. **Novel-writer is dropped** — do not restore `parts/novel-writer/` or novel MCP extras; see `DROP-NOVEL-WRITER.md`.
3. Keep `AGENT-CONTEXT.md` thin; durable state lives in MemNet sessions when used.
4. British English in new docs written for this repo.
5. **Multitask + MemNet** — when Multitask Mode is on or Task sub-agents run: **MUST** follow `docs/operations/multi-agent-sessions.md`. One shared session id per mission; chat is never SSOT. **MUST** use TCP serve or streamable-http MCP (not default in-process). Parent owns `TSK_*` / `USR_*` settle and ends turn after delegate; workers cue then `pin_map` first and mutate only under assigned scope. **MUST NOT** poll workers, redo worker investigation from chat, Snap-on-session, or assume full ACL modes / `session_token` (CapsPolicy when ACL enabled; Path-B ingest **is** shipped; neighbourhood reserves were removed in 1.0, #375).
6. **Model host** — prefix is the host. This engine checkout and **`modelbasedPrj-*`** are **repo-based** (`sysml-models/` is model SSOT). **MUST NOT** use SysMLEdge as model SSOT on `modelbasedPrj-*`. This checkout also has a desk as working copy: SysMLEdge desk `memnet` (https://sysmledge.inkmirage.xyz/, MCP `sysmledge`) is the working copy of the model: changes are staged and checked there (`stageDelta` dryRun, `validateModel`), and a desk Save needs the owner's own yes. Repo and desk are kept level: after a desk Save an export PR updates `sysml-models/models/` only (never `config.yaml`, `archive.sysml`, `outputs/` or `README.md`); a repo model change merged first is restaged on the desk with `stageDelta` `replaceFile` + `expectedFileSha`. Between a desk Save and its export PR merge the repo lags the desk, so say so when citing either. The desk's own `working_ssot=graph` label does not apply to this repo. **`SysMLEdgePrj-*`** and bound: the working model SSOT is hosted by SysMLEdge; MemNet stays shared working memory. Two `pin_map` tools MUST NOT substitute. Detail: `docs/application-notes/system/llm-system-dev-multitask.md`.

## Cursor Cloud specific instructions

Pure Python package (`memnet-llm`, Python >= 3.11). No external services, database, or Docker — the graph is in-memory. Standard lint/test/build commands are the authoritative recipe in `.github/workflows/ci.yml`; run/quick-start flow is in `README.md`.

- **Virtualenv**: the startup update script installs everything (editable, with `dev,mcp` extras) into `.venv` at the repo root. **Activate it first** each session: `source .venv/bin/activate`. The `memnet` and `memnet-mcp` console scripts and `pytest`/`ruff` only exist inside `.venv`. System Python is externally managed, so do not `pip install` into it.
- **Tests / lint**: `pytest` (runs fully in-process; `tests/conftest.py` sets `MEMNET_TEST_INLINE=1`, no serve daemon needed). `ruff check` + `ruff format --check` over `parts/common/memnet parts/memnet-mcp/software tests`. Neo4j is not a backend; `MEMNET_NEO4J_*` is ignored; the engine starts.
- **CLI path**: every `memnet` subcommand except `serve` needs a running serve process. Start it with `memnet serve` (TCP `127.0.0.1:18765`). Non-obvious: serve proxies argv, not your shell env — pass the minted `--session mn_...` explicitly (do not rely on `MEMNET_SESSION`).
- **MCP path**: single-agent `memnet-mcp` (stdio) is in-process and needs no serve. `session_open` requires a map. Product write is **`mutate`**. leftover `add` remains a leftover façade (`update` was removed, #369). MCP args are `wire_lines`/`map_lines` and `session` (the id), not `session_id`.
- **Tip access portal**: ops sidecar `ops/tip_access_portal` (`memnet-tip-portal`), not the Hatch wheel. Keyed tip MCP only (`https://memnet.139-59-255-181.nip.io/mcp`). Env placeholders in `ops/tip_access_portal/.env.example`. nginx `auth_request` teach: `docs/operations/tip-memnet-access-portal.md`. tip≠face.
- **SysML:** this checkout is **repo-based** (git `sysml-models/` is SSOT; the SysMLEdge desk `memnet` is its working copy, see rule 6). MemNet keeps no SysML reader (#377): a SysML tool maps its model to nodes and edges itself, opens a session with its own map and writes with `mutate`. `ingest sysml` / `ingest_sysml` and `snap model` / `snap_model` are gone, and no SysML map ships (use your own, not the game map, or `mutate` fails `unknown_tag`). Goldfish: relatives of **one** interior; look loop re-anchors `session=` (one \(S\) per generate). A big load tree (~10k pins) is a catalog session plus interiors of about 2\(M\) (\(M=50\)), one `pin_map` per generate; never one session of the whole tree (`dumpModelIntoOneSession=false`). A pin is a node. Cue a returned `qname=` / `requirementId=` (e.g. `REQ_MN_REQ_00`). leftover `anchor=` is leftover. **`modelbasedPrj-*`:** git `sysml-models/` is model SSOT; **MUST NOT** use SysMLEdge as model SSOT. **`SysMLEdgePrj-*`** and bound: MemNet stays campaign working memory; bound desk hosts the model graph (`docs/application-notes/system/llm-system-dev-multitask.md`).
