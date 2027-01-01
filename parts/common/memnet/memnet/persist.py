"""Incremental live persist, stage 1: full copy-on-write snapshots (MN-REQ-06.20).

On by default (``MEMNET_PERSIST=full``, MN-REQ-06.20); with ``off`` nothing in this
module runs: no thread, no files, no signal handler. When full, one daemon thread
``memnet-persist`` in ``memnet serve`` (TCP) keeps, for every
registered session, a base file byte-identical to ``session save`` under
``<live>/<sid>/`` plus a ``MANIFEST.json`` naming it, and ``<live>/STATE.json``.

Lock rules (docs/design/incremental-persist.md):
- The session lock is taken by try-acquire, held only for
  :func:`memnet.snapshot.capture_view` and the fingerprints, then released.
  Emit, the save checks (byte budget included) and every file step run off
  the lock. The worker never holds two session locks and never takes the
  cap lock; under a session lock it only reads the registry (as
  ``SessionStore.lock`` already does).
- A write reply means "on disk" (MN-REQ-20.1): the request thread logs the
  write (:mod:`memnet.oplog`), calls :meth:`PersistWorker.sync_session` and
  replies only once a base that holds the write is committed (group commit: one
  save covers every write that was waiting for it). ``mutate --durable`` asks
  for the same and is refused when persist is off.

Every on-disk step is tmp, fsync, rename, fsync(dir); the MANIFEST is the
commit point and files it does not name are deleted (idempotent recovery).
Session ids are never logged.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shutil
import signal
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from memnet import __version__
from memnet.exceptions import MemNetError

ENV_MODE = "MEMNET_PERSIST"
ENV_DIR = "MEMNET_PERSIST_DIR"
ENV_INTERVAL_MS = "MEMNET_PERSIST_INTERVAL_MS"
ENV_META_S = "MEMNET_PERSIST_META_S"
ENV_FULL_MAX_ROWS = "MEMNET_PERSIST_FULL_MAX_ROWS"
ENV_SAVE_GAP_FACTOR = "MEMNET_PERSIST_SAVE_GAP_FACTOR"
MODE_OFF = "off"
MODE_FULL = "full"
DEFAULT_INTERVAL_MS = 1000
DEFAULT_META_S = 60
DEFAULT_FULL_MAX_ROWS = 20000
# After a successful save a session waits k x that save before the next one, so a
# session that stays dirty costs the worker at most 1/(1+k) of the time (1% at 99).
DEFAULT_SAVE_GAP_FACTOR = 99

THREAD_NAME = "memnet-persist"
WATCHDOG_NAME = "memnet-persist-watchdog"
STATE_NAME = "STATE.json"
MANIFEST_NAME = "MANIFEST.json"
STATE_FORMAT = 1
MANIFEST_FORMAT = 1
CAPTURE_TRY_MISSES = 5
CAPTURE_BLOCK_TIMEOUT_S = 2.0
BACKOFF_MIN_S = 1.0
BACKOFF_MAX_S = 60.0
LAG_WARN_S = 10.0
LAG_ALERT_S = 60.0
HEARTBEAT_MAX_S = 5.0
SKIPPED_OVERSIZE = "oversize"
# A durable mutate waits at most this long for the pass lock before its save.
DURABLE_WAIT_S = 30.0

_BASE_RE = re.compile(r"^base\.(\d+)\.snap(?:\.tmp)?$")
# Dirs set aside by start-up (here) or restart restore (upgrade.py): never touched again.
_SET_ASIDE_RE = re.compile(r"\.(?:stale|failed)\.\d{8}T\d{6}Z$")
SET_ASIDE_FORMAT = "%Y%m%dT%H%M%SZ"


# --- config ---------------------------------------------------------------------


@dataclass(frozen=True)
class PersistConfig:
    mode: str
    live_dir: Path
    interval_ms: int
    meta_s: int
    full_max_rows: int
    save_gap_factor: int = DEFAULT_SAVE_GAP_FACTOR

    @property
    def enabled(self) -> bool:
        return self.mode == MODE_FULL


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = minimum - 1
    if value < minimum:
        kind = "positive" if minimum > 0 else "non-negative"
        raise MemNetError("config_conflict", f"{name} must be a {kind} integer")
    return value


def load_config() -> PersistConfig:
    """Read the persist env once. Refuses an unknown mode (``delta`` included)."""
    mode = (os.environ.get(ENV_MODE) or "").strip().lower() or MODE_FULL
    if mode not in (MODE_OFF, MODE_FULL):
        raise MemNetError("config_conflict", f"{ENV_MODE} must be off or full")
    raw_dir = (os.environ.get(ENV_DIR) or "").strip()
    if raw_dir:
        live = Path(raw_dir)
    else:
        from memnet.upgrade import state_dir

        live = state_dir() / "live"
    return PersistConfig(
        mode=mode,
        live_dir=live,
        interval_ms=_env_int(ENV_INTERVAL_MS, DEFAULT_INTERVAL_MS),
        meta_s=_env_int(ENV_META_S, DEFAULT_META_S),
        full_max_rows=_env_int(ENV_FULL_MAX_ROWS, DEFAULT_FULL_MAX_ROWS),
        save_gap_factor=_env_int(ENV_SAVE_GAP_FACTOR, DEFAULT_SAVE_GAP_FACTOR, minimum=0),
    )


# --- IO seam ----------------------------------------------------------------------


class PersistIO:
    """Every file step the worker takes. Tests override :meth:`step` to inject faults.

    ``step(name)`` runs before the named step; raising there (OSError) or
    calling ``os._exit`` simulates a failure or crash at exactly that point.
    """

    def step(self, name: str) -> None:  # pragma: no cover - default is a no-op
        return None

    def mkdir(self, path: Path) -> None:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path, 0o700)

    def write_file(self, path: Path, data: bytes, kind: str) -> None:
        """``<kind>_write`` then ``<kind>_fsync``: a 0600 file, written and fsynced."""
        self.step(f"{kind}_write")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
            view = memoryview(data)
            while view:
                n = os.write(fd, view)
                view = view[n:]
            self.step(f"{kind}_fsync")
            os.fsync(fd)
        finally:
            os.close(fd)

    def rename(self, src: Path, dst: Path, kind: str) -> None:
        self.step(f"{kind}_rename")
        os.replace(src, dst)

    def sync_dir(self, path: Path, kind: str) -> None:
        self.step(f"{kind}_dirsync")
        from memnet.atomic_file import _sync_dir

        _sync_dir(path)

    def unlink(self, path: Path) -> None:
        self.step("cleanup")
        path.unlink(missing_ok=True)

    def rmdir(self, path: Path) -> None:
        self.step("remove")
        os.rmdir(path)


def _atomic_json(io: PersistIO, path: Path, obj: dict[str, Any], kind: str) -> None:
    data = (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    tmp = path.with_name(path.name + ".tmp")
    try:
        io.write_file(tmp, data, kind)
        io.rename(tmp, path, kind)
    except BaseException:
        _quiet_unlink(tmp)
        raise
    io.sync_dir(path.parent, kind)


def _quiet_unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _utc_stamp() -> str:
    """UTC with microseconds and Z, the format of the checkpoint and upgrade set stamps.

    Restart restore compares these with a set timestamp (MN-REQ-06.17 (13)); a
    whole-second stamp would sort before a set written later in the same second.
    """
    from memnet.session import iso_timestamp

    return iso_timestamp()


def set_aside(path: Path, kind: str, io: PersistIO | None = None) -> Path:
    """Rename a sid dir to ``<name>.<kind>.<UTC stamp>``; never deletes, never overwrites.

    ``kind`` is ``stale`` or ``failed``. When the name for this second is taken
    the next free second is used. The parent dir is fsynced after the rename.
    """
    from memnet.atomic_file import _sync_dir

    now = int(time.time())
    for step in range(86400):
        stamp = time.strftime(SET_ASIDE_FORMAT, time.gmtime(now + step))
        target = path.with_name(f"{path.name}.{kind}.{stamp}")
        if not target.exists():
            break
    else:  # pragma: no cover - a day of names for one sid
        raise OSError(errno.EEXIST, "no free set-aside name")
    (io or PersistIO()).step("set_aside")
    os.rename(path, target)
    _sync_dir(path.parent)
    return target


def _log(line: str) -> None:
    """Serve log line (process stderr). Never carries a session id."""
    try:
        sys.__stderr__.write(line + "\n")
        sys.__stderr__.flush()
    except (OSError, ValueError, AttributeError):
        pass


def sid_dir_name(session_id: str) -> str | None:
    """The live dir name for a sid: the ``expire_snap_filename`` safety rule."""
    from memnet.session import expire_snap_filename

    if expire_snap_filename(session_id) is None or _SET_ASIDE_RE.search(session_id):
        return None
    return session_id


# --- on-disk recovery -------------------------------------------------------------


@dataclass
class DirReading:
    """What a sid dir holds. ``trusted`` = MANIFEST parses and names a base whose sha matches."""

    trusted: bool
    gen: int
    max_gen_seen: int
    sha256: str | None
    skipped: str | None


def read_manifest(path: Path, session_id: str) -> dict[str, Any] | None:
    try:
        data = json.loads((path / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or data.get("manifest_format") != MANIFEST_FORMAT:
        return None
    if data.get("session_id") != session_id or not isinstance(data.get("gen"), int):
        return None
    return data


def inspect_dir(path: Path, session_id: str) -> DirReading:
    """Read-only check of one sid dir (MANIFEST + base sha256)."""
    max_gen = -1
    try:
        names = os.listdir(path)
    except OSError:
        names = []
    for name in names:
        m = _BASE_RE.match(name)
        if m:
            max_gen = max(max_gen, int(m.group(1)))
    man = read_manifest(path, session_id)
    if man is None:
        return DirReading(False, -1, max_gen, None, None)
    gen = int(man["gen"])
    max_gen = max(max_gen, gen)
    if man.get("skipped") == SKIPPED_OVERSIZE and "base" not in man:
        return DirReading(True, gen, max_gen, None, SKIPPED_OVERSIZE)
    base = man.get("base")
    if not isinstance(base, dict) or base.get("file") != f"base.{gen}.snap":
        return DirReading(False, gen, max_gen, None, None)
    try:
        digest = hashlib.sha256((path / base["file"]).read_bytes()).hexdigest()
    except OSError:
        return DirReading(False, gen, max_gen, None, None)
    if digest != base.get("sha256"):
        return DirReading(False, gen, max_gen, None, None)
    return DirReading(True, gen, max_gen, digest, None)


def named_files(path: Path, session_id: str) -> set[str]:
    """Files a trusted MANIFEST keeps (itself and its base). Empty when untrusted."""
    reading = inspect_dir(path, session_id)
    if not reading.trusted:
        return set()
    keep = {MANIFEST_NAME}
    if reading.skipped is None:
        keep.add(f"base.{reading.gen}.snap")
    return keep


def cleanup_dir(io: PersistIO, path: Path, keep: set[str]) -> int:
    """Delete every file in ``path`` not in ``keep``. Returns the number removed."""
    removed = 0
    try:
        names = sorted(os.listdir(path))
    except OSError:
        return 0
    for name in names:
        if name in keep:
            continue
        target = path / name
        if target.is_dir() and not target.is_symlink():
            continue
        io.unlink(target)
        removed += 1
    return removed


def recover_dir(io: PersistIO, path: Path, session_id: str) -> DirReading:
    """Start-up recovery of one sid dir: drop what a trusted MANIFEST does not name.

    An untrusted dir (garbage MANIFEST, sha mismatch, missing base) is left as
    it is: the next save writes a fresh generation and its cleanup removes the
    rest. A second call is a no-op.
    """
    reading = inspect_dir(path, session_id)
    if reading.trusted:
        cleanup_dir(io, path, named_files(path, session_id))
    return reading


# --- per-session state -----------------------------------------------------------


@dataclass
class _SidState:
    entry: Any
    gen: int = -1  # last generation on disk (any file); next save is gen + 1
    persisted: bool = False  # this process wrote a MANIFEST for this entry
    has_base: bool = False
    last_cc: int | None = None
    last_hdr: tuple | None = None
    last_meta: tuple | None = None
    last_persist_mono: float = 0.0
    saved_pass_utc: str | None = None  # start of the pass that last saved it
    first_dirty_mono: float | None = None
    lag_warned: bool = False
    failed: str | None = None
    backoff_s: float = 0.0
    next_try_mono: float = 0.0
    misses: int = 0
    oversize: bool = False
    oversize_warned: bool = False
    committed_seq: int = 0  # capture seq of the base the MANIFEST names now


def _header_fingerprint(entry: Any) -> tuple:
    """Everything in a snapshot header besides the clocks (spec: ACL, LIM, IDHW, ...)."""
    from memnet.record_decl import header_lines
    from memnet.snapshot import _acl_line, _lim_line
    from memnet.tag_map import tag_map_to_lines

    acl = entry.acl
    meta = entry.meta
    return (
        _acl_line(acl) if acl is not None else None,
        _lim_line(meta),
        tuple(header_lines(entry.decl)),
        tuple(sorted(entry.store.id_high_water().items())),
        tuple(sorted(entry.relations)),
        tuple(tag_map_to_lines(entry.tag_map)),
        meta.has_writes,
        meta.created_at,
    )


def _meta_fingerprint(entry: Any) -> tuple:
    meta = entry.meta
    return (meta.modified_at, meta.expires_at, meta.ttl_minutes)


@dataclass
class PersistStats:
    flush_count: int = 0
    last_ms: int = 0
    last_bytes: int = 0
    fail: int = 0
    last_fail: str = "-"
    thread_restarts: int = 0
    lag_warn: int = 0
    schema_drop: int = 0
    removed: int = 0
    set_aside: int = 0
    capture_ms_last: float = 0.0
    capture_ms_max: float = 0.0


@dataclass
class _Captured:
    view: Any
    cc: int
    hdr: tuple
    meta: tuple
    at: str  # UTC capture time: the MANIFEST "updated" stamp
    seq: int = 0  # capture order, taken under the session lock (durable group commit)


class PersistWorker:
    """The ``memnet-persist`` thread and everything it writes. See the module doc."""

    def __init__(
        self,
        config: PersistConfig,
        *,
        io: PersistIO | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.io = io or PersistIO()
        self.clock = clock
        self.stats = PersistStats()
        self._states: dict[str, _SidState] = {}
        self._unsafe = 0
        self._oversize = 0
        self._complete = False
        self._started_utc = _utc_stamp()
        self._last_heartbeat = -1e18
        self._pass_started_utc: str | None = None
        self._pass_utc: str | None = None
        self._pass_lock = threading.Lock()
        self._stats_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._watchdog: threading.Thread | None = None
        self._started = False
        self._seq = 0
        self._seq_lock = threading.Lock()

    # -- lifecycle ------------------------------------------------------------------

    def prepare(self) -> None:
        """Create the live dir, recover sid dirs, set aside unregistered ones, write STATE."""
        from memnet.registry import get_entry

        root = self.config.live_dir
        self.io.mkdir(root)
        cleanup_dir(self.io, root, keep={STATE_NAME})
        self._recover_op_logs()
        for name in sorted(os.listdir(root)):
            path = root / name
            if not path.is_dir() or path.is_symlink() or _SET_ASIDE_RE.search(name):
                continue
            entry = get_entry(name)
            if entry is None:
                self._set_aside(path, name)
                continue
            reading = recover_dir(self.io, path, name)
            self._states[name] = self._adopt_restored(name, entry, reading) or _SidState(
                entry=entry, gen=reading.max_gen_seen
            )
        _restored_from_live.clear()
        self._write_state(force=True)

    def _recover_op_logs(self) -> None:
        """MN-REQ-20.4: reconcile every restored session with its op log before serving."""
        from memnet import oplog, record_store
        from memnet.registry import list_entries

        try:
            record_store.bind_all(self.io)
        except (OSError, MemNetError) as exc:
            code = exc.code if isinstance(exc, MemNetError) else type(exc).__name__
            sys.stderr.write(f"@WRN: record|{code}\n")
        for sid in [e.meta.session_id for e in list_entries()]:
            try:
                oplog.recover(sid, self.io)
            except (OSError, MemNetError, ValueError) as exc:
                # Served as restored; the next write seeds or resumes the log.
                code = exc.code if isinstance(exc, MemNetError) else type(exc).__name__
                _log(f"@WRN: persist_oplog|{code}")

    def _adopt_restored(self, sid: str, entry: Any, reading: DirReading) -> _SidState | None:
        """A sid restart restore loaded from this very base: current, no rewrite needed.

        The restored session is ``load_snapshot_text`` of the base (keep_id,
        preserve_clocks), so ``session save`` of it gives the same bytes
        (MN-REQ-01.9). Nothing writes to it before the worker starts.
        """
        noted = _restored_from_live.get(sid)
        if noted is None or noted[0] is not entry or not reading.trusted:
            return None
        if reading.skipped is not None or (reading.gen, reading.sha256) != noted[1:]:
            return None
        return _SidState(
            entry=entry,
            gen=reading.max_gen_seen,
            persisted=True,
            has_base=True,
            last_cc=entry.store.change_count,
            last_hdr=_header_fingerprint(entry),
            last_meta=_meta_fingerprint(entry),
            last_persist_mono=self.clock(),
        )

    def _set_aside(self, path: Path, name: str) -> None:
        """A dir for a sid not registered at start: renamed, never deleted, if it has a MANIFEST."""
        if (path / MANIFEST_NAME).exists():
            set_aside(path, "stale", self.io)
            self.stats.set_aside += 1
            return
        self._remove_dir(path)

    def start(self) -> None:
        self.prepare()
        self._started = True
        self._spawn()
        self._watchdog = threading.Thread(target=self._watch, name=WATCHDOG_NAME, daemon=True)
        self._watchdog.start()

    def _spawn(self) -> None:
        self._thread = threading.Thread(target=self._loop, name=THREAD_NAME, daemon=True)
        self._thread.start()

    def _watch(self) -> None:
        period = max(0.05, self.config.interval_ms / 1000.0)
        while not self._stop.wait(period):
            thread = self._thread
            if thread is not None and not thread.is_alive() and not self._stop.is_set():
                with self._stats_lock:
                    self.stats.thread_restarts += 1
                _log("@WRN: persist_thread_restart|watchdog")
                self._spawn()

    def _loop(self) -> None:
        period = self.config.interval_ms / 1000.0
        while not self._stop.is_set():
            self.run_pass()
            self._stop.wait(period)

    def stop(self, timeout: float = 30.0) -> None:
        self._stop.set()
        for thread in (self._thread, self._watchdog):
            if thread is not None and thread is not threading.current_thread():
                thread.join(timeout)

    def flush_all(self, timeout: float = 60.0) -> None:
        """Graceful stop: stop the loop, then one pass that saves every dirty session.

        Meta-only changes and backoff are forced; capture takes each lock with
        the normal blocking 2 s timeout (in-flight requests were drained first).
        """
        self.stop(timeout)
        self.run_pass(force=True)
        self._write_state(force=True)

    # -- one pass -------------------------------------------------------------------

    def run_pass(self, *, force: bool = False) -> None:
        from memnet.registry import get_entry, list_entries

        with self._pass_lock:
            now = self.clock()
            # The heartbeat names the start of the last finished pass, or earlier (see
            # `held` below): every session dirty at that instant was captured after it
            # (MN-REQ-06.17 (13)).
            pass_started = self._pass_utc = _utc_stamp()
            live = {}
            unsafe = 0
            for entry in list_entries():
                sid = entry.meta.session_id
                if sid_dir_name(sid) is None:
                    unsafe += 1
                    continue
                live[sid] = entry
            self._unsafe = unsafe
            # Removal first: sessions that left the registry lose their live dir.
            for sid in [s for s in self._states if s not in live]:
                if get_entry(sid) is None:
                    self._remove_session(sid)
            all_current = True
            for sid, entry in live.items():
                st = self._states.get(sid)
                if st is None:
                    st = self._states[sid] = self._adopt(sid, entry)
                elif st.entry is not entry:
                    # Re-load of the same sid (keep_id): a new session, persisted afresh.
                    st = self._states[sid] = _SidState(entry=entry, gen=st.gen)
                try:
                    self._service(sid, st, now, force=force)
                except Exception as exc:  # noqa: BLE001 - one session must not stop the rest
                    self._fail(st, MemNetError("persist_internal", type(exc).__name__), now)
                if not st.persisted or st.failed is not None:
                    # A failing session's live base is older than its RAM state, so the
                    # live dir must not be authoritative until it saves again.
                    all_current = False
            self._oversize = sum(1 for s in self._states.values() if s.oversize)
            # A session still dirty after this pass (waiting for its save gap, or its lock
            # was busy) holds the heartbeat at the start of the pass that last saved it.
            held = [
                s.saved_pass_utc
                for s in self._states.values()
                if s.first_dirty_mono is not None and s.saved_pass_utc is not None
            ]
            self._pass_started_utc = min([pass_started, *held])
            if all_current != self._complete:
                self._complete = all_current
                self._write_state(force=True)
            else:
                self._write_state(force=False)

    def _adopt(self, sid: str, entry: Any) -> _SidState:
        path = self.config.live_dir / sid
        gen = -1
        if path.is_dir():
            gen = recover_dir(self.io, path, sid).max_gen_seen
        return _SidState(entry=entry, gen=gen)

    def _dirty(self, st: _SidState, now: float, force: bool) -> bool:
        if not st.persisted:
            return True
        entry = st.entry
        try:
            if entry.store.change_count != st.last_cc or _header_fingerprint(entry) != st.last_hdr:
                return True
            meta_moved = _meta_fingerprint(entry) != st.last_meta
        except Exception:  # noqa: BLE001 - unlocked peek raced a write: re-check under the lock
            return True
        if not meta_moved:
            return False
        return force or now - st.last_persist_mono >= self.config.meta_s

    def _full_limit(self, entry: Any) -> int:
        """Rows above this skip the full snapshot. A raised session (MN-REQ-14.5) is judged by
        its own cap in force, so it is never skipped for being within it."""
        limit = self.config.full_max_rows
        if entry.store.rows_raised:
            limit = max(limit, entry.store.effective_max_rows())
        return limit

    def _service(self, sid: str, st: _SidState, now: float, *, force: bool) -> None:
        if not self._dirty(st, now, force):
            st.first_dirty_mono = None
            st.lag_warned = False
            return
        if st.first_dirty_mono is None:
            st.first_dirty_mono = now
        lag = now - st.first_dirty_mono
        if lag > LAG_WARN_S and not st.lag_warned:
            st.lag_warned = True
            with self._stats_lock:
                self.stats.lag_warn += 1
            _log(f"@WRN: persist_lag|{int(lag * 1000)}")
        if not force and now < st.next_try_mono:
            return
        try:
            rows = st.entry.store.row_count_non_law()
        except Exception:  # noqa: BLE001
            rows = 0
        if rows > self._full_limit(st.entry):
            self._save_oversize(sid, st, rows, now)
            return
        captured = self._capture(sid, st, block=force)
        if captured is None:
            return
        self._save(sid, st, captured, now)

    # -- capture (the only part under the session lock) ------------------------------

    def _capture(self, sid: str, st: _SidState, *, block: bool) -> _Captured | None:
        from memnet.registry import get_entry
        from memnet.session import SessionStore
        from memnet.snapshot import capture_view

        entry = st.entry
        lock = entry.lock
        if lock.acquire(blocking=False):
            got = True
        elif block or st.misses + 1 >= CAPTURE_TRY_MISSES:
            got = lock.acquire(timeout=CAPTURE_BLOCK_TIMEOUT_S)
        else:
            got = False
        if not got:
            st.misses += 1
            return None
        t0 = time.perf_counter()
        try:
            st.misses = 0
            if get_entry(sid) is not entry or entry.evicting:
                return None
            if getattr(entry.store, "_order_journal", None) is not None:
                return None  # a batch is open on this thread's lock (cannot happen; be safe)
            ss = SessionStore(sid, entry.store.caps)
            view = capture_view(ss)
            cc = entry.store.change_count
            hdr = _header_fingerprint(entry)
            meta = _meta_fingerprint(entry)
            at = _utc_stamp()
            seq = self._next_seq()
        finally:
            lock.release()
        ms = (time.perf_counter() - t0) * 1000.0
        with self._stats_lock:
            self.stats.capture_ms_last = ms
            self.stats.capture_ms_max = max(self.stats.capture_ms_max, ms)
        return _Captured(view, cc, hdr, meta, at, seq)

    def _next_seq(self) -> int:
        with self._seq_lock:
            self._seq += 1
            return self._seq

    def current_seq(self) -> int:
        """The newest capture seq handed out. Read after a write: a later capture holds it."""
        with self._seq_lock:
            return self._seq

    # -- save (off the lock) --------------------------------------------------------

    def _save(self, sid: str, st: _SidState, cap: _Captured, now: float) -> None:
        from memnet.checkpoint import _edge_count
        from memnet.snapshot import snapshot_locator_schema_warnings, snapshot_text_from_view

        t0 = time.perf_counter()
        path = self.config.live_dir / sid
        gen = st.gen + 1
        base_name = f"base.{gen}.snap"
        tmp = path / f"{base_name}.tmp"
        final = path / base_name
        renamed = False
        try:
            drops = len(snapshot_locator_schema_warnings(cap.view))
            if drops:
                with self._stats_lock:
                    self.stats.schema_drop += drops
                _log(f"@WRN: persist_schema_drop|{drops}")
            data = snapshot_text_from_view(cap.view, warn=False).encode("utf-8")
            digest = hashlib.sha256(data).hexdigest()
            self.io.mkdir(path)
            st.gen = gen  # the name is used on disk from here on
            self.io.write_file(tmp, data, "base")
            self.io.rename(tmp, final, "base")
            renamed = True
            self.io.sync_dir(path, "base")
            manifest = {
                "manifest_format": MANIFEST_FORMAT,
                "session_id": sid,
                "serve_version": __version__,
                "gen": gen,
                "base": {
                    "file": base_name,
                    "sha256": digest,
                    "rows": cap.view.store.row_count_non_law(),
                    "edges": _edge_count(cap.view.store),
                    "bytes": len(data),
                },
                "product": st.entry.meta.product,
                "updated": cap.at,
            }
            _atomic_json(self.io, path / MANIFEST_NAME, manifest, "manifest")
        except (OSError, MemNetError) as exc:
            _quiet_unlink(tmp)
            if renamed and (read_manifest(path, sid) or {}).get("gen") != gen:
                _quiet_unlink(final)  # a base no MANIFEST names: free the space now
            self._fail(st, exc, now)
            return
        self._committed(sid, st, cap, now, len(data), t0)
        st.has_base = True
        st.oversize = False
        self._cleanup(path, {MANIFEST_NAME, base_name})
        self._drop_if_gone(sid, st)

    def _drop_if_gone(self, sid: str, st: _SidState) -> None:
        """Closed (or replaced) while its save ran off the lock: remove at once."""
        from memnet.registry import get_entry

        current = get_entry(sid)
        if current is None:
            self._remove_session(sid)
        elif current is not st.entry:
            self._states[sid] = _SidState(entry=current, gen=st.gen)

    def _save_oversize(self, sid: str, st: _SidState, rows: int, now: float) -> None:
        if not st.oversize_warned:
            st.oversize_warned = True
            _log(f"@WRN: persist_oversize|{rows}/{self.config.full_max_rows}")
        if st.oversize and st.persisted:
            # Skipped manifest already written; nothing to persist until it shrinks.
            st.first_dirty_mono = None
            return
        path = self.config.live_dir / sid
        gen = st.gen + 1
        try:
            self.io.mkdir(path)
            st.gen = gen
            manifest = {
                "manifest_format": MANIFEST_FORMAT,
                "session_id": sid,
                "serve_version": __version__,
                "gen": gen,
                "skipped": SKIPPED_OVERSIZE,
                "rows": rows,
                "product": st.entry.meta.product,
                "updated": _utc_stamp(),
            }
            _atomic_json(self.io, path / MANIFEST_NAME, manifest, "manifest")
        except OSError as exc:
            self._fail(st, exc, now)
            return
        st.oversize = True
        st.has_base = False
        st.persisted = True
        st.failed = None
        st.backoff_s = 0.0
        st.next_try_mono = 0.0
        st.first_dirty_mono = None
        st.last_persist_mono = now
        self._cleanup(path, {MANIFEST_NAME})

    def _cleanup(self, path: Path, keep: set[str]) -> None:
        try:
            cleanup_dir(self.io, path, keep)
        except OSError:
            pass  # leftovers are removed by the next save or the next start

    def _committed(
        self, sid: str, st: _SidState, cap: _Captured, now: float, nbytes: int, t0: float
    ) -> None:
        st.persisted = True
        st.committed_seq = cap.seq
        st.last_cc, st.last_hdr, st.last_meta = cap.cc, cap.hdr, cap.meta
        st.last_persist_mono = now
        st.saved_pass_utc = self._pass_utc
        st.first_dirty_mono = None
        st.lag_warned = False
        st.failed = None
        st.backoff_s = 0.0
        save_s = time.perf_counter() - t0
        # Spacing, not backoff: the next save waits k x this one; force (drain) ignores it.
        st.next_try_mono = self.clock() + self.config.save_gap_factor * save_s
        with self._stats_lock:
            self.stats.flush_count += 1
            self.stats.last_ms = int(save_s * 1000)
            self.stats.last_bytes = nbytes

    def _fail(self, st: _SidState, exc: BaseException, now: float) -> None:
        if isinstance(exc, MemNetError):
            code = exc.code
        else:
            code = errno.errorcode.get(getattr(exc, "errno", None) or 0, "oserror")
        st.failed = code
        st.backoff_s = (
            BACKOFF_MIN_S if st.backoff_s <= 0 else min(BACKOFF_MAX_S, st.backoff_s * 2.0)
        )
        st.next_try_mono = now + st.backoff_s
        with self._stats_lock:
            self.stats.fail += 1
            self.stats.last_fail = code
        _log(f"@WRN: persist_failed|{code}|backoff_s={st.backoff_s:g}")

    # -- durable acknowledgement (issue #314) ------------------------------------------

    def sync_session(self, sid: str, after_seq: int, *, timeout: float = DURABLE_WAIT_S) -> None:
        """Return once ``sid``'s live base holds every write made before ``after_seq`` was read.

        The caller writes under the session lock, releases it, reads
        :meth:`current_seq`, then calls this. A capture with a larger seq was taken
        under the session lock after that write, so a committed base from such a
        capture holds it. Durable writes that wait together share one save (group
        commit). The save gap and failure backoff are skipped, as in a drain.

        Raises ``MemNetError("durable_failed", <code>)`` when that cannot be
        confirmed: ``timeout`` (the pass lock), ``oversize`` (above
        ``MEMNET_PERSIST_FULL_MAX_ROWS``), ``unsafe_sid``, ``session_gone`` (closed
        or replaced meanwhile), ``lock_busy``, or the save's own errno or code. The
        write stays applied in RAM either way, and the worker keeps trying as usual.
        """
        from memnet.registry import get_entry

        if sid_dir_name(sid) is None:
            raise MemNetError("durable_failed", "unsafe_sid")
        if not self._pass_lock.acquire(timeout=max(0.0, timeout)):
            raise MemNetError("durable_failed", "timeout")
        try:
            entry = get_entry(sid)
            if entry is None:
                raise MemNetError("durable_failed", "session_gone")
            st = self._states.get(sid)
            if st is None:
                st = self._states[sid] = self._adopt(sid, entry)
            elif st.entry is not entry:
                st = self._states[sid] = _SidState(entry=entry, gen=st.gen)
            if st.failed is None and st.has_base and st.committed_seq > after_seq:
                return  # a save captured after the write is already committed
            now = self.clock()
            try:
                rows = entry.store.row_count_non_law()
            except Exception:  # noqa: BLE001
                rows = 0
            if rows > self._full_limit(entry):
                self._save_oversize(sid, st, rows, now)
                raise MemNetError("durable_failed", SKIPPED_OVERSIZE)
            captured = self._capture(sid, st, block=True)
            if captured is None:
                code = "session_gone" if get_entry(sid) is not entry else "lock_busy"
                raise MemNetError("durable_failed", code)
            try:
                self._save(sid, st, captured, now)
            except Exception as exc:  # noqa: BLE001 - the same rule as run_pass
                self._fail(st, MemNetError("persist_internal", type(exc).__name__), now)
            if st.failed is not None or st.committed_seq != captured.seq:
                raise MemNetError("durable_failed", st.failed or "persist_internal")
            if get_entry(sid) is not entry:
                # Closed or replaced while the save ran: its live dir is not this base.
                raise MemNetError("durable_failed", "session_gone")
        finally:
            self._pass_lock.release()

    # -- removal --------------------------------------------------------------------

    def sync_removal(self, sid: str, *, timeout: float = DURABLE_WAIT_S) -> None:
        """Return once a closed session's live dir and op log are off disk (MN-REQ-20.1)."""
        if sid_dir_name(sid) is None:
            return
        if not self._pass_lock.acquire(timeout=max(0.0, timeout)):
            raise MemNetError("durable_failed", "timeout")
        try:
            self._remove_session(sid)
            if (self.config.live_dir / sid).is_dir():
                raise MemNetError("durable_failed", self.stats.last_fail)
            if self.config.live_dir.is_dir():
                self.io.sync_dir(self.config.live_dir, "remove")
        except OSError as exc:
            code = errno.errorcode.get(exc.errno or 0, "oserror")
            raise MemNetError("durable_failed", code) from exc
        finally:
            self._pass_lock.release()

    def _remove_session(self, sid: str) -> None:
        from memnet.registry import contains

        path = self.config.live_dir / sid
        if contains(sid):
            return  # re-registered since the scan: keep, the next pass persists it
        try:
            self._remove_dir(path)
            _remove_op_log(sid)
        except OSError as exc:
            with self._stats_lock:
                self.stats.fail += 1
                self.stats.last_fail = errno.errorcode.get(exc.errno or 0, "oserror")
            return  # retried next pass (state kept)
        self._states.pop(sid, None)
        with self._stats_lock:
            self.stats.removed += 1

    def _remove_dir(self, path: Path) -> None:
        """MANIFEST first (the dir stops being a valid live dir), then the rest."""
        if not path.is_dir():
            return
        self.io.unlink(path / MANIFEST_NAME)
        cleanup_dir(self.io, path, keep=set())
        try:
            self.io.rmdir(path)
        except OSError as exc:
            if exc.errno == errno.ENOTEMPTY:
                shutil.rmtree(path, ignore_errors=True)
            else:
                raise

    # -- STATE.json -----------------------------------------------------------------

    def _write_state(self, *, force: bool) -> None:
        now = self.clock()
        if not force and now - self._last_heartbeat < HEARTBEAT_MAX_S:
            return
        state = {
            "state_format": STATE_FORMAT,
            "serve_version": __version__,
            "started": self._started_utc,
            "heartbeat": self._pass_started_utc or _utc_stamp(),
            "complete": self._complete,
        }
        try:
            _atomic_json(self.io, self.config.live_dir / STATE_NAME, state, "state")
        except OSError as exc:
            with self._stats_lock:
                self.stats.fail += 1
                self.stats.last_fail = errno.errorcode.get(exc.errno or 0, "oserror")
            return
        self._last_heartbeat = now

    # -- status ---------------------------------------------------------------------

    def status_lines(self) -> list[str]:
        """The three ``@STAT: persist*`` lines (MN-REQ-06.20 (13)). Counts only, no sids."""
        now = self.clock()
        states = list(self._states.values())
        persisted = sum(1 for s in states if s.persisted and s.has_base)
        dirty_lags = [now - s.first_dirty_mono for s in states if s.first_dirty_mono is not None]
        lag_ms = int(max(dirty_lags) * 1000) if dirty_lags else 0
        alert = sum(1 for lag in dirty_lags if lag > LAG_ALERT_S)
        failed = sum(1 for s in states if s.failed)
        with self._stats_lock:
            st = self.stats
            flush = (
                f"@STAT: persist_flush|count|{st.flush_count}|last_ms|{st.last_ms}"
                f"|last_bytes|{st.last_bytes}|fail|{st.fail}|last_fail|{st.last_fail}"
            )
            health = (
                f"@STAT: persist_health|failed_sessions|{failed}|lag_alert|{alert}"
                f"|thread_restarts|{st.thread_restarts}|complete|{int(self._complete)}"
                f"|schema_drop|{st.schema_drop}"
            )
        return [
            f"@STAT: persist|mode|{self.config.mode}|sessions|{persisted}|dirty|{len(dirty_lags)}"
            f"|lag_ms_max|{lag_ms}|oversize|{self._oversize}|unsafe|{self._unsafe}",
            flush,
            health,
        ]


