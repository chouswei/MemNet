"""MemNet MCP server — stdio (default) or opt-in streamable-http."""

from __future__ import annotations

import argparse
import json
import os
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
    expire_save_status,
    save_on_expire,
    serve_host,
    serve_port,
)
from memnet.exceptions import MemNetError
from memnet.serve import probe, send_command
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
    """serve_status through the front desk: ``session expire-status`` on every backend.

    The desk asks each backend of the product (``each_backend``, #391); each is listed
    by id, and the top level sums them. Verb usage and eviction counters are
    serve-wide and not reachable through the desk, so they are null, never the local
    empty store (#383). A desk that predates ``each_backend`` answers for one serve;
    that serve is reported and ``backends`` is null.
    """
    raw = _gateway_call(["session", "expire-status"], None, {"each_backend": True})
    payload: dict[str, Any] = {
        "transport": "gateway",
        "running": raw.get("exit_code") == 0,
        "host": None,
        "port": None,
        "verbs": None,
        "sessions_evicted": None,
        "sessions_unsaveable_held": None,
        "last_evicted_product": None,
    }
    entries = raw.get("backends")
    if isinstance(entries, list):
        backends = [_backend_status(e) for e in entries if isinstance(e, dict)]
        payload["backends"] = backends
        payload["running"] = any(b["running"] for b in backends)
        if not payload["running"]:
            payload["error"] = (
                _first_err(raw.get("stderr")) or "@ERR: gateway_unreachable|no status"
            )
            return payload
        up = [b for b in backends if b["running"]]
        payload.update(_sum_flags(up))
        persist = _merge_persist([b.get("persist") or {} for b in up])
        if persist:
            payload["persist"] = persist
        return payload
    payload["backends"] = None
    if not payload["running"]:
        payload["error"] = _first_err(raw.get("stderr")) or "@ERR: gateway_unreachable|no status"
        return payload
    stdout = raw.get("stdout") or ""
    payload.update(_expire_flags_from_stat(stdout))
    persist = _persist_from_stat(stdout)
    if persist:
        payload["persist"] = persist
    return payload


def _first_err(stderr: Any) -> str | None:
    errs = [ln for ln in str(stderr or "").splitlines() if ln.startswith("@ERR")]
    return errs[0] if errs else None


def _backend_status(entry: dict[str, Any]) -> dict[str, Any]:
    """One backend's line of a gateway serve_status (#391): id, flags, persist, error."""
    stdout = entry.get("stdout") or ""
    running = entry.get("exit_code") == 0
    out: dict[str, Any] = {"backend": entry.get("backend"), "running": running}
    if running:
        out.update(_expire_flags_from_stat(stdout))
        persist = _persist_from_stat(stdout)
        if persist:
            out["persist"] = persist
    else:
        out["error"] = _first_err(entry.get("stderr")) or "@ERR: gateway_unreachable|no status"
    return out


def _sum_flags(running: list[dict[str, Any]]) -> dict[str, bool | int | None]:
    """Top-level flags over the backends that answered (#391).

    A boolean is false when any backend says false, null when any is unknown, else
    true. The failed-snapshot count is the sum, null when any count is unknown.
    """
    out: dict[str, bool | int | None] = {}
    for key in ("save_on_expire", "expire_snapshot_dir_set"):
        values = [b[key] for b in running]
        out[key] = False if False in values else None if None in values else True
    counts = [b["expire_snapshot_failed"] for b in running]
    out["expire_snapshot_failed"] = None if None in counts else sum(counts)
    return out


