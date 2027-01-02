"""Environment-overridable limits and paths."""

from __future__ import annotations

import os
import re
from pathlib import Path

from memnet.exceptions import MemNetError

RESERVED_TAGS = frozenset({"SESSION", "ERR", "WRN", "STAT", "REL", "DEL"})
ORPHAN_EXEMPT_TAGS = frozenset({"CFG", "SYS", "PLR", "PROXY"})
RECYCLE_INACTIVE = frozenset({"delete_on_settle", "delete_on_expire"})
ID_PATTERN = r"^[A-Za-z0-9_.-]+$"
# The one relation-name rule for every write path: lowerCamel (inFile), UPPER_SNAKE
# (HAS_FACT), Mixed_1. Accepted names are then folded to one standard spelling by
# ``standard_relation``; stored, saved and returned names are always standard.
RELATION_BODY = r"[A-Za-z][A-Za-z0-9_]*"
RELATION_PATTERN = rf"^{RELATION_BODY}$"
RELATION_RE = re.compile(RELATION_PATTERN)
# Saved-snapshot check stays strict lowerCamel (unchanged since 0.19.x).
SNAPSHOT_RELATION_PATTERN = r"^[a-z][a-zA-Z0-9_]*$"
_SNAPSHOT_RELATION_RE = re.compile(SNAPSHOT_RELATION_PATTERN)
_UPPER_SNAKE_RE = re.compile(r"[A-Z][A-Z0-9_]*")


def validate_relation(name: str) -> None:
    """Single relation-name check for write, restore and seed loaders."""
    if not RELATION_RE.fullmatch(name):
        raise MemNetError(
            "invalid_relation",
            f"relation {name!r} must match {RELATION_PATTERN}",
        )


def standard_relation(name: str) -> str:
    """Fold a relation name to its standard spelling (the one normalization point).

    All upper case -> lowerCamel (HAS_FACT -> hasFact); any other name keeps its
    spelling but a leading capital is lowered (Mixed_1 -> mixed_1). Names that are
    not valid relation names are returned unchanged for ``validate_relation``.
    """
    if not name or not RELATION_RE.fullmatch(name):
        return name
    if _UPPER_SNAKE_RE.fullmatch(name):
        head, *rest = [p for p in name.lower().split("_") if p]
        return head + "".join(p[0].upper() + p[1:] for p in rest)
    return name[0].lower() + name[1:]


def normalize_relation(name: str) -> str:
    """Validate then fold: the entry point for write paths."""
    validate_relation(name)
    return standard_relation(name)


def validate_snapshot_relation(name: str) -> None:
    """Strict check for names written to a snapshot (standard names only)."""
    if not _SNAPSHOT_RELATION_RE.fullmatch(name):
        raise MemNetError(
            "invalid_relation",
            f"relation {name!r} must match {SNAPSHOT_RELATION_PATTERN}",
        )


MAX_WRN_PER_CALL = 12

