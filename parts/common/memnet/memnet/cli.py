"""MemNet command-line interface."""

from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Annotated

import typer

from memnet import __version__, paging, record_decl, record_store
from memnet import as_of as as_of_read
from memnet.config import (
    DEFAULT_QUERY_DEPTH,
    DEFAULT_QUERY_MAX_ROWS,
    Caps,
    expire_save_status,
    serve_host,
    serve_port,
)
from memnet.exceptions import MemNetError
from memnet.filter import parse_wheres
from memnet.help_text import (
    add_example_text,
    agent_guide_text,
    examples_map_text,
    examples_path_text,
    examples_workflow_text,
    fields_text,
    guide_text,
)
from memnet.housekeep import dangling_rows, prune_rows, stats
from memnet.mutate_gate import MutateGate
from memnet.oplog import (
    WriteAck,
    WriteMeta,
    check_expected,
    current_rev,
    ensure,
    head_rev,
    history,
    history_at,
    logged_items,
    text_at,
    write_meta,
)
from memnet.output import (
    emit_err,
    emit_record,
    emit_session,
    emit_stdout,
    emit_wrn,
    reset_warn_budget,
)
from memnet.persist import active_worker
from memnet.pin_map_composer import (
    PinMapComposer,
    check_max_rows,
    parse_find_locators,
)
from memnet.record_decl import Declaration
from memnet.record_diff import diff_states
from memnet.registry import get_entry, remove_entry
from memnet.sanitiser import sanitise_batch
from memnet.serve import run_serve
from memnet.session import (
    ExpireOutcome,
    _expire_drop_if_overdue,
    _session_is_expired,
    close_session,
    count_sessions,
    drop_store_copy_after_local_load,
    expire_hold_count,
    expire_snap_path,
    get_session,
    get_session_for_close,
    get_session_for_save,
    list_sessions,
    open_session,
    pin_expire_snap,
    purge_expired,
    recall_expired_from_store,
    resolve_expire_load_path,
    resolve_session_id,
    session_bytes_used,
    set_session_limits,
    store_remote,
)
from memnet.snapshot import (
    effective_session_bytes,
    load_snapshot,
    snapshot_session_id,
    write_snapshot,
)
from memnet.tag_map import example_ingest_line
from memnet.verb_usage import touch_read
from memnet.walk_query import WalkQuery
from memnet.warnings import emit_session_warnings


def emit_del(record_id: str, tag: str) -> None:
    emit_stdout(f"@DEL: {record_id}|{tag}")


def emit_stat(key: str, value: int | str, cap: str = "-") -> None:
    emit_stdout(f"@STAT: {key}|{value}|{cap}")


app = typer.Typer(
    name="memnet",
    help="Net of Memory - in-memory NODE|EDGE graph for LLM agents. Run memnet guide.",
    no_args_is_help=True,
)
session_app = typer.Typer(help="Session lifecycle")
tagmap_app = typer.Typer(help="Tag map schema")
read_app = typer.Typer(help="leftover row enumeration (product read is pin_map)")
query_app = typer.Typer(
    help="Product: pin-map (the memory read) and gql-read (bounded lookup). leftover debug: walk"
)
housekeep_app = typer.Typer(help="Session stats and dangling edges")
relations_app = typer.Typer(help="EDG relation vocabulary")
examples_app = typer.Typer(help="Bundled examples")
export_app = typer.Typer(
    help="Pin-map export (shaped GQL write-out)",
)

admin_app = typer.Typer(help="Admin-only serve commands (not agent MCP)")
app.add_typer(admin_app, name="admin")
app.add_typer(session_app, name="session")
app.add_typer(tagmap_app, name="tagmap")
app.add_typer(tagmap_app, name="map")
app.add_typer(read_app, name="read")
app.add_typer(query_app, name="query")
app.add_typer(housekeep_app, name="housekeep")
app.add_typer(relations_app, name="relations")
app.add_typer(examples_app, name="examples")
app.add_typer(export_app, name="export")

AsOf = Annotated[
    int | None,
    typer.Option("--as-of", help="read the session as it stood at this revision (MN-REQ-20.3)"),
]
# MN-REQ-21.3: what the op log records about a write.
Writer = Annotated[
    str | None,
    typer.Option("--writer", help="Writer principal (set by the product gateway)"),
]
Key = Annotated[str | None, typer.Option("--key", help="Non-secret key id of the writer")]
AgentLabel = Annotated[
    str | None,
    typer.Option("--agent", help="Agent label recorded with the write (max 128 bytes)"),
]
Reason = Annotated[
    str | None,
    typer.Option("--reason", help="Why: one line, max 1024 bytes; no secrets or personal data"),
]
# MN-REQ-21.10
ExpectRev = Annotated[
    int | None,
    typer.Option("--expect-rev", help="Commit only if the session is still at this revision"),
]
# MN-REQ-21.12 / 21.13
StableIds = Annotated[
    bool,
    typer.Option("--stable-ids", help="Every node and edge keeps its id for good (one-way)"),
]
Unique = Annotated[
    list[str] | None,
    typer.Option("--unique", help="KIND.prop that no two live nodes share; repeatable (one-way)"),
]
Revive = Annotated[
    list[str] | None,
    typer.Option("--revive", help="Retired id this write may create again; repeatable"),
]
# MN-REQ-21.1
RecordId = Annotated[
    str | None,
    typer.Option("--record", help="Record id: history that outlives the session"),
]
RecordOwner = Annotated[
    str | None,
    typer.Option("--record-owner", help="Owning product (set by the product gateway)"),
]


def _caps() -> Caps:
    return Caps()


def _handle_error(exc: MemNetError) -> None:
    emit_err(exc)
    raise typer.Exit(exc.exit_code) from exc


def _writable(ss) -> None:
    """A write to a declared session needs persist on. Under the session lock."""
    try:
        record_decl.require_writable(ss.decl)
    except MemNetError as exc:
        _handle_error(exc)


def _acl_check(ss, caller: str | None, permission: str) -> None:
    from memnet.acl import check_permission

    try:
        check_permission(
            ss.acl,
            caller=caller or os.environ.get("MEMNET_CALLER"),
            permission=permission,  # type: ignore[arg-type]
            agent=os.environ.get("MEMNET_AGENT"),
        )
    except MemNetError as exc:
        _handle_error(exc)


class _SessionLock:
    """The session lock for a CLI command, entered in ``with``.

    The handle is read before the lock is taken, so a session can be dropped while
    this command waits (eviction). Entering then refuses with the miss code, as an
    ``@ERR`` exit: the body never runs and nothing is written.
    """

    def __init__(self, ss, *, exclusive: bool) -> None:
        self._cm = ss.lock(exclusive=exclusive)

    def __enter__(self) -> None:
        try:
            self._cm.__enter__()
        except MemNetError as exc:
            _handle_error(exc)
        else:
            from memnet import request_log

            request_log.mark_lock_acquired()

    def __exit__(self, *exc_info) -> bool | None:
        return self._cm.__exit__(*exc_info)


def _load_session(session: str | None, *, exclusive: bool = False, touch: bool = True):
    purge_expired(_caps())
    try:
        sid = resolve_session_id(session)
        ss = get_session(sid, _caps(), touch=touch)
    except MemNetError as exc:
        _handle_error(exc)
        raise AssertionError("unreachable") from exc
    reset_warn_budget()
    emit_session_warnings(ss, _caps())
    return ss, _SessionLock(ss, exclusive=exclusive)


def _meta(
    kind: str,
    *,
    writer: str | None,
    key: str | None,
    agent: str | None,
    reason: str | None,
    caller: str | None = None,
) -> WriteMeta:
    """MN-REQ-21.3: refuse an over-limit label before anything is read or written."""
    try:
        return write_meta(
            kind,
            writer=writer,
            key=key,
            caller=caller or os.environ.get("MEMNET_CALLER"),
            agent=agent or os.environ.get("MEMNET_AGENT"),
            reason=reason,
        )
    except MemNetError as exc:
        _handle_error(exc)
        raise AssertionError("unreachable") from exc


def _expect_rev(ss, expect_rev: int | None) -> None:
    """MN-REQ-21.10: under the session lock, before the write."""
    if expect_rev is None:
        return
    try:
        check_expected(ss, expect_rev)
    except MemNetError as exc:
        _handle_error(exc)


def _begin_write(ack: WriteAck, ss) -> None:
    """MN-REQ-20.1: refuse a write whose op log cannot be started. Under the session lock."""
    try:
        ack.before(ss)
    except MemNetError as exc:
        _handle_error(exc)


def _confirm_write(ack: WriteAck, ss) -> None:
    """MN-REQ-20.1: exit with the error unless the write is on disk. Session lock released."""
    error = ack.confirm(ss)
    if error is not None:
        _handle_error(error)
    ack.emit_rev()


def _ack_new_session(ss, meta: WriteMeta, *, drop_on_failure: bool) -> None:
    """MN-REQ-20.1 / 20.4: a created or loaded session is on disk before its id is replied.

    A new log is revision 0. ``drop_on_failure`` removes a session this command
    created, so a failed open or copy leaves nothing behind.
    """
    ack = WriteAck(meta)
    if ack.worker is None:
        return
    try:
        with ss.lock(exclusive=True):
            ack.seed(ss)
            ack.rev = current_rev(ss)
        error = ack.confirm(ss)
        if error is not None:
            raise error
    except MemNetError:
        if drop_on_failure:
            remove_entry(ss.session_id)
        raise
    ack.emit_rev()


def _ingest_lines(
    ss,
    lines: list[str],
    *,
    mode: str,
    dry_run: bool = False,
    allow_new_relation: bool = False,
    agent: str | None = None,
    caller: str | None = None,
    mission_id: str | None = None,
    lease: str | None = None,
    write_scope: str | None = None,
    revive: list[str] | None = None,
):
    """Apply one batch through the gate. On a refusal: ``@ERR``, summary, ``typer.Exit``."""
    agent = agent or os.environ.get("MEMNET_AGENT")
    caller = caller or os.environ.get("MEMNET_CALLER")
    mission_id = mission_id or os.environ.get("MEMNET_MISSION_ID")
    lease = lease or os.environ.get("MEMNET_LEASE")
    from memnet.acl import in_process_trusted

    # InvestorApi / non-trusted: require bind match when configured.
    # In-process trusted path MAY skip bind (documented).
    require_bind = not in_process_trusted()
    gate = MutateGate(ss)
    try:
        result = gate.apply(
            lines,
            mode=mode,
            dry_run=dry_run,
            allow_new_relation=allow_new_relation,
            agent=agent,
            caller=caller,
            mission_id=mission_id,
            lease=lease,
            write_scope=write_scope,
            require_bind=require_bind,
            revive=revive,
        )
    except MemNetError as exc:
        emit_err(exc)
        emit_stderr_summary(0, 1)
        raise typer.Exit(exc.exit_code) from exc
    return result


def _emit_ingest_result(result, *, dry_run: bool, durable_error: MemNetError | None = None) -> None:
    """Warnings, ack lines and id hints of an applied batch, then the summary.

    ``durable_error`` (MN-REQ-20.1): the batch is applied in RAM but could not be
    made durable, so the ack lines are followed by the error, the summary counts
    no line as ok, and the command exits with the error's code.
    """
    if dry_run:
        emit_stderr("DRY-RUN")
    for w in result.warnings:
        parts = w.split("|", 1)
        emit_wrn(parts[0], parts[1] if len(parts) > 1 else "")
    for line in result.ack_lines:
        emit_stdout(line)
    # Assigned ids (Tier A NEW mint) as compact stderr hint for agents
    if result.assigned.mapping:
        for key, rid in result.assigned.mapping.items():
            emit_stderr(f"@ID: {key}|{rid}")
    if durable_error is not None:
        emit_err(durable_error)
        emit_stderr_summary(0, 1)
        raise typer.Exit(durable_error.exit_code)
    emit_stderr_summary(len(result.ack_lines), 0)