def _merge_persist(parts: list[dict[str, dict[str, str]]]) -> dict[str, dict[str, str]]:
    """Top-level ``persist`` over the answering backends (#391).

    One backend's ``persist`` passes through unchanged. With several, per field:
    ``*_max`` and ``last_*`` take the largest, ``complete`` the smallest, other
    integers are summed, and any other value is kept when all agree, else "mixed".
    A backend with persist off adds nothing.
    """
    parts = [p for p in parts if p]
    if len(parts) <= 1:
        return parts[0] if parts else {}
    out: dict[str, dict[str, str]] = {}
    for line in dict.fromkeys(k for p in parts for k in p):
        fields = [p[line] for p in parts if line in p]
        merged: dict[str, str] = {}
        for key in dict.fromkeys(k for f in fields for k in f):
            vals = [f[key] for f in fields if key in f]
            if all(v.lstrip("-").isdigit() for v in vals):
                nums = [int(v) for v in vals]
                if key.endswith("_max") or key.startswith("last_"):
                    merged[key] = str(max(nums))
                elif key == "complete":
                    merged[key] = str(min(nums))
                else:
                    merged[key] = str(sum(nums))
            else:
                merged[key] = vals[0] if len(set(vals)) == 1 else "mixed"
        out[line] = merged
    return out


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
    stable_ids: bool = False,
    unique: list[str] | None = None,
    record: str | None = None,
    permanent: bool = False,
    takeover: bool = False,
) -> str:
    """Open a new MemNet session with a tag map (map_lines preferred over map_file).

    ``record=<id>`` keeps the history under that id after the session ends: a new
    id creates the record from the map; a known id attaches at its head (the map
    is ignored, any ``seed_lines`` are still added). ``record_busy`` while another
    session holds it, unless ``takeover=true``. ``permanent=true`` (needs
    ``record``) keeps the session from expiring or being evicted. Both need
    ``MEMNET_PERSIST=full``.

    ``stable_ids=true`` makes every node and edge keep its caller-given id for
    good; ``unique`` lists ``KIND.prop`` that no two live nodes may share. Both
    are one-way and need ``MEMNET_PERSIST=full`` (else ``record_unavailable``).

    Optional seed_lines are committed immediately after open (leftover ``add``
    path for Path-B / pipe seeds) exactly as given; the engine adds no default
    rows. A LAW row in seed_lines is refused ``law_removed`` (the tag is removed).

    Set allow_new_relation=True when seed_lines include EDG relations beyond
    relations.seed.txt (session_open default vocabulary); otherwise the seed batch will
    abort on the first unknown relation and roll back, leaving the session empty.

    When the seed batch fails, the session stays open but holds no seed rows
    The reply then fails with exit_code != 0 and its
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
    argv.extend(_declare_flags(stable_ids, unique))
    if record is not None:
        argv.extend(["--record", record])
    if permanent:
        argv.append("--permanent")
    if takeover:
        argv.append("--takeover")

    open_resp = await anyio.to_thread.run_sync(lambda: run_memnet(argv))
    effective_seed = list(seed_lines or [])  # committed as given: no default rows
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


def _declare_flags(stable_ids: bool, unique: list[str] | None) -> list[str]:
    flags = ["--stable-ids"] if stable_ids else []
    for spec in unique or []:
        flags.extend(["--unique", spec])
    return flags


@mcp.tool()
async def session_declare(
    session: str | None = None,
    stable_ids: bool = False,
    unique: list[str] | None = None,
    caller: str | None = None,
    agent: str | None = None,
    reason: str | None = None,
    expect_rev: int | None = None,
    record: str | None = None,
    permanent: bool | None = None,
) -> str:
    """Add stable ids or ``KIND.prop`` unique keys to a live session (one-way).

    ``record=<id>`` turns the session's history into a new record (one-way; a used
    id is refused). ``permanent`` keeps a record session for good; ``false``
    restores its TTL.

    With neither, replies ``@STAT: declared|{json}``. ``stable_ids`` is refused
    ``id_stable|unnamed|<count>`` while a live node or edge has no stored id, and
    ``unique`` is refused ``unique_violation`` while two live nodes share a value.
    Needs ``MEMNET_PERSIST=full`` to add anything.
    """
    argv = ["session", "declare", *_declare_flags(stable_ids, unique)]
    if record is not None:
        argv.extend(["--record", record])
    if permanent is not None:
        argv.append("--permanent" if permanent else "--no-permanent")
    if session:
        argv.extend(["--session", session])
    if caller:
        argv.extend(["--caller", caller])
    if agent:
        argv.extend(["--agent", agent])
    if reason:
        argv.extend(["--reason", reason])
    if expect_rev is not None:
        argv.extend(["--expect-rev", str(expect_rev)])
    return await _run(argv, session=session)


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
        warnings=resp.warnings,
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
    (MEMNET_MAX_ROWS_RAISED, default 10000, MN-REQ-20.6; refused ``limit_out_of_range`` when
    the operator sets it to 0); ``false`` opts out (refused ``limit_below_usage`` if rows
    exceed the normal cap).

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
    revive: list[str] | None = None,
) -> str:
    """Load a snapshot file into the MemNet graph (restores session state).

    ``revive`` names retired ids that ``file`` may bring back (stable ids only).

    ``file`` is a path on the serve host. Omit ``file`` and pass ``session``
    (a sid the caller already holds) to load
    ``MEMNET_EXPIRE_SNAPSHOT_DIR/{sid}.snap`` with ``keep_id``.
    Works in-process (default) or via TCP ``memnet serve`` when configured.
    Returns session id in stdout/stderr. Does not require an existing session.
    Use before pin_map / mutate when resuming mid-task.
    leftover ``add`` remains a leftover façade.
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
    for key in revive or []:
        argv.extend(["--revive", key])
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
    Auto-dir: ``MEMNET_EXPIRE_SNAPSHOT_DIR``.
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
    cursor: str | None = None,
    paged: bool = False,
    relations: list[str] | None = None,
    dir: str | None = None,  # the wire name in #437
    to: str | None = None,
    to_kind: str | None = None,
    to_locators: list[str] | None = None,
    to_keyword: str | None = None,
    cross_hops: int | None = None,
    as_of: int | None = None,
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
    for rel in relations or []:
        argv.extend(["--relation", rel])
    if dir is not None:
        argv.extend(["--dir", dir])
    if to:
        argv.extend(["--to", to])
    if to_kind:
        argv.extend(["--to-kind", to_kind])
    for loc in to_locators or []:
        argv.extend(["--to-locator", loc])
    if to_keyword:
        argv.extend(["--to-keyword", to_keyword])
    if cross_hops is not None:
        argv.extend(["--cross-hops", str(cross_hops)])
    if as_of is not None:
        argv.extend(["--as-of", str(as_of)])
    if cursor is not None:
        argv.extend(["--cursor", cursor])
    elif paged:
        argv.append("--paged")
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
    cursor: str | None = None,
    paged: bool = False,
    relations: list[str] | None = None,
    dir: str | None = None,  # the wire name in #437
    to: str | None = None,
    to_kind: str | None = None,
    to_locators: list[str] | None = None,
    to_keyword: str | None = None,
    cross_hops: int | None = None,
    as_of: int | None = None,
) -> str:
    """Live pin map: bounded shaped GQL neighbourhood. The one read.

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
    ``depth=0`` gives the seed node(s) only, no neighbourhood.
    ``max_rows`` is 1..500 (default 50); outside that range the call is
    refused ``limit_out_of_range``, never clamped. Page for more.

    Paging (opt-in): ``paged=true`` or a ``cursor`` ends the reply with
    ``@STAT: pin_map_cursor|<token>|-``. A kind / locators / keyword cue that
    lists CueConflict pages it, ``max_rows`` hits a page. A cue that reaches a
    neighbourhood (one node, or nickname cues) pages the neighbourhood,
    ``max_rows`` rows a page. The token is
    ``-`` on the last page and when the cue misses or is empty. Pass the
    token as ``cursor`` with the same cue (``max_rows`` may change; for a
    neighbourhood page a changed ``depth``, ``view``, ``relations`` or
    ``dir`` is refused). The token is opaque: never parse or build one.
    A later write does not end the paging: the next page is read as of the
    cursor's revision. Refused ``bad_cursor``, ``cursor_mismatch`` (cue
    changed), ``rev_unavailable`` or ``stale_cursor`` (a cursor without a
    revision, after a write).

    History (opt-in): ``as_of=N`` reads the session as it stood at revision N
    (writes report it as ``@STAT: rev|N``), cross-session links included; the
    live session is not changed. ``rev_unavailable`` when N cannot be replayed.

    Filters (opt-in): ``relations`` (edge types, e.g. ``["replaces"]``) walks
    only edges of those types and returns only the nodes reached through
    them; ``dir`` is ``out`` (edges from the node), ``in`` (edges into it)
    or ``both`` (default). Both apply during the walk, before the fan-out
    and ``max_rows`` caps, so a page fills with matching rows. Refused
    ``unknown_relation``, ``invalid_relation`` or ``invalid_direction``.

    Path (opt-in): ``to`` (nickname), ``to_kind``, ``to_locators`` or
    ``to_keyword`` names the other end; the reply is one shortest path from
    the cue's node to it within ``depth`` hops (ceiling 4), with the same
    filters: ``## Path hops=N`` then the path's nodes and edges in path
    order, or ``## Path none within=D``. Each end must name one node:
    refused ``not_found`` or ``cue_conflict``. Not paged.

    Cross-session (opt-in, #442): ``cross_hops`` (0 to 3) follows the
    cross-session links in the neighbourhood, PROXY nodes and catalog
    locators (a ``session`` field with ``qname`` or ``requirementId``), up to
    that many session hops, into sessions you may read (through the gateway:
    sessions of your own product only), with the same ``depth``,
    ``relations`` and ``dir``. Each followed link adds ``## CrossSession
    hop=H kind=K session=S target=T`` and its rows; links not followed are
    listed ``@FRONTIER: kind|session|target|reason`` (hop_bound, no_target,
    not_reachable, dangling, cue_conflict, fanout, rows, bytes), so you know
    the result is incomplete. Ends ``@STAT: cross_session|...``; the whole
    reply stays within ``max_rows``. ``cross_hops=0`` lists the links
    without following. Not paged, not with path mode.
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
        cursor,
        paged,
        relations,
        dir,
        to,
        to_kind,
        to_locators,
        to_keyword,
        cross_hops,
        as_of,
    )


@mcp.tool()
async def query_walk(
    cue: str | None = None,
    anchor: str | None = None,
    depth: int = 2,
    max_rows: int = 50,
    session: str | None = None,
    as_of: int | None = None,
) -> str:
    """leftover hop debug (not goldfish): ``@WALK: src -[relation]-> dst``.

    Product read is cue then ``pin_map``. leftover ``anchor`` is a leftover
    nickname alias. Prefer ``pin_map``. Not ``require_anchor``.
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
    if as_of is not None:
        argv.extend(["--as-of", str(as_of)])
    return await _run(argv, session=session)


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
    as_of: int | None = None,
) -> str:
    """Bounded GQL read (issue #341): chosen properties, count, ORDER BY, LIMIT.

    A lookup beside ``pin_map``, not the memory read (that stays ``pin_map``).
    Restored for product graph queries (#440). One statement::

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
    change); a later write does not end it, the next page is read as of the
    cursor's revision. Refused ``bad_cursor``, ``cursor_mismatch``,
    ``rev_unavailable`` or ``stale_cursor``. ``as_of=N`` reads the session as it
    stood at revision N.
    """
    argv = ["query", "gql-read", "--query", query]
    if as_of is not None:
        argv.extend(["--as-of", str(as_of)])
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
    """Follow a PROXY node one hop (pin_map and walks never follow one, unless
    pin_map asks with ``cross_hops``).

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
    durable: bool = False,
    reason: str | None = None,
    expect_rev: int | None = None,
    revive: list[str] | None = None,
) -> str:
    argv = [mode, "--stdin"]
    for key in revive or []:
        argv.extend(["--revive", key])
    if reason:
        argv.extend(["--reason", reason])
    if expect_rev is not None:
        argv.extend(["--expect-rev", str(expect_rev)])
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
    durable: bool = False,
    reason: str | None = None,
    expect_rev: int | None = None,
    revive: list[str] | None = None,
) -> str:
    """Product GQL Commit: CREATE / MERGE / SET / DELETE (gated).

    Writes accept GQL only. Does not mint leftover NEW. ``SET n.id = 'X'``
    renames an element's id (``n.merge = true`` folds it onto a taken id).
    leftover ``add`` remains a leftover façade. When session ACL is enabled:
    pass ``caller``; optional ``mission_id``+``lease``; optional ``write_scope``.
    Pass ``durable=true`` to get the reply only once the write is on disk (serve
    with ``MEMNET_PERSIST=full``); else ``durable_unavailable``, nothing written.
    ``durable_failed`` means applied in RAM but not confirmed on disk.
    ``agent`` (max 128 bytes) and ``reason`` (one line, max 1024 bytes; no
    secrets or personal data) are recorded with the write and read back by
    ``history``. ``expect_rev=N`` commits only if the session is still at
    revision N, else ``rev_conflict`` and nothing changes.
    A session with stable ids refuses renames, merges, missing ids and retired
    ids (``id_stable``); ``revive`` names retired ids this write creates again
    with the same kind, or the same source, relation and target.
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
        durable=durable,
        reason=reason,
        expect_rev=expect_rev,
        revive=revive,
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
    reason: str | None = None,
    expect_rev: int | None = None,
    revive: list[str] | None = None,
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
        reason=reason,
        expect_rev=expect_rev,
        revive=revive,
    )