# Session byte budget default (MN-REQ-14.10): 5,000 rows x 32,768 B. A deliberate
# cap, not a floor: 5,000 lines at the 135,168 B line cap could exceed it.
DEFAULT_MAX_SESSION_BYTES = 163_840_000
DEFAULT_QUERY_MAX_ROWS = 50
# Largest max_rows a pin_map caller may ask for (MN-REQ-04.16): the gql_read LIMIT bound.
MAX_QUERY_MAX_ROWS = 500
DEFAULT_QUERY_DEPTH = 2
# 0.11 session outline: Browser-style LIMIT k exemplars per kind (one hard LIMIT).
OUTLINE_EXEMPLAR_LIMIT = 3


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Caps:
    """Process resource and query caps.

    Concurrent named sessions default to 1024 (``MEMNET_MAX_SESSIONS``).
    """

    max_rows: int
    max_rows_raised: int
    max_relations: int
    max_tags: int
    max_fields: int
    max_value_bytes: int
    max_line_bytes: int
    max_session_bytes: int
    max_batch_lines: int
    max_sessions: int
    max_depth: int
    max_fanout: int
    lock_timeout_ms: int
    # CapsPolicy ACL TARGET flags — engineAclShipped matches live gates
    acl_who_check: bool
    acl_pin_map_vs_mutate: bool
    acl_worker_write_scope_hard_reject: bool
    acl_optional_bind_match: bool
    engine_acl_shipped: bool
    acl_default_enabled: bool

    def __init__(self) -> None:
        self.max_rows = _env_int("MEMNET_MAX_ROWS", 5000)
        # MN-REQ-14.5 / MN-REQ-20.6: ceiling for sessions that opt in. Unset = 10000;
        # at or below MEMNET_MAX_ROWS the opt-in is off.
        self.max_rows_raised = _env_int("MEMNET_MAX_ROWS_RAISED", 10000)
        self.max_relations = _env_int("MEMNET_MAX_RELATIONS", 200)
        self.max_tags = _env_int("MEMNET_MAX_TAGS", 64)
        self.max_fields = _env_int("MEMNET_MAX_FIELDS", 64)
        self.max_value_bytes = _env_int("MEMNET_MAX_VALUE_BYTES", 32768)
        self.max_line_bytes = _env_int("MEMNET_MAX_LINE_BYTES", 135168)
        self.max_session_bytes = _env_int("MEMNET_MAX_SESSION_BYTES", DEFAULT_MAX_SESSION_BYTES)
        self.max_batch_lines = _env_int("MEMNET_MAX_BATCH_LINES", 1000)
        self.max_sessions = _env_int("MEMNET_MAX_SESSIONS", 1024)
        self.max_depth = _env_int("MEMNET_MAX_DEPTH", 4)
        self.max_fanout = _env_int("MEMNET_MAX_FANOUT", 256)
        self.lock_timeout_ms = _env_int("MEMNET_LOCK_TIMEOUT_MS", 2000)
        # Honest shipped ACL cut (who / pin_map-vs-mutate / scope / bind)
        self.acl_who_check = True
        self.acl_pin_map_vs_mutate = True
        self.acl_worker_write_scope_hard_reject = True
        self.acl_optional_bind_match = True
        self.engine_acl_shipped = True
        # Optional force-enable ACL on newly opened sessions
        self.acl_default_enabled = _env_bool("MEMNET_ACL", False)
        self.save_on_expire = save_on_expire()
        self.expire_snapshot_dir = expire_snapshot_dir()
        # MN-REQ-06.27: the shared store's serve, when this node is not the store node.
        self.expire_store_remote = expire_store_remote()
        self.reload_expired = reload_expired_on_use()
        self.expire_snapshot_max_files, self.expire_snapshot_max_bytes = expire_snapshot_limits()


def raise_enabled(caps: Caps) -> bool:
    """True when the raised row ceiling is set above the process cap (MN-REQ-14.5)."""
    return caps.max_rows_raised > caps.max_rows


def effective_max_rows(caps: Caps, row_cap: int | None, rows_raised: bool) -> int:
    """The row cap in force (MN-REQ-05.6, MN-REQ-14.5). The one helper every path uses.

    An opted-in session runs under the raised ceiling; every other session under
    MEMNET_MAX_ROWS. A session override only tightens either.
    """
    ceiling = caps.max_rows_raised if rows_raised and raise_enabled(caps) else caps.max_rows
    return ceiling if row_cap is None else min(row_cap, ceiling)


DEFAULT_SERVE_MAX_FRAME_BYTES = 4 * 1024 * 1024  # 4 MiB


def serve_host() -> str:
    return os.environ.get("MEMNET_SERVE_HOST", "127.0.0.1")


def serve_port() -> int:
    return _env_int("MEMNET_SERVE_PORT", 18765)


def serve_max_frame_bytes() -> int:
    return _env_int("MEMNET_SERVE_MAX_FRAME_BYTES", DEFAULT_SERVE_MAX_FRAME_BYTES)


def request_log_path() -> str | None:
    """JSONL request log file for ``memnet serve``. Env ``MEMNET_REQUEST_LOG``; off if unset."""
    raw = os.environ.get("MEMNET_REQUEST_LOG", "").strip()
    return raw or None


def request_log_max_bytes() -> int:
    return _env_int("MEMNET_REQUEST_LOG_MAX_BYTES", 10 * 1024 * 1024)


def request_log_backups() -> int:
    return _env_int("MEMNET_REQUEST_LOG_BACKUPS", 3)