def emit_stderr(line: str) -> None:
    sys.stderr.write(line + "\n")


def emit_stderr_summary(ok: int, fail: int) -> None:
    emit_stderr(f"ok={ok} fail={fail}")


def _emit_version(json_out: bool) -> None:
    if json_out:
        import json as _json

        emit_stdout(_json.dumps({"name": "memnet", "version": __version__}))
    else:
        emit_stdout(f"@VER: memnet|{__version__}")


def _root_version(value: bool) -> None:
    if value:
        _emit_version(False)
        raise typer.Exit(0)


@app.callback()
def _root(
    version_flag: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_root_version,
            is_eager=True,
            help="Show the installed MemNet version and exit (same as `version`).",
        ),
    ] = False,
) -> None:
    """Net of Memory root."""


@app.command()
def version(
    json_out: Annotated[
        bool, typer.Option("--json", help="Emit JSON instead of wire line")
    ] = False,
) -> None:
    """Show the installed MemNet version."""
    _emit_version(json_out)


@app.command()
def serve(
    host: Annotated[str, typer.Option("--host")] = "",
    port: Annotated[int | None, typer.Option("--port")] = None,
    request_log: Annotated[
        str,
        typer.Option(
            "--request-log",
            help="Append one JSON line per request to this file (size-rotated). "
            "Sets MEMNET_REQUEST_LOG. Off when unset.",
        ),
    ] = "",
) -> None:
    """Run the in-memory graph server (required for multi-command CLI use)."""
    if request_log.strip():
        os.environ["MEMNET_REQUEST_LOG"] = request_log.strip()
    bind_host = host or serve_host()
    bind_port = port or serve_port()
    emit_stderr(f"MEMNET_SERVE={bind_host}:{bind_port}")
    run_serve(bind_host, bind_port)


@app.command()
def guide(
    loose: Annotated[bool, typer.Option("--loose")] = False,
) -> None:
    """GQL / pin-map overview (honest about legacy pipe)."""
    emit_stdout(guide_text(loose=loose))


