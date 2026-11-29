"""Per-verb usage counters (MN-REQ-06.21). Process-lifetime, in memory, counts only.

One record per op (the request-log op family; a word that is not a known command
counts as ``other``). ``record`` runs once per request: from ``request_log.finish``
on ``memnet serve``, from ``run_argv`` only when no request trace is active. Rows
touched per request ride a ContextVar; the store and the read replies add to it.
Never holds session ids, payload text or paths.
"""

from __future__ import annotations

import contextvars
import threading
from typing import Any

_LIMITS = (1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000)
BUCKET_KEYS = (*(f"le_{n}" for n in _LIMITS), "gt_5000")
OTHER = "other"
_ENVELOPE_OPS = frozenset({"admin_usage", "upgrade_prepare", "checkpoint", "--version"})


class _Op:
    __slots__ = ("n", "errors", "rows", "buckets")

    def __init__(self) -> None:
        self.n = 0
        self.errors = 0
        self.rows: int | None = None
        self.buckets = [0] * len(BUCKET_KEYS)


_lock = threading.Lock()
_ops: dict[str, _Op] = {}
_known: frozenset[str] | None = None


def _known_ops() -> frozenset[str]:
    """Command words of the CLI (``mutate``, ``session save``, ...), built once."""
    global _known
    if _known is not None:
        return _known
    names = set(_ENVELOPE_OPS)
    try:
        from memnet.in_process_engine import cli_command

        for name, cmd in getattr(cli_command(), "commands", {}).items():
            names.add(name)
            for sub in getattr(cmd, "commands", {}) or {}:
                names.add(f"{name} {sub}")
    except Exception:  # noqa: BLE001 — counting must not break a request; retry next time
        return frozenset(names)
    _known = frozenset(names)
    return _known


def _bucket(server_ms: float) -> int:
    for i, limit in enumerate(_LIMITS):
        if server_ms <= limit:
            return i
    return len(_LIMITS)


def record(op: str | None, outcome: str, server_ms: float, rows: int | None) -> None:
    """Count one finished request. ``rows`` is None when the request did not measure it."""
    key = op if op is not None and op in _known_ops() else OTHER
    idx = _bucket(server_ms)
    with _lock:
        rec = _ops.get(key)
        if rec is None:
            rec = _ops[key] = _Op()
        rec.n += 1
        if outcome != "ok":
            rec.errors += 1
        if rows is not None:
            rec.rows = rows if rec.rows is None else rec.rows + rows
        rec.buckets[idx] += 1


def snapshot() -> dict[str, Any]:
    """The ``verbs`` object: totals and per-op records since process start."""
    with _lock:
        ops = {
            k: {
                "n": r.n,
                "errors": r.errors,
                "rows_touched": r.rows,
                "server_ms_buckets": dict(zip(BUCKET_KEYS, r.buckets, strict=True)),
            }
            for k, r in sorted(_ops.items())
        }
    measured = [r["rows_touched"] for r in ops.values() if r["rows_touched"] is not None]
    return {
        "since": "process_start",
        "n": sum(r["n"] for r in ops.values()),
        "errors": sum(r["errors"] for r in ops.values()),
        "rows_touched": sum(measured) if measured else None,
        "ops": ops,
    }


def reset() -> None:
    """Test helper: drop every count."""
    with _lock:
        _ops.clear()


# ----- rows touched in the current request -----


class _Rows:
    __slots__ = ("writes", "reads")

    def __init__(self) -> None:
        self.writes: int | None = None
        self.reads: int | None = None


_rows: contextvars.ContextVar[_Rows | None] = contextvars.ContextVar(
    "memnet_rows_touched", default=None
)


def begin_rows() -> contextvars.Token[_Rows | None]:
    return _rows.set(_Rows())


def take_rows(token: contextvars.Token[_Rows | None] | None = None) -> int | None:
    """Rows touched so far, then stop counting. None when no hook ran (unmeasured).

    max(writes, reads): a record written and then shown in the reply counts once.
    """
    cur = _rows.get()
    if token is not None:
        _rows.reset(token)
    else:
        _rows.set(None)
    if cur is None or (cur.writes is None and cur.reads is None):
        return None
    return max(cur.writes or 0, cur.reads or 0)


def touch_write(n: int = 1) -> None:
    cur = _rows.get()
    if cur is not None:
        cur.writes = n if cur.writes is None else cur.writes + n


def touch_read(n: int) -> None:
    cur = _rows.get()
    if cur is not None:
        cur.reads = n if cur.reads is None else cur.reads + n
