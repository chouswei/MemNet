"""MemNet command-line interface."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Annotated

import typer

from memnet import __version__, paging
from memnet.config import (
    DEFAULT_INGEST_MAX_EDGES,
    DEFAULT_INGEST_MAX_NODES,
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
from memnet.housekeep import (
    dangling_rows,
    orphan_rows,
    prune_rows,
    prune_stale,
    recyclable_rows,
    stale_rows,
    stats,
)
from memnet.mutate_gate import MutateGate
from memnet.output import (
    emit_err,
    emit_record,
    emit_session,
    emit_stdout,
    emit_wrn,
    reset_warn_budget,
)
from memnet.pin_map_composer import (
    PinMapComposer,
    bounded_match_find,
    parse_find_locators,
)
from memnet.registry import get_entry
from memnet.sanitiser import sanitise_batch
from memnet.serve import run_serve
from memnet.session import (
    ExpireOutcome,
    _expire_drop_if_overdue,
    _session_is_expired,
    close_session,
    count_sessions,
    expire_hold_count,
    expire_snap_path,
    get_session,
    get_session_for_close,
    get_session_for_save,
    list_sessions,
    open_session,
    pin_expire_snap,
    purge_expired,
    resolve_expire_load_path,
    resolve_session_id,
    session_bytes_used,
    set_session_limits,
)
from memnet.snapshot import effective_session_bytes, load_snapshot, write_snapshot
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
read_app = typer.Typer(help="leftover row enumeration (product read is find then pin_map)")
query_app = typer.Typer(
    help=(
        "Product: pin-map / find; lookups: typed-walk / gql-read. "
        "leftover debug: neighbors|path|context|walk"
    )
)
housekeep_app = typer.Typer(help="Inspect and prune stale graph")
relations_app = typer.Typer(help="EDG relation vocabulary")
examples_app = typer.Typer(help="Bundled examples")
ingest_app = typer.Typer(help="Path-B pin-map ingest (external artefact → pins)")
export_app = typer.Typer(
    help="Pin-map export (shaped GQL write-out; ingest is not export)",
)
snap_app = typer.Typer(help="Catalog Snap / model Snap (session strata)")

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
app.add_typer(ingest_app, name="ingest")
app.add_typer(export_app, name="export")
app.add_typer(snap_app, name="snap")


def _caps() -> Caps:
    return Caps()


def _handle_error(exc: MemNetError) -> None:
    emit_err(exc)
    raise typer.Exit(exc.exit_code) from exc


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
    llm_id: str | None = None,
    rid: str | None = None,
):
    """Apply one batch through the gate. On a refusal: ``@ERR``, summary, ``typer.Exit``."""
    agent = agent or os.environ.get("MEMNET_AGENT")
    caller = caller or os.environ.get("MEMNET_CALLER")
    mission_id = mission_id or os.environ.get("MEMNET_MISSION_ID")
    lease = lease or os.environ.get("MEMNET_LEASE")
    llm_id = llm_id or os.environ.get("MEMNET_LLM_ID")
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
            llm_id=llm_id,
            rid=rid,
        )
    except MemNetError as exc:
        emit_err(exc)
        emit_stderr_summary(0, 1)
        raise typer.Exit(exc.exit_code) from exc
    return result


def _emit_ingest_result(result, *, dry_run: bool, durable_error: MemNetError | None = None) -> None:
    """Warnings, ack lines and id hints of an applied batch, then the summary.

    ``durable_error`` (``mutate --durable``): the batch is applied in RAM but its
    save could not be confirmed, so the ack lines are followed by the error, the
    summary counts no line as ok, and the command exits with the error's code.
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
) -> None:
    purge_expired(_caps())
    try:
        if map_file:
            ss = open_session(map_file=map_file, ttl_minutes=ttl, caps=_caps(), product=product)
        elif map_line:
            ss = open_session(map_lines=map_line, ttl_minutes=ttl, caps=_caps(), product=product)
        else:
            raise MemNetError("no_map", "provide --map-file or --map")
        emit_session(ss.session_id, ss.meta.expires_at, str(ss.meta.ttl_minutes))
        emit_stderr(f"MEMNET_SESSION={ss.session_id}")
    except MemNetError as exc:
        _handle_error(exc)


@session_app.command("resume")
def session_resume(session_id: Annotated[str, typer.Argument(callback=_nonblank_id)]) -> None:
    purge_expired(_caps())
    try:
        ss = get_session(session_id, _caps())
        emit_session(ss.session_id, ss.meta.expires_at, str(ss.meta.ttl_minutes))
        emit_stderr(f"MEMNET_SESSION={ss.session_id}")
    except MemNetError as exc:
        _handle_error(exc)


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
) -> None:
    """Copy a live session in memory under a new id (same graph, fresh TTL). No file."""
    from memnet.snapshot import copy_session

    try:
        ss = copy_session(
            source,
            caps=_caps(),
            caller=caller or os.environ.get("MEMNET_CALLER"),
            agent=os.environ.get("MEMNET_AGENT"),
        )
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
) -> None:
    """Load a snapshot. ``--file`` or expire-dir load by ``--session`` (known sid)."""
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
    try:
        if file is not None:
            ss = load_snapshot(file, caps=caps, ttl_minutes=ttl, keep_id=keep_id)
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
                from_snapshot = True
        emit_session(ss.session_id, ss.meta.expires_at, str(ss.meta.ttl_minutes))
        emit_stderr(f"MEMNET_SESSION={ss.session_id}")
        emit_stat("loaded", ss.store.row_count_non_law(), str(file) if file is not None else "-")
        if from_snapshot:
            _emit_loaded_acl(ss.session_id)
    except MemNetError as exc:
        _handle_error(exc)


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
        close_session(session_id, _caps())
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
) -> None:
    """Change a live session's TTL and caps, all or nothing (MN-REQ-05.6).

    A cap below current usage refuses limit_below_usage and nothing changes:
    rows are never dropped. The TTL restarts at this call.
    """
    ss, lock = _load_session(session, exclusive=True)
    with lock:
        _acl_check(ss, caller, "mutate")
        try:
            set_session_limits(
                ss, ttl=ttl, max_rows=max_rows, max_bytes=max_bytes, raise_rows=raise_rows
            )
        except MemNetError as exc:
            _handle_error(exc)
        _emit_session_limits(ss)