def serve_allow_remote() -> bool:
    raw = os.environ.get("MEMNET_SERVE_ALLOW_REMOTE", "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def examples_dir() -> Path:
    return Path(__file__).resolve().parent / "examples"


def default_ttl_minutes() -> int:
    return _env_int("MEMNET_SESSION_TTL_MINUTES", 60)


def save_on_expire() -> bool:
    """TTL-expire ``session_save`` is on unless ``MEMNET_SAVE_ON_EXPIRE`` is falsy (MN-REQ-01.3)."""
    return _env_bool("MEMNET_SAVE_ON_EXPIRE", True)


def reload_expired_on_use() -> bool:
    """``MEMNET_RELOAD_EXPIRED``: a use of an expired id loads its expire snapshot first.

    Off by default (issue #314). On: a read or write on an id whose
    ``{expire dir}/{sid}.snap`` exists loads it under the same id (as
    ``session load --session``) instead of refusing ``session_expired|snap_available``,
    and ``session close`` removes that file so a closed session stays closed.
    """
    return _env_bool("MEMNET_RELOAD_EXPIRED", False)


def state_dir() -> Path:
    """``MEMNET_STATE_DIR``, else ``~/.local/state/memnet`` (upgrade sets, live persist)."""
    raw = (os.environ.get("MEMNET_STATE_DIR") or "").strip()
    if raw:
        return Path(raw)
    return Path.home() / ".local" / "state" / "memnet"


# Under the state dir: where expire snapshots go when save-on-expire is on and no
# snapshot dir is set (issue #314; before, such a session was dropped unsaved).
DEFAULT_EXPIRE_SNAPSHOT_SUBDIR = "expire-snapshots"


def _named_expire_snapshot_dir() -> str:
    """The snapshot dir the operator named, or ``""``. Two different paths refuse."""
    primary = (os.environ.get("MEMNET_EXPIRE_SNAPSHOT_DIR") or "").strip()
    alias = (os.environ.get("MEMNET_SNAPSHOT_DIR") or "").strip()
    if primary and alias and os.path.realpath(primary) != os.path.realpath(alias):
        raise MemNetError(
            "config_conflict",
            "MEMNET_EXPIRE_SNAPSHOT_DIR and MEMNET_SNAPSHOT_DIR name different directories",
        )
    return primary or alias


# MN-REQ-06.27: one expired-session store per deployment. A cluster node declares it.
ENV_EXPIRE_STORE_NODE = "MEMNET_EXPIRE_STORE_NODE"
ENV_EXPIRE_STORE_REMOTE = "MEMNET_EXPIRE_STORE_REMOTE"
ENV_EXPIRE_STORE_TOKEN = "MEMNET_EXPIRE_STORE_TOKEN"
ENV_EXPIRE_STORE_CLUSTER = "MEMNET_EXPIRE_STORE_CLUSTER"


def expire_store_node() -> bool:
    """``MEMNET_EXPIRE_STORE_NODE``: this serve holds the one store and answers for it."""
    return _env_bool(ENV_EXPIRE_STORE_NODE, False)


def expire_store_cluster() -> bool:
    """``MEMNET_EXPIRE_STORE_CLUSTER``: a cluster node. The single-node default is no store."""
    return _env_bool(ENV_EXPIRE_STORE_CLUSTER, False)


def expire_store_token() -> str | None:
    raw = (os.environ.get(ENV_EXPIRE_STORE_TOKEN) or "").strip()
    return raw or None


def _expire_store_remote_raw() -> str:
    return (os.environ.get(ENV_EXPIRE_STORE_REMOTE) or "").strip()


def expire_store_remote() -> tuple[str, int] | None:
    """``MEMNET_EXPIRE_STORE_REMOTE=host:port``: the store node's serve. None when unset."""
    raw = _expire_store_remote_raw()
    if not raw:
        return None
    host, sep, port_s = raw.rpartition(":")
    try:
        port = int(port_s)
    except ValueError:
        port = 0
    if not sep or not host or not 0 < port < 65536:
        raise MemNetError("config_conflict", f"{ENV_EXPIRE_STORE_REMOTE} must be host:port")
    return host, port


def check_expire_store_declaration() -> None:
    """Refuse a deployment that declares no store, or two (MN-REQ-06.27.4, 06.27.5).

    Messages name settings, never a path. Single node: no flag set, the local dir (or the
    #314 default under save-on-expire) is the store. Cluster: exactly one of
    ``MEMNET_EXPIRE_STORE_NODE`` (with the dir) or ``MEMNET_EXPIRE_STORE_REMOTE``.
    """
    remote = _expire_store_remote_raw()
    node = expire_store_node()
    named = _named_expire_snapshot_dir()
    if remote and (node or named):
        raise MemNetError(
            "config_conflict",
            f"{ENV_EXPIRE_STORE_REMOTE} and a local store ({ENV_EXPIRE_STORE_NODE}, "
            "MEMNET_EXPIRE_SNAPSHOT_DIR) name two different stores",
        )
    if node and not named:
        raise MemNetError(
            "expire_store_undeclared",
            f"{ENV_EXPIRE_STORE_NODE} needs MEMNET_EXPIRE_SNAPSHOT_DIR",
            exit_code=2,
        )
    if expire_store_cluster() and not (remote or node):
        raise MemNetError(
            "expire_store_undeclared",
            f"cluster node: set {ENV_EXPIRE_STORE_REMOTE} (or {ENV_EXPIRE_STORE_NODE} "
            "with MEMNET_EXPIRE_SNAPSHOT_DIR on the store node)",
            exit_code=2,
        )
    if (remote or node) and expire_store_token() is None:
        raise MemNetError("config_conflict", f"{ENV_EXPIRE_STORE_TOKEN} must be set")
    expire_store_remote()  # a malformed host:port refuses here


def expire_snapshot_dir(*, save_on: bool | None = None) -> Path | None:
    """Snapshot directory: expire-save, cap eviction and session load by sid (MN-REQ-05.5).

    ``MEMNET_EXPIRE_SNAPSHOT_DIR``, read whether or not save-on-expire is on. The
    neutral alias ``MEMNET_SNAPSHOT_DIR`` may name the same directory. Two different
    paths refuse with ``config_conflict``; the message names neither path. With
    neither set and save-on-expire on, ``<state dir>/expire-snapshots``, so an
    expiring session is never dropped for want of a directory.

    This is the one place that fallback is decided (#326). ``save_on`` is whether
    save-on-expire is on; ``None`` reads ``MEMNET_SAVE_ON_EXPIRE``. A caller that
    already knows it is on (its ``Caps`` say so) passes ``True``.
    """
    check_expire_store_declaration()
    if _expire_store_remote_raw():
        return None  # the store is another node's: no per-node directory, no fallback
    raw = _named_expire_snapshot_dir()
    if raw:
        return Path(raw)
    if save_on is None:
        save_on = save_on_expire()
    if save_on:
        return state_dir() / DEFAULT_EXPIRE_SNAPSHOT_SUBDIR
    return None


# Issue #322: a bound on the expire-snapshot folder. The default applies only to the
# fallback folder above; a folder the operator set has no bound unless one is set.
ENV_EXPIRE_SNAPSHOT_MAX_FILES = "MEMNET_EXPIRE_SNAPSHOT_MAX_FILES"
ENV_EXPIRE_SNAPSHOT_MAX_BYTES = "MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES"
DEFAULT_EXPIRE_SNAPSHOT_MAX_FILES = 100000
DEFAULT_EXPIRE_SNAPSHOT_MAX_BYTES = 10 * 1024**3  # 10 GiB


def _expire_limit(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = -1
    if value < 0:
        raise MemNetError("config_conflict", f"{name} must be a whole number, 0 or more")
    return value


def expire_snapshot_dir_is_default() -> bool:
    """True when the snapshot dir is the ``<state dir>/expire-snapshots`` fallback."""
    return (
        not _named_expire_snapshot_dir()
        and not _expire_store_remote_raw()
        and not expire_store_cluster()
        and save_on_expire()
    )


def expire_snapshot_limits() -> tuple[int, int]:
    """``(max_files, max_bytes)`` for the expire-snapshot folder; 0 means no bound.

    ``MEMNET_EXPIRE_SNAPSHOT_MAX_FILES`` / ``MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES`` apply to
    whichever folder is in effect. Unset, the fallback folder gets 100000 files and
    10 GiB, and a folder the operator named gets no bound, so nothing they keep there
    is deleted unless they ask. A negative or non-integer value refuses
    ``config_conflict``.
    """
    fallback = expire_snapshot_dir_is_default()
    files = _expire_limit(
        ENV_EXPIRE_SNAPSHOT_MAX_FILES, DEFAULT_EXPIRE_SNAPSHOT_MAX_FILES if fallback else 0
    )
    size = _expire_limit(
        ENV_EXPIRE_SNAPSHOT_MAX_BYTES, DEFAULT_EXPIRE_SNAPSHOT_MAX_BYTES if fallback else 0
    )
    return files, size


def expire_save_status() -> dict[str, bool]:
    """Booleans for ``serve_status``. Path is redacted (dir set or not)."""
    return {
        "save_on_expire": save_on_expire(),
        "expire_snapshot_dir_set": expire_snapshot_dir() is not None
        or expire_store_remote() is not None,
    }
