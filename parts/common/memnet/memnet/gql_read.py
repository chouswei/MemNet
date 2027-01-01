"""Bounded GQL read: MATCH ... WHERE ... RETURN ... ORDER BY ... LIMIT (issue #341).

A lookup surface beside ``pin_map``, not the goldfish read: the primary memory
read is still ``pin_map``. Removed in 1.0 (#376) and restored for product graph
queries (#440). Grammar (one statement)::

    MATCH <pattern> [, <pattern>]*
    [WHERE <predicate>]
    RETURN [DISTINCT] <item> [, <item>]*
    [ORDER BY <key> [ASC|DESC] [, <key> [ASC|DESC]]*]
    LIMIT <n>

``<pattern>`` is a chain ``(v:Label {k: 'v'})-[r:TYPE {k: 'v'}]->(w)`` of at
most READ_MAX_NODES node patterns and READ_MAX_RELS typed relationships in all
(``->``, ``<-`` or undirected ``-``; one type each, no variable length). Node
variables may repeat to join chains. ``<predicate>`` takes the WHERE rules of
``gql.parse_where_clause`` plus a property on the right (``a.x < b.y``), over
any node or relationship variable. ``<item>`` is ``v.key [AS alias]``,
``count(*)``, ``count(v)``, ``count(v.key)`` or ``count(DISTINCT v.key)``;
with a count, the other items group the rows. ORDER BY names a RETURN column
(by alias or text) or, without a count, any ``v.key``; never ``id`` (ids are
opaque). LIMIT is required, 1..READ_MAX_LIMIT.

Order without ORDER BY: the start variable's candidates in observable rank
order, then each relationship's first-insert order: never id value or hid.
ORDER BY sorts numbers (numerically) before text and missing values last
(ascending; DESC reverses all of it), stable on that base order.

Bounds: at most READ_MAX_EXAMINED candidate reads (scanned nodes, edges read
from the adjacency index and join probes) per call: over that the read is
refused ``read_budget``, never a partial count or a partial order. The reply
is cut at READ_MAX_REPLY_BYTES (``truncated=bytes``).

Paging (``memnet.paging``): a ``cursor`` resumes after the rows an earlier page
gave; ``paged`` (or a cursor) makes the result carry the next cursor while rows
remain. The fingerprint is the statement without its LIMIT, so the page size
may change between pages.

Module constants are read at call time (tests may lower them).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from memnet.config import normalize_relation
from memnet.exceptions import MemNetError
from memnet.gql import (
    _RE_FIELD_NUM,
    ParseError,
    WherePred,
    _eval3,
    _parse_map,
    compare_props,
    parse_where_clause,
)
from memnet.mem_store import MemStore
from memnet.models import Record
from memnet.paging import decode_cursor, encode_cursor, fingerprint

READ_MAX_NODES = 5  # node patterns (named or anonymous) per statement
READ_MAX_RELS = 4  # relationship patterns per statement
READ_MAX_LIMIT = 500  # rows per page
READ_MAX_ORDER_KEYS = 4
READ_MAX_EXAMINED = 20_000  # candidate reads per call
READ_MAX_REPLY_BYTES = 1_048_576  # emitted reply bytes (under the 4 MiB serve frame)

_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_RE_IDENT = re.compile(_IDENT)
_RE_PROP = re.compile(rf"^({_IDENT})\.({_IDENT})$")
_RE_COUNT = re.compile(
    rf"^count\s*\(\s*(?:(\*)|(DISTINCT\s+)?({_IDENT})(?:\.({_IDENT}))?)\s*\)$",
    re.IGNORECASE,
)
_RE_ALIAS = re.compile(rf"^(.*?)\s+AS\s+({_IDENT})$", re.IGNORECASE | re.DOTALL)
_RE_LIMIT = re.compile(r"^\d+$")
# Keys that are not properties: hids and a relationship's raw end and attr columns.
_NODE_HIDDEN = frozenset({"hid", "_memnet_hid", "elementId"})
_EDGE_HIDDEN = frozenset({"hid", "_memnet_hid", "elementId", "src", "dist", "attrs", "recycle"})
_CLAUSES = ("MATCH", "WHERE", "RETURN", "ORDER", "LIMIT")
_REFUSED_CLAUSES = (
    "SKIP",
    "WITH",
    "UNWIND",
    "CALL",
    "CREATE",
    "MERGE",
    "SET",
    "DELETE",
    "DETACH",
    "REMOVE",
    "OPTIONAL",
    "UNION",
    "FOREACH",
    "INSERT",
    "FOR",
)


@dataclass
class _NodePat:
    var: str
    tag: str | None = None
    props: dict[str, str] = field(default_factory=dict)
    named: bool = True


@dataclass
class _RelPat:
    var: str
    rel: str  # standard relation
    left: str  # node var on the left of the arrow as written
    right: str  # node var on the right
    direction: str  # "out" (left->right), "in" (left<-right) or "both"
    props: dict[str, str] = field(default_factory=dict)
    named: bool = True


@dataclass(frozen=True)
class _Item:
    column: str  # alias or normalised expression text
    expr: str  # normalised expression text
    var: str = ""
    key: str = ""  # "" for count(*) / count(v)
    count: bool = False
    distinct: bool = False  # count(DISTINCT v.key)


@dataclass(frozen=True)
class _SortKey:
    column: int | None  # RETURN column index, or None for a binding property
    var: str
    key: str
    desc: bool


@dataclass
class ReadQuery:
    nodes: dict[str, _NodePat]
    rels: list[_RelPat]
    where: WherePred | None
    items: list[_Item]
    distinct: bool
    order: list[_SortKey]
    limit: int
    fingerprint_text: str  # statement without LIMIT, whitespace folded

    @property
    def columns(self) -> list[str]:
        return [it.column for it in self.items]

    @property
    def aggregate(self) -> bool:
        return any(it.count for it in self.items)


@dataclass(frozen=True)
class ReadResult:
    columns: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]  # this page's rows
    limit: int
    truncated: str | None  # None | "limit"
    examined: int
    offset: int = 0
    cursor: str | None = None
    cursor_at: Callable[[int], str] | None = field(default=None, compare=False)


def _refuse(code: str, message: str) -> MemNetError:
    return MemNetError(code, message)


# ----- statement split -------------------------------------------------------------


def _top_level_words(text: str) -> Iterator[tuple[int, str]]:
    """(offset, UPPER word) for each bare word outside quotes and brackets."""
    depth = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in "'\"`":
            j = i + 1
            while j < n and text[j] != ch:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and ((ch.isascii() and ch.isalpha()) or ch == "_"):
            if i > 0 and (text[i - 1].isalnum() or text[i - 1] in "_.$"):
                i += 1
                continue
            m = _RE_IDENT.match(text, i)
            if m is not None:
                yield i, m.group(0).upper()
                i = m.end()
                continue
        i += 1


def _split_clauses(text: str) -> dict[str, str]:
    marks: list[tuple[int, int, str]] = []  # (start, body start, clause)
    words = list(_top_level_words(text))
    for idx, (pos, word) in enumerate(words):
        if word == "WITH" and idx and words[idx - 1][1] in ("STARTS", "ENDS"):
            continue  # STARTS WITH / ENDS WITH in a WHERE
        if word in _REFUSED_CLAUSES:
            hint = " (page with a cursor)" if word == "SKIP" else ""
            raise _refuse("unsupported_clause", f"bounded read does not take {word}{hint}")
        if word == "ORDER":
            nxt = words[idx + 1] if idx + 1 < len(words) else None
            if nxt is None or nxt[1] != "BY":
                raise _refuse("parse_error", "ORDER must be followed by BY")
            marks.append((pos, nxt[0] + 2, "ORDER"))
        elif word in _CLAUSES:
            marks.append((pos, pos + len(word), word))
    if not marks or marks[0][2] != "MATCH" or text[: marks[0][0]].strip():
        raise _refuse("parse_error", "bounded read starts with MATCH")
    seen = [m[2] for m in marks]
    for name in seen:
        if seen.count(name) > 1:
            raise _refuse("unsupported_clause", f"bounded read takes one {name} clause")
    order = [c for c in _CLAUSES if c in seen]
    if seen != order:
        raise _refuse("parse_error", "clauses go MATCH, WHERE, RETURN, ORDER BY, LIMIT")
    if "RETURN" not in seen:
        raise _refuse("parse_error", "bounded read needs RETURN")
    if "LIMIT" not in seen:
        raise _refuse("no_limit", f"bounded read needs LIMIT n (1..{READ_MAX_LIMIT})")
    out: dict[str, str] = {}
    for k, (_start, body, name) in enumerate(marks):
        end = marks[k + 1][0] if k + 1 < len(marks) else len(text)
        out[name] = text[body:end].strip()
    return out


def _split_commas(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    cur = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "'\"`":
            j = i + 1
            while j < len(text) and text[j] != ch:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[cur:i].strip())
            cur = i + 1
        i += 1
    parts.append(text[cur:].strip())
    return parts


# ----- MATCH patterns --------------------------------------------------------------


class _PatternParser:
    def __init__(self, store: MemStore, tag_of: Callable[[str], str]) -> None:
        self.store = store
        self.tag_of = tag_of
        self.nodes: dict[str, _NodePat] = {}
        self.rels: list[_RelPat] = []
        self.anon = 0
        self.node_count = 0

    def _ws(self, s: str, i: int) -> int:
        while i < len(s) and s[i].isspace():
            i += 1
        return i

    def _props(self, s: str, i: int) -> tuple[dict[str, str], int]:
        try:
            raw, i = _parse_map(s, i)
        except ParseError as exc:
            raise _refuse(exc.code or "parse_error", str(exc)) from exc
        out: dict[str, str] = {}
        for k, v in raw.items():
            if isinstance(v, (dict, list)) or v is None:
                raise _refuse("unsupported_pattern", f"pattern property {k} must be a literal")
            if isinstance(v, bool):
                v = "true" if v else "false"
            out[k] = str(v)
        return out, i

    def _node(self, s: str, i: int) -> tuple[str, int]:
        if i >= len(s) or s[i] != "(":
            raise _refuse("parse_error", "expected '(' to start a node pattern")
        i = self._ws(s, i + 1)
        var = ""
        m = _RE_IDENT.match(s, i)
        if m:
            var = m.group(0)
            if var.upper() == "WHERE":
                raise _refuse("unsupported_pattern", "put WHERE after the pattern, not inside")
            i = self._ws(s, m.end())
        label = None
        if i < len(s) and s[i] == ":":
            m = _RE_IDENT.match(s, self._ws(s, i + 1))
            if not m:
                raise _refuse("parse_error", "expected a label after ':'")
            label = m.group(0)
            i = self._ws(s, m.end())
            if i < len(s) and s[i] in ":|&":
                raise _refuse("unsupported_pattern", "one label per node pattern")
        props: dict[str, str] = {}
        if i < len(s) and s[i] == "{":
            props, i = self._props(s, i)
            i = self._ws(s, i)
        if s[i : i + 5].upper() == "WHERE":
            raise _refuse("unsupported_pattern", "put WHERE after the pattern, not inside")
        if i >= len(s) or s[i] != ")":
            raise _refuse("parse_error", "expected ')' to close a node pattern")
        self.node_count += 1
        if self.node_count > READ_MAX_NODES:
            raise _refuse(
                "read_too_wide", f"at most {READ_MAX_NODES} node patterns in a bounded read"
            )
        named = bool(var)
        if not named:
            self.anon += 1
            var = f"_n{self.anon}"
        tag = self.tag_of(label) if label else None
        pat = self.nodes.get(var)
        if pat is None:
            self.nodes[var] = _NodePat(var=var, tag=tag, props=props, named=named)
        else:
            if tag and pat.tag and tag != pat.tag:
                raise _refuse("unsupported_pattern", f"variable {var} has two labels")
            pat.tag = pat.tag or tag
            for k, v in props.items():
                if k in pat.props and pat.props[k] != v:
                    raise _refuse("unsupported_pattern", f"variable {var} has two values for {k}")
                pat.props[k] = v
        return var, i + 1

    def _rel(self, s: str, i: int) -> tuple[tuple[str, str, dict[str, str], bool, str], int]:
        """``-[r:T {..}]->`` / ``<-[..]-`` / ``-[..]-`` -> (var, type, props, named, dir)."""
        left_arrow = s.startswith("<-", i)
        i += 2 if left_arrow else 1
        i = self._ws(s, i)
        if i >= len(s) or s[i] != "[":
            raise _refuse("unsupported_pattern", "write a relationship as -[:TYPE]-> with its type")
        i = self._ws(s, i + 1)
        var = ""
        m = _RE_IDENT.match(s, i)
        if m:
            var = m.group(0)
            i = self._ws(s, m.end())
        if i >= len(s) or s[i] != ":":
            raise _refuse("unsupported_pattern", "a relationship pattern needs its :TYPE")
        i = self._ws(s, i + 1)
        m = re.compile(r"[A-Za-z_][A-Za-z0-9_]*").match(s, i)
        if not m:
            raise _refuse("parse_error", "expected a relationship type after ':'")
        rtype = m.group(0)
        i = self._ws(s, m.end())
        if i < len(s) and s[i] in "|*":
            raise _refuse(
                "unsupported_pattern",
                "one relationship type and one hop (walk deeper with pin_map)",
            )
        props: dict[str, str] = {}
        if i < len(s) and s[i] == "{":
            props, i = self._props(s, i)
            i = self._ws(s, i)
        if i >= len(s) or s[i] != "]":
            raise _refuse("parse_error", "expected ']' to close a relationship pattern")
        i = self._ws(s, i + 1)
        if s.startswith("->", i):
            if left_arrow:
                raise _refuse("unsupported_pattern", "a relationship has one arrow")
            direction, i = "out", i + 2
        elif s.startswith("-", i):
            direction, i = ("in" if left_arrow else "both"), i + 1
        else:
            raise _refuse("parse_error", "expected '-' or '->' after ']'")
        named = bool(var)
        return (var, rtype, props, named, direction), i

    def chain(self, text: str) -> None:
        s = text.strip()
        i = 0
        left, i = self._node(s, i)
        while True:
            i = self._ws(s, i)
            if i >= len(s):
                return
            if not (s.startswith("-", i) or s.startswith("<-", i)):
                raise _refuse("parse_error", f"unexpected text in MATCH: {s[i : i + 20]!r}")
            (var, rtype, props, named, direction), i = self._rel(s, i)
            i = self._ws(s, i)
            right, i = self._node(s, i)
            if len(self.rels) >= READ_MAX_RELS:
                raise _refuse(
                    "read_too_wide",
                    f"at most {READ_MAX_RELS} relationship patterns in a bounded read",
                )
            if not named:
                var = f"_r{len(self.rels) + 1}"
            if var in self.nodes or any(r.var == var for r in self.rels):
                raise _refuse("unsupported_pattern", f"variable {var} is used twice")
            rel = normalize_relation(rtype)
            self.rels.append(
                _RelPat(
                    var=var,
                    rel=rel,
                    left=left,
                    right=right,
                    direction=direction,
                    props=props,
                    named=named,
                )
            )
            left = right


# ----- RETURN / ORDER BY ---------------------------------------------------------


def _fold(text: str) -> str:
    return " ".join(text.split())


def _canon(expr: str) -> str:
    """Folded expression text; a count(...) in its one spelling (``count(DISTINCT v.k)``)."""
    text = _fold(expr)
    m = _RE_COUNT.match(text)
    if not m:
        return text
    star, dist, var, key = m.groups()
    if star:
        return "count(*)"
    inner = f"{var}.{key}" if key else var
    return f"count({'DISTINCT ' if dist else ''}{inner})"


def _parse_items(text: str, query_vars: dict[str, str]) -> tuple[list[_Item], bool]:
    """RETURN items. ``query_vars``: var -> "node" | "rel" (named only)."""
    body = text.strip()
    distinct = False
    m = re.match(r"DISTINCT\b", body, re.IGNORECASE)
    if m:
        distinct = True
        body = body[m.end() :].strip()
    if not body:
        raise _refuse("parse_error", "RETURN needs at least one item")
    items: list[_Item] = []
    for raw in _split_commas(body):
        alias = ""
        expr = raw
        am = _RE_ALIAS.match(raw)
        if am:
            expr, alias = am.group(1).strip(), am.group(2)
        expr = _fold(expr)
        pm = _RE_PROP.match(expr)
        cm = _RE_COUNT.match(expr)
        if pm:
            var, key = pm.group(1), pm.group(2)
            _check_key(var, key, query_vars, "RETURN")
            items.append(_Item(column=alias or expr, expr=expr, var=var, key=key))
        elif cm:
            star, dist, var, key = cm.group(1), cm.group(2), cm.group(3), cm.group(4)
            if star:
                text_expr = "count(*)"
                items.append(_Item(column=alias or text_expr, expr=text_expr, count=True))
                continue
            if dist and not key:
                raise _refuse("unsupported_return", "count(DISTINCT v) needs a property: v.key")
            if key:
                _check_key(var, key, query_vars, "RETURN")
                inner = f"{var}.{key}"
            else:
                if var not in query_vars:
                    raise _refuse("unknown_variable", f"RETURN count({var}): no such variable")
                inner = var
            text_expr = f"count({'DISTINCT ' if dist else ''}{inner})"
            items.append(
                _Item(
                    column=alias or text_expr,
                    expr=text_expr,
                    var=var,
                    key=key or "",
                    count=True,
                    distinct=bool(dist),
                )
            )
        elif _RE_IDENT.fullmatch(expr) and expr in query_vars:
            raise _refuse(
                "unsupported_return",
                f"RETURN {expr}: return its properties ({expr}.key); pin_map reads the node",
            )
        else:
            raise _refuse(
                "unsupported_return",
                f"RETURN {expr!s}: items are v.key [AS a], count(*), count(v), count(v.key)",
            )
    cols = [it.column for it in items]
    for c in cols:
        if cols.count(c) > 1:
            raise _refuse("unsupported_return", f"RETURN column {c} appears twice; use AS")
    return items, distinct


def _check_key(var: str, key: str, query_vars: dict[str, str], where: str) -> None:
    kind = query_vars.get(var)
    if kind is None:
        raise _refuse("unknown_variable", f"{where} {var}.{key}: no such variable")
    hidden = _EDGE_HIDDEN if kind == "rel" else _NODE_HIDDEN
    if key in hidden:
        raise _refuse("unsupported_return", f"{where} {var}.{key}: not a property")


def _parse_order(
    text: str, items: list[_Item], query_vars: dict[str, str], aggregate: bool
) -> list[_SortKey]:
    keys: list[_SortKey] = []
    by_col = {it.column: n for n, it in enumerate(items)}
    by_expr = {it.expr: n for n, it in enumerate(items)}
    for raw in _split_commas(text):
        part = _fold(raw)
        desc = False
        m = re.match(r"^(.*?)\s+(ASC|ASCENDING|DESC|DESCENDING)$", part, re.IGNORECASE)
        if m:
            part, desc = m.group(1).strip(), m.group(2).upper().startswith("DESC")
        if not part:
            raise _refuse("parse_error", "ORDER BY needs a key")
        col = by_col.get(part)
        if col is None:
            col = by_expr.get(_canon(part))
        if col is not None:
            it = items[col]
            if it.key == "id" and not it.count:
                raise _refuse("unsupported_order", "ORDER BY id: ids are opaque, never ordered")
            keys.append(_SortKey(column=col, var=it.var, key=it.key, desc=desc))
            continue
        pm = _RE_PROP.match(part)
        if pm is None or aggregate:
            raise _refuse(
                "unsupported_order",
                f"ORDER BY {part}: name a RETURN column"
                + ("" if aggregate else " or a v.key property"),
            )
        var, key = pm.group(1), pm.group(2)
        _check_key(var, key, query_vars, "ORDER BY")
        if key == "id":
            raise _refuse("unsupported_order", "ORDER BY id: ids are opaque, never ordered")
        keys.append(_SortKey(column=None, var=var, key=key, desc=desc))
    if len(keys) > READ_MAX_ORDER_KEYS:
        raise _refuse("unsupported_order", f"at most {READ_MAX_ORDER_KEYS} ORDER BY keys")
    return keys


def _where_vars(pred: WherePred, out: set[str]) -> set[str]:
    if pred.children:
        for c in pred.children:
            _where_vars(c, out)
    else:
        if pred.var:
            out.add(pred.var)
        if pred.rvar:
            out.add(pred.rvar)
    return out


def _check_where(pred: WherePred, query_vars: dict[str, str]) -> None:
    if pred.children:
        for c in pred.children:
            _check_where(c, query_vars)
        return
    for var, key in ((pred.var, pred.key), (pred.rvar, pred.rkey)):
        if not var:
            continue
        kind = query_vars.get(var)
        if kind is None:
            raise _refuse("unknown_variable", f"WHERE {var}.{key}: no such variable")
        hidden = _EDGE_HIDDEN if kind == "rel" else _NODE_HIDDEN
        if key in hidden:
            raise _refuse("unsupported_predicate", f"WHERE {var}.{key}: not a property")


def parse_read(text: str, store: MemStore, tag_of: Callable[[str], str]) -> ReadQuery:
    """Parse and check one bounded read statement (nothing is read yet)."""
    if not text or not text.strip():
        raise _refuse("parse_error", "empty bounded read")
    clauses = _split_clauses(text)
    pp = _PatternParser(store, tag_of)
    chains = _split_commas(clauses["MATCH"])
    if not chains or not all(chains):
        raise _refuse("parse_error", "MATCH needs a pattern")
    for chain in chains:
        pp.chain(chain)
    query_vars: dict[str, str] = {v: "node" for v, p in pp.nodes.items() if p.named}
    for r in pp.rels:
        if r.named:
            query_vars[r.var] = "rel"
    where = None
    if clauses.get("WHERE"):
        try:
            where = parse_where_clause(clauses["WHERE"], allow_props=True)
        except ParseError as exc:
            raise _refuse(exc.code or "parse_error", str(exc)) from exc
        _check_where(where, query_vars)
    elif "WHERE" in clauses:
        raise _refuse("parse_error", "WHERE needs a predicate")
    items, distinct = _parse_items(clauses["RETURN"], query_vars)
    aggregate = any(it.count for it in items)
    order = (
        _parse_order(clauses["ORDER"], items, query_vars, aggregate) if "ORDER" in clauses else []
    )
    lim = clauses["LIMIT"]
    if not _RE_LIMIT.match(lim):
        raise _refuse("limit_out_of_range", f"LIMIT {lim!r} must be a whole number")
    limit = int(lim)
    if not 1 <= limit <= READ_MAX_LIMIT:
        raise _refuse("limit_out_of_range", f"limit {limit} must be 1..{READ_MAX_LIMIT}")
    head = text[: text.upper().rfind("LIMIT")] if "LIMIT" in clauses else text
    return ReadQuery(
        nodes=pp.nodes,
        rels=pp.rels,
        where=where,
        items=items,
        distinct=distinct,
        order=order,
        limit=limit,
        fingerprint_text=_fold(head),
    )


# ----- execution -----------------------------------------------------------------


def _edge_view(edge: Record) -> dict[str, str]:
    """A relationship's properties: its fields minus ends, plus ``attrs`` split.

    ``attrs`` holds ``k=v`` pairs and the bare note (mutate stores ``note`` there);
    the bare parts read back as ``note``.
    """
    view: dict[str, str] = {}
    notes: list[str] = []
    for part in (edge.fields.get("attrs") or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            view[k] = v
        elif part:
            notes.append(part)
    if notes:
        view["note"] = ";".join(notes)
    for k, v in edge.fields.items():
        if k not in _EDGE_HIDDEN:
            view[k] = v
    return view


class _View:
    __slots__ = ("fields",)

    def __init__(self, fields: dict[str, str]) -> None:
        self.fields = fields


def _conjuncts(pred: WherePred | None) -> list[WherePred]:
    if pred is None:
        return []
    if pred.op == "AND":
        out: list[WherePred] = []
        for c in pred.children:
            out.extend(_conjuncts(c))
        return out
    return [pred]


def _eval(pred: WherePred, env: dict[str, dict[str, str]]) -> bool | None:
    op = pred.op
    if op in ("AND", "OR"):
        vals = [_eval(c, env) for c in pred.children]
        if op == "AND":
            if False in vals:
                return False
            return None if None in vals else True
        if True in vals:
            return True
        return None if None in vals else False
    if op == "NOT":
        v = _eval(pred.children[0], env)
        return None if v is None else not v
    if op in ("TRUE", "FALSE"):
        return op == "TRUE"
    left = env[pred.var]
    if pred.rkey:
        right = env[pred.rvar]
        return compare_props(str(left.get(pred.key, "")), str(right.get(pred.rkey, "")), op)
    return _eval3(_View(left), pred)


class _Budget:
    def __init__(self) -> None:
        self.cap = READ_MAX_EXAMINED
        self.used = 0

    def take(self) -> None:
        self.used += 1
        if self.used > self.cap:
            raise _refuse(
                "read_budget",
                f"bounded read passed {self.cap} candidate reads; narrow the pattern "
                "(labels, inline properties, a relationship from a known node)",
            )


class _Planner:
    """Builds and runs a nested-loop plan over the pattern (bindings in base order)."""

    def __init__(self, store: MemStore, q: ReadQuery) -> None:
        self.store = store
        self.q = q
        self.by_hid = store._by_hid
        self.budget = _Budget()
        self._cands: dict[str, list[Record]] = {}

    # candidates and node checks
    def _node_ok(self, var: str, rec: Record | None) -> bool:
        if rec is None or rec.tag == "EDG" or rec.is_recyclable():
            return False
        pat = self.q.nodes[var]
        if pat.tag and rec.tag != pat.tag:
            return False
        fields = rec.fields
        for k, v in pat.props.items():
            if str(fields.get(k, "")) != v:
                return False
        return True

    def candidates(self, var: str) -> list[Record]:
        got = self._cands.get(var)
        if got is None:
            pat = self.q.nodes[var]
            rows = self.store.match_nodes(tag=pat.tag, props=dict(pat.props) or None)
            got = [r for r in rows if self._node_ok(var, r)]
            self._cands[var] = got
        return got

    def _edge_ok(self, rel: _RelPat, edge: Record) -> bool:
        if edge.is_recyclable():
            return False
        if not rel.props:
            return True
        view = _edge_view(edge)
        return all(view.get(k, "") == v for k, v in rel.props.items())

    def _dir_from(self, rel: _RelPat, var: str) -> str:
        if rel.direction == "both":
            return "both"
        forward = rel.direction == "out"
        if var == rel.left:
            return "out" if forward else "in"
        return "in" if forward else "out"

    def _far(self, edge: Record, near_hid: str, direction: str) -> str:
        src = edge.fields.get("src", "")
        dist = edge.fields.get("dist", "")
        if direction == "out":
            return dist
        if direction == "in":
            return src
        return dist if src == near_hid else src

    # plan
    def plan(self) -> list[tuple]:
        q = self.q
        node_vars = list(q.nodes)
        conj = _conjuncts(q.where)
        conj_vars = [_where_vars(c, set()) for c in conj]
        bound: set[str] = set()
        rels_done: set[int] = set()
        conj_done: set[int] = set()
        steps: list[tuple] = []

        def _flush_where() -> None:
            have = bound | {q.rels[i].var for i in rels_done}
            for n, vs in enumerate(conj_vars):
                if n not in conj_done and vs <= have:
                    conj_done.add(n)
                    steps.append(("where", conj[n]))

        def _equi_link(var: str) -> tuple[str, str, str] | None:
            """(own key, bound var, bound key) of an EQ conjunct joining ``var``."""
            for n, c in enumerate(conj):
                if n in conj_done or c.op != "EQ" or not c.rkey:
                    continue
                if c.var == var and c.rvar in bound and q.nodes.get(c.rvar):
                    return c.key, c.rvar, c.rkey
                if c.rvar == var and c.var in bound and q.nodes.get(c.var):
                    return c.rkey, c.var, c.key
            return None

        while len(bound) < len(node_vars) or len(rels_done) < len(q.rels):
            # 1. a relationship between two bound nodes
            moved = False
            for i, r in enumerate(q.rels):
                if i not in rels_done and r.left in bound and r.right in bound:
                    rels_done.add(i)
                    steps.append(("check", r))
                    moved = True
            if moved:
                _flush_where()
                continue
            # 2. expand from a bound node over a relationship
            for i, r in enumerate(q.rels):
                if i in rels_done:
                    continue
                if r.left in bound or r.right in bound:
                    near = r.left if r.left in bound else r.right
                    far = r.right if near == r.left else r.left
                    rels_done.add(i)
                    bound.add(far)
                    steps.append(("expand", r, near, far))
                    moved = True
                    break
            if moved:
                _flush_where()
                continue
            # 3. a new node: hash join on an equality, else the smallest scan
            free = [v for v in node_vars if v not in bound]
            for v in free:
                link = _equi_link(v)
                if link is not None:
                    bound.add(v)
                    steps.append(("join", v, *link))
                    moved = True
                    break
            if moved:
                _flush_where()
                continue
            pick = min(free, key=lambda v: (len(self.candidates(v)), node_vars.index(v)))
            bound.add(pick)
            steps.append(("scan", pick))
            _flush_where()
        return steps

    # run
    def bindings(self) -> Iterator[tuple[dict[str, Record], dict[str, dict[str, str]]]]:
        steps = self.plan()
        recs: dict[str, Record] = {}
        env: dict[str, dict[str, str]] = {}
        used_edges: set[str] = set()
        join_ix: dict[int, dict[str, list[Record]]] = {}
        budget = self.budget
        by_hid = self.by_hid

        def run(k: int) -> Iterator[None]:
            if k == len(steps):
                yield None
                return
            step = steps[k]
            kind = step[0]
            if kind == "where":
                if _eval(step[1], env) is True:
                    yield from run(k + 1)
                return
            if kind == "scan":
                var = step[1]
                for rec in self.candidates(var):
                    budget.take()
                    recs[var], env[var] = rec, rec.fields
                    yield from run(k + 1)
                recs.pop(var, None)
                env.pop(var, None)
                return
            if kind == "join":
                var, own_key, other, other_key = step[1], step[2], step[3], step[4]
                ix = join_ix.get(k)
                if ix is None:
                    ix = {}
                    for rec in self.candidates(var):
                        budget.take()
                        val = str(rec.fields.get(own_key, ""))
                        if val:
                            ix.setdefault(val, []).append(rec)
                    join_ix[k] = ix
                probe = str(env[other].get(other_key, ""))
                for rec in ix.get(probe, ()) if probe else ():
                    budget.take()
                    recs[var], env[var] = rec, rec.fields
                    yield from run(k + 1)
                recs.pop(var, None)
                env.pop(var, None)
                return
            rel: _RelPat = step[1]
            if kind == "expand":
                near, far_var = step[2], step[3]
            else:
                near, far_var = rel.left, rel.right
            near_rec = recs[near]
            direction = self._dir_from(rel, near)
            for edge in self.store.typed_edges(near_rec.hid, rel.rel, direction):
                budget.take()
                if edge.hid in used_edges or not self._edge_ok(rel, edge):
                    continue
                far_hid = self._far(edge, near_rec.hid, direction)
                if kind == "check":
                    if far_hid != recs[far_var].hid:
                        continue
                else:
                    far_rec = dict.get(by_hid, far_hid)
                    if not self._node_ok(far_var, far_rec):
                        continue
                    assert far_rec is not None
                    recs[far_var], env[far_var] = far_rec, far_rec.fields
                used_edges.add(edge.hid)
                env[rel.var] = _edge_view(edge)
                yield from run(k + 1)
                used_edges.discard(edge.hid)
                env.pop(rel.var, None)
            if kind == "expand":
                recs.pop(far_var, None)
                env.pop(far_var, None)

        for _ in run(0):
            yield recs, env


def _value(env: dict[str, dict[str, str]], var: str, key: str) -> str | None:
    val = env.get(var, {}).get(key, "")
    return None if val in ("", None) else str(val)


def _sort_token(val: Any) -> tuple:
    """Numbers (numerically) before text, missing last; ascending."""
    if val is None:
        return (2, 0)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return (0, val)
    text = str(val)
    if _RE_FIELD_NUM.fullmatch(text):
        try:
            num = float(text) if any(c in text for c in ".eE") else int(text)
            if num == num and num not in (float("inf"), float("-inf")):
                return (0, num)
        except (ValueError, OverflowError):
            pass
    return (1, text)


def _sort(rows: list, keys: list[_SortKey], get: Callable[[Any, _SortKey], Any]) -> list:
    for sk in reversed(keys):
        rows.sort(key=lambda r, sk=sk: _sort_token(get(r, sk)), reverse=sk.desc)
    return rows


def run_read(
    store: MemStore,
    q: ReadQuery,
    *,
    cursor: str | None = None,
    paged: bool = False,
    session_id: str | None = None,
    rev: int | None = None,
) -> ReadResult:
    """Run a parsed bounded read; one page of rows (see the module doc).

    ``rev`` is the op-log revision ``store`` holds, carried by the cursor (MN-REQ-20.5).
    """
    for r in q.rels:
        if not any(snap[2] == r.rel for snap in store._by_hid._eix.values()):
            raise _refuse("unknown_relation", f"no edge of type {r.rel} in this session")
    skip = 0
    cursor_at: Callable[[int], str] | None = None
    if cursor is not None or paged:
        if session_id is None:
            raise _refuse("bad_cursor", "paging needs a session")
        fp = fingerprint("read", text=q.fingerprint_text)
        sid = session_id

        def cursor_at(offset: int) -> str:
            return encode_cursor(sid, "read", fp, store.change_count, offset, rev=rev)

        if cursor is not None:
            skip = decode_cursor(sid, cursor, "read", fp, store, rev=rev)
    planner = _Planner(store, q)
    items = q.items
    want = skip + q.limit + 1  # one more to know whether rows remain
    rows: list[tuple[Any, ...]] = []
    if q.aggregate:
        groups: dict[tuple, list] = {}
        key_idx = [n for n, it in enumerate(items) if not it.count]
        for _recs, env in planner.bindings():
            gkey = tuple(_value(env, items[n].var, items[n].key) for n in key_idx)
            acc = groups.get(gkey)
            if acc is None:
                acc = groups[gkey] = [0 if it.count and not it.distinct else set() for it in items]
            for n, it in enumerate(items):
                if not it.count:
                    continue
                if it.distinct:
                    val = _value(env, it.var, it.key)
                    if val is not None:
                        acc[n].add(val)
                elif not it.var:
                    acc[n] += 1
                elif it.key:
                    if _value(env, it.var, it.key) is not None:
                        acc[n] += 1
                elif it.var in env:
                    acc[n] += 1
        if not groups and not key_idx:
            groups[()] = [0 for _ in items]
        for gkey, acc in groups.items():
            out: list[Any] = []
            g = iter(gkey)
            for n, it in enumerate(items):
                if it.count:
                    out.append(len(acc[n]) if isinstance(acc[n], set) else acc[n])
                else:
                    out.append(next(g))
            rows.append(tuple(out))
        if q.order:
            _sort(rows, q.order, lambda r, sk: r[sk.column])
    elif q.order:
        full: list[tuple[tuple[Any, ...], dict[str, str | None]]] = []
        extra = [sk for sk in q.order if sk.column is None]
        for _recs, env in planner.bindings():
            row = tuple(_value(env, it.var, it.key) for it in items)
            ext = {f"{sk.var}.{sk.key}": _value(env, sk.var, sk.key) for sk in extra}
            full.append((row, ext))
        if q.distinct:
            seen: set = set()
            dedup = []
            for row, ext in full:
                if row not in seen:
                    seen.add(row)
                    dedup.append((row, ext))
            full = dedup

        def _get(entry, sk: _SortKey):
            row, ext = entry
            return row[sk.column] if sk.column is not None else ext[f"{sk.var}.{sk.key}"]

        _sort(full, q.order, _get)
        rows = [row for row, _ext in full]
    else:
        seen_rows: set = set()
        for _recs, env in planner.bindings():
            row = tuple(_value(env, it.var, it.key) for it in items)
            if q.distinct:
                if row in seen_rows:
                    continue
                seen_rows.add(row)
            rows.append(row)
            if len(rows) >= want:
                break
    page = rows[skip : skip + q.limit]
    more = len(rows) > skip + q.limit
    return ReadResult(
        columns=tuple(q.columns),
        rows=tuple(page),
        limit=q.limit,
        truncated="limit" if more else None,
        examined=planner.budget.used,
        offset=skip,
        cursor=cursor_at(skip + len(page)) if cursor_at and more else None,
        cursor_at=cursor_at,
    )


def bounded_read(
    store: MemStore,
    text: str,
    *,
    tag_of: Callable[[str], str] | None = None,
    cursor: str | None = None,
    paged: bool = False,
    session_id: str | None = None,
    rev: int | None = None,
) -> ReadResult:
    """Parse and run one bounded read statement."""
    q = parse_read(text, store, tag_of or (lambda label: label.upper()))
    return run_read(store, q, cursor=cursor, paged=paged, session_id=session_id, rev=rev)


# ----- reply ------------------------------------------------------------------------


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _stat_lines(rows: int, limit: int, truncated: str | None, cursor: str | None) -> list[str]:
    return [
        f"@STAT: read_rows|{rows}|{limit}",
        f"@STAT: read_truncated|{truncated or 'none'}|-",
        f"@STAT: read_cursor|{cursor or '-'}|-",
    ]


def emit_read(result: ReadResult, *, max_bytes: int | None = None) -> list[str]:
    """Reply lines: ``@READ`` header, one ``@ROW: <n>|<json object>`` per row, stats."""
    cap = READ_MAX_REPLY_BYTES if max_bytes is None else max_bytes
    header = f"@READ: columns={_dump(list(result.columns))}|limit={result.limit}"
    body = [
        f"@ROW: {n}|{_dump(dict(zip(result.columns, row, strict=True)))}"
        for n, row in enumerate(result.rows, start=result.offset + 1)
    ]

    def _size(lines: list[str]) -> int:
        return sum(len(ln.encode("utf-8")) + 1 for ln in lines)

    full = [header, *body, *_stat_lines(len(body), result.limit, result.truncated, result.cursor)]
    if _size(full) <= cap:
        return full
    used = _size([header])
    kept: list[str] = []
    for line in body:
        n = len(kept) + 1
        cur = result.cursor_at(result.offset + n) if result.cursor_at else None
        if used + _size([line]) + _size(_stat_lines(n, result.limit, "bytes", cur)) > cap:
            break
        kept.append(line)
        used += _size([line])
    cur = None
    if result.cursor_at and kept:
        cur = result.cursor_at(result.offset + len(kept))
    return [header, *kept, *_stat_lines(len(kept), result.limit, "bytes", cur)]


def parse_reply(stdout: str) -> dict[str, Any] | None:
    """The reply lines of ``emit_read`` as {columns, rows, stats}; None if absent."""
    columns: list[str] | None = None
    rows: list[dict[str, Any]] = []
    stats: dict[str, Any] = {}
    for line in stdout.splitlines():
        if line.startswith("@READ: columns="):
            head = line[len("@READ: columns=") :]
            columns = json.loads(head[: head.rindex("|limit=")])
        elif line.startswith("@ROW: "):
            rows.append(json.loads(line[len("@ROW: ") :].split("|", 1)[1]))
        elif line.startswith("@STAT: read_rows|"):
            stats["rows"] = int(line.split("|")[1])
        elif line.startswith("@STAT: read_truncated|"):
            stats["truncated"] = line.split("|")[1]
        elif line.startswith("@STAT: read_cursor|"):
            tok = line.split("|")[1]
            stats["cursor"] = None if tok == "-" else tok
    if columns is None:
        return None
    return {"columns": columns, "rows": rows, "stats": stats}