@session_app.command("acl-enable")
def session_acl_enable(
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """Enable CapsPolicy ACL on a session (who / pin_map-vs-mutate / scope / bind)."""
    ss, lock = _load_session(session, exclusive=True)
    with lock:
        ss.enable_acl()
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
) -> None:
    """Grant a CallerId with pin_map and/or mutate permission (+ optional scope)."""
    ss, lock = _load_session(session, exclusive=True)
    with lock:
        try:
            ss.grant_caller(
                caller,
                can_pin_map=pin_map,
                can_mutate=mutate,
                write_scope=write_scope,
            )
        except MemNetError as exc:
            _handle_error(exc)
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
) -> None:
    """Set optional SessionBind (missionId+lease). Mutate must match when set.

    In-process trusted path (MEMNET_SERVE_INTERNAL / MEMNET_TEST_INLINE) MAY
    skip bind match; InvestorApi / TCP shared paths require who + bind.
    """
    ss, lock = _load_session(session, exclusive=True)
    with lock:
        try:
            ss.set_bind(mission_id, lease)
        except MemNetError as exc:
            _handle_error(exc)
        emit_stdout("@ACL: bind|set")


@app.command("reserve")
def reserve_cmd(
    anchor: Annotated[str, typer.Option("--anchor")],
    llm_id: Annotated[str, typer.Option("--llm-id")],
    depth: Annotated[int, typer.Option("--depth")] = DEFAULT_QUERY_DEPTH,
    ttl: Annotated[int, typer.Option("--ttl", help="Lease TTL seconds")] = 120,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """Reserve pin-map ego neighbourhood for llm_id (MN-REQ-12.13)."""
    from memnet.neighbourhood_reserve import reserve as do_reserve
    from memnet.session import utc_now

    ss, lock = _load_session(session, exclusive=True)
    with lock:
        try:
            lease = do_reserve(
                ss.reserves,
                ss.store,
                anchor=anchor,
                llm_id=llm_id,
                depth=depth,
                ttl_s=ttl,
                now=utc_now(),
            )
        except MemNetError as exc:
            _handle_error(exc)
        emit_stdout(lease.present_line(utc_now()))
        emit_stdout(f"@RSV: ok|{lease.rid}|held={len(lease.ids)}|until={lease.until.isoformat()}")


@app.command("extend")
def extend_cmd(
    llm_id: Annotated[str, typer.Option("--llm-id")],
    rid: Annotated[str | None, typer.Option("--rid")] = None,
    anchor: Annotated[str | None, typer.Option("--anchor")] = None,
    ttl: Annotated[int, typer.Option("--ttl", help="Lease TTL seconds")] = 120,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """Extend an existing neighbourhood reserve TTL."""
    from memnet.neighbourhood_reserve import extend as do_extend
    from memnet.session import utc_now

    if not rid and not anchor:
        _handle_error(MemNetError("bad_request", "provide --rid or --anchor"))
    ss, lock = _load_session(session, exclusive=True)
    with lock:
        try:
            lease = do_extend(
                ss.reserves,
                rid=rid,
                anchor=anchor,
                llm_id=llm_id,
                ttl_s=ttl,
                now=utc_now(),
            )
        except MemNetError as exc:
            _handle_error(exc)
        emit_stdout(lease.present_line(utc_now()))


@app.command("release")
def release_cmd(
    llm_id: Annotated[str, typer.Option("--llm-id")],
    rid: Annotated[str | None, typer.Option("--rid")] = None,
    anchor: Annotated[str | None, typer.Option("--anchor")] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """Release a neighbourhood reserve (holder llm_id must match)."""
    from memnet.neighbourhood_reserve import release as do_release
    from memnet.session import utc_now

    if not rid and not anchor:
        _handle_error(MemNetError("bad_request", "provide --rid or --anchor"))
    ss, lock = _load_session(session, exclusive=True)
    with lock:
        try:
            cleared = do_release(
                ss.reserves,
                rid=rid,
                anchor=anchor,
                llm_id=llm_id,
                now=utc_now(),
            )
        except MemNetError as exc:
            _handle_error(exc)
        emit_stdout(f"@RSV: released|{cleared}")


@ingest_app.command("sysml")
def ingest_sysml_cmd(
    path: Annotated[str, typer.Option("--path", help="SysML file or directory")],
    session: Annotated[str | None, typer.Option("--session")] = None,
    max_nodes: Annotated[int, typer.Option("--max-nodes")] = DEFAULT_INGEST_MAX_NODES,
    max_edges: Annotated[int, typer.Option("--max-edges")] = DEFAULT_INGEST_MAX_EDGES,
    max_files: Annotated[int, typer.Option("--max-files")] = 64,
    root: Annotated[str | None, typer.Option("--root", help="Locator path= root")] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Project GQL only; do not commit")
    ] = False,
) -> None:
    """Path-B SysML ingest — deterministic PKG/PRT/REQ pins (MN-REQ-11.16 / #31)."""
    from memnet.pin_map_ingest import ingest_sysml

    ss, lock = _load_session(session, exclusive=not dry_run)
    with lock:
        try:
            result = ingest_sysml(
                ss,
                path,
                max_nodes=max_nodes,
                max_edges=max_edges,
                max_files=max_files,
                root=root,
                dry_run=dry_run,
            )
        except MemNetError as exc:
            _handle_error(exc)
        emit_stdout(
            f"@INGEST: sysml|nodes={result.node_count}|edges={result.edge_count}"
            f"|committed={int(result.committed)}"
        )
        if result.anchors:
            emit_stdout("@ANCHORS: " + ",".join(result.anchors))
        if dry_run:
            for line in result.gql_lines:
                emit_stdout(line)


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


@ingest_app.command("codebase")
def ingest_codebase_cmd(
    path: Annotated[str, typer.Option("--path", help="Source file or directory")],
    session: Annotated[str | None, typer.Option("--session")] = None,
    max_nodes: Annotated[int, typer.Option("--max-nodes")] = DEFAULT_INGEST_MAX_NODES,
    max_edges: Annotated[int, typer.Option("--max-edges")] = DEFAULT_INGEST_MAX_EDGES,
    max_files: Annotated[int, typer.Option("--max-files")] = 64,
    root: Annotated[str | None, typer.Option("--root", help="Locator path= root")] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Project GQL only; do not commit")
    ] = False,
) -> None:
    """Path-B codebase ingest — MOD/SYM pins (MN-REQ-11.6–11.8 / #64)."""
    from memnet.pin_map_ingest import ingest_codebase

    ss, lock = _load_session(session, exclusive=not dry_run)
    with lock:
        try:
            result = ingest_codebase(
                ss,
                path,
                max_nodes=max_nodes,
                max_edges=max_edges,
                max_files=max_files,
                root=root,
                dry_run=dry_run,
            )
        except MemNetError as exc:
            _handle_error(exc)
        emit_stdout(
            f"@INGEST: codebase|nodes={result.node_count}|edges={result.edge_count}"
            f"|committed={int(result.committed)}"
        )
        if result.anchors:
            emit_stdout("@ANCHORS: " + ",".join(result.anchors))
        if dry_run:
            for line in result.gql_lines:
                emit_stdout(line)


@ingest_app.command("pcba")
def ingest_pcba_cmd(
    path: Annotated[str, typer.Option("--path", help="Atopile .ato file or directory")],
    session: Annotated[str | None, typer.Option("--session")] = None,
    max_nodes: Annotated[int, typer.Option("--max-nodes")] = DEFAULT_INGEST_MAX_NODES,
    max_edges: Annotated[int, typer.Option("--max-edges")] = DEFAULT_INGEST_MAX_EDGES,
    max_files: Annotated[int, typer.Option("--max-files")] = 64,
    root: Annotated[str | None, typer.Option("--root", help="Locator path= root")] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Project GQL only; do not commit")
    ] = False,
) -> None:
    """Path-B PCBA .ato ingest — CMP/NET/PIN pins (MN-REQ-11.9, 11.14–11.15 / #64)."""
    from memnet.pin_map_ingest import ingest_pcba

    ss, lock = _load_session(session, exclusive=not dry_run)
    with lock:
        try:
            result = ingest_pcba(
                ss,
                path,
                max_nodes=max_nodes,
                max_edges=max_edges,
                max_files=max_files,
                root=root,
                dry_run=dry_run,
            )
        except MemNetError as exc:
            _handle_error(exc)
        emit_stdout(
            f"@INGEST: pcba|nodes={result.node_count}|edges={result.edge_count}"
            f"|committed={int(result.committed)}"
        )
        if result.anchors:
            emit_stdout("@ANCHORS: " + ",".join(result.anchors))
        if dry_run:
            for line in result.gql_lines:
                emit_stdout(line)


