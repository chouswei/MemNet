"""MemNet MCP server — stdio (default) or opt-in streamable-http."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

try:
    import anyio
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:
    raise ImportError(
        "memnet-mcp requires the mcp package. Install with: pip install 'memnet-llm[mcp]'"
    ) from exc

from memnet.config import (
    DEFAULT_INGEST_MAX_EDGES,
    DEFAULT_INGEST_MAX_NODES,
    expire_save_status,
    save_on_expire,
    serve_host,
    serve_port,
)
from memnet.exceptions import MemNetError
from memnet.serve import probe, send_command
from memnet.typed_walk import ID_MASK, is_handle
from memnet_mcp.client import MemNetResponse, _gateway_call, _transport, run_memnet
from memnet_mcp.http_transport import (
    DEFAULT_MCP_HTTP_HOST,
    DEFAULT_MCP_HTTP_PATH,
    DEFAULT_MCP_HTTP_PORT,
    McpHttpBindError,
    mcp_http_host,
    mcp_http_path,
    mcp_http_port,
    run_streamable_http,
)
from memnet_mcp.seed import supplement_seed_lines

# Stateless streamable-http (MN-REQ-06.19): no tool keeps per-MCP-session state (the
# MemNet session is a tool argument), so a restart or a second process drops no session.
mcp = FastMCP("memnet", stateless_http=True, json_response=True)

_door = "mcp-stdio"


def _log_tool_calls(server: Any) -> None:
    """One MEMNET_CALL stderr line per CallTool: door, tool name, caller class (#373)."""
    import mcp.types as mcp_types

    from memnet_mcp.door_log import caller_class, log_call

    inner = server.request_handlers[mcp_types.CallToolRequest]

    async def handler(req: Any) -> Any:
        log_call(_door, req.params.name, caller_class.get())
        return await inner(req)

    server.request_handlers[mcp_types.CallToolRequest] = handler


_log_tool_calls(mcp._mcp_server)


def _json(resp: MemNetResponse) -> str:
    return resp.to_json()


async def _run(argv: list[str], *, stdin: str | None = None, session: str | None = None) -> str:
    resp = await anyio.to_thread.run_sync(
        lambda: run_memnet(argv, stdin=stdin, session=session),
    )
    return _json(resp)


def _expire_flags_from_stat(stdout: str) -> dict[str, bool | int | None]:
    """Expire-save flags from a serve's ``session expire-status`` reply.

    A flag whose ``@STAT`` line the reply lacks is None (unknown). It is never
    filled from this process's own settings, which are not the serve's (#392).
    """
    flags: dict[str, bool | int | None] = {
        "save_on_expire": None,
        "expire_snapshot_dir_set": None,
        "expire_snapshot_failed": None,
    }
    for line in stdout.splitlines():
        stripped = line.strip()
        if stripped.startswith("@STAT: save_on_expire|"):
            flags["save_on_expire"] = stripped.split("|", 2)[1] == "1"
        elif stripped.startswith("@STAT: expire_snapshot_dir_set|"):
            flags["expire_snapshot_dir_set"] = stripped.split("|", 2)[1] == "1"
        elif stripped.startswith("@STAT: expire_snapshot_failed|"):
            try:
                flags["expire_snapshot_failed"] = int(stripped.split("|", 2)[1])
            except ValueError:
                pass
    return flags


def _serve_verbs() -> dict[str, Any] | None:
    """The serve process tally; None when that serve cannot report it (never ours)."""
    raw = send_command(["session", "verb-usage"])
    if raw.get("exit_code") != 0:
        return None
    try:
        verbs = json.loads(raw.get("stdout") or "")
    except ValueError:
        return None
    return verbs if isinstance(verbs, dict) else None


def _gateway_status() -> dict[str, Any]:
    """serve_status through the front desk: its session-less ``session expire-status``.

    Verb usage and eviction counters are serve-wide and not reachable through the desk,
    so they are null, never the local empty store (#383).
    """
    raw = _gateway_call(["session", "expire-status"], None)
    stdout = raw.get("stdout") or ""
    running = raw.get("exit_code") == 0
    payload: dict[str, Any] = {
        "transport": "gateway",
        "running": running,
        "host": None,
        "port": None,
        "verbs": None,
        "sessions_evicted": None,
        "sessions_unsaveable_held": None,
        "last_evicted_product": None,
    }
    if not running:
        errs = [ln for ln in (raw.get("stderr") or "").splitlines() if ln.startswith("@ERR")]
        payload["error"] = errs[0] if errs else "@ERR: gateway_unreachable|no status"
        return payload
    flags = _expire_flags_from_stat(stdout)
    payload["save_on_expire"] = flags["save_on_expire"]
    payload["expire_snapshot_dir_set"] = flags["expire_snapshot_dir_set"]
    payload["expire_snapshot_failed"] = flags["expire_snapshot_failed"]
    persist = _persist_from_stat(stdout)
    if persist:
        payload["persist"] = persist
    return payload


@mcp.tool()
async def serve_status() -> str:
    """Transport probe for TCP ``memnet serve`` (optional under default in-process).

    Also reports whether expire-save is armed (booleans only; path redacted)
    and the per-verb usage counters (``verbs``, MN-REQ-06.21; counts only).
    When TCP serve is up, flags and verbs come from the serve process.
    """
    from memnet import verb_usage
    from memnet.session import eviction_status, expire_hold_count

    if _transport() == "gateway":
        # Never probe a serve or read the local store here (#383, MN-REQ-06.22).
        return json.dumps(await anyio.to_thread.run_sync(_gateway_status))

    # Conflicting snapshot dirs refuse start; here the code is reported and no path is.
    config_error: str | None = None
    try:
        flags: dict[str, bool | int | None] = dict(expire_save_status())
    except MemNetError as exc:
        config_error = exc.code
        # Both names are set when they conflict, so the dir counts as set.
        flags = {"save_on_expire": save_on_expire(), "expire_snapshot_dir_set": True}
    flags["expire_snapshot_failed"] = expire_hold_count()
    running = probe()
    # Not running: this process's own flags. Running: the serve's reply only (#392).
    verbs: dict[str, Any] | None = verb_usage.snapshot()
    persist: dict[str, dict[str, str]] = {}
    if running:
        raw = send_command(["session", "expire-status"])
        flags = _expire_flags_from_stat(raw.get("stdout") or "")
        verbs = _serve_verbs()
        persist = _persist_from_stat(raw.get("stdout") or "")
    payload: dict[str, Any] = {
        "running": running,
        "host": serve_host(),
        "port": serve_port(),
        "save_on_expire": flags["save_on_expire"],
        "expire_snapshot_dir_set": flags["expire_snapshot_dir_set"],
        "expire_snapshot_failed": flags["expire_snapshot_failed"],
        # Admin only (MN-REQ-05.5): names and counts, never a session id.
        **eviction_status(),
        "verbs": verbs,
    }
    if config_error is not None:
        payload["config_error"] = config_error
    if persist:
        # MN-REQ-06.20: only when the serve runs MEMNET_PERSIST=full; counts, no sids.
        payload["persist"] = persist
    return json.dumps(payload)


def _persist_from_stat(stdout: str) -> dict[str, dict[str, str]]:
    """``@STAT: persist*|k|v|k|v...`` lines as {line: {k: v}}. Absent with persist off."""
    out: dict[str, dict[str, str]] = {}
    for line in stdout.splitlines():
        stripped = line.strip()
        if not stripped.startswith("@STAT: persist"):
            continue
        parts = stripped.removeprefix("@STAT: ").split("|")
        out[parts[0]] = dict(zip(parts[1::2], parts[2::2], strict=False))
    return out


@mcp.tool()
async def session_open(
    map_lines: list[str] | None = None,
    map_file: str | None = None,
    ttl: int | None = None,
    seed_lines: list[str] | None = None,
    allow_new_relation: bool = False,
) -> str:
    """Open a new MemNet session with a tag map (map_lines preferred over map_file).

    Optional seed_lines are committed immediately after open (leftover ``add``
    path for Path-B / pipe seeds). Core LAW01–LAW05 are auto-included when missing
    (GQL by default; pipe only when seed_lines are leftover @TAG) so every
    pin_map carries engine invariants.

    Set allow_new_relation=True when seed_lines include EDG relations beyond
    relations.seed.txt (session_open default vocabulary); otherwise the seed batch will
    abort on the first unknown relation and roll back, leaving the session empty.

    When the seed batch fails, the session stays open but holds no seed rows
    (LAW01–LAW05 included). The reply then fails with exit_code != 0 and its
    first error is ``@ERR: seed_rolled_back|session=<id> rows=0 cause=<code>``.
    When the cause is ``unknown_relation`` and allow_new_relation was left off,
    the line names the relation and ends ``fix=allow_new_relation=true`` (#17).
    """
    if map_file:
        argv: list[str] = ["session", "open", "--map-file", map_file]
    elif map_lines:
        argv = ["session", "open"]
        for line in map_lines:
            argv.extend(["--map", line])
    else:
        return _json(
            MemNetResponse(
                exit_code=1,
                stdout="",
                stderr="@ERR: no_map|provide map_lines or map_file\n",
                session_id=os.environ.get("MEMNET_SESSION"),
                errors=["@ERR: no_map|provide map_lines or map_file"],
            )
        )
    if ttl is not None:
        argv.extend(["--ttl", str(ttl)])

    open_resp = await anyio.to_thread.run_sync(lambda: run_memnet(argv))
    effective_seed = supplement_seed_lines(seed_lines)
    if open_resp.exit_code == 0 and open_resp.session_id and effective_seed:
        add_argv = ["add", "--stdin"]
        if allow_new_relation:
            add_argv.append("--allow-new-relation")
        seed_resp = await anyio.to_thread.run_sync(
            lambda: run_memnet(
                add_argv,
                stdin="\n".join(effective_seed),
                session=open_resp.session_id,
            )
        )
        merged = MemNetResponse.merge(open_resp, seed_resp)
        if seed_resp.exit_code != 0:
            merged = _flag_seed_rolled_back(
                merged, open_resp.session_id, seed_resp.errors, allow_new_relation
            )
        return _json(merged)
    return _json(open_resp)


def _err_code(err: str) -> tuple[str, str]:
    """Split ``@ERR: code|detail`` into (code, detail)."""
    body = err.strip().removeprefix("@ERR:").strip()
    code, _, detail = body.partition("|")
    return code.strip(), detail


def _flag_seed_rolled_back(
    resp: MemNetResponse,
    session_id: str,
    seed_errors: list[str],
    allow_new_relation: bool,
) -> MemNetResponse:
    """Put one dedicated error first when the seed batch rolled back (#17).

    The seed is one MutateGate batch, so any refusal commits none of it. The
    session that session_open just minted is then empty, which is easy for a
    tool loop to miss among the engine's own stderr lines.
    """
    cause = "unknown"
    detail = ""
    if seed_errors:
        cause, detail = _err_code(seed_errors[0])
    line = f"@ERR: seed_rolled_back|session={session_id} rows=0 cause={cause}"
    if cause == "unknown_relation" and not allow_new_relation:
        # The engine writes "<relation>|known: ..." and format_err turns "|" into a space.
        words = detail.split("|", 1)[0].split()
        if words:
            line += f" relation={words[0]}"
        line += " fix=allow_new_relation=true"
    sep = "" if not resp.stderr or resp.stderr.endswith("\n") else "\n"
    stderr = f"{resp.stderr}{sep}{line}\n"
    return MemNetResponse(
        exit_code=resp.exit_code or 1,
        stdout=resp.stdout,
        stderr=stderr,
        session_id=resp.session_id,
        errors=[line, *resp.errors],
    )


@mcp.tool()
async def session_list() -> str:
    """List live session ids (named strata; not ANN) with ``sessions|n/max``."""
    return await _run(["session", "list"])


@mcp.tool()
async def serve_load_report() -> str:
    """Load of the serve: sessions, rows, bytes, rss_bytes, caps and free session slots.

    Counts only, no session ids. Read-only; does not touch any TTL (MN-REQ-06.23).
    """
    return await _run(["session", "load-report"])


@mcp.tool()
async def session_close(session: str, caller: str | None = None) -> str:
    """Close that session id (SessionLifecycle; does not dump S)."""
    argv = ["session", "close", session]
    if caller:
        argv.extend(["--caller", caller])
    return await _run(argv)


@mcp.tool()
async def session_limits(session: str, caller: str | None = None) -> str:
    """Show the session's TTL, row cap and byte cap in force, with current usage.

    Each cap line ends ``session`` (an override is set) or ``process`` (the serve cap).
    """
    argv = ["session", "limits", "--session", session]
    if caller:
        argv.extend(["--caller", caller])
    return await _run(argv)


@mcp.tool()
async def session_set_limits(
    session: str,
    ttl: int | None = None,
    max_rows: int | str | None = None,
    max_bytes: int | str | None = None,
    raise_rows: bool | None = None,
    caller: str | None = None,
) -> str:
    """Change a live session's TTL (minutes) and caps, all or nothing.

    ``raise_rows=true`` opts the session in to the raised row ceiling
    (MEMNET_MAX_ROWS_RAISED, set by the operator; refused ``limit_out_of_range`` when it is
    unset); ``false`` opts out (refused ``limit_below_usage`` if rows exceed the
    normal cap).

    A cap may only be at or below the serve cap; ``"default"`` clears an override.
    A cap below current usage refuses ``limit_below_usage`` and changes nothing:
    rows are never dropped. The TTL clock restarts at this call.
    """
    argv = ["session", "set-limits", "--session", session]
    if ttl is not None:
        argv.extend(["--ttl", str(ttl)])
    if max_rows is not None:
        argv.extend(["--max-rows", str(max_rows)])
    if max_bytes is not None:
        argv.extend(["--max-bytes", str(max_bytes)])
    if raise_rows is not None:
        argv.append("--raise-rows" if raise_rows else "--no-raise-rows")
    if caller:
        argv.extend(["--caller", caller])
    return await _run(argv)


@mcp.tool()
async def snap_model(
    root: str,
    map_file: str | None = None,
    max_nodes: int = DEFAULT_INGEST_MAX_NODES,
    max_edges: int = DEFAULT_INGEST_MAX_EDGES,
    max_files: int = 64,
    ttl: int | None = None,
) -> str:
    """Snap one SysML load tree into a catalog session plus package interiors.

    Catalog pins carry session= + qname= locators. Grain is package, then
    kind-band or nested package — never one session per part or requirement.
    Pre-check session capacity and ingest budgets; refuse named and mint
    nothing if the plan does not fit. Same resolved root replaces after
    the new stack commits. Caller gone rolls back. Cross-cut satisfy is a
    catalog locator (session= on both ends), not a dangling interior node
    and not a merge. Look = pin_map on one session id. Join = import_slice
    of a neighbourhood — not Absorb of a whole S, not Layer.
    """
    argv = [
        "snap",
        "model",
        "--root",
        root,
        "--max-nodes",
        str(max_nodes),
        "--max-edges",
        str(max_edges),
        "--max-files",
        str(max_files),
    ]
    if map_file:
        argv.extend(["--map-file", map_file])
    if ttl is not None:
        argv.extend(["--ttl", str(ttl)])
    return await _run(argv)


@mcp.tool()
async def session_current(session: str | None = None) -> str:
    """Return the current session id and TTL metadata."""
    return await _run(["session", "current"], session=session)


@mcp.tool()
async def session_load(
    file: str | None = None,
    keep_id: bool = True,
    ttl: int | None = None,
    session: str | None = None,
    caller: str | None = None,
) -> str:
    """Load a snapshot file into the MemNet graph (restores session state).

    ``file`` is a path on the serve host. Omit ``file`` and pass ``session``
    (a sid the caller already holds) to load
    ``MEMNET_EXPIRE_SNAPSHOT_DIR/{sid}.snap`` with ``keep_id``.
    Works in-process (default) or via TCP ``memnet serve`` when configured.
    Returns session id in stdout/stderr. Does not require an existing session.
    Use before pin_map / mutate when resuming mid-task.
    leftover ``add`` / ``update`` names remain leftover façades.
    """
    argv = ["session", "load"]
    if file:
        argv.extend(["--file", file])
        if keep_id:
            argv.append("--keep-id")
    elif session:
        argv.extend(["--session", session])
        argv.append("--keep-id")
    if ttl is not None:
        argv.extend(["--ttl", str(ttl)])
    if caller:
        argv.extend(["--caller", caller])
    resp = await anyio.to_thread.run_sync(lambda: run_memnet(argv))
    return _json(resp)


@mcp.tool()
async def session_save(
    file: str,
    session: str | None = None,
    caller: str | None = None,
) -> str:
    """Write the current session graph to a snapshot file.

    After TTL, only if ``MEMNET_SAVE_ON_EXPIRE`` (then the id is dropped).
    Auto-dir: ``MEMNET_EXPIRE_SNAPSHOT_DIR``. Not Neo4j.
    """
    argv = ["session", "save", "--file", file]
    if caller:
        argv.extend(["--caller", caller])
    return await _run(argv, session=session)


@mcp.tool()
async def session_copy(session: str, caller: str | None = None) -> str:
    """Copy a live session in memory under a new session id (same graph, fresh TTL).

    The source is left untouched (no TTL slide, never evicted for the copy). Reads on
    the copy match the source, order included. No file is written. Needs pin_map on
    the source when its ACL is on. The reply carries the new id only.
    """
    argv = ["session", "copy", "--from", session]
    if caller:
        argv.extend(["--caller", caller])
    return await _run(argv)


async def _pin_map(
    cue: str | None = None,
    anchor: str | None = None,
    depth: int = 2,
    max_rows: int = 50,
    session: str | None = None,
    view: str | None = None,
    caller: str | None = None,
    anchors: list[str] | None = None,
    kind: str | None = None,
    locators: list[str] | None = None,
    keyword: str | None = None,
) -> str:
    argv = [
        "query",
        "pin-map",
        "--depth",
        str(depth),
        "--max-rows",
        str(max_rows),
    ]
    ids: list[str] = []
    if cue and cue not in ids:
        ids.append(cue)
    for aid in list(anchors or []):
        if aid and aid not in ids:
            ids.append(aid)
    if anchor and anchor not in ids:
        ids.append(anchor)
    for aid in ids:
        argv.extend(["--cue", aid])
    if kind:
        argv.extend(["--kind", kind])
    for loc in locators or []:
        argv.extend(["--locator", loc])
    if keyword:
        argv.extend(["--keyword", keyword])
    if view:
        argv.extend(["--view", view])
    if caller:
        argv.extend(["--caller", caller])
    return await _run(argv, session=session)


@mcp.tool()
async def pin_map(
    cue: str | None = None,
    kind: str | None = None,
    locators: list[str] | None = None,
    keyword: str | None = None,
    depth: int = 2,
    max_rows: int = 50,
    view: str | None = None,
    session: str | None = None,
    caller: str | None = None,
    anchor: str | None = None,
    anchors: list[str] | None = None,
) -> str:
    """Live pin map: bounded shaped GQL neighbourhood.

    Call only when this turn actually needs something from memory, and
    always with a real cue (``kind`` / ``locators`` / ``keyword`` /
    nickname ``cue`` / ``session``). Do not call every turn, and do not
    call with an empty cue just to refresh context. An empty cue still
    returns a session outline (0.11: kinds + LIMIT exemplars of S)
    regardless of ``view``; request that outline once at job start if
    you need a census, not every turn. Drop prior pin_map rows from the
    prompt before the next generate. Sparse Δ on mutate. Env blobs stay
    in the outer harness.

    leftover ``anchor`` / ``anchors`` are leftover nickname aliases,
    not TARGET law. ``view=shell`` is grain on a seed — not the
    outline. When the cue yields |Q|>1 the emit carries CueConflict.
    When a hard cap clips the neighbourhood the emit carries Truncation
    (``## Truncation truncated=true``); caps stay hard.

    Optional ``view``: ``shell`` | ``interior`` (teach); ``flowchart`` | ``parts`` |
    ``statechart`` accepted with soft shell caps (grain filters deferred).
    Optional ``caller``: CapsPolicy ACL who-check when session ACL is enabled.
    """
    return await _pin_map(
        cue,
        anchor,
        depth,
        max_rows,
        session,
        view,
        caller,
        anchors,
        kind,
        locators,
        keyword,
    )


@mcp.tool()
async def find(
    limit: int,
    kind: str | None = None,
    locators: list[str] | None = None,
    keyword: str | None = None,
    session: str | None = None,
    cursor: str | None = None,
    paged: bool = False,
) -> str:
    """Bounded MATCH find: seed nodes only (hard LIMIT).

    When |Q|>1 emit CueConflict (do not copy-id).
    At least one of kind / locators (KEY=VAL) / keyword. Not rag_query.
    SHALL NOT absorb.

    Paging: ``paged=true`` or a ``cursor`` ends the reply with
    ``@STAT: find_cursor|<token>|-`` (``-`` when no hits remain). Pass the token
    as ``cursor`` with the same cues (``limit`` may change). The token is opaque:
    never parse or build one. Refused ``bad_cursor``, ``cursor_mismatch`` (cues
    changed) or ``stale_cursor`` (session changed since the page).
    """
    argv = ["query", "find", "--limit", str(limit)]
    if kind:
        argv.extend(["--kind", kind])
    for loc in locators or []:
        argv.extend(["--locator", loc])
    if keyword:
        argv.extend(["--keyword", keyword])
    if cursor is not None:
        argv.extend(["--cursor", cursor])
    elif paged:
        argv.append("--paged")
    return await _run(argv, session=session)


@mcp.tool()
async def query_walk(
    cue: str | None = None,
    anchor: str | None = None,
    depth: int = 2,
    max_rows: int = 50,
    session: str | None = None,
) -> str:
    """leftover hop debug (not goldfish): ``@WALK: src -[relation]-> dst``.

    Product read is cue then ``pin_map``. leftover ``anchor`` is a leftover
    nickname alias. Prefer ``find`` then ``pin_map``. Not ``require_anchor``.
    """
    nick = cue or anchor or ""
    argv = [
        "query",
        "walk",
        "--anchor",
        nick,
        "--depth",
        str(depth),
        "--max-rows",
        str(max_rows),
    ]
    return await _run(argv, session=session)


_WALKJSON = "@WALKJSON: "
_RE_HID = re.compile(r"_el\d+")


def _scrub(text: str, start: str) -> str:
    """Mask a nickname ``start`` and any ``_elN`` hid in error text."""
    if start and not is_handle(start):
        text = re.sub(rf"(?<![\w-]){re.escape(start)}(?![\w-])", ID_MASK, text)
    return _RE_HID.sub(ID_MASK, text)


def _walk_reply(resp: MemNetResponse, start: str, *, paging: bool = False) -> str:
    """Envelope for ``typed_walk``: parsed walk JSON, or a scrubbed error; no raw wire."""
    out: dict = {"ok": False, "exit_code": resp.exit_code, "session_id": resp.session_id}
    line = next((ln for ln in resp.stdout.splitlines() if ln.startswith(_WALKJSON)), None)
    if resp.exit_code == 0 and line is not None:
        out.update(ok=True, errors=[], **json.loads(line[len(_WALKJSON) :]))
        if paging:
            out["next_cursor"] = out["stats"]["cursor"]
        return json.dumps(out, ensure_ascii=False)
    errors = [_scrub(e, start) for e in resp.errors] or ["@ERR: no_walk|typed walk gave no reply"]
    code, _, message = errors[0].removeprefix("@ERR: ").partition("|")
    out.update(errors=errors, error={"code": code, "message": message})
    return json.dumps(out, ensure_ascii=False)


@mcp.tool()
async def typed_walk(
    start: str,
    edge_type: str,
    direction: str = "out",
    min_hops: int = 1,
    max_hops: int = 1,
    where: str | None = None,
    limit: int | None = None,
    session: str | None = None,
    caller: str | None = None,
    cursor: str | None = None,
) -> str:
    """Typed walk over one edge type (MN-REQ-14.3 / 14.7): BFS, handles only.

    ``start``: a node handle (``h_...``) from a previous walk row, or a nickname
    from ``find``. Handles are opaque and session-keyed: never parse, build or
    carry them to another session (refused ``stale_handle``, as is a handle of a
    deleted node). ``direction`` out | in | both; hops 1 <= min <= max <= 10;
    ``where`` is a predicate on ``n``, the row's end node. ``limit`` 1..500
    (default 50; passing it, or a ``cursor``, turns paging on); 20,000 typed
    edge reads and 1,048,576 reply bytes per call.
    An edge type no edge in the session has is refused ``unknown_relation``.

    Reply: ``ok``, ``walk``, ``rows`` (each: ``start``, ``steps`` of edge + node
    refs; the END node carries ``props``) and ``stats`` (``rows``,
    ``truncated`` none | limit | budget | bytes). To continue, pass a row's end
    node handle as ``start``. No real id appears in the reply.

    Paging: when ``limit`` or ``cursor`` is passed and rows remain, the reply
    carries ``next_cursor`` (also in ``stats.cursor``); absent or null when
    there are no more. Pass it as ``cursor`` with the same query params
    (``limit`` may change); row numbers continue. The token is opaque: never
    parse or build one. Refused ``bad_cursor``, ``cursor_mismatch`` (params
    changed) or ``stale_cursor`` (session changed since the page).
    """
    argv = [
        "query",
        "typed-walk",
        "--json-handles",
        "--from",
        start,
        "--type",
        edge_type,
        "--dir",
        direction,
        "--min-hops",
        str(min_hops),
        "--max-hops",
        str(max_hops),
    ]
    if limit is not None:
        argv.extend(["--limit", str(limit)])
    if cursor is not None:
        argv.extend(["--cursor", cursor])
    if where:
        argv.extend(["--where", where])
    if caller:
        argv.extend(["--caller", caller])
    resp = await anyio.to_thread.run_sync(lambda: run_memnet(argv, session=session))
    return _walk_reply(resp, start, paging=limit is not None or cursor is not None)


def _read_reply(resp: MemNetResponse, *, paging: bool = False) -> str:
    """Envelope for ``gql_read``: columns + row objects + stats, or the error."""
    from memnet.gql_read import parse_reply

    out: dict = {"ok": False, "exit_code": resp.exit_code, "session_id": resp.session_id}
    parsed = parse_reply(resp.stdout) if resp.exit_code == 0 else None
    if parsed is not None:
        out.update(ok=True, errors=[], **parsed)
        if paging:
            out["next_cursor"] = parsed["stats"].get("cursor")
        return json.dumps(out, ensure_ascii=False)
    errors = list(resp.errors) or ["@ERR: no_read|bounded read gave no reply"]
    code, _, message = errors[0].removeprefix("@ERR: ").partition("|")
    out.update(errors=errors, error={"code": code, "message": message})
    return json.dumps(out, ensure_ascii=False)


@mcp.tool()
async def gql_read(
    query: str,
    session: str | None = None,
    caller: str | None = None,
    cursor: str | None = None,
    paged: bool = False,
) -> str:
    """Bounded GQL read (issue #341): chosen properties, count, ORDER BY, LIMIT.

    A lookup beside ``find`` and ``typed_walk``, not the memory read (that stays
    ``pin_map``). One statement::

        MATCH <pattern> [WHERE <pred>] RETURN [DISTINCT] <items>
        [ORDER BY <keys>] LIMIT n

    Pattern: up to 5 node patterns ``(v:Label {k: 'v'})`` and 4 typed one-hop
    relationships ``-[r:TYPE]->`` / ``<-[:TYPE]-`` / ``-[:TYPE]-``; comma-separated
    chains join on shared variables, e.g.
    ``MATCH (s:Spec)-[:forParam]->(:Param {id: 'X'}), (s)-[:underCond]->(:Cond {id: 'Y'})
    RETURN s.id, s.value ORDER BY s.value LIMIT 20``. WHERE takes the mutate rules
    plus a property on the right (``a.lo < a.hi``, ``a.key = b.key``). Items:
    ``v.key [AS a]``, ``count(*)``, ``count(v)``, ``count(v.key)``,
    ``count(DISTINCT v.key)``; with a count the other items group. ORDER BY a
    column or (no count) a ``v.key`` [ASC|DESC]; never ``id`` (ids are opaque).
    LIMIT 1..500 is required. No SKIP: page with ``cursor``.

    Reply: ``ok``, ``columns``, ``rows`` (one object per row; a missing property is
    null), ``stats`` (``rows``, ``truncated`` none | limit | bytes, ``cursor``).
    Over 20,000 candidate reads is refused ``read_budget`` (never a partial count
    or order): narrow the pattern.

    Paging: ``paged=true`` or a ``cursor`` gives ``next_cursor`` while rows remain
    (null when none). Pass it as ``cursor`` with the same statement (LIMIT may
    change). Refused ``bad_cursor``, ``cursor_mismatch`` or ``stale_cursor``.
    """
    argv = ["query", "gql-read", "--query", query]
    if cursor is not None:
        argv.extend(["--cursor", cursor])
    elif paged:
        argv.append("--paged")
    if caller:
        argv.extend(["--caller", caller])
    resp = await anyio.to_thread.run_sync(lambda: run_memnet(argv, session=session))
    return _read_reply(resp, paging=paged or cursor is not None)


@mcp.tool()
async def follow_proxy(
    id: str,
    session: str | None = None,
    caller: str | None = None,
) -> str:
    """Follow a PROXY node one hop (pin_map, find and walks never follow one).

    A PROXY (``CREATE (:PROXY {target_session: '<sid>', target: '<node id>'})``)
    points at a node in a session; the target need not exist when it is
    written. ``id`` is the PROXY's nickname (or a node handle) in ``session``.
    Reply stdout: ``@STAT: follow|ok`` then the target node; ``@STAT:
    follow|dangling|reason=target_missing`` (target session here, node gone);
    ``@STAT: follow|not_reachable|...`` and an ``@FOLLOW:`` pointer line (target
    session not reachable from here; not a confirmed delete). One hop only: a
    target that is itself a PROXY is returned, not followed. ACL: pin_map on
    both sessions; a denial is ``acl_*`` and says nothing about the target.
    Refused ``not_found`` or ``not_proxy``.
    """
    argv = ["query", "follow", "--id", id]
    if caller:
        argv.extend(["--caller", caller])
    return await _run(argv, session=session)


async def _commit(
    mode: str,
    wire_lines: list[str],
    *,
    allow_new_relation: bool = False,
    agent: str | None = None,
    session: str | None = None,
    caller: str | None = None,
    mission_id: str | None = None,
    lease: str | None = None,
    write_scope: str | None = None,
    llm_id: str | None = None,
    rid: str | None = None,
    durable: bool = False,
) -> str:
    argv = [mode, "--stdin"]
    if durable:
        argv.append("--durable")
    if allow_new_relation:
        argv.append("--allow-new-relation")
    if agent:
        argv.extend(["--agent", agent])
    if caller:
        argv.extend(["--caller", caller])
    if mission_id:
        argv.extend(["--mission-id", mission_id])
    if lease:
        argv.extend(["--lease", lease])
    if write_scope:
        argv.extend(["--write-scope", write_scope])
    if llm_id:
        argv.extend(["--llm-id", llm_id])
    if rid:
        argv.extend(["--rid", rid])
    stdin = "\n".join(wire_lines)
    return await _run(argv, stdin=stdin, session=session)


@mcp.tool()
async def mutate(
    wire_lines: list[str],
    allow_new_relation: bool = False,
    agent: str | None = None,
    session: str | None = None,
    caller: str | None = None,
    mission_id: str | None = None,
    lease: str | None = None,
    write_scope: str | None = None,
    llm_id: str | None = None,
    rid: str | None = None,
    durable: bool = False,
) -> str:
    """Product GQL Commit: CREATE / MERGE / SET / DELETE (gated).

    Writes accept GQL only. Does not mint leftover NEW. leftover ``add`` /
    ``update`` names remain as leftover façades. When session ACL is enabled:
    pass ``caller``; optional ``mission_id``+``lease``; optional ``write_scope``.
    Pass ``llm_id`` when mutating under RSV. Pass ``rid`` (the reserve you hold)
    so a commit whose reserve was dropped is refused lease_lost, nothing written.
    Pass ``durable=true`` to get the reply only once the write is on disk (serve
    with ``MEMNET_PERSIST=full``); else ``durable_unavailable``, nothing written.
    ``durable_failed`` means applied in RAM but not confirmed on disk.
    """
    return await _commit(
        "mutate",
        wire_lines,
        allow_new_relation=allow_new_relation,
        agent=agent,
        session=session,
        caller=caller,
        mission_id=mission_id,
        lease=lease,
        write_scope=write_scope,
        llm_id=llm_id,
        rid=rid,
        durable=durable,
    )


@mcp.tool()
async def add(
    wire_lines: list[str],
    allow_new_relation: bool = False,
    agent: str | None = None,
    session: str | None = None,
    caller: str | None = None,
    mission_id: str | None = None,
    lease: str | None = None,
    write_scope: str | None = None,
    llm_id: str | None = None,
) -> str:
    """leftover create-only façade (not product Commit). Prefer ``mutate``.

    GQL only on the product path; leftover ``add`` may still import @TAG pipe
    for Path-B seeds. Does not mint NEW. Fails if the leftover create-only
    mode rejects SET/DELETE. Prefer ``mutate`` for mixed CREATE/SET batches.
    """
    return await _commit(
        "add",
        wire_lines,
        allow_new_relation=allow_new_relation,
        agent=agent,
        session=session,
        caller=caller,
        mission_id=mission_id,
        lease=lease,
        write_scope=write_scope,
        llm_id=llm_id,
    )


@mcp.tool()
async def update(
    wire_lines: list[str],
    allow_new_relation: bool = False,
    agent: str | None = None,
    session: str | None = None,
    caller: str | None = None,
    mission_id: str | None = None,
    lease: str | None = None,
    write_scope: str | None = None,
    llm_id: str | None = None,
) -> str:
    """leftover patch-only façade (not product Commit). Prefer ``mutate``.

    GQL MATCH…SET / DELETE. Does not mint NEW. Prefer ``mutate`` for mixed
    CREATE/SET batches.
    """
    return await _commit(
        "update",
        wire_lines,
        allow_new_relation=allow_new_relation,
        agent=agent,
        session=session,
        caller=caller,
        mission_id=mission_id,
        lease=lease,
        write_scope=write_scope,
        llm_id=llm_id,
    )


@mcp.tool()
async def import_slice(
    from_session: str,
    anchors: list[str],
    id_policy: str = "keep",
    depth: int = 2,
    max_rows: int = 50,
    view: str | None = None,
    enable_guard: bool = True,
    agent: str | None = None,
    session: str | None = None,
    caller: str | None = None,
    mission_id: str | None = None,
    lease: str | None = None,
    write_scope: str | None = None,
) -> str:
    """Path B: import a bounded WorkingMemorySlice into the lead/mission session.

    Prefer path A (shared session re-pin_map) when Multitask already shares one
    session. Product absorb is pattern MERGE (labels+properties / type+ends).
    leftover ``id_policy`` keep|reject|remint is leftover, not a product command
    (keep = leftover MERGE-as-lookup / pattern match, not a PK policy teach).
    leftover ``anchors`` are leftover nickname cues for the export slice.
    """
    argv = [
        "import-slice",
        "--from-session",
        from_session,
        "--id-policy",
        id_policy,
        "--depth",
        str(depth),
        "--max-rows",
        str(max_rows),
    ]
    for a in anchors:
        argv.extend(["--anchor", a])
    if view:
        argv.extend(["--view", view])
    if not enable_guard:
        argv.append("--no-guard")
    if agent:
        argv.extend(["--agent", agent])
    if caller:
        argv.extend(["--caller", caller])
    if mission_id:
        argv.extend(["--mission-id", mission_id])
    if lease:
        argv.extend(["--lease", lease])
    if write_scope:
        argv.extend(["--write-scope", write_scope])
    return await _run(argv, session=session)


@mcp.tool()
async def session_acl_grant(
    caller: str,
    pin_map: bool = True,
    mutate: bool = True,
    write_scope: str | None = None,
    session: str | None = None,
) -> str:
    """Grant CapsPolicy ACL CallerId (pin_map and/or mutate + optional WorkerWriteScope)."""
    argv = ["session", "acl-grant", "--caller", caller]
    if pin_map:
        argv.append("--pin-map")
    else:
        argv.append("--no-pin-map")
    if mutate:
        argv.append("--mutate")
    else:
        argv.append("--no-mutate")
    if write_scope:
        argv.extend(["--write-scope", write_scope])
    return await _run(argv, session=session)


@mcp.tool()
async def session_acl_bind(
    mission_id: str,
    lease: str,
    session: str | None = None,
) -> str:
    """Set optional SessionBind (missionId+lease). Mutate must match when set.

    In-process trusted path MAY skip bind; InvestorApi / TCP shared require who+bind.
    """
    argv = [
        "session",
        "acl-bind",
        "--mission-id",
        mission_id,
        "--lease",
        lease,
    ]
    return await _run(argv, session=session)


@mcp.tool()
async def session_acl_enable(session: str | None = None) -> str:
    """Enable CapsPolicy ACL gates on the session."""
    return await _run(["session", "acl-enable"], session=session)


@mcp.tool()
async def reserve(
    anchor: str,
    llm_id: str,
    depth: int = 2,
    ttl_s: int = 120,
    session: str | None = None,
) -> str:
    """Reserve pin-map ego neighbourhood for ``llm_id`` (MN-REQ-12.13 RSV)."""
    argv = [
        "reserve",
        "--anchor",
        anchor,
        "--llm-id",
        llm_id,
        "--depth",
        str(depth),
        "--ttl",
        str(ttl_s),
    ]
    return await _run(argv, session=session)


@mcp.tool()
async def extend(
    llm_id: str,
    rid: str | None = None,
    anchor: str | None = None,
    ttl_s: int = 120,
    session: str | None = None,
) -> str:
    """Extend neighbourhood reserve TTL (holder ``llm_id`` must match)."""
    argv = ["extend", "--llm-id", llm_id, "--ttl", str(ttl_s)]
    if rid:
        argv.extend(["--rid", rid])
    if anchor:
        argv.extend(["--anchor", anchor])
    return await _run(argv, session=session)


@mcp.tool()
async def release(
    llm_id: str,
    rid: str | None = None,
    anchor: str | None = None,
    session: str | None = None,
) -> str:
    """Release neighbourhood reserve (holder ``llm_id`` must match)."""
    argv = ["release", "--llm-id", llm_id]
    if rid:
        argv.extend(["--rid", rid])
    if anchor:
        argv.extend(["--anchor", anchor])
    return await _run(argv, session=session)


@mcp.tool()
async def export_pin_map(
    cue: str | None = None,
    kind: str | None = None,
    locators: list[str] | None = None,
    keyword: str | None = None,
    depth: int = 2,
    max_rows: int = 50,
    view: str | None = None,
    out: str | None = None,
    session: str | None = None,
    caller: str | None = None,
    anchor: str | None = None,
    anchors: list[str] | None = None,
) -> str:
    """Write out a cue pin_map (or empty-q outline) as shaped GQL.

    MN-REQ-11.4 / 11.13. Ingest is not export. SysML v2 text is SysMLEdge's (#66).
    Empty cue is 0.11 outline
    (not a dump of S). Hard bounds stay. CueConflict if |Q|>1. Distinct from
    ``session_save``. Not Absorb. Product cue: ``kind`` / ``locators`` /
    ``keyword`` / ``cue``. leftover ``anchor`` / ``anchors`` are leftover
    nickname aliases. Optional ``out`` writes the GQL body to a path.
    """
    argv = [
        "export",
        "pin-map",
        "--depth",
        str(depth),
        "--max-rows",
        str(max_rows),
    ]
    if kind:
        argv.extend(["--kind", kind])
    for loc in locators or []:
        argv.extend(["--locator", loc])
    if keyword:
        argv.extend(["--keyword", keyword])
    if view:
        argv.extend(["--view", view])
    if out:
        argv.extend(["--out", out])
    if caller:
        argv.extend(["--caller", caller])
    ids: list[str] = []
    if cue and cue not in ids:
        ids.append(cue)
    for aid in list(anchors or []):
        if aid and aid not in ids:
            ids.append(aid)
    if anchor and anchor not in ids:
        ids.append(anchor)
    for aid in ids:
        argv.extend(["--cue", aid])
    return await _run(argv, session=session)


@mcp.tool()
async def ingest_sysml(
    path: str,
    max_nodes: int = DEFAULT_INGEST_MAX_NODES,
    max_edges: int = DEFAULT_INGEST_MAX_EDGES,
    max_files: int = 64,
    root: str | None = None,
    dry_run: bool = False,
    session: str | None = None,
) -> str:
    """Path-B SysML pin-map ingest (MN-REQ-11.16). Stable qname=/path= locators; no client NEW."""
    argv = [
        "ingest",
        "sysml",
        "--path",
        path,
        "--max-nodes",
        str(max_nodes),
        "--max-edges",
        str(max_edges),
        "--max-files",
        str(max_files),
    ]
    if root:
        argv.extend(["--root", root])
    if dry_run:
        argv.append("--dry-run")
    return await _run(argv, session=session)


def _ingest_argv(
    domain: str,
    path: str,
    *,
    max_nodes: int,
    max_edges: int,
    max_files: int,
    root: str | None,
    dry_run: bool,
) -> list[str]:
    argv = [
        "ingest",
        domain,
        "--path",
        path,
        "--max-nodes",
        str(max_nodes),
        "--max-edges",
        str(max_edges),
        "--max-files",
        str(max_files),
    ]
    if root:
        argv.extend(["--root", root])
    if dry_run:
        argv.append("--dry-run")
    return argv


@mcp.tool()
async def ingest_codebase(
    path: str,
    max_nodes: int = DEFAULT_INGEST_MAX_NODES,
    max_edges: int = DEFAULT_INGEST_MAX_EDGES,
    max_files: int = 64,
    root: str | None = None,
    dry_run: bool = False,
    session: str | None = None,
) -> str:
    """Path-B codebase ingest (MN-REQ-11.6–11.8). MOD/SYM; path=/line=/signature=."""
    return await _run(
        _ingest_argv(
            "codebase",
            path,
            max_nodes=max_nodes,
            max_edges=max_edges,
            max_files=max_files,
            root=root,
            dry_run=dry_run,
        ),
        session=session,
    )


@mcp.tool()
async def ingest_pcba(
    path: str,
    max_nodes: int = DEFAULT_INGEST_MAX_NODES,
    max_edges: int = DEFAULT_INGEST_MAX_EDGES,
    max_files: int = 64,
    root: str | None = None,
    dry_run: bool = False,
    session: str | None = None,
) -> str:
    """Path-B PCBA .ato ingest (MN-REQ-11.9, 11.14–11.15). CMP/NET/PIN locators."""
    return await _run(
        _ingest_argv(
            "pcba",
            path,
            max_nodes=max_nodes,
            max_edges=max_edges,
            max_files=max_files,
            root=root,
            dry_run=dry_run,
        ),
        session=session,
    )


@mcp.tool()
async def ingest_skills(
    path: str,
    max_nodes: int = DEFAULT_INGEST_MAX_NODES,
    max_edges: int = DEFAULT_INGEST_MAX_EDGES,
    max_files: int = 64,
    root: str | None = None,
    dry_run: bool = False,
    session: str | None = None,
) -> str:
    """Path-B skills/rules ingest (MN-REQ-11.10–11.12). SKL/RUL; skill_id=/phrase=."""
    return await _run(
        _ingest_argv(
            "skills",
            path,
            max_nodes=max_nodes,
            max_edges=max_edges,
            max_files=max_files,
            root=root,
            dry_run=dry_run,
        ),
        session=session,
    )


@mcp.tool()
async def read_list(
    tag: str | None = None,
    active_only: bool = False,
    where: list[str] | None = None,
    session: str | None = None,
) -> str:
    """List rows, optionally filtered by tag, active state, or field=value conditions.

    Use this for enumeration ("all rows of tag X") without needing prior IDs.
    `where` items are "field=value" or "field=*glob*"; repeat for AND.
    """
    argv = ["read", "list"]
    if tag:
        argv.extend(["--tag", tag])
    if active_only:
        argv.append("--active-only")
    if where:
        for w in where:
            argv.extend(["--where", w])
    return await _run(argv, session=session)


@mcp.tool()
async def housekeep_stats(session: str | None = None, caller: str | None = None) -> str:
    """Return row counts and caps for the session.

    Optional ``caller`` is the CapsPolicy who-check used when counting
    dangling PROXY rows (an ACL-protected target is ``not_reachable``).
    """
    argv = ["housekeep", "stats"]
    if caller:
        argv.extend(["--caller", caller])
    return await _run(argv, session=session)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="memnet-mcp",
        description=(
            "MemNet MCP server. Default transport is stdio (in-process graph). "
            "Use --transport streamable-http for remote Cursor url clients "
            f"(default {DEFAULT_MCP_HTTP_HOST}:{DEFAULT_MCP_HTTP_PORT}"
            f"{DEFAULT_MCP_HTTP_PATH})."
        ),
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http", "gateway"),
        default="stdio",
        help=(
            "MCP transport (default: stdio; streamable-http is opt-in remote; "
            "gateway is the product serve router)"
        ),
    )
    parser.add_argument(
        "--host",
        default=None,
        help=f"HTTP bind host (default: env MEMNET_MCP_HTTP_HOST or {DEFAULT_MCP_HTTP_HOST})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"HTTP bind port (default: env MEMNET_MCP_HTTP_PORT or {DEFAULT_MCP_HTTP_PORT})",
    )
    parser.add_argument(
        "--path",
        default=None,
        help=f"HTTP MCP path (default: env MEMNET_MCP_HTTP_PATH or {DEFAULT_MCP_HTTP_PATH})",
    )
    return parser.parse_args(argv)