def _remove_op_log(sid: str) -> None:
    """Drop a departed session's op log; kept while an expire snapshot can bring it back."""
    from memnet import oplog
    from memnet.config import Caps
    from memnet.session import expire_snap_path

    try:
        snap = expire_snap_path(sid, Caps())
    except MemNetError:
        snap = None
    if snap is None or not snap.is_file():
        oplog.remove(sid)


# --- process wiring ---------------------------------------------------------------

_worker: PersistWorker | None = None
_signal_state: dict[str, Any] = {}
# sid -> (entry, gen, sha256) of each base restart restore loaded (upgrade.py).
_restored_from_live: dict[str, tuple[Any, int, str]] = {}


def note_restored_from_live(sid: str, entry: Any, gen: int, sha256: str) -> None:
    """Restart restore loaded ``entry`` from this base; the worker adopts it as current."""
    _restored_from_live[sid] = (entry, gen, sha256)


def restore_live_dir(state_root: Path) -> Path | None:
    """The live dir restart restore reads, or None (off, or an invalid persist config).

    An invalid config is left to :func:`start_from_env`, which stops the serve
    with config_conflict right after restore; restore then behaves as off.
    """
    try:
        config = load_config()
    except MemNetError:
        return None
    if not config.enabled:
        return None
    raw_dir = (os.environ.get(ENV_DIR) or "").strip()
    return Path(raw_dir) if raw_dir else state_root / "live"