@ingest_app.command("skills")
def ingest_skills_cmd(
    path: Annotated[str, typer.Option("--path", help="SKILL.md / .mdc file or directory")],
    session: Annotated[str | None, typer.Option("--session")] = None,
    max_nodes: Annotated[int, typer.Option("--max-nodes")] = DEFAULT_INGEST_MAX_NODES,
    max_edges: Annotated[int, typer.Option("--max-edges")] = DEFAULT_INGEST_MAX_EDGES,
    max_files: Annotated[int, typer.Option("--max-files")] = 64,
    root: Annotated[str | None, typer.Option("--root", help="Locator path= root")] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Project GQL only; do not commit")
    ] = False,
) -> None:
    """Path-B skills/rules ingest — SKL/RUL pins (MN-REQ-11.10–11.12 / #64)."""
    from memnet.pin_map_ingest import ingest_skills

    ss, lock = _load_session(session, exclusive=not dry_run)
    with lock:
        try:
            result = ingest_skills(
                ss,
                path,
                max_nodes=max_nodes,
                max_edges=max_edges,
                max_files=max_files,
                root=root,
                dry_run=dry_run,
            )
        except MemNetError as exc:
            _handle_error(exc)
        emit_stdout(
            f"@INGEST: skills|nodes={result.node_count}|edges={result.edge_count}"
            f"|committed={int(result.committed)}"
        )
        if result.anchors:
            emit_stdout("@ANCHORS: " + ",".join(result.anchors))
        if dry_run:
            for line in result.gql_lines:
                emit_stdout(line)


