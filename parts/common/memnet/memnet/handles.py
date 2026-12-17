"""Opaque node handles (MN-REQ-14.7 slice), kept for PROXY follow.

``handle_for`` keys a node or edge by HMAC of its nickname (else hid) under the
session id, so a handle is opaque, stable while the nickname lives and never
resolves in another session. ``query follow`` takes a handle beside a nickname.
"""

from __future__ import annotations

import base64
import hashlib
import hmac

from memnet.exceptions import MemNetError
from memnet.mem_store import MemStore
from memnet.models import Record

HANDLE_PREFIX = "h_"
HANDLE_LEN = 26  # base32 characters after the prefix


def _real_key(rec: Record) -> str:
    return rec.fields.get("id") or rec.hid


def handle_for(session_id: str, rec: Record, kind: str) -> str:
    """Opaque handle for ``rec`` (``kind`` "node" or "edge") in ``session_id``."""
    msg = f"{kind}:".encode() + _real_key(rec).encode("utf-8")
    mac = hmac.new(session_id.encode("utf-8"), msg, hashlib.sha256).digest()
    return HANDLE_PREFIX + base64.b32encode(mac).decode("ascii").rstrip("=").lower()[:HANDLE_LEN]


def is_handle(token: str) -> bool:
    return token.startswith(HANDLE_PREFIX)


def resolve_handle(store: MemStore, session_id: str, handle: str) -> Record:
    """The live node whose handle is ``handle``; else ``stale_handle`` (no id echoed)."""
    hits = [
        r
        for r in store._by_hid.values()
        if r.tag != "EDG" and handle_for(session_id, r, "node") == handle
    ]
    if not hits:
        raise MemNetError("stale_handle", f"handle {handle} names no live node in this session")
    if len(hits) > 1:
        raise MemNetError("cue_conflict", f"handle {handle} matches {len(hits)} nodes")
    return hits[0]