def active_worker() -> PersistWorker | None:
    return _worker


def status_lines() -> list[str]:
    """``@STAT: persist*`` lines when the worker runs in this process; else none (off)."""
    worker = _worker
    return worker.status_lines() if worker is not None else []


def start_from_env() -> PersistWorker | None:
    """Serve start, after start-up restore. Off: returns None and does nothing at all."""
    global _worker
    try:
        config = load_config()
    except MemNetError as exc:
        _log(f"@ERR: {exc.code}|{exc.message}")
        raise SystemExit(2) from exc
    if not config.enabled:
        return None
    worker = PersistWorker(config)
    worker.start()
    _worker = worker
    return worker


def install_stop_handler(server: Any, worker: PersistWorker | None) -> bool:
    """SIGTERM / SIGINT drain (full only). Returns False when nothing was installed.

    The handler only starts a helper thread: quiesce the drain gate, wait for
    in-flight requests (MEMNET_UPGRADE_DRAIN_WAIT_S), flush_all, STATE
    heartbeat, then ``server.shutdown()``. A second signal exits at once.
    """
    if worker is None or threading.current_thread() is not threading.main_thread():
        return False

    def _drain() -> None:
        from memnet.upgrade import _drain_wait_s, _retry_after_s, drain_gate

        try:
            drain_gate.enter_quiesce(_retry_after_s())
            idle = drain_gate.wait_idle(_drain_wait_s())
            if not idle:
                _log("@WRN: persist_drain|inflight_timeout")
            worker.flush_all()
            _log("@STAT: persist_drain|flushed")
        finally:
            server.shutdown()

    def _handler(signum: int, _frame: Any) -> None:
        if _signal_state.get("draining"):
            os._exit(128 + signum)
        _signal_state["draining"] = True
        threading.Thread(target=_drain, name="memnet-persist-drain", daemon=True).start()

    signal.signal(signal.SIGTERM, _handler)
    signal.signal(signal.SIGINT, _handler)
    return True


def reset_for_test() -> None:
    """Stop and forget the process worker (tests)."""
    global _worker
    if _worker is not None:
        _worker.stop(5.0)
    _worker = None
    _signal_state.clear()
    _restored_from_live.clear()