@mcp.tool()
async def history(
    from_rev: int = 0,
    to_rev: int | None = None,
    writer: str | None = None,
    agent: str | None = None,
    kind: str | None = None,
    item: str | None = None,
    limit: int = 200,
    offset: int = 0,
    session: str | None = None,
    caller: str | None = None,
    record: str | None = None,
) -> str:
    """Who changed what in the session, oldest first (read from the op log).

    ``record=<id>`` (instead of ``session``) reads a record, held or not.

    Reply stdout: ``@STAT: history|from|N|to|M|head|H|more|0/1`` and one
    ``@OP: <json>`` per matching revision (revision 0 is the base state).
    Filters: ``writer``, ``agent``, ``kind``, ``item`` (``n:<id>`` or
    ``e:<id>``). Needs persist on, else ``rev_unavailable``; ACL: pin_map.
    """
    argv = [
        "query",
        "history",
        "--from-rev",
        str(from_rev),
        "--limit",
        str(limit),
        "--offset",
        str(offset),
    ]
    if to_rev is not None:
        argv.extend(["--to-rev", str(to_rev)])
    for flag, value in (
        ("--writer", writer),
        ("--agent", agent),
        ("--kind", kind),
        ("--item", item),
        ("--caller", caller),
        ("--record", record),
    ):
        if value:
            argv.extend([flag, value])
    return await _run(argv, session=session)


