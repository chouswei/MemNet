# Changelog

All notable changes to MemNet will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project uses Semantic Versioning as **interpreted for MemNet**: package `a.b.c` means claim / usage-method revision / same-method cut. Law and SSOT: [`docs/ROADMAP.md`](docs/ROADMAP.md). That is not a silent switch to npm-strict major=breaking for 0.x extras.

## [Unreleased]

- **Changed (breaking for large reads):** `query pin-map` (MCP `pin_map`, also through the product gateway) accepts `max_rows` only in 1..500, the `gql-read` LIMIT bound. Above 500 it is refused `limit_out_of_range`, never clamped; 0 or less stays refused, now also for path reads; omitted stays 50. Use `--paged` for more rows. `export pin-map` and `query walk` are unchanged (MN-REQ-04.16, MN-VER-04-S11).
- **Tests:** the load-report peek test checks that reporting without a session creates, changes or purges none, and accepts the process memory reading changing between reports (MN-REQ-06.23, MN-VER-06-S27). Tests only; no code, wire or version change.
- **Fixed:** the product gateway reads the forwarded arguments with the same command parser the backend serve uses, so the session it checks for ownership is the session the backend acts on, in every accepted argument form (`--session value`, `--session=value`, a repeated option, `session close` with options before its id, and a repeated `--from` on `session copy`). The cross-session walk repeats the `--caller`, `--depth`, `--relation`, `--dir` and `--as-of` values the backend parsed Command routing and the list of commands the gateway forwards also use the parsed command path, and the cross-session walk verifies the rewritten source read (MN-REQ-17.6, MN-REQ-15.1, MN-REQ-06.12, MN-REQ-01.11).
- **Added:** each op log entry records `kind`, `writer`, `agent`, `reason`, `changed` (ids created, updated, deleted) and, for an account writer, `key`; revision 0 records the same in `base.json`. Write commands take `--reason`, `--writer`, `--key` and `--agent`; MCP `mutate` and `add` take `reason`. Older entries read as `unknown`. Snapshot format stays 2 (MN-REQ-21.3).
- **Added:** the product gateway sets the writer itself and drops a client's `--writer` / `--key` (only for products pinned to 0.25.0 or later does it send its own). A product with `"accounts": true` may name its end account in the body field `account` (MN-REQ-21.3).
- **Added:** `query history` (MCP `history`) lists who changed what, with filters and paging (MN-REQ-21.4).
- **Added:** `--expect-rev N` on write commands (MCP `expect_rev`) commits only if the session is still at revision N, else `rev_conflict` (MN-REQ-21.10).
- **Added:** `query changes` (MCP `changes`) returns the net difference in nodes and edges between two revisions (MN-REQ-21.11).
- **Added:** `--as-of N` on `read list` (MCP `read_list` `as_of`) (MN-REQ-21.16).
- **Added:** a session may declare stable ids (`session open` / `session declare --stable-ids`, MCP `stable_ids`): callers supply every id, renames and merges are refused, and a deleted id comes back only by explicit `--revive ID` (MCP `revive`) with the same kind or ends. `DETACH DELETE` there also removes the node's edges. Other sessions behave as before (MN-REQ-21.12, 02.8, 14.6).
- **Added:** unique keys, `--unique KIND.prop` (MCP `unique`), refused `unique_violation` (MN-REQ-21.13). New MCP tool `session_declare`. Declarations are one-way, need `MEMNET_PERSIST=full`, and travel in the snapshot header as `#@DECL:` / `#@RETIRED:`; snapshot format stays 2.
- **Added:** records, history that outlives a session. `session open` / `load` / `declare --record ID` (MCP `record`, `takeover`) and `query history --record ID`. Closing, expiry and eviction detach the session and keep the record under `<MEMNET_STATE_DIR>/records/`; one session holds a record at a time (`record_busy`). Needs `MEMNET_PERSIST=full` (MN-REQ-21.1).
- **Added:** `--permanent` (MCP `permanent`, needs a record): the session never expires or is evicted; `session declare --no-permanent` restores the ordinary TTL (MN-REQ-21.2).
- **Added:** the product gateway owns records per product (`<state_path>.records.json`, `--record-owner`, `gateway_forbidden_record`) (MN-REQ-21.1).
- **Added:** operator-only `memnet admin record-delete --record ID [--detach] [--dry-run]`; the id stays refused `record_deleted`. Copies made earlier still hold the data.
- **Added:** `admin checkpoint` lists records and writes each attached record's `head.snap`; record session rows carry `record_rev`; `checkpoint-verify` replays every record log. Back up `records/`. Rollback limit: an older release cannot see records; see `docs/operations/safe-upgrade.md`.

## [0.24.0] - 2027-01-01

- **Changed (defaults):** `MEMNET_PERSIST` is now `full` on `memnet serve` and every committed write is acknowledged only once it is on disk (MN-REQ-20.1, MN-REQ-06.20); `MEMNET_SAVE_ON_EXPIRE` is now on (MN-REQ-01.3), so at the session cap the least recently used session is saved and evicted instead of the open being refused; `MEMNET_MAX_ROWS_RAISED` is now 10000 (MN-REQ-20.6). Set `MEMNET_PERSIST=off` or `MEMNET_SAVE_ON_EXPIRE=0` for the old behaviour.
- **Added:** per-session revisions and an op log under `<MEMNET_STATE_DIR>/oplog/`; write replies carry `@STAT: rev|<n>` (MN-REQ-20.4). Refused writes and dry runs change neither. Snapshot format stays 2.
- **Added:** `--as-of <rev>` on `query pin-map`, `query walk` and `query gql-read` (MCP `as_of`) reads a session as it stood at that revision without changing it, with the cross-session links it held then (MN-REQ-20.3, 20.14). `rev_unavailable` when the revision cannot be read.
- **Changed:** paging cursors are version 2 and name their revision, so paging continues through writes, restart and restore (MN-REQ-20.5). Version 1 cursors are still accepted while the session is unchanged.
- **Added:** `admin checkpoint-verify` also checks op logs against the snapshots (`@STAT: checkpoint_verify_oplog`); back up `oplog/` with `checkpoint/` (MN-REQ-20.15). Snapshots written by this build stay readable without an op log (MN-REQ-20.16).

