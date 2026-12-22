"""Cross-session walk (#442, MN-REQ-15.1): a pin_map that follows cross-session links.

Opt-in. ``query pin-map --cross-hops N`` (MCP ``pin_map(cross_hops=N)``) reads
the neighbourhood as usual, then follows the cross-session links found in it,
up to ``N`` session hops (0 to ``CROSS_HOPS_MAX``). Without the flag the reply
is unchanged.

Links. A link is one of:

- a ``PROXY`` node: the node ``target`` in ``target_session`` (as
  ``query follow`` resolves it: nickname, node handle or hid);
- a catalog locator: a node with a ``session`` field (a session id) and a
  ``qname`` or ``requirementId`` field (#168). The target is the one node of
  that session whose field holds the same value;
- a bare ``session`` field with neither: a whole session, never followed
  (reason ``no_target``). The strata read for it is a ``pin_map`` on that
  session (docs/extras/memnet-session-strata.md).

Each followed link adds one section, ``## CrossSession hop=H kind=K
session=S target=T``, with the target node's neighbourhood (same ``depth``,
``relations`` and ``dir``; no LAW rows; ``view`` applies to the first read
only). Links not followed are listed ``@FRONTIER: kind|session|target|reason``
with reason ``hop_bound``, ``no_target``, ``not_reachable`` (not in this
process, or the caller may not read it, or another product's session: never
a confirmed delete), ``dangling`` (the session is readable, the node is not
there), ``cue_conflict`` (the locator names several nodes), ``fanout`` (more
than ``CROSS_FOLLOW_MAX`` links), ``rows`` (the reply's ``max_rows`` is used
up) or ``bytes`` (``CROSS_MAX_BYTES``). The reply ends ``@STAT:
cross_session|followed=N|frontier=M|hops=H|rows=R`` (R: rows of the whole
reply, LAW rows not counted). The whole reply stays within ``max_rows``.

Who follows. A serve reached directly follows a link into any session of its
own process that the caller's ACL (pin_map) allows. Behind the product gateway
the gateway makes every hop itself, by its owners map, so a session of another
product is never followed or confirmed (``memnet_mcp.product_gateway``): it
asks each backend for one read with ``--cross-hops 0`` and walks the frontier
with ``walk`` below. The hop read is ``query pin-map --cross-seed KIND=VALUE``
in the target session (``@STAT: cross_seed|ok|dangling|cue_conflict``).

No function here holds two session locks at once.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from urllib.parse import quote, unquote

from memnet.config import ID_PATTERN
from memnet.exceptions import MemNetError
from memnet.models import Record

CROSS_HOPS_MAX = 3
# Links followed in one read, all hops together.
CROSS_FOLLOW_MAX = 16
# Bytes of the cross-session sections of one reply.
CROSS_MAX_BYTES = 256 * 1024

KIND_PROXY = "proxy"
KIND_SESSION = "session"
LOCATOR_KEYS = ("qname", "requirementId")
SEED_KINDS = (KIND_PROXY, *LOCATOR_KEYS)

OK = "ok"
DANGLING = "dangling"
NOT_REACHABLE = "not_reachable"
CUE_CONFLICT = "cue_conflict"
HOP_BOUND = "hop_bound"
NO_TARGET = "no_target"
FANOUT = "fanout"
ROWS = "rows"
BYTES = "bytes"

FRONTIER_PREFIX = "@FRONTIER: "
STAT_PREFIX = "@STAT: cross_session|"
SEED_STAT_PREFIX = "@STAT: cross_seed|"
SECTION_PREFIX = "## CrossSession "

_ID_RE = re.compile(ID_PATTERN)
_SESSION_MISS = frozenset({"session_not_found", "session_expired"})
# Kept as is in a frontier or section value; anything else is percent-encoded
# (so ``|``, ``%``, spaces and non-ASCII never break the line).
_SAFE = "!#$&'()*+,/:;=?@[]~-._"


@dataclass(frozen=True)
class Link:
    kind: str  # proxy | qname | requirementId | session
    session: str
    target: str  # "" for a bare session link


@dataclass
class Hop:
    status: str
    text: str = ""
    rows: int = 0
    links: list[Link] = field(default_factory=list)


Reader = Callable[[Link, int], Hop]


def check_hops(hops: int) -> None:
    if not 0 <= hops <= CROSS_HOPS_MAX:
        raise MemNetError(
            "limit_out_of_range", f"cross_hops must be 0..{CROSS_HOPS_MAX}, got {hops}"
        )


def payload_rows(rows: Iterable[Record]) -> int:
    return sum(1 for r in rows if r.tag != "LAW")


def links_of(rows: Iterable[Record], store=None) -> list[Link]:
    """The cross-session links among ``rows`` (nodes only), in pin_map rank order."""
    from memnet.observable_rank import ranked
    from memnet.proxy import PROXY_TAG, pointer

    nodes = [r for r in rows if r.tag not in {"EDG", "LAW"}]
    resolve = getattr(store, "resolve_one", None) if store is not None else None
    out: list[Link] = []
    for rec in ranked(nodes, resolve=resolve):
        if rec.tag == PROXY_TAG:
            ts, target, _ = pointer(rec)
            if ts and target:
                out.append(Link(KIND_PROXY, ts, target))
            continue
        ts = str(rec.fields.get("session") or "").strip()
        if not ts or not _ID_RE.fullmatch(ts):
            continue
        for key in LOCATOR_KEYS:
            val = str(rec.fields.get(key) or "").strip()
            if val:
                out.append(Link(key, ts, val))
                break
        else:
            out.append(Link(KIND_SESSION, ts, ""))
    return _dedupe(out)


def _dedupe(links: Iterable[Link]) -> list[Link]:
    seen: set[Link] = set()
    out: list[Link] = []
    for link in links:
        if link not in seen:
            seen.add(link)
            out.append(link)
    return out


def relation_names(relations: list[str] | None) -> frozenset[str] | None:
    """Standard names of the walk's ``relations`` filter for a hop read.

    A hop session may not know a type the first session knows: there it keeps
    no edges (no ``unknown_relation``). A bad name is still ``invalid_relation``.
    """
    if not relations:
        return None
    from memnet.config import normalize_relation

    return frozenset(normalize_relation(str(raw).strip()) for raw in relations)


def parse_seed(raw: str) -> tuple[str, str]:
    """``KIND=VALUE`` of ``--cross-seed``: kind proxy, qname or requirementId."""
    kind, sep, val = raw.partition("=")
    kind = kind.strip()
    if not sep or kind not in SEED_KINDS or not val.strip():
        raise MemNetError(
            "bad_locator",
            "cross seed must be proxy=<target>, qname=<value> or requirementId=<value>",
        )
    return kind, val.strip()


def _seed(store, session_id: str, link: Link) -> tuple[Record | None, str]:
    from memnet.pin_map_composer import bounded_match_find
    from memnet.proxy import find_node

    if link.kind == KIND_PROXY:
        try:
            node = find_node(store, session_id, link.target)
        except MemNetError as exc:
            if exc.code == "cue_conflict":
                return None, CUE_CONFLICT
            raise
        return (node, OK) if node is not None else (None, DANGLING)
    found = bounded_match_find(
        store, kind=None, locators=[(link.kind, link.target)], keyword=None, limit=2
    )
    if found.total > 1:
        return None, CUE_CONFLICT
    if not found.seeds:
        return None, DANGLING
    return found.seeds[0], OK


def read_seed(
    ss,
    link: Link,
    *,
    max_rows: int,
    depth: int,
    relations: frozenset[str] | None,
    direction: str,
) -> Hop:
    """One hop read in ``ss``: the neighbourhood of the node ``link`` names.

    The caller has checked pin_map ACL on ``ss``. Takes the ``ss`` lock (shared)
    and nothing else. LAW rows are left out.
    """
    from memnet.pin_map_composer import PinMapComposer, emit_truncation

    with ss.lock(exclusive=False):
        store = ss.store
        node, status = _seed(store, ss.session_id, link)
        if node is None:
            return Hop(status)
        notes: list[dict] = []
        rows = store.context_pack(
            anchor_ids=[node.hid],
            depth=depth,
            max_rows=max(1, max_rows),
            active_only=True,
            clip_notes=notes,
            relations=relations,
            direction=direction,
        )
        rows = [r for r in rows if r.tag != "LAW"]
        text = emit_truncation(notes, max_rows=max_rows) + PinMapComposer(ss).emit_gql(rows)
        return Hop(OK, text=text, rows=len(rows), links=links_of(rows, store))


def local_reader(
    home,
    *,
    caps,
    caller: str | None,
    agent: str | None,
    depth: int,
    relations: frozenset[str] | None,
    direction: str,
) -> Reader:
    """Hop reads in this process (a serve reached directly, or in-process MCP).

    A target session that is not live here, or that the caller may not read
    (pin_map ACL), is ``not_reachable``: nothing about it is said. The ACL is
    checked before the session is touched, as ``query follow`` does.
    """

    def read(link: Link, max_rows: int) -> Hop:
        ss = home if link.session == home.session_id else _open(link.session, caps, caller, agent)
        if ss is None:
            return Hop(NOT_REACHABLE)
        try:
            return read_seed(
                ss,
                link,
                max_rows=max_rows,
                depth=depth,
                relations=relations,
                direction=direction,
            )
        except MemNetError as exc:
            if exc.code in _SESSION_MISS:
                return Hop(NOT_REACHABLE)
            raise

    return read


def _open(session_id: str, caps, caller: str | None, agent: str | None):
    from memnet.proxy import _acl
    from memnet.registry import get_entry
    from memnet.session import get_session

    entry = get_entry(session_id)
    if entry is None:
        return None
    try:
        _acl(entry, caller, agent)
    except MemNetError:
        return None
    try:
        return get_session(session_id, caps, touch=True)
    except MemNetError as exc:
        if exc.code in _SESSION_MISS:
            return None
        raise


def walk(
    links: Iterable[Link],
    *,
    hops: int,
    max_rows: int,
    rows_used: int,
    reader: Reader,
) -> str:
    """Follow ``links`` (found in the first read, hop 1) breadth first.

    Returns the text that goes after the first read: the sections, the
    frontier lines and the ``cross_session`` stat. ``rows_used`` is the
    first read's row count (LAW rows not counted); every section takes its
    rows from ``max_rows - rows_used``.
    """
    sections: list[str] = []
    frontier: list[tuple[Link, str]] = []
    seen: set[Link] = set()
    followed = 0
    rows = rows_used
    used_bytes = 0
    level = list(links)
    hop = 1
    while level:
        nxt: list[Link] = []
        for link in level:
            if link in seen:
                continue
            seen.add(link)
            if link.kind == KIND_SESSION:
                frontier.append((link, NO_TARGET))
                continue
            if hop > hops:
                frontier.append((link, HOP_BOUND))
                continue
            if followed >= CROSS_FOLLOW_MAX:
                frontier.append((link, FANOUT))
                continue
            left = max_rows - rows
            if left < 1:
                frontier.append((link, ROWS))
                continue
            got = reader(link, left)
            if got.status != OK:
                frontier.append((link, got.status))
                continue
            section = section_line(hop, link) + "\n" + got.text
            size = len(section.encode("utf-8"))
            if used_bytes + size > CROSS_MAX_BYTES:
                frontier.append((link, BYTES))
                continue
            used_bytes += size
            followed += 1
            rows += got.rows
            sections.append(section if section.endswith("\n") else section + "\n")
            nxt.extend(got.links)
        level = nxt
        hop += 1
    out = "".join(sections)
    out += "".join(frontier_line(link, reason) + "\n" for link, reason in frontier)
    out += stat_line(followed=followed, frontier=len(frontier), hops=hops, rows=rows) + "\n"
    return out


def _enc(value: str) -> str:
    return quote(value, safe=_SAFE) if value else "-"


def _dec(value: str) -> str:
    return "" if value == "-" else unquote(value)


def section_line(hop: int, link: Link) -> str:
    return (
        f"{SECTION_PREFIX}hop={hop} kind={link.kind} "
        f"session={_enc(link.session)} target={_enc(link.target)}"
    )


def frontier_line(link: Link, reason: str) -> str:
    return f"{FRONTIER_PREFIX}{link.kind}|{_enc(link.session)}|{_enc(link.target)}|{reason}"


def stat_line(*, followed: int, frontier: int, hops: int, rows: int) -> str:
    return f"{STAT_PREFIX}followed={followed}|frontier={frontier}|hops={hops}|rows={rows}"


def parse_frontier(line: str) -> tuple[Link, str] | None:
    if not line.startswith(FRONTIER_PREFIX):
        return None
    parts = line[len(FRONTIER_PREFIX) :].split("|")
    if len(parts) != 4:
        return None
    kind, sess, target, reason = parts
    if kind not in (*SEED_KINDS, KIND_SESSION):
        return None
    return Link(kind, _dec(sess), _dec(target)), reason


def parse_stat(line: str) -> dict[str, int] | None:
    if not line.startswith(STAT_PREFIX):
        return None
    out: dict[str, int] = {}
    for item in line[len(STAT_PREFIX) :].split("|"):
        key, sep, val = item.partition("=")
        if sep:
            try:
                out[key] = int(val)
            except ValueError:
                continue
    return out


@dataclass
class SplitReply:
    """A pin_map reply cut into its body, its frontier links and its stats."""

    body: str
    links: list[Link]
    rows: int | None
    seed_status: str | None


def split_reply(stdout: str) -> SplitReply:
    """For the gateway: body lines, the frontier links (to walk on) and stats."""
    body: list[str] = []
    links: list[Link] = []
    rows: int | None = None
    seed_status: str | None = None
    for line in stdout.splitlines():
        got = parse_frontier(line)
        if got is not None:
            links.append(got[0])
            continue
        stat = parse_stat(line)
        if stat is not None:
            rows = stat.get("rows")
            continue
        if line.startswith(SEED_STAT_PREFIX):
            seed_status = line[len(SEED_STAT_PREFIX) :].split("|", 1)[0].strip()
            continue
        body.append(line)
    text = "\n".join(body) + ("\n" if body else "")
    return SplitReply(body=text, links=links, rows=rows, seed_status=seed_status)