@mcp.tool()
async def changes(
    from_rev: int,
    to_rev: int | None = None,
    limit: int = 200,
    offset: int = 0,
    session: str | None = None,
    caller: str | None = None,
) -> str:
    """Net difference between two revisions (``to_rev`` default: newest).

    Reply stdout: ``@STAT: changes|from|A|to|B|added|x|changed|y|removed|z|more|0/1``
    and one ``@CHANGE: <json>`` per node or edge; a removed one has no
    ``fields``. Needs persist on, else ``rev_unavailable``; ACL: pin_map.
    """
    argv = [
        "query",
        "changes",
        "--from-rev",
        str(from_rev),
        "--limit",
        str(limit),
        "--offset",
        str(offset),
    ]
    if to_rev is not None:
        argv.extend(["--to-rev", str(to_rev)])
    if caller:
        argv.extend(["--caller", caller])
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
async def read_list(
    tag: str | None = None,
    active_only: bool = False,
    where: list[str] | None = None,
    session: str | None = None,
    as_of: int | None = None,
    caller: str | None = None,
) -> str:
    """List rows, optionally filtered by tag, active state, or field=value conditions.

    Use this for enumeration ("all rows of tag X") without needing prior IDs.
    `where` items are "field=value" or "field=*glob*"; repeat for AND.
    ``as_of=N`` lists the rows as they stood at revision N (needs persist
    on, else ``rev_unavailable``; ACL: pin_map for ``caller``).
    """
    argv = ["read", "list"]
    if as_of is not None:
        argv.extend(["--as-of", str(as_of)])
    if caller:
        argv.extend(["--caller", caller])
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


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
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