- **Docs:** brand prose now says SysteMirage instead of InkMirage in the case studies, the operations notes and the two tests that check them. Host names, identifiers, data values and past changelog entries are unchanged, as are the MemNet and `memnet-llm` names. No code, wire or version change.
- **Changed:** project URLs in `pyproject.toml` and the issue, pull request and clone links in the README and `docs/` now point at `github.com/sysci-labs/MemNet`, where the repository moved.
- **Fixed:** two or more `MATCH ... SET` lines of one `mutate` batch on the same stored node no longer lose the earlier write (#471, MN-REQ-03.5, MN-VER-03-S05). A later line now applies to the node as the earlier lines left it, so the last `SET` of a property wins; this also covers `MERGE`, rename and same-thing absorb lines on that node. Lines still match the store as it was before the batch.

## [0.23.1] - 2026-12-24

- **Fixed:** `pin_map` edge lines now show the edge's stored properties (#475, MN-REQ-08.10, MN-VER-08-S01). The key=value pairs and the bare note in an edge's `attrs` show as one `note` property holding them as stored, for example `-[:equivalent {note: 'citation=sha256:9f2c;state=checked'}]->`, beside any port keys and `carries`. An edge with empty attrs shows as before; the edge id is still never shown. The line is accepted by `mutate` as written and stores the same attrs. All `pin_map` paths (plain, export, walk, cross-session sections, `follow`, MCP, gateway) share `record_to_gql_line`. The model text is in export PR #477.
- **Docs:** `docs/LLM-GUIDE.md` #443 section: the example that changed a PROXY edge's state used end-node ids with no `WHERE`, which `mutate` refuses (MN-VER-14-D02, WhereSetRefusalFix). It now shows the `WHERE` form (`MATCH ()-[r:equivalent]->() WHERE r.state = 'checked' SET r.state = 'disputed'`) and the edge-id form (id from `read list --tag EDG`). New `tests/test_llm_guide_proxy_snippets.py` runs the guide's snippets (#474).

## [0.23.0] - 2026-12-22

- **Model:** export desk memnet Save at rev `7042c74b` (MN-REQ-15.1 CrossSessionWalk, opt-in pin_map cross-session walk, #442; verify MN-VER-15-S05). Model only; no code, wire or version change.
- **Added:** an opt-in cross-session walk for `pin_map` (#442, MN-REQ-15.1). `--cross-hops N` (MCP `cross_hops`, 0 to 3) reads the neighbourhood as before, then follows the cross-session links in it: `PROXY` nodes, and catalog locators (a node with a `session` field and a `qname` or `requirementId` field, #168), up to N session hops, with the same `--depth`, `--relation` and `--dir`. Each followed link adds a `## CrossSession hop=H kind=K session=S target=T` section with its rows (no LAW rows). Links that were not followed are listed `@FRONTIER: kind|session|target|reason` (`hop_bound`, `no_target` for a bare `session=` row, `not_reachable`, `dangling`, `cue_conflict`, `fanout` past 16 links, `rows`, `bytes` past 256 KiB), so the caller knows when the result is incomplete. The reply ends `@STAT: cross_session|followed=N|frontier=M|hops=H|rows=R` and the whole reply stays within `--max-rows`. A serve reached directly follows into sessions of its own process that the caller's ACL allows (an ACL-protected target is `not_reachable` and is not touched). Through the product gateway, the gateway makes every hop itself, by its owners map, with a new hop read `query pin-map --cross-seed KIND=VALUE`: the source serve is asked with `--cross-hops 0`, and a session of another product is never followed or confirmed. Not paged and not with path mode (`bad_cursor`, `cross_session_mode`); out-of-range hops are `limit_out_of_range`. Without the flag the reply is unchanged.
- **Model:** export desk memnet Save at rev `f01ba12b` (LAW tag removed, MN-REQ-16.1-16.5; allocate-map citations now `docs/case-studies/`); the temporary `seed.py` allowance in the two sysml path tests is removed.
- **Breaking: the built-in LAW tag is removed** (MN-REQ-16.1-16.5, MN-VER-16-S01..S03; MN-REQ-04.4 and 07.4 are marked Removed). LAW rows were Layer-era rule text, not graph memory, and no product read them. MCP `session_open` no longer seeds LAW01-LAW05 (`seed_lines` are committed as given, and `memnet_mcp/seed.py` is gone); `pin_map`, `walk`, outline, row caps, row counts and housekeeping no longer special-case LAW, so every stored row counts; `MEMNET_MAX_LAW` is ignored (no error if set) and `max_law` leaves the caps and admin-usage reports. Compatibility: a snapshot, map or upgrade restore that carries LAW rows (`SCHEMA LAW`, `@LAW:` lines, `CREATE (:LAW ...)`) still loads. The LAW rows, their `SCHEMA LAW` line and every edge touching a dropped LAW row are dropped, and the load reports it once as `@WRN: law_dropped|<n>` (also in MCP `warnings`), never per row; a load with no LAW rows says nothing. A new LAW write (mutate `CREATE`/`MERGE (:LAW ...)`, a leftover `@LAW:` add, a `SCHEMA LAW` declaration, or an MCP `session_open` seed line) is refused `law_removed` and writes nothing. Keep rule text in a user tag of your own. Tests: `tests/test_law_removed.py`; the old snapshot fixtures stay as compatibility evidence.
- **Fix:** `query walk` now names hop ends by display nickname (`id`, else `name`) instead of the hidden `_elN` handle (WalkQuery `hiddenHandleOnWire=false`), and a walk clipped by `--max-rows` ends with `## Truncation truncated=true M=<n> omitted=<k> reason=max_rows` (MN-REQ-04.5) instead of clipping silently. `MemStore.context_walk` returns the hops plus a `clipped` flag; `context_walk_hops` is unchanged. New `tests/test_walk_handles_truncation.py`; `query_walk_max_rows` in the cap contract is now a signalled clip.

- **Model:** `sysml-models/` is now the SysMLEdge desk `memnet` export only, at desk rev `bfed9493c86b6f6fe26dfbd8d28e27e730389d88` (owner decision 2026-12-22: the desk is the model truth, the repo keeps the export). It holds the 8 exported `models/*.sysml` byte for byte plus the stamp `sysml-models/.desk-rev` (desk, rev, one sha256 line per file). New offline `tests/test_desk_export_stamp.py` fails on a changed, missing or unstamped file (so a hand-edit, a hand-added file or `proposals/` fails) or a stamp without desk/rev. Dropped: `models/archive.sysml`, `config.yaml`, `README.md` (not on the desk; history stays in git). The 28 `outputs/` case studies moved to `docs/case-studies/` with references repointed; tests that read `config.yaml`, `archive.sysml` or `outputs/` read the exported models or the new path. Docs say the desk is the truth and each desk Save is followed by an export PR. Supersedes #458 (same desk `bfed9493` model export). No code, wire or version change.
- **Fix:** nickname consistency (MN-REQ-03.3, option (d) of the MN-REQ-03.1 research). A `MERGE` that follows a `CREATE` of the same node in one mutate batch now merges into that pending node instead of making a second one, as `SET` and `DELETE` already did. Renaming a node onto a nickname that two or more nodes already hold now refuses `cue_conflict` like `SET` does, instead of adding another holder. `docs/LLM-GUIDE.md` tells agents to narrow by another property when the nickname itself is duplicated. No wire change. New `tests/test_mutate_same_batch_merge.py`.
- **Tests:** runtime checks for the declared locator index (#444, #450, MN-REQ-04.15, MN-VER-04-S09) in `tests/test_declared_locator_index.py`: the declaration is parsed (up to 4 keys, each a field of the kind, never `id`); a `pin_map` cue on a declared key reads the index and does not scan the kind, while an undeclared key scans; the cue gives the same reply with or without the declaration; the declaration survives `session save` / `session load`; an invalid declaration refuses `invalid_schema`. Tests only; no code, wire or version change.
- **Fix:** `pin_map` now refuses `--max-rows <= 0` and `--depth < 0` with `limit_out_of_range` (MN-REQ-04.3) instead of running with a nonsense bound. The `memnet` proxy client (`serve_client._stdin_for_proxy`) turns non-UTF-8 `--stdin` bytes into a clean `@ERR: encoding|...` line (exit 2, MN-REQ-08.1) instead of a raw `UnicodeDecodeError` traceback. New `tests/test_cli_bounds_utf8.py`.
- **Model:** exported the `memnet` desk Saves at rev `c80a4f2d` and rev `bbdd284f` (owner approval t358s1971, MEM-85 model review). Rev `c80a4f2d` saves the review fixes and the neighbourhood-paging behaviour: device parts become generic roles (gateway host, serve node, store node, agent host, tailnet transport), and the lab values (store node, expired-store path, RAID mount, gateway backend order) move to an example-only `InkMirageExampleDeployment`; `SharedExpiredSessionStore` now satisfies MN-REQ-06.27.1 to 06.27.6, and S30/S31 add verify objectives for them; stale "code in this PR" and device wording in implementation is fixed; `PagedRead` covers neighbourhood paging. Rev `bbdd284f` saves the MN-REQ-03.1 option (d) set: 03.1 reworded and 02.8 fixed, the deploy cursor-fingerprint flags and the `WalkQuery` hidden-handle mismatch recorded, and new verify cases MN-VER-03-S02, MN-VER-03-S03, MN-VER-03-S04 and MN-VER-04-S10. Rev `bfed9493` (owner go t359u) rewrites the three "PENDING owner decision on MN-REQ-03.1" labels in requirements and verify to "Owner decision t358s1971 (2026-12-22): option (d)", with no other change. Includes the `b2e4b49d` export of #457. Model text only; no code, wire or version change.
- **Docs:** agent prose audit (no-prose steps 1-2). AGENTS.md shrinks from 9022 to 6045 bytes and the agent-facing set from 160283 to 157140. Deleted or corrected stale lines: Path-B ingest "is shipped" (removed in 1.0), "leftover add/update" (MCP and CLI `update` are gone), `--ipc`, `gql_read` listed as removed (it is back, #440), MN-REQ-12 leaf range 12.1-12.13, a Windows path outside the repo, and 14 hard-coded package versions. Also fixed: `docs/grammar/gql-wire-profile.md` and `docs/ROADMAP.md` listed `gql-read` as removed (#376); both now say it is back as a bounded lookup (#440), and `find` and `typed-walk` stay listed as removed. `README.md` gains a short "Other reads (0.22.8)" block after the `pin_map` read bullet: the `gql_read` bounded lookup (#449), the opt-in `pin_map` shortest path (#447), the `relations` / `dir` walk filters (#445) and neighbourhood paging (#446), saying `pin_map` is still the memory read. New `tests/test_agent_prose_audit.py` fails when agent prose names a removed surface as live, calls `gql_read` removed without saying it is back, cites a missing path, link or model id, drifts from the registered MCP tools, or pins a package version.
- **Model:** exported the `memnet` desk Saves at rev `95cfd68e` and rev `149c3f1a`. Rev `95cfd68e` brings `sysml-models/models/` level with master 8e2e5ab (0.22.8): behaviour, deploy, implementation, requirements and verify, as changed by #445, #446, #447, #449 and #450. Rev `149c3f1a` redoes the #431 store markings on top of that: MN-REQ-06.27 and its subrequirements 06.27.1 to 06.27.6 are marked implemented (#431, released in 0.22.7), with the known gaps from the #431 review recorded; `SharedExpiredSessionStore.implemented` is true; verification cases MN-VER-06-S30 and MN-VER-06-S31 now expect `store.implemented == true` and cite `tests/test_shared_expire_store.py`. Model text only; no code, wire or version change.
- **Fixed:** doc and test hygiene (Findings #13, #24, code-side #2). `parts/memnet-mcp/README.md` no longer lists `update` as a leftover façade (it is removed; `add` remains). `tests/test_cap_contract.py` resolves `docs/cap-contract.md` from the repo root, not the cwd, so it passes when run from any directory. The `serve.py::run_serve` comment on MN-REQ-06.27.5 now matches owner decision Q2 (2026-12-20): a single node with no store flag starts and keeps its default store, and only a cluster node must declare one. `tests/test_shared_expire_store.py` gains a single-node, save-on-expire-off test: nothing is written under the state dir and the evicted session cannot be loaded. No wire or behaviour change.

## [0.22.8] - 2026-12-21

Upgrading from 0.22.7: no snapshot or persist format change; snapshots from 0.22.x load unchanged. A map may declare a locator index (`; index=...` on the SCHEMA line, which older builds read and ignore). Replies change in two places: `pin_map` now clamps a node's incoming edges at `max_fanout` as well as its outgoing edges, so a node with more than `MEMNET_MAX_FANOUT` (default 256) incoming edges returns fewer rows (#441), and with `--paged` a one-node hit now ends with a `pin_map_cursor` token when more neighbourhood rows remain (#438). New and opt-in: `pin_map` `relations` and `dir` walk filters (#436, #437), neighbourhood paging (#438), `pin_map` shortest path mode with `--to*` (#439), the bounded GQL read `query gql-read` / MCP `gql_read` is back (#440), and the declared locator index (#444). Docs only: how to carry a cross-session link's type, citation and state (#443).

- **Added:** a declared locator index (#444, MN-REQ-04.15). A map line may declare up to 4 fields to index: `SCHEMA PART ; fields=id part_id name ; index=part_id`. A `pin_map` cue with that kind and a locator on an indexed field is then a lookup by value (O(hits)) instead of a scan of every row of the kind: in a 100,000-row check, 0.1 ms against 0.2 s. The index is kept on every write and rebuilt on load; it is never written to a snapshot, but the declaration is (`; index=...` on the SCHEMA line, which older builds read and ignore). A map without `index=` is unchanged, byte for byte. Refused `invalid_schema`: an index key that is not a field of the kind, `id` (always indexed), or more than 4 keys. Cue results and CueConflict are unchanged.
- **Added:** the bounded GQL read is back (#440, MN-REQ-14.14): `query gql-read --query "MATCH ... [WHERE ...] RETURN ... [ORDER BY ...] LIMIT n"` and MCP `gql_read`, as shipped in 0.22.2 (#346) and removed in 0.22.5 (#376). Chosen properties, `count(...)`, `DISTINCT`, `ORDER BY` (never on `id`), a required `LIMIT` of 1..500, up to 5 node patterns and 4 one-hop typed relationships, property-to-property WHERE, a 20,000-candidate-read budget (`read_budget`, never a partial result), a 1 MiB reply cap and opt-in cursor paging. Read only, ACL as `pin_map`. `pin_map` stays the memory read; mutate still refuses `RETURN`.
- **Added:** `pin_map` path mode (#439, MN-REQ-04.14). Name the other end with `--to` (nickname), `--to-kind`, `--to-locator` or `--to-keyword` (MCP `to`, `to_kind`, `to_locators`, `to_keyword`) and the reply is one shortest path from the cue's node to it within `--depth` hops (clipped to `MEMNET_MAX_DEPTH`), with the `relations` / `dir` filters: `## Path hops=N`, then the path's nodes and edges in path order, or `## Path none within=D`. Each end must name one node (`not_found`, `cue_conflict`). The search expands at most 200,000 nodes; if that runs out first the reply says `searched=partial` with Truncation `reason=path_budget`. Not paged. Without `--to*` the reply is unchanged.
- **Added:** `pin_map` pages a neighbourhood, not only a cue's seed list (#438, MN-REQ-14.13). With `--paged` (MCP `paged=true`) a cue that reaches a neighbourhood returns `max_rows` rows of it and a `pin_map_cursor` token while rows remain; following the tokens gives the rows of one unpaged read, in the same order, with LAW rows on the first page only. The token is bound to the cue, `depth`, `view`, `relations` and `dir` (`cursor_mismatch` if any changes; `max_rows` may) and to the session's change counter (`stale_cursor`). Behaviour change for `--paged` only: a one-node hit used to end `pin_map_cursor|-|-` and clip its neighbourhood at `max_rows` with a Truncation; it now ends with a token when more rows remain. Without `--paged` or `--cursor` the reply is unchanged.
- **Added:** `pin_map` walk filters (#436, #437, MN-REQ-04.13). `relations` (CLI `--relation`, repeatable; MCP `relations=[...]`) walks only edges of those types and returns only the nodes reached through them; `dir` (CLI `--dir`, MCP `dir`) is `out`, `in` or `both` (default). Both apply during the walk, before the fan-out and `max_rows` caps, and read the adjacency index (`MemStore.typed_edges`). Refused: `unknown_relation` (a type with no edge that the session does not know), `invalid_relation`, `invalid_direction`. They do not change the seeds or the cue-list cursor. Without them the reply is unchanged.
- **Fixed:** `max_fanout` now clamps a node's incoming edges as well as its outgoing edges, each direction on its own, with `@WRN: fanout_clamped` and Truncation `reason=fanout` (#441, MN-REQ-05.2). A high in-degree hub, such as a manufacturer linked from every part, used to be walked whole: with 100,000 parts on one manufacturer, a depth-2 `pin_map` from one part read all 200,001 rows before `max_rows` cut it, and now reads 513. Replies change only where a node has more than `MEMNET_MAX_FANOUT` (default 256) incoming edges.
- **Docs:** how to carry a cross-session link's type, citation and state (#443): on the edge into the PROXY, whose relation is the link type and whose properties land in the edge's `attrs`. `docs/LLM-GUIDE.md` ("PROXY nodes") shows the write, the update and the read-back, and the limits: the read shows the properties as one `note` string, and values must not hold `;` or `=`. No code or wire change.

## [0.22.7] - 2026-12-20

Upgrading from 0.22.6: no snapshot or persist format change; snapshots from 0.22.x load unchanged. A mutate batch is an ordered list of clauses again, so a node or relationship SET or DELETE sees nodes and edges an earlier CREATE of the same batch made (#433, #434). New and opt-in: the shared expired-session store (MN-REQ-06.27, #431), with new settings `MEMNET_EXPIRE_STORE_NODE`, `MEMNET_EXPIRE_STORE_REMOTE`, `MEMNET_EXPIRE_STORE_TOKEN` and `MEMNET_EXPIRE_STORE_CLUSTER`; a single node keeps the `<MEMNET_STATE_DIR>/expire-snapshots` default as its declared store.

- **Fixed:** a mutate batch is an ordered list of clauses again: a node or relationship `MATCH ... SET` / `MATCH ... DELETE` now matches nodes and edges an earlier `CREATE` of the same batch made (SET merges into the pending row, DELETE drops it so it is never stored), instead of refusing `not_found`. A refused batch still writes nothing. Fixes #433.

- **Model:** exported the `memnet` desk Save at rev `58da3db9`: three comment fixes in `sysml-models/models/requirements.sysml`. The ID index gains the MN-REQ-06.27 line, MN-REQ-06.27 now says its subrequirements run to 06.27.6, and MN-REQ-06.27.5 records the owner decision that `<MEMNET_STATE_DIR>/expire-snapshots`, the default when save-on-expire is on, is the single-node deployment's declared store, while a cluster node declares the shared store explicitly. Model text only; no code, wire or version change.

- **Added:** the shared expired-session store (MN-REQ-06.27, MN-VER-06-S30, S31). One store per deployment; nodes expire-save, evict-save and recall through the store node's serve over the tailnet, with new `expire_store` serve verbs authenticated by a token. A recall makes the loading node the single owner (the gateway registry records it) and removes the store copy. A store that is down fails loudly, with no per-node fallback and no dual write; an expire-save that cannot reach it keeps the session in RAM. A cluster node with no declared store refuses to start. New settings: `MEMNET_EXPIRE_STORE_NODE`, `MEMNET_EXPIRE_STORE_REMOTE`, `MEMNET_EXPIRE_STORE_TOKEN`, `MEMNET_EXPIRE_STORE_CLUSTER`. A single node keeps the `<MEMNET_STATE_DIR>/expire-snapshots` default as its declared store. Setup: `docs/operations/shared-expire-store.md`. Not moved: old per-node expire files; the #322 folder bound applies at the store node only.

- **Model:** exported the `memnet` desk Save at rev `2eb385d3`: one expired-session store per deployment (MN-REQ-06.27, modelled, not shipped at that rev; implemented by #431 and released in 0.22.7, and the model now marks it implemented). Every node's expire-save and evict-save land in one store, on pi-labour's RAID for the InkMirage cluster (`/srv/labraid/memnet-expired`), and any service node can recall an expired session from it. Other nodes reach the store through the store node's serve over the tailnet (06.27.1); a recall makes the loading node the one owner (06.27.2); a store that is down fails loudly, with no per-node fallback and no dual write (06.27.3). Every deployment declares exactly one store, and a single node's own local directory is that store (06.27.4). The owner decided that `<MEMNET_STATE_DIR>/expire-snapshots`, the default when save-on-expire is on, counts as the single node's declared store. A serve with no store declared refuses to start (06.27.5), and the deploy docs list the store setup as a required step (06.27.6). New part `SharedExpiredSessionStore`; new verification cases MN-VER-06-S30 and MN-VER-06-S31, not shipped at that rev (implemented by #431). @SNAP v2 ACL fail-closed, mode 0600, lossless round-trip and same-ACL restore stay unchanged. Model only; no code, wire or version change.

## [0.22.6] - 2026-12-19

Upgrading from 0.22.5: no snapshot or persist format change; snapshots from 0.22.x load unchanged. No code, wire or command change: this cut carries two docs changes, the root `README.md` rewritten as graph memory for LLMs with several features (#427) and two stale docs dropped (#428).

- **Changed:** docs only. Dropped two stale docs: `docs/operations/honesty-c-wire-audit.md` (a 0.19.10 audit of the removed Path-B SysML reader and `snap_model`) and `docs/extras/memnet-efficiency-gap.md` (an unshipped 0.19.c plan built on the removed `find`, `snap_model` and cabinet). Links to them are removed. No code, wire or version change.
- **Docs:** the root `README.md` is rewritten from scratch as graph memory for LLMs with several features. The intro pitches high speed, lightweight and extendable, each backed by a repo fact (0.20.8 write timings, the 0.22.5 wheel size, maps, PROXY, MCP and the gateway). A Features section follows, led by the working-memory slice loop (read a bounded slice, carry it out as shaped GQL, commit the delta, split into sessions, link across sessions); then sessions with `mutate`, `pin_map` and the session outline; caps; PROXY nodes and follow; session copy; snapshots; save on expire; live persist; shared sessions for several agents; MCP over stdio and streamable HTTP; the gateway front desk; usage counters and reports; working memory for SysML modelling. Then install, a quickstart run by the operator, the ways to reach MemNet, configuration, durability, known limits, the model working copy, contributing and licence. No code, wire or version change.

## [0.22.5] - 2026-12-18

Upgrading from 0.22.4: no snapshot or persist format change; snapshots from 0.22.x load unchanged. With `MEMNET_MCP_TRANSPORT=gateway`, `serve_status` now answers through the gateway (#383) and lists every backend while keeping the top-level `persist` key (#419), and a gateway backend may set an optional `memory_budget_bytes` that weighs placement (#420). Removed, so callers must switch: the `ingest` and `snap` command groups (the SysML reader), the `update`, `find`, `typed-walk` and `gql-read` verbs (use `mutate` and `pin_map`), `import-slice`, neighbourhood reserves, and the unused verbs and housekeep prune verbs listed below. A removed verb gets click's usage error (exit 2).

- **Fixed:** model only, so every case in `verify.sysml` has one `subject` and at most one `objective` (validateModel on the SysMLEdge desk reported 15 `validateCaseDefinitionOnlyOneSubject` and 2 `validateCaseDefinitionOnlyOneObjective` errors). In MN-VER-06-S02, S03, S04, S05, S07, S08, S09, S12, S13, S15, S16, S17, S22, S23 and MN-VER-01-S03 the first `subject` stays and the others are now `ref` usages of the same type and name, so the constraints read them unchanged. MN-VER-06-S26 and S27 each fold their objectives into one, keeping every `verify requirement` link, doc and `require constraint`. No code, wire or version change.

- **Changed:** CI. Pull requests now run the `test` job on Python 3.11 only (check `test (3.11)`); pushes to `master`/`main` and version tags (`v*`, a new trigger: tags ran no CI before) run both 3.11 and 3.12. Steps are unchanged. README says so. No code, wire or version change.
- **Docs:** the root `README.md` now names the SysMLEdge desk `memnet` as the working copy of the model, in a short "Model working copy" section that matches `AGENTS.md` rule 6. Git `sysml-models/` stays the model SSOT. No code, wire or version change.
- **Docs:** the SysMLEdge desk `memnet` is now the working copy of this repo's model. Git `sysml-models/` stays the model SSOT; changes are staged and checked on the desk, a desk Save needs the owner's own yes and is followed by an export PR into `sysml-models/models/` only, and a repo change merged first is restaged on the desk. `AGENTS.md` rule 6, the repo skill, the Cursor rule and the `CousinSysMLEdge` doc say so. The `modelbasedPrj-*` rule is unchanged. No code, wire or version change.
- **Fixed:** model only, so `connections.sysml` and `requirements.sysml` now parse on the SysMLEdge desk (parser sysml-v2-lsp 0.45.0). `view` (`WorkingMemorySlice`) and `alias` (`AdminSessionUsageRow`) are SysML v2 keywords, so they are now written as the unrestricted names `'view'` and `'alias'` (same names, nothing in code or tests reads them). The MN-REQ-14.15 doc text no longer has a literal `/* */` inside its doc comment, whose `*/` ended the comment early; it now says "a slash-star block comment". No code, wire or version change.
- **Changed:** with `MEMNET_MCP_TRANSPORT=gateway`, a proxy variable the plain-MCP client cannot use now fails the call closed instead of being skipped. `HTTP_PROXY` or `HTTPS_PROXY` set to a `socks5://` (or any other non-HTTP) proxy, or to a URL with no host or a bad port, used to make the client connect to the gateway directly without saying so; the call now returns `@ERR: gateway_unreachable|<VAR> ...` naming the variable and the scheme (never the credentials) and sends nothing. A changed proxy now closes the connection kept under the old one instead of leaving it open. `ALL_PROXY` is still not read, as in urllib; MN-REQ-06.22 (2) now says so. New tests run a full HTTPS call through a tunnelling proxy and prove the `NO_PROXY` and refused-proxy cases fail without the proxy code (#407, MN-VER-06-S26).
- **Added:** an optional `memory_budget_bytes` on each backend in the product gateway config (#388, MN-REQ-06.24). When it is set and the backend's `session load-report` gives `rss_bytes`, placement of a new unpinned session counts that backend's room as its free slots times `max(0, 1 - rss_bytes / memory_budget_bytes)`, so a serve near its budget gets fewer new sessions and one at or over it ranks with the full ones. With no budget, or no `rss_bytes` in the report, placement is unchanged. The budget only ranks; it never refuses a placement or evicts. The burst decrement keeps the memory share, and the load report stays a whole-serve count (decided 2026-12-18).
- **Changed:** with `MEMNET_MCP_TRANSPORT=gateway`, MCP `serve_status` now reports every backend of the product, not the one serve the desk happened to pick. It lists each under `backends` with its id, `running`, `save_on_expire`, `expire_snapshot_dir_set`, `expire_snapshot_failed`, persist counts, and the gateway error for a backend that is down or off the version pin. The top level sums them: `running` is true when any backend answered, a flag is `false` when any backend says false and `null` when any did not say, and `expire_snapshot_failed` is the total. The top-level `persist` key stays (docs/operations/live-persist.md): the one answering backend's counts as before, or, with several, the largest of `*_max` and `last_*` fields, the smallest `complete`, the sum of other integers. A desk that predates this answers for one serve, which is reported with `backends: null`. For this the product gateway takes `each_backend: true` on a probe verb (`version`, `session expire-status`, `session load-report`) and answers with one envelope per backend under `backends`; with `house`, `backend` or another verb it is `gateway_bad_request` (#391, MN-REQ-06.22). Refs #383.
- **Removed:** MemNet's SysML reader (#377). `memnet ingest sysml` and `memnet snap model` (the whole `ingest` and `snap` command groups), the MCP `ingest_sysml` and `snap_model` tools, the `memnet.pin_map_ingest` and `memnet.catalog_snap` modules with their `ingest_budget` refusal and `--max-nodes` / `--max-edges` / `--max-files` caps, `id_allocator.allocate_from_locator`, and the bundled `examples/schema.sysml.example.txt` map and `workflow.sysml.snippet.example.txt` are gone. A SysML tool (SysMLEdge since its 2026-12-16 release) maps its model to nodes and edges itself, opens a session with its own map and writes with `mutate`; it never called `ingest sysml`. `session list` no longer lists catalog `session=` pins, because nothing mints them. A call to a removed verb now gets click's usage error (exit 2), and the MCP tool list has no removed tool. `export pin-map` / `export_pin_map` stays. The model keeps MN-REQ-11.16 and 11.17 as doc-only records with no satisfying part, drops the ingest and catalog parts, allocations and the pin-ingest state machine, and MN-VER-07-S01 and MN-VER-11-S17 now check both verbs are not nested. Snapshots from 0.22.x load unchanged. The admin usage report still counts `ingest_budget` lines in older logs.
- **Added:** every MCP tool reply now has a `warnings` list beside `errors`: the `@WRN:` lines from stderr, stripped and in order, empty when there are none. A chained reply (session open then seed) lists both calls' warnings. stderr and the CLI wire are unchanged. The `near_cap` and `near_cap_critical` hints no longer name the removed housekeep prune verbs: for rows and law rows they say to delete rows with `mutate`, and for relations that few relation types are left (#19, MN-REQ-06.26).
- **Docs:** model and ops docs only. `MemNetProductGateway.serveStatusBypassesGateway` is now `false` and the deploy notes say #390 changed the code path, while #383 stays open until the live service drop-in no longer sets `MEMNET_SERVE_HOST` and `MEMNET_SERVE_PORT` (#395); MN-VER-06-S26 checks it. `memnet-lan-mcp-front.md` no longer says the gateway is not deployed, and `product-gateway-contract.md` no longer says the gateway part is nested under `MemNetLanMcpFront`.
- **Fixed:** with `MEMNET_MCP_TRANSPORT=gateway`, the MCP `serve_status` tool no longer probes `MEMNET_SERVE_HOST`/`MEMNET_SERVE_PORT` or reports the local in-process store. It asks the front desk for `session expire-status` and reports `running`, the expire-save flags and persist counts, with `transport: "gateway"`; `verbs`, `host`, `port` and the eviction counters are `null` (not reachable through the desk). A desk that is down or unconfigured gives `running: false` and the gateway error line. Other transports are unchanged (Refs #383, MN-REQ-06.22).
- **Fixed:** the product gateway's HTTP listener now sets `TCP_NODELAY`. It writes the headers and the body separately, so a caller that kept its connection alive waited for a delayed ACK (about 40 ms) on every call after the first (MN-REQ-06.12). `ProductGateway.stop()` now also closes kept-alive client connections, which outlived `shutdown()` and kept answering with the stopped gateway.
- **Changed:** with `MEMNET_MCP_TRANSPORT=gateway`, the plain-MCP client keeps one HTTP connection to the gateway per thread instead of opening one per call. A connection the gateway has closed is replaced; a write is never sent twice, and a read is retried once on a new connection (MN-REQ-06.22).
- **Docs:** the contract's sample gateway config sets `version_cache_s` to 15 (was `0`, which sends `version` to the serve before every call), and the contract and the one front desk note say why.
- **Changed:** product gateway placement of a new unpinned session (#386, MN-REQ-06.24). `session load-report` probes now use their own timeout, `load_probe_timeout_s` (default the smaller of 1 s and `backend_timeout_s`), and run in parallel, so a cold cache costs about one probe timeout instead of one per backend; version probes stay serial. A failed or missing report is cached as unknown for `load_fail_cache_s` (default 5 s, `0` turns it off, never longer than `version_cache_s`), so a backend that answers `version` but not `load-report` is not probed on every placement. One unknown report no longer sends every placement to list order: backends with free slots rank first (most wins), then unknown, then full, and the cached free slots of the chosen backend are still decremented.
- **Docs:** model-only. Goldfish is modelled as a caller assumption (MN-ASM-01, a constraint def in the MN-REQ-10 group: the caller forgets between turns and drifts, and nothing in the engine relies on it remembering) that the engine requirements for bounded reads (MN-REQ-10.2, 04.3, 04.6, 05.2, 14.14), stable identity (MN-REQ-02.8, 14.4) and disk-backed sessions (MN-REQ-01.4, 01.9, 06.17, 06.20), plus MN-REQ-10.1, trace to by `goldfishTrace_*` dependencies, not as a requirement or caller policy. The GoldfishLoop behaviour notes that it describes caller usage, not an engine rule; `tests/test_sysml_goldfish_assumption.py` checks the traces (#378).
- **Changed:** `session load-report` no longer takes each session's lock or syncs its byte ledger. Each session publishes its row and byte counts under its own lock at the end of a write and when its lock is released, and the report sums those, so a report never waits on a busy session and a busy session never waits on a report. A session in the middle of a write is counted as of its last finished write. The reply keys are unchanged. `scripts/bench_load_report.py` measures it: at 1024 sessions a report went from about 27 ms (about 270 ms when every ledger was due for a rebuild) to under 0.3 ms (#387, MN-REQ-06.23).
- **Changed:** every verb now refuses a limit value outside its range with `limit_out_of_range`, the code `gql_read` and `typed_walk` already used. `find --limit` below 1, Peak_L, `session set-limits` out of range and `--raise-rows` with no ceiling set used to refuse `bad_limit`, which is retired, not aliased; callers matching `bad_limit` must match `limit_out_of_range`. A missing limit still refuses `no_limit` (#350, MN-REQ-04.6).
- **Fixed:** with `MEMNET_MCP_TRANSPORT=gateway`, the plain-MCP client honours `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY` again, as it did before #394 moved it off urllib: an `http` gateway URL goes through `HTTP_PROXY`, an `https` one is tunnelled through `HTTPS_PROXY`, and a `NO_PROXY` host is reached directly. A caller that reached `MEMNET_GATEWAY_URL` only through a proxy works again (#398, MN-REQ-06.22).
- **Docs:** model only. MN-VER-06-S26's doc no longer says plain MCP through the desk is not implemented; it now matches its own constraint and cites the gateway transport tests (#396). MN-REQ-06.22 (6) records the #394 hop rules (TCP_NODELAY on the desk listener, one kept-alive client connection per thread, a write sent again only if its send failed, a read retried once, stop closes kept-alive caller connections), and S26 cites `tests/test_gateway_hop_latency.py` (#397).
- **Fixed:** MCP `serve_status` no longer fills a missing expire-save line from the MCP process's own settings. On the gateway transport, and on `tcp` with a running serve, `save_on_expire`, `expire_snapshot_dir_set` or `expire_snapshot_failed` is `null` when the serve's `session expire-status` reply lacks its `@STAT` line, instead of the local value. A current serve always sends all three, so its reports are unchanged. With no serve running, `tcp` and in-process still report this process (#392, MN-REQ-06.22).
- **Docs:** the one front desk note and the gateway contract no longer suggest running a gateway on the products' host. Every product calls the one shared front desk; the notes keep the latency point (each network hop costs a round trip) and say to cut it with kept-alive connections and a cached version check (#399, MN-REQ-06.22).
- **Tests:** `tests/test_thin_entry.py` no longer points the no-serve checks at a port it has just closed. Such a port can be handed back as a connect's own local port, and a connect to it then connects to itself, so the probe found a "serve" that was not there. The checks now hold the port bound, never listening, so every connect to it is refused; `test_held_port_refuses_connections` checks that. This is one source of nondeterminism in that file; the single recorded failure has no saved log, so it may not be the one that was seen (Refs #360).
- **Removed:** the leftover `update` verb: the `memnet update` CLI command, the MCP `update` tool and the gate's update mode. Send the same GQL lines to `mutate` (`MATCH … SET`, `MERGE`, `DELETE`, `SET a += b`). `update` refused `CREATE` and `@TAG` pipe rows; `scripts/load_test_mud.py` and `scripts/benchmark_efficiency.py` sent it pipe rows, and now send `mutate` GQL. A `memnet update` call now gets click's usage error (exit 2), and the MCP tool list has no `update`. Callers that still send `update` must switch to `mutate` (#369).
- **Changed:** `mutate` now renames ids, which only `update` could do: `MATCH (n {id:'A'}) SET n.id = 'B'` renames and its edges follow; a taken `B` refuses `id_occupied` unless `n.merge = true`, which folds `A` onto `B` (warning `merged|A->B`). A `mutate` that moves a `TSK` to `settled` now warns `mission_settled`, as the pipe path did. The `id_exists` hint on leftover `add` points to `mutate` (#369, MN-VER-07-S01).
- **Removed:** `memnet query find` / MCP `find`, `memnet query typed-walk` / MCP `typed_walk` and `memnet query gql-read` / MCP `gql_read`, with the `typed_walk.py` and `gql_read.py` engine modules and the property-on-the-right WHERE that only `gql_read` took. `pin_map` is the one read for 1.0. A removed CLI verb now gets click's usage error (exit 2), and the MCP tool list has none of the three. Callers move to `pin_map`: `find --kind K --limit N` becomes `pin-map --kind K --depth 0 --max-rows N`, and `--paged` / `--cursor` page as before; a typed walk becomes a `pin_map` with a cue and a depth. `pin_map` checks the session ACL (`pin_map` permission), which `find` did not, so an ACL-enabled session now needs a granted `--caller` for these reads. `query follow` still takes node handles (`h_…`, now in `memnet/handles.py`); the store's adjacency index stays. Model: MN-REQ-14.3 and MN-REQ-14.14 are removed (their verify cases MN-VER-14-S03 and S14 now check the verbs are gone and what stays, and 14.14 no longer traces to MN-ASM-01), and `leftoverFindNested`, `leftoverGqlReadNested` and `leftoverTypedWalkNested` are `false` on the CLI and MCP lists, checked by MN-VER-07-S01 (#376).
- **Changed:** `pin_map` pages its cue list and reads seeds alone (#376, MN-REQ-04.6, MN-REQ-14.13). With `--paged` or `--cursor TOKEN` (MCP `paged=true` / `cursor=`), a kind / locator / keyword cue that matches more nodes than `--max-rows` lists one page of seeds under `## CueConflict` and the reply ends `@STAT: pin_map_cursor|<token>|-`; pass the token back with the same cue for the next page (`-` means none remain, and is always `-` for a one-node hit, an empty cue, a nickname cue or a miss). The page size is `--max-rows` and may change between pages; the cursor is bound to the cue. Refusals are `bad_cursor`, `cursor_mismatch` and `stale_cursor`, as before. Without the paging flags the reply bytes are unchanged. `--depth 0` (MCP `depth=0`) returns the seed node(s) only, with the LAW rows every pin map starts with.
- **Removed:** unused verbs and leftovers (#375). `memnet ingest codebase`, `ingest pcba` and `ingest skills`, their MCP tools (`ingest_codebase`, `ingest_pcba`, `ingest_skills`) and the `PinMapIngest_Codebase`, `PinMapIngest_PcbaAto` and `PinMapIngest_SkillsRules` engines are gone; `ingest sysml` stays. Callers write those pins themselves with `mutate` (the `examples/schema.*.example.txt` maps still describe the shapes). `memnet query path`, `query context` and `query neighbors` are gone (with `MemStore.find_path`); use `query pin-map` or `query walk`. `memnet delete` is gone; send `MATCH (n {id: '…'}) DETACH DELETE n` to `mutate`. `memnet session resume` is gone; `session current --session <id>` prints the same `@SESSION` line. These had no MCP tools except the three ingest ones. A call to any removed verb now gets click's usage error (exit 2), and the MCP tool list has no removed tool. The model drops the `HostSearchBridgePart` nest and its library-locator port, flow and roadmap states, and code comments no longer name Neo4j where they meant the GraphGlot dialect. Snapshots from 0.22.x load unchanged.
- **Removed:** Path-B import: the `memnet import-slice` CLI command, the MCP `import_slice` tool, the engine modules `memnet.import_absorb` (slice export, absorb, `id_policy`, the `set_import_guard` hook) and `memnet.cheap_llm_import_guard` with its `MEMNET_IMPORT_GUARD_*` settings, and the import-only `bypass_caps.check_record_values`. A usage audit found no callers. To move records into another session, send the `export pin-map` GQL to `mutate`, or copy the whole session with `session save` / `session load`. A `memnet import-slice` call now gets click's usage error (exit 2), and the MCP tool list has no `import_slice`. Snapshots that hold the decision rows an import wrote still load as plain records. Path-B ingest (`ingest sysml` and the other domains) stays (#375).
- **Removed:** neighbourhood reserves (RSV, MN-REQ-12.13): the `memnet reserve`, `memnet extend` and `memnet release` CLI commands and MCP tools, `memnet.neighbourhood_reserve`, the reserve check in the mutate gate, the `--llm-id` / `--rid` options of `mutate` (and `--llm-id` of leftover `add`), the MCP `llm_id` / `rid` arguments and the `MEMNET_LLM_ID` env var (it fed only the reserve check), the reserve table on each session, the `## Reserves` section of pin-map replies, the `reserve_conflict` cap-pressure counter of the admin usage report, and `docs/extras/memnet-neighbourhood-reserve.md`. The refusal codes `reserve_conflict`, `reserved`, `no_llm_id`, `reserve_mismatch`, `reserve_expired` and `lease_lost` are gone with them. Send `mutate` without `llm_id` / `rid`; keep overlapping writers apart with disjoint anchors, separate sessions or one writer at a time (`WorkerWriteScope` still hard-rejects out-of-scope writes when session ACL is on). A pin-map reply with no lease is byte-identical to before. The SessionBind `lease` (`session acl-bind`, `mutate --lease`, `MEMNET_LEASE`) is ACL, not a reserve, and stays. Snapshots never held leases, so 0.22.x snapshots load unchanged. A `memnet reserve` call now gets click's usage error (exit 2), and the MCP tool list has no `reserve`, `extend` or `release` (#375).
- **Removed:** the memory-policy housekeep verbs: `memnet housekeep stale`, `housekeep orphans`, `housekeep recyclable` and `housekeep prune stale`, `prune orphans` and `prune recyclable` (with or without `--apply`). None had an MCP tool. `housekeep stats`, `housekeep dangling` and `housekeep prune dangling` stay, and `stats` still reports the `orphans` and `recyclable` counts. `pin_map` already hides recyclable rows; to remove a row for good, send `mutate` a `MATCH (n:Label {…}) DETACH DELETE n`. A removed verb now gets click's usage error (exit 2). The stale warnings no longer name a removed verb: `stale_in_store` reads `{n}|query pin-map hides recyclable rows`, `stale_orphans` reads `{n}|nodes no edge names`, `stale_graph` ends `housekeep stats`, and `stale_in_context_truncated` ends `use query pin-map or --active-only`; a caller that matched the old hint text must match the new one (#375, MN-VER-07-S01).

## [0.22.4] - 2026-12-16

Upgrading from 0.22.3: no snapshot or persist format change. New: `memnet session load-report` and capacity-aware gateway placement. The `mcp` extra now declares `anyio`.

- **Added:** `memnet session load-report` (CLI, serve TCP and MCP `serve_load_report`): a read-only, session-less verb that answers one JSON line of counts and caps with derived headroom, and no session id or content (#385, MN-REQ-06.23). The product gateway now places a new unpinned session on the live pin-matching backend with the most free session slots, falls back to list order, and keeps known sessions with their owner (MN-REQ-06.24). Failed load reports are not cached, and cached headroom is decremented on each placement.
- **Fixed:** `export pin-map --out PATH` refused `export_io` whenever the parent directory of PATH did not exist (#371). The export now creates the missing parent directories. A PATH that is a directory, or a parent that cannot be created, is still `export_io`.
- **Added:** the gateway, `memnet-mcp` streamable-http and `memnet-mcp` stdio doors write one stderr line per call, `MEMNET_CALL door=... op|tool=... caller=...` (#373). The gateway names the command words, the product and the outcome code; the MCP doors name the tool and a caller class (`plain-mcp`, `open`, `stdio`). No arguments, payloads, bearers or session ids reach the line.
- **Fixed:** `memnet-mcp --transport gateway` crash-looped on `ModuleNotFoundError: anyio` (#372). `memnet_mcp` imports `anyio` directly but the `mcp` extra did not declare it; it now does, and the entry check names `anyio` with the other extra modules (one `@ERR: mcp_extra_missing` line, exit 2).
- **Docs:** model-only. Plain MCP goes through the product gateway on the product deployment (MN-REQ-06.12, 06.22; `serve_status` bypass #383 stays open). The Pi deployment row cap (100000, raised 50000) is a deployment attribute; the code default stays 5000. Model elements added for 27 `MEMNET_*` variables (`EnvSurface`) and the 14.1, 14.5 and 14.9 satisfy links; five retired or SysMLEdge-allocated requirements are marked doc-only.
- **Fixed:** `session copy --from ""` (or blank) now answers `@ERR: usage|...` exit 2 like the other id arguments (#374), not a session lookup.

## [0.22.3] - 2026-12-16

Upgrading from 0.22.2: no snapshot or persist format change. A null, empty or non-string id is now a usage error (exit 2) instead of `internal|TypeError`.

- **Fixed:** `session close` with a null id (a JSON `null` in the serve request args, or a non-string argv word) was answered `@ERR: internal|TypeError` (#366). A missing, empty, blank or non-string id on `session close`, `session resume`, `query neighbors` and `query path`, and any non-string argv word, is now `@ERR: usage|...` exit 2 on serve, CLI and MCP. The in-process path (MCP, `run_argv`) also reported real click usage errors as `internal`; it now answers `usage` like serve. An unknown well-formed id is still `session_not_found`.

## [0.22.2] - 2026-12-15

Upgrading from 0.22.1: no snapshot or persist format change. New: `memnet query gql-read` and MCP `gql_read` (bounded read). A WHERE past 32 nested brackets or 256 boolean words is now refused `where_too_complex` instead of `internal|RecursionError`.

- **Changed:** snapshot payload decoding (`split_payload` in `wire.py`) no longer walks every character in Python when a payload holds a backslash; it pairs backslashes with `str.replace` and decodes escapes with `replace` and one regex, with the same result as the old loop (#342, #344). On a 1 MB snapshot with multi-line bodies this was about 90% of `load_snapshot_text`.
- **Tests:** `test_cursor_is_opaque_and_carries_no_id` scanned the cursor's HMAC bytes, which are keyed by a random session id, for nicknames, so about 1 session id in 900 failed it by chance. It now scans the payload before the HMAC (MN-VER-14-S13 case b says so), and a new test pins a session id whose HMAC spells a nickname. `tests/test_thin_entry.py` failed once and did not reproduce in 19 runs (12 under CPU load), so it is unchanged (#360).
- **Tests:** MN-VER-14-S14 (f) now also names `parse_error` and `bad_cursor`, and `tests/test_sysml_gql_read.py` checks the reverse direction: every refusal code `gql_read.py` can return is named in the S14 model case (#361).
- **Tests:** the verify cases MN-VER-14-S14 and MN-VER-14-S15 now cite their tests as `file::test_name`, and `tests/test_sysml_gql_read.py` and `tests/test_sysml_where_size_bound.py` check that every cited test exists and that the refusal codes the model names are codes the code emits (#349, #355).
- **Fixed:** a bare non-ASCII word in a `gql-read` WHERE (`WHERE é = 1`) raised `AssertionError`; it is now refused `unsupported_predicate` like `n.é = 1` (#352). Only ASCII letters start a word.
- **Tests:** `gql_read` tests now fail if the hash-join index build or the adjacency edge expansion stops counting against the 20,000 read budget (#347).
- **Fixed:** the WHERE size scan (MN-REQ-14.15) now skips `//` and `/* */` comments the way it skips quoted strings, so a quote, bracket or `AND` / `OR` word inside a comment no longer moves a WHERE span or changes the depth and term counts (#353). Nothing new is accepted: MemNet's WHERE parser still refuses a comment inside a WHERE (`unsupported_predicate`).
- **Tests:** the GraphGlot `WHERE true` tests now use a spy that fails at once when GraphGlot is given a real WHERE body, so removing `check_statement_where_size` from the accept parse fails an assert in about a second instead of hanging the suite; a statement one past the bound is refused with GraphGlot never called (#354).
- **Fixed:** a very deep or very long WHERE (about 3000 nested parentheses, or a 3000-term `OR` chain) was answered `@ERR: internal|RecursionError` (#348). Every WHERE surface (mutate, `query typed-walk --where`, `query gql-read`) now takes at most 32 nested brackets and 256 `AND` / `OR` / `NOT` / `XOR` words, and refuses past that with `@ERR: where_too_complex|…` before parsing, so nothing is written (MN-REQ-14.15). Brackets and words inside quoted strings do not count. The GraphGlot accept parse now gets each WHERE body as `true`: it backtracks, about 2.5x slower per bracket level (8 s at 7 levels), so MemNet's own WHERE parser, which already honours or refuses every WHERE, is the only one that reads it; the product gate still sees clauses after the WHERE. Docs: `docs/grammar/gql-wire-profile.md` §1.2, `docs/cap-contract.md`.
- **Added:** a bounded GQL read for lookups (MN-REQ-14.14, #341): `memnet query gql-read --query '…'` and MCP `gql_read`. One statement of `MATCH`, optional `WHERE`, `RETURN [DISTINCT]` of properties and counts (`count(*)`, `count(v)`, `count(v.key)`, `count(DISTINCT v.key)`, grouping by the other items), optional `ORDER BY` (up to 4 keys, never on `id`) and a required `LIMIT` of 1..500. The pattern takes up to 5 node patterns and 4 typed one-hop relationships; a repeated variable joins chains, and an equality between two node sets is a hash join. Its `WHERE` also accepts a property on the right (`s.lo < s.hi`, `a.k = b.k`). Each call reads at most 20,000 candidates and is refused `read_budget` past that, never with a partial answer; replies are capped at 1 MiB, and the 14.13 cursor pages it. `pin_map` stays the memory read and `mutate` still refuses `RETURN` (`product_gate`); a property on the right stays refused on `mutate` and `typed_walk`. Docs: `docs/grammar/gql-wire-profile.md` §1.5.
- **Fixed:** the expire-snapshot folder bound (#322) only protected a snapshot from deletion while a load in the same process read it (#326). A load now also holds a shared `flock` on that file, and the prune skips any file it cannot lock exclusively, so a separate `memnet session load --session` is safe from a serve's prune and the other way round. The prune also usually skips a file that a newer save replaced after it listed the folder (an inode check); a rename onto the same name between that check and the unlink can still lose the new file. The lock is advisory and POSIX only; on Windows the in-process pin is unchanged. Docs: `docs/operations/live-persist.md`, `docs/cap-contract.md`.
- **Changed:** the `<MEMNET_STATE_DIR>/expire-snapshots` fallback is decided in one helper, `config.expire_snapshot_dir(save_on=...)`; the expire-save no longer repeats the rule (#326). No behaviour change.
- **Tests:** the folder bound now has tests for a symlinked `.snap`, a folder named `*.snap`, other file names, a failed expire-save or evict-save (no prune), a load in another process, and a file replaced between listing and delete (`tests/test_expire_snapshot_cap.py`, #326).
- **Fixed:** a kill during the expire snapshot write (#340) left a `<sid>.snap.<random>.tmp` file in the snapshot folder that nothing removed and the folder cap did not count. The next expire-save or evict-save of that session, or its close with `MEMNET_RELOAD_EXPIRED=1`, now removes it. The write itself was already atomic (temp file, fsync, rename, directory fsync), so `<sid>.snap` is never torn: it is the older snapshot (or none) or the complete new one, and with `MEMNET_PERSIST=full` a restart restores the session from its last durable base. A test now kills the process at each step of that write (`atomic_file._crash_point` seam; `tests/test_expire_snapshot_crash.py`).

## [0.22.1] - 2026-12-14

Upgrading from 0.22.0: no snapshot or persist format change beyond the additive `rows_raised` key in `#@LIM:`, written only for an opted-in session. Nothing changes unless `MEMNET_MAX_ROWS_RAISED` is set. `MEMNET_MCP_HTTP_TOKEN` is still accepted in this release.

- **Added:** an opt-in per-session raised record cap (MN-REQ-14.5, #337). The operator sets `MEMNET_MAX_ROWS_RAISED` (for example `50000`; unset = off, and then nothing changes). A session opts in with `memnet session set-limits --raise-rows` (MCP `session_set_limits` `raise_rows: true`; `--no-raise-rows` opts out) and its cap becomes `min(override, MEMNET_MAX_ROWS_RAISED)`; every other session keeps `min(override, MEMNET_MAX_ROWS)`. The opt-in with the ceiling unset is refused `bad_limit`. It persists in the `#@LIM:` line (`rows_raised`), so a restored session has the same cap. A raised session is never skipped by the `MEMNET_PERSIST_FULL_MAX_ROWS` oversize guard. Raise `MEMNET_MAX_SESSION_BYTES` in proportion; its default is unchanged.
- **Added:** the serve request log row carries `client`, the caller's peer `host:port` (TCP), or `unix` / `pipe` for a non-TCP peer (additive; MN-REQ-06.21 (9)).
- **Fixed:** `scripts/benchmark_efficiency.py` runs from a plain `uv run` checkout (no `PYTHONPATH`), drives its CLI rows through a local `memnet serve`, and every row exits 0.

## [0.22.0] - 2026-12-14

Upgrading from 0.21.5: no snapshot or persist format change. Two public surfaces are removed: MCP tool `query_warm` / CLI `query warm` (use `pin_map` / `query pin-map`) and `memnet serve --ipc` (use TCP serve or the gateway). `MEMNET_MCP_HTTP_TOKEN` is deprecated (still accepted this release). `MEMNET_MCP_TRANSPORT=gateway` is opt-in.

- **Removed:** the LocalIpc door (owner decision 2026-12-14). `memnet serve --ipc`, `--ipc-path`, `MEMNET_IPC_SOCKET`, `local_ipc_gateway.py` and the CLI's AF_UNIX path are gone; no host started it. Use `memnet serve` (TCP) or the gateway. MN-REQ-06.2 is marked retired in the model.
- **Changed:** the streamable-HTTP memnet-mcp listener authenticates bearers against the `products.plain-mcp` entry of `MEMNET_GATEWAY_CONFIG` (the gateway's own parser and token check; MN-REQ-06.22 (5)). Another product's token gets 401. With `MEMNET_GATEWAY_CONFIG` set but no `plain-mcp` product (and no legacy token) the listener refuses to start. `MEMNET_MCP_ALLOW_REMOTE` is unchanged.
- **Deprecated:** `MEMNET_MCP_HTTP_TOKEN`. It is still accepted for this release with a stderr warning naming `products.plain-mcp`, and is removed in the next release.
- The pipe dialect import (`legacy_pipe_import.py`, used by `mutate_gate` and `seed`) is kept by owner decision; the model now says it is live and deprecated, not archived.
- **Removed:** MCP tool `query_warm` and CLI `query warm` (legacy aliases of `pin_map` / `query pin-map`); use `pin_map`. Bind flags `MEMNET_SERVE_ALLOW_REMOTE`, `MEMNET_MCP_ALLOW_REMOTE`, `MEMNET_GATEWAY_ALLOW_PUBLIC` are unchanged.
- Plain MCP can go through the product gateway: opt-in `MEMNET_MCP_TRANSPORT=gateway` with `MEMNET_GATEWAY_URL` and `MEMNET_GATEWAY_TOKEN` (MN-REQ-06.22). Default unchanged. Session-less verbs and adopting existing sids are LATER.

## [0.21.5] - 2026-12-13

Upgrading from 0.21.4: no migration. Snapshot and persist file formats are unchanged. New and changed behaviour is opt-in or limited to the save-on-expire case with no snapshot dir: `mutate --durable`, `MEMNET_RELOAD_EXPIRED=1` (off by default), `MEMNET_EXPIRE_SNAPSHOT_MAX_FILES` and `MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES` (bound the fallback dir only), and save-on-expire with no dir now saves under the state dir.

### Added

- **Durable writes: `mutate --durable` (MCP `mutate(durable=true)`) replies only once the write is on disk (#314).** With `MEMNET_PERSIST=full` on the serve, the batch is applied, the session lock is released, and the session's live base is saved at once (tmp, fsync, rename, fsync(dir), then the MANIFEST); the reply comes after that commit, skipping the save gap and backoff. Durable writes to one session that wait together share one save (group commit), and none is confirmed before its save is on disk. With persist off it refuses `durable_unavailable|persist_off` and writes nothing. When the save cannot be confirmed (`oversize`, an errno such as `ENOSPC`, `timeout`, `session_gone`) the reply is `@ERR: durable_failed|<code>` with `ok=0 fail=1`: the batch is applied in RAM, not confirmed on disk. The default is unchanged: without `--durable` a reply still means applied in RAM. A real-serve test sends N one-row durable mutates, sends `kill -9` straight after the last ack and restarts: all N rows are back for N=3 and N=50, the cases where the issue's gate run lost writes. Docs: `docs/operations/live-persist.md` (Durable acknowledgement). Tests: `tests/test_durable_writes.py`.
- **The expire-snapshot folder has a bound (#322).** After each expire-save and evict-save the engine deletes the oldest `<sid>.snap` files (by modification time) until the snapshot dir holds at most `MEMNET_EXPIRE_SNAPSHOT_MAX_FILES` files and `MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES` bytes (`0` is no bound). The `<MEMNET_STATE_DIR>/expire-snapshots` fallback defaults to 100000 files and 10 GiB. A dir you set with `MEMNET_EXPIRE_SNAPSHOT_DIR` or `MEMNET_SNAPSHOT_DIR` has no bound unless you set one, so nothing you already keep there is deleted on upgrade. The file just written and a snapshot that a reload or `session load --session` is reading are never deleted, and only `<sid>.snap` names are touched. Each prune warns `@WRN: expire_snap_pruned|<n> files <bytes> bytes` with no session id or path. A negative or non-integer value refuses `config_conflict`. Docs: `docs/operations/live-persist.md`, `docs/cap-contract.md`, README. Tests: `tests/test_expire_snapshot_cap.py`.
- **`MEMNET_RELOAD_EXPIRED=1`: an expired session comes back on its next use, under the same id (#314).** A read or write on an id whose expire snapshot exists loads it first, as `session load --session <sid>` would (fresh TTL, `@WRN: session_reloaded|expire_snap`), instead of refusing `session_expired|snap_available`. `session close` then removes that snapshot, so a closed id stays closed. Off by default; with no snapshot the refusals are as before.

### Changed

- **Save-on-expire with no snapshot dir now saves under the state dir instead of dropping the session (#314).** With `MEMNET_SAVE_ON_EXPIRE` on and neither `MEMNET_EXPIRE_SNAPSHOT_DIR` nor `MEMNET_SNAPSHOT_DIR` set, an expiring session was dropped with only `@WRN: save_on_expire_no_dir`. The snapshot dir is now `<MEMNET_STATE_DIR>/expire-snapshots` (default `~/.local/state/memnet/expire-snapshots`), so `session load --session` and reload on use find it. As with any set dir, a full session cap then evicts the least-recently-touched session to that dir instead of refusing `limit_exceeded`, and `serve_status` reports `expire_snapshot_dir_set` true. A serve with save-on-expire off, or with a dir set, is unchanged.
- **A serve with save-on-expire on and no snapshot dir set now evicts at the session cap (#318).** This follows from the entry above: before #314 such a serve refused the next `session open` or `session load` at `MEMNET_MAX_SESSIONS` with `limit_exceeded`; it now saves the least-recently-touched saveable session to `<MEMNET_STATE_DIR>/expire-snapshots` and drops it. That folder had no size or count limit (#322 adds one). It keeps one file per expired or evicted session id (a later save of the same id overwrites it), and the engine removes a file only on `session close` with `MEMNET_RELOAD_EXPIRED` on (since #322, also when the folder is over its bound). To keep the old refusal, turn save-on-expire off. To keep the files elsewhere, set `MEMNET_EXPIRE_SNAPSHOT_DIR`. `docs/operations/live-persist.md` and `docs/cap-contract.md` now say so.
- **`@WRN: save_on_expire_no_dir` is gone (#319).** Save-on-expire always has a directory since #314, so the warning could no longer fire.

- **#191 (LAN MCP front) is closed as done by the product gateway.** `docs/operations/memnet-lan-mcp-front.md` and its case study said the front was invent-only and should not ship, though `memnet-mcp --transport gateway` (0.19.20, #203, MN-REQ-06.12) already routes each session to its one owning serve. The doc now says the gateway is the shipped cut, maps each #191 question to what the gateway does, and names what it does not do: agent MCP tools that route by session, same-sid relocate between backends, a shared owner file across gateways, and a token on the gateway→serve hop. Indexes, the roadmap and the MN-REQ-06.9 doc text say the same. Model flags are unchanged: the gateway part stays `implemented=true` and the parent catalogue `inventOnly=true`. The 0.19.x invent-only entries below are kept as history.
- **SysML v2 text export and round-trip are SysMLEdge's, not MemNet's (#66).** MN-REQ-11.1, 11.2, 11.3 and 11.5 keep their ids, but `requirements.sysml` now allocates them to SysMLEdge: MemNet does not generate SysML v2 text, and its pin-map export stays shaped GQL (`export pin-map` / `export_pin_map`, MN-REQ-11.4 and 11.13). MN-REQ-12.7, `behaviour.sysml`, `deploy.sysml`, the export docstrings, `README.md`, `docs/LLM-GUIDE.md`, `docs/operations/multi-agent-sessions.md`, `parts/README.md` and the memnet-reference skill say the same. No engine or wire change.
- **The model no longer says neighbourhood reserve is unshipped (#67).** NeighbourhoodReserve (RSV, MN-REQ-12.13) has shipped since 0.4.4, but `behaviour.sysml` (`EvOverlapScopeForbidden`, `ParentTaskLifecycle`, `workerApplyingScopedMutate`), `verify.sysml` (MN-VER-12-S13), `deploy.sysml` (`WorkerPool`), `connections.sysml` (the handoff `lease` field) and the multitask case study still said it was not. They now say it is shipped and optional: an overlapping reserve is refused with `reserve_conflict`, and a mutate on ids another `llm_id` holds is refused with `reserved` or `no_llm_id`. `WorkerPool` also stops saying Path-B ingest is unshipped. No engine or wire change. Tests: `tests/test_sysml_reserve_shipped.py`.
- **`session_open` says plainly when its seed rolled back and left the session empty (#17).** `session_open` commits `seed_lines` as one batch, so one refused line (most often an `@EDG` or GQL relation outside the default vocabulary with `allow_new_relation` left off) commits none of it, LAW01 to LAW05 included, and the new session stays open with no rows. The reply already failed with `exit_code != 0`, but the engine's own lines were easy for a tool loop to miss. Its first error is now `@ERR: seed_rolled_back|session=<id> rows=0 cause=<code>`; when the cause is `unknown_relation` and the flag was off, the line also names the relation and ends `fix=allow_new_relation=true`. The engine's own errors follow unchanged. The default stays `allow_new_relation=False`, and `mutate`, `add` and the CLI are unchanged. `docs/LLM-GUIDE.md` and the mcp-memnet tool reference list the new code. Tests: `tests/test_mcp.py`.

## [0.21.4] - 2026-12-11

Upgrading from 0.21.3: this is a performance-only cut. Writes while a session holds a `:bind` edge with ports, or an edge with `carries` or `wire`, are fast again; the application notes also now say those edges work on 0.21.3. There is no new verb, no new environment variable, no default change and no change to how you use MemNet. Snapshots, refusals and messages are unchanged, and the on-disk format is the same as 0.21.3, so rolling back to 0.21.3 is safe. The 0.21.3 caveat still applies: rolling back to 0.21.2 is not safe for a session that holds such edges. Restart the server to pick up the change.

### Changed

- **Circuit application notes no longer call `:bind` edges broken.** The circuit schematic note (section 3), the nodal analysis note and the inverting amplifier case study said that a `:bind` edge with ports could not be saved, which was true on 0.21.2 and fixed in 0.21.3 (#306). They now say the edges commit, save and load on 0.21.3, keep the 0.21.2 error as a sign of an older server, and the case study's `pin_map` output shows `carries` as a real run returns it. Checked by running each note's write lines on a live 0.21.3 `memnet serve`.

### Fixed

- **Writes stay fast in a session that holds bind ports, `carries` or `wire`.** On 0.21.3 the write-time byte ledger gave up while any edge held one of the four optional EDG keys, so every write re-emitted the whole session: one write took 2.6 ms at 500 rows, 9.3 ms at 2,000 and 105 ms at 20,000, against about 0.13 ms without such an edge. The ledger now counts these keys as the snapshot writes them (one column each in first-seen order, each row's value once, the trailing escape on the column that ends the line), so the same writes take 0.13 to 0.2 ms at every size, and a `memnet mutate` call on a 20,000-row session drops from 102 ms to 0.5 ms. Snapshot bytes, refusals and messages are unchanged. Tests: `tests/test_session_bytes_bind_edge_keys.py`.

## [0.21.3] - 2026-12-11

Upgrading from 0.21.2: this is a bug-fix, docs and test cut. A `:bind` edge with `fromPort` / `toPort`, and `carries` or `wire` on any relationship, now commit, save and load; on 0.21.2 mutate refused them with `snapshot_unsaveable`. There is no new verb and no change to how you use MemNet. A snapshot with none of the four optional EDG keys is byte-identical to one 0.21.2 writes. Once a session holds a `:bind` edge with ports, or an edge with `carries` or `wire`, its saved snapshot, checkpoint and persisted base carry the widened `SCHEMA EDG` line, which 0.21.2 refuses with `FIELD_COUNT`. Rolling back to 0.21.2 after such edges were written is therefore not safe for those sessions; sessions without them stay readable by 0.21.2. While a session holds such an edge, each write takes the full byte check instead of the incremental ledger, so write latency is higher for that session. The other changes are documentation and tests: the README gains test-run notes and a corrected mutate reply line (#305), the agent playbooks are reviewed so agents can execute them (#304), and the kill -9 restore test keeps its every-tick persist cadence so it no longer flakes (#307).

### Fixed

- **A `:bind` edge with `fromPort` / `toPort` now commits, saves and loads.** On 0.21.2, mutate refused it with `snapshot_unsaveable|EDG nick=<id> field=src_port fixed_tag extra`. The engine stores the ports as `src_port` / `dist_port` on the EDG row, and the fixed EDG SCHEMA had no such columns, so save could not write them and mutate refused the write first. `carries` and `wire` on any relationship failed the same way. These four keys are now optional EDG columns. Save names the ones some row holds after the seven fixed EDG fields, each once however many rows hold it (`SCHEMA EDG ; fields=id src relation dist at attrs recycle src_port dist_port carries`). Load reads them back, so `pin_map` shows `[:bind {fromPort: 'p', toPort: 'a'}]` after a reload. They do not count toward `MEMNET_MAX_FIELDS`. Any other key on an EDG, LAW or PROXY row still fails closed. A snapshot with none of the four keys is byte-identical to one 0.21.2 writes. A 0.21.2 reader refuses a snapshot that holds them (`FIELD_COUNT`) instead of dropping the ports. While a session holds one of these keys, the write-time byte check takes the full path instead of the incremental ledger. Tests: `tests/test_bind_edge_persist.py`.

## [0.21.2] - 2026-12-02

Upgrading from 0.21.1: this is a bug-fix and speed release. The write-time byte budget is now exact for values with whitespace at the ends, and a delete that would leave a row over the line cap is refused at mutate time. A write that widens a tag is faster (100 ms down to 6.8 ms on a 20,000-row tag), and `session copy` holds the source lock about half as long (211 ms down to 100 ms at 119,300 rows). There is no format bump: 0.21.1 readers load the same snapshots.

### Changed

- **`session copy` holds the source lock about half as long.** The copy used to clone the source's byte ledger and stale index while it held the source lock, and writes to the source waited for both clones. The copy still syncs the ledger and settles the stale index under the lock, together with the row capture. It now clones both after it releases the lock. Every change to either one first bumps a counter on the row table. The copy keeps the clones only if the counter has not moved since the capture. If it moved, a write landed during the clones. The copy then captures the source once more and clones under the lock, as before. The copy is still the source at one instant. If that second capture is refused (the source was closed, expired, or its ACL changed), the copy keeps its first capture and builds its write state from its own rows. A new concurrency test runs two writers against 32 copies. Each write is one two-line mutate (a node and an edge). Every copy must hold both lines of a write or neither, and its ledger and stale index must equal a fresh build of its rows. Seven mutants of the counter and the second capture each fail it. Measured on the dev box (in-process, before and after interleaved, 3 copies per process, corpora unchanged), at 119,300 rows (n=15): the lock is held for 100 ms at p50 instead of 211 ms (p95 173 vs 256). A write issued during the copy waits 98 ms instead of 208 ms. At 3,310 rows (n=21) the hold is 1.3 ms instead of 2.5 ms. What remains under the lock is the row capture. Copy total time does not change for an idle source (2,160 vs 2,200 ms at p50 at 119,300 rows; at 3,310 rows the ranges overlap). A copy whose clone a write overtakes captures twice, so it takes about 150 ms longer than before (2,399 vs 2,249 ms at p50 at 119,300 rows). Tests: `tests/test_session_copy_one_instant.py`.
- **A write that widens a tag no longer re-emits every row of that tag.** When a write changed the columns a tag emits, mutate re-emitted every row of the tag to check the line cap. The byte ledger now keeps a width index for each tag. It counts how many rows without undeclared keys have each line width, with and without the trailing escape of the last declared column. Mutate takes the longest such line from the index and emits only the rows that hold undeclared keys, which number at most `MEMNET_MAX_FIELDS` per tag. If a row may not fit, or the index cannot tell, the full re-measure runs as before and names the row. Refusals and their messages are unchanged. A seeded fuzz drives widening, narrowing, renames, deletes and refused batches across a reload and a copy at a 120-byte line cap. Every reply equals the full re-measure's. `MEMNET_DEBUG_SESSION_BYTES=1` runs both checks and asserts that they agree. On the dev box (in-process, 30 one-row writes per run, each adding a new undeclared key, 7 runs per side interleaved), a widening write on a 20,000-row tag takes 6.8 ms at p50, against 100 ms before. The run p50s were 6.7 to 6.8 ms, against 96 to 106 ms. The check itself takes 0.23 ms instead of 92 ms. The rest of the write is mostly the GQL parse. Writes that do not widen show no measurable difference. Loading 20,000 rows takes about 6% longer at the median, with overlapping ranges. Tests: `tests/test_line_cap_widening_incremental.py`.

### Fixed

- **A mutate batch that deletes rows now runs the line-cap check.** Deleting the last row that holds an undeclared key removes a column from every row of its tag. A row whose last declared value ends in whitespace then needs a `\xHH` escape, and its line could pass `MEMNET_MAX_LINE_BYTES` by a few bytes. A delete-only batch skipped the check, so mutate accepted it and the next save refused `snapshot_unsaveable`. Mutate now checks after the delete is applied, with the same width index as a widening write, and refuses with `limit_exceeded` `line_bytes|n/cap <TAG> nick=<id>`. The batch rolls back. A delete that leaves every row within the cap is accepted as before, and a batch that only deletes still never meets the session byte budget (MN-REQ-14.11). `session delete` and prune already ran the check. The snapshot format is unchanged.
- **`MemStore.load_copied_rows` refuses a store that is not empty.** Session copy indexes the source's rows into a new store in one bulk pass. That pass appends to the write order and overwrites each tag's key counts, so it assumed an empty target and silently corrupted a populated one. It now raises `store_not_empty` before it changes anything. Empty means no rows and no row-derived index. A store whose rows were all deleted is empty. Its id high-water marks and next sequence number survive deletes by design, and the bulk pass only raises them. Session copy is the only caller and always passes a new store, so its behaviour does not change. Copy time at 3,310 rows is unchanged. Tests: `tests/test_load_copied_rows_guard.py`.
- **The write-time byte budget counts edge escapes exactly, without a full walk.** Snapshot emit writes whitespace at the ends of a record line as `\xHH` or `\uHHHH`, so a trailing space costs 4 bytes. Two cases were wrong. First, after a load, the byte ledger could undercount. When two rows hold the same undeclared key, save declares that key once per row (`SCHEMA PRT ; fields=id name role xx xx`). The ledger counted declared columns as a set, so it lost the repeat and dropped the escape bytes of the column that ends the line. Mutate could then accept a write a few bytes over `MEMNET_MAX_SESSION_BYTES`. In a seeded fuzz (600 sessions, 6,087 accepted writes), 777 reloads gave a total below the saved bytes. Second, when an undeclared key ended a tag's line and one of its values ended in whitespace, the budget check re-emitted every row on each write. 2,636 of those 6,087 writes took that path. The ledger now counts declared columns with repeats. It also keeps, for each row that holds undeclared keys, the last such key and the escape bytes of those values. It finds the column save writes last from the write order of those rows, which number at most `MEMNET_MAX_FIELDS` per tag. Every write in the fuzz now matches the saved bytes, and none walks the session. Refusals, replies and the snapshot format are unchanged. On the dev box (in-process, 20,000 `PRT` rows whose line ends in an undeclared `zz: 'z '`, 30 one-row writes per run, 5 runs per side interleaved), a write takes 0.52 ms at the median, against 72 ms before. The run medians were 0.52 to 0.54 ms, against 70 to 74 ms. Tests: `tests/test_session_bytes_edge_whitespace.py`.

## [0.21.1] - 2026-12-02

### Fixed

- **Snapshot emit keeps whitespace at the ends of a record line.** Load strips each snapshot line, so a space, tab, U+00A0, U+3000 or other whitespace at the start of the first value or the end of the last value was lost on reload. Mutate accepts such values, so `session save`, `session copy`, live persist, checkpoint and expiry or eviction saves refused the session `snapshot_unsaveable … field=<name>`. Emit now escapes leading and trailing whitespace that the loader would strip, using the existing `\xHH` and `\uHHHH` escapes. 0.21.0 readers already decode them, so there is no format bump. Whitespace inside a line is not escaped, and characters that already had an escape keep it. A session that already saved emits identical bytes. A session that used to refuse `snapshot_unsaveable` on edge whitespace now saves, and its reload has the original values. The line cap and the session byte budget count the escape bytes, so mutate refuses a write whose escaped line would exceed the line cap. When an undeclared key ends a tag's line and one of its values ends in whitespace, the write-time budget check counts the whole session instead of using the byte ledger. Tests: `tests/test_snapshot_edge_whitespace.py`.
- **Mutate refuses a write that widens a tag past the line cap.** An undeclared key on one row adds a column to every row of that tag in the snapshot, and an empty column still costs one `|` byte. Mutate used to measure only the rows it wrote and their edges. A row already at `MEMNET_MAX_LINE_BYTES` could then go over when another row of its tag gained a key. The write was accepted, and save later refused the session `snapshot_unsaveable … limit_exceeded line_bytes|201/200`. Mutate now measures every row of a tag whose snapshot columns changed, and refuses the write `limit_exceeded line_bytes|<n>/<max> <TAG> nick=<row>`, naming the row that would overflow (on the wire: `@ERR: limit_exceeded|line_bytes <n>/<max> <TAG> nick=<row>`). The batch is rolled back and the session stays saveable. Snapshot import and CLI delete and prune use the same check. A delete that only shrinks lines is never refused. The cap and the snapshot format are unchanged. A write that changes a tag's columns costs one pass over that tag's rows. Other writes add one comparison per tag. Tests: `tests/test_line_cap_widening.py`.

### Changed

- **`session save`, live persist, checkpoint and `session copy` no longer parse their snapshot back.** Every save path used to emit the snapshot and then parse every record line back to compare it with the session. After the two fixes above, every accepted write leaves the session saveable, so that re-parse only repeated what the write path already guarantees. The save paths now keep these checks: the header lines (ACL, `#@LIM:`, SCHEMA) reload as the session's, every record line fits `MEMNET_MAX_LINE_BYTES`, a value on a long line fits `MEMNET_MAX_VALUE_BYTES`, and the byte budget. A failure still refuses `snapshot_unsaveable` naming the row, and a failed copy still registers nothing. Replies, file bytes and the snapshot format are unchanged. A new CI property test drives `mutate` with whitespace, separators and escapes, and checks that the emitted snapshot parses back to the stored values. It fails if the codec loses data. Set `MEMNET_DEBUG_SNAPSHOT_VERIFY=1` on the serve to run the full re-parse again on every save path. Off by default. On the dev box (127.0.0.1 serve, before and after interleaved, two rounds of 9 runs per side at 3,310 rows and 5 at 119,300), the p50 changes are as follows. `session save` of 3,310 rows takes 28 and 31 ms instead of 64 ms. `session copy` of 3,310 rows takes 48 and 53 ms instead of 83 and 88 ms. At 119,300 rows under raised caps (stress), save takes 1.25 and 1.27 s instead of 2.7 and 2.8 s, and copy takes 2.5 and 2.6 s instead of 3.9 and 4.3 s. Emit and the copy build are now the largest parts. Tests: `tests/test_snapshot_codec_property.py`, `tests/test_snapshot_reload_debug.py`.
- **Faster `session copy` on large sessions.** Replies, refusals and the copy's contents are unchanged. The copy used to rebuild its byte ledger and stale index from every row after the build. It now takes both from the source under the source lock, where the source already holds them for the same rows. It falls back to the rebuild when the source's ledger is not valid or its stale index needs a full build. The cyclic GC is paused once from the build until the copy is registered, and the final freeze collects once. A field-by-field test checks that the taken state equals a fresh rebuild. Later write-time budget and line checks on the copy therefore refuse exactly as before. On the dev box (127.0.0.1 serve, before and after interleaved, two rounds of 5 copies per side), a 119,300-row session under raised caps (stress) copies in 4.8 s and 4.3 s at p50, against 6.2 s and 5.6 s before. The ranges do not overlap. A 3,310-row session shows no measurable difference: 94 and 88 ms at p50, against 115 and 103 ms, with overlapping ranges over 9 copies per side. The source lock is held longer: about 230 ms instead of 120 ms at 119,300 rows, and about 2 ms at 3,310 rows. The reload check is now about two thirds of the copy. Tests: `tests/test_session_copy_write_state.py`.
- **Upgrading from 0.21.0: save and copy take about half the time.** Values with whitespace at the ends of a line now save. Mutate refuses a write that would widen a tag past the line cap. The snapshot format is unchanged, and 0.21.0 readers decode the new escapes. `MEMNET_DEBUG_SNAPSHOT_VERIFY=1` restores the full re-parse on every save path and is off by default. The bullets above give each change against the one before it. Against 827e2e9 (0.21.0 plus the docs change), on the same dev box with a 127.0.0.1 serve, the times over two rounds are as follows. A copy of 3,310 rows takes 53.5 and 53.8 ms instead of 107.7 and 110.1 ms. A copy of 119,300 rows under raised caps takes 2731 and 2856 ms instead of 5609 and 5903 ms. A save of 3,310 rows takes 30.5 and 33.1 ms instead of 65.9 and 76.1 ms. A save of 119,300 rows takes 1339 and 1442 ms instead of 2813 and 3272 ms.
- **Docs for 0.21.0.** README restructured (what it is, install, quickstart, core concepts, reference, configuration, contributing, licence) with a quickstart checked against a live serve; PROXY nodes, `session copy` and live persist save spacing documented in the README, `docs/LLM-GUIDE.md` (new "Session copy" section) and `parts/memnet-mcp/README.md`; `.env.example` gains the persist family and other server variables; current-version facts set to 0.21.0 in docs and vendored skills. No code change.

## [0.21.0] - 2026-11-30

### Added

- **`session copy --from <sid>`** (MN-REQ-01.11; MN-VER-01-S06) — new CLI and serve verb, plus the MCP tool `session_copy(session, caller)`. It registers a new session id that holds an exact in-memory copy of a live session, so a client can switch to a checked side session without uploading the graph again. The copy keeps the source's hids, nicknames, write order, id high-water, property order, relations, tag map, cap overrides, product label and ACL (bind included). `pin_map`, `find` and `walk` on the copy return the same rows in the same order as the source. The copy is built from the graph in memory, not through snapshot text, because save-then-load writes properties in SCHEMA order and changes read order. The copy gets a fresh TTL from the source's `ttl_minutes` and empty neighbourhood reserves. After the copy, the two sessions are independent. No file is written. The source is not touched: its TTL does not slide, and its `modified_at`, eviction marks and expiry stay as they were. A missing source is refused `session_not_found`, and an overdue source is refused `session_expired` and left in place. The copy is checked with the same reload check as `session save` before it is registered. If the check fails, nothing is registered and the session slot is released. At the session cap, the cap never evicts the source: another session is evicted, or the copy is refused `limit_exceeded`. With ACL on, the caller needs `pin_map` on the source (`acl_who`, `acl_denied`, `acl_forbidden`). Reply: `@SESSION: <new id>|<expires_at>|<ttl_minutes>`, then `@STAT: copied|<rows>|-`, `@STAT: nodes|<n>|-` and `@STAT: edges|<n>|-`, plus `MEMNET_SESSION=<new id>` on stderr. The source id is never echoed. Serve retry treats the verb as a write and never replays it. The product gateway checks ownership on `--from` and records the new id as owned by the caller. Under `MEMNET_PERSIST=full` the copy is saved on the next worker pass, as a new session. On the dev box (127.0.0.1 serve, median of 7), a copy of a 3,310-row session takes 119 ms (range 106–158 ms) and holds the source lock for about 2 ms. A 119,300-row session under raised caps takes 6.3 s (range 6.0–7.6 s). About half the time is the reload check.

### Changed

- **Live persist save spacing** (MN-REQ-06.20 (16); MN-VER-06-S24) — only with `MEMNET_PERSIST=full`; `off` is unchanged. After a successful save, a session is not saved again until `MEMNET_PERSIST_SAVE_GAP_FACTOR` (k, default 99) times that save's duration has passed (emit plus file steps, as a float). A session that stays dirty now costs the worker about 1/(1+k) of its time (1% at 99) instead of one save per `MEMNET_PERSIST_INTERVAL_MS`, so the GIL stalls that raised other requests' p99 while a session was being saved come at most once per k x save on a busy session instead of every tick. The first save of a session is not delayed, failure backoff is unchanged, and SIGTERM / SIGINT drain and `flush_all` still save every dirty session at once. The trade is durability: a session that keeps changing reaches its live base up to k x its last save late (about 8 s for an 80 ms save, minutes for a session of seconds per save), so a `kill -9` can lose that much, and large sessions will show `persist_lag` / `lag_alert` (thresholds unchanged). While a session waits for its gap (or its lock was busy), the `STATE.json` heartbeat stays at the start of the pass that last saved it, so an `admin checkpoint` taken during the wait still wins on restart and keeps the write. `0` restores the old every-tick cadence; a negative or non-integer value stops the serve at start with `config_conflict`. Benchmark harness: `scripts/bench_persist/`. Operations: `docs/operations/live-persist.md` (Save spacing).

## [0.20.10] - 2026-11-29

### Added

- **Per-verb usage counters** (MN-REQ-06.21) — process-lifetime, in-memory, counts only. Every command is counted once by op (`mutate`, `session save`, `query pin-map`, ...): on `memnet serve` from the request trace, and in-process CLI and in-process MCP from `run_argv`; under `MEMNET_MCP_TRANSPORT=tcp` the serve counts, not the MCP client. Per op: calls, errors (outcome not `ok`), rows touched (measured only, `null` when none) and a `server_ms` histogram (`le_1` … `le_5000`, `gt_5000`). Shown as a `verbs` object on `admin usage-report` (still admin-gated) and on MCP `serve_status` (serve totals via the new peek-only `session verb-usage` when TCP serve is up). No session ids, payload text or paths. The request log `nodes_touched` field is now filled when measured (store writes, snapshot load/save rows, records in read replies; `null` when unmeasured). New `VerbUsageTally` part, `memnet.verb_usage` module and MN-VER-06-S23; MN-REQ-06.11 notes the `verbs` block.
- **Live persist worker, stage 1** (MN-REQ-06.20) — opt-in; off by default, and off changes nothing (no thread, no files, no signal handler, the same `serve_status` output). With `MEMNET_PERSIST=full`, `memnet serve` (TCP or `--ipc`) runs a `memnet-persist` thread that keeps, for every session of up to `MEMNET_PERSIST_FULL_MAX_ROWS` (20,000) rows, a file under `<MEMNET_STATE_DIR>/live/<session>/` that is byte-identical to `session save` of the session, plus a `MANIFEST.json` naming it and a `STATE.json` heartbeat. It checks every `MEMNET_PERSIST_INTERVAL_MS` (1000) for sessions whose rows or header changed (clock-only changes at most every `MEMNET_PERSIST_META_S`, 60 s), takes the session lock only to copy the session, and saves off the lock: tmp file, fsync, rename, fsync of the directory, files 0600 in 0700 dirs. A reply still means "applied in RAM". A full disk or I/O error (or a session `session save` would refuse) never refuses a write: the previous files stay, the worker retries with backoff from 1 s to 60 s and catches up when the fault clears. Closing, expiring or evicting a session deletes its live dir; a larger session gets a `"skipped":"oversize"` MANIFEST and stays covered by checkpoint. SIGTERM or SIGINT now drains (new requests get `serve_draining`, in-flight ones get up to `MEMNET_UPGRADE_DRAIN_WAIT_S`), saves every changed session and exits 0; a second signal exits at once. `session expire-status` (and the MCP `serve_status` key `persist`) adds `@STAT: persist`, `persist_flush` and `persist_health` lines, counts only. An invalid `MEMNET_PERSIST*` value stops the serve at start with `config_conflict`. A dir left by a session that is not restored is renamed `<session>.stale.<stamp>`, never deleted (see restart restore from live below). Measured on the dev box (fresh process, median of 7): the session lock is held 2.6 ms, 26 ms and 0.48 s to copy 3,510, 35,100 and 351,000 rows, against 63 ms, 0.63 s and 8.1 s for the save, and a `pin_map` on the same session during a save answers in about 1 ms (52 ms, 0.60 s and 7.1 s when the lock is held for the whole save, as checkpoint does). The save competes for the Python GIL: with a 3,510-row or 35,100-row session saved continuously, a small `pin_map` on another session keeps its median (2.0 ms) but its p99 goes from 4 ms to 22 ms and 29 ms. Operations: `docs/operations/live-persist.md` (systemd `TimeoutStopSec` at least the drain wait plus 10 s). A delta log and compaction (stage 2) are planned, not approved.
- **Restart restore from the live dir** (MN-REQ-06.17 (13), MN-REQ-06.20; MN-VER-06-S22) — only with `MEMNET_PERSIST=full`; with `off`, or with no live dir on disk, start-up output and files are byte-identical to before (golden run against the previous build). Start-up now reads `<MEMNET_STATE_DIR>/live/` before the persist worker starts. When `live/STATE.json` is complete and its heartbeat is at or after the newest valid checkpoint or upgrade set, live is authoritative: each session with a valid live dir is restored from its base with its id, ACL, limits, clocks and product, and a session with no live dir is not brought back, so a session closed after the last checkpoint stays closed. Oversize sessions come from their set row. Otherwise the newest set is restored as before and each session whose live dir is at least as new as that set is taken from live instead; older live dirs are renamed `<session>.stale.<stamp>`. A live dir with a bad MANIFEST, a checksum mismatch, a missing or unloadable base is renamed `<session>.failed.<stamp>` and that session falls back to its set row, with `@WARN: restore_fallback|live|<code>`. Start-up prints `@STAT: restore_source|live|<heartbeat>` when live is authoritative and `@STAT: restore_live|ok|<n>|fallback|<m>|stale|<k>`; no line names a session, and `upgrade-restore.json` gains a `live` object. Nothing under `live/` is deleted; `.stale` and `.failed` dirs stay until an operator removes them. A start that dies part-way through restore converges on the next start. Sessions restored from their own base are not rewritten by the worker. The worker's `STATE.json` heartbeat now names the start of its last finished pass, MANIFEST `updated` the capture time (both with microseconds), and the MANIFEST records the session product. After `kill -9` the next start has each session's last persisted base. Rollback: run `admin checkpoint` before stopping; 0.20.8 ignores `live/` and restores the checkpoint, and a later roll-forward treats the older live dirs as stale (docs/operations/safe-upgrade.md, live-persist.md, backup.md).
- **Request log wire times** — opt-in `MEMNET_REQUEST_LOG` lines gain two keys at the end: `recv_ms` (from the start of the frame header read, or for a kept-alive socket from when the next frame is ready, to the end of the body read) and `send_ms` (time in the reply `sendall`; the kernel accepting the bytes, so about `0` for a small reply and close to the transfer time for a reply larger than the send buffer). Existing keys and their values are unchanged, and so are replies. A live log can now tell a slow upload or a slow reader apart from engine time. `server_ms` already stopped after the reply send and still does; `docs/operations/request-log.md` now says so. Cost: two clock reads around every serve reply send, about 0.25 µs per request on this box, plus about 0.8 µs per line written when the log is on; a 3,000-request keep-alive `version` A/B over loopback (7 interleaved rounds) shows no difference within noise (median 289 µs before, 280 µs after with the log off).

### Changed

- **Faster relationship ends on big sessions** — no change to replies, ids, files or exit codes. `MATCH (a:TAG {qname: '...'})` ends (SysMLEdge reproject sends one pair per edge) read every row of the tag on every end, so an edge batch cost grew with the session's row count. `MemStore.match_nodes` now reads a per-(label, property) value index, built the second time a label and property are asked before the next write and dropped whole on that write; the same rows reach the rank sort in the same order as before, and the `id`, no-label and no-property lookups are unchanged. Reproject replays of the real wires on the dev box (in-process, median of 7 interleaved runs, pinned to 2 cores, same interpreter): commit 715 → 520 ms (sysmledge), 1,081 → 616 ms (endleaf), 502 → 380 ms (foam) and 7,475 → 1,398 ms on a 9,505-node / 13,188-edge synthetic desk; `match_nodes` falls from 29–67% of profiled time to about 3%, and every reply is identical, including the synthetic desk's 31 refused batches. GQL parse is now the largest cost.
- **Groundwork for saving a session off its lock** — no change to replies, ids, files or exit codes. New internal `snapshot.capture_view(ss)` copies what a snapshot save reads (rows in write order, each with its own copy of the fields, plus the SCHEMA map, relations, ACL, session clocks and limits, caps, id high-water marks and live nicknames) while the caller holds the session lock; `snapshot_text_from_view(view)` then emits it with the same checks, order, errors and messages as `session save` (schema-drop warnings, reload check, byte budget) and returns the exact bytes `session save` would have written at the capture. Later writes to the session, including in-place renames, do not reach the copy. The live persist worker above uses it. `session save`, checkpoint, upgrade, expire-save and cap-eviction saves now run through the same single emission function. On this box (fresh process, median of 5) capture takes 1.3 ms, 23 ms and 0.46 s at 3,510, 35,100 and 351,000 rows, and the emit from it 51 ms, 0.58 s and 7.1 s, about what `session save` takes; `session save` itself is unchanged within noise (351,000 rows, n=7 interleaved: 7.47 s before, 7.55 s after, same minimum). Internal check `MemStore.verify_indexes()` (tests and debugging only) also reports when `write_order` is not the row-table order; random write scripts (refused batches, bypass rollback, rename, merge, delete, re-create) keep the two equal.

### Fixed

- **A refused update batch with an id rename now rolls back completely** (MN-REQ-14.3 (7); MN-VER-14-S03) — present since at least 0.20.8. Two cases left part of a refused batch applied. (a) Undoing `SET n.id = ...` renamed the row back through the user-facing rename check, which accepts only `[A-Za-z_][A-Za-z0-9_]*`; a row whose id CREATE or load had accepted (for example `p-1`) could not be renamed back, so the undo stopped part-way: earlier writes in the batch stayed, the error read `invalid_id` instead of the real refusal (for example `limit_exceeded|line_bytes`), `write_order` could part from the row table, and the session could become unsaveable. (b) `SET n.id = X, n.merge = true` with no row `X` is a plain rename, but the undo treated it as a merge and never renamed the row back; with an earlier rename in the same batch the undo then stopped on `id_occupied` and kept the whole batch. Now the mutate gate keeps a copy of every stored row before the batch first changes or deletes it (including the edges a merge retargets), and a refusal deletes the rows the batch added and puts those copies back without any id check. The refusal is always the real cause, and rows, ids, nicknames, row order, relations, indexes and the byte ledger are as before the batch. As before, only the `#@IDHW:` high-water line may differ, because a refused batch's ids stay burnt. Accepted batches, replies, ids, exit codes and snapshot files are unchanged. No format change: 0.20.8 reads the same files. If an undo step itself ever failed (a defect, not a refusal), the remaining steps still run, the indexes are rebuilt from the rows, and the call is refused `@ERR: internal|rollback_incomplete|<code>…`. Tests: `tests/test_batch_rollback.py` (cases, CLI `update`, a seeded fuzz of renames to and from such ids, merges onto free and occupied ids, repeated renames, swaps, deletes and relation edits); the three strict xfails in `tests/test_order_invariant.py` now pass.

## [0.20.9] - 2026-11-29

### Breaking

- **User tag named `PROXY`.** `PROXY` is now a fixed one-hop pointer tag. A map file or a 0.20.8 snapshot that declared `SCHEMA PROXY` as a user tag is refused `user_proxy_tag` on `session open`, `session load`, and upgrade restore. Nothing is loaded or remapped; the file is left intact; a failed restore does not leave a half-live session. Migration: rename the user tag (for example to `PROXYH`) in the SCHEMA line and in every row, then open or load on this build. Houses that never defined a `PROXY` tag are unchanged.

### Added

- **One-hop PROXY nodes** (MN-REQ-15). `PROXY` is a new built-in node kind with the fields `id`, `target_session`, `target` and `target_backend`: a pointer from one session to a node in a session, which may be another one. A write needs `target_session` and `target` (non-empty, the id character set) or it is refused `proxy_shape` and nothing is written; the target does not have to exist, and `target_backend` is only a label. `pin_map`, `find` and walks show a PROXY as a plain node and never follow it. The new read `memnet query follow --id <proxy>` (MCP tool `follow_proxy`; the other 30 tools are unchanged) follows one hop: `follow|ok` with the target node, `follow|dangling|reason=target_missing` when the target session is here but the node is not, or `follow|not_reachable` when the target session is not in this serve (not a confirmed delete). A target that is itself a PROXY is returned, not followed. It needs `pin_map` permission on both sessions, and a denial says nothing about the target. The product gateway makes the second hop to the backend its owners map names for the target session (same product only; `target_backend` is never used to route). `housekeep dangling` lists dangling PROXY rows with a reason line and `housekeep stats` adds `dangling_proxies`; the `dangling` count and `prune dangling` stay edges-only. PROXY is orphan-exempt, so `prune orphans` and `prune stale` never delete it either; delete a PROXY yourself with `mutate`. `housekeep dangling` / `housekeep stats` apply the same target `pin_map` ACL as follow: an ACL-protected target is `not_reachable` (never `target_missing`). It is not a cross-session join: other reads stay inside one session. Snapshot format stays 2; a session without PROXY rows saves exactly as before. Rolling back to 0.20.8: a snapshot with no PROXY rows loads; a snapshot that contains PROXY **rows** is refused `unknown_tag` and that whole session is unavailable until you open it on this build again.
- **Change a live session's TTL and size caps** (MN-REQ-05.6) — new CLI verbs `memnet session limits --session S` (read) and `memnet session set-limits --session S [--ttl N] [--max-rows N|default] [--max-bytes N|default]` (write), and MCP tools `session_limits` / `session_set_limits`. Both print `@STAT:` lines for `ttl_minutes`, `expires_at`, `max_rows`, `max_session_bytes` (third field `session` or `process`), `rows` and `session_bytes`. A cap can only be at or below the serve cap (`MEMNET_MAX_ROWS`, `MEMNET_MAX_SESSION_BYTES`); `default` clears it. A cap below current usage refuses `limit_below_usage` and nothing changes: rows are never dropped. Every argument is checked before anything changes (`no_limit`, `bad_ttl`, `bad_limit`). The TTL clock restarts at the call, so the call never makes a session overdue. With the session ACL on, set-limits needs the mutate grant and limits needs pin_map. A cap override is saved in one optional `#@LIM:` snapshot header line, written only when an override is set, so every other snapshot file is byte-identical; checkpoint, upgrade restore, expire-save and cap-eviction keep it. 0.20.8 skips the line and loads the session with the serve caps, so a rollback loses only the tighter cap. Existing verbs, tools and outputs are unchanged. A TTL change no longer races a concurrent read: the sliding renew and set-limits update the TTL and expiry together.

### Changed

- **Faster `memnet` calls to a running serve** — no change to replies, ids or files. The `memnet` console script is now `memnet.serve_client:main` (it was `memnet.cli:main`, which still works). A call forwarded to a running serve no longer imports the full CLI (typer, pydantic, graphglot and the engine): `serve_client` loads only the IPC/TCP client, and `memnet.output` only for the `serve_required` error. The forward decision is the same; anything that runs in this process (`serve`, `version`, `guide`, `examples`, `admin upgrade-verify`, no arguments, `MEMNET_TEST_INLINE` / `MEMNET_SERVE_INTERNAL`) still loads the CLI as before. Measured on this box (fresh process, 15 interleaved runs, median): find, pin-map, typed-walk, follow, mutate and session list against a local `memnet serve --ipc` went from 193–208 ms to 34–45 ms, and the `serve_required` error from 189 to 114 ms; `memnet version` is unchanged (240 → 236 ms).
- **Faster writes of ordinary text** — no change to replies, ids or files. GraphGlot still parses the first statement of each shape, and its verdict is remembered for later statements of the same shape. Before, only string literals made of letters, digits and `_ .:/-` counted as the same shape, so text with a comma, semicolon, `!`, apostrophe or double quote paid a full GraphGlot parse on every line (about 3 ms). Now any single- or double-quoted literal counts, except where GraphGlot could read it differently: a backslash, a line break, a doubled quote (`'a''b'`), a prefix (`x'..'`, `n'..'`, `@'..'`), `'u` inside double quotes (a unicode escape to GraphGlot), or a quote, backtick, `#` or comment start outside the literals. Those lines are still parsed in full each time. A 100-line mutate of punctuated text on a 35k-row session went from 337 ms to 9.0 ms (median of 14 runs, cache cleared first) and to 6.0 ms with the shape already seen; plain text is unchanged (5.7 ms before, 5.8 ms after). `tests/test_gql_shape_cache.py` checks with generated statements that the cache never changes a verdict.
- **Bare `$name` parameters are refused** — a `$ident` in a property map, SET, or WHERE (including `typed_walk` / `query typed-walk --where`) is `@ERR: parameter_unsupported` and writes nothing. Before this cut the same text was stored as the literal `"$name"`. Quoted `'$name'` is still a string. Mixed versions: a 0.20.8-era client sending `$name` to a newer server gets a clean `@ERR` and nothing is written; existing rows that hold literal `"$name"` text still load, match when quoted, patch, and round-trip. MN-REQ-09.2.
- **Faster session save** — no change to replies, ids or files. Save used to emit every record line a second time just to count the session byte budget (MN-REQ-14.11); it now counts the lines it has already written. The check still runs after the reload check, against the same cap (`MEMNET_MAX_SESSION_BYTES`), and a refusal is the same `limit_exceeded` `session_bytes|<n>/<max>` with the same number. Checkpoint, upgrade, expire-save and cap-eviction saves get the same speed-up. Measured on synthetic sessions (median of 7 interleaved runs, base vs this change): `session save` 35k rows 1.03 → 0.75 s, 351k rows 12.5 → 8.8 s; saved files are byte-identical.
- **Faster session load and row writes** — no change to replies, ids or files. Each stored row was indexed with redundant work: a brand-new row was first "unindexed" (it had nothing to remove), every row built a throwaway empty set and counter, and every edge was then unindexed and indexed a second time. The row table now skips the unindex for a new row, looks up its index buckets instead of building them, and re-reads an edge only when the row was edited in place since it was indexed. The indexes, the stale counts and the `@WRN: stale_*` lines are the same as before (tests run the old code beside the new on random write sequences), and a saved snapshot is byte-for-byte the same. Measured on synthetic sessions (median of 7 interleaved runs, base vs this change, x86-64): `session load` of 351,000 rows 15.1 → 12.2 s, 35,100 rows 1.34 → 1.04 s, 3,510 rows 0.24 → 0.21 s; index upkeep per stored edge 25.8 → 19.1 µs. A single mutate at 35,100 rows is unchanged within noise (about 0.8–0.9 ms).
- **Faster mixed write batches and SysML ingest** — no change to replies, ids or files. A relationship end in a mutate batch (`MATCH (a ...), (b ...) CREATE (a)-[..]->(b)`) used to scan every row the same batch creates, so a batch of k lines cost O(k^2); those rows are now indexed once per batch by label and property and looked up directly, with the same matches, the same same-batch-wins rule and the same `cue_conflict` / `not_found` refusals. Measured on a synthetic 10k-row session (median of 7 interleaved runs, base vs this change): a 1000-line batch of 500 node CREATEs plus 500 edges to them 207 → 83 ms (now about 72–86 µs per line from 100 to 1000 lines, where it grew from 96 to 207), 500 lines 67 → 36 ms; `ingest sysml` of `deploy.sysml` (564 nodes, 655 edges) 294 → 167 ms. Node-only batches and edges between stored nodes are unchanged within noise.
- **Faster session load and restore** — no change to replies, ids or files. `session load`, upgrade and restart restore, and checkpoint-verify used to insert snapshot rows one at a time through the write path. Each insert re-counted the session rows, looked up both edge ends by nickname and updated every index for that one row. Now one pass checks the caps and relations and resolves each edge end against the rows before it (the same rule as before, so forward references and repeated nicknames resolve exactly as they did), and then every index is built once. A file the old path would refuse (row or LAW cap, unknown or invalid relation) is loaded the old way, so it gets the same error at the same row and nothing is registered. Tests compare the full store state and the saved bytes with the old path; saves of the 1k/10k/100k synthetic sessions are byte-identical. Measured on synthetic sessions (cold process, median of 7, before the per-row index upkeep change above vs this change): load 13.1 → 9.9 s at 351k rows, 1.12 → 0.71 s at 35k, 188 → 164 ms at 3.5k. With that change already in, a quick check at 351k rows (median of 3) gives 10.7 → 9.5 s. The change counters move exactly as the per-row path moves them, so paging cursors are unchanged. Parsing is now the larger part of a load. The first write and pin_map after a load are unchanged.
- **Fast first write after a session load** — no change to replies, ids or files. The first write after `session load` (and after expire, upgrade or restart restore) used to rebuild the session byte ledger (MN-REQ-14.12) by emitting every record line again, and to build the stale index (`@WRN: stale_*` counts) from every row, so at 351,000 rows it took about 9 s while the next write took about 1 ms. Load now builds both once, in a single pass each, before the session is registered; the ledger is the same, field by field, as the old rebuild, and the stale index is the same as the old full settle (tests compare them at 1k, 10k and 100k rows and after mixed writes). The session byte cap refuses at the same byte with the same `limit_exceeded` `session_bytes <n>/<max>`, and the saved files are byte-identical. Checkpoint-verify does not build either (it reads neither). Measured on this box (fresh process, 7 interleaved runs, 2 cores, median, base vs this change): first mutate after load 8.94 s → 17.6 ms at 351k rows, 621 → 15.4 ms at 35k, 67.9 → 15.3 ms at 3.5k; load 9.92 → 13.7 s, 797 → 993 ms and 170 → 181 ms, so load plus first mutate is 18.9 → 13.7 s, 1.44 → 1.01 s and 236 → 196 ms. A read-only load pays the added load time for the ledger part (about 2 s at 351k rows); a first `pin_map` after a load no longer builds the stale index.

### Fixed

- **Unquoted non-ASCII letters give a clean parse error** — a `mutate` (or any GQL accept) with a bare, unquoted non-ASCII letter where MemNet expects an identifier or value, for example `CREATE (:FACT {id: 'x2', text: é})`, used to fail with `@ERR: internal|AssertionError:`. It is now refused `@ERR: parse_error|…|line 1` (exit 1, nothing written), the same as other unquoted junk such as `text: §`. MemNet identifiers stay ASCII (`[A-Za-z_][A-Za-z0-9_]*`); nothing new is accepted. Quoted text such as `'é'` is stored and echoed exactly as before.

## [0.20.8] - 2026-11-27

### Changed

- **Faster writes and recalls on large sessions** — no change to replies, ids or files. A write no longer copies the whole store: the unused copy in the mutate gate is gone, and an id-less edge (mutate or import) gets its id from the stored per-prefix high-water mark instead of a scan of every id. The ids minted are the same as before. Recall sorts reuse each row's rank key until the next write to the session (any write throws all keys away, since an edge's key holds its endpoints' keys); pin_map, find and typed-walk output is byte-for-byte the same. After a session load or restore, the loaded objects are frozen out of Python's cyclic garbage collector (`gc.freeze()`), which removes the 125–140 ms full-collection pauses that hit about one read in ten on a 100k-row session; the freeze costs one collection (about 0.14 s) per load. Measured on synthetic 100k-row sessions (median, base 0.20.7 vs this change): node write 4.9 → 0.14 ms, id-less edge write 45.5 → 0.20 ms, 100-item batch 59.5 → 8.6 ms, pin_map depth 2 about 2.3x faster after a write and 4.7x on repeat reads, the slowest of 19 reads after a load 195 → 10.5 ms. Load time is unchanged within noise.
- **Mutate cost no longer grows with session size** — the `@WRN: stale_*` lines that every session-loading command emits used to come from a full scan of the session, redone after every write (a single insert went from 1.7 ms at 490 rows to 9.6 ms at 9,800). The recyclable, dangling and orphan counts are now kept by the row table (`memnet.stale_index`) and updated from the rows each write touches; load and restore rebuild once. The warning text and wire bytes are unchanged (no new fields). The full scan remains as the reference, in `housekeep stats` and in prune. `ops/bench_mutate_warn.py` measures it.

### Removed

- **Dead code** — about 3,300 lines of Python that no command, server or MCP tool imported. The MCP tool list, CLI verbs, gateway routes and replies are unchanged.
  - Alias modules whose code lives elsewhere: `caps_policy` (use `config.Caps`), `graph_store` (`mem_store`), `session_lifecycle` (`session`), `tcp_serve_bridge` (`serve`), `schema_registry` (`tag_map`), `snapshot_store` (`snapshot`), `housekeep_settle` (`housekeep`), `repo_paths`, and in memnet-mcp `mcp_facade` (`server`), `serve_bridge` (`client`) and `law_seed_helper` (`seed`).
  - The Tier A / Layer parser and codecs (`tier_a`, `tier_a_codec`, `layer`, `layer_codec`). Mutate already refused that input with `legacy_dialect_retired`, and still does. The record classes the GQL parser uses moved to `memnet.records`.
  - `rag_host_hook` and `goldfish_caller`, with their tests.
- **Durable cabinet client** — `memnet.durable` (Fake and AgensGraph adapters, the sync owner) had no runtime caller. `memnet serve`, the local IPC gateway and memnet-mcp no longer bind it at startup, so their "durable sync owner bound" log or stderr line and the "Ignoring retired Neo4j settings" warning are gone. `MEMNET_NEO4J_*` and `MEMNET_AGENSGRAPH_*` are no longer read. The `memnet-llm[agensgraph]` extra and the `agensgraph_live` test marker are gone. Session save and load are the durable copy.
- **Wheel size** — the 1 MB `examples/workflow.rto-remote.example.txt` SCPI fixture stays in the repo for tests but is no longer in the wheel, so `memnet examples path` lists one file fewer when installed from the wheel.
- **SysML** — the alias code modules now point at the real modules (their logical parts stay). `RagHostHook`, `AgensGraphAdapter`, `DurableBuffer` and the durable ports and flows are gone from the model; `MemNetSystem.durableCabinetShipped` is false.

## [0.20.7] - 2026-11-10

### Added

- **Restart-safe transport** — an upgrade or restart of `memnet serve`, memnet-mcp-http or the product gateway now pauses callers instead of breaking them. The client pool (`ServePool.send`, used by the CLI, the memnet-mcp tcp client and the gateway) retries a refused connection, a reset before the request was fully sent, and `@ERR: serve_draining|retry_after_s=N` (waiting at least `N`), with exponential backoff and jitter, for at most `MEMNET_SERVE_RETRY_S` (default 30 s; `0` turns it off). A reset after the request was sent is retried for reads only; a write is never replayed. One module, `memnet.serve_retry`, says which commands are reads; anything else, including an unknown command, counts as a write. memnet-mcp streamable-http is stateless with JSON replies, so a restart drops no MCP session. The gateway no longer probes before a call or caches a failed version check. When it places a new session, only the last candidate backend pauses; a down backend with another behind it is tried once and skipped, so fail-over stays instant. MN-REQ-06.19, MN-VER-06-S17.

### Changed

- The `[mcp]` extra now needs `mcp>=1.8` (stateless streamable-http).
- **`pin_map` caller advice** — the tool description, CLI help, README and guides no longer say to call `pin_map` every turn or to use an empty cue as the normal read. Call it only when a turn needs memory, with a real cue; ask for the empty-cue session outline once at job start if a census helps. Behaviour is unchanged: an empty cue still returns the 0.11 outline.

## [0.20.6] - 2026-11-04

### Added

- **Paging cursor for find and typed walks** — `memnet query find` and `memnet query typed-walk` (CLI, serve and the MCP tools `find` and `typed_walk`) take `--cursor` and reply with the next cursor while results remain: the `walk_cursor` stat, `@STAT: find_cursor|<token>|-`, and `next_cursor` on MCP `typed_walk`. The token is opaque (`c_` + base32 of a position, the session change counter and a query fingerprint under an HMAC keyed by the session id): it shows no id and no order. Refusals: `bad_cursor` (malformed, forged, another session's or the other verb's), `cursor_mismatch` (a query parameter changed; `limit` may change), `stale_cursor` (the session was written to since the page; reads do not count). A walk page cut by the reply-byte cap resumes at the first dropped row. Paging is opt-in (`--cursor`, `--paged` on find, an explicit `--limit` on typed-walk, `limit` or `cursor` on MCP `typed_walk`); without it replies are byte-for-byte unchanged. MN-REQ-14.13, MN-VER-14-S13. Closes #247 item 4.

## [0.20.5] - 2026-11-04

### Added

- **Upgrade health and data check** — `memnet admin upgrade-verify --before <manifest>` compares the running serve with the saved upgrade manifest: the same session ids, and the same rows and relations per session. Any mismatch exits 3. It runs client side, so it also checks a 0.20.4 serve.
- **One-step rollback** — `scripts/upgrade-rollback.sh` restores the old venv link and the saved pre-upgrade state directory, then waits for the old serve to restore every session (docs/operations/safe-upgrade.md).
- **Typed walks over MCP, handles only** — MCP tool `typed_walk` and CLI `memnet query typed-walk --json-handles` (one `@WALKJSON` line). Every node and edge is an opaque session-keyed handle; no nickname, hid or element id appears in the reply or its error text. `start` takes a handle from an earlier row or a nickname. A handle from another session, or of a deleted node, is refused `stale_handle`. Same limits as the CLI walk. MN-REQ-14.7 slice.

### Fixed

- **Restart restore** — Restart restores from the newest valid snapshot set (checkpoint or upgrade-prepare); a later restart restores again; a corrupt newest set falls back with `@WARN: restore_fallback`.
- **CLI exit codes when run in-process** — a command that `memnet` runs in its own process (`version`, `guide`, `examples`, `admin upgrade-verify`, or under `MEMNET_TEST_INLINE`) now returns its own exit code; a `typer.Exit` code was turned into 0.
- **memnet-mcp without the `[mcp]` extra** — memnet-mcp without the [mcp] extra exits 2 with one line: `pip install 'memnet-llm[mcp]'`.

### Changed

- **Range WHERE type refusal** — A quoted number, or a quoted string against a stored number, in a range WHERE is refused `where_type_mismatch`. This replaces the 0.20.4 note that `'000123'` matches nothing.
- **Typed walk refuses an edge type no edge has** — `unknown_relation` (CLI and MCP; checked after folding) instead of an empty walk.

## [0.20.4] - 2026-11-04

### Added

- **Range WHERE, nickname id index, per-command cost fix** — WHERE accepts `<`, `<=`, `>`, `>=`; nickname lookups use an id index; per-command cost accounting fixed (#250, #245).
- **Typed walks** — `memnet query typed-walk` over a new adjacency index; 1-10 hops, limits 50 / 500, 20000 nodes, 1 MiB. MN-REQ-14.3 implemented (#251, #247).

### Fixed

- **D02 relationship WHERE + SET** — now honoured instead of being refused as DELETE. MN-VER-14-D02 (#246).
- **Model validators** — verify.sysml / deploy.sysml validator syntax errors cleared (#248, #250).

### Changed

- **Range comparisons on `id` are refused at parse** — ids are opaque.
- **`rowRev` compare needs a number** — `n.rowRev > 123`; a string such as `'000123'` matches nothing.
- **Non-finite values give unknown** in comparisons.

## [0.20.3] - 2026-11-03

### Changed

- **Default value cap 4096 → 32768 bytes (`MEMNET_MAX_VALUE_BYTES`)** — Atelier rows hold up to 8,000 characters (a worst case of 32,000 bytes UTF-8), so the old cap refused them. Still counted on decoded UTF-8 bytes, still overridable by env; over-cap refuses `limit_exceeded|value_bytes|n/max`; snapshots made under the old cap load unchanged. Default `MEMNET_MAX_LINE_BYTES` raised 32768 → 135168 (4 × 32768 + 4096: FS/GS/RS escape to four bytes each on the wire, plus 4096 framing) so any 32768-byte value still saves; env override kept. Proposal MN-REQ-14.9 (model PR #237).
- **Mutate-time `line_bytes` refusal** — mutate now refuses a value whose escaped wire size exceeds `MEMNET_MAX_LINE_BYTES` with `limit_exceeded|line_bytes|escaped/max` and stores nothing, so no accepted write can make a snapshot unsaveable through one value. The value-cap message stays `value_bytes|n/max`.
- **Mutate checks the whole record line against `line_bytes` (Elon N1)** — after the per-value checks, mutate (GQL CREATE / SET / MERGE, leftover pipe) measures the escaped UTF-8 size of the whole record line exactly as snapshot emit writes it, for the record as it would be after the write. Over `MEMNET_MAX_LINE_BYTES` refuses `limit_exceeded|line_bytes|n/max` (n = whole escaped line bytes) and stores nothing. Before, several values that each fit could together make a line that saved only as `snapshot_unsaveable`. Default caps unchanged.
- **Mutate line cap now covers edge and schema lines** — besides the record line, mutate measures the escaped size of every edge line the write adds, changes or re-nicks (endpoint rename), and of every per-tag `SCHEMA` line (widened by new keys). Over `MEMNET_MAX_LINE_BYTES` refuses `limit_exceeded|line_bytes|n/max` and rolls records, edges and schema back. Before, such a write was stored and failed only at save.
- **Per-session byte budget (`MEMNET_MAX_SESSION_BYTES`, default 163,840,000 = 5000 x 32768)** — mutate (GQL CREATE / SET / MERGE, leftover pipe) refuses `limit_exceeded|session_bytes|n/max` and rolls back when the session's total escaped snapshot line bytes (schema, record and edge lines) would exceed the budget. Deletes are always allowed. MN-REQ-14.10. The default is now the named constant `DEFAULT_MAX_SESSION_BYTES`; it is a deliberate cap, not a floor of what loads (5000 lines at the line cap are larger).
- **Bypass write paths enforce the mutate caps (MN-REQ-14.11)** — snapshot import (`import_absorb`) and durable hydrate now apply the value cap, whole-line cap (record, edge and SCHEMA lines) and session byte budget, with the same `limit_exceeded` codes, and are atomic: a refused call leaves the session unchanged and loads nothing. Hydrate into a session over its budget (for example under a lowered `MEMNET_MAX_SESSION_BYTES`) is refused `session_bytes`; durable data is untouched. CLI `delete` and `housekeep prune` never trip the byte budget but are refused, and remove nothing, if a rewritten edge or SCHEMA line would pass the line cap. Snapshot load and save also apply the budget (`session_bytes`); the loader refusal of over-cap values is kept. Ingest already goes through the mutate gate.
- **Incremental session byte budget (MN-REQ-14.12)** — the `session_bytes` total is now a per-session running sum of escaped UTF-8 line bytes (`memnet/session_bytes.py`), updated on create / update / delete / import / hydrate / load, so a write costs O(changed rows plus incident edges) instead of O(session); it always equals a full recount (`MEMNET_DEBUG_SESSION_BYTES=1` asserts it), a `bypass_guard` rollback rebuilds it, and `wire.join_payload` escapes via `str.translate`, byte-identical to before. Default 163,840,000 and the `limit_exceeded|session_bytes|n/max` message are unchanged.
- **Rollback note** — older hosts (value default 4096) refuse on load any snapshot with a value over their cap. Raise `MEMNET_MAX_VALUE_BYTES` (and `MEMNET_MAX_LINE_BYTES`) there before loading a snapshot written under these defaults.

## [0.20.2] - 2026-10-30

### Fixed
- **CLI usage errors over serve** — an unknown option or command now replies `@ERR: usage|<message>` with exit 2 instead of `@ERR: internal|...` exit 1; `internal` is kept for real crashes. The request log records outcome `usage`.

### Added
- **Root `--version` flag** — prints the same `@VER: memnet|<version>` line as `memnet version` and exits 0, so older probes (`{"args":["--version"]}`) work. The request log records op `--version`.

## [0.20.1] - 2026-10-30

### Changed
- **Faster bulk mutate (PR #230)** — statement shapes that already passed the GQL parse and product gate are remembered, so repeated batch lines skip re-parsing (lowering still runs on the real text); `MemStore.match_nodes` edge-end lookup loop tightened. Behaviour and snapshot format unchanged.

### Added
- **Per-request serve log** — optional JSON Lines file (`--request-log` / `MEMNET_REQUEST_LOG`), size-rotated, off by default; fields received_ms, finished_ms, queue_wait_ms, server_ms, op, session label, byte/line counts, outcome, conn_id; see [`docs/operations/request-log.md`](docs/operations/request-log.md).

## [0.20.0] - 2026-10-28

### Fixed
- **Upper-case relation types no longer break `session_save`** — every write path (`session_open` seed, `mutate`, the `@EDG` pipe, `import_slice`, snapshot restore, `relations.seed`) accepts `^[A-Za-z][A-Za-z0-9_]*$` (one constant in `memnet.config`) and folds the name in one function (`standard_relation`): all upper case becomes lowerCamel (`HAS_FACT` -> `hasFact`), any other name only loses a leading capital (`Mixed_1` -> `mixed_1`). `HAS_FACT` and `hasFact` are one relation; `MATCH`/`DELETE` patterns normalize the same way; mutate warns `relation_normalized|HAS_FACT->hasFact` when the name changed. Snapshots keep the strict lowerCamel check, so snapshots from 0.19.27 restore unchanged and new snapshots restore on older builds. Hand-edited snapshots with upper-case names are normalized on restore.
- **Relation-name collisions (PR #226)** — folding is lossy by design: `HAS_FACT`, `HAS__FACT` and `HAS_FACT_` all become `hasFact`; `HASFACT` and `Hasfact` both become `hasfact`; `has_fact` stays a separate relation from `HAS_FACT` on purpose. The `@EDG` pipe ack now carries the same `relation_normalized|HAS_FACT->hasFact` warning as `mutate`.

### Changed
- **Relation names fold to lowerCamel** — a relation name is stored, saved and returned in its standard lowerCamel form, so an all-caps name written in an older build (or hand-edited into a snapshot) reads back folded (`HAS_FACT` -> `hasFact`). Queries and DELETE on either spelling find the same edge. Snapshots keep the strict lowerCamel check; 0.19.27 snapshots restore unchanged.
- **Invent only — ClusterRoute vs SliceHandCarry (#191 / #47 cousin)** — `MemNetTwoMoves` outside `MemNetSystem` (`MN-REQ-06.9` + `MN-REQ-06.10` / `MN-VER-06-S08`). ClusterRoute = where the session lives (`MemNetLanMcpFront`; one owner; `pin_map` / `find` SHALL NOT span backends). SliceHandCarry = explicit copy into another session (`export_pin_map` or `session_save` → LAN file copy → dest import/`session_load`; `import_slice` same-serve only). Not a live hop. `import_slice(from_url)` not shipped. tip≠face. `inventOnly=true`; `implemented=false`; no engine code; no SemVer bump. Wire: [`docs/operations/cluster-route-vs-slice-hand-carry.md`](docs/operations/cluster-route-vs-slice-hand-carry.md).
- **Invent only — LAN MCP front over several serves (#191)** — `MemNetLanMcpFront` outside `MemNetSystem` (`MN-REQ-06.9` / `MN-VER-06-S07`). One MCP catalogue, N LAN `memnet serve` backends; `SessionOwnerRegistry` is owner (explicit pin allowed; silent hash is not sole routing). One owner per session; `pin_map` / `find` SHALL NOT span backends. Cousin of #47 (peer sid handoff), not the same invent. tip≠face. `inventOnly=true`; `implemented=false`; no engine code; no SemVer bump. Wire: [`docs/operations/memnet-lan-mcp-front.md`](docs/operations/memnet-lan-mcp-front.md).

## [0.19.27] - 2026-10-27

### Fixed
- **Relationship DELETE by end nodes (#224)** — a pattern DELETE such as `MATCH (a {id:'X'})-[e:rel]->(b {id:'Y'}) DELETE e` now resolves the end nodes instead of dropping them; the echo no longer writes `{id: ''}`. A DELETE that matches no edge returns `not_found`; one that matches more than one edge is refused `cue_conflict`; one with neither an edge id nor end nodes is refused. Label/props-only ends, undirected-with-end-ids and both-arrow patterns are refused with a parse error. Relation-only DELETE still works when it matches exactly one edge.

### Changed
- **Minted edge ids (#224)** — an edge written without an `id` gets an `E<n>` id on every write path (CREATE, PATCH, `@EDG` pipe, `import_slice`); minting skips existing `E` ids.
- **Legacy id-less edges (#224)** — snapshot restore does not mint ids and snapshots no longer write synthetic `sn_edg_` ids, so legacy id-less edges stay id-less across round-trips. The EDG dump shows their internal `_elN` handle; `_elN` handles are valid only for the current load. `pin_map` stays id-free (MN-REQ-04.11). A snapshot whose EDG row cannot be emitted refuses `snapshot_unsaveable` instead of writing an empty line.
- **Package identity 0.19.27** — Hatch / `project.toml` / `memnet.__version__`.

## [0.19.26] - 2026-10-21

### Added
- **Session cap LRU evict (MN-REQ-05.5)** — at `MEMNET_MAX_SESSIONS`, open and load save the least-recently-touched saveable session to the snapshot dir, then drop it. The victim is the oldest by last touch (a parsed instant, then a process-wide touch sequence). A session with an open bind or live writes is exempt; a reserve lease alone is not. Reads named in the SysML READ-SURFACES block touch; `get_session`, open and load touch; `serve_status`, `session_list` and the saves do not. The dir is `MEMNET_EXPIRE_SNAPSHOT_DIR` (read whether or not save-on-expire is on), with `MEMNET_SNAPSHOT_DIR` as an alias: two different paths refuse start with `config_conflict`. No dir refuses `limit_exceeded` "all sessions are in use". An unsaveable victim stays live and is counted as `sessions_unsaveable_held`; `serve_status` (admin) also reports `sessions_evicted`. Caller results carry no cap or eviction field. A reload keeps the ACL and drops leases; a load is a touch with a fresh TTL and returns `restored=true`.
- **Mutate `rid=` (lost lease)** — MCP `mutate` and CLI `mutate --rid` name the reserve the commit relies on. A `rid` the caller no longer holds is refused `lease_lost`, nothing written, not a touch. A `rid` naming another llm_id's live lease is refused `reserved`. A commit with no `rid` is unchanged.
- Deploy `evictShipped=true` and `commitRefusesLostLease=true`; the runtime tests in `tests/test_session_evict.py` and `tests/test_read_touch_regression.py` no longer xfail. Verify: MN-VER-05-S03..S09.

### Fixed
- **Eviction post-merge fixes (#221)** — a write that waited on the lock of a session being evicted is refused (`session_expired|snap_available`) instead of exiting 0 and being lost; the lock re-checks the registry entry after acquire. Expiry cleanup try-locks without waiting, skips busy sessions until the next sweep, and re-checks under the lock; a TTL renewed in between keeps the session live (`get_session`, save, CLI load). A directory fsync I/O failure after rename now fails the save (victim stays live); EINVAL/ENOTSUP/EOPNOTSUPP are tolerated, so crash safety holds only where the filesystem supports directory fsync. A claimed slot is released on error; `sessions_unsaveable_held` is cleared on a successful save; MCP `serve_status` reports `config_error: config_conflict`.

### Changed
- **Package identity 0.19.26** — Hatch / `project.toml` / `memnet.__version__`. Refusal at a full cap now reads `limit_exceeded` "all sessions are in use" (was `sessions|n/max`). Open stamps `modified_at`; load is a touch.

## [0.19.25] - 2026-10-14

### Changed
- **Honesty `c` — fields-per-tag cap 64; mutate refuses over-cap (MN-REQ-05.4)** — Default `MEMNET_MAX_FIELDS` is 64. Mutate and snapshot save share one effective-field count (declared SCHEMA fields + undeclared extras on any row of that tag + the `id` column save appends). A CREATE / SET / MERGE that would exceed the cap refuses `@ERR: limit_exceeded|fields n/max` and writes nothing. Snapshot load of a SCHEMA over 64 refuses the same code. `snapshot_unsaveable` stays the fail-closed save backstop. Verify: MN-VER-05-S02 (`tests/test_field_cap.py`).
- **Package identity 0.19.25** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Agent loop (`cue → pin_map → mutate`) unchanged.

## [0.19.24] - 2026-10-14

### Added
- **Session ACL in snapshots (MN-REQ-06.16)** — session save, expire save, checkpoint, and safe-upgrade snapshots carry the CapsPolicy ACL: enabled flag, per-caller grants (pin_map, mutate, WorkerWriteScope), and optional bind. The ACL is one `#@ACL:` comment line after `@SNAP`. `session load` restores it, both from `--file` and on the `--keep-id` reload path. `@SNAP` is now **version 2**, and version 2 **requires** the `#@ACL:` line: a version 2 snapshot without it fails `bad_snapshot`. Version 1 (written before the ACL was persisted) still loads, with ACL off, and prints `@ACL: absent|off`. A loaded ACL prints `@ACL: loaded|enabled=<0|1>|callers=<n>|bind=<0|1>`. A malformed ACL line fails the load instead of silently turning ACL off. The snapshot and the upgrade passport share one serialiser (`memnet.acl.acl_to_dict` / `acl_from_dict`). Readers built before this change reject `@SNAP` version 2 with `bad_snapshot` (unsupported snapshot version 2) rather than skipping the ACL line, and an upgrade manifest with `snapshot_format` 2 is refused by an older serve (`upgrade_snapshot_format`, exit 3). Verify: MN-VER-06-S14 (`tests/test_acl_snapshot.py`).
- **One-time v1 backup before the first v2 write (MN-REQ-06.16)** — the first snapshot write over a format 1 file (session save, expire save, checkpoint, safe-upgrade) copies the v1 bytes to `<file>.v1.bak` in the same directory, at mode `0600`, through `memnet/atomic_file.py`. An existing backup is never overwritten, and v2-over-v2 writes make no backup. There is no dual write: the snapshot itself is always v2. **Rollback to 0.19.23** means renaming the `.v1.bak` files over their snapshots (see [`docs/operations/safe-upgrade.md`](docs/operations/safe-upgrade.md)). That loses writes made after the upgrade. Old builds refuse v2 loudly (`bad_snapshot`, `upgrade_snapshot_format`) by design.

### Changed
- **Snapshot and manifest files are private and atomic (MN-REQ-06.16)** — every snapshot (session save, expire save, checkpoint, safe-upgrade), `upgrade-manifest.json`, `upgrade-blocked.json`, `upgrade-restore.json`, and `checkpoint-manifest.json` is written through one helper (`memnet/atomic_file.py`): a temp file created `0600` (`O_EXCL`), fsynced, then renamed. Files are `0600` even when they replace an older file with a looser mode. The upgrade passport is written in the same snapshot write, not appended afterwards.
- **Bind stores a lease digest, not the lease (MN-REQ-06.16)** — `session acl-bind` keeps the SHA-256 of the lease (`memnet.acl.lease_digest`). `check_bind` hashes the presented `--lease` (or `MEMNET_LEASE`) and compares digests in constant time. The snapshot, the passport, and the in-memory session never hold the raw lease. Consequence: a lost lease cannot be read back from a snapshot; re-run `session acl-bind` with the lease. The lease must be a high-entropy secret (SHA-256 is not a password KDF). A pre-digest snapshot with a raw `lease` loads and is hashed on load.
- **Upgrade restore keeps the ACL enabled flag as written** — a passport ACL with `enabled: false` but grants no longer comes back enabled.
- **Package identity 0.19.24** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Agent loop (`cue → pin_map → mutate`) unchanged.

## [0.19.23] - 2026-10-11

### Added
- **Admin checkpoint (MN-REQ-06.15, #211)** — `memnet admin checkpoint --token "$MEMNET_ADMIN_TOKEN" --state-dir "$MEMNET_STATE_DIR"` (admin credential `MEMNET_ADMIN_TOKEN`; unset is `admin_unconfigured`, a mismatch is `admin_denied`; not an agent MCP tool) saves every loaded session without draining the serve or refusing new work. Each session is locked only while its graph is serialised. Each copy uses the lossless snapshot path and is written atomically (temp file, fsync, rename) to `$MEMNET_STATE_DIR/checkpoint/<session>.snap`. `checkpoint-manifest.json` records each saved session's row count, edge count, and checksum, plus the serve version, snapshot format, and a timestamp. A session that cannot be saved is named on stderr (`snapshot_unsaveable` and the reason) and skipped; the others are still written and the exit code is non-zero. Stdout is `@STAT: checkpoint|ok|<n>|skipped|<m>|bytes|<b>`. A checkpoint does not slide TTL or expiry, and does not change session ids, ACL, or live state. Files for sessions no longer loaded (or skipped) are removed, so the directory matches the manifest.
- **Checkpoint verify** — `memnet admin checkpoint-verify --token "$MEMNET_ADMIN_TOKEN" <dir>` loads each snapshot in a restored checkpoint directory into a throwaway in-process store and checks row counts, edge counts, and checksums against the manifest. It never loads into the live serve. Stdout is `@STAT: checkpoint_verify|ok|<n>|failed|<m>`; a corrupt or missing file fails the check, leaves the files in place, and exits non-zero.
- **Operations doc** — [`docs/operations/backup.md`](docs/operations/backup.md): hourly `checkpoint` then `restic backup` of the checkpoint directory to R2 (only on `skipped|0`), and weekly `restic restore` to a scratch directory then `checkpoint-verify`. No credentials in git.

### Changed
- **Package identity 0.19.23** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Agent loop (`cue → pin_map → mutate`) unchanged.

## [0.19.22] - 2026-10-09

### Added
- **Safe serve upgrade — admin drain (MN-REQ-06.14, #208 trimmed by #210)** — `memnet admin upgrade-prepare --state-dir "$MEMNET_STATE_DIR"` (admin credential `MEMNET_ADMIN_TOKEN`; unset is `admin_unconfigured`, a mismatch is `admin_denied`; not an agent MCP tool). New `session_open` is refused with `@ERR: serve_draining|retry_after_s=<seconds>`, and the drain waits for in-flight commands to finish before snapshotting.
- **Lossless snapshot of every session with a manifest** — every loaded session is written with the lossless snapshot writer, and `upgrade-manifest.json` under `MEMNET_STATE_DIR` records session ids, row and edge counts, sha256 checksums, the serve version, and snapshot format `1`. Ready-to-stop is `@STAT: upgrade_prepare|ready|`. A session that cannot be snapshotted (`snapshot_unsaveable` or another save error) is named in `upgrade-blocked.json`, the command exits non-zero, and no ready manifest is written; `--allow-unsaved` is the explicit override when those named sessions may be dropped.
- **Startup restore** — a new serve on the same `MEMNET_STATE_DIR` reads the manifest, reloads each session under the same id with its ACL bindings, TTL expiry, and house, checks counts and checksums, and prints `@STAT: upgrade_restore|ok|<n>|failed|<m>`. A checksum or parse failure, or an unsupported snapshot format, exits `3` and leaves the files untouched.
- **Automatic retire** — a clean restore retires the manifest in that same startup, so a later restart does not replay the snapshots. Snapshot files stay on disk. A failed restore does not retire.
- **Operations doc** — short procedure in [`docs/operations/safe-upgrade.md`](docs/operations/safe-upgrade.md) (side-by-side venv, drain, restart, restore stat, rollback).

### Changed
- **Upgrading from 0.19.21 still uses a manual save and reload** — 0.19.21 has no drain command, so the move from 0.19.21 to 0.19.22 must save every session, swap the venv, and reload by hand as before. The built-in `upgrade-prepare` → restore path applies to upgrades from 0.19.22 onward.
- **Package identity 0.19.22** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Agent loop (`cue → pin_map → mutate`) unchanged.

## [0.19.21] - 2026-10-09

### Fixed
- **Serve request isolation (MN-REQ-06.13)** — concurrent `memnet serve` commands no longer share a process-global stdout/stderr swap. Each request captures its own streams on contextvars. A caller cannot receive another session's records, and a failed mutate cannot come back as another call's success. No serve-wide lock. TCP listen backlog is 128 so a burst is queued rather than refused.
- **Mutate line split** — leftover pipe stdin and GQL statement breaks split on LF only (optional trailing CR stripped), the same rule as snapshot load. VT, FF, FS, GS, RS, NEL, LS, and PS stay inside the value.
- **Snapshot extras and a SCHEMA without `id`** — undeclared properties widen the snapshot SCHEMA even when the CREATE label's case differs from the tag. A map that omits `id` still saves: the snapshot SCHEMA appends `id` and a minted nickname. The live map is unchanged until load. An unloadable SCHEMA key fails closed.
- **Labelled MATCH** — `MATCH (n:Label {…}) SET` case-folds the label to the SCHEMA tag. A different known label that matches nothing is `not_found`.
- **Housekeep endpoints (MN-REQ-04.12)** — orphan, dangling, and stale counts resolve edge ends by hidden element id and by nickname. A GQL graph is not reported as all orphans. `prune orphans` and `prune stale` with `--apply` recompute and refuse `prune_referenced` when a node is still an endpoint. No automatic `prune --apply`.

### Changed
- **Honesty `c` — release summary for product gates (#206)** — (1) Serve per-request output isolation: each `memnet serve` request captures its own stdout/stderr, so concurrent callers cannot receive each other's records and a failed mutate cannot come back as another call's success. (2) Mutate and pipe statements split on LF only (optional trailing CR stripped). (3) Undeclared properties save through the snapshot SCHEMA, including a map without `id`. (4) `MATCH (n:Label {…}) SET` case-folds the label to the SCHEMA tag. (5) Housekeep resolves GQL edge endpoints by hidden element id and nickname, so a GQL-built graph is not counted as all orphans; `prune orphans` / `prune stale --apply` refuse `prune_referenced` while a node is still an endpoint. (6) Product gateway contract doc synced to shipped behaviour.
- **Package identity 0.19.21** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Agent loop (`cue → pin_map → mutate`) unchanged.

## [0.19.20] - 2026-10-08

### Added
- **Product gateway on memnet-mcp (MN-REQ-06.12)** — `memnet-mcp --transport gateway` routes by product, house, or session to one owning `memnet serve`. Hashed per-product credentials, namespace isolation, verbatim GQL / stdin / `@ERR` `@WRN` `@STAT` pass-through, gateway refusals, health with failover only for a new unpinned session, version pin, loopback or tailnet bind, per-product admin counts. Single-backend stdio and streamable-http stay unchanged when no registry is configured. Shipped in 0.19.20 (#203). Not deployed. Wire: [`docs/operations/product-gateway-contract.md`](docs/operations/product-gateway-contract.md).

### Changed
- **Honesty `c` — product gateway summary (#203)** — `memnet-mcp --transport gateway` reads `MEMNET_GATEWAY_CONFIG` (JSON backend registry: backend id → tailnet `host:port`; products with ordered `backends`, `houses`, `pinned_version`, credentials). `POST /gateway` with `Authorization: Bearer <product credential>`; credentials are stored as SHA-256 only, per product, revocable. Namespace isolation: a product only reaches its own backends and sessions; `session list` is filtered to that product. Only `args` and `stdin` are forwarded, byte for byte; engine `@ERR` / `@WRN` / `@STAT` come back verbatim. Gateway refusals are `@ERR: gateway_<code>|<detail>` (`auth`, `forbidden_session`, `forbidden`, `backend_unreachable`, `backend_version_mismatch`, `body_too_large`, `bad_request`, `unconfigured`) with `exit_code` 2. Version pin: every forward checks `@VER: memnet|<pinned_version>` (cache `version_cache_s`). Health and failover: TCP + version probe; a new session with no `house`/`backend` walks the product's backends in order; a pinned or owned session never moves. Bind is loopback (default `127.0.0.1`) or tailnet (`100.64.0.0/10`, `fd7a:115c:a1e0::/48`); public bind is refused unless `MEMNET_GATEWAY_ALLOW_PUBLIC=1`. Admin counts at `GET /gateway/admin/counts`. stdio and streamable-http are unchanged. MN-REQ-06.12. Not deployed.
- **Package identity 0.19.20** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Agent loop (`cue → pin_map → mutate`) unchanged.

## [0.19.19] - 2026-10-08

### Added
- **Honesty `c` — one session per document over serve (probe, #201)** — Loopback `memnet-serve` readiness for a product gate that keeps one session per document (TTL 60, save-on-expire, `MEMNET_MAX_SESSIONS=1024`, ~1 800 parts). Extra probes E11–E14, E12 on a fulldoc-with-edges fixture (3000 nodes + 4500 edges at 5000 and 10000), E16 latency, E17 `WHERE CONTAINS`, E18 snapshot `value_bytes` (decoded vs escaped) / tab-CR / `max_fields` vs `line_bytes`, and RSS fixtures. Probe, tests, and [`docs/operations/one-session-per-document.md`](docs/operations/one-session-per-document.md) now match the engine fix (lossless snapshot, honoured WHERE, ACL who on save/load/close). Shipped in 0.19.19 (#201).

### Fixed
- **Honesty `c` — snapshot lossless round-trip, value cap, WHERE, ACL who (#202)** — Snapshot emit escapes every `str.splitlines()` separator (LF/CR/VT/FF/FS/GS/RS/NEL/LS/PS) plus `|`/`\`; load splits records on LF only. Undeclared RAM properties persist by widening the snapshot SCHEMA (live SCHEMA unchanged; extras on EDG/LAW or over `max_fields` fail closed). `line_bytes` is the escaped/raw line at save verify and load. Save fails closed (`snapshot_unsaveable`) rather than write an unloadable file. Expire-save that cannot write (`snapshot_unsaveable` or any other save failure) writes no file and **keeps RAM**; the session still counts against `MEMNET_MAX_SESSIONS`, retries emit `@WRN: expire_snapshot_failed|{code}`, and access after TTL is `session_expired|overdue` until an explicit successful save or close. When save-on-expire is off, TTL still drops RAM. GQL mutate, leftover pipe, and snapshot load share one decoded `MEMNET_MAX_VALUE_BYTES` cap (`limit_exceeded|value_bytes n/max`). MATCH WHERE SET/DELETE honours the predicate or refuses `unsupported_predicate` with nothing applied. Session save/load/close who-check when ACL is enabled (`--caller` / `MEMNET_CALLER`; MCP passes `caller`). 0.19.18 snapshots still load. MN-REQ-01.9 / 01.10 / 03.4 / 05.3. Shipped in 0.19.19 (#202).

### Changed
- **Honesty `c` — release summary for product gates (#201 / #202)** — (1) Snapshot `session_save` → `session_load` is lossless for long and multi-line text (every `splitlines()` separator escaped). (2) One value cap: `MEMNET_MAX_VALUE_BYTES` (default 4096; a product MAY raise it to 16384 per the cap contract), counted on decoded UTF-8, shared by GQL mutate, pipe, and snapshot load; over-cap refuses `@ERR: limit_exceeded|value_bytes n/max`. (3) An unhonoured MATCH `WHERE` refuses `@ERR: unsupported_predicate|WHERE {name} is not honoured` with nothing applied; `WHERE true` is still honoured (edge delete `MATCH (n WHERE true)-[r {id}]->() DELETE r` keeps working). (4) With ACL on, the who-check covers `session_save`, `session_load`, and `session_close`. (5) A save that cannot round-trip refuses `@ERR: snapshot_unsaveable|…` and writes no file. (6) Expire-save failure keeps the session in RAM (still counts against `MEMNET_MAX_SESSIONS`) with `@WRN: expire_snapshot_failed|{code}`; access after TTL is `@ERR: session_expired|overdue` until a successful save or explicit close. 0.19.18 snapshots still load.
- **Package identity 0.19.19** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Agent loop (`cue → pin_map → mutate`) unchanged; product gates that sent an unhonoured `WHERE` now get a refuse instead of a silent skip.

## [0.19.18] - 2026-10-08

### Fixed
- **Honesty `c` — snap_model bounded session grain (#199)** — Package, then kind-band or nested `package` when over about 2M; never a `Package::Element` child-package cut and never a single-leaf split. Budget pre-check (`limit_exceeded|sessions` / `ingest_budget`) creates nothing. Caller-gone and mid-way failure roll back every session this call minted. Repeat Snap of the same resolved root replaces after the new stack commits. Serve/IPC wait exceeded is `@ERR: serve_timeout|wait exceeded`. Caps defaults unchanged. MN-REQ-11.17.2–11.17.5.

### Changed
- **Package identity 0.19.18** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Catalog Snap session grain (#199) does not change how agents use MemNet.

## [0.19.17] - 2026-10-08

### Changed
- **Honesty `c` — product-gate cap contract (#196)** — Developer-facing contract for a product gate: every default, hard refuse, Truncation clip, and `@ERR` wire string, re-hit by `tests/test_cap_contract.py`. Does not change the agent loop (`cue → pin_map → mutate`). No 0.20. Wire: [`docs/cap-contract.md`](docs/cap-contract.md).
- **Honesty `c` — admin-only serve usage report (#197)** — Read-only `memnet admin usage-report` on serve for an owner/admin MCP. Credential is `MEMNET_ADMIN_TOKEN` (not CapsPolicy). Opaque session aliases; no graph content; not on the agent MCP tool list. Unconfigured refuses `@ERR: admin_unconfigured`. Same goldfish loop. No 0.20. Teach: [`docs/operations/admin-usage-report.md`](docs/operations/admin-usage-report.md).
- **Package identity 0.19.17** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Cap contract and admin usage report do not change how agents use MemNet.

## [0.19.16] - 2026-10-04

### Changed
- **Honesty `c` — house-sized SysML ingest caps** — Path-B ingest defaults are `max_nodes=2000` (a pin is a node; one node/pin budget) and `max_edges=2000` (about six times a 340-node / 332-edge house walk). CLI, MCP, and library share both. Over either cap hard-refuses `ingest_budget`. No silent clip. Store `maxRows` and relation-type `maxRelations` unchanged. No 0.20. Not published to PyPI.
- **Package identity 0.19.16** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19** so this tip can upload (0.19.15 already on PyPI).

## [0.19.15] - 2026-09-25

### Changed
- **Honesty `c` — storage role labels (#186)** — Each byte-holding store has one `storageRole`. Elon CORRECT.
- **Honesty `c` — Path-B SysML kinds match the keyword walk (#188)** — `PinMapIngest_Sysml` `nodeKinds` is `PKG,PRT,REQ,POR,CON` and `edgeRelations` is `contains,satisfies,typedBy,hasPort,connects`. Guard test checks those strings against `ingest_sysml`.
- **Honesty `c` — Neo4j retired; AgensGraph 0.7 narrowed (#189)** — Neo4j cabinet is on the archive shelf. The `neo4j` extra is removed. `MEMNET_NEO4J_*` is ignored with a warning. **0.7** is adapter + operator round trip.
- **Package identity 0.19.15** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19** so this tip can upload (0.19.14 already on PyPI).

## [0.19.14] - 2026-09-24

### Changed
- **Honesty `c` — TTL expire restore by known sid (#181)** — MCP/CLI/TCP `session_load(session=<sid>)` with `file` omitted resolves `MEMNET_EXPIRE_SNAPSHOT_DIR/{sid}.snap` on serve (`keep_id`). Honest miss for a sid the caller already holds: `@ERR: session_expired|snap_available` vs `session_expired|snap_missing` vs `session_not_found|unknown session`. `serve_status` reports `save_on_expire` and `expire_snapshot_dir_set` (path redacted). MUST NOT echo `mn_*` or dump the expire directory. Default `MEMNET_SAVE_ON_EXPIRE` stays off. Not Neo4j. Not `#47`.
- **Package identity 0.19.14** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch and PyPI are both **`memnet-llm==0.19.14`** (published 2026-09-24). Honesty `c` is TTL expire restore by known sid.

## [0.19.13] - 2026-09-24

### Changed
- **Honesty `c` — `modelbasedPrj-*` MUST NOT use SysMLEdge as model SSOT (#178)** — Prefix is the host, not a README flip. `modelbasedPrj-*` and this engine checkout are **repo-based** (git `sysml-models/`). MUST NOT copy a SysMLEdge host onto that family. `SysMLEdgePrj-*` and bound: desk graph is working model SSOT; MemNet stays campaign goldfish. `CousinSysMLEdge`: `modelbasedPrjRepoBased=true`, `modelbasedPrjSysmlEdgeIsModelSsot=false`.
- **Honesty `c` — SysMLEdge users: MemNet is working memory; bound desk hosts the model graph (#176)** — Playbook host mode (`docs/LLM-GUIDE.md`, `docs/application-notes/system/llm-system-dev-multitask.md`). Prefix is the host. This engine checkout stays repo-based. Downstream `SysMLEdgePrj-*` bound: SSOT graph on the desk; MemNet stays shared campaign goldfish. Two `pin_map` tools MUST NOT substitute. `CousinSysMLEdge` honesty: `memnetIsMissionWorkingMemory`, `operatorReadmeStatesHost` (SysMLEdgePrj overlay states SysMLEdge-based; not a flip for `modelbasedPrj-*`), `downstreamBoundDeskIsWorkingModelSsot`. No SysMLEdge product invent in this repo.
- **Honesty `c` — tip portal service and client status look (#177)** — `ops/tip_access_portal` `/` and `/status` probe configured MemNet listeners (`MEMNET_STATUS_PROBES` / `MEMNET_TIP_MCP_PROBE`; HTTP 401 still counts as up). Admin sees probe targets and Bearer last-used / call counts (`GET /auth/validate` records use). Look only: no restart, mutate, or `session_close`. `MemNetUsageDashboard.httpImplemented` stays `false` (`unparksUsageDashboard=false`). tip≠face.
- **Honesty `c` — tip MemNet access portal (sidecar) (#175)** — `ops/tip_access_portal` (`memnet-tip-portal`) implements `TipMemNetAccessPortal` outside `MemNetSystem` (`MN-REQ-06.8` / `MN-VER-06-S05`). Admin Szu-Wei mints invites; Google login; Bearer shown once (hash stored) for keyed tip MCP at `https://memnet.139-59-255-181.nip.io/mcp`; `GET /auth/validate` for nginx `auth_request`; unauthenticated WWW MemNet refused; forward to Pi tip. tip≠face. Not a sysmledge product and not an `openProject` key page. `portalWebImplemented=true`; `inventOnly=false`; `sellsInvent2Green=false`. Outside the Hatch wheel.
- **Honesty `c` — tip MemNet access portal (invent) (#174)** — `TipMemNetAccessPortal` outside `MemNetSystem` (`MN-REQ-06.8` / `MN-VER-06-S05`). Admin Szu-Wei mints invites; Google login; Bearer for keyed tip MCP at `https://memnet.139-59-255-181.nip.io/mcp`; unauthenticated WWW MemNet refused; forward to Pi tip. tip≠face. Not a sysmledge product and not an `openProject` key page. Invent only (`portalWebImplemented=false`). No claim invent_2_green.
- **Package identity 0.19.13** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19** so post-0.19.12 tip can upload (0.19.12 already on PyPI).

## [0.19.12] - 2026-09-21

### Changed
- **Honesty `c` — skills: SSOT→code tracker; drop drifting code map (#171)** — Add `.cursor/skills/sysml-ssot-to-code/` (implementation ledger). Drop the duplicate `memnet-reference` code-map table (stale `cli/` path). Drop pack-only `sysml-allocate-generator` / hardware-generator teach from the relatives cache map (those folders are not vendored here). Route from `SKILL-GRAPH.md` / `AGENTS.md`. Same goldfish loop.
- **Honesty `c` — SSOT parts allocate to live code (one wheel, many hosts) (#171)** — `SoftwareAllocate` + `ImplementationTracker` (`MN-REQ-06.7` / `MN-VER-06-S04`). One Hatch `memnet-llm` wheel; MemNet MCP tip/ops (`tipIsFace=false`); cousin `sysmledge` not in the wheel (`mustNotInventUploadBind`). Not N-server (#47).
- **Honesty `c` — device MemNet services, one MemNet MCP at the droplet (tip≠face) (#170)** — `MemNetOpsFleet` outside `MemNetSystem`; one MemNet tip/ops MCP at droplet; Pi tip MCP allowed for ops; product invent face = `sysmledge`. Dual-MCP remeter: product Q → `sysmledge`. `MN-REQ-06.6` / `MN-VER-06-S03`. Not #47.
- **Package identity 0.19.12** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19** so #170+#171 tip can upload (0.19.11 already on PyPI).

- **Honesty `c` — configurable `session save` on TTL expiry** — Off unless ``MEMNET_SAVE_ON_EXPIRE``. Then explicit `session save --file` writes an expired in-RAM session (drops the id; `@WRN: session_expired_saved`). ``MEMNET_EXPIRE_SNAPSHOT_DIR`` auto-writes `{session_id}.snap` on purge/get expire. Default off: `session_expired` as before. Not Neo4j. Same goldfish loop. No Hatch bump.
- **Honesty `c` — SysML expire-save + nest review** — `SnapshotStore` / `CapsPolicy` / `CmdSessionSave` / `CmdSessionLoad` / `EvExpireTtl` match configurable TTL file save (default off; RAM drop; file until user drop; load restores; not Neo4j). `MN-VER-01-S03`. Leftover archive still off `ProjectMemNet` load; dashboard still look-only. No Hatch bump.
- **Honesty `c` — leftover archive off ProjectMemNet load** — leftover_* / TierACodec / LegacyPipe* honesty moved to `sysml-models/models/archive.sysml` (`MemNetArchive`). `config.yaml` omits that file; `root.sysml` MUST NOT import it. Product nest uses leftover flags only (not leftover_* parts under Schema / GraphStore). One-page nest: [`sysml-models/outputs/product-nest-one-page.md`](sysml-models/outputs/product-nest-one-page.md). Teach path stays GQL; dashboard remains look-only (`httpImplemented=false`, `tipIsFace=false`). Same goldfish loop. No Hatch bump.
- **Honesty `c` — ImportGuard optional-soft teach** — Guidebook MUST teach Path-B `import_slice` / ImportAbsorb **without** an LLM key; **CheapLlmImportGuard** is user-selectable (set `MEMNET_IMPORT_GUARD_API_KEY` on serve to activate; leave unset = off; optional `BASE_URL` / `MODEL`; `--no-guard` one-shot skip). Soft review is not SSOT; hard gates always run after; transport failures soft-skip. Not `MEMNET_MCP_HTTP_TOKEN` / `session_token` / RSV `llm_id`. Feature stays — do not deprecate. No Hatch bump. See [`docs/LLM-GUIDE.md`](docs/LLM-GUIDE.md).
- **Honesty `c` — unsync checkpoint playbook** — Teach-only coordinator doctrine (roles, Architect I/O, Bind atoms, checkpoint kinds, soft-pass kills, aging-safe model policy). Cites [`docs/operations/multi-agent-sessions.md`](docs/operations/multi-agent-sessions.md), [`docs/application-notes/system/llm-system-dev-multitask.md`](docs/application-notes/system/llm-system-dev-multitask.md), and vendored [`memnet-multitask`](.cursor/skills/memnet-multitask/). Does **not** fork transport or parent-worker MUST. No Hatch bump. See [`docs/application-notes/system/llm-unsync-checkpoint-pipeline.md`](docs/application-notes/system/llm-unsync-checkpoint-pipeline.md).
- **Honesty `c` — bundled examples grammar hygiene** — Teach-only, same goldfish loop (`cue → pin_map → mutate`); not a usage-method `b`. `schema.sysml.example.txt` SCHEMA CON matches Path-B ingest fields (`name` `qname` `path` `sysml_kind` `kind` `recycle`; leftover nickname `id`). Connection ends stay edges (`connects` / `hasPort` / `typedBy`); no invented `ends` property. GQL demo/coding seeds banner leftover `id` as test nickname only (CLI/MCP `get("CFG01")` kept). Layer-era LAW constraint strings marked leftover fixture text, not product teach. Tiny `workflow.sysml.snippet.example.txt` MATCH by `qname`. `@TAG` pipe seeds stay at the same paths with strong leftover-pipe banners (generators emit the same). No pin_map/mutate API change. No N-server. Hatch stays **0.19.11**.

- **Docs — CON-as-node citation** — Schummer & Hyba (2022) ([arXiv:2201.06363](https://arxiv.org/abs/2201.06363)) as primary SysML→LPG precedent for MemNet `:CON` as a node (`:HYPERNODE`, not a bare edge). No Hatch bump. See [`docs/operations/honesty-c-wire-audit.md`](docs/operations/honesty-c-wire-audit.md).

## [0.19.11] - 2026-09-20

### Changed
- **Honesty `c` — catalog cross-session satisfy locators (#168)** — Tip SemVer so [#168](https://github.com/chouswei/MemNet/pull/168) can upload; PyPI already has **0.19.10** (2026-09-12). Catalog Snap names cross-cut `satisfies` with locator stubs (`session=` + `qname=` / `requirementId=`). Interiors MUST NOT grow a dangling dest. `CousinSysMLEdge` records `mustNotInventUploadBind=true` (distinct `pin_map`, not SSOT, no product face in this repo). Same goldfish loop. Numbered extras **0.10–0.19** unchanged. No 0.20 extra. Hatch **0.19.11**; last published PyPI remains **`memnet-llm==0.19.6`** until upload. Do not claim tip=face.
- **Package identity 0.19.11** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch is **0.19.11**; last published PyPI remains **0.19.6** until upload.

## [0.19.10] - 2026-09-12

### Changed
- **Honesty `c` — CueMiss / Peak_L vs CueConflict (H3)** — `pin_map` last-resort Peak_L on a codebook miss (MATCH_L empty) was emitting `## CueConflict |Q|=N` when residual-degree peaks were many. That mark is dishonest: CueConflict means BoundedMatchFind `total>1` (or leftover nickname multi-hit), not “locator miss then Peak_L”. Miss now emits `## CueMiss MATCH_L=0` and `## Peak_L |Q|=N`. Same goldfish loop. `find` still skips Peak_L. Package **0.19.10** patch on **0.19**. Numbered extras **0.10–0.19** unchanged. No 0.20 extra. Hatch **0.19.10**; last published PyPI remains **`memnet-llm==0.19.6`** until upload. Surfaces: [`docs/operations/honesty-c-wire-audit.md`](docs/operations/honesty-c-wire-audit.md); wire: [`docs/grammar/gql-wire-profile.md`](docs/grammar/gql-wire-profile.md) §5.2.
- **Honesty `c` — snapshot locator drop warn (H2)** — `session_save` / `emit_record` persist SCHEMA columns only. RAM extras such as Path-B `qname` vanish if the map omitted them. `write_snapshot` now warns `@WRN: snapshot_schema_drop|TAG.key not in SCHEMA…` for locator keys `qname`, `path`, `requirementId`, `skill_id`. Does not rewrite app SCHEMA. Does not refuse Path-B ingest. SHALL NOT silently add columns.
- **Package identity 0.19.10** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch is **0.19.10**; last published PyPI remains **0.19.6** until upload.

## [0.19.9] - 2026-09-12

### Changed
- **Honesty `c` — Path-B SysML `connection` → CON** — Teach already maps SysML connection / link to `:CON` (`connectionDef` / `connectionUsage` / `linkUsage`). Path-B `ingest_sysml` was wrong: `_KIND_FOR_KW` mapped `connection def` to **PRT**, and `_DEF_HEAD` omitted bare `connection` / `link` usages, so Foam `connections.sysml` defs and deploy usages projected CON=0. Code now maps `connection def` / `connection` / `link def` / `link` to CON, sets `kind` to the closed enum, and emits cheap `typedBy` / `hasPort` / `connects` when end names already exist. Nest `contains` / `satisfies` unchanged. Map `schema.sysml.example.txt` lists SCHEMA CON (canonical kind was already CON). Same goldfish loop (`cue → pin_map → mutate`); not a new agent step. Package **0.19.9** patch on **0.19**. Numbered extras **0.10–0.19** unchanged. No 0.20 extra. Hatch **0.19.9**; last published PyPI remains **`memnet-llm==0.19.6`** until upload. Surfaces: [`docs/operations/honesty-c-wire-audit.md`](docs/operations/honesty-c-wire-audit.md). See also Schummer & Hyba 2022 `:HYPERNODE` ([arXiv:2201.06363](https://arxiv.org/abs/2201.06363)).
- **Package identity 0.19.9** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch is **0.19.9**; last published PyPI remains **0.19.6** until upload.

## [0.19.8] - 2026-09-09

### Changed
- **Honesty `c` — snapshot leftover nicknames on every record** — Catalog PKG mint in 0.19.7 was not enough: mission `session_save` still emitted empty leftover `id` (`@TSK: |TSK_model_vfdl2|…`) so `session_load` failed `invalid_id|id length got 0`. Snapshot emit now mints stable leftover `sn_<kind>_<digest>` from GraphElement hid (rewrite EDG `src`/`dist` hid→nick). `parse_line` / load mint the same class of nick when the first field is empty. GraphElement identity stays the hid; optional `id` is nickname only. SHALL NOT mint `TSK_model_*`. SHALL NOT teach identity-by-id. Cue / `pin_map` stay kind + locators.
- **Honesty `c` — camelCase relation types on leftover pipe** — Product GQL uses `:inFile` / `:declaredIn` / `:typedBy`. Snapshot `@REL` / `@EDG` load no longer rejects them (`invalid_relation` vs `^[a-z][a-z0-9_]*$`). `RELATION_PATTERN` is `^[a-z][a-zA-Z0-9_]*$`. Seed relations include those product verbs. Package **0.19.8** patch on **0.19**. Numbered extras **0.10–0.19** unchanged. No 0.20 extra. `operatorCount` stays 2. Hatch **0.19.8**; last published PyPI remains **`memnet-llm==0.19.6`** until upload. Surfaces: [`docs/operations/honesty-c-wire-audit.md`](docs/operations/honesty-c-wire-audit.md).
- **Package identity 0.19.8** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch is **0.19.8**; last published PyPI remains **0.19.6** until upload.

## [0.19.7] - 2026-09-08

### Changed
- **Honesty `c` — catalog Snap leftover nicknames** — `snap_model` catalog PKG rows mint a leftover `pkg_*` nickname on CREATE so `# memnet-snapshot-v1` emit has id length 1–64 and `session_save` → `session_load` round-trips. GraphElement identity stays the hid; optional `id` is nickname only. Cue / `pin_map` stay kind + `qname` / locators (nickname stays off shaped read). SHALL NOT mint `TSK_model_*`. SHALL NOT teach identity-by-id. Package **0.19.7** patch on **0.19**. Numbered extras **0.10–0.19** unchanged. No 0.20 extra. `operatorCount` stays 2. Hatch **0.19.7**; last published PyPI remains **`memnet-llm==0.19.6`** until upload. Surfaces: [`docs/operations/honesty-c-wire-audit.md`](docs/operations/honesty-c-wire-audit.md).
- **Package identity 0.19.7** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch is **0.19.7**; last published PyPI remains **0.19.6** until upload.

## [0.19.6] - 2026-09-07

### Changed
- **Honesty `c` — Truncation on clipped `pin_map`** — When a hard cap clips ShapeWalk (`max_rows` \(M\), hop \(k\) vs `max_depth`, fan-out, or `view=shell` grain), the shaped emit **MUST** carry `## Truncation truncated=true M=… omitted=… reason=…` (CueConflict / Reserves family). Caps stay hard; SHALL NOT silent-clip. When the offer fits, the mark is absent. `SHAPE_DROP_KEYS` / hid honesty unchanged. Export header MAY add `truncated=1`. Package **0.19.6** patch on **0.19**. Numbered extras **0.10–0.19** unchanged. No 0.20 extra. `operatorCount` stays 2. Hatch **0.19.6**; published as **`memnet-llm==0.19.6`**. Surfaces: [`docs/operations/honesty-c-wire-audit.md`](docs/operations/honesty-c-wire-audit.md).
- **Package identity 0.19.6** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch and PyPI are both **0.19.6**.

## [0.19.5] - 2026-09-06

### Changed
- **Honesty `c` — store-identity keys off shaped emit** — Audit after [#148](https://github.com/chouswei/MemNet/pull/148): nickname `id` was already off `pin_map`, but `DROP_KEYS` was not a real strip. `hid` / `_memnet_hid` / `elementId` on `Record.fields` could still appear on GQL emit. SSOT is `SHAPE_DROP_KEYS` in `memnet.models`, applied in `_emit_props` (mutate ack and shaped present) and jsonl. Nickname `id` stays off **shaped read** only. RSV product errors no longer print hid. Ranking excludes `elementId` as well as hid / nickname. Package **0.19.5** patch on **0.19**. Numbered extras **0.10–0.19** unchanged. No 0.20 extra. `operatorCount` stays 2. Published as **`memnet-llm==0.19.5`**. Do not dump \(S\). Do not invent `rag_query`. **1.0** stays unclaimed. Surfaces: [`docs/operations/honesty-c-wire-audit.md`](docs/operations/honesty-c-wire-audit.md).
- **Package identity 0.19.5** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch and PyPI are both **0.19.5**; 0.19.5 honesty `c` (`SHAPE_DROP_KEYS`) is published.

## [0.19.4] - 2026-09-04

### Changed
- **Honesty `c` — nickname `id` off `pin_map` emit** — Shaped `pin_map` (outline, CueConflict, find hits, export) **MUST NOT** print nickname property `id` on nodes or edges. Same effect as `DROP_KEYS={id,hid}` on the wire text. Hid already stays off. Ranking still excludes nickname from the rank key ([#147](https://github.com/chouswei/MemNet/pull/147)). Cue / find / `match_nickname` MAY still look up a nickname the agent cues by — that is not identity and not emit. STM Prediction 3 generation half: RAW pin_map with nickname on wire failed under hid/CREATE-order/nickname permutation; canonical strip of `id`/`hid` passed. Package **0.19.4** patch on **0.19**. Numbered extras **0.10–0.19** unchanged. No 0.20 extra. `operatorCount` stays 2. Caps stay hard. Do not dump \(S\). Do not invent `rag_query`. **1.0** stays unclaimed. Published as **`memnet-llm==0.19.4`**. Git tag `v0.19.4` on the [#148](https://github.com/chouswei/MemNet/pull/148) merge (`1242c467`).
- **Package identity 0.19.4** — Hatch / `project.toml` / `memnet.__version__` honesty cut on **0.19**. Hatch and PyPI are both **0.19.4**; [#148](https://github.com/chouswei/MemNet/pull/148) nickname-off-`pin_map` honesty `c` is published.

## [0.19.3] - 2026-08-20

### Changed
- **Package identity 0.19.3** — Hatch / `project.toml` / `memnet.__version__` patch on **0.19**. Numbered extras **0.10–0.19** are unchanged (no new extra row). **1.0** stays a claim of 0.5–0.8. Last published PyPI wheel remains **`memnet-llm==0.19.0`** until upload. Git tag `v0.19.3` after merge.
- **Session cap 1024** — Default `Caps.max_sessions` is **1024** (`MEMNET_MAX_SESSIONS` still overrides). Session nests stay live (catalog + interiors, parallel `TSK_*`, several models/agents, sliding TTL leftovers). `open_session` / snapshot load still raise `limit_exceeded` with `sessions|{n+1}/{max}`. Named strata; not ANN. Do not claim **1.0**. Do not start #47.

### Added
- **MCP `session_close`** — wraps CLI `session close` (SessionLifecycle; arg `session`; does not dump \(S\)). `session_list` / CLI `session list` emit `@STAT: sessions|n/max` then the live ids so MCP `_run(["session", "list"])` stays one shape. leftover `add` / `update` / `query_warm` stay leftover façades. SysML: `CapsPolicy.maxSessions=1024`; `CmdSessionClose` nested on `McpFacade` / `CliFacade`. Do not claim **1.0**.

## [0.19.2] - 2026-08-20

### Changed
- **Package identity 0.19.2** — Hatch / `project.toml` / `memnet.__version__` patch on **0.19**. Numbered extras **0.10–0.19** are unchanged (no new extra row). **1.0** stays a claim of 0.5–0.8. Last published PyPI wheel remains **`memnet-llm==0.19.0`** until `scripts/publish.sh --upload` (this environment has no Twine token unless set as `TWINE_PASSWORD`). Git tag `v0.19.2` after merge.
- **Skills vendor (core)** — This checkout is the MemNet skill vendor. Core: `memnet-use`, `mcp-memnet`, `memnet-format`, `memnet-nested-sessions`, `memnet-multitask`. Build: `memnet-reference`. Specialists: codebase snap + `sysml-*`. Index [`.cursor/skills/README.md`](.cursor/skills/README.md). Hub descriptions no longer steal specialist triggers. Maps, CapsPolicy `session_acl_*`, look-loop `session=`, and leftover `add` as TARGET are honest against `memnet_mcp/server.py`. Do not claim **1.0**. [#142](https://github.com/chouswei/MemNet/pull/142).

## [0.19.1] - 2026-08-20

### Removed
- **Stale LLM-noise docs** — Dropped Layer/Tier A archive, line-codec goldens under `docs/grammar/examples/`, historical pointers (`ROADMAP-0.5.md`, `gql-model-exam.md`), leftover design theses (harness / RAG relatives / Neo4j rethink / field-formulas / grammar-design / ANTLR notes), leftover `NEW` mint and novel-cut RPG case studies, and ignored archive pytest. Agent teach is GQL only (`docs/grammar/gql-wire-profile.md`). Engine leftover codecs stay in `memnet.tier_a` / `memnet.layer` (rejected on mutate). Do not restore those files as doctrine. [#139](https://github.com/chouswei/MemNet/pull/139).

### Changed
- **Package identity 0.19.1** — Hatch / `project.toml` / `memnet.__version__` patch on **0.19**. Numbered extras **0.10–0.19** are unchanged (no new extra row). **1.0** stays a claim of 0.5–0.8. Last published PyPI wheel remains **`memnet-llm==0.19.0`** until `scripts/publish.sh --upload` (this environment has no Twine token). Git tag `v0.19.1` after merge.
- **Docs layout (job folders)** — Live docs sit under `docs/grammar/` (GQL wire + math), `docs/cabinet/` (durable adapters), `docs/extras/` (numbered extras / ACL design), `docs/operations/` (Multitask), `docs/application-notes/{system,domains,examples}/`. Index load order: [`docs/README.md`](docs/README.md). Historical changelog rows keep old paths. [#140](https://github.com/chouswei/MemNet/pull/140).
- **Skills: GraphElement cue, not leftover `id`** — In-repo skills cue `pin_map` with `kind` + locators on `goal` / `name` / `qname` / `path` / `requirementId`. MATCH/SET the same. leftover `locators=['id=…']`, `MATCH ({id})`, `id:'NEW'`, and `+ TSK [NEW]` named leftover. Do not claim **1.0**. [#137](https://github.com/chouswei/MemNet/pull/137).
- **Skills refactor (0.19 teach)** — Product loop is cue `pin_map` + **`mutate`**. leftover `add`/`update` / `id:'NEW'` / `anchor=` / `query_warm` named leftover. MCP map includes `snap_model`, `session_list`, `export_pin_map`; no `read_get`. SysML skills default to this repo’s `sysml-models/`. Index: [`.cursor/skills/README.md`](.cursor/skills/README.md). Do not claim **1.0**.

## [0.19.0] - 2026-08-20

### Changed
- **Package identity 0.19.0** — Hatch / `project.toml` / `memnet.__version__` catch up with numbered extras **0.10–0.19** (identity through pin-map export). Git tag `v0.19.0` remains coordinator. PyPI **`memnet-llm==0.19.0`** is published (wheel + sdist, 2026-08-20). **1.0** stays a claim of 0.5–0.8 (this cut is not 1.0).
- **memnet-nested-sessions** — Look loop, already-built interiors, parallel `TSK_*` when the parent shell is clear. [`.cursor/skills/memnet-nested-sessions/`](.cursor/skills/memnet-nested-sessions/). Do not claim **1.0**.
- **memnet-use (how to use MemNet)** — In-repo hub skill [`.cursor/skills/memnet-use/`](.cursor/skills/memnet-use/): goldfish loop; specialists `mcp-memnet` / `memnet-format` / `memnet-multitask`. Distinct from `memnet-reference` (build this product). Do not claim **1.0**.
- **MemNet application skills in-repo** — Vendor `mcp-memnet`, `memnet-format`, `memnet-multitask`, `memnet-codebase-snap` under `.cursor/skills/` (from [cursor-user-skills](https://github.com/chouswei/cursor-user-skills); not the whole pack). Cloud VMs load these here. Doctrine SSOT remains `docs/`. Index: [`.cursor/skills/README.md`](.cursor/skills/README.md). Do not claim **1.0**.
- **SysML modelling note + nest-cut case study** — Note = loop (two token laws: relatives of one cue; sub-unit in a separate session; look loop one \(S\) per generate; parallel `TSK_*` when the parent shell is already in `.sysml`). Case study = evidence Turns A–I (product tree, VehicleUsages, elan8, already-built reuse, parallel interiors). As-is leftover: `max_rows` clip, package-grain Snap, `_DEF_HEAD` misses `interface`/`subsets`/`connect`. [`docs/application-notes/llm-sysml-v2-modeling.md`](docs/application-notes/llm-sysml-v2-modeling.md). Do not claim **1.0**.
- **Façade leftover honesty (2026-08-20 gap scan)** — Product write is MCP/CLI `mutate` (GQL Commit: CREATE/MERGE/SET/DELETE; no NEW mint). leftover `add`/`update` remain leftover-named (Path-B pipe seeds still use leftover `add`; they do not mint NEW). leftover CLI `read get` unshipped from the product CLI (`leftoverReadGetNested=false`); MCP still has no `read_get`. Product `pin_map` teach/schema is cue / codebook tokens / session; leftover `--anchor` / `anchor=` named leftover. Empty q is 0.11 outline **regardless of view**; `view=shell` is grain on a seed. leftover `import-slice --id-policy` named leftover (keep = leftover MERGE-as-lookup). leftover MCP `query_walk` and CLI `query neighbors|path|context|walk` named leftover; `query context` is not `require_anchor` as product law. No `rag_query`. Do not claim **1.0**.
- **Example docs vs leftover dialect** — Bundled `parts/common/memnet/memnet/examples/` README and headers no longer teach Tier A / Layer / `+/~/-` mutate. Coding seed locators match 0.9.0 (`cli.py` line numbers, MCP `session_load`/`save`). InvAmp math example dropped retired Layer ASCII (archive remains `docs/grammar/archive/`). `memnet examples add` samples are GQL CREATE. Do not claim **1.0**.
- **Docs / nest honesty** — `system-design-notes.md`: CueConflict `implemented=true`; extras 0.10–0.19 in package 0.19.0; pin_map default goldfish from a cue (not “when leftover-anchored”). `leftover_empty_seed_skip` doc: engine now outlines empty q (do not flip `SessionOutline.implemented` or `SameThingAbsorb.implemented`). Skill: PyPI `memnet-llm` is **0.19.0**, Hatch **0.19.0**. Playbook + application notes: leftover NEW / `--anchor` / leftover `add` named leftover; GQL Commit via `mutate`.

### Added
- **GraphGlot parse front** — [#109](https://github.com/chouswei/MemNet/issues/109) @ 73a63c9b. Accept parse calls PyPI `graphglot>=0.14.2` (Apache-2.0; [`NOTICE`](NOTICE)); MemNet product gate still rejects Layer and free WITH / UNWIND / CALL / unbounded MATCH…RETURN even when GraphGlot parses them. Not a second accept dialect and not a store. No TCK claim. Grammar spelling SSOT remains vendored [`docs/grammar/openCypher.bnf`](docs/grammar/openCypher.bnf). leftover `by_id` / `id_first` / `NEW` stay leftover honesty. Do not claim **1.0**.
- **0.18 Peak_L last-resort** — Topology cue on residual \(\rho^*\) (incident edges except hierarchical `contains`; hide recycled) when codebook tokens miss MATCH_L. Still one Recall: RelativeSeed → ShapeWalk → `pin_map`. Peak is a cue, not a third operator. Empty \(q\) stays 0.11 outline (Peak SHALL NOT hijack). Peak is **not** default goldfish (`defaultGoldfish=false`). Two peaks emit CueConflict (SHALL NOT absorb in Recall; SHALL NOT silent MERGE-by-name). V9 paradox pytest: contains-parent raw degree is not \(\rho^*\). Hid stays off the wire. leftover `--anchor` / NEW stay leftover. `operatorCount` stays 2. `liveNeo4jClaimed` stays **true**. `RagHostHook.implemented` stays **true** (extra **0.17**, outside `MemNetSystem`). No `rag_query`. Do not claim **1.0**.
- **0.17 HostSearch locators** — `RagHostHook.implemented=true` **outside** `MemNetSystem` (`memnet.rag_host_hook`). Cue → locators or skip (fail-open). Optional `MEMNET_HOST_SEARCH_URL` (do not vendor a RAG server); MAY consume extra **0.16** library locators. Commit via existing MutateGate / Path-B ingest. MUST NOT absorb. MUST NOT `rag_query` MCP. MUST NOT Snap-on-session. MUST NOT fuse RRF / PPR / Leiden into `pin_map`. Hid / generate / chunk bodies stay off the emit. leftover ingest `allocate_from_locator`-as-PK stays leftover. `hostSearchInsideSystem` stays false. `liveNeo4jClaimed` stays **true**. Cousin nest stays false. `operatorCount` stays 2. Do not claim **1.0**. Peak_L is extra **0.18**.
- **0.16 two Neo4j namespaces** — same Neo4j process; cabinet database (`MEMNET_NEO4J_DATABASE`, default `neo4j`) vs optional library database (`MEMNET_NEO4J_LIBRARY_DATABASE`). Skip the library bind when the name is unset. Library port emits **locators only** (`generate=false`). MUST NOT hydrate \(S\) from the library database; MUST NOT flush session pins into it. Two cabinet **URLs** still require `MEMNET_DURABLE_BACKEND`. MUST NOT fuse RRF / PPR / Leiden / ANN into `pin_map`. `RagHostHook.implemented` stays **false** (0.17). No `rag_query` MCP. No Snap-on-session. Server not vendored. LLM MUST NOT talk Bolt. Hid / elementId / `_memnet_hid` stay off CLI/MCP/GQL emit. `liveNeo4jClaimed` stays **true**. Cousin nest `liveNeo4jClaimed` stays false. `operatorCount` stays 2. Do not claim **1.0**.
- **0.14 Live Neo4j claimed** — operator proof on rpi5-syson @ d23cc71 (`/home/instmeasure/venvs/memnet`; version string still 0.9.0). `merge_pattern: hid`; `flush_cypher_has_hid_merge: yes`; `live_round_trip: yes`. Nodes `COM_acme_live_neo4j`, `TSK_mission_q3`; edge `(TSK_mission_q3)-[:ABOUT]->(COM_acme_live_neo4j)` `E_about_q3`. Flush MERGE used `{_memnet_hid: $hid}`. Hydrate first MATCH by hid got zero rows (cabinet hid ≠ leftover nickname); leftover-nickname hydrate after hid miss returned the ego + ABOUT. `hydrate_match_hid: no`. Honest note: live round-trip yes; hid flush; leftover-nickname hydrate after hid miss. Do **not** write hydrate-by-hid proven on live. `liveNeo4jClaimed=true`. Server not vendored. Skip live pytest unless `MEMNET_NEO4J_URL`. Hid stays off CLI/MCP/GQL emit. Do not claim **1.0**. InvenTree/droplet untouched. Not a close of [#65](https://github.com/chouswei/MemNet/issues/65).
- **0.19 pin-map export** — CLI `memnet export pin-map` / MCP `export_pin_map` writes out a cue `pin_map` as shaped GQL (empty q = 0.11 outline, not a dump of \(S\)). Hard bounds stay. CueConflict if \(|Q|>1\). Ingest is not export. Distinct from session snapshot and from ImportAbsorb / `export_working_memory_slice`. Chat dump is not export. leftover ids are not law; hidden handle stays off the wire. MUST NOT MERGE-by-id on the way out; MUST NOT `rag_query`. Re-ingest / identity merge (MN-REQ-11.5 SHOULD) and `.sysml` file generation remain a later path. Ingest no longer satisfies MN-REQ-11.1–11.5. Do not claim **1.0**. `liveNeo4jClaimed` stays **true** (0.14; this extra does not own the Neo4j claim).
- **0.15 catalog Snap + session strata + model Snap** — `Snap(model)` mints a catalog session plus package interiors (kind band / child package only when an interior exceeds about 2\(M\)). Catalog pins carry `session=` + `qname=` locators (properties). List those ids; look = `pin_map`; join = Path-B Absorb of a **slice**. CLI `memnet snap model`; MCP `snap_model` / `session_list`. ImportAbsorb stays pattern match; ingest locators stay properties. Hid stays off the wire. Do not claim **1.0**. Catalog cut's own fence: this extra does not own `liveNeo4jClaimed` (product claim stays **true** from 0.14). **MUST NOT:** ANN-rank sessions; Absorb a whole \(S\); dump one model into one session; revive Layer; one session per TSK or per REQ; invent a store key.
- **0.11 session outline** — Empty cue is Recall of \(S\): kinds that exist plus LIMIT exemplars with actual labels and properties (`## outline`), **regardless of `view`**. Dark session joins the handed session id and asks the session, not a node. Still one Recall operator. `view=shell` is grain on a seed — **not** the outline. CueConflict if exemplars collide on a name cue (two roots stay two). leftover empty-seed skip is leftover only. Hidden handle stays off the wire. SameThingAbsorb not this cut. Do not claim **1.0**. Product `liveNeo4jClaimed` is **true** (0.14; not this outline cut). SysML nest `#118` stays `SessionOutline.implemented=false` (engine honesty; no nest fight).
- **0.13 goldfish caller contract** — Playbook + MCP/CLI: each turn `pin_map(q)` (or empty-q outline); **drop** prior map rows from the prompt; sparse Δ; env blobs stay in the harness. Pytest: a stuffed history of maps is a fail (`stuffed_maps`). `view=shell` remains grain on a seed (not 0.11 session outline). leftover `--anchor` is leftover, not TARGET law. Sibling user-pack may absorb caller text later; this repo owns the fail. Do not claim **1.0**. Product `liveNeo4jClaimed` is **true** (0.14; not this caller cut).

### Changed
- **0.12 SameThingAbsorb** — Commit rule after CueConflict: `MATCH (a:Label {…}), (b:Label {…}) SET a += b` collapses two live pattern nodes (labels+properties; `aka` on the survivor). Agent-gated; find/`pin_map`/MERGE when \(|Q|>1\) still emit CueConflict and do not absorb. Distinct from ImportAbsorb (Path-B slice; SHALL NOT entity-resolve). Hidden handle stays off the wire. Not a product verb. SysML `SameThingAbsorb.implemented` stays **false** (Sysmler nest pin). Empty-q outline (0.11) SHALL NOT absorb. Do not claim **1.0**. Product `liveNeo4jClaimed` is **true** (0.14; not this absorb cut).

- **0.10 identity cut** — GraphElement is identity; hidden handle off the wire; optional `id` is a nickname. `CREATE ()` is legal. MERGE/SET/DELETE by labels+properties. `pin_map` from cue; CueConflict on find/`pin_map` emit when \(|Q|>1\). SCHEMA is not `id_first`. leftover NEW mint, leftover `require_anchor`, leftover `read_get`, ingest `allocate_from_locator` as PK, import MERGE-by-id, and leftover `id_policy keep|reject|remint` as product commands stay leftover (not taught). Do not claim **1.0**. Product `liveNeo4jClaimed` is **true** (0.14; not this identity cut). Neo4j adapter flush uses hidden-handle pattern MERGE (not `{id}`).
- **0.10 follow-up (hid off the product wire)** — Internal `_elN` / `hid` MUST NOT appear on CLI stdout, MCP emit, GQL ack, or jsonl. MERGE ack is labels+props / nickname only. MCP does not register leftover `read_get`. AgensGraph client MERGE uses `_memnet_hid` (same pattern as Neo4j; no live-Agens claim; server not vendored). leftover IdAllocator NEW mint and import remint tests are named leftover, not product contracts.
- **Cabinet hydrate MATCH by hid** — Neo4j / AgensGraph flush MERGE and hydrate ego MATCH share `_memnet_hid`. ABOUT / edges MATCH the same COM hid (not leftover nickname `COM_acme_live_neo4j` as the cabinet key). Official fixture flush then hydrate by the **same hid** that was written. leftover `id` is a property filter after hid miss only. Tests assert hid MERGE, not `MERGE (n:COM {id:`. Live 0.14 claim uses leftover-nickname hydrate after hid miss (see 0.14 note). Hidden handle stays off CLI/MCP/GQL emit.

### Removed
- **`docs/grammar/MemNet.g4` from the live tree** — unused ANTLR stub (never generated into the engine). Quarantined as [`docs/grammar/archive/antlr/MemNet.g4`](docs/grammar/archive/antlr/MemNet.g4). Product wire stays GQL; line-dialect twin stays `memnet.tier_a` (rejected on mutate). **MUST NOT** codegen the stub as a second accept path.

### Added
- **SysML modeling skills in-repo** — cloud VMs can load the five SysML skill trees under `.cursor/skills/` (user pack is empty on those VMs).
- **Harness thesis (design)** — memory plane of a harness; few LLM tokens; relevant = Shape co-responds to \(q\); **many Flash-class calls**, not one stuffed generate. GitHub review plus **critical objections**: cache-hit dump, env-blob vs \(S\), Commit-before-Recall, cue \(q\), Letta closeness, unshipped goldfish caller. [`docs/grammar/memnet-harness-thesis.md`](docs/grammar/memnet-harness-thesis.md).
- **HostSearchBridge (design)** — optional host locators into existing MutateGate, **outside** `MemNetSystem`. No `rag_query` MCP. `RagHostHook.implemented=false`. Docs: `docs/grammar/memnet-host-search-nest.md`. Research: [#77](https://github.com/chouswei/MemNet/issues/77).

### Changed
- **SysML TARGET command surface is cue/pattern only** — agent/CLI/MCP SHALL NOT key tools on a store-key `id`; leftover `read_get` / NEW / AssignedIdMap / by_id / MERGE-by-id stay leftover engine honesty, not product commands (MN-REQ-07.5; MN-VER-07-S01).
- **RelativeSeed → ShapeWalk (one Recall)** — goldfish query is codebook tokens (kind / props / keyword); MATCH_L relative nodes are walk roots; pin_map walks from \(Q\) under one \(M\). leftover copy-id `--anchor` named leftover (MN-REQ-04.7; MN-VER-04-S02).
- **Math skeleton refined** — objects, operator **domains** (Recall/Commit goldfish; Absorb = Path-B join; Host Snap outside; hydrate = 0 tokens), three budgets (\(M\) rows ≠ prompt tokens ≠ 4 MiB frame), one \(S\) per generate, Snap homographs (host / model / not Shape), \(\mathrm{Peak}_L\) last-resort **inside** one \(S\). [`docs/grammar/math-skeleton.md`](docs/grammar/math-skeleton.md).
- **SemVer SSOT is `docs/ROADMAP.md`** — former `docs/ROADMAP-0.5.md` is a pointer so old links do not 404. One version table only.
- **SysML model Snap (design)** — one model → many sessions (catalog + package interiors). **Solves** as-is Snap’s `:contains` nest (PKG peaks, smashed abstraction layers, truncated ingest, Layer relapse). Not one session per `.sysml` file. [`docs/grammar/memnet-session-strata.md`](docs/grammar/memnet-session-strata.md).
- **leftover old extras numbering (not current law)** — historical plan row once listed 0.10 caller / 0.11 live Neo4j / 0.12 catalog Snap / 0.13 two namespaces / 0.14 HostSearch / 0.15 Peak_L / 0.16 export / 0.17 N-server. **Current** extras in package 0.19.0: 0.10 identity, 0.11 outline, 0.12 SameThingAbsorb, 0.13 caller, 0.14 live Neo4j claimed, 0.15 catalog Snap, 0.16 two namespaces, 0.17 HostSearch, 0.18 Peak_L, 0.19 export. N-server stays research [#47](https://github.com/chouswei/MemNet/issues/47). SSOT: [`docs/ROADMAP.md`](docs/ROADMAP.md).
- **Roadmap one picture** — [`docs/ROADMAP.md`](docs/ROADMAP.md): memory plane vs outer harness vs RAG vs cabinet; **1.0 = claim 0.5–0.8** (MAY tag from 0.9). Do not hold 1.0 for numbered extras.
- **Sessions as strata (design)** — partition haystacks into named sessions; goldfish one \(S\); join Absorb a slice. **SysML:** `Snap(one model) →` catalog + interiors (package grain). `ingest_sysml` 1→1 is as-is, not that Snap. Not Layer. [`docs/grammar/memnet-session-strata.md`](docs/grammar/memnet-session-strata.md).
- **RAG / Neo4j rethink (design)** — [`docs/grammar/memnet-neo4j-rag-rethink.md`](docs/grammar/memnet-neo4j-rag-rethink.md): verb table (Shape / Snap / Absorb / hydrate); option B two ports; option D catalog + Path-B Absorb; estimates.
- **Why RAG was hot** — [`docs/grammar/rag-relative-algorithms.md`](docs/grammar/rag-relative-algorithms.md): RAG solved **parametric ignorance of a private/changing corpus** (no fine-tune, less paste-the-library); it did not solve session goldfish. GraphRAG-class stacks are the same problem with a fancier retrieve.
- **MemNet ↔ Neo4j talk** — expand [`docs/grammar/neo4j-buffer.md`](docs/grammar/neo4j-buffer.md): what talks to what; key features on both sides; **RAG relatives** placed on Snap / Shape / cabinet. leftover design-era `liveNeo4jClaimed=false` in this bullet is leftover (product extra **0.14** claims true).
- **Version map locked (leftover snapshot of an older plan)** — 0.8 = GQL teach + shape for people; **0.9** = Neo4j client extra; 1.0 = 0.5–0.8 claimed. leftover Later-list in this bullet (Peak_L / HostSearch / N-server / export / live Neo4j as unclaimed) is leftover; current map is [`docs/ROADMAP.md`](docs/ROADMAP.md) (0.10–0.19 in package 0.19.0; N-server still research #47).
- **Host search cousins (design)** — four-job cut vs Microsoft GraphRAG / LightRAG / Letta archival; MemNet stays session goldfish. Grammar: `docs/grammar/memnet-host-search-nest.md`. Research: [#77](https://github.com/chouswei/MemNet/issues/77) note 22. No `rag_query`.
- **Local degree peaks (design, deferred)** — last-resort Recall seed. Raw degree picks `contains` parents; prefer live `TSK` then typed residual local max. [#77](https://github.com/chouswei/MemNet/issues/77) notes 23–25.
- **Snap vs Shape (design)** — host RAG **Snaps** corpus topics to locators; `pin_map` **Shapes** session neighbourhood \(\tilde{X}\). In-session TSK already on \(S\): seed then Shape — MUST NOT ANN the session. Grammar: `docs/grammar/math-skeleton.md`. [#77](https://github.com/chouswei/MemNet/issues/77) note 26.
- **Goldfish slice I/O (design)** — pin topic egos, fetch slices, Commit Δ into \(S\). Writeback is mutate, not Path-B Absorb. [#77](https://github.com/chouswei/MemNet/issues/77) note 27.
- **Goldfish I/O optimisation (design)** — one live `TSK` `pin_map`; leftover optional `view=shell` survey **on a seed** (not session outline); union-under-one-\(M\) leftover; sparse Δ. Cousins: PyG NeighborLoader, Graphiti `add_episode`, LightRAG dual-level grain, HiAgent replace. [#77](https://github.com/chouswei/MemNet/issues/77) note 28.
- **#77 research status after [#84](https://github.com/chouswei/MemNet/pull/84)** — notes 22–28 locked as design on `master`. Grammar status table: `docs/grammar/memnet-host-search-nest.md`. Leftover: HostSearchBridge ship. `Peak_L` is extra **0.18** (last-resort; never default goldfish).
- **Recall/Commit orthodox plan (docs)** — theorems as a base to build from; **all** examination/test is paradox (V1–V10, pytest, MN-VER). Stale GQL-wire “exam” (M2/M3 still “next”) dropped. Leftover goldfish (#73 find + union-under-one-\(M\)) ships in 0.5.0. `sysml-models/outputs/recall-commit-orthodox-plan.md`.
- **SysML wording nits after #82** — MN-VER-13-S01 now reads leftover Layer `deleteThisPr == false` (retire-from-wheel; not nested); coarse nest header places `RecallCommit` under `SessionLifecycle`; ImportAbsorb leaf renamed `nodesThenEdges` so it does not collide with operator `Commit`.
- **Product description** — mission working memory between LLM pipelines and data search; not RAG / GraphRAG. README, PyPI/`project.toml`, agent playbook, SysML framing.
- **Roadmap 0.5** — M1/M2/M3 done; leftover goldfish = 0.5.0. 0.6 honesty; 0.7 live cabinet. ACL / RSV / ingest are 0.4.x. Host search / GraphRAG stay out of the 0.5 engine.
- **Pinned role** — working set of a few technical documents, goldfish-fast (tens of MiB typical; hundreds of MiB still fine). README + host-search grammar.
- **Keyword/tag cues (design)** — in-session recall is SCHEMA-kind vocabulary as overlapping cues (human working memory); find by keyword then `pin_map`. Fuzzy for recall only — not ACL, not Absorb, not ANN. [#77](https://github.com/chouswei/MemNet/issues/77).
- **In-session retrieve vs graph-memory code** — goldfish is **serial** cue then `pin_map` (Graphiti center-distance / HiAgent current subgoal). Reject HippoRAG PPR+OpenIE, Graphiti RRF hybrid, and mem0 vector→prompt as engine. [#77](https://github.com/chouswei/MemNet/issues/77).

## [0.9.0] - 2026-08-19

### Added
- **Neo4j durable client** — `Neo4jAdapter` beside `AgensGraphAdapter` on the same `DurableStoreAdapter` hydrate/flush seam and one `DurableSyncOwner`. Optional extra `memnet-llm[neo4j]` (official driver only; server not vendored). Factory errors if both cabinet URLs are set unless `MEMNET_DURABLE_BACKEND` picks one. Unit/Bolt-stub tests always-on; `pytest -m neo4j_live` skips unless `MEMNET_NEO4J_URL`. SysML: `DurableBuffer.neo4j` with `implemented=true` / `liveNeo4jClaimed=false`. Docs: `docs/grammar/neo4j-buffer.md`.

### Changed
- **docs: 0.8 housekeeping for 1.0 claim** — live docs + application notes aligned to shipped 0.5–0.8 (find, honesty, live cabinet, GQL teach); Layer files stay archive/stub; PyPI lag (0.4.6) stated where install is taught. No engine cut.
- Package **0.9.0**. **1.0** stays 0.5–0.8 claimed (not a live-Neo4j / HostSearch / N-server / Peak_L gate). PyPI `memnet-llm` is still **0.4.6**.

## [0.8.0] - 2026-08-18

### Added
- **Product shape** — `docs/SHAPE.md`: named session \(S\), goldfish \(\tilde{X}\), gated \(\Delta\), same GQL alphabet, host Snap locators only, cabinet behind not instead.
- **Application-note contract** — cue then `pin_map`; MCP arg `session`; domain maps; in-process only for a single agent.

### Changed
- GQL-only teach for people: playbook, `AGENTS.md`, Multitask ops / `.mdc` honesty (RSV + Path-B ingest **shipped**; full ACL modes still to-be). Identity [#87](https://github.com/chouswei/MemNet/pull/87) rebased on 0.7 — `liveCabinetClaimed` stays true. Package **0.8.0**. No engine cut.

## [0.7.0] - 2026-08-18

### Added
- **Live AgensGraph cabinet proof** — `test_agens_live_flush_hydrate_round_trip` green against AgensGraph 2.16 when `MEMNET_AGENSGRAPH_URL` is set. `liveCabinetClaimed=true`. Server still not vendored; CI skips the live mark unless the URL is exported.

### Changed
- `AgensGraphAdapter`: autocommit after connect (flush must survive a later hydrate error); hydrate edges by id list among already-walked nodes (AgensGraph 2.16 `DuplicateAlias` / empty rematch).
- Version map: 0.5 goldfish; 0.6 honesty; **0.7 live cabinet**. Package **0.7.0**. Repo skill `memnet-reference` product **0.7.0**. Fake remains the always-on CI seam.

## [0.6.0] - 2026-08-18

### Added
- **V5 paradox** — five overlapping `pin_map` calls each prepend one `LAW01` (`test_v5_n_pin_maps_repeat_law`). Prefer one live `TSK`.
- **Offered durable** — process death = `session save` / `session load`. Playbook line in `docs/LLM-GUIDE.md`.

### Changed
- Version map: 0.5 goldfish shipped; 0.6 honesty; live AgensGraph after 0.6 before 1.0; `liveCabinetClaimed` stays false. Repo skill `memnet-reference` product **0.6.0**. Fake + skip unless `MEMNET_AGENSGRAPH_URL`.

## [0.5.0] - 2026-08-18

### Added
- **Goldfish paradox tests** — V1 isolated TSK, V3 `no_anchor`, V4 sparse `:owns`, V6 GQL `id_exists` (`tests/test_goldfish_paradox.py`).
- **BoundedMatchFind (#73)** — `memnet query find` / MCP `find`: `--limit` required; `--kind` / `--locator` / `--keyword`; seed nodes only; empty skip. Then `pin_map` a copied id.
- **Multi-ego `pin_map`** — repeatable `--anchor` / MCP `anchors`; one `max_rows`; one LAW prepend. V2 union budget test.
- **docs/SysML: 0.5 Recall/Commit math skeleton** — two operators only (`Recall(q)`, `Commit(Δ)`). Grammar: `docs/grammar/math-skeleton.md`. Model: `RecallCommit` nest; MN-REQ-13.1; MN-VER-13-S01.

### Changed
- Honesty: `BoundedMatchFind.implemented=true`; MN-VER-04-S01 / MN-VER-13-S01 find flags; playbook find-then-`pin_map`. Package version **0.5.0**.
- **GQL three elements** — ISO names **node** (vertex), **edge** (relationship), **property**. Labels name kinds; ports/law/`id` are property values. Wire profile + MN-REQ-02.

## [0.4.6] - 2026-08-13

### Added
- **CheapLlmImportGuard (#63 / MN-REQ-12.11)** — optional OpenAI-compatible soft ImportGuard adapter in `memnet-llm`. Off unless `MEMNET_IMPORT_GUARD_API_KEY` is set; optional `MEMNET_IMPORT_GUARD_BASE_URL` (default `https://api.openai.com/v1`) and `MEMNET_IMPORT_GUARD_MODEL` (default `gpt-4.1-mini`). Installed on `memnet serve` / IPC, MCP process start, and CLI `import-slice` when the key is present. Bounded slice summary only; maps allow|trim|reject → `ImportGuardDecision`. Transport/parse failure soft-skips (passthrough + `@WRN`). `--no-guard` still skips. Does not replace ImportAbsorb hard gates. SysML: `CheapLlmImportGuard.implemented=true`; MN-VER-12-S14 cites #63.

## [0.4.5] - 2026-08-13

### Added
- **PinMapIngest leftover domains (#64)** — `PinMapIngest_Codebase` / `_PcbaAto` / `_SkillsRules` with deterministic locator ids (no client `NEW`), MutateGate GQL commit, budgets. CLI: `memnet ingest codebase|pcba|skills`. MCP: `ingest_codebase` / `ingest_pcba` / `ingest_skills`. Schema examples beside Sysml. Model: `implemented=true` / `roadmapOnly=false`; MN-VER-12-S09 no longer treats leftover domains as must-not-assume.

## [0.4.4] - 2026-08-13

### Added
- **LocalIpcGateway (MN-REQ-06.2)** — real AF_UNIX share of the in-process session registry (same length-prefixed JSON protocol as TCP `memnet serve`). Env: `MEMNET_IPC_SOCKET`. CLI: `memnet serve --ipc` / `--ipc-path`. Client `dispatch` prefers IPC over TCP when the socket is listening. Closes #50.
- **NeighbourhoodReserve / RSV (MN-REQ-12.13, #30)** — ego leases with required `llm_id` + `ttl_s`; `reserve` / `extend` / `release` (CLI + MCP); MutateGate rejects foreign/missing holder on reserved ids; pin map may emit `## Reserves` / `RSV […]` present lines; expired leases auto-release. SysML nest under `SessionLifecycle`.
- **PinMapIngest_Sysml (MN-REQ-11.16 / #31)** — first Path-B pin-map ingest engine: selective SysML v2 `.sysml` → PKG/PRT/REQ/POR pins with deterministic ids from `qname=` / `requirementId=` / `path=` (no client `NEW`). CLI `memnet ingest sysml`; MCP `ingest_sysml`. Codebase / PCBA `.ato` / skills remain interface-only (`not_implemented`). SysML nest under `PinMapRoadmap` (four engines; Sysml first).
- **ImportAbsorb / `import_slice`** — Path-B session import into the lead SSOT with `keep` / `reject` / `remint`; optional host **ImportGuard** soft policy (`--no-guard` to skip). CLI `memnet import-slice`; closes #48 / #49.
- **CapsPolicy ACL** — shipped engine gates (off by default until `session acl-enable`): who (`caller`) / `pin_map` vs mutate / `WorkerWriteScope` hard reject / optional `missionId`+`lease` bind. Live AgensGraph / N-server not claimed.
- **Linux publisher** — `scripts/publish.sh` (Unix twin of `publish.ps1`): `hatch build` + `twine check`; upload only with `--upload` when `TWINE_PASSWORD` is already set (`TWINE_USERNAME` defaults to `__token__`).

### Changed
- **docs: one-path / 0.5.0 plan** — `docs/ROADMAP-0.5.md`; README “How to run (one path)” + known gaps; multi-layer Open § aligned; `memnet-pi` HTTP as default remote teach; Layer = 1.x teach / Tier A = legacy alias; Pi one graph owner (HTTP bridged to serve).
- **docs: application-notes Layer teach** — circuit notes + InvAmp example use CST `ports=` / `law=` / `--bind-->` as primary; Tier A `derives` / `connects_to` / paren arrows / `@TAG` pipe demoted to legacy pointers; `docs/README.md` + `LLM-GUIDE.md` Layer pointers; golden `docs/grammar/examples/layer/layer_09_inv_amp_good.txt`.
- **README rewrite** — short as-is engineer guide (install, session pipe, import absorb, ACL/transport, honest deferred); no live AgensGraph or N-server claim.

### Fixed
- **MutateGate `rename_id` batch rollback (#27)** — failed mutate batches undo node re-id / endpoint retargets so the graph is not left half-renamed.
- **README merge markers** — remove conflict markers left on master after Path-B ingest merge (#61); restore the short as-is page.

## [0.4.2] - 2026-08-08

### Added
- **MN-VER-12-G00** - group verification case for organisational parent MN-REQ-12 (`sysml-models/models/verify.sysml`).
- **`docs/application-notes/llm-system-dev-multitask.md`** - Multitask pattern for downstream `modelbasedPrj-*` system repos (MemNet mission SSOT + product SysML structural SSOT).
- **`docs/README.md`** - developers vs applications docs index.

### Changed
- **Multitask doc trail** - `docs/multi-agent-sessions.md`, `AGENTS.md`, `README.md`, and repo skill cross-link MN-REQ-12, verify package, and case study; product backlog table for deferred ACL / reserve / ingest / WorkerWriteScope (MN-REQ-12.7, MN-VER-12-S09).
- **Skill routing** - slim repo `memnet-reference` to product development; thin `memnet-multitask` rule; application notes point at user-pack `memnet-format` / `memnet-multitask`.

### Fixed
- **MCP streamable-http Host header** - FastMCP DNS-rebinding allowlist was left at localhost after LAN/`0.0.0.0` rebind, causing Cursor `Invalid Host header` (421) for `Host: 10.0.0.10:18766`. Refresh `transport_security` on HTTP start; add `MEMNET_MCP_HTTP_TRUSTED_HOSTS` (comma list; `*` disables). Binding `0.0.0.0` without an allowlist disables Host checks (with warning).

## [0.4.1] - 2026-08-07

### Added
- **MCP streamable-http** - opt-in remote Cursor `"url"` transport on dedicated port **18766** path `/mcp` (`memnet-mcp --transport streamable-http`). Env: `MEMNET_MCP_HTTP_HOST` / `PORT` / `PATH`; LAN bind requires `MEMNET_MCP_ALLOW_REMOTE=1` (mirrors serve allow-remote); optional `MEMNET_MCP_HTTP_TOKEN` bearer gate. Stdio and TCP `memnet serve` `:18765` unchanged. Docs: `parts/memnet-mcp/README.md`, `.cursor/mcp.json.example`.
## [0.4.0] — 2026-08-06

### Added
- **MCP/CLI `pin_map(view=)`** — optional grain on live pin map (additive to 0.3 `depth`/`max_rows`): teach `shell` (depth≤1 + soft ≤8 NODE / ≤12 EDGE) and `interior` (no soft shell cap); `flowchart`|`parts`|`statechart` accepted with shell-like budget (grain filters deferred). `query_warm` / `query warm` alias the same param. Unknown view → `@ERR: bad_view`.
- **Layer dialect engine slice (step 3)** — parallel `memnet.layer` / `LayerCodec` + MutateGate path: dual EDGE (`src_port`/`dist_port`/`wire` on EDG), structured `ports=` / `law=` on NODE (CST auto-registered), soft-validate before commit (mixed endpoints, law-on-EDGE, bag denylist, carries= bind-only); pin map emits Layer wire when ports marked. Coexists with 0.3 Tier A `--(rel)-->` path.
- **Numeric incremental update** — shared-dialect `~` patches accept `key+=N` / `key-=N` for int/float fields; create keeps plain `=`; pin map shows absolute values; `@ERR: bad_numeric` / `invalid_field` on misuse.
- **Field formulas design** — `docs/grammar/memnet-field-formulas.md` (relation-first: formula as EDGE/`derives`; same-node self-loop MVP; no expression engine).
- **llm-nodal-analysis-formulas.md** — nodal (node-method) mapping to MemNet NODE|EDGE and multi-field `derives`/`feeds` for KCL/Ohm; cross-links from circuit schematic + formula design docs.

### Changed
- **Efficiency test budgets** — soft local wall-clock guards raised for Windows host noise (exact 2000 ms, glob 3000 ms, AND 2000 ms, neighbours 3000 ms); correctness asserts unchanged.

## [0.3.6] — 2026-08-06

### Added
- **Serve hardening MVP** — TCP length-prefixed frames capped (default 4 MiB; `MEMNET_SERVE_MAX_FRAME_BYTES`); oversized requests return `@ERR: frame_too_large` without unbounded allocation.
- **Non-loopback bind gate** — `memnet serve` refuses `0.0.0.0` and other non-loopback hosts unless `MEMNET_SERVE_ALLOW_REMOTE=1` (warns when enabled). Escape hatch for existing LAN binds (e.g. `10.0.0.10`).
- **Serve protocol errors** — malformed JSON and handler failures return framed JSON envelopes instead of silent disconnects.

### Changed
- **docs/grammar/memnet-security-multi-agent.md** — notes partial MVP (bind + frame cap); session token/ACL still design-only.

## [0.3.5] — 2026-07-25

### Added
- **Shared-dialect `SCHEMA` for session maps** — `session open --map-file` prefers `SCHEMA KIND ; fields=id …` (`MemNet.g4` `schemaDecl` / `KW_SCHEMA`); legacy `@TAG: id|…` pipe still accepted on load; `tag_map_to_lines` emits SCHEMA; examples under `schema.*.example.txt` migrated.

## [0.3.4] — 2026-07-25

### Changed
- **llm-circuit-schematic.md** — §3 leads with shared-dialect kinds/fields; legacy pipe TagMap confined to `session open --map-file` only (not agent wire).

## [0.3.3] — 2026-07-25

### Added
- **application-notes/llm-circuit-schematic.md** — schematic grain (`CMP`/`PIN`/`NET`), undirected net convention, ideal op-amp golden rules in s-domain under negative feedback, nodal analysis atoms; s-domain as unifying linear frame (DC / \(j\omega\) / inverse Laplace as views); indexed from `docs/LLM-GUIDE.md`.

## [0.3.2] — 2026-07-24

### Added
- **MCP `pin_map` tool** — primary name for live pin map read; `query_warm` kept as deprecated alias (same params/behaviour).
- **CLI `query pin-map`** — preferred subcommand; `query warm` kept as deprecated alias.
- **Node re-id on update** — `~ [OldId] ; id=NewId` re-keys and retargets edge endpoints; occupied target rejects (`id_occupied`) unless `; merge=true` (nodes only).
- **Neighbourhood reserve design** — `docs/grammar/memnet-neighbourhood-reserve.md` (holder `llm_id` + TTL; MCP sketch; not implemented).

### Changed
- MCP/CLI help and docs teach `pin_map` / `pin-map` first; legacy `query_warm` / `query warm` noted as aliases.

### Notes
- Multi-agent same-session lost-update remains unmitigated in code (mutex only); primary fix is neighbourhood reservation (design), not optimistic `rev`.

## [0.3.1] — 2026-07-23

### Fixed
- **ASCII-only example header** — schema.coding.example.txt header uses ASCII only (hygiene after v0.3.0).

## [0.3.0] — 2026-07-23

### Added
- **Tier A agent surface** — Write=display dialect (`tier_a.py`), golden tests, grammar design and examples under `docs/grammar/`.
- **MutateGate / PinMapComposer / IdAllocator** — Tier A mutate batches, live pin map (bounded ego digest), engine id mint for `[NEW]`.
- **SysML baseline** — `sysml-models/` and doctrine aligned to Net of Memory / pin-map ingest.
- **In-process MCP default** — generic `memnet-mcp` without a required TCP serve hop.

### Changed
- **Live pin map emits bare present lines** — no leading `+`/`~`/`-` on MemNet→LLM output (ops remain mutate-only); grammar, composer, README, and golden examples updated.
- **MCP law seed defaults to Tier A** — LAW01–LAW05 injected as Tier A; legacy `@TAG` pipe only when `seed_lines` are already pipe.
- **Parts layout** — engine under `parts/common/memnet/`, MCP under `parts/memnet-mcp/`; CLI help and bundled examples clarified (schema/workflow vs agent grammar fixtures).
- Housekeeping: root agent docs aligned to Tier A / pin map; `.gitignore` tightened for validate/refs/antlr extracts.

### Removed
- **novel-writer** — dropped from this repo (`DROP-NOVEL-WRITER.md`); MemNet hosts the graph engine and generic MCP only.

### Fixed / closed
- Issues #10–#12, #15–#16, #21 (Net of Memory refactor, Tier A/pin map, parts layout, novel drop, MCP path).

## [0.2.32] — 2026-07-07

### Fixed
- **Critical: `memnet/serve_client.py` unterminated module docstring** — the 0.2.31 client-API doc update (#2) added a closing paragraph but omitted the closing `"""`, wrapping `from __future__ import annotations` inside the string literal. Every `memnet` invocation (including `--help`) raised `SyntaxError` at import time. 0.2.31 was completely unusable (#9).
- **Regression coverage** — added `tests/test_packaging_sanity.py`: `ast.parse`'s every file under `src/`, imports `memnet`/`memnet_mcp` top-level modules, and walks+imports every submodule of `memnet` via `pkgutil.walk_packages`. This class of bug (valid at edit time, broken at import time, never exercised by any existing test) can no longer ship silently.

### Note
- If you installed `memnet-llm==0.2.31`, upgrade immediately: `pip install -U memnet-llm==0.2.32`.

## [0.2.31] — 2026-07-07

### Fixed
- **registry.py** — bare `get`/`remove` renamed to `get_entry`/`remove_entry` to avoid shadowing builtins (#1).
- **serve / serve_client surface** — `dispatch` declared canonical public client API; low-level TCP helpers documented as internal (#2).
- **snapshot load on remote serve** — `FileNotFoundError` now emits `snapshot_not_found|<path>|serve_cwd=<...>` so cross-host path mismatches are diagnosable (#3).
- **ingest hot path** — full-store `to_jsonl_rows` backup replaced by O(batch) incremental journal (added ids + replaced Records); rollback cost now proportional to batch size (#4).
- **serve TCP path exit_code** — `_handle_request` now captures `app(...)` return value for `typer.Exit`, ensuring `exit_code` is non-zero when per-line errors (FIELD_COUNT, etc.) occur (#5).
- **read enumeration** — added `read_list` MCP tool (and documented `read list --tag`) as the supported path for "all rows of tag X"; `query_walk` docstrings redirect to it (#7).
- **TTL expiry** — `get_session` now implements sliding TTL (extends `expires_at` by original `ttl_minutes` on every access), eliminating silent expiry for long-lived sessions (#8).

### Changed
- **TagMap immutability** — confirmed by design: schema is fixed at session open. Runtime tag addition is unsupported and dangerous; closed #6 with rationale.

## [0.2.30] — 2026-06-30

### Added
- **Two-step script pipeline** — `script_draft` (OLN+SBD+SCR bundle) → `script_review` (SCR only) → `prose`; `beat_stage.py`, `stage_wire_validate.py` (mechanical bundle checks only).
- **Prose author context** — `build_prose_user` includes **SBD** storyboard; Cast lists graph ids (`N01`, `P01`, …).
- **novel-mobile** — phase labels for `script_draft` / `script_review`; orchestrator logs finish retry errors to stderr.
- **Tests** — `test_stage_wire_validate`, prose SBD attachment, legacy `no_bundle` presentation clarification.

### Changed
- **Seed / LAW-PIPE20** — `script_draft_bundle`; USR55–57 stage hints; FSM `script_draft → script_review → prose → script_draft`.
- **`beat_orchestrator` / `wire_parse`** — bundle extract at draft; LLM review at review (no programmatic wire-id / canonical-name blocking on finish).
- **`presentation`** — legacy graphs with `no_bundle` no longer tell the LLM one-wire-only at `script_draft`.
- **`prose_beat_prepare`** — surfaces `sbd_rows` alongside `scr_row` / `oln_row`.
- **`warm_supplement`** — stage keys aligned to v2 FSM.
- **Codebase snap** — regenerated `workflow.memnet-codebase.snap.txt` (novel_mcp pipeline modules indexed).

### Fixed
- **novel-mobile `server.py`** — `continue` gate uses v2 script stages (not legacy `oln`).
- **Stuck `script_draft`** — conflicting LAW/presentation hints on old worlds; rebootstrap recommended.

## [0.2.29] — 2026-06-29

### Added
- **`effective_plr_body`** — preview post-`finish_delta` body from `update_lines` for LAW-VIT01 and HUD.

### Changed
- **HUD** — built after successful `beat_turn_finish` (post-commit semantics).
- **Prose retries** — up to 5 attempts when finish or VIT01 validation fails.

### Fixed
- **`play_service.run_beat`** — skip script when `beat_stage=prose`; propagate real errors instead of `None`.
- **`beat_orchestrator`** — fresh `beat_turn_begin` each prose phase; VIT01 honours `update_lines`; auto `飽食` downgrade when prose costs hunger.
- **`beat_turn_finish` warm** — use `NOVEL_WARM_DEPTH` (not depth 1) so option validation sees `lib_opt_copy`.
- **`validators`** — slot 6 min length follows `lib_opt_copy` when shorter than global `opt_copy` min.
- **novel-mobile `play.js`** — opening beat sends `{ start: true }`; `continue` only when resuming prose stage.
- **Seed USR32** — library option template lengthened to meet `12-28字`.

## [0.2.28] — 2026-06-29

### Added
- **`body_state`** — seed-driven HUD from `USR45` `body_plot` + `USR02` `hud_pipe`; vitality vs satiety conflict check.
- **`graph_sync_output_paths`** — align USR14/USR15 with per-world chapter/snapshot dirs on rebootstrap and each beat.
- **Tests** — `test_body_state`, `test_play_service_paths`; beat anchor, prompt, and presentation coverage.

### Changed
- **Beat progression** — world-dir continuation anchor; choice text in script + prose; hard fail when prose does not write chapter file; default `chp_num=1`.
- **`beat_prompt`** — world lore (魂穿、圖書館、文風) from seed `presentation.contracts` only; no genre hardcoding in prompts.
- **`presentation`** — voice/option USR keys (`narration`, `prose_style`, `inner_voice`, `opt_layout`, etc.) compiled into contracts.
- **Seed** — `@CHP` in tag map + opening row (fixes bootstrap seed ingest).
- **Martial catalog** — full-art name validation; renamed borderline `ART` rows; catalog expand tests.
- **novel-mobile** — beat index in UI (`play.js`); slightly larger root font (`app.css`).

### Fixed
- Rebootstrap/bootstrap no longer silently loads empty graph when `@CHP` was missing from tag map.


### Added
- **`entity_knowledge`** — `@EDG` SSOT for holder acquaintance (`knows` / `knows_via` / `soul_knows`); depth-gated POV name masking (`name_visible`, `knowledge_depth`).
- **`party_sheet`** — roster panel with EDG-gated NPC display names.
- **`catalog_session`**, **`affinity_edges`**, **`character_gender`**, **`skill_catalog_keys`** — catalog merge, affinity edges, gender normalisation, martial key helpers.
- **novel-mobile multi-world** — `world_registry`, `world_slot`, optional `auth`; split sheet modules; `scripts/novel_mobile_e2e.py`.
- **Tests** — `test_entity_knowledge`, `test_party_sheet`, `test_catalog_session`, `test_world_slot`, `test_novel_mobile_auth`, `test_novel_mobile_ui`, and related coverage.

### Changed
- **`knowledge_graph`** — EDG-based view; legacy `@KNH` path deprecated (shim only).
- **`presentation` / `beat_prompt`** — acquaintance masking in scene snapshot; prose POV layering (旁白「你」、內心才「我」); `LAW-NAME01` for EDG name reveal.
- **`player_sheet` / `player_profile`** — `pc_name` display; catalog-session skill names.
- **`novel_mobile` server** — per-world sessions, beat jobs, `expand_catalog` on world create; mobile UX fixes.
- **`warm_supplement`** — stage-aware USR enrichment; opening loadout improvements.

## [0.2.26] — 2026-06-29

### Added
- **`novel-mobile`** — LAN FastAPI + static SPA (`applications/novel_mobile/`): setup FSM, beat job polling, items/martial/production tabs; CLI `novel-mobile --app <id>`.
- **`play_service.py`** — shared session preflight and `run_beat` for `cursor_beat` and HTTP server; `on_phase` hooks for job status.
- **`player_sheet.py`** — generic inventory, martial stats, and production nodes from graph + `catalog_specs`.
- **`setup_profile_rules.py`** — instance-driven profile validation rules.
- **`catalog_specs`** — `item_actions`, `martial_actions`, `production` blocks in `wuxia_jinyong.json`.
- **Tests** — `test_play_service`, `test_player_sheet`, `test_novel_mobile_api`, `test_setup_profile_rules`.

### Changed
- **`cursor_beat.py`** — thin wrapper over `play_service`; removed duplicate orchestration.
- **`llm_client.py`** — DeepSeek-only chat completions (dropped multi-provider routing).
- **`opening_loadout` / `player_setup` / `player_profile`** — generic catalog-driven setup; improved guidance and pick flow.
- **`pyproject.toml`** — `[novel-mobile]` extra (`fastapi`, `uvicorn`); `novel-mobile` entry point.

### Removed
- **`agent_session.py`** — superseded by orchestrated `cursor_beat` pipeline.

## [0.2.25] — 2026-06-28

### Added
- **`novel_mcp.constants.NOVEL_WARM_MAX_ROWS`** (150) — shared warm row cap so `USR21` prose advisory and mid-sequence `@USR` rows are not truncated at 55.

### Changed
- **novel-writer warm reads** — `beat_turn_begin`, `_warm_pipeline`, `beat_turn_finish`, and `_supplement_prose_target` use `NOVEL_WARM_MAX_ROWS`; MCP server and `scripts/beat_turn.py` defaults updated.
- **Operator docs** — `.cursor/rules/novel-writer.mdc`, `llm-novel-cursor-sdk.md`, `novel_cursor/README.md`: production play via `cursor_beat.py` only; MCP beat commit tools reserved for SDK agents and system tests.
- **novel-shenjia-initial-state.md** — integrator table notes warm `max_rows=150`.

### Tests
- **`test_beat_turn_begin_uses_novel_warm_max_rows`** — asserts warm CLI passes `150`.

## [0.2.24] — 2026-06-27

### Added
- **novel-seed-spec.md** — normative SEED planning principles (§2 layering, three EDG planes, opening scene contract, god-realm vs play).
- **Player setup pipeline** — `player_profile.py`, `player_setup.py`, `setup_graph.py`, `setup_constants.py`, `opening_loadout.py`; MCP `read_player_setup`, `commit_player_profile`, `commit_opening_pick`.
- **Generic catalog schema** — `catalog_schema.py`, `martial_catalog_expand.py`, `applications/novel_cursor/catalog_specs/`; instance-driven genre validation (no Jin Yong hardcoding in `novel_mcp` core).
- **Warm enrich** — `warm_supplement.py` stage-aware merge; `presentation` opening_scene / `biz` / `scn_code`; `warm_index` BIZ/SCN rows.
- **cursor_beat** — `--setup`, `--name`, `--gender`, `--arts`; `beat_orchestrator.py`, `catalog_expand.py`, `chat_thread.py`, `llm_client.py`, `wire_parse.py`.
- **Shenjia martial catalog** — `application-notes/novel-shenjia-martial-catalog.md`; seed `USR69`/`USR70` opening contract.
- **Tests** — opening loadout, player profile, setup guidance, warm supplement, seed LAW budget, martial catalog expand, wire parse, chat thread, edg_time.

### Changed
- **scripts/novel_bootstrap.py** — generic `--app` bootstrap; optional catalog expand; removed `bootstrap_shenjia.py` / `shenjia_bootstrap.py`.
- **novel-shenjia-initial-state.md** — Engine/World split maintenance; opening scene domain wiring (`USR70`, `LAW-OLN01` opening_scn); setup USRs 60–67; LAW budget ≤40.
- **Tag map** — `@ART`, `@WUX`, `@MWU` for martial loadout.
- **beat_pipeline** — setup gate integration; prose-stage SCR enrich from `read list`.

### Fixed
- **Setup wire** — USR/PLR 4-field shape; PLR without extra recycle field; EDG add vs update on bootstrap.
- **catalog_expand** — `complete_messages` API for LLM expand.
- **test_beat_pipeline** — patch `play_context.run_memnet` for enrich isolation.

## [0.2.23] — 2026-06-27

### Added
- **Dual-loop Cursor SDK beat agents** — separate persistent script (編劇) and prose (作者) agents per story slug; agent ids under `novel-output/<slug>/agents/`.
- **applications/novel_cursor/agent_session.py** — create+primer or `Agent.resume`, stale-id recovery, `run_script_turn` / `run_prose_turn`.
- **src/novel_mcp/play_context.py** — `script_beat_prepare`, `prose_beat_prepare` (handoff gate at `USR23=prose`); `player_beat_prepare` deprecated alias.
- **novel-writer MCP** — `script_beat_prepare`, `prose_beat_prepare` tools.
- **src/novel_mcp/chapter_io.py** — `last_committed_paragraph` for `continuation_anchor`.
- **tests/** — `test_play_context.py`, `test_agent_session_paths.py`, `test_beat_prompts.py`.

### Changed
- **applications/novel_cursor/cursor_beat.py** — dual-phase orchestrator (script → handoff verify → prose); flags `--script-only`, `--prose-only`, `--reset-agents`, `--continue`; exit codes 0–4.
- **applications/novel_cursor/beat_prompt.py** — split `build_script_primer/turn`, `build_prose_primer/turn`; removed monolithic `build_beat_prompt`.
- **applications/novel_cursor/app_config.py** — `script_agent_id_file`, `prose_agent_id_file`.
- **.cursor/rules/novel-writer.mdc** — thin chat shells `cursor_beat.py` only; dual-agent contract.
- **application-notes/llm-novel-cursor-sdk.md** — dual-loop operator SSOT.
- **application-notes/llm-novel-writer.md** — § Cursor SDK dual-loop cross-ref.

### Tests
- Handoff gates, agent id paths, prompt smoke tests; `test_novel_cursor_config` agents_dir.

## [0.2.22] — 2026-06-27

### Added
- **applications/novel_cursor/** — generic Cursor SDK beat runner (`cursor_beat.py`, `app_config.py`, instance JSON); `NOVEL_BEAT_RESULT` wire contract; paths from seed `USR14`/`USR15`.
- **applications/novel_cursor/instances/shenjia_caifa.json** — 《工匠傳奇》 instance config.
- **application-notes/llm-novel-cursor-sdk.md** — operator guide for thin-chat + SDK beat architecture.
- **tests/test_novel_cursor_config.py** — instance/seed path resolution.

### Fixed
- **novel_mcp.beat_pipeline** — `_ensure_beat_stage_update` now matches `@USR: UID|beat_stage|STAGE|…` via `_usr_beat_stage_row` (was splitting on wrong pipe field; USR23 prose→oln persist could fail).

### Changed
- **.cursor/rules/novel-writer.mdc** — generic novel-writer chat contract (`--app` / `novel-output/<slug>/` paths).
- **applications/shenjia_caifa/** — thin shim forwarding to `novel_cursor --app shenjia_caifa`.
- **application-notes/novel-shenjia-initial-state.md** — bootstrap doc points at `scripts/novel_bootstrap.py`.

### Tests
- `tests/test_beat_pipeline.py` — USR23 beat_stage update regressions.

## [0.2.21] — 2026-06-27

### Fixed
- **tests/test_mem_store.py** — drop `@LAW` from user tag-map fixtures; `LAW` is a fixed tag (`fixed_tags.py`). Restores `test_linked_law_scope_reduces_warm_laws`, `test_context_walk_hops_from_anchor`, and `test_all_law_scope_without_law06` (full suite green).

## [0.2.20] — 2026-06-27

### Fixed
- **novel_mcp.beat_pipeline** — `beat_stage` desync: `read_get USR23` is now authoritative (instead of relying on potentially stale/truncated `query warm --anchor STEP01`). `_apply_authoritative_beat_stage` and `_read_get_body` added; called from `beat_turn_begin`, `beat_turn_finish`, `_warm_pipeline`.
- `pipeline_next_action` now respects `pipeline_no_bundle` + current `beat_stage` (no longer overridden by `step_n==4` "finish prose" hint).
- `parse_warm_stdout` prefers USR23 when multiple `beat_stage` rows present.

### Changed
- **.cursor/rules/novel-writer.mdc** — made fully generic (title, SSOT, examples, player name handling, contract topics). No longer hard-coded to any specific novel or `CHR01`.
- Improved stage transition reliability for strict `LAW-PIPE20 no_bundle` 4-micro-cycle pipeline (OLN → SBD → SCR → prose).

### Tests
- `test_beat_stage_authoritative_over_stale_warm`
- `test_pipeline_oln_then_sbd_without_bypass`
- Extended `test_pipeline_next_action` for no_bundle case.

## [0.2.19] — 2026-06-26

### Added
- **novel_mcp.beat_pipeline** — LAW-PIPE20 four-stage pipeline: `@OLN` → `@SBD` → `@SCR` → prose; `sbd_lines` / `scr_lines` on `beat_turn_finish`; stage gate + auto `USR23|beat_stage` advance.
- **novel_mcp** — ISO game-time parsing (`game_time.py`), Chongzhen shichen display (`time_display.py`, `calendars/`), workspace path helper (`paths.py`).
- **application-notes/novel-shenjia-initial-state.md** — 《工匠傳奇》seed: VIT02/VIT03 (氣血/內力 pools, 昏厥 auto_beat), USR21 prose advisory, integrator notes.
- **scripts** — `beat_turn.py` SBD/SCR wire files; `shenjia_bootstrap.py`, `reorganize_seed.py`.

### Changed
- **novel-mcp** — beat tools live only on `novel-writer` MCP (removed duplicate from `memnet-mcp`).
- **beat_turn_begin** — per-stage `draft_note`; supplemental `USR21` warm; `auto_beat` / `no_options` when 氣血=0.
- **beat_turn_finish** — `prose_advisory_hint` for short beats; `pipeline_bypass` for legacy paths.

### Tests
- `tests/test_beat_pipeline.py` — pipeline gate, bundle, stage advance, auto_beat, time regress.
- `tests/test_game_time.py`, `tests/test_time_display.py` — calendar / ISO time.

## [0.2.18] — 2026-06-24

### Changed
- **memnet.housekeep** — single-pass `_categorise` walker now shared by `stats`, `stale_rows`, `prune_stale`, `dangling_rows`, and `orphan_rows`. Previously `stats` walked the store five times (one each for `row_count_non_law`, edges scan, recyclable, dangling, orphans); now once. Public API unchanged.
- **memnet.mem_store** — added `_by_tag: dict[str, set[str]]` secondary index maintained by `upsert`/`delete`/`load_records`. `list_records(tag=...)` now starts from the tag bucket (O(k)) instead of scanning every row in the store (O(N)). `row_count_non_law` and `law_count` also use the index. Measured ~4× speed-up on mixed-tag 10k-row stores; no API change.
- **memnet.wire.split_payload** — fast path via `payload.split("|")` when no backslash is present (the >95 % case). Falls back to the escape-aware loop only when needed.

## [0.2.17] — 2026-06-23

### Fixed
- **memnet_mcp.client._run_inline** — captured `app(..., standalone_mode=False)` return value. Previously `typer.Exit(n)` was converted by click to a return value and silently discarded, so MCP tools (e.g. `add`, `update`) reported `exit_code=0` even when the underlying command failed (e.g. `unknown_relation`). Errors still appeared in `errors[]` but the exit code lied.
- **memnet_mcp.server.session_open** — exposes `allow_new_relation: bool = False` and pipes it into the seed-add subcall. Lets callers seed `@EDG` rows with novel relations in a single tool invocation; without it the seed batch silently rolls back on the first unknown relation, leaving `rows=0`.

### Tests
- `tests/test_mcp.py::test_session_open_seed_lines_unknown_relation_aborts` — locks in fail-closed behaviour.
- `tests/test_mcp.py::test_session_open_seed_lines_allow_new_relation` — verifies the new flag.

## [0.2.16] — 2026-06-23

### Fixed
- **application-notes/llm-tech-docs-decomposition.md** — Mermaid diagram parse error (`@` in node labels; reserved `graph` subgraph id).

## [0.2.15] — 2026-06-23

### Added
- **application-notes/llm-build-on-memnet.md** — seventh application note; builder guide for writing MCP servers + Cursor skill packs on top of MemNet (FastMCP + `run_memnet` bridge, JSON envelope, LAW supplementation, skill-pack anatomy, `mcp.json` registration); worked example = `mcp-memnet` skill pack with `novel-mcp` split as secondary illustration.

### Changed
- **README.md**, **LLM-GUIDE.md** — application-notes index extended from 6 to 7 rows; LLM-GUIDE adds `prune stale` vs `prune recyclable` clarification, session snapshot / MCP `session_save`/`session_load` guidance, CLI + MCP quick-reference subsections.

## [0.2.14] — 2026-06-23

### Added
- **application-notes/llm-software-development.md** — multi-turn coding in Cursor; retrospective v0.2.12 `session_load`/`session_save` MCP tools; `@TSK` anchor field; `@USR`/`@DEC` patterns.
- **src/memnet/examples/schema.coding.example.txt** and **workflow.coding.example.txt** — coding tag map and tutorial seed (~45 rows).
- **tests/test_tag_map.py** — `test_coding_schema_and_workflow_parse` validates coding example seed against schema.

### Changed
- **README.md**, **LLM-GUIDE.md** — application notes reordered by adoption path (coding → batch → manual → SysML → novel → MUD); compact index table replaces chronological "first…sixth" list.

### Fixed
- **application-notes/llm-software-development.md** — Mermaid diagram parse error (`@` in node labels; reserved `graph` subgraph id).

## [0.2.13] — 2026-06-22

### Added
- **application-notes/llm-tech-docs-decomposition.md** — instrument manual / SCPI remote-mode decomposition (R&S RTO User Manual rev 29 worked example); `@CMD` user-map tag; two 6-step turns (hello + capture/measure).
- **src/memnet/examples/schema.techdocs.example.txt** and **workflow.rto-remote.example.txt** — tech-docs tag map and RTO full command dictionary (4 584 `@CMD`, ~1 MB seed).
- **scripts/extract_rto_scpi.py** — regenerates seed from `data/rto/UserManual_en_29.pdf`.
- **data/rto/scpi_commands.txt** — tab-separated command index.
- **tests/test_tag_map.py** — `test_techdocs_schema_and_workflow_parse` validates example seed against schema.

## [0.2.12] — 2026-06-22

### Added
- **`novel_mcp`** package and **`novel-mcp`** MCP server — `prose_metrics`, `chapter_prose_gate`, `chapter_prose_append` (application layer, separate from graph MCP).
- MemNet MCP **`session_load`** and **`session_save`** tools for snapshot restore/persist without Shell.
- **`scripts/novel_beat.py`**, **`scripts/bench_novel_turn.py`** — novel beat CLI and turn benchmark helpers.

### Changed
- **Breaking:** prose/chapter MCP tools removed from **`memnet-mcp`**; use **`novel-mcp`** for step-2 chapter writes.
- Chapter file reader splits beat blocks on **blank lines** (fixes one-line-per-sentence paragraph inflation).
- **application-notes/llm-sysml-v2-modeling.md**, novel writer docs, and initial-state note updated.

### Removed
- `memnet_mcp/chapter_io.py`, `memnet_mcp/zh_text.py` — moved to `novel_mcp/`.

## [0.2.11] — 2026-06-17

### Added
- MCP **`prose_metrics`** and **`chapter_prose_append`** — Traditional Chinese beat length gates (default 300–600 chars) for interactive novel workflows.
- **`src/memnet_mcp/zh_text.py`**, **`chapter_io.py`** — zh char counting and chapter file append with validation.
- Novel examples: **`schema.novel.example.txt`**, **`workflow.novel.example.txt`**, **`application-notes/novel-initial-state.md`**, **`.cursor/rules/novel-writer.mdc`**.

### Changed
- **`modified_at`** updates on any session interaction (reads and writes via `_load_session`, `session resume`, `session current`); `has_writes` still tracks graph mutations only.
- Novel prose minimum beat length **400 → 300** chars (MCP defaults, RULE09 seed, docs, tests).

## [0.2.10] — 2026-06-12

### Added
- MCP **`session_open(seed_lines=…)`** — optional seed rows (`@CFG`, domain `@LAW`, …) via chained `add --stdin` after open.
- MCP **`session_open`** auto-seeds **LAW01–LAW05** (engine invariants + goldfish read-first rule) when those ids are absent from `seed_lines` (`src/memnet_mcp/seed.py`).
- **`MemNetResponse.merge()`** — combine open + seed envelopes in the MCP client.

### Changed
- **README.md**, **LLM-GUIDE.md**, **application-notes/llm-daily-news.md** — MCP session seeding and default LAW behaviour.

## [0.2.9] — 2026-06-12

### Added
- `application-notes/llm-daily-news.md` — daily RSS digest pipeline (session-scoped `@KYWD` hubs, `@CLU`/`@SYN` layers, Python bridge, prompt formatters).

### Changed
- **README.md** and **LLM-GUIDE.md** — pointer to the daily-news application note.

## [0.2.8] — 2026-06-11

### Changed
- **README.md** and **LLM-GUIDE.md** — emphasise **atomisation** as required discipline (knowledge graph, one idea per row, `@EDG` wiring, token-efficient wire format).

## [0.2.7] — 2026-06-11

### Added
- Optional **`memnet-llm[mcp]`** extra: `memnet-mcp` stdio MCP server (`src/memnet_mcp/`) with tools for the goldfish loop (`query_warm`, `add`, `update`, `session_open`, `read_get`, `housekeep_stats`, `serve_status`).

### Changed
- `memnet serve` TCP protocol accepts optional **`stdin`** on JSON payloads so `add --stdin` / `update --stdin` work over TCP (backward-compatible).
- CLI `--stdin` ingest accepts text streams (e.g. from serve/MCP) when `sys.stdin` has no `.buffer`.
- `session current` accepts **`--session`** (same as other stateful commands) for MCP and remote TCP clients.

## [0.2.6] — 2026-06-11

### Added
- `scripts/estimate_novel_io_tokens.py` — recompute wire-format token estimates for novel-writer MemNet IO examples.

### Changed
- `application-notes/llm-novel-writer.md` — atomized graph rows (`@EVT`, `@COST`, `@BOND`, `@STEP`), per-IO token annotations, follow-on pipeline cycle, STEP anchoring, and pipeline pitfalls.

## [0.2.5] — 2026-06-11

### Added
- PyPI distribution as **`memnet-llm`** (`pip install memnet-llm`); CLI entry point remains `memnet`.
- `LICENSE` (MIT) and `[project.urls]` in package metadata.

### Changed
- Removed duplicate wheel `force-include` for bundled examples (included via package layout).

## [0.2.4] — 2026-06-10

### Changed
- `memStore` maintains `src`/`dist` edge indexes for O(1) adjacency lookup; `neighbors`, `find_path`, and `query warm` no longer scan all EDG rows.
- Sessions track `modified_at` (ISO UTC, set on add/update/delete/prune). Exposed in `session list`, `session current`, and `housekeep stats` (`@STAT: modified|…`); persisted in snapshots when present.

## [0.2.3] — 2026-06-10

### Added
- `read list --where field=value` — filter rows by field value (exact match; repeat for AND). `*` and `?` wildcards supported (e.g. `--where name=*Tiexin*`).
- Efficiency benchmarks and regression tests for `--where` filtering (`scripts/benchmark_efficiency.py`, `tests/test_efficiency.py`).
- New application note: `application-notes/llm-sysml-v2-modeling.md` — LLM-assisted SysML v2 textual modeling (6U CubeSat PDU controller) following the 6-step pipeline; README and LLM-GUIDE updated with pointers.

## [0.2.0] — 2026-06-10

### Added
- Single source of truth for the package version: `pyproject.toml` reads it from `src/memnet/__init__.py` via `hatch.version`.
- `memnet version --json` for automation; default output is now a wire line `@VER: memnet|<version>`.
- `memnet add` — create new rows only (`id_exists` if the id is already in the graph).
- `memnet update` — replace existing rows only (`not_found` if the id is missing).
- `CHANGELOG.md`.

### Changed
- CLI `memnet version` now emits the wire-format `@VER: memnet|<version>` line instead of the plain `memnet <version>` string.
- **Breaking:** `memnet write` removed. Use `add` for new rows and `update` for changes. `LLM-GUIDE.md` and `README.md` updated.
- `memnet examples write` renamed to `memnet examples add`.
- LAW02 in the bundled workflow example now documents add-then-update id discipline.

## [0.1.0] — 2026-06-10

Initial public release.

### Added
- In-memory working-memory graph for LLM agents (no automatic disk state).
- `memnet serve` — local TCP server holding sessions in RAM; CLI is a stateless client.
- Wire-format I/O (`@TAG: field|field|...`) on stdout; `@ERR`, `@WRN`, `@STAT`, `@DEL` signals on stderr.
- Session lifecycle: `session open / resume / current / list / close`, TTL (default 60 min, env `MEMNET_SESSION_TTL_MINUTES`).
- Optional snapshot save/load (`session save --file`, `session load --file [--ttl] [--keep-id]`) — wire-format files the user owns.
- Tag schema (fixed `EDG` / `LAW` + user tags at open), strict field validation, relation allow-list with `--allow-new-relation`.
- Graph reads:
  - `query warm --anchor <id>` — active-only, LAW-prepended (the recommended agent read).
  - `query context` — cold/full view, warns on stale rows.
  - `query neighbors`, `query path`.
- Direct reads: `read list`, `read get`.
- Mission lifecycle via `recycle` labels (`persistent`, `delete_on_settle`, `delete_on_expire`); settled missions hidden from `warm` reads.
- Housekeeping: `housekeep stats|stale|recyclable|dangling|orphans`, `housekeep prune ... --apply`.
- Advisory warnings: `near_cap*`, `ttl_expiring`, `stale_in_store`, `stale_dangling`, `stale_orphans`, `stale_graph`, `mission_settled`, `fanout_clamped`, `dangling_endpoint`, `corrupt_row`, etc.
- Bundled examples (`memnet examples map|workflow|write|path|agent-guide`) and inline guides (`memnet guide`, `memnet guide --loose`).
- `LLM-GUIDE.md` — full agent playbook (goldfish loop, settlement pattern, ID discipline, common failure modes).
- 26 tests passing on Python 3.11 / 3.12.

### Notes
- v1 is **local only** — TCP loopback, no remote / MCP / authentication.
- Caps are configurable via `MEMNET_MAX_*` env vars.
- Sessions live in process memory only. On `serve` restart, all sessions are gone unless saved via `session save`.

[Unreleased]: https://github.com/chouswei/MemNet/compare/v0.19.11...HEAD
[0.19.11]: https://github.com/chouswei/MemNet/compare/v0.19.10...v0.19.11
[0.19.10]: https://github.com/chouswei/MemNet/compare/v0.19.9...v0.19.10
[0.19.9]: https://github.com/chouswei/MemNet/compare/v0.19.8...v0.19.9
[0.19.8]: https://github.com/chouswei/MemNet/compare/v0.19.7...v0.19.8
[0.19.7]: https://github.com/chouswei/MemNet/compare/v0.19.6...v0.19.7
[0.19.6]: https://github.com/chouswei/MemNet/compare/v0.19.5...v0.19.6
[0.19.5]: https://github.com/chouswei/MemNet/compare/v0.19.4...v0.19.5
[0.19.4]: https://github.com/chouswei/MemNet/compare/v0.19.3...v0.19.4
[0.19.0]: https://github.com/chouswei/MemNet/compare/v0.9.0...v0.19.0
[0.9.0]: https://github.com/chouswei/MemNet/compare/v0.8.0...v0.9.0
[0.4.1]: https://github.com/chouswei/MemNet/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/chouswei/MemNet/compare/v0.3.6...v0.4.0
[0.3.6]: https://github.com/chouswei/MemNet/compare/v0.3.5...v0.3.6
[0.2.30]: https://github.com/chouswei/MemNet/compare/v0.2.29...v0.2.30
[0.2.29]: https://github.com/chouswei/MemNet/compare/v0.2.28...v0.2.29
[0.2.28]: https://github.com/chouswei/MemNet/compare/v0.2.27...v0.2.28
[0.2.27]: https://github.com/chouswei/MemNet/compare/v0.2.26...v0.2.27
[0.2.26]: https://github.com/chouswei/MemNet/compare/v0.2.25...v0.2.26
[0.2.25]: https://github.com/chouswei/MemNet/compare/v0.2.24...v0.2.25
[0.2.24]: https://github.com/chouswei/MemNet/compare/v0.2.23...v0.2.24
[0.2.23]: https://github.com/chouswei/MemNet/compare/v0.2.22...v0.2.23
[0.2.16]: https://github.com/chouswei/MemNet/compare/v0.2.15...v0.2.16
[0.2.15]: https://github.com/chouswei/MemNet/compare/v0.2.14...v0.2.15
[0.2.14]: https://github.com/chouswei/MemNet/compare/v0.2.13...v0.2.14
[0.2.13]: https://github.com/chouswei/MemNet/compare/v0.2.12...v0.2.13
[0.2.7]: https://github.com/chouswei/MemNet/compare/v0.2.6...v0.2.7
[0.2.6]: https://github.com/chouswei/MemNet/compare/v0.2.5...v0.2.6
[0.2.5]: https://github.com/chouswei/MemNet/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/chouswei/MemNet/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/chouswei/MemNet/compare/v0.2.2...v0.2.3
[0.2.0]: https://github.com/chouswei/MemNet/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/chouswei/MemNet/releases/tag/v0.1.0