@snap_app.command("model")
def snap_model_cmd(
    root: Annotated[str, typer.Option("--root", help="SysML load-tree file or directory")],
    map_file: Annotated[
        str | None,
        typer.Option("--map-file", help="Session map (default: schema.sysml.example.txt)"),
    ] = None,
    max_nodes: Annotated[int, typer.Option("--max-nodes")] = DEFAULT_INGEST_MAX_NODES,
    max_edges: Annotated[int, typer.Option("--max-edges")] = DEFAULT_INGEST_MAX_EDGES,
    max_files: Annotated[int, typer.Option("--max-files")] = 64,
    ttl: Annotated[int | None, typer.Option("--ttl")] = None,
) -> None:
    """Snap one SysML model into catalog + package interiors (0.15).

    List interiors as session= locators. Look = query pin-map --session.
    Join = import-slice (Path-B), never Absorb of a whole S. Not Layer.
    Grain is package / kind-band / nested package, never one session per
    leaf. Same root replaces. Caller gone rolls back.
    """
    from memnet.catalog_snap import snap_model

    try:
        result = snap_model(
            root,
            map_file=map_file,
            max_nodes=max_nodes,
            max_edges=max_edges,
            max_files=max_files,
            ttl_minutes=ttl,
            caps=_caps(),
        )
    except MemNetError as exc:
        _handle_error(exc)
        return
    emit_stdout(f"@SNAP: catalog|{result.catalog_session_id}|interiors={len(result.interiors)}")
    if result.cross_cuts:
        emit_wrn("cross_cut", f"satisfies {len(result.cross_cuts)}")
    if result.cross_cut_misses:
        emit_wrn("cross_cut_miss", f"satisfies {result.cross_cut_misses}")
    emit_session(result.catalog_session_id, "catalog")
    for row in result.interiors:
        emit_session(row.session_id, row.qname, row.grain, row.kind_band or "package")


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
    llm_id: str | None = None,
    rid: str | None = None,
    durable: bool = False,
) -> None:
    worker = None
    if durable and not dry_run:
        from memnet.persist import active_worker

        # Refused before anything is written: there is nowhere to make it durable.
        worker = active_worker()
        if worker is None:
            _handle_error(MemNetError("durable_unavailable", "persist_off", exit_code=2))
    # Not a touch here: the gate touches on a committed write (MN-REQ-05.5 lost lease).
    ss, lock = _load_session(session, exclusive=not dry_run, touch=False)
    caps = _caps()
    lines = _read_ingest_input(line, file, stdin, caps)
    with lock:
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
            llm_id=llm_id,
            rid=rid,
        )
    durable_error = None
    if worker is not None:
        # The session lock is released: any capture from here on holds this batch.
        try:
            worker.sync_session(ss.session_id, worker.current_seq())
        except MemNetError as exc:
            durable_error = exc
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
    llm_id: Annotated[
        str | None,
        typer.Option("--llm-id", help="Neighbourhood reserve holder (MN-REQ-12.13)"),
    ] = None,
    rid: Annotated[
        str | None,
        typer.Option("--rid", help="Reserve lease this commit relies on (lease_lost if gone)"),
    ] = None,
    durable: Annotated[
        bool,
        typer.Option(
            "--durable",
            help="Reply only once the write is on disk (needs MEMNET_PERSIST=full on the serve)",
        ),
    ] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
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
        llm_id=llm_id,
        rid=rid,
        durable=durable,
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
    llm_id: Annotated[
        str | None,
        typer.Option("--llm-id", help="Neighbourhood reserve holder (MN-REQ-12.13)"),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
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
        llm_id=llm_id,
    )