def _maybe_install_import_guard() -> None:
    """Install CheapLlmImportGuard when MEMNET_IMPORT_GUARD_API_KEY is set (#63)."""
    try:
        from memnet.cheap_llm_import_guard import maybe_install_cheap_llm_import_guard

        if maybe_install_cheap_llm_import_guard():
            sys.stderr.write("# CheapLlmImportGuard installed (env key present)\n")
    except Exception as exc:  # noqa: BLE001 — MCP should still start
        sys.stderr.write(f"# CheapLlmImportGuard install skipped: {type(exc).__name__}: {exc}\n")


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    _maybe_install_import_guard()
    if args.transport == "stdio":
        from memnet_mcp.door_log import caller_class

        caller_class.set("stdio")
        mcp.run(transport="stdio")
        return

    if args.transport == "gateway":
        from memnet_mcp.product_gateway import serve_from_env

        serve_from_env(host=args.host, port=args.port)
        return

    global _door
    _door = "mcp-http"
    host = args.host if args.host is not None else mcp_http_host()
    port = args.port if args.port is not None else mcp_http_port()
    path = args.path if args.path is not None else mcp_http_path()
    try:
        run_streamable_http(mcp, host=host, port=port, path=path)
    except McpHttpBindError as exc:
        sys.stderr.write(f"@ERR: mcp_http_bind|{exc}\n")
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
