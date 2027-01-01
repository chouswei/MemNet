"""Opaque paging cursor (issue #247 item 4; pin-map cue lists, #376).

A cursor is ``c_`` plus lowercase base32 of a small payload and a MAC. The
payload holds a format version, the query kind, the resume position (a row
count into this result, never an id or an id's order), the store change counter,
the op-log revision read (version 2, MN-REQ-20.5) and a fingerprint of the query
parameters. The MAC is HMAC-SHA256 under the session id, so a cursor is forged
or foreign only if the MAC fails: it never resolves in another session. The page
size (pin-map ``max_rows``) is not in the fingerprint, so it may change between
pages.

Refusals: ``bad_cursor`` (malformed, forged, foreign session or other query
kind), ``cursor_mismatch`` (query parameters differ) and ``stale_cursor``.

A token with a revision stays usable across writes, restart and restore: the next
page is read as of that revision (:mod:`memnet.as_of`; ``rev_unavailable`` when it
cannot be replayed). A token without one (version 1, or persist off) is
``stale_cursor`` once the store changed; reads do not change it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import NamedTuple

from memnet.exceptions import MemNetError
from memnet.mem_store import MemStore

CURSOR_PREFIX = "c_"
CURSOR_VERSION = "2"
_FIELDS = {"1": 5, CURSOR_VERSION: 6}  # payload fields per accepted version
_MAC_LEN = 12  # bytes kept from the HMAC-SHA256 digest
_FP_LEN = 16  # hex characters of the parameter fingerprint


class _Token(NamedTuple):
    kind: str
    offset: int
    count: int
    rev: int | None
    fp: str


def fingerprint(query: str, /, **params: object) -> str:
    """Short digest of the query parameters a cursor is bound to."""
    text = json.dumps([query, params], sort_keys=True, default=str, ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:_FP_LEN]


def _mac(session_id: str, body: bytes) -> bytes:
    key = session_id.encode("utf-8")
    return hmac.new(key, b"cursor:" + body, hashlib.sha256).digest()[:_MAC_LEN]


def encode_cursor(
    session_id: str,
    kind: str,
    fp: str,
    change_count: int,
    offset: int,
    *,
    rev: int | None = None,
) -> str:
    """A version 2 token. ``rev`` is the op-log revision read; None without an op log."""
    stamp = "-" if rev is None else str(rev)
    fields = (CURSOR_VERSION, kind, str(offset), str(change_count), stamp, fp)
    body = "|".join(fields).encode("utf-8")
    raw = base64.b32encode(body + _mac(session_id, body)).decode("ascii")
    return CURSOR_PREFIX + raw.rstrip("=").lower()


def _bad(why: str) -> MemNetError:
    return MemNetError("bad_cursor", f"cursor is not valid: {why}")


def _parse(session_id: str, token: str) -> _Token:
    """The payload of a token this session issued (version 1 or 2); else ``bad_cursor``."""
    if not token.startswith(CURSOR_PREFIX) or len(token) == len(CURSOR_PREFIX):
        raise _bad("not a cursor")
    text = token[len(CURSOR_PREFIX) :].upper()
    try:
        raw = base64.b32decode(text + "=" * (-len(text) % 8))
    except ValueError as exc:
        raise _bad("not a cursor") from exc
    if len(raw) <= _MAC_LEN:
        raise _bad("too short")
    body, mac = raw[:-_MAC_LEN], raw[-_MAC_LEN:]
    if not hmac.compare_digest(mac, _mac(session_id, body)):
        raise _bad("not issued by this session")
    parts = body.decode("utf-8", errors="replace").split("|")
    if _FIELDS.get(parts[0]) != len(parts):
        raise _bad("unreadable")
    try:
        offset, count = int(parts[2]), int(parts[3])
        rev = None if len(parts) == 5 or parts[4] == "-" else int(parts[4])
    except ValueError as exc:
        raise _bad("unreadable") from exc
    return _Token(parts[1], offset, count, rev, parts[-1])


def cursor_kind(session_id: str, token: str) -> str:
    """The query kind a token was issued for; ``bad_cursor`` if it is not one.

    pin-map issues two kinds: ``pin_map`` (a cue list page) and ``pin_map_walk``
    (a neighbourhood page, #438). The caller decodes with the kind returned.
    """
    return _parse(session_id, token).kind


def cursor_position(session_id: str, token: str) -> tuple[int | None, int]:
    """The revision (None: none) and change counter a token was issued at."""
    got = _parse(session_id, token)
    return got.rev, got.count


def decode_cursor(
    session_id: str,
    token: str,
    kind: str,
    fp: str,
    store: MemStore,
    *,
    rev: int | None = None,
) -> int:
    """Resume offset for ``token``, or raise bad_cursor / cursor_mismatch / stale_cursor.

    ``rev`` is the revision ``store`` holds. A token with a revision resumes on that
    revision whatever was written since (MN-REQ-20.5); one without resumes only
    while the store is unchanged.
    """
    got = _parse(session_id, token)
    if got.kind != kind or got.offset < 0:
        raise _bad("not a cursor for this query")
    if got.fp != fp:
        raise MemNetError(
            "cursor_mismatch", "query parameters differ from the cursor's; restart without it"
        )
    stale = got.count != store.change_count if got.rev is None else got.rev != rev
    if stale:
        raise MemNetError(
            "stale_cursor", "the session changed since this cursor was issued; restart the query"
        )
    return got.offset