@examples_app.callback(invoke_without_command=True)
def examples_list(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        emit_stdout("map|workflow|add|path|agent-guide")


@examples_app.command("map")
def examples_map() -> None:
    emit_stdout(examples_map_text())


@examples_app.command("workflow")
def examples_workflow() -> None:
    emit_stdout(examples_workflow_text())


@examples_app.command("add")
def examples_add(
    tag: Annotated[str, typer.Option("--tag")],
) -> None:
    emit_stdout(add_example_text(tag))


@examples_app.command("path")
def examples_path() -> None:
    emit_stdout(examples_path_text())


@examples_app.command("agent-guide")
def examples_agent_guide() -> None:
    emit_stdout(agent_guide_text())


@tagmap_app.command("fields")
def tagmap_fields(
    tag: Annotated[str | None, typer.Option("--tag")] = None,
) -> None:
    emit_stdout(fields_text(tag))


@tagmap_app.command("show")
def tagmap_show(
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    ss, lock = _load_session(session)
    with lock:
        for t in ss.tag_map.tag_names():
            td = ss.tag_map.tags[t]
            emit_stdout(f"@{t}: {'|'.join(td.fields)}")
            emit_stdout(example_ingest_line(td))


@session_app.command("open")
def session_open(
    map_file: Annotated[str | None, typer.Option("--map-file")] = None,
    ttl: Annotated[int | None, typer.Option("--ttl")] = None,
    map_line: Annotated[list[str] | None, typer.Option("--map")] = None,
    product: Annotated[
        str | None,
        typer.Option(
            "--product",
            help="Optional gate-side product label for admin usage (not agent MCP).",
        ),
    ] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
    stable_ids: StableIds = False,
    unique: Unique = None,
    record: RecordId = None,
    permanent: Annotated[
        bool,
        typer.Option("--permanent", help="Never expires or is evicted (needs --record)"),
    ] = False,
    takeover: Annotated[
        bool,
        typer.Option("--takeover", help="Detach the session that holds the record"),
    ] = False,
    record_owner: RecordOwner = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
) -> None:
    meta = _meta("open", writer=writer, key=key, agent=agent, reason=reason, caller=caller)
    purge_expired(_caps())

    def new_session():
        if map_file:
            return open_session(map_file=map_file, ttl_minutes=ttl, caps=_caps(), product=product)
        if map_line:
            return open_session(map_lines=map_line, ttl_minutes=ttl, caps=_caps(), product=product)
        raise MemNetError("no_map", "provide --map-file or --map")

    try:
        if record is None and (permanent or takeover):
            flag = "permanent" if permanent else "takeover"
            raise MemNetError("invalid_field", f"{flag}|needs_record")
        wanted = record_decl.parse_unique(unique)
        if record is not None:
            declares = stable_ids or bool(wanted)
            ss, rev = record_store.open_record(
                record,
                new_session=new_session,
                caps=_caps(),
                ttl=ttl,
                product=product,
                meta=meta,
                declare=lambda ss: declares and _declare(ss, stable_ids=stable_ids, unique=wanted),
                declares=declares,
                permanent=permanent,
                takeover=takeover,
                owner=record_owner,
                caller=caller,
                has_map=bool(map_file or map_line),
            )
            emit_stderr(f"@STAT: rev|{rev}")
        else:
            decl = Declaration(stable_ids=stable_ids, unique=wanted)
            record_decl.require_writable(decl)  # refused before any session exists
            ss = new_session()
            ss.decl = decl
            _ack_new_session(ss, meta, drop_on_failure=True)
        emit_session(ss.session_id, ss.meta.expires_at, str(ss.meta.ttl_minutes))
        emit_stderr(f"MEMNET_SESSION={ss.session_id}")
    except MemNetError as exc:
        _handle_error(exc)


def _declare(ss, *, stable_ids: bool, unique: dict[str, list[str]]) -> bool:
    """MN-REQ-21.12 / 21.13: add to the declaration, under the session lock.

    True when something was added; a refusal changes nothing.
    """
    record_decl.require_persist()
    old = ss.decl
    retired: dict[str, dict] = {}
    if stable_ids and not old.stable_ids:
        unnamed = record_decl.unnamed_count(ss.store)
        if unnamed:
            raise MemNetError("id_stable", "unnamed", example=str(unnamed))
        live = record_decl.live_items(ss.store)
        history = logged_items(ss.session_id, ss.caps)
        retired = {key: sig for key, sig in history.items() if key not in live}
    added = {
        kind: [prop for prop in props if prop not in old.unique.get(kind, [])]
        for kind, props in unique.items()
    }
    duplicated = record_decl.duplicates(ss.store, added)
    if duplicated:
        raise MemNetError("unique_violation", duplicated[0])
    new = old.merged(Declaration(stable_ids=stable_ids, unique=unique, retired=retired))
    if new == old:
        return False
    ss.decl = new
    return True


@session_app.command("declare")
def session_declare(
    session: Annotated[str | None, typer.Option("--session")] = None,
    stable_ids: StableIds = False,
    unique: Unique = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
    record: RecordId = None,
    permanent: Annotated[
        bool | None,
        typer.Option(
            "--permanent/--no-permanent",
            help="Keep the session for good (needs a record), or restore its TTL",
        ),
    ] = None,
    record_owner: RecordOwner = None,
) -> None:
    """Add a record, permanence, stable ids or unique keys to a live session.

    Stable ids, unique keys and the record binding are one-way. No flag prints them.
    """
    meta = _meta("declare", writer=writer, key=key, agent=agent, reason=reason, caller=caller)
    try:
        wanted = record_decl.parse_unique(unique)
    except MemNetError as exc:
        _handle_error(exc)
        raise AssertionError("unreachable") from exc
    if not stable_ids and not wanted and record is None and permanent is None:
        ss, lock = _load_session(session)
        with lock:
            _acl_check(ss, caller, "pin_map")
            emit_stdout(f"@STAT: declared|{record_decl.public_json(ss.decl)}")
        return
    ss, lock = _load_session(session, exclusive=True)
    ack = WriteAck(meta)
    bound = ss.decl.record
    joins = record is not None and bound is None
    record_guard = nullcontext()
    if joins:
        try:
            record_decl.require_persist()
            record_store.validate_id(record)
        except MemNetError as exc:
            _handle_error(exc)
        record_guard = record_store.record_lock(record)
    with record_guard, lock:
        _acl_check(ss, caller, "mutate")
        _expect_rev(ss, expect_rev)
        try:
            if record is not None and bound is not None and record != bound:
                raise MemNetError("record_bound", "the session already has another record")
            if permanent and not (ss.decl.record or record):
                raise MemNetError("invalid_field", "permanent|needs_record")
            if permanent is not None:
                record_decl.require_persist()
            if joins:
                _join_record(ss, ack, record, record_owner, stable_ids=stable_ids, unique=wanted)
                if permanent:
                    _set_permanence(ss, True)
                ss.mark_written()
                ack.record(ss)
            else:
                _begin_write(ack, ss)
                changed = False
                if stable_ids or wanted:
                    changed = _declare(ss, stable_ids=stable_ids, unique=wanted)
                if permanent is not None and permanent != ss.decl.permanent:
                    _set_permanence(ss, permanent)
                    changed = True
                if changed:
                    ss.mark_written()
                    ack.record(ss)
                    if ss.decl.record:
                        record_store.update(ss)
        except MemNetError as exc:
            _handle_error(exc)
        declared = record_decl.public_json(ss.decl)
    _confirm_write(ack, ss)
    emit_stdout(f"@STAT: declared|{declared}")


def _set_permanence(ss, permanent: bool) -> None:
    """MN-REQ-21.2, under the session lock. Turning it off starts a fresh TTL."""
    from memnet.session import _slide_expiry

    decl = ss.decl.copy()
    decl.permanent = permanent
    ss.decl = decl
    if permanent:
        record_store.set_permanent(ss.entry)
    else:
        ss.meta.expires_at = ss.meta.created_at
        _slide_expiry(ss.meta)


def _join_record(
    ss,
    ack: WriteAck,
    record: str,
    owner: str | None,
    *,
    stable_ids: bool,
    unique: dict[str, list[str]],
) -> None:
    """``declare --record``: the session's log becomes the record's. Under both locks."""
    record_store.claim_check(record, owner)
    if ss.decl.record:
        raise MemNetError("record_bound", "the session already has another record")
    try:
        ensure(ss, ack.worker.io)  # the log holds the state ahead of the declaration
    except OSError as exc:
        raise MemNetError("durable_failed", type(exc).__name__) from exc
    before = ss.decl
    try:
        if stable_ids or unique:
            _declare(ss, stable_ids=stable_ids, unique=unique)
        decl = ss.decl.copy()
        decl.record = record
        ss.decl = decl
        record_store.migrate(ss, record, owner)
    except MemNetError:
        ss.decl = before
        raise


@session_app.command("current")
def session_current(
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    sid = session or os.environ.get("MEMNET_SESSION")
    if not sid:
        emit_session("none", "")
        return
    try:
        ss = get_session(sid, _caps())
        from datetime import datetime

        expires = datetime.fromisoformat(ss.meta.expires_at.replace("Z", "+00:00"))
        from memnet.session import utc_now

        left = max(0, int((expires - utc_now()).total_seconds() // 60))
        modified = ss.meta.modified_at or "-"
        emit_session(sid, str(left), modified)
    except MemNetError:
        emit_session("none", "")


@session_app.command("list")
def session_list() -> None:
    """List live session ids (named strata; not ANN) with ``sessions|n/max``."""
    caps = _caps()
    n = count_sessions(caps)
    emit_stdout(f"@STAT: sessions|{n}/{caps.max_sessions}")
    emit_stat("expire_snapshot_failed", expire_hold_count())
    for sid, exp, left, modified in list_sessions(caps):
        emit_session(sid, exp, str(left), modified)


@session_app.command("save")
def session_save(
    file: Annotated[Path, typer.Option("--file", help="User snapshot path (wire format)")],
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
) -> None:
    """Write the session graph. After TTL, only if MEMNET_SAVE_ON_EXPIRE."""
    try:
        sid = resolve_session_id(session)
        ss, expired = get_session_for_save(sid, _caps())
    except MemNetError as exc:
        _handle_error(exc)
        raise AssertionError("unreachable") from exc
    _acl_check(ss, caller, "pin_map")
    reset_warn_budget()
    with _SessionLock(ss, exclusive=True):
        try:
            rows = write_snapshot(ss, file)
        except MemNetError as exc:
            _handle_error(exc)
            raise AssertionError("unreachable") from exc
        if expired:
            ss.drop_if_overdue_locked()
    if expired:
        emit_wrn("session_expired_saved", str(file))
    emit_stat("saved", rows, str(file))
    emit_stderr(f"saved {rows} rows to {file}")


@session_app.command("copy")
def session_copy(
    source: Annotated[
        str,
        typer.Option("--from", help="Session id to copy (left untouched)", callback=_nonblank_id),
    ],
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
) -> None:
    """Copy a live session in memory under a new id (same graph, fresh TTL). No file."""
    from memnet.snapshot import copy_session

    meta = _meta("copy", writer=writer, key=key, agent=agent, reason=reason, caller=caller)
    try:
        ss = copy_session(
            source,
            caps=_caps(),
            caller=caller or os.environ.get("MEMNET_CALLER"),
            agent=os.environ.get("MEMNET_AGENT"),
        )
        try:
            record_decl.require_writable(ss.decl)
        except MemNetError:
            remove_entry(ss.session_id)
            raise
        _ack_new_session(ss, meta, drop_on_failure=True)
    except MemNetError as exc:
        _handle_error(exc)
        raise AssertionError("unreachable") from exc
    rows = ss.store.row_count_non_law()
    edges = len(ss.store._by_tag.get("EDG", ()))
    emit_session(ss.session_id, ss.meta.expires_at, str(ss.meta.ttl_minutes))
    emit_stat("copied", rows)
    emit_stat("nodes", rows - edges)
    emit_stat("edges", edges)
    emit_stderr(f"MEMNET_SESSION={ss.session_id}")


@session_app.command("load")
def session_load(
    file: Annotated[
        Path | None,
        typer.Option("--file", help="Snapshot from session save"),
    ] = None,
    ttl: Annotated[int | None, typer.Option("--ttl")] = None,
    keep_id: Annotated[
        bool,
        typer.Option("--keep-id", help="Reuse session id from snapshot"),
    ] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
    revive: Revive = None,
    record: RecordId = None,
    record_owner: RecordOwner = None,
) -> None:
    """Load a snapshot. ``--file`` or expire-dir load by ``--session`` (known sid)."""
    meta = _meta("load", writer=writer, key=key, agent=agent, reason=reason, caller=caller)
    caps = _caps()
    if file is None:
        sid_hint = session or os.environ.get("MEMNET_SESSION")
        if sid_hint:
            entry = get_entry(sid_hint)
            acl = getattr(entry, "acl", None) if entry is not None else None
            if acl is not None and acl.enabled:
                from types import SimpleNamespace

                _acl_check(SimpleNamespace(acl=acl), caller, "pin_map")
    purge_expired(caps)
    from_snapshot = False
    warnings: list[str] = []
    try:
        if revive and file is None:
            raise MemNetError("invalid_field", "revive|needs_file")
        if record is not None:
            if file is None or keep_id or expect_rev is not None:
                raise MemNetError("invalid_field", "record|needs_file_without_keep_id")
            ss, rev = record_store.load_into(
                record,
                file,
                caps=caps,
                ttl=ttl,
                meta=meta,
                revive=revive,
                owner=record_owner,
                caller=caller,
                warnings=warnings,
            )
            for warning in warnings:
                emit_wrn(*warning.split("|", 1))
            emit_stderr(f"@STAT: rev|{rev}")
            emit_session(ss.session_id, ss.meta.expires_at, str(ss.meta.ttl_minutes))
            emit_stderr(f"MEMNET_SESSION={ss.session_id}")
            emit_stat("loaded", ss.store.row_count_non_law(), str(file))
            _emit_loaded_acl(ss.session_id)
            return
        if expect_rev is not None:
            with _expected_load(file, keep_id, expect_rev, caps):
                with _replaced_declared(file, keep_id, caps) as replaced:
                    admit = _load_admit(replaced, revive, warnings, record_owner)
                    ss = load_snapshot(file, caps=caps, ttl_minutes=ttl, keep_id=True, admit=admit)
            from_snapshot = True
        elif file is not None:
            with _replaced_declared(file, keep_id, caps) as replaced:
                admit = _load_admit(replaced, revive, warnings, record_owner)
                ss = load_snapshot(file, caps=caps, ttl_minutes=ttl, keep_id=keep_id, admit=admit)
            from_snapshot = True
        else:
            sid = session or os.environ.get("MEMNET_SESSION")
            if not sid:
                raise MemNetError(
                    "no_session",
                    "provide --file or --session",
                    exit_code=2,
                )
            entry = get_entry(sid)
            live = entry is not None
            if entry is not None and _session_is_expired(entry):
                outcome = _expire_drop_if_overdue(sid, caps)
                if outcome not in (ExpireOutcome.DROPPED, ExpireOutcome.RENEWED):
                    # Busy or unsaveable: kept live for a later sweep.
                    raise MemNetError("session_expired", "overdue", exit_code=2)
                live = outcome is ExpireOutcome.RENEWED
            if live:
                ss = get_session(sid, caps)
            elif store_remote(caps) is not None:
                # MN-REQ-06.27: recall from the shared store; this node becomes the owner.
                ss = recall_expired_from_store(sid, caps, ttl_minutes=ttl)
                from_snapshot = True
            else:
                # The folder bound (#322) never deletes a snapshot while it loads.
                with pin_expire_snap(expire_snap_path(sid, caps)):
                    path = resolve_expire_load_path(sid, caps)
                    ss = load_snapshot(
                        path,
                        caps=caps,
                        ttl_minutes=ttl,
                        keep_id=True,
                        hide_path=True,
                    )
                    drop_store_copy_after_local_load(path)
                from_snapshot = True
        for warning in warnings:
            emit_wrn(*warning.split("|", 1))
        if from_snapshot:
            _ack_new_session(ss, meta, drop_on_failure=False)
        emit_session(ss.session_id, ss.meta.expires_at, str(ss.meta.ttl_minutes))
        emit_stderr(f"MEMNET_SESSION={ss.session_id}")
        emit_stat("loaded", ss.store.row_count_non_law(), str(file) if file is not None else "-")
        if from_snapshot:
            _emit_loaded_acl(ss.session_id)
    except MemNetError as exc:
        _handle_error(exc)


@contextmanager
def _expected_load(file: Path | None, keep_id: bool, expect_rev: int, caps: Caps):
    """MN-REQ-21.10: hold the live session a ``--keep-id`` load replaces, at ``expect_rev``."""
    if file is None or not keep_id:
        # Every other load makes or recalls a session: it has no revision to expect.
        raise MemNetError("rev_unavailable", "needs --file with --keep-id", exit_code=2)
    sid = snapshot_session_id(file)
    if sid is None or get_entry(sid) is None:
        raise MemNetError("rev_unavailable", "no live session", exit_code=2)
    ss = get_session(sid, caps, touch=False)
    with ss.lock(exclusive=True):
        check_expected(ss, expect_rev)
        yield


@contextmanager
def _replaced_declared(file: Path, keep_id: bool, caps: Caps):
    """The declaration and live ids of a declared session a ``--keep-id`` load replaces.

    Holds that session's lock, so no id it writes can escape retirement. None otherwise.
    """
    sid = snapshot_session_id(file) if keep_id else None
    entry = get_entry(sid) if sid is not None else None
    if entry is None or not entry.decl.declared:
        yield None
    elif _session_is_expired(entry):
        yield entry.decl.copy(), record_decl.live_items(entry.store)
    else:
        ss = get_session(sid, caps, touch=False)
        with ss.lock(exclusive=True):
            yield ss.decl.copy(), record_decl.live_items(ss.store)


def _load_admit(replaced, revive: list[str] | None, warnings: list[str], owner: str | None):
    """Check a snapshot's state before it is registered (MN-REQ-21.12 / 21.13).

    A record binding comes only from the session replaced, never from the file.
    """
    old_decl, old_live = replaced or (None, None)

    def admit(entry) -> None:
        decl = entry.decl.copy()
        decl.record, decl.permanent = None, False
        decl = decl.merged(old_decl) if old_decl else decl
        if decl.record and owner is not None:
            record_store.require(decl.record, owner)
        record_decl.require_writable(decl)
        entry.decl, found = record_decl.check_loaded(decl, entry.store, old_live, revive)
        warnings.extend(found)
        if entry.decl.permanent:
            record_store.set_permanent(entry)

    return admit


def _emit_loaded_acl(session_id: str) -> None:
    """Say what the snapshot's ACL restored. Absent means an older snapshot (ACL off)."""
    entry = get_entry(session_id)
    acl = entry.acl if entry is not None else None
    if acl is None:
        emit_stdout("@ACL: absent|off")
        return
    enabled = 1 if acl.enabled else 0
    bind = 1 if acl.bind is not None else 0
    emit_stdout(f"@ACL: loaded|enabled={enabled}|callers={len(acl.callers)}|bind={bind}")


@admin_app.command("usage-report")
def admin_usage_report(
    token: Annotated[
        str | None,
        typer.Option(
            "--token",
            help="Admin token presented by the caller (do not log). Not MEMNET_ADMIN_TOKEN.",
        ),
    ] = None,
) -> None:
    """Read-only admin usage JSON. Not an agent MCP tool. Peek only; no mn_* ids."""
    from memnet.admin_usage import caller_token, usage_report_envelope

    presented = token if token else caller_token()
    result = usage_report_envelope(presented)
    if result["stdout"]:
        sys.stdout.write(result["stdout"])
    if result["stderr"]:
        sys.stderr.write(result["stderr"])
    code = int(result["exit_code"] or 0)
    if code:
        raise typer.Exit(code)


@admin_app.command("upgrade-prepare")
def admin_upgrade_prepare(
    token: Annotated[
        str | None,
        typer.Option(
            "--token",
            help="Admin token presented by the caller (do not log). Not MEMNET_ADMIN_TOKEN.",
        ),
    ] = None,
    allow_unsaved: Annotated[
        bool,
        typer.Option(
            "--allow-unsaved",
            help="Reach ready-to-stop even when a session could not be snapshotted.",
        ),
    ] = False,
    state_dir: Annotated[
        str | None,
        typer.Option("--state-dir", help="Manifest directory (default MEMNET_STATE_DIR)."),
    ] = None,
) -> None:
    """Snapshot every loaded session and write an upgrade manifest. Not agent MCP."""
    from pathlib import Path

    from memnet.admin_usage import caller_token
    from memnet.upgrade import prepare_upgrade

    presented = token if token else caller_token()
    directory = Path(state_dir) if state_dir else None
    try:
        result = prepare_upgrade(presented, allow_unsaved=allow_unsaved, directory=directory)
    except MemNetError as exc:
        _handle_error(exc)
        return
    sys.stdout.write(result.stdout_json())
    sys.stderr.write(result.stat + "\n")
    if result.exit_code:
        sys.stderr.write(f"@ERR: upgrade_blocked|unsaved|{len(result.unsaved)}\n")
        raise typer.Exit(result.exit_code)


@admin_app.command("upgrade-verify")
def admin_upgrade_verify(
    before: Annotated[
        Path,
        typer.Option("--before", help="Saved upgrade or checkpoint manifest to compare."),
    ],
    token: Annotated[
        str | None,
        typer.Option(
            "--token",
            help="Admin token (do not log). Default MEMNET_ADMIN_TOKEN of this shell.",
        ),
    ] = None,
    host: Annotated[str | None, typer.Option("--host", help="Serve host.")] = None,
    port: Annotated[int | None, typer.Option("--port", help="Serve port.")] = None,
    scratch: Annotated[
        Path | None,
        typer.Option("--scratch", help="New dir for the throwaway checkpoint (removed)."),
    ] = None,
) -> None:
    """Health and data check after an upgrade: exit 3 on any mismatch. Runs client side."""
    from memnet.admin_usage import configured_admin_token
    from memnet.upgrade import verify_upgrade

    presented = token if token else configured_admin_token()
    try:
        report = verify_upgrade(before, token=presented, host=host, port=port, scratch=scratch)
    except MemNetError as exc:
        _handle_error(exc)
        return
    sys.stdout.write(report.stdout_json())
    sys.stderr.write(report.stderr_text())
    if report.exit_code:
        raise typer.Exit(report.exit_code)


@admin_app.command("checkpoint")
def admin_checkpoint(
    token: Annotated[
        str | None,
        typer.Option(
            "--token",
            help="Admin token presented by the caller (do not log). Not MEMNET_ADMIN_TOKEN.",
        ),
    ] = None,
    state_dir: Annotated[
        str | None,
        typer.Option("--state-dir", help="State directory (default MEMNET_STATE_DIR)."),
    ] = None,
) -> None:
    """Save every loaded session without draining. Not an agent MCP tool."""
    from memnet.admin_usage import caller_token
    from memnet.checkpoint import run_checkpoint

    presented = token if token else caller_token()
    directory = Path(state_dir) if state_dir else None
    try:
        result = run_checkpoint(presented, directory=directory)
    except MemNetError as exc:
        _handle_error(exc)
        return
    sys.stdout.write(result.stdout_text())
    if result.stderr_text():
        sys.stderr.write(result.stderr_text())
    if result.exit_code:
        raise typer.Exit(result.exit_code)


@admin_app.command("record-delete")
def admin_record_delete(
    record: Annotated[str, typer.Option("--record", help="Record id to delete")],
    token: Annotated[
        str | None,
        typer.Option(
            "--token",
            help="Admin token presented by the caller (do not log). Not MEMNET_ADMIN_TOKEN.",
        ),
    ] = None,
    detach: Annotated[
        bool, typer.Option("--detach", help="Also end the session attached to the record")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Report what would go; change nothing")
    ] = False,
) -> None:
    """Delete a record's data for good, keeping a tombstone. Not an agent MCP tool."""
    from memnet.admin_usage import authenticate, caller_token

    try:
        authenticate(token if token else caller_token())
        info = record_store.delete(record, force_detach=detach, dry_run=dry_run)
    except MemNetError as exc:
        _handle_error(exc)
        return
    state = "dry-run" if dry_run else "deleted"
    emit_stdout(
        f"@STAT: record-delete|{state}|record|{info['record']}"
        f"|revisions|{info['revisions']}|bytes|{info['bytes']}"
    )
    emit_stderr(
        "checkpoints, backups and saved files made earlier still hold copies of this record"
    )


@admin_app.command("checkpoint-verify")
def admin_checkpoint_verify(
    directory: Annotated[Path, typer.Argument(help="Checkpoint directory to check.")],
    token: Annotated[
        str | None,
        typer.Option(
            "--token",
            help="Admin token presented by the caller (do not log). Not MEMNET_ADMIN_TOKEN.",
        ),
    ] = None,
) -> None:
    """Check a checkpoint directory in a throwaway store. Not an agent MCP tool."""
    from memnet.admin_usage import caller_token
    from memnet.checkpoint import verify_checkpoint

    presented = token if token else caller_token()
    try:
        result = verify_checkpoint(directory, presented)
    except MemNetError as exc:
        _handle_error(exc)
        return
    sys.stdout.write(result.stdout_text())
    if result.stderr_text():
        sys.stderr.write(result.stderr_text())
    if result.exit_code:
        raise typer.Exit(result.exit_code)


@session_app.command("expire-status")
def session_expire_status() -> None:
    """Booleans for expire-save (serve_status). Path redacted; no sids."""
    flags = expire_save_status()
    purge_expired(_caps())
    emit_stat("save_on_expire", int(flags["save_on_expire"]))
    emit_stat("expire_snapshot_dir_set", int(flags["expire_snapshot_dir_set"]))
    emit_stat("expire_snapshot_failed", expire_hold_count())
    from memnet.persist import status_lines

    for line in status_lines():  # MN-REQ-06.20: only while the worker runs (full)
        emit_stdout(line)


@session_app.command("verb-usage")
def session_verb_usage() -> None:
    """Per-verb usage counters of this process, one JSON line (MN-REQ-06.21). Peek only."""
    from memnet import verb_usage

    sys.stdout.write(json.dumps(verb_usage.snapshot(), separators=(",", ":")) + "\n")


@session_app.command("load-report")
def session_load_report() -> None:
    """Load of this serve, one JSON line (MN-REQ-06.23). Counts and caps only; no session ids."""
    from memnet.admin_usage import load_report

    sys.stdout.write(json.dumps(load_report(), separators=(",", ":")) + "\n")


def _nonblank_id(value: str) -> str:
    """An empty or blank positional id is a usage error, never a lookup (exit 2, @ERR: usage)."""
    if not value.strip():
        raise typer.BadParameter("id must not be empty")
    return value


@session_app.command("close")
def session_close(
    session_id: Annotated[str, typer.Argument(callback=_nonblank_id)],
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
) -> None:
    try:
        ss = get_session_for_close(session_id, _caps())
        _acl_check(ss, caller, "mutate")
        kept = ss.decl.record
        close_session(session_id, _caps())
        worker = WriteAck().worker
        if worker is not None:
            worker.sync_removal(session_id)  # MN-REQ-20.1: closed stays closed
        if kept:
            emit_stat("record", "kept")
        emit_session(session_id, "closed")
    except MemNetError as exc:
        _handle_error(exc)


def _emit_session_limits(ss) -> None:
    """The TTL and caps in force on a session (MN-REQ-05.6). Third field: who set the cap."""
    m = ss.meta
    emit_stat("ttl_minutes", m.ttl_minutes, "session")
    emit_stat("expires_at", m.expires_at)
    max_rows = ss.store.effective_max_rows()
    owner = "session" if m.max_rows is not None else "process"
    if m.rows_raised:
        owner = f"{owner},raised"
    emit_stat("max_rows", max_rows, owner)
    max_bytes = effective_session_bytes(ss)
    owner = "session" if m.max_session_bytes is not None else "process"
    emit_stat("max_session_bytes", max_bytes, owner)
    emit_stat("rows", ss.store.row_count_non_law(), str(max_rows))
    try:
        used: int | str = session_bytes_used(ss)
    except MemNetError:
        used = "-"  # unsaveable fixed-tag width: no exact total
    emit_stat("session_bytes", used, str(max_bytes))
    rev = current_rev(ss)
    if rev is not None:
        emit_stat("rev", rev)  # MN-REQ-20.4


@session_app.command("limits")
def session_limits(
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
) -> None:
    """Show a live session's TTL, row cap and byte cap with current usage (MN-REQ-05.6)."""
    ss, lock = _load_session(session)
    with lock:
        _acl_check(ss, caller, "pin_map")
        _emit_session_limits(ss)


@session_app.command("set-limits")
def session_set_limits(
    session: Annotated[str | None, typer.Option("--session")] = None,
    ttl: Annotated[str | None, typer.Option("--ttl", help="Minutes 1..1440")] = None,
    max_rows: Annotated[
        str | None,
        typer.Option("--max-rows", help="Row cap 1..MEMNET_MAX_ROWS, or default"),
    ] = None,
    max_bytes: Annotated[
        str | None,
        typer.Option("--max-bytes", help="Byte cap 1..MEMNET_MAX_SESSION_BYTES, or default"),
    ] = None,
    raise_rows: Annotated[
        bool | None,
        typer.Option(
            "--raise-rows/--no-raise-rows",
            help="Opt this session in or out of the raised row ceiling MEMNET_MAX_ROWS_RAISED",
        ),
    ] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
) -> None:
    """Change a live session's TTL and caps, all or nothing (MN-REQ-05.6).

    A cap below current usage refuses limit_below_usage and nothing changes:
    rows are never dropped. The TTL restarts at this call.
    """
    meta = _meta(
        "set-limits",
        writer=writer,
        key=key,
        agent=agent,
        reason=reason,
        caller=caller,
    )
    ss, lock = _load_session(session, exclusive=True)
    ack = WriteAck(meta)
    with lock:
        _acl_check(ss, caller, "mutate")
        _expect_rev(ss, expect_rev)
        _writable(ss)
        _begin_write(ack, ss)
        try:
            set_session_limits(
                ss, ttl=ttl, max_rows=max_rows, max_bytes=max_bytes, raise_rows=raise_rows
            )
        except MemNetError as exc:
            _handle_error(exc)
        ack.record(ss)
    _confirm_write(ack, ss)
    with _SessionLock(ss, exclusive=False):
        _emit_session_limits(ss)


@session_app.command("acl-enable")
def session_acl_enable(
    session: Annotated[str | None, typer.Option("--session")] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
) -> None:
    """Enable CapsPolicy ACL on a session (who / pin_map-vs-mutate / scope / bind)."""
    meta = _meta("acl-enable", writer=writer, key=key, agent=agent, reason=reason)
    ss, lock = _load_session(session, exclusive=True)
    ack = WriteAck(meta)
    with lock:
        _expect_rev(ss, expect_rev)
        _writable(ss)
        _begin_write(ack, ss)
        ss.enable_acl()
        ack.record(ss)
    _confirm_write(ack, ss)
    emit_stdout("@ACL: enabled")


@session_app.command("acl-grant")
def session_acl_grant(
    caller: Annotated[str, typer.Option("--caller")],
    pin_map: Annotated[
        bool,
        typer.Option("--pin-map/--no-pin-map", help="Allow pin_map (read)"),
    ] = True,
    mutate: Annotated[
        bool,
        typer.Option("--mutate/--no-mutate", help="Allow mutate (write)"),
    ] = True,
    write_scope: Annotated[
        str | None,
        typer.Option(
            "--write-scope",
            help="WorkerWriteScope: anchors=a,b;ids=x;labels=TSK;relations=about",
        ),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
) -> None:
    """Grant a CallerId with pin_map and/or mutate permission (+ optional scope)."""
    meta = _meta("acl-grant", writer=writer, key=key, agent=agent, reason=reason)
    ss, lock = _load_session(session, exclusive=True)
    ack = WriteAck(meta)
    with lock:
        _expect_rev(ss, expect_rev)
        _writable(ss)
        _begin_write(ack, ss)
        try:
            ss.grant_caller(
                caller,
                can_pin_map=pin_map,
                can_mutate=mutate,
                write_scope=write_scope,
            )
        except MemNetError as exc:
            _handle_error(exc)
        ack.record(ss)
    _confirm_write(ack, ss)
    scope = write_scope or "-"
    emit_stdout(
        f"@ACL: grant|{caller}|pin_map={'1' if pin_map else '0'}|"
        f"mutate={'1' if mutate else '0'}|scope={scope}"
    )


@session_app.command("acl-bind")
def session_acl_bind(
    mission_id: Annotated[str, typer.Option("--mission-id")],
    lease: Annotated[str, typer.Option("--lease")],
    session: Annotated[str | None, typer.Option("--session")] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
) -> None:
    """Set optional SessionBind (missionId+lease). Mutate must match when set.

    In-process trusted path (MEMNET_SERVE_INTERNAL / MEMNET_TEST_INLINE) MAY
    skip bind match; InvestorApi / TCP shared paths require who + bind.
    """
    meta = _meta("acl-bind", writer=writer, key=key, agent=agent, reason=reason)
    ss, lock = _load_session(session, exclusive=True)
    ack = WriteAck(meta)
    with lock:
        _expect_rev(ss, expect_rev)
        _writable(ss)
        _begin_write(ack, ss)
        try:
            ss.set_bind(mission_id, lease)
        except MemNetError as exc:
            _handle_error(exc)
        ack.record(ss)
    _confirm_write(ack, ss)
    emit_stdout("@ACL: bind|set")


@export_app.command("pin-map")
def export_pin_map_cmd(
    kind: Annotated[str | None, typer.Option("--kind")] = None,
    locator: Annotated[
        list[str] | None,
        typer.Option("--locator", help="KEY=VAL field cue; repeatable"),
    ] = None,
    cue: Annotated[
        list[str] | None,
        typer.Option("--cue", help="Product nickname cue; CueConflict if |Q|>1"),
    ] = None,
    keyword: Annotated[str | None, typer.Option("--keyword")] = None,
    anchor: Annotated[
        list[str] | None,
        typer.Option("--anchor", help="leftover alias for --cue (nickname, not store key)"),
    ] = None,
    depth: Annotated[int, typer.Option("--depth")] = DEFAULT_QUERY_DEPTH,
    max_rows: Annotated[int, typer.Option("--max-rows")] = DEFAULT_QUERY_MAX_ROWS,
    view: Annotated[
        str | None,
        typer.Option(
            "--view",
            help="Pin-map grain: shell|interior (teach); flowchart|parts|statechart (soft).",
        ),
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Write shaped GQL body to this path"),
    ] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """Write out a cue pin_map (or empty-q outline) as shaped GQL.

    MN-REQ-11.4 / 11.13. Ingest is not export. SysML v2 text is SysMLEdge's (#66).
    Empty cue is 0.11 outline
    (not a dump of S). Hard bounds stay. CueConflict if |Q|>1. Distinct from
    session save/load. Not Absorb.     leftover --anchor is a leftover nickname alias.
    """
    from memnet.pin_map_export import export_pin_map

    locators = []
    try:
        locators = parse_find_locators(locator)
    except MemNetError as exc:
        _handle_error(exc)
        return
    nicks: list[str] = []
    for src in (cue or []) + (anchor or []):
        if src and src not in nicks:
            nicks.append(src)
    ss, lock = _load_session(session)
    with lock:
        try:
            result = export_pin_map(
                ss,
                kind=kind,
                locators=locators,
                keyword=keyword,
                leftover_nicks=nicks,
                depth=depth,
                max_rows=max_rows,
                view=view,
                caller=caller or os.environ.get("MEMNET_CALLER"),
                agent=os.environ.get("MEMNET_AGENT"),
                out_path=out,
            )
        except MemNetError as exc:
            _handle_error(exc)
            return
        emit_stdout(result.header)
        if result.body and out is None:
            for line in result.body.splitlines():
                emit_stdout(line)


@relations_app.command("list")
def relations_list(
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    ss, lock = _load_session(session)
    with lock:
        for rel in sorted(ss.relations):
            emit_stdout(f"@REL: {rel}")


def _decode_ingest_text(raw: str | bytes) -> str:
    if isinstance(raw, bytes):
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise MemNetError("encoding", "input must be UTF-8") from exc
    return raw


def _read_ingest_input(
    line: str | None,
    file: Path | None,
    stdin: bool,
    caps: Caps,
) -> list[str]:
    from memnet.wire import split_lf_lines

    raw_lines: list[str] = []
    if line:
        raw_lines = split_lf_lines(line) if line else []
    elif file:
        raw_lines = split_lf_lines(_decode_ingest_text(file.read_bytes()))
    elif stdin:
        if hasattr(sys.stdin, "buffer"):
            raw_lines = split_lf_lines(_decode_ingest_text(sys.stdin.buffer.read()))
        else:
            raw_lines = split_lf_lines(sys.stdin.read())
    else:
        raise MemNetError("no_input", "provide line, --file, or --stdin")
    if len(raw_lines) > caps.max_batch_lines:
        _handle_error(
            MemNetError(
                "limit_exceeded",
                f"batch_lines|{len(raw_lines)}/{caps.max_batch_lines}",
            )
        )
    try:
        return sanitise_batch(raw_lines)
    except MemNetError as exc:
        _handle_error(exc)
        raise AssertionError("unreachable") from exc


def _ingest_cmd(
    mode: str,
    line: str | None,
    file: Path | None,
    stdin: bool,
    dry_run: bool,
    allow_new_relation: bool,
    agent: str | None,
    session: str | None,
    caller: str | None = None,
    mission_id: str | None = None,
    lease: str | None = None,
    write_scope: str | None = None,
    durable: bool = False,
    *,
    writer: str | None = None,
    key: str | None = None,
    reason: str | None = None,
    expect_rev: int | None = None,
    revive: list[str] | None = None,
) -> None:
    meta = _meta(
        mode,
        writer=writer,
        key=key,
        agent=agent,
        reason=reason,
        caller=caller,
    )
    # MN-REQ-20.1: every committed write is durable; a dry run writes nothing.
    ack = None if dry_run else WriteAck(meta)
    if durable and ack is not None and ack.worker is None:
        # Refused before anything is written: there is nowhere to make it durable.
        _handle_error(MemNetError("durable_unavailable", "persist_off", exit_code=2))
    # Not a touch here: the gate touches on a committed write (MN-REQ-05.5).
    ss, lock = _load_session(session, exclusive=not dry_run, touch=False)
    caps = _caps()
    lines = _read_ingest_input(line, file, stdin, caps)
    with lock:
        _expect_rev(ss, expect_rev)
        if ack is not None:
            try:
                ack.before(ss)
            except MemNetError as exc:
                emit_err(exc)
                emit_stderr_summary(0, 1)
                raise typer.Exit(exc.exit_code) from exc
        result = _ingest_lines(
            ss,
            lines,
            mode=mode,
            dry_run=dry_run,
            allow_new_relation=allow_new_relation,
            agent=agent,
            caller=caller,
            mission_id=mission_id,
            lease=lease,
            write_scope=write_scope,
            revive=revive,
        )
        if ack is not None:
            ack.record(ss)
    # The session lock is released: any capture from here on holds this batch.
    durable_error = None if ack is None else ack.confirm(ss)
    if ack is not None and durable_error is None:
        ack.emit_rev()
    _emit_ingest_result(result, dry_run=dry_run, durable_error=durable_error)


@app.command("mutate")
def mutate_cmd(
    line: Annotated[str | None, typer.Argument()] = None,
    file: Annotated[Path | None, typer.Option("--file")] = None,
    stdin: Annotated[bool, typer.Option("--stdin")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run")] = False,
    allow_new_relation: Annotated[bool, typer.Option("--allow-new-relation")] = False,
    agent: Annotated[str | None, typer.Option("--agent")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    mission_id: Annotated[
        str | None,
        typer.Option("--mission-id", help="Optional SessionBind mission id"),
    ] = None,
    lease: Annotated[
        str | None,
        typer.Option("--lease", help="Optional SessionBind lease"),
    ] = None,
    write_scope: Annotated[
        str | None,
        typer.Option(
            "--write-scope",
            help="WorkerWriteScope: anchors=a,b;ids=x;labels=TSK;relations=about",
        ),
    ] = None,
    durable: Annotated[
        bool,
        typer.Option(
            "--durable",
            help="Writes are durable by default; this refuses on a serve with persist off",
        ),
    ] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
    writer: Writer = None,
    key: Key = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
    revive: Revive = None,
) -> None:
    """Product GQL Commit (CREATE / MERGE / SET / DELETE). Does not mint NEW."""
    _ingest_cmd(
        "mutate",
        line,
        file,
        stdin,
        dry_run,
        allow_new_relation,
        agent,
        session,
        caller=caller,
        mission_id=mission_id,
        lease=lease,
        write_scope=write_scope,
        durable=durable,
        writer=writer,
        key=key,
        reason=reason,
        expect_rev=expect_rev,
        revive=revive,
    )


@app.command("add")
def add_cmd(
    line: Annotated[str | None, typer.Argument()] = None,
    file: Annotated[Path | None, typer.Option("--file")] = None,
    stdin: Annotated[bool, typer.Option("--stdin")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run")] = False,
    allow_new_relation: Annotated[bool, typer.Option("--allow-new-relation")] = False,
    agent: Annotated[str | None, typer.Option("--agent")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    mission_id: Annotated[
        str | None,
        typer.Option("--mission-id", help="Optional SessionBind mission id"),
    ] = None,
    lease: Annotated[
        str | None,
        typer.Option("--lease", help="Optional SessionBind lease"),
    ] = None,
    write_scope: Annotated[
        str | None,
        typer.Option(
            "--write-scope",
            help="WorkerWriteScope: anchors=a,b;ids=x;labels=TSK;relations=about",
        ),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
    writer: Writer = None,
    key: Key = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
    revive: Revive = None,
) -> None:
    """leftover create-only façade (not product Commit). Prefer mutate. Does not mint NEW."""
    _ingest_cmd(
        "add",
        line,
        file,
        stdin,
        dry_run,
        allow_new_relation,
        agent,
        session,
        caller=caller,
        mission_id=mission_id,
        lease=lease,
        write_scope=write_scope,
        writer=writer,
        key=key,
        reason=reason,
        expect_rev=expect_rev,
        revive=revive,
    )


@read_app.command("list")
def read_list(
    tag: Annotated[str | None, typer.Option("--tag")] = None,
    active_only: Annotated[bool, typer.Option("--active-only")] = False,
    where: Annotated[
        list[str] | None,
        typer.Option(
            "--where",
            help="field=value filter; repeat for AND; * and ? wildcards",
        ),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for the ACL check of --as-of"),
    ] = None,
    as_of: Annotated[
        int | None,
        typer.Option("--as-of", help="list the rows as they stood at this revision"),
    ] = None,
) -> None:
    """leftover list rows (product read is pin_map)."""
    try:
        filters = parse_wheres(where or [])
    except MemNetError as exc:
        _handle_error(exc)
    ss, lock = _load_session(session)
    with lock:
        src = ss
        if as_of is not None:
            _acl_check(ss, caller, "pin_map")  # MN-REQ-21.16: the session's ACL as it is now
            try:
                src = as_of_read.view_at(ss, as_of)
            except MemNetError as exc:
                _handle_error(exc)
        records = src.store.list_records(tag, active_only=active_only, where=filters or None)
        touch_read(len(records))
        for rec in records:
            emit_stdout(emit_record(rec, src.tag_map))


def _run_pin_map(
    *,
    cue: str | list[str] | None = None,
    anchor: str | list[str] | None = None,
    depth: int,
    max_rows: int,
    session: str | None,
    view: str | None = None,
    caller: str | None = None,
    kind: str | None = None,
    locator: list[str] | None = None,
    keyword: str | None = None,
    cursor: str | None = None,
    paged: bool = False,
    relation: list[str] | None = None,
    direction: str | None = None,
    to: list[str] | None = None,
    to_kind: str | None = None,
    to_locator: list[str] | None = None,
    to_keyword: str | None = None,
    cross_hops: int | None = None,
    cross_seed: str | None = None,
    as_of: int | None = None,
) -> None:
    # Here, not in a mode: path and cross-seed reads never reach compose().
    try:
        check_max_rows(max_rows)
    except MemNetError as exc:
        _handle_error(exc)
        return
    if cross_hops is not None or cross_seed is not None:
        try:
            if cross_hops is not None:
                from memnet.cross_session import check_hops

                check_hops(cross_hops)
            if cursor is not None or paged:
                raise MemNetError("bad_cursor", "a cross-session read is not paged")
            if to or to_kind or to_locator or to_keyword:
                raise MemNetError("cross_session_mode", "a path read does not cross sessions")
            if cross_seed is not None and (cue or anchor or kind or locator or keyword):
                raise MemNetError("cross_session_mode", "--cross-seed takes no other cue")
        except MemNetError as exc:
            _handle_error(exc)
            return
    if cross_seed is not None:
        _run_cross_seed(
            seed=cross_seed,
            hops=cross_hops or 0,
            depth=depth,
            max_rows=max_rows,
            relation=relation,
            direction=direction,
            session=session,
            caller=caller,
            as_of=as_of,
        )
        return
    ids: list[str] = []
    for src in (cue, anchor):
        if isinstance(src, list):
            for a in src:
                if a and a not in ids:
                    ids.append(a)
        elif src:
            if src not in ids:
                ids.append(src)
    anchors: list[str] | None
    primary: str | None
    if len(ids) > 1:
        anchors = ids
        primary = None
    elif len(ids) == 1:
        anchors = None
        primary = ids[0]
    else:
        anchors = None
        primary = None
    locators: list[tuple[str, str]] = []
    try:
        locators = parse_find_locators(locator)
    except MemNetError as exc:
        _handle_error(exc)
        return
    paging_on = paged or cursor is not None
    if to or to_kind or to_locator or to_keyword:
        _run_pin_map_path(
            cues=ids,
            kind=kind,
            locators=locators,
            keyword=keyword,
            to=to,
            to_kind=to_kind,
            to_locator=to_locator,
            to_keyword=to_keyword,
            depth=depth,
            relation=relation,
            direction=direction,
            session=session,
            caller=caller,
            cursor=cursor,
            paging_on=paging_on,
            as_of=as_of,
        )
        return
    # The cue alone binds a cursor: depth, max_rows and view may change between pages.
    fp = paging.fingerprint(
        "pin_map",
        kind=(kind or "").upper(),
        locators=locators,
        keyword=keyword or "",
        cues=ids,
    )
    # A neighbourhood page (#438) is bound to the cue and to everything that
    # shapes the walk: depth, view and the walk filters.
    walk_fp = paging.fingerprint(
        "pin_map_walk",
        kind=(kind or "").upper(),
        locators=locators,
        keyword=keyword or "",
        cues=ids,
        depth=depth,
        view=view or "",
        relations=sorted(relation or []),
        dir=direction or "both",
    )
    ss, lock = _load_session(session)
    with lock:
        try:
            src, rev = as_of_read.reader(ss, as_of=as_of, cursor=cursor, paged=paging_on)
            composer = PinMapComposer(src)
            offset = 0
            walk_offset: int | None = 0 if paging_on else None
            if cursor is not None:
                if paging.cursor_kind(ss.session_id, cursor) == "pin_map_walk":
                    walk_offset = paging.decode_cursor(
                        ss.session_id, cursor, "pin_map_walk", walk_fp, src.store, rev=rev
                    )
                else:
                    offset = paging.decode_cursor(
                        ss.session_id, cursor, "pin_map", fp, src.store, rev=rev
                    )
            _rows, text = composer.compose(
                anchor=primary,
                anchors=anchors,
                kind=kind,
                locators=locators,
                keyword=keyword,
                offset=offset,
                depth=depth,
                max_rows=max_rows,
                active_only=True,
                require_anchor=False,
                view=view,
                caller=caller or os.environ.get("MEMNET_CALLER"),
                agent=os.environ.get("MEMNET_AGENT"),
                relations=relation,
                direction=direction,
                walk_offset=walk_offset,
            )
        except MemNetError as exc:
            _handle_error(exc)
            return
        touch_read(len(_rows))
        if text:
            for line in text.splitlines():
                emit_stdout(line)
        if cross_hops is not None:
            from memnet import cross_session

            walk_rows = composer.walk_rows
            first_links = (
                cross_session.links_of(walk_rows, src.store) if walk_rows is not None else []
            )
            first_rows = cross_session.payload_rows(walk_rows or [])
        if paging_on:
            tok = "-"
            if composer.next_offset is not None:
                tok = paging.encode_cursor(
                    ss.session_id,
                    "pin_map",
                    fp,
                    src.store.change_count,
                    composer.next_offset,
                    rev=rev,
                )
            elif composer.next_walk_offset is not None:
                tok = paging.encode_cursor(
                    ss.session_id,
                    "pin_map_walk",
                    walk_fp,
                    src.store.change_count,
                    composer.next_walk_offset,
                    rev=rev,
                )
            emit_stdout(f"@STAT: pin_map_cursor|{tok}|-")
    if cross_hops is not None:
        # The first read's lock is released: a hop takes one session lock at a time.
        _emit_cross_walk(
            src,
            first_links,
            hops=cross_hops,
            first_rows=first_rows,
            depth=depth,
            max_rows=max_rows,
            relation=relation,
            direction=direction,
            caller=caller,
        )


def _cross_reader(ss, *, depth, relation, direction, caller):
    from memnet import cross_session
    from memnet.pin_map_composer import resolve_direction

    return cross_session.local_reader(
        ss,
        caps=_caps(),
        caller=caller or os.environ.get("MEMNET_CALLER"),
        agent=os.environ.get("MEMNET_AGENT"),
        depth=depth,
        relations=cross_session.relation_names(relation),
        direction=resolve_direction(direction),
    )


def _emit_cross_walk(
    ss,
    links,
    *,
    hops: int,
    first_rows: int,
    depth: int,
    max_rows: int,
    relation: list[str] | None,
    direction: str | None,
    caller: str | None,
) -> None:
    """Cross-session walk (#442) after the first read: sections, frontier, stat."""
    from memnet import cross_session

    try:
        reader = _cross_reader(
            ss, depth=depth, relation=relation, direction=direction, caller=caller
        )
        tail = cross_session.walk(
            links, hops=hops, max_rows=max_rows, rows_used=first_rows, reader=reader
        )
    except MemNetError as exc:
        _handle_error(exc)
        return
    stat = cross_session.parse_stat(tail.splitlines()[-1]) or {}
    touch_read(max(0, int(stat.get("rows", first_rows)) - first_rows))
    for line in tail.splitlines():
        emit_stdout(line)


def _run_cross_seed(
    *,
    seed: str,
    hops: int,
    depth: int,
    max_rows: int,
    relation: list[str] | None,
    direction: str | None,
    session: str | None,
    caller: str | None,
    as_of: int | None = None,
) -> None:
    """One hop read (#442): the neighbourhood of the node a cross-session link names.

    The gateway sends it to the target session's backend. Reply: ``@STAT:
    cross_seed|ok`` and the rows, or ``cross_seed|dangling`` /
    ``cross_seed|cue_conflict``; then the walk's frontier and stat.
    """
    from memnet import cross_session
    from memnet.pin_map_composer import resolve_direction

    try:
        kind, value = cross_session.parse_seed(seed)
        rels = cross_session.relation_names(relation)
        walk_dir = resolve_direction(direction)
    except MemNetError as exc:
        _handle_error(exc)
        return
    ss, lock = _load_session(session)
    _acl_check(ss, caller, "pin_map")
    if as_of is not None:
        with lock:
            try:
                ss, _rev = as_of_read.reader(ss, as_of=as_of)
            except MemNetError as exc:
                _handle_error(exc)
                return
    del lock  # read_seed takes the session lock itself
    link = cross_session.Link(kind, ss.session_id, value)
    try:
        hop = cross_session.read_seed(
            ss, link, max_rows=max_rows, depth=depth, relations=rels, direction=walk_dir
        )
    except MemNetError as exc:
        _handle_error(exc)
        return
    emit_stdout(f"{cross_session.SEED_STAT_PREFIX}{hop.status}")
    if hop.status != cross_session.OK:
        return
    touch_read(hop.rows)
    for line in hop.text.splitlines():
        emit_stdout(line)
    _emit_cross_walk(
        ss,
        hop.links,
        hops=hops,
        first_rows=hop.rows,
        depth=depth,
        max_rows=max_rows,
        relation=relation,
        direction=direction,
        caller=caller,
    )


def _run_pin_map_path(
    *,
    cues: list[str],
    kind: str | None,
    locators: list[tuple[str, str]],
    keyword: str | None,
    to: list[str] | None,
    to_kind: str | None,
    to_locator: list[str] | None,
    to_keyword: str | None,
    depth: int,
    relation: list[str] | None,
    direction: str | None,
    session: str | None,
    caller: str | None,
    cursor: str | None,
    paging_on: bool,
    as_of: int | None = None,
) -> None:
    """pin-map path mode (#439): the shortest path from the cue to the --to end."""
    if cursor is not None:
        _handle_error(MemNetError("bad_cursor", "a path read is not paged"))
        return
    try:
        to_locators = parse_find_locators(to_locator)
    except MemNetError as exc:
        _handle_error(exc)
        return
    ss, lock = _load_session(session)
    with lock:
        try:
            src, _rev = as_of_read.reader(ss, as_of=as_of)
            composer = PinMapComposer(src)
            rows, text = composer.compose_path(
                anchors=cues,
                kind=kind,
                locators=locators,
                keyword=keyword,
                to=to,
                to_kind=to_kind,
                to_locators=to_locators,
                to_keyword=to_keyword,
                depth=depth,
                relations=relation,
                direction=direction,
                caller=caller or os.environ.get("MEMNET_CALLER"),
                agent=os.environ.get("MEMNET_AGENT"),
            )
        except MemNetError as exc:
            _handle_error(exc)
            return
        touch_read(len(rows))
        for line in text.splitlines():
            emit_stdout(line)
        if paging_on:
            emit_stdout("@STAT: pin_map_cursor|-|-")


@query_app.command("pin-map")
def query_pin_map(
    cue: Annotated[
        list[str] | None,
        typer.Option("--cue", help="Product nickname cue; CueConflict if |Q|>1"),
    ] = None,
    anchor: Annotated[
        list[str] | None,
        typer.Option("--anchor", help="leftover alias for --cue (nickname, not store key)"),
    ] = None,
    kind: Annotated[str | None, typer.Option("--kind")] = None,
    locator: Annotated[
        list[str] | None,
        typer.Option("--locator", help="KEY=VAL field cue; repeatable"),
    ] = None,
    keyword: Annotated[str | None, typer.Option("--keyword")] = None,
    depth: Annotated[
        int,
        typer.Option("--depth", help="hops around the seed; 0 gives the seed node(s) only"),
    ] = DEFAULT_QUERY_DEPTH,
    max_rows: Annotated[
        int,
        typer.Option(
            "--max-rows",
            help="row cap, 1..500 (limit_out_of_range outside); also the CueConflict page size",
        ),
    ] = DEFAULT_QUERY_MAX_ROWS,
    cursor: Annotated[
        str | None,
        typer.Option("--cursor", help="pin_map_cursor of the previous page (same cue)"),
    ] = None,
    paged: Annotated[
        bool,
        typer.Option("--paged", help="end with @STAT: pin_map_cursor (opaque token, or -)"),
    ] = False,
    relation: Annotated[
        list[str] | None,
        typer.Option(
            "--relation",
            help="walk only edges of this type (repeatable); unknown_relation if none known",
        ),
    ] = None,
    direction: Annotated[
        str | None,
        typer.Option("--dir", help="walk direction: out | in | both (default both)"),
    ] = None,
    to: Annotated[
        list[str] | None,
        typer.Option("--to", help="path mode: nickname cue of the path's other end"),
    ] = None,
    to_kind: Annotated[
        str | None, typer.Option("--to-kind", help="path mode: kind of the other end")
    ] = None,
    to_locator: Annotated[
        list[str] | None,
        typer.Option("--to-locator", help="path mode: KEY=VAL cue of the other end"),
    ] = None,
    to_keyword: Annotated[
        str | None, typer.Option("--to-keyword", help="path mode: keyword of the other end")
    ] = None,
    cross_hops: Annotated[
        int | None,
        typer.Option(
            "--cross-hops",
            help="follow PROXY and session= locator links, up to N session hops (0-3)",
        ),
    ] = None,
    cross_seed: Annotated[
        str | None,
        typer.Option(
            "--cross-seed",
            help="hop read: proxy=<target> | qname=<v> | requirementId=<v> (the gateway's)",
        ),
    ] = None,
    view: Annotated[
        str | None,
        typer.Option(
            "--view",
            help="Pin-map grain: shell|interior (teach); flowchart|parts|statechart (soft).",
        ),
    ] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
    as_of: AsOf = None,
) -> None:
    """Live pin map from a cue (kind / locators / keyword / --cue).

    Goldfish caller (0.13): call only when the turn needs memory, with a real
    cue; do not call every turn. Drop prior map rows from the prompt; sparse Δ;
    env blobs stay in the harness. leftover --anchor is a leftover nickname
    alias, not TARGET law. An empty cue still gives the session outline (0.11
    Recall census of S) regardless of --view; ask for it once at job start, not
    per turn. view=shell is grain on a seed, not the outline. CueConflict when
    |Q|>1. Truncation when a hard cap clips the neighbourhood (caps stay hard).
    ``--depth 0`` gives the seed node(s) with no neighbourhood.

    Paging (opt-in): ``--paged`` or ``--cursor`` ends the reply with
    ``@STAT: pin_map_cursor|<token>|-``. A kind / locator / keyword cue that
    lists CueConflict pages it, ``--max-rows`` hits a page. A cue that reaches a
    neighbourhood (one node, or nickname cues) pages that neighbourhood,
    ``--max-rows`` rows a page (#438); a page
    clip is not a Truncation. The token is ``-`` on the last page and when the
    cue misses or is empty (outline); a ``--view`` with soft shell caps is not
    paged. Pass the token as ``--cursor`` with the same cue (``--max-rows`` may
    change; for a neighbourhood page, so may nothing else: a changed
    ``--depth``, ``--view``, ``--relation`` or ``--dir`` is
    ``cursor_mismatch``). A later write does not end the paging: the next page is
    read as of the cursor's revision, also after a restart or restore
    (MN-REQ-20.5). Errors: ``bad_cursor``, ``cursor_mismatch``,
    ``rev_unavailable``, and ``stale_cursor`` (a cursor without a revision, after
    a write). Without either flag the reply is unchanged.

    ``--as-of N`` reads the session as it stood at revision N (MN-REQ-20.3); the
    live session is not changed. Cross-session links are the ones held at N
    (MN-REQ-20.14).

    Filters (opt-in, MN-REQ-04.13): ``--relation T`` (repeatable) walks only
    edges of those types and returns only nodes reached through them; ``--dir
    out|in|both`` walks only outgoing (src is the node), incoming (dist is the
    node) or either. Both apply during the walk, before the fan-out and
    ``--max-rows`` caps, and do not change the seeds or the cue-list cursor.
    Refused: ``unknown_relation`` (a type with no edge that the session does
    not know), ``invalid_relation`` (bad name), ``invalid_direction``. Without
    either the reply is unchanged.

    Path mode (#439, MN-REQ-04.14): any ``--to`` / ``--to-kind`` /
    ``--to-locator`` / ``--to-keyword`` asks for one shortest path from the
    cue's node to that node, ``--depth`` hops at most (clipped to the depth
    ceiling), with the same filters. Each end must name exactly one node
    (``not_found``, ``cue_conflict``). Reply: ``## Path hops=N`` and the path's
    nodes then edges in path order, or ``## Path none within=D``; a search
    that ran out of budget adds ``searched=partial`` and Truncation
    ``reason=path_budget``. A path read is not paged.

    Cross-session walk (#442, MN-REQ-15.1): ``--cross-hops N`` (0 to 3)
    follows the cross-session links in the neighbourhood: PROXY nodes, and
    catalog locators (a ``session`` field with ``qname`` or
    ``requirementId``), up to N session hops, with the same ``--depth``,
    ``--relation`` and ``--dir``. Each followed link adds ``## CrossSession
    hop=H kind=K session=S target=T`` and its rows (no LAW rows); links not
    followed are ``@FRONTIER: kind|session|target|reason``; the reply ends
    ``@STAT: cross_session|followed=N|frontier=M|hops=H|rows=R`` and stays
    within ``--max-rows``. Reasons: hop_bound, no_target, not_reachable,
    dangling, cue_conflict, fanout, rows, bytes. Not paged, not with path
    mode. ``--cross-seed KIND=VALUE`` is the one-hop read the product
    gateway sends to a target session. Without either flag the reply is
    unchanged.
    """
    _run_pin_map(
        cue=cue,
        anchor=anchor,
        kind=kind,
        locator=locator,
        keyword=keyword,
        depth=depth,
        max_rows=max_rows,
        session=session,
        view=view,
        caller=caller,
        cursor=cursor,
        paged=paged,
        relation=relation,
        direction=direction,
        to=to,
        to_kind=to_kind,
        to_locator=to_locator,
        to_keyword=to_keyword,
        cross_hops=cross_hops,
        cross_seed=cross_seed,
        as_of=as_of,
    )


@query_app.command("walk")
def query_walk(
    anchor: Annotated[
        str | None,
        typer.Option("--anchor", help="leftover nickname (not product goldfish)"),
    ] = None,
    depth: Annotated[int, typer.Option("--depth")] = DEFAULT_QUERY_DEPTH,
    max_rows: Annotated[int, typer.Option("--max-rows")] = DEFAULT_QUERY_MAX_ROWS,
    session: Annotated[str | None, typer.Option("--session")] = None,
    as_of: AsOf = None,
) -> None:
    """leftover hop debug: ``@WALK: src -[relation]-> dst`` (not goldfish).

    Product read is cue then pin-map. leftover ``read list --tag T`` enumerates.
    """
    ss, lock = _load_session(session)
    with lock:
        try:
            walk = WalkQuery(as_of_read.reader(ss, as_of=as_of)[0])
            hops = walk.hops(anchor=anchor or "", depth=depth, max_rows=max_rows)
            touch_read(sum(1 for ln in hops if ln.startswith("@WALK:")))
            for line in hops:
                emit_stdout(line)
        except MemNetError as exc:
            _handle_error(exc)


def _read_tag_of(ss):
    """Label -> stored tag for the bounded read (schema tag, else the label upper-cased)."""

    def tag_of(label: str) -> str:
        tag_def = ss.tag_map.get(label)
        if tag_def is not None:
            return tag_def.tag
        tag = label.upper()
        if tag in ss.store._by_tag or tag == "PROXY":
            return tag
        known = ",".join(ss.tag_map.tag_names())
        raise MemNetError("unknown_tag", f"{label} not in schema known: {known}")

    return tag_of


@query_app.command("gql-read")
def query_gql_read(
    query: Annotated[
        str | None,
        typer.Option(
            "--query",
            help="MATCH ... [WHERE ...] RETURN ... [ORDER BY ...] LIMIT n (one statement)",
        ),
    ] = None,
    cursor: Annotated[
        str | None,
        typer.Option("--cursor", help="read_cursor of the previous page (same statement)"),
    ] = None,
    paged: Annotated[
        bool,
        typer.Option("--paged", help="read_cursor holds a token while rows remain"),
    ] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    as_of: AsOf = None,
) -> None:
    """Bounded GQL read (issue #341): chosen properties, count, ORDER BY, LIMIT.

    ``MATCH <pattern> [WHERE <pred>] RETURN [DISTINCT] <items> [ORDER BY <keys>]
    LIMIT n``. Patterns: up to 5 node patterns and 4 typed one-hop relationships
    (``->``, ``<-``, ``-``), comma-separated chains joined by shared variables.
    WHERE takes the mutate WHERE rules plus a property on the right (``a.x <
    b.y``). Items: ``v.key [AS a]``, ``count(*)``, ``count(v)``, ``count(v.key)``,
    ``count(DISTINCT v.key)``; with a count the other items group. ORDER BY a
    column or (no count) a ``v.key``, never ``id``. LIMIT 1..500 is required.

    Reply: ``@READ: columns=[...]|limit=n``, one ``@ROW: <n>|<json object>`` per
    row (a missing property is null), then ``read_rows``, ``read_truncated``
    (none|limit|bytes) and ``read_cursor`` stats. Over 20,000 candidate reads is
    refused ``read_budget`` (never a partial count or order). Not the goldfish
    read: pin_map stays the memory read; this is a lookup.

    Paging: ``--paged`` or ``--cursor`` makes ``read_cursor`` an opaque token
    while rows remain (else ``-``); pass it as ``--cursor`` with the same
    statement (LIMIT may change). Later writes do not end it: the next page is read
    as of the cursor's revision (MN-REQ-20.5). ``--as-of N`` reads revision N
    (MN-REQ-20.3).
    """
    from memnet import gql_read as gr

    if not query or not query.strip():
        _handle_error(MemNetError("parse_error", "query gql-read requires --query"))
    assert query is not None
    ss, lock = _load_session(session)
    _acl_check(ss, caller, "pin_map")
    with lock:
        try:
            src, rev = as_of_read.reader(ss, as_of=as_of, cursor=cursor, paged=paged)
            result = gr.bounded_read(
                src.store,
                query,
                tag_of=_read_tag_of(src),
                cursor=cursor,
                paged=paged or cursor is not None,
                session_id=ss.session_id,
                rev=rev,
            )
        except MemNetError as exc:
            _handle_error(exc)
            return
        lines = gr.emit_read(result)
        touch_read(sum(1 for line in lines if line.startswith("@ROW: ")))
        for line in lines:
            emit_stdout(line)


def _require_history() -> None:
    """MN-REQ-21.4 / 21.11: history is read from the op log, which persist keeps."""
    if active_worker() is None:
        _handle_error(MemNetError("rev_unavailable", "persist_off", exit_code=2))


def _record_history(
    record: str, owner: str | None, caller: str | None, session: str | None
) -> list[dict]:
    """The history of a record, checked against the ACL its head state carries."""
    _require_history()
    try:
        if session is not None:
            raise MemNetError("invalid_field", "record|or_session")
        record_store.validate_id(record)
        with record_store.record_lock(record):
            if record_store.require(record, owner) is None:
                raise MemNetError("record_not_found", "unknown record")
            view = record_store.head_entry(record_store.head_log(record), _caps())
            record_store.check_access(view.acl, caller, ("pin_map",))
            return history_at(record_store.record_dir(record), _caps())
    except MemNetError as exc:
        _handle_error(exc)
        raise AssertionError("unreachable") from exc


@query_app.command("history")
def query_history(
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    from_rev: Annotated[int, typer.Option("--from-rev", help="first revision listed")] = 0,
    to_rev: Annotated[
        int | None, typer.Option("--to-rev", help="last revision listed (default: newest)")
    ] = None,
    writer: Annotated[str | None, typer.Option("--writer", help="only this writer")] = None,
    agent: Annotated[str | None, typer.Option("--agent", help="only this agent label")] = None,
    kind: Annotated[str | None, typer.Option("--kind", help="only this write kind")] = None,
    item: Annotated[
        str | None,
        typer.Option("--item", help="only writes that changed this item (n:<id> or e:<id>)"),
    ] = None,
    limit: Annotated[int, typer.Option("--limit", help="entries per page")] = 200,
    offset: Annotated[int, typer.Option("--offset", help="matching entries to skip")] = 0,
    record: RecordId = None,
    record_owner: RecordOwner = None,
) -> None:
    """Who changed what, oldest first (MN-REQ-21.4). Revision 0 is the base state.

    ``--record`` reads a record with or without an attached session.
    Reply: ``@STAT: history|from|N|to|M|head|H|more|0/1`` and one ``@OP: <json>``
    per matching revision. Filters apply before ``--offset`` and ``--limit``.
    """
    if record is not None:
        entries = _record_history(record, record_owner, caller, session)
    else:
        ss, lock = _load_session(session)
        with lock:
            _acl_check(ss, caller, "pin_map")
            _require_history()
            try:
                entries = history(ss.session_id, ss.caps)
            except MemNetError as exc:
                _handle_error(exc)
                return
    head = entries[-1]["rev"]
    last = head if to_rev is None else to_rev
    for rev in (from_rev, last):
        if not 0 <= rev <= head:
            _handle_error(MemNetError("rev_unavailable", str(rev), exit_code=2))
    if last < from_rev or limit < 1 or offset < 0:
        _handle_error(MemNetError("invalid_field", "from_rev<=to_rev, limit>=1, offset>=0"))
    matching = [
        entry
        for entry in entries
        if from_rev <= entry["rev"] <= last
        and (writer is None or entry.get("writer") == writer)
        and (agent is None or entry.get("agent") == agent)
        and (kind is None or entry["kind"] == kind)
        and (item is None or any(item in ids for ids in entry.get("changed", {}).values()))
    ]
    page = matching[offset : offset + limit]
    more = int(offset + limit < len(matching))
    touch_read(len(page))
    emit_stdout(f"@STAT: history|from|{from_rev}|to|{last}|head|{head}|more|{more}")
    for entry in page:
        emit_stdout("@OP: " + json.dumps(entry, ensure_ascii=False, separators=(",", ":")))


@query_app.command("changes")
def query_changes(
    from_rev: Annotated[int, typer.Option("--from-rev", help="the older revision")],
    to_rev: Annotated[
        int | None, typer.Option("--to-rev", help="the newer revision (default: newest)")
    ] = None,
    limit: Annotated[int, typer.Option("--limit", help="items per page")] = 200,
    offset: Annotated[int, typer.Option("--offset", help="items to skip")] = 0,
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
) -> None:
    """Net difference between two revisions (MN-REQ-21.11).

    Reply: ``@STAT: changes|from|A|to|B|added|x|changed|y|removed|z|more|0/1``
    (totals of the whole difference) and one ``@CHANGE: <json>`` per item in key
    order; a removed item carries no ``fields``.
    """
    ss, lock = _load_session(session)
    with lock:
        _acl_check(ss, caller, "pin_map")
        _require_history()
        try:
            last = to_rev if to_rev is not None else head_rev(ss.session_id)
            old = text_at(ss.session_id, from_rev).split("\n")
            new = text_at(ss.session_id, last).split("\n")
            if from_rev > last:
                raise MemNetError("invalid_field", "from_rev<=to_rev")
            if limit < 1 or offset < 0:
                raise MemNetError("invalid_field", "limit>=1, offset>=0")
            diff = diff_states(old, new, ss.caps)
        except MemNetError as exc:
            _handle_error(exc)
            return
    groups = (("added", diff.added), ("changed", diff.changed), ("removed", diff.removed))
    items = [(key, op, item) for op, found in groups for key, item in found.items()]
    items.sort(key=lambda row: row[0])
    page = items[offset : offset + limit]
    more = int(offset + limit < len(items))
    touch_read(len(page))
    emit_stdout(
        f"@STAT: changes|from|{from_rev}|to|{last}|added|{len(diff.added)}"
        f"|changed|{len(diff.changed)}|removed|{len(diff.removed)}|more|{more}"
    )
    for key, op, item in page:
        body = {"op": op, "tag": item.tag, "id": key}
        if op != "removed":
            body["fields"] = item.fields
        emit_stdout("@CHANGE: " + json.dumps(body, ensure_ascii=False, separators=(",", ":")))


@query_app.command("follow")
def query_follow(
    proxy_id: Annotated[
        str | None,
        typer.Option("--id", help="PROXY node nickname or handle in this session"),
    ] = None,
    resolved_id: Annotated[
        str | None,
        typer.Option(
            "--resolved-id",
            help="node id in this session (a gateway's second hop; no PROXY needed)",
        ),
    ] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """Follow a PROXY node one hop. pin-map and walks never follow it (unless
    pin-map asks with ``--cross-hops``).

    Reply: ``@STAT: follow|ok`` and the target node; ``@STAT:
    follow|dangling|reason=target_missing`` when the target session is here
    but the node is not; ``@STAT: follow|not_reachable|...`` and ``@FOLLOW:
    <target_session>|<target>|<target_backend>`` when the target session is
    not in this process (not a confirmed delete). A target that is itself a
    PROXY is returned, not followed. ACL: pin_map on this session and on the
    target session. Refused not_found, not_proxy, acl_*.
    """
    from memnet import proxy

    if bool(proxy_id) == bool(resolved_id):
        _handle_error(MemNetError("no_anchor", "query follow requires one of --id, --resolved-id"))
    ss, lock = _load_session(session)
    del lock  # proxy.follow / read_node take the session locks one at a time
    try:
        if resolved_id:
            result = proxy.read_node(ss, resolved_id, caller=caller)
        else:
            assert proxy_id is not None
            result = proxy.follow(ss, proxy_id, caller=caller, caps=_caps())
    except MemNetError as exc:
        _handle_error(exc)
        return
    touch_read(1 if result.node is not None else 0)
    for line in result.lines():
        emit_stdout(line)


@housekeep_app.command("stats")
def housekeep_stats(
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
) -> None:
    from memnet.proxy import dangling_proxy_rows

    ss, lock = _load_session(session)
    caps = _caps()
    with lock:
        s = stats(ss)
        modified = ss.meta.modified_at or "-"
    # Read other sessions with this lock released (never two session locks at once).
    try:
        n_proxies = len(dangling_proxy_rows(ss, caller=caller))
    except MemNetError as exc:
        _handle_error(exc)
        return
    emit_stat("rows", s["rows"], str(caps.max_rows))
    emit_stat("edges", s["edges"], "-")
    emit_stat("relations", s["relations"], str(caps.max_relations))
    emit_stat("orphans", s["orphans"], "-")
    emit_stat("dangling", s["dangling"], "-")
    emit_stat("dangling_proxies", n_proxies, "-")
    emit_stat("recyclable", s["recyclable"], "-")
    emit_stdout(f"@STAT: modified|{modified}|-")


@housekeep_app.command("dangling")
def housekeep_dangling(
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
) -> None:
    """Dangling edges, then PROXY nodes whose target is missing or not reachable.

    Each PROXY row is followed by ``@STAT: dangling_proxy|reason=target_missing``
    or ``reason=not_reachable``. Lists only: prune never deletes a PROXY.
    An ACL-protected target is ``not_reachable`` (never confirms existence).
    """
    from memnet.proxy import dangling_proxy_rows

    ss, lock = _load_session(session)
    with lock:
        for rec in dangling_rows(ss):
            emit_stdout(emit_record(rec, ss.tag_map))
    # Other sessions are read with this lock released (never two session locks at once).
    try:
        proxies = dangling_proxy_rows(ss, caller=caller)
    except MemNetError as exc:
        _handle_error(exc)
        return
    for rec, reason in proxies:
        emit_stdout(emit_record(rec, ss.tag_map))
        emit_stdout(f"@STAT: dangling_proxy|reason={reason}")


prune_app = typer.Typer(help="Prune dangling edges")
housekeep_app.add_typer(prune_app, name="prune")


@prune_app.callback(invoke_without_command=True)
def prune_help(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        raise typer.Exit(1)


@prune_app.command("dangling")
def prune_dangling(
    apply: Annotated[bool, typer.Option("--apply")] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
    writer: Writer = None,
    key: Key = None,
    agent: AgentLabel = None,
    reason: Reason = None,
    expect_rev: ExpectRev = None,
) -> None:
    """Dangling edges only: a dangling PROXY is listed by housekeep dangling, never deleted."""
    meta = _meta("prune", writer=writer, key=key, agent=agent, reason=reason)
    ss, lock = _load_session(session, exclusive=apply)
    ack = WriteAck(meta) if apply else None
    with lock:
        _expect_rev(ss, expect_rev)
        try:
            rows = [r for r in dangling_rows(ss) if r.tag != "PROXY"]
            if ack is not None:
                _writable(ss)
                _begin_write(ack, ss)
            deleted = prune_rows(ss, rows) if apply else []
            if deleted and ss.decl.stable_ids:  # MN-REQ-21.12: a pruned id is reserved
                names = record_decl.names_of(ss.store, deleted)
                for rec in deleted:
                    gone = rec.fields.get("id")
                    if gone and not ss.store.match_nickname(gone):
                        ss.decl.retired[gone] = record_decl.signature(rec.tag, rec.fields, names)
            for rec in rows:
                emit_stdout(emit_record(rec, ss.tag_map))
            if ack is None:
                emit_stderr(f"would-delete {len(rows)} rows (dangling)")
                return
            ss.mark_written()
            if deleted:
                ack.record(ss)
        except MemNetError as exc:
            _handle_error(exc)
    _confirm_write(ack, ss)
    for rec in deleted:
        emit_del(rec.id, rec.tag)
    emit_stderr(f"deleted {len(deleted)} rows")


def main() -> None:
    """Same as the ``memnet`` console script (``memnet.serve_client:main``)."""
    from memnet.serve_client import main as client_main

    client_main()


if __name__ == "__main__":
    main()
