"""The one expired-session store of a deployment (MN-REQ-06.27).

Every node's expire-save and evict-save land in one store, and any node recalls from
it. The store node's serve is the only process that reads or writes the store
directory (06.27.1). Another node reaches it with the ``expire_store`` request on the
serve's TCP wire, authenticated by ``MEMNET_EXPIRE_STORE_TOKEN``. No mount, no
per-node fallback, no dual write: a store that cannot be reached is a loud error
(06.27.3).

Ops: ``put`` (write a snapshot), ``exists``, ``claim`` (atomically take the file out of
the store and return its text, so two nodes never recall one session), ``commit``
(drop the claimed copy after the load) and ``release`` (put it back when the load
failed). A claimed copy waits as ``{sid}.snap.claim`` until committed or released.
"""

from __future__ import annotations

import hmac
import os
import threading
from pathlib import Path
from typing import Any

from memnet.atomic_file import atomic_write_bytes, remove_orphan_tmps
from memnet.config import Caps, expire_snapshot_dir, expire_store_node, expire_store_token
from memnet.exceptions import MemNetError

FIELD = "expire_store"
CLAIM_SUFFIX = ".claim"
ERR_UNREACHABLE = "expire_store_unreachable"
ERR_DENIED = "expire_store_denied"
ERR_NOT_NODE = "expire_store_not_node"
_STORE_TIMEOUT_S = 30.0
_node_lock = threading.Lock()


# --- client side: a node that is not the store node --------------------------------


def _remote_call(
    remote: tuple[str, int], op: str, sid: str, text: str | None = None
) -> dict[str, Any]:
    """One store request. Raises ``expire_store_unreachable`` when the store node is down."""
    from memnet.serve_pool import POOL

    token = expire_store_token()
    if token is None:
        raise MemNetError(ERR_UNREACHABLE, "MEMNET_EXPIRE_STORE_TOKEN unset", exit_code=2)
    payload: dict[str, Any] = {FIELD: {"op": op, "sid": sid}, "store_token": token}
    if text is not None:
        payload[FIELD]["text"] = text
    try:
        reply = POOL.send(remote[0], remote[1], payload, _STORE_TIMEOUT_S, retry_s=0.0)
    except (OSError, ValueError):
        raise MemNetError(
            ERR_UNREACHABLE, "store node is down or unreachable", exit_code=2
        ) from None
    if not isinstance(reply, dict):
        raise MemNetError(ERR_UNREACHABLE, "store node sent a bad reply", exit_code=2)
    if reply.get("exit_code") != 0:
        err = str(reply.get("stderr") or "").strip().removeprefix("@ERR:").strip()
        code, _, detail = err.partition("|")
        raise MemNetError(code or ERR_UNREACHABLE, detail or "store refused", exit_code=2)
    return reply


def remote_put(remote: tuple[str, int], sid: str, text: str) -> None:
    _remote_call(remote, "put", sid, text)


def remote_exists(remote: tuple[str, int], sid: str) -> bool:
    return str(_remote_call(remote, "exists", sid).get("stdout", "")).strip() == "1"


def remote_claim(remote: tuple[str, int], sid: str) -> str:
    return str(_remote_call(remote, "claim", sid).get("stdout", ""))


def remote_commit(remote: tuple[str, int], sid: str) -> None:
    _remote_call(remote, "commit", sid)


def remote_release(remote: tuple[str, int], sid: str) -> None:
    _remote_call(remote, "release", sid)


# --- store node side ----------------------------------------------------------------


def _err(code: str, detail: str) -> dict[str, Any]:
    return {"exit_code": 2, "stdout": "", "stderr": f"@ERR: {code}|{detail}\n"}


def _ok(stdout: str = "") -> dict[str, Any]:
    return {"exit_code": 0, "stdout": stdout, "stderr": ""}


def handle_store_request(payload: dict[str, Any]) -> dict[str, Any]:
    """Answer one ``expire_store`` request. Only a store node (MEMNET_EXPIRE_STORE_NODE) does."""
    configured = expire_store_token()
    if not expire_store_node() or configured is None:
        return _err(ERR_NOT_NODE, "this serve is not the store node")
    presented = payload.get("store_token")
    if not isinstance(presented, str) or not hmac.compare_digest(presented, configured):
        return _err(ERR_DENIED, "token mismatch")
    body = payload.get(FIELD)
    if not isinstance(body, dict):
        return _err("bad_request", "expire_store must be an object")
    op, sid, text = body.get("op"), body.get("sid"), body.get("text")
    from memnet.session import expire_snap_filename, prune_expire_snaps

    name = expire_snap_filename(sid) if isinstance(sid, str) else None
    dest_dir = expire_snapshot_dir()
    if name is None or dest_dir is None:
        return _err("bad_request", "unsafe session id")
    path = dest_dir / name
    claim = path.with_name(name + CLAIM_SUFFIX)
    try:
        with _node_lock:
            if op == "put":
                if not isinstance(text, str) or not text:
                    return _err("bad_request", "text must be a non-empty string")
                dest_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
                remove_orphan_tmps(path)
                atomic_write_bytes(path, text.encode("utf-8"))
                prune_expire_snaps(dest_dir, path, Caps())
                return _ok()
            if op == "exists":
                return _ok("1" if path.is_file() else "0")
            if op == "claim":
                if not path.is_file():
                    return _err("snapshot_not_found", "expire_snap")
                os.replace(path, claim)
                try:
                    return _ok(claim.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError):
                    os.replace(claim, path)
                    return _err("snapshot_io_error", "expire_snap")
            if op == "commit":
                claim.unlink(missing_ok=True)
                return _ok()
            if op == "release":
                if claim.is_file() and not path.exists():
                    os.replace(claim, path)
                return _ok()
    except OSError as exc:
        return _err("snapshot_unsaveable", f"store I/O: {type(exc).__name__}")
    return _err("bad_request", "unknown expire_store op")


def store_dir_ready() -> Path | None:
    """Store node startup: make the directory (0700) so the first put finds it."""
    dest = expire_snapshot_dir()
    if dest is not None and expire_store_node():
        try:
            dest.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError:
            pass
    return dest