@app.command("update")
def update_cmd(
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
    llm_id: Annotated[
        str | None,
        typer.Option("--llm-id", help="Neighbourhood reserve holder (MN-REQ-12.13)"),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """leftover patch-only façade (not product Commit). Prefer mutate. Does not mint NEW."""
    _ingest_cmd(
        "update",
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
        llm_id=llm_id,
    )


@app.command("import-slice")
def import_slice_cmd(
    from_session: Annotated[
        str,
        typer.Option(
            "--from-session",
            help="Member/source session id (WorkingMemorySlice export)",
        ),
    ],
    anchor: Annotated[
        list[str],
        typer.Option(
            "--anchor",
            help="leftover nickname cue for bounded slice export; repeat for multiple",
        ),
    ],
    id_policy: Annotated[
        str,
        typer.Option(
            "--id-policy",
            help=(
                "leftover keep|reject|remint (not a product PK policy). "
                "Default keep = leftover MERGE-as-lookup, not MERGE-by-id as law"
            ),
        ),
    ] = "keep",
    depth: Annotated[int, typer.Option("--depth")] = DEFAULT_QUERY_DEPTH,
    max_rows: Annotated[int, typer.Option("--max-rows")] = DEFAULT_QUERY_MAX_ROWS,
    view: Annotated[str | None, typer.Option("--view")] = None,
    no_guard: Annotated[
        bool,
        typer.Option(
            "--no-guard",
            help=(
                "Skip optional ImportGuard soft policy (host hook and "
                "CheapLlmImportGuard / MEMNET_IMPORT_GUARD_API_KEY)"
            ),
        ),
    ] = False,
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
    session: Annotated[
        str | None,
        typer.Option("--session", help="Lead/mission session id (import target)"),
    ] = None,
) -> None:
    """Path B: import a bounded WorkingMemorySlice into the lead session.

    Prefer path A (shared session re-pin_map) when Multitask already shares
    one session. Chat / whole-store dumps are refused (MN-REQ-12.9 / 12.10).
    leftover ``--id-policy`` is not a product command (keep = pattern MERGE).

    Optional CheapLlmImportGuard (#63) installs when
    MEMNET_IMPORT_GUARD_API_KEY is set; ``--no-guard`` still skips.
    """
    from memnet.cheap_llm_import_guard import maybe_install_cheap_llm_import_guard
    from memnet.import_absorb import import_slice

    if not no_guard:
        maybe_install_cheap_llm_import_guard()

    try:
        lead_id = resolve_session_id(session)
        result = import_slice(
            lead_session_id=lead_id,
            source_session_id=from_session,
            anchors=list(anchor),
            id_policy=id_policy,
            depth=depth,
            max_rows=max_rows,
            view=view,
            enable_guard=not no_guard,
            agent=agent,
            caller=caller,
            mission_id=mission_id,
            lease=lease,
            write_scope=write_scope,
        )
    except MemNetError as exc:
        _handle_error(exc)
        return
    if result.guard_skipped:
        guard_token = "skip"
    elif result.decision is not None:
        guard_token = result.decision.outcome
    else:
        guard_token = "n/a"
    emit_stdout(
        f"@IMPORT: ok|{len(result.imported_ids)}|guard={guard_token}|remint={len(result.reminted)}"
    )
    for old, new in sorted(result.reminted.items()):
        emit_stdout(f"@ID: {old}->{new}")
    lead_ss = get_session(lead_id)
    for rid in result.imported_ids:
        rec = lead_ss.store._by_hid.get(rid)
        nick = rec.id if rec is not None else ""
        if nick:
            emit_stdout(f"@IMPORTED: {nick}")


@app.command("delete")
def delete_cmd(
    record_id: Annotated[str, typer.Option("--id")],
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    ss, lock = _load_session(session, exclusive=True)
    with lock:
        from memnet.bypass_caps import bypass_guard

        try:
            with bypass_guard(ss, budget=False) as guard:
                rec = ss.store.delete(record_id)
                if rec:
                    guard.verify({rec.hid})
        except MemNetError as exc:
            _handle_error(exc)
            return
        if not rec:
            _handle_error(MemNetError("not_found", f"id {record_id}"))
        ss.mark_written()
        emit_del(rec.id, rec.tag)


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
) -> None:
    """leftover list rows (product read is find then pin_map)."""
    try:
        filters = parse_wheres(where or [])
    except MemNetError as exc:
        _handle_error(exc)
    ss, lock = _load_session(session)
    with lock:
        records = ss.store.list_records(tag, active_only=active_only, where=filters or None)
        touch_read(len(records))
        for rec in records:
            emit_stdout(emit_record(rec, ss.tag_map))


def _query_context(
    ss,
    *,
    anchor: str | None,
    depth: int,
    max_rows: int,
    active_only: bool,
    require_anchor: bool,
    shaped_gql: bool = False,
    view: str | None = None,
    caller: str | None = None,
    anchors: list[str] | None = None,
) -> None:
    if shaped_gql:
        composer = PinMapComposer(ss)
        try:
            _rows, text = composer.compose(
                anchor=anchor,
                anchors=anchors,
                depth=depth,
                max_rows=max_rows,
                active_only=active_only,
                require_anchor=require_anchor,
                view=view,
                caller=caller or os.environ.get("MEMNET_CALLER"),
                agent=os.environ.get("MEMNET_AGENT"),
            )
        except MemNetError as exc:
            _handle_error(exc)
            return
        if text:
            for line in text.splitlines():
                emit_stdout(line)
        elif not anchor:
            return
        return

    if require_anchor and not anchor:
        _handle_error(MemNetError("no_anchor", "pin map requires --anchor"))
    stale_warnings: list = []
    if not anchor:
        anchor = ss.store.default_anchor()
        if not anchor:
            emit_wrn("no_anchor", "store has no nodes")
    rows = ss.store.context_pack(
        anchor_id=anchor,
        depth=depth,
        max_rows=max_rows,
        active_only=active_only,
        stale_warnings=stale_warnings,
    )
    if not active_only:
        stale_count = 0
        for rec, _kind in stale_warnings:
            stale_count += 1
            if stale_count <= 10:
                emit_wrn(
                    "stale_in_context",
                    f"{stale_count}|use query pin-map or --active-only",
                    emit_record(rec, ss.tag_map),
                )
        if stale_count > 10:
            emit_wrn(
                "stale_in_context_truncated",
                f"{stale_count}|housekeep recyclable",
            )
    for rec in rows:
        emit_stdout(emit_record(rec, ss.tag_map))


@query_app.command("neighbors")
def query_neighbors(
    node_id: Annotated[str, typer.Argument(callback=_nonblank_id)],
    depth: Annotated[int, typer.Option("--depth")] = 1,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """leftover hop debug (not goldfish). Prefer cue then pin-map."""
    ss, lock = _load_session(session)
    caps = _caps()
    depth = min(depth, caps.max_depth)
    with lock:
        fanout: list[str] = []
        rows = ss.store.neighbors(node_id, depth, fanout_warnings=fanout)
        for w in fanout:
            p = w.split("|", 1)
            emit_wrn(p[0], p[1] if len(p) > 1 else "")
        for rec in rows:
            emit_stdout(emit_record(rec, ss.tag_map))


@query_app.command("path")
def query_path(
    source_id: Annotated[str, typer.Argument(callback=_nonblank_id)],
    target_id: Annotated[str, typer.Argument(callback=_nonblank_id)],
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """leftover shortest-path debug (not goldfish). Prefer cue then pin-map."""
    ss, lock = _load_session(session)
    with lock:
        for rec in ss.store.find_path(source_id, target_id):
            emit_stdout(emit_record(rec, ss.tag_map))


@query_app.command("context")
def query_context(
    anchor: Annotated[
        str | None,
        typer.Option("--anchor", help="leftover nickname cue (not product require_anchor)"),
    ] = None,
    depth: Annotated[int, typer.Option("--depth")] = DEFAULT_QUERY_DEPTH,
    max_rows: Annotated[int, typer.Option("--max-rows")] = DEFAULT_QUERY_MAX_ROWS,
    active_only: Annotated[bool, typer.Option("--active-only")] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """leftover tabular audit pack (not goldfish). Empty cue is allowed; not require_anchor."""
    ss, lock = _load_session(session)
    with lock:
        _query_context(
            ss,
            anchor=anchor,
            depth=depth,
            max_rows=max_rows,
            active_only=active_only,
            require_anchor=False,
        )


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
) -> None:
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
    ss, lock = _load_session(session)
    with lock:
        composer = PinMapComposer(ss)
        try:
            _rows, text = composer.compose(
                anchor=primary,
                anchors=anchors,
                kind=kind,
                locators=locators,
                keyword=keyword,
                depth=depth,
                max_rows=max_rows,
                active_only=True,
                require_anchor=False,
                view=view,
                caller=caller or os.environ.get("MEMNET_CALLER"),
                agent=os.environ.get("MEMNET_AGENT"),
            )
        except MemNetError as exc:
            _handle_error(exc)
            return
        touch_read(len(_rows))
        if text:
            for line in text.splitlines():
                emit_stdout(line)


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
    depth: Annotated[int, typer.Option("--depth")] = DEFAULT_QUERY_DEPTH,
    max_rows: Annotated[int, typer.Option("--max-rows")] = DEFAULT_QUERY_MAX_ROWS,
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
) -> None:
    """Live pin map from a cue (kind / locators / keyword / --cue).

    Goldfish caller (0.13): call only when the turn needs memory, with a real
    cue; do not call every turn. Drop prior map rows from the prompt; sparse Δ;
    env blobs stay in the harness. leftover --anchor is a leftover nickname
    alias, not TARGET law. An empty cue still gives the session outline (0.11
    Recall census of S) regardless of --view; ask for it once at job start, not
    per turn. view=shell is grain on a seed, not the outline. CueConflict when
    |Q|>1. Truncation when a hard cap clips the neighbourhood (caps stay hard).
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
    )


@query_app.command("find")
def query_find(
    limit: Annotated[int | None, typer.Option("--limit")] = None,
    kind: Annotated[str | None, typer.Option("--kind")] = None,
    locator: Annotated[
        list[str] | None,
        typer.Option("--locator", help="KEY=VAL field cue; repeatable"),
    ] = None,
    keyword: Annotated[str | None, typer.Option("--keyword")] = None,
    cursor: Annotated[
        str | None,
        typer.Option("--cursor", help="find_cursor of the previous page (same cues)"),
    ] = None,
    paged: Annotated[
        bool,
        typer.Option("--paged", help="end with @STAT: find_cursor (opaque token, or -)"),
    ] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """Bounded MATCH find (seed nodes only). Hard LIMIT required. Not pin_map.

    Paging: ``--paged`` or ``--cursor`` ends the reply with ``@STAT: find_cursor``,
    an opaque token while hits remain, else ``-``. Pass it as ``--cursor`` with
    the same cues (``--limit`` may change). Errors: ``bad_cursor``,
    ``cursor_mismatch``, ``stale_cursor``. Without either flag the reply is
    unchanged.
    """
    if limit is None:
        _handle_error(MemNetError("no_limit", "find requires --limit"))
    locators = []
    try:
        locators = parse_find_locators(locator)
    except MemNetError as exc:
        _handle_error(exc)
    if not kind and not locators and not (keyword and keyword.strip()):
        _handle_error(
            MemNetError(
                "no_cue",
                "find requires --kind and/or --locator and/or --keyword",
            )
        )
    assert limit is not None
    ss, lock = _load_session(session)
    with lock:
        try:
            offset = 0
            fp = paging.fingerprint(
                "find", kind=(kind or "").upper(), locators=locators, keyword=keyword
            )
            if cursor is not None:
                offset = paging.decode_cursor(ss.session_id, cursor, "find", fp, ss.store)
            found = bounded_match_find(
                ss.store,
                kind=kind,
                locators=locators,
                keyword=keyword,
                limit=limit,
                offset=offset,
            )
        except MemNetError as exc:
            _handle_error(exc)
            return
        touch_read(len(found.seeds))
        if found.conflict:
            from memnet.pin_map_composer import emit_cue_conflict

            text = emit_cue_conflict(found.seeds, cardinality=found.total, store=ss.store)
        else:
            text = PinMapComposer(ss).emit_gql(found.seeds)
        if text:
            for line in text.splitlines():
                emit_stdout(line)
        if paged or cursor is not None:
            more = offset + limit < found.total
            tok = "-"
            if more:
                tok = paging.encode_cursor(
                    ss.session_id, "find", fp, ss.store.change_count, offset + limit
                )
            emit_stdout(f"@STAT: find_cursor|{tok}|-")


@query_app.command("walk")
def query_walk(
    anchor: Annotated[
        str | None,
        typer.Option("--anchor", help="leftover nickname (not product goldfish)"),
    ] = None,
    depth: Annotated[int, typer.Option("--depth")] = DEFAULT_QUERY_DEPTH,
    max_rows: Annotated[int, typer.Option("--max-rows")] = DEFAULT_QUERY_MAX_ROWS,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    """leftover hop debug: ``@WALK: src -[relation]-> dst`` (not goldfish).

    Product read is cue then pin-map. leftover ``read list --tag T`` enumerates.
    """
    ss, lock = _load_session(session)
    with lock:
        walk = WalkQuery(ss)
        try:
            hops = walk.hops(anchor=anchor or "", depth=depth, max_rows=max_rows)
            touch_read(len(hops))
            for line in hops:
                emit_stdout(line)
        except MemNetError as exc:
            _handle_error(exc)


@query_app.command("typed-walk")
def query_typed_walk(
    start: Annotated[
        str | None,
        typer.Option("--from", help="start node nickname id (id index; never a hid)"),
    ] = None,
    rel_type: Annotated[
        str,
        typer.Option("--type", help="edge type; PART_OF folds to partOf"),
    ] = "",
    direction: Annotated[str, typer.Option("--dir", help="out | in | both")] = "out",
    min_hops: Annotated[int, typer.Option("--min-hops", help="1..10")] = 1,
    max_hops: Annotated[int, typer.Option("--max-hops", help="min-hops..10")] = 1,
    where: Annotated[
        str | None,
        typer.Option("--where", help="predicate on n, the row's end node (#250 rules)"),
    ] = None,
    limit: Annotated[
        int | None,
        typer.Option("--limit", help="rows per page, 1..500 (default 50); asking turns paging on"),
    ] = None,
    cursor: Annotated[
        str | None,
        typer.Option("--cursor", help="next_cursor of the previous page (same query params)"),
    ] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
    caller: Annotated[
        str | None,
        typer.Option("--caller", help="CallerId for CapsPolicy ACL who-check"),
    ] = None,
    json_handles: Annotated[
        bool,
        typer.Option(
            "--json-handles",
            help="one @WALKJSON line, handles only; --from may be a handle (h_...)",
        ),
    ] = False,
) -> None:
    """Typed walk (MN-REQ-14.3): BFS on one edge type, 1..k hops (k <= 10).

    Reply: ``@WALK`` header, one ``@PATH: <row>|<hops>|<shaped path>`` per row
    (END node with its properties), then ``walk_rows``, ``walk_truncated``
    (none|limit|budget|bytes) and ``walk_cursor`` (reserved) stats. Order is hop,
    then parents' BFS order, then edge first-insert order; never by id.
    Bounds: limit 1..500, 20,000 typed edge reads, 1,048,576 reply bytes.
    An edge type no edge in the session has is refused ``unknown_relation``.

    Paging: an explicit ``--limit`` or a ``--cursor`` turns it on; ``walk_cursor``
    then holds an opaque token while rows remain (also after a byte cut), else
    ``-``. Pass it as ``--cursor`` with the same query params (``--limit`` may
    change); row numbers continue. A changed param is ``cursor_mismatch``, a
    session changed since the page ``stale_cursor``, a bad token ``bad_cursor``.

    ``--json-handles`` (MN-REQ-14.7 slice): one ``@WALKJSON: <json>`` line where
    every node and edge is an opaque session-keyed handle; no nickname, hid or
    element id is emitted, error text included.
    """
    from memnet import typed_walk as tw

    ss, lock = _load_session(session)
    _acl_check(ss, caller, "pin_map")
    with lock:
        try:
            start_node = None
            if json_handles and start and tw.is_handle(start):
                start_node = tw.resolve_handle(ss.store, ss.session_id, start)
            result = tw.typed_walk(
                ss.store,
                start=start or "",
                relation=rel_type,
                direction=direction,
                min_hops=min_hops,
                max_hops=max_hops,
                where=where,
                limit=50 if limit is None else limit,
                start_node=start_node,
                cursor=cursor,
                paged=limit is not None or cursor is not None,
                session_id=ss.session_id,
            )
        except MemNetError as exc:
            if json_handles:
                exc.message = tw.scrub_ids(ss.store, exc.message) or ""
                exc.example = tw.scrub_ids(ss.store, exc.example)
            _handle_error(exc)
            return
        if json_handles:
            touch_read(len(result.paths))
            emit_stdout(tw.walk_json(result, ss.store, ss.session_id))
            return
        lines = tw.emit_walk(result)
        touch_read(sum(1 for line in lines if line.startswith("@PATH: ")))
        for line in lines:
            emit_stdout(line)


def _read_tag_of(ss):
    """Label -> stored tag for the bounded read (schema tag, else the label upper-cased)."""

    def tag_of(label: str) -> str:
        tag_def = ss.tag_map.get(label)
        if tag_def is not None:
            return tag_def.tag
        tag = label.upper()
        if tag in ss.store._by_tag or tag in {"LAW", "PROXY"}:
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
    statement (LIMIT may change).
    """
    from memnet import gql_read as gr

    if not query or not query.strip():
        _handle_error(MemNetError("parse_error", "query gql-read requires --query"))
    assert query is not None
    ss, lock = _load_session(session)
    _acl_check(ss, caller, "pin_map")
    with lock:
        try:
            result = gr.bounded_read(
                ss.store,
                query,
                tag_of=_read_tag_of(ss),
                cursor=cursor,
                paged=paged or cursor is not None,
                session_id=ss.session_id,
            )
        except MemNetError as exc:
            _handle_error(exc)
            return
        lines = gr.emit_read(result)
        touch_read(sum(1 for line in lines if line.startswith("@ROW: ")))
        for line in lines:
            emit_stdout(line)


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
    """Follow a PROXY node one hop. pin-map, find and walks never follow it.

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


@housekeep_app.command("stale")
def housekeep_stale(
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    ss, lock = _load_session(session)
    with lock:
        for rec in stale_rows(ss):
            emit_stdout(emit_record(rec, ss.tag_map))


@housekeep_app.command("orphans")
def housekeep_orphans(
    tag: Annotated[str | None, typer.Option("--tag")] = None,
    include_tags: Annotated[str | None, typer.Option("--include-tags")] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    ss, lock = _load_session(session)
    inc = set(include_tags.split(",")) if include_tags else None
    with lock:
        for rec in orphan_rows(ss, tag=tag, include_tags=inc):
            emit_stdout(emit_record(rec, ss.tag_map))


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


@housekeep_app.command("recyclable")
def housekeep_recyclable(
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    ss, lock = _load_session(session)
    with lock:
        for rec in recyclable_rows(ss):
            emit_stdout(emit_record(rec, ss.tag_map))


prune_app = typer.Typer(help="Prune stale rows")
housekeep_app.add_typer(prune_app, name="prune")


@prune_app.callback(invoke_without_command=True)
def prune_help(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        raise typer.Exit(1)


@prune_app.command("stale")
def prune_stale_cmd(
    apply: Annotated[bool, typer.Option("--apply")] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    _prune_kind(session, "stale", apply)


@prune_app.command("orphans")
def prune_orphans(
    apply: Annotated[bool, typer.Option("--apply")] = False,
    tag: Annotated[str | None, typer.Option("--tag")] = None,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    ss, lock = _load_session(session, exclusive=apply)
    with lock:
        rows = orphan_rows(ss, tag=tag)
        try:
            _prune_rows(ss, rows, apply, "orphans")
        except MemNetError as exc:
            _handle_error(exc)


@prune_app.command("dangling")
def prune_dangling(
    apply: Annotated[bool, typer.Option("--apply")] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    _prune_kind(session, "dangling", apply)


@prune_app.command("recyclable")
def prune_recyclable(
    apply: Annotated[bool, typer.Option("--apply")] = False,
    session: Annotated[str | None, typer.Option("--session")] = None,
) -> None:
    _prune_kind(session, "recyclable", apply)


def _prune_kind(session: str | None, kind: str, apply: bool) -> None:
    ss, lock = _load_session(session, exclusive=apply)
    with lock:
        try:
            if kind == "stale":
                rows = stale_rows(ss)
                if apply:
                    deleted = prune_stale(ss)
                else:
                    deleted = []
            elif kind == "recyclable":
                rows = recyclable_rows(ss)
                deleted = prune_rows(ss, rows) if apply else []
            elif kind == "dangling":
                # Dangling edges only: a dangling PROXY is listed by housekeep
                # dangling and is never deleted here.
                rows = [r for r in dangling_rows(ss) if r.tag != "PROXY"]
                deleted = prune_rows(ss, rows) if apply else []
            else:
                rows = []
                deleted = []
            _prune_rows(ss, rows, apply, kind, deleted=deleted)
        except MemNetError as exc:
            _handle_error(exc)


def _prune_rows(
    ss,
    rows: list,
    apply: bool,
    kind: str,
    *,
    deleted: list | None = None,
) -> None:
    for rec in rows:
        emit_stdout(emit_record(rec, ss.tag_map))
    if apply:
        deleted = deleted if deleted is not None else prune_rows(ss, rows)
        ss.mark_written()
        for rec in deleted:
            emit_del(rec.id, rec.tag)
        emit_stderr(f"deleted {len(deleted)} rows")
    else:
        emit_stderr(f"would-delete {len(rows)} rows ({kind})")


def main() -> None:
    """Same as the ``memnet`` console script (``memnet.serve_client:main``)."""
    from memnet.serve_client import main as client_main

    client_main()


if __name__ == "__main__":
    main()
