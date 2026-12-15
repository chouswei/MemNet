"""Gated GQL wire (MemNet M2 agent surface).

Accept parse is GraphGlot, then the MemNet product gate, then leftover
lowering to NodeRec / EdgeRec. Emits the mutate + shaped-read subset in
``docs/grammar/gql-wire-profile.md``. Agent API stays pin_map + mutate /
bounded find — not free WITH / UNWIND / CALL / unbounded MATCH…RETURN.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from memnet.config import RELATION_BODY
from memnet.exceptions import MemNetError
from memnet.gql_parse_front import (
    GraphGlotError,
    clean_graphglot_message,
    gate_programs,
    parse_program,
)
from memnet.models import SHAPE_DROP_KEYS
from memnet.records import Document, EdgeRec, Field, NodeRec, Op, Section
from memnet.wire import split_lf_lines

_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_LABEL = r"[A-Za-z_][A-Za-z0-9_]*"
_RELTYPE = RELATION_BODY

_STMT_START = re.compile(
    r"^(CREATE|MATCH|MERGE|DELETE|DETACH|WITH|UNWIND|CALL|FOR|INSERT)\b",
    re.IGNORECASE,
)
_RE_SECTION = re.compile(r"^##\s+([A-Za-z][A-Za-z0-9_ ]*)\s*$")
_RE_SHAPED_NODE = re.compile(
    rf"^\(\s*(?::({_LABEL}))?\s*(\{{.*\}})?\s*\)\s*$",
    re.DOTALL,
)
_RE_SHAPED_EDGE = re.compile(
    rf"^\(\s*(?::({_LABEL}))?\s*(\{{[^{{}}]*\}})\s*\)\s*"
    rf"-\s*\[\s*:({_RELTYPE})\s*(\{{[^{{}}]*\}})?\s*\]\s*->\s*"
    rf"\(\s*(?::({_LABEL}))?\s*(\{{[^{{}}]*\}})\s*\)\s*$",
    re.DOTALL,
)

# CREATE (n:Label {…}) or CREATE (:Label {…})
_RE_CREATE_NODE = re.compile(
    rf"^CREATE\s+\(\s*(?:({_IDENT})\s*)?(?::({_LABEL}))?\s*(\{{.*\}})?\s*\)\s*$",
    re.IGNORECASE | re.DOTALL,
)

# CREATE (a)-[:TYPE {…}]->(b)  — vars or inline nodes
_RE_CREATE_REL = re.compile(
    rf"^CREATE\s+\(\s*({_IDENT})\s*\)\s*"
    rf"-\s*\[\s*:({_RELTYPE})\s*(\{{[^{{}}]*\}})?\s*\]\s*->\s*"
    rf"\(\s*({_IDENT})\s*\)\s*$",
    re.IGNORECASE | re.DOTALL,
)

# MATCH (a:Label? {id:…}), (b …)  [CREATE|SET|DETACH DELETE|DELETE …]
_RE_MATCH_HEAD = re.compile(r"^MATCH\s+(.+)$", re.IGNORECASE | re.DOTALL)
_RE_MERGE = re.compile(
    rf"^MERGE\s+\(\s*(?:({_IDENT})\s*)?(?::({_LABEL}))?\s*(\{{.*\}})?\s*\)\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
# SameThingAbsorb Commit: SET keep += drop  (two MATCH vars, not a map)
_RE_SAME_THING_SET = re.compile(
    rf"^SET\s+({_IDENT})\s*\+=\s*({_IDENT})\b\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)

_WS = re.compile(r"\s+")


class ParseError(Exception):
    def __init__(
        self,
        message: str,
        line: int | None = None,
        *,
        code: str = "parse_error",
    ) -> None:
        super().__init__(message)
        self.line = line
        self.code = code


@dataclass
class LintIssue:
    severity: str
    code: str
    message: str
    line: int | None = None


@dataclass
class _NodePattern:
    var: str | None = None
    label: str | None = None
    props: dict[str, Any] = field(default_factory=dict)
    where: WherePred | None = None


@dataclass
class WherePred:
    """Honoured MATCH WHERE tree. Unknown ops refuse at parse (MN-REQ-03.4)."""

    op: str
    key: str = ""
    value: str = ""
    var: str = ""
    children: list[WherePred] = field(default_factory=list)
    # Range ops (LT/GT/LE/GE) only: "num" for a number literal, "str" for a quoted one.
    vtype: str = ""
    # Property on the right (issue #341, bounded read only): ``var.key <op> rvar.rkey``.
    rvar: str = ""
    rkey: str = ""


@dataclass
class RelSetRec(EdgeRec):
    """MATCH ()-[r …]-() WHERE … SET r.k = v (WhereSetRefusalFix, MN-VER-14-D02).

    A relationship field update, not a DROP: MutateGate applies the SET to every
    relationship that matches the pattern (id, type, end ids, inline props) and
    the WHERE, which takes the node WHERE predicates.
    """

    where: WherePred | None = None


@dataclass
class RelDropRec(EdgeRec):
    """MATCH ()-[r …]-() WHERE <pred on r> DELETE r (RangeWhere, MN-REQ-14.1).

    A relationship DROP with a WHERE that is not only ``true``: MutateGate resolves
    it like a plain relationship DELETE plus the WHERE over the attrs view, and the
    cardinality rule holds (0 -> not_found, >1 -> cue_conflict).
    """

    where: WherePred | None = None


_RANGE_OPS = {"<=": "LE", ">=": "GE", "<": "LT", ">": "GT"}
_RANGE_SYMS = {v: k for k, v in _RANGE_OPS.items()}
_RE_RANGE_NUM = re.compile(r"-?\d+(?:\.\d+)?")
_RE_FIELD_NUM = re.compile(r"-?\d+(\.\d+)?([eE][+-]?\d+)?")
_RE_FIELD_INT = re.compile(r"-?\d+")
_RE_RHS_PROP = re.compile(rf"({_IDENT})\.({_IDENT})(?![A-Za-z0-9_.(])")


def _unsupported_pred(name: str, line_no: int | None = None) -> None:
    raise ParseError(f"WHERE {name} is not honoured", line_no, code="unsupported_predicate")


# WHERE size bound (MN-REQ-14.15, issue #348). The WHERE parser and its
# evaluators recurse, so a very deep or very long WHERE used to end in
# RecursionError (answered internal). Every WHERE surface refuses past these
# bounds with where_too_complex before anything recursive runs.
#
# GraphGlot never sees a WHERE body: its parser backtracks without memo, about
# 2.5x slower per bracket level (8 s at 7 levels) and ~8 ms per AND / OR term.
# The accept parse gets the statement with each WHERE body replaced by ``true``;
# the WHERE itself is honoured or refused by parse_where_clause (MN-REQ-03.4).
WHERE_MAX_DEPTH = 32
WHERE_MAX_TERMS = 256
_WHERE_BOOL_WORDS = frozenset({"AND", "OR", "NOT", "XOR"})
# A statement's WHERE ends at the next clause at its own depth (WITH after
# STARTS / ENDS is part of the WHERE).
_WHERE_END_WORDS = frozenset(
    {
        "SET",
        "DELETE",
        "DETACH",
        "REMOVE",
        "RETURN",
        "CREATE",
        "MERGE",
        "MATCH",
        "OPTIONAL",
        "WITH",
        "UNWIND",
        "CALL",
        "FOREACH",
        "ORDER",
        "SKIP",
        "LIMIT",
        "UNION",
        "INSERT",
        "FOR",
        "WHERE",
    }
)
_RE_WORD = re.compile(_IDENT)


@dataclass
class _WhereSpan:
    base: int  # bracket depth at the WHERE keyword
    start: int  # offset of the body (just after WHERE)
    end: int = -1  # offset just past the body
    depth: int = 0
    terms: int = 0


def _where_spans(text: str, *, statement: bool) -> list[_WhereSpan]:
    """Each WHERE body in *text* with its nesting depth and boolean terms.

    ``statement=False``: *text* is one WHERE body. ``statement=True``: *text* is a
    whole statement and only the bodies after a WHERE keyword count; a body ends
    when its bracket closes or at the next clause at its own depth, and its depth
    is counted from where the WHERE keyword stands. Quoted strings, backtick
    names, ``//`` / ``/* */`` comments and ``--`` line comments (inside a WHERE) are skipped; ``n.or`` and ``:Or`` are
    names, not terms.
    """
    open_: list[_WhereSpan] = [] if statement else [_WhereSpan(0, 0)]
    done: list[_WhereSpan] = []
    depth = 0
    prev_word = ""
    i = 0
    n = len(text)

    def close(at: int) -> None:
        span = open_.pop()
        span.end = at
        done.append(span)

    while i < n:
        ch = text[i]
        if ch in "'\"`":
            j = i + 1
            while j < n and text[j] != ch:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            prev_word = ""
            continue
        if ch == "-" and open_ and text.startswith("--", i):
            # GQL line comment; only inside a WHERE, where (a)--(b) is not an edge
            end = text.find("\n", i + 2)
            i = n if end < 0 else end + 1
            prev_word = ""
            continue
        if ch == "/" and text.startswith(("//", "/*"), i):
            # comments are skipped like strings; the WHERE parser still refuses them
            end = text.find("\n" if text[i + 1] == "/" else "*/", i + 2)
            i = n if end < 0 else end + (1 if text[i + 1] == "/" else 2)
            prev_word = ""
            continue
        if ch in "([{":
            depth += 1
            if open_:
                span = open_[-1]
                span.depth = max(span.depth, depth - span.base)
        elif ch in ")]}":
            depth -= 1
            while statement and open_ and depth < open_[-1].base:
                close(i)
        elif (ch.isascii() and ch.isalpha()) or ch == "_":
            m = _RE_WORD.match(text, i)
            if m is None:
                i += 1
                continue
            prev = text[i - 1] if i else ""
            word = m.group(0).upper()
            start, i = i, m.end()
            if prev and (prev.isalnum() or prev in "_.:$"):
                prev_word = ""
                continue
            if statement and word in _WHERE_END_WORDS:
                if word == "WITH" and prev_word in ("STARTS", "ENDS"):
                    pass
                else:
                    while open_ and depth <= open_[-1].base:
                        close(start)
            if word in _WHERE_BOOL_WORDS and open_:
                open_[-1].terms += 1
            elif statement and word == "WHERE":
                open_.append(_WhereSpan(depth, i))
            prev_word = word
            continue
        elif ch.isdigit():
            while i < n and (text[i].isalnum() or text[i] in "_."):
                i += 1
            prev_word = ""
            continue
        i += 1
    while open_:
        close(n)
    return done


def _refuse_where_spans(spans: list[_WhereSpan], line_no: int | None) -> None:
    for span in spans:
        if span.depth > WHERE_MAX_DEPTH:
            raise ParseError(
                f"WHERE nesting depth {span.depth} > {WHERE_MAX_DEPTH}",
                line_no,
                code="where_too_complex",
            )
        if span.terms > WHERE_MAX_TERMS:
            raise ParseError(
                f"WHERE has {span.terms} AND/OR/NOT/XOR > {WHERE_MAX_TERMS}",
                line_no,
                code="where_too_complex",
            )


def check_where_size(text: str, line_no: int | None = None) -> None:
    """Refuse one WHERE body past the size bound (where_too_complex)."""
    _refuse_where_spans(_where_spans(text, statement=False), line_no)


def check_statement_where_size(stmt: str, line_no: int | None = None) -> str:
    """Refuse a statement any of whose WHERE is past the size bound.

    Returns the statement with every WHERE body replaced by ``true``: the text
    the GraphGlot accept parse sees (the WHERE is checked by our own parser).
    """
    if "WHERE" not in stmt.upper():
        return stmt
    spans = _where_spans(stmt, statement=True)
    _refuse_where_spans(spans, line_no)
    outer: list[_WhereSpan] = []
    for span in sorted(spans, key=lambda s: s.start):
        if outer and span.start < outer[-1].end:
            continue  # a WHERE inside another WHERE's body goes with it
        outer.append(span)
    out = stmt
    for span in reversed(outer):
        tail = out[span.end :]
        out = out[: span.start] + " true" + (" " if tail and not tail[0].isspace() else "") + tail
    return out


def parse_where_clause(
    text: str, line_no: int | None = None, *, allow_props: bool = False
) -> WherePred:
    """Parse a honoured WHERE tree.

    ``allow_props`` (the bounded read, issue #341) also takes a property on the
    right of a comparison (``a.x < b.y``); every other surface refuses it
    ``unsupported_predicate`` as before. A WHERE past the size bound
    (MN-REQ-14.15) is refused ``where_too_complex`` before it is parsed.
    """
    check_where_size(text, line_no)
    parser = _WhereParser(text, line_no, allow_props=allow_props)
    pred = parser.parse()
    parser.skip_ws()
    if parser.i < len(parser.s):
        _unsupported_pred(parser.s[parser.i : parser.i + 24].strip() or "clause", line_no)
    return pred


class _WhereParser:
    def __init__(self, text: str, line_no: int | None, *, allow_props: bool = False) -> None:
        self.s = text
        self.i = 0
        self.line_no = line_no
        self.allow_props = allow_props

    def skip_ws(self) -> None:
        self.i = _skip_ws(self.s, self.i)

    def peek_kw(self, word: str) -> bool:
        self.skip_ws()
        n = len(word)
        if self.s[self.i : self.i + n].upper() != word.upper():
            return False
        end = self.i + n
        if end < len(self.s) and (self.s[end].isalnum() or self.s[end] == "_"):
            return False
        return True

    def take_kw(self, word: str) -> bool:
        if not self.peek_kw(word):
            return False
        self.i += len(word)
        return True

    def parse(self) -> WherePred:
        return self._or()

    def _or(self) -> WherePred:
        left = self._and()
        while self.take_kw("OR"):
            right = self._and()
            left = WherePred(op="OR", children=[left, right])
        return left

    def _and(self) -> WherePred:
        left = self._not()
        while self.take_kw("AND"):
            right = self._not()
            left = WherePred(op="AND", children=[left, right])
        return left

    def _not(self) -> WherePred:
        if self.take_kw("NOT"):
            return WherePred(op="NOT", children=[self._not()])
        if self.take_kw("XOR"):
            _unsupported_pred("XOR", self.line_no)
        return self._primary()

    def _primary(self) -> WherePred:
        self.skip_ws()
        if self.i < len(self.s) and self.s[self.i] == "(":
            self.i += 1
            inner = self.parse()
            self.skip_ws()
            if self.i >= len(self.s) or self.s[self.i] != ")":
                _unsupported_pred("parenthesis", self.line_no)
            self.i += 1
            return inner
        if self.take_kw("TRUE"):
            return WherePred(op="TRUE")
        if self.take_kw("FALSE"):
            return WherePred(op="FALSE")
        return self._comparison()

    def _prop_ref(self) -> tuple[str, str] | None:
        self.skip_ws()
        m = re.match(rf"({_IDENT})\.({_IDENT})", self.s[self.i :])
        if not m:
            return None
        self.i += m.end()
        return m.group(1), m.group(2)

    def _rhs_prop(self) -> tuple[str, str] | None:
        """``var.key`` on the right of a comparison (allow_props only), else None."""
        if not self.allow_props:
            return None
        self.skip_ws()
        m = _RE_RHS_PROP.match(self.s, self.i)
        if not m:
            return None
        self.i = m.end()
        return m.group(1), m.group(2)

    def _comparison(self) -> WherePred:
        self.skip_ws()
        start = self.i
        # value IN n.key
        try:
            val, j = _parse_value(self.s, self.i)
            saved = self.i
            self.i = j
            if self.take_kw("IN"):
                pref = self._prop_ref()
                if pref is None:
                    _unsupported_pred("IN", self.line_no)
                assert pref is not None
                var, key = pref
                return WherePred(op="IN", var=var, key=key, value=_value_to_store(val))
            self.i = saved
        except ParseError:
            self.i = start
        pref = self._prop_ref()
        if pref is None:
            snippet = self.s[self.i : self.i + 24].strip() or "predicate"
            _unsupported_pred(snippet, self.line_no)
            raise AssertionError("unreachable")
        var, key = pref
        self.skip_ws()
        if self.take_kw("STARTS"):
            if not self.take_kw("WITH"):
                _unsupported_pred("STARTS", self.line_no)
            op = "STARTS"
        elif self.take_kw("ENDS"):
            if not self.take_kw("WITH"):
                _unsupported_pred("ENDS", self.line_no)
            op = "ENDS"
        elif self.take_kw("CONTAINS"):
            op = "CONTAINS"
        elif self.s[self.i : self.i + 2] == "=~":
            self.i += 2
            op = "REGEX"
        elif self.s[self.i : self.i + 2] == "<>":
            self.i += 2
            op = "NE"
        elif self.s[self.i : self.i + 2] == "!=":
            self.i += 2
            op = "NE"
        elif self.i < len(self.s) and self.s[self.i] == "=":
            self.i += 1
            op = "EQ"
        elif self.i < len(self.s) and self.s[self.i] in "<>":
            sym = self.s[self.i : self.i + 2]
            if sym not in _RANGE_OPS:
                sym = self.s[self.i]
            self.i += len(sym)
            if key == "id":
                # Owner rule: an id is opaque identity; no meaning from its value or order.
                _unsupported_pred(f"{sym} on id", self.line_no)
            rhs = self._rhs_prop()
            if rhs is not None:
                if rhs[1] == "id":
                    _unsupported_pred(f"{sym} on id", self.line_no)
                return WherePred(op=_RANGE_OPS[sym], var=var, key=key, rvar=rhs[0], rkey=rhs[1])
            return self._range_operand(_RANGE_OPS[sym], sym, var, key)
        else:
            snippet = self.s[self.i : self.i + 16].strip() or "predicate"
            _unsupported_pred(snippet, self.line_no)
            raise AssertionError("unreachable")
        rhs = self._rhs_prop()
        if rhs is not None:
            if op == "REGEX":
                _unsupported_pred("=~ on a property", self.line_no)
            return WherePred(op=op, var=var, key=key, rvar=rhs[0], rkey=rhs[1])
        val, self.i = _parse_value(self.s, self.i)
        if op == "REGEX":
            pattern = _value_to_store(val)
            try:
                re.compile(pattern)
            except re.error:
                _unsupported_pred("=~", self.line_no)
        return WherePred(op=op, var=var, key=key, value=_value_to_store(val))

    def _range_operand(self, op: str, sym: str, var: str, key: str) -> WherePred:
        """Right operand of < > <= >=: a number literal or a quoted string only."""
        self.skip_ws()
        ch = self.s[self.i : self.i + 1]
        if ch and ch in "'\"":
            val, self.i = _parse_string(self.s, self.i)
            lit = str(val)
            if _RE_FIELD_NUM.fullmatch(lit):
                raise ParseError(
                    f"WHERE {sym} on {var}.{key}: quoted number '{lit}'; use a number literal",
                    self.line_no,
                    code="where_type_mismatch",
                )
            return WherePred(op=op, var=var, key=key, value=lit, vtype="str")
        m = _RE_RANGE_NUM.match(self.s, self.i)
        if m:
            nxt = self.s[m.end() : m.end() + 1]
            if not nxt or not (nxt.isalnum() or nxt in "_.$"):
                self.i = m.end()
                return WherePred(op=op, var=var, key=key, value=m.group(0), vtype="num")
        _unsupported_pred(f"{sym} operand", self.line_no)
        raise AssertionError("unreachable")


def eval_where(rec: Any, pred: WherePred) -> bool:
    """Whether *rec* satisfies a honoured WHERE tree (UNKNOWN counts as no match)."""
    return _eval3(rec, pred) is True


def _eval3(rec: Any, pred: WherePred) -> bool | None:
    """Three-valued WHERE: None is UNKNOWN.

    UNKNOWN comes from a range op on a missing, mistyped or non-finite field.
    AND / OR evaluate every child before combining, so a where_type_mismatch
    refusal does not depend on sibling order.
    """
    op = pred.op
    if op == "TRUE":
        return True
    if op == "FALSE":
        return False
    if op == "AND":
        vals = [_eval3(rec, c) for c in pred.children]
        if False in vals:
            return False
        return None if None in vals else True
    if op == "OR":
        vals = [_eval3(rec, c) for c in pred.children]
        if True in vals:
            return True
        return None if None in vals else False
    if op == "NOT":
        v = _eval3(rec, pred.children[0])
        return None if v is None else not v
    raw = str(rec.fields.get(pred.key, ""))
    if pred.rkey:
        return compare_props(raw, str(rec.fields.get(pred.rkey, "")), op)
    if op in ("LT", "GT", "LE", "GE"):
        return _eval_range(raw, op, pred.value, pred.vtype, pred.var, pred.key)
    if op == "EQ":
        return raw == pred.value
    if op == "NE":
        return raw != pred.value
    if op == "CONTAINS":
        return pred.value in raw
    if op == "STARTS":
        return raw.startswith(pred.value)
    if op == "ENDS":
        return raw.endswith(pred.value)
    if op == "REGEX":
        return re.search(pred.value, raw) is not None
    if op == "IN":
        return pred.value in _field_as_list(raw)
    return False


def compare_props(left: str, right: str, op: str) -> bool | None:
    """``left <op> right`` for two stored values (issue #341); None is UNKNOWN.

    A missing (empty) side is UNKNOWN. ``=`` / ``<>`` compare the stored text, as
    a literal ``=`` does. ``<`` ``>`` ``<=`` ``>=`` compare numbers when both
    sides are numbers and text when neither is; a number against text, or a
    non-finite number, is UNKNOWN. CONTAINS / STARTS WITH / ENDS WITH are text.
    """
    if not left or not right:
        return None
    if op == "EQ":
        return left == right
    if op == "NE":
        return left != right
    if op == "CONTAINS":
        return right in left
    if op == "STARTS":
        return left.startswith(right)
    if op == "ENDS":
        return left.endswith(right)
    if op not in ("LT", "GT", "LE", "GE"):
        return None
    l_num = _RE_FIELD_NUM.fullmatch(left) is not None
    r_num = _RE_FIELD_NUM.fullmatch(right) is not None
    if l_num != r_num:
        return None
    a: Any = left
    b: Any = right
    if l_num:
        a, b = _as_number(left), _as_number(right)
        for v in (a, b):
            if isinstance(v, float) and not math.isfinite(v):
                return None
    if op == "LT":
        return bool(a < b)
    if op == "GT":
        return bool(a > b)
    if op == "LE":
        return bool(a <= b)
    return bool(a >= b)


def _eval_range(
    raw: str, op: str, value: str, vtype: str, var: str = "", key: str = ""
) -> bool | None:
    if not raw:
        return None
    numeric = _RE_FIELD_NUM.fullmatch(raw) is not None
    left: Any
    right: Any
    if vtype == "num":
        if not numeric:
            return None
        left = _as_number(raw)
        if isinstance(left, float) and not math.isfinite(left):
            return None
        right = _as_number(value)
    elif vtype == "str":
        if numeric:
            raise MemNetError(
                "where_type_mismatch",
                f"WHERE {_RANGE_SYMS[op]} on {var}.{key}: stored number vs quoted string; "
                "use a number literal",
            )
        left, right = raw, value
    else:
        return None
    if op == "LT":
        return bool(left < right)
    if op == "GT":
        return bool(left > right)
    if op == "LE":
        return bool(left <= right)
    return bool(left >= right)


def _as_number(text: str) -> int | float:
    if _RE_FIELD_INT.fullmatch(text):
        try:
            return int(text)
        except ValueError:  # past Python's int digit limit
            pass
    return float(text)


def _field_as_list(raw: str) -> list[str]:
    text = raw.strip()
    if text.startswith("["):
        try:
            val = json.loads(text)
            if isinstance(val, list):
                return [str(x) for x in val]
        except json.JSONDecodeError:
            pass
    if not text:
        return []
    return [p.strip() for p in text.split(",") if p.strip()]


def _where_true_only(stmt: str) -> bool:
    """True when every WHERE in *stmt* is the tautology ``true``."""
    stripped = re.sub(r"\bWHERE\s+true\b", " ", stmt, flags=re.IGNORECASE)
    return re.search(r"\bWHERE\b", stripped, re.IGNORECASE) is None


def looks_like_gql(line: str) -> bool:
    """True when a non-empty line is gated GQL mutate or shaped present."""
    s = line.strip().lstrip("\ufeff")
    if not s or s.startswith("@"):
        return False
    # Section markers (pin-map / seed grouping) — not # comments
    if s.startswith("##"):
        return True
    if s.startswith("#"):
        return False
    if _STMT_START.match(s):
        return True
    if s.startswith("(") and (")-[" in s or s.endswith(")")):
        return True
    # Continuation of a prior MATCH/CREATE batch line (property-only rare)
    if s.upper().startswith("SET ") or s.upper().startswith("DELETE "):
        return True
    return False


def looks_like_legacy_layer_or_tier_a(line: str) -> bool:
    """Detect retired Layer / Tier A agent lines (reject on product path)."""
    s = line.strip().lstrip("\ufeff")
    if not s or s.startswith("#") or s.startswith("@"):
        return False
    if s.startswith(("+", "~", "-")) and not s.upper().startswith("DELETE"):
        # Tier A mutate ops; GQL uses CREATE/MATCH/MERGE/DELETE words
        return True
    if re.match(r"^LAW[A-Za-z0-9_.-]+\s+\w+", s) and not s.upper().startswith("CREATE"):
        return True
    # Tier A / Layer present: KIND [id] or CST [id] ; …
    if re.match(rf"^({_LABEL})\s+\[({_IDENT})\]", s):
        return True
    # Layer bare edge: E_x [a] --rel--> [b] or [a.port] --bind--> …
    if re.search(r"--[A-Za-z_].*-->", s) or re.search(r"--\([A-Za-z]", s):
        return True
    if "ports=" in s or "law=" in s:
        return True
    return False


# ---------------------------------------------------------------------------
# Property / value scanner
# ---------------------------------------------------------------------------


def _skip_ws(s: str, i: int) -> int:
    while i < len(s) and s[i].isspace():
        i += 1
    return i


def _parse_string(s: str, i: int) -> tuple[str, int]:
    quote = s[i]
    if quote not in "'\"":
        raise ParseError(f"expected string at {i}")
    i += 1
    out: list[str] = []
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            mapping = {"\\": "\\", "'": "'", '"': '"', "n": "\n", "r": "\r", "t": "\t"}
            if nxt not in mapping:
                raise ParseError(f"unknown string escape \\{nxt}")
            out.append(mapping[nxt])
            i += 2
            continue
        if ch == quote:
            return "".join(out), i + 1
        out.append(ch)
        i += 1
    raise ParseError("unterminated string")


def _parse_value(s: str, i: int) -> tuple[Any, int]:
    i = _skip_ws(s, i)
    if i >= len(s):
        raise ParseError("expected value")
    ch = s[i]
    if ch in "'\"":
        return _parse_string(s, i)
    if ch == "{":
        return _parse_map(s, i)
    if ch == "[":
        return _parse_list(s, i)
    if ch == "$":
        # No parameter binding exists: storing "$name" as text would be a silent
        # data bug, so refuse (profile section 1.4).
        m = re.match(rf"\$({_IDENT})", s[i:])
        name = f"${m.group(1)}" if m else "$"
        raise ParseError(
            f"parameter {name} is not supported; write the value as a literal",
            code="parameter_unsupported",
        )
    # number / bool / bare ident (unquoted id-like)
    m = re.match(r"-?\d+(?:\.\d+)?", s[i:])
    if m:
        raw = m.group(0)
        val: Any = float(raw) if "." in raw else int(raw)
        return val, i + m.end()
    m = re.match(r"(?i)true\b", s[i:])
    if m:
        return True, i + m.end()
    m = re.match(r"(?i)false\b", s[i:])
    if m:
        return False, i + m.end()
    m = re.match(r"(?i)null\b", s[i:])
    if m:
        return None, i + m.end()
    m = re.match(rf"({_IDENT})", s[i:])
    if m:
        return m.group(1), i + m.end()
    raise ParseError(f"unrecognised value near {s[i : i + 20]!r}")


def _parse_map(s: str, i: int) -> tuple[dict[str, Any], int]:
    i = _skip_ws(s, i)
    if i >= len(s) or s[i] != "{":
        raise ParseError("expected '{'")
    i += 1
    props: dict[str, Any] = {}
    i = _skip_ws(s, i)
    if i < len(s) and s[i] == "}":
        return props, i + 1
    while i < len(s):
        i = _skip_ws(s, i)
        m = re.match(rf"({_IDENT})\s*:", s[i:])
        if not m:
            raise ParseError(f"expected key: near {s[i : i + 20]!r}")
        key = m.group(1)
        i += m.end()
        val, i = _parse_value(s, i)
        props[key] = val
        i = _skip_ws(s, i)
        if i < len(s) and s[i] == ",":
            i += 1
            continue
        if i < len(s) and s[i] == "}":
            return props, i + 1
        raise ParseError(f"expected ',' or '}}' near {s[i : i + 20]!r}")
    raise ParseError("unterminated map")


def _parse_list(s: str, i: int) -> tuple[list[Any], int]:
    i = _skip_ws(s, i)
    if i >= len(s) or s[i] != "[":
        raise ParseError("expected '['")
    i += 1
    items: list[Any] = []
    i = _skip_ws(s, i)
    if i < len(s) and s[i] == "]":
        return items, i + 1
    while i < len(s):
        val, i = _parse_value(s, i)
        items.append(val)
        i = _skip_ws(s, i)
        if i < len(s) and s[i] == ",":
            i += 1
            continue
        if i < len(s) and s[i] == "]":
            return items, i + 1
        raise ParseError("expected ',' or ']' in list")
    raise ParseError("unterminated list")


def parse_props(text: str | None) -> dict[str, Any]:
    if not text or not text.strip():
        return {}
    props, end = _parse_map(text.strip(), 0)
    if end != len(text.strip()):
        raise ParseError("trailing junk after property map")
    return props


def _value_to_store(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, (dict, list)):
        return json.dumps(val, ensure_ascii=True, separators=(",", ":"))
    return str(val)


def _props_to_fields(props: dict[str, Any], *, skip: set[str] | None = None) -> list[Field]:
    skip = skip or set()
    out: list[Field] = []
    for k, v in props.items():
        if k in skip:
            continue
        out.append(Field(key=k, op="=", value=_value_to_store(v)))
    return out


def _nickname_from_props(props: dict[str, Any]) -> str:
    """Optional nickname property. leftover NEW is omitted (not minted)."""
    if "id" not in props:
        return ""
    raw = props["id"]
    if raw is None:
        return ""
    text = str(raw)
    if text.upper() == "NEW" or text.startswith("$"):
        return ""
    return text


def _id_from_props(props: dict[str, Any], default: str = "") -> str:
    nick = _nickname_from_props(props)
    return nick if nick else default


def _props_as_str(props: dict[str, Any], *, skip: set[str] | None = None) -> dict[str, str]:
    skip = skip or set()
    out: dict[str, str] = {}
    for k, v in props.items():
        if k in skip:
            continue
        out[k] = _value_to_store(v)
    return out


# ---------------------------------------------------------------------------
# Statement splitting
# ---------------------------------------------------------------------------


def _split_statements(text: str) -> list[tuple[int, str]]:
    """Return (start_line_no, statement_text) for each GQL statement."""
    statements: list[tuple[int, str]] = []
    buf: list[str] = []
    start_line = 1

    for line_no, raw in enumerate(split_lf_lines(text), start=1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("##"):
            if buf:
                statements.append((start_line, " ".join(buf)))
                buf = []
            statements.append((line_no, s))
            continue
        if _STMT_START.match(s) or (s.startswith("(") and not buf):
            if buf:
                prev_u = buf[0].upper()
                su = s.upper()
                # MATCH … CREATE (a)-[:R]->(b) / SET / DELETE — same query.
                # Do NOT swallow a following CREATE (:Label …) node into the MATCH.
                rel_create = su.startswith("CREATE") and "-[" in s
                continue_match = prev_u.startswith("MATCH") and (
                    rel_create or su.startswith(("SET", "DELETE", "DETACH"))
                )
                continue_merge = prev_u.startswith("MERGE") and su.startswith("SET")
                if continue_match or continue_merge:
                    buf.append(s)
                    continue
                statements.append((start_line, " ".join(buf)))
            buf = [s]
            start_line = line_no
            continue
        if not buf:
            buf = [s]
            start_line = line_no
        else:
            buf.append(s)
    if buf:
        statements.append((start_line, " ".join(buf)))
    return statements


def _parse_node_patterns(chunk: str) -> tuple[list[_NodePattern], int, str]:
    """Parse MATCH pattern list: (a:L {…}), (b {id:…})."""
    patterns: list[_NodePattern] = []
    i = 0
    s = chunk.strip()
    while i < len(s):
        i = _skip_ws(s, i)
        if i >= len(s):
            break
        if s[i] == ",":
            i += 1
            continue
        if s[i] != "(":
            break
        i += 1
        i = _skip_ws(s, i)
        var = None
        label = None
        m = re.match(rf"({_IDENT})", s[i:])
        if m and not s[i : i + m.end()].startswith(":"):
            # var name (not a bare ':Label')
            var = m.group(1)
            i += m.end()
            i = _skip_ws(s, i)
        if i < len(s) and s[i] == ":":
            i += 1
            m = re.match(rf"({_LABEL})", s[i:])
            if not m:
                raise ParseError("expected label after ':'")
            label = m.group(1)
            i += m.end()
            i = _skip_ws(s, i)
        props: dict[str, Any] = {}
        if i < len(s) and s[i] == "{":
            props, i = _parse_map(s, i)
            i = _skip_ws(s, i)
        inline_where: WherePred | None = None
        if re.match(r"WHERE\b", s[i:], re.IGNORECASE):
            mw = re.match(r"WHERE\b", s[i:], re.IGNORECASE)
            assert mw is not None
            wp = _WhereParser(s, None)
            wp.i = i + mw.end()
            inline_where = wp.parse()
            i = wp.i
            i = _skip_ws(s, i)
        if i >= len(s) or s[i] != ")":
            raise ParseError("expected ')' after node pattern")
        i += 1
        patterns.append(_NodePattern(var=var, label=label, props=props, where=inline_where))
        i = _skip_ws(s, i)
        if i < len(s) and s[i] == ",":
            i += 1
            continue
        break
    return patterns, i, s


def _split_match_body(body: str) -> tuple[str, str]:
    """Split MATCH body into (patterns_chunk, rest_starting_at_CREATE|SET|DELETE)."""
    upper = body.upper()
    for kw in (" CREATE ", " SET ", " DETACH ", " DELETE "):
        idx = upper.find(kw)
        if idx >= 0:
            return body[:idx].strip(), body[idx:].strip()
    return body.strip(), ""


def _parse_set_clause(set_text: str, default_var: str | None) -> list[Field]:
    """Parse SET n.k = v, n += {…}, n.id = 'x'."""
    text = set_text.strip()
    if text.upper().startswith("SET"):
        text = text[3:].strip()
    fields: list[Field] = []
    i = 0
    while i < len(text):
        i = _skip_ws(text, i)
        if i >= len(text):
            break
        m = re.match(rf"(?:({_IDENT})\s*)?\+\=\s*", text[i:])
        if m:
            # n += {…}
            i += m.end()
            props, i = _parse_map(text, i)
            fields.extend(_props_to_fields(props))
            i = _skip_ws(text, i)
            if i < len(text) and text[i] == ",":
                i += 1
            continue
        m = re.match(rf"(?:({_IDENT})\.)?({_IDENT})\s*=\s*", text[i:])
        if not m:
            raise ParseError(f"bad SET clause near {text[i : i + 30]!r}")
        i += m.end()
        key = m.group(2)
        val, i = _parse_value(text, i)
        fields.append(Field(key=key, op="=", value=_value_to_store(val)))
        i = _skip_ws(text, i)
        if i < len(text) and text[i] == ",":
            i += 1
            continue
        break
    del default_var
    return fields


def _bind_port_fields(props: dict[str, Any]) -> list[Field]:
    """Map GQL fromPort/toPort/carries onto store + wire field names."""
    fields = _props_to_fields(props, skip={"id"})
    # Keep fromPort/toPort names on the item; MutateGate maps to src_port/dist_port
    return fields


def soft_validate(doc: Document) -> list[LintIssue]:
    """Grain checks: bind needs both ports; relation must not mix ports."""
    issues: list[LintIssue] = []
    for it in doc.items:
        if not isinstance(it, EdgeRec):
            continue
        keys = {f.key for f in it.fields}
        has_fp = "fromPort" in keys or "src_port" in keys
        has_tp = "toPort" in keys or "dist_port" in keys
        if it.rel == "bind":
            if not (has_fp and has_tp):
                issues.append(
                    LintIssue(
                        "error",
                        "bind_ports_required",
                        "bind relationships require fromPort and toPort",
                    )
                )
        else:
            if has_fp or has_tp:
                issues.append(
                    LintIssue(
                        "error",
                        "mixed_grain",
                        f"relation {it.rel!r} must not carry fromPort/toPort",
                    )
                )
        if any(f.key == "law" for f in it.fields):
            issues.append(
                LintIssue(
                    "error",
                    "law_on_edge",
                    "law must live on the node, never on a relationship",
                )
            )
    return issues


def parse_statement(stmt: str, line_no: int = 1) -> list[Section | NodeRec | EdgeRec]:
    s = stmt.strip()
    if not s:
        return []
    if s.startswith("##"):
        m = _RE_SECTION.match(s)
        name = m.group(1) if m else s[2:].strip()
        return [Section(name=name, raw=s)]

    # Shaped present (pin-map emit / display-only)
    if s.startswith("(") and not _STMT_START.match(s):
        return [_parse_shaped_present(s, line_no)]

    try:
        if s.upper().startswith("CREATE"):
            return [_parse_create(s, line_no)]
        if s.upper().startswith("MERGE"):
            return [_parse_merge(s, line_no)]
        if s.upper().startswith("MATCH"):
            return _parse_match(s, line_no)
        if s.upper().startswith("DETACH") or s.upper().startswith("DELETE"):
            raise ParseError(
                "DELETE requires MATCH … DETACH DELETE / DELETE (gated subset)",
                line_no,
            )
    except ParseError as exc:
        if exc.line is None:
            exc.line = line_no
        raise
    raise ParseError(f"unrecognised GQL statement: {s[:80]!r}", line_no)


def _parse_shaped_present(s: str, line_no: int) -> NodeRec | EdgeRec:
    me = _RE_SHAPED_EDGE.match(s)
    if me:
        src_label, src_props_s, rel, rel_props_s, dst_label, dst_props_s = me.groups()
        src_props = parse_props(src_props_s) if src_props_s else {}
        dst_props = parse_props(dst_props_s) if dst_props_s else {}
        rel_props = parse_props(rel_props_s) if rel_props_s else {}
        return EdgeRec(
            op=Op.PRESENT,
            edge_id=_nickname_from_props(rel_props),
            frm=_nickname_from_props(src_props),
            rel=rel,
            to=_nickname_from_props(dst_props),
            fields=_bind_port_fields(rel_props),
            raw=s,
            frm_label=src_label or "",
            to_label=dst_label or "",
            frm_props=_props_as_str(src_props),
            to_props=_props_as_str(dst_props),
        )
    mn = _RE_SHAPED_NODE.match(s)
    if mn:
        label, props_s = mn.groups()
        props = parse_props(props_s) if props_s else {}
        rid = _nickname_from_props(props)
        kind = label or ""
        return NodeRec(
            op=Op.PRESENT,
            kind=kind,
            id=rid,
            fields=_props_to_fields(props, skip={"id"}),
            raw=s,
            match_props=_props_as_str(props),
        )
    raise ParseError(f"bad shaped present line: {s[:80]!r}", line_no)


def _parse_create(s: str, line_no: int) -> NodeRec | EdgeRec:
    m = _RE_CREATE_REL.match(s)
    if m:
        frm, rel, props_s, to = m.groups()
        props = parse_props(props_s) if props_s else {}
        eid = _nickname_from_props(props)
        return EdgeRec(
            op=Op.CREATE,
            edge_id=eid,
            frm=frm,
            rel=rel,
            to=to,
            fields=_bind_port_fields(props),
            raw=s,
        )
    m = _RE_CREATE_NODE.match(s)
    if m:
        _var, label, props_s = m.groups()
        props = parse_props(props_s) if props_s else {}
        # Label optional (CREATE ()). Nickname id is optional; leftover NEW mint stays leftover.
        rid = _nickname_from_props(props)
        return NodeRec(
            op=Op.CREATE,
            kind=label or "",
            id=rid,
            fields=_props_to_fields(props, skip={"id"}),
            raw=s,
            match_props=_props_as_str(props, skip={"id"}),
        )
    raise ParseError(f"unsupported CREATE shape: {s[:80]!r}", line_no)


def _parse_merge(s: str, line_no: int) -> NodeRec:
    m = _RE_MERGE.match(s)
    if not m:
        raise ParseError(f"unsupported MERGE shape: {s[:80]!r}", line_no)
    _var, label, props_s, rest = m.groups()
    props = parse_props(props_s) if props_s else {}
    rid = _nickname_from_props(props)
    fields = _props_to_fields(props, skip={"id"})
    if rest and rest.upper().lstrip().startswith("SET"):
        fields.extend(_parse_set_clause(rest, _var))
    kind = label or ""
    match_props = _props_as_str(props)
    return NodeRec(
        op=Op.PATCH,
        kind=kind,
        id=rid,
        fields=fields,
        raw=s,
        match_props=match_props,
    )


def _parse_match(s: str, line_no: int) -> list[NodeRec | EdgeRec]:
    m = _RE_MATCH_HEAD.match(s)
    if not m:
        raise ParseError("bad MATCH", line_no)
    patterns_chunk, rest = _split_match_body(m.group(1))
    try:
        patterns, consumed, full = _parse_node_patterns(patterns_chunk)
    except ParseError as exc:
        if exc.code == "where_type_mismatch":
            # inline WHERE type refusal: not a relationship MATCH
            raise
        # Relationship MATCH: ()-[r {id:…}]-() DELETE r / … WHERE … SET r.k = v
        return _parse_match_rel(s, line_no, patterns_chunk, rest)
    tail = full[consumed:].strip()
    if tail.startswith("-") or tail.startswith("<-"):
        return _parse_match_rel(s, line_no, patterns_chunk, rest)
    where_pred: WherePred | None = None
    if tail.upper().startswith("WHERE"):
        where_pred = parse_where_clause(tail[5:].strip(), line_no)
    elif tail:
        raise ParseError(f"unsupported MATCH continuation: {tail[:60]!r}", line_no)
    inline_preds = [p.where for p in patterns if p.where is not None]
    if inline_preds:
        combined = inline_preds[0]
        for extra in inline_preds[1:]:
            combined = WherePred(op="AND", children=[combined, extra])
        where_pred = (
            WherePred(op="AND", children=[combined, where_pred])
            if where_pred is not None
            else combined
        )
    if not patterns and not rest:
        raise ParseError("MATCH needs node patterns", line_no)

    # Resolve var → id from props
    var_ids: dict[str, str] = {}
    var_pat: dict[str, _NodePattern] = {}
    for p in patterns:
        pid = _nickname_from_props(p.props)
        if p.var:
            var_pat[p.var] = p
            if pid:
                var_ids[p.var] = pid

    rest_u = rest.upper()
    if rest_u.startswith("CREATE"):
        if where_pred is not None and where_pred.op != "TRUE":
            _unsupported_pred("predicate on MATCH CREATE", line_no)
        cm = _RE_CREATE_REL.match(rest)
        if not cm:
            raise ParseError(
                "MATCH … CREATE only supports relationship create (a)-[:TYPE]->(b)",
                line_no,
            )
        frm_v, rel, props_s, to_v = cm.groups()
        props = parse_props(props_s) if props_s else {}
        frm_p = var_pat.get(frm_v)
        to_p = var_pat.get(to_v)
        frm = var_ids.get(frm_v, frm_v)
        to = var_ids.get(to_v, to_v)
        eid = _nickname_from_props(props)
        return [
            EdgeRec(
                op=Op.CREATE,
                edge_id=eid,
                frm=frm,
                rel=rel,
                to=to,
                fields=_bind_port_fields(props),
                raw=s,
                frm_label=(frm_p.label if frm_p else "") or "",
                to_label=(to_p.label if to_p else "") or "",
                frm_props=_props_as_str(frm_p.props) if frm_p else {},
                to_props=_props_as_str(to_p.props) if to_p else {},
            )
        ]

    if rest_u.startswith("SET"):
        absorb = _parse_same_thing_set(s, rest, patterns, var_pat, line_no)
        if absorb is not None:
            if where_pred is not None and where_pred.op != "TRUE":
                _unsupported_pred("predicate on SameThingAbsorb", line_no)
            return [absorb]
        if len(patterns) != 1:
            raise ParseError(
                "SET after MATCH expects one node pattern "
                "(SameThingAbsorb: MATCH (a),(b) SET a += b)",
                line_no,
            )
        p = patterns[0]
        rid = _nickname_from_props(p.props)
        fields = _parse_set_clause(rest, p.var)
        return [
            NodeRec(
                op=Op.PATCH,
                kind=p.label or "",
                id=rid,
                fields=fields,
                raw=s,
                match_props=_props_as_str(p.props),
                where=where_pred,
            )
        ]

    if rest_u.startswith("DETACH DELETE") or rest_u.startswith("DELETE"):
        if len(patterns) != 1:
            raise ParseError("DELETE after MATCH expects one node pattern", line_no)
        p = patterns[0]
        rid = _nickname_from_props(p.props)
        return [
            NodeRec(
                op=Op.DROP,
                kind=p.label or "",
                id=rid,
                fields=[],
                raw=s,
                match_props=_props_as_str(p.props),
                where=where_pred,
            )
        ]

    raise ParseError(f"unsupported MATCH continuation: {rest[:60]!r}", line_no)


def _parse_same_thing_set(
    raw: str,
    rest: str,
    patterns: list[_NodePattern],
    var_pat: dict[str, _NodePattern],
    line_no: int,
) -> NodeRec | None:
    """Parse MATCH (a),(b) SET a += b as SameThingAbsorb Commit (not MERGE-by-id)."""
    m = _RE_SAME_THING_SET.match(rest.strip())
    if not m:
        return None
    keep_v, drop_v, tail = m.group(1), m.group(2), (m.group(3) or "").strip()
    if tail.startswith("{"):
        return None
    keep = var_pat.get(keep_v)
    drop = var_pat.get(drop_v)
    if keep is None or drop is None:
        raise ParseError(
            "SameThingAbsorb SET a += b needs two MATCH variables",
            line_no,
        )
    if keep_v == drop_v:
        raise ParseError("SameThingAbsorb needs two distinct MATCH variables", line_no)
    if len(patterns) != 2:
        raise ParseError(
            "SameThingAbsorb MATCH needs exactly two node patterns",
            line_no,
        )
    extra: list[Field] = []
    if tail.startswith(","):
        extra = _parse_set_clause("SET " + tail[1:].strip(), keep_v)
    elif tail:
        raise ParseError(
            "SameThingAbsorb SET a += b allows only a trailing comma SET list",
            line_no,
        )
    return NodeRec(
        op=Op.PATCH,
        kind=keep.label or "",
        id=_nickname_from_props(keep.props),
        fields=extra,
        raw=raw,
        match_props=_props_as_str(keep.props),
        same_thing=True,
        absorb_kind=drop.label or "",
        absorb_match_props=_props_as_str(drop.props),
    )


_RE_REL_BRACKET = re.compile(
    rf"\[\s*(?:({_IDENT})\s*)?(?::({_RELTYPE}))?\s*(\{{[^{{}}]*\}})?\s*\]",
    re.IGNORECASE,
)


_RE_QUOTED = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")


def _parse_match_rel(s: str, line_no: int, chunk: str, rest: str) -> list[NodeRec | EdgeRec]:
    if (rest or "").upper().startswith("SET"):
        return _parse_match_rel_set(s, line_no, chunk, rest)
    return _parse_match_rel_delete(s, line_no, rest)


def _where_vars(pred: WherePred) -> set[str]:
    if pred.children:
        out: set[str] = set()
        for c in pred.children:
            out |= _where_vars(c)
        return out
    return {pred.var} if pred.var else set()


def _parse_match_rel_set(s: str, line_no: int, chunk: str, rest: str) -> list[NodeRec | EdgeRec]:
    """MATCH (a)-[r:TYPE {…}]->(b) WHERE <pred on r> SET r.k = v (no DELETE)."""
    m = _RE_REL_BRACKET.search(chunk)
    if not m:
        raise ParseError(f"unsupported MATCH shape: {s[:80]!r}", line_no)
    var = m.group(1) or ""
    props = parse_props(m.group(3)) if m.group(3) else {}
    eid = _nickname_from_props(props)
    frm, to, end_nodes, remainder = _rel_pattern(s, line_no, verb="SET")
    if any(p is not None and p.where is not None for p in end_nodes):
        _unsupported_pred("on relationship end with SET", line_no)
    where_pred: WherePred | None = None
    if remainder.upper().startswith("WHERE"):
        where_pred = parse_where_clause(remainder[5:].strip(), line_no)
    elif remainder:
        raise ParseError(f"unsupported MATCH continuation: {remainder[:60]!r}", line_no)
    if where_pred is None and not eid:
        raise ParseError(
            "relationship SET without WHERE or relationship {id:…} pattern is not honoured",
            line_no,
            code="unsupported_predicate",
        )
    for k, v in props.items():
        if k == "id":
            continue
        eq = WherePred(op="EQ", var=var, key=k, value=_value_to_store(v))
        where_pred = eq if where_pred is None else WherePred(op="AND", children=[eq, where_pred])
    if where_pred is not None:
        for v in sorted(_where_vars(where_pred) - {var}):
            _unsupported_pred(f"{v}.* with relationship SET (only {var or 'r'}.*)", line_no)
    set_text = _RE_QUOTED.sub("''", rest[3:])
    for sm in re.finditer(rf"({_IDENT})\s*(?:\.\s*{_IDENT}\s*=|\+=)", set_text):
        if sm.group(1) != var:
            raise ParseError(
                f"relationship SET targets {sm.group(1)!r}; SET {var or 'r'}.<key> only",
                line_no,
            )
    fields = _parse_set_clause(rest, var)
    if not fields:
        raise ParseError("relationship SET needs at least one r.<key> = <value>", line_no)
    return [
        RelSetRec(
            op=Op.PATCH,
            edge_id=eid or None,
            frm=frm,
            rel=m.group(2) or "",
            to=to,
            fields=fields,
            raw=s,
            where=where_pred,
        )
    ]


def _parse_match_rel_delete(s: str, line_no: int, rest: str) -> list[NodeRec | EdgeRec]:
    """MATCH ()-[r {id:'E1'}]-() [WHERE <pred on r>] DELETE r  (simplified gated form)."""
    if not _where_true_only(s):
        return _parse_match_rel_where_delete(s, line_no, rest)
    m = re.search(
        rf"\[\s*(?:({_IDENT})\s*)?(?::({_RELTYPE}))?\s*(\{{[^{{}}]*\}})?\s*\]",
        s,
        re.IGNORECASE,
    )
    if not m:
        raise ParseError(f"unsupported MATCH shape: {s[:80]!r}", line_no)
    props = parse_props(m.group(3)) if m.group(3) else {}
    eid = _nickname_from_props(props)
    rest_u = (rest or "").upper()
    if "DELETE" not in s.upper() and "DELETE" not in rest_u:
        raise ParseError("relationship MATCH without DELETE is not agent-read", line_no)
    frm, to = _rel_delete_ends(s, line_no)
    return [
        EdgeRec(
            op=Op.DROP,
            edge_id=eid or None,
            frm=frm,
            rel=m.group(2) or "",
            to=to,
            fields=[],
            raw=s,
        )
    ]


def _parse_match_rel_where_delete(s: str, line_no: int, rest: str) -> list[NodeRec | EdgeRec]:
    """MATCH (a)-[r:TYPE {…}]->(b) WHERE <pred on r> DELETE r (one match only)."""
    if not (rest or "").upper().startswith("DELETE"):
        raise ParseError("relationship MATCH without DELETE is not agent-read", line_no)
    m = _RE_REL_BRACKET.search(s)
    if not m:
        raise ParseError(f"unsupported MATCH shape: {s[:80]!r}", line_no)
    var = m.group(1) or ""
    props = parse_props(m.group(3)) if m.group(3) else {}
    eid = _nickname_from_props(props)
    frm, to, end_nodes, remainder = _rel_pattern(s, line_no, verb="DELETE")
    if any(p is not None and p.where is not None for p in end_nodes):
        _unsupported_pred("on relationship end with DELETE", line_no)
    if not remainder.upper().startswith("WHERE"):
        _unsupported_pred("predicate on relationship DELETE", line_no)
    where_pred = parse_where_clause(remainder[5:].strip(), line_no)
    for v in sorted(_where_vars(where_pred) - {var}):
        _unsupported_pred(f"{v}.* with relationship DELETE (only {var or 'r'}.*)", line_no)
    return [
        RelDropRec(
            op=Op.DROP,
            edge_id=eid or None,
            frm=frm,
            rel=m.group(2) or "",
            to=to,
            fields=[],
            raw=s,
            where=where_pred,
        )
    ]


def _rel_delete_ends(s: str, line_no: int) -> tuple[str, str]:
    """End-node ids for MATCH (a {id})-[r ...]->(b {id}) DELETE r."""
    frm, to, _ends, _remainder = _rel_pattern(s, line_no, verb="DELETE")
    return frm, to


def _rel_pattern(
    s: str, line_no: int, *, verb: str
) -> tuple[str, str, list[_NodePattern | None], str]:
    """End-node ids, end patterns and trailing text (WHERE …) of a relationship MATCH.

    Resolves ends the way MATCH ... CREATE does (nickname from props). An end
    that carries a label or properties but no id cannot be resolved here, and
    an undirected relationship with a constrained end is refused (direction
    would be guessed).
    """
    body_m = _RE_MATCH_HEAD.match(s)
    if not body_m:
        return "", "", [], ""
    chunk, _rest = _split_match_body(body_m.group(1))
    bracket = chunk.find("[")
    close = chunk.find("]", bracket) if bracket >= 0 else -1
    if bracket < 0 or close < 0:
        return "", "", [], ""
    left_text = chunk[:bracket].rstrip()
    lt = left_text.endswith("<-")
    if lt:
        left_text = left_text[:-2].rstrip()
    left_nodes, _, _ = _parse_node_patterns(left_text)
    arrow = chunk[close + 1 :].lstrip()
    gt = arrow.startswith("->")
    if lt and gt:
        raise ParseError(f"relationship {verb} arrow both ways is unsupported", line_no)
    if arrow.startswith("->"):
        tail = arrow[2:]
    elif arrow.startswith("-"):
        tail = arrow[1:]
    else:
        raise ParseError("unsupported MATCH shape: relationship arrow", line_no)
    directed = lt or gt
    reverse = lt
    right_nodes, consumed, full = _parse_node_patterns(tail) if tail.strip() else ([], 0, "")
    remainder = full[consumed:].strip()
    left_p = left_nodes[0] if left_nodes else None
    right_p = right_nodes[0] if right_nodes else None
    ends: list[str] = []
    for node_p in (left_p, right_p):
        if node_p is None:
            ends.append("")
            continue
        nid = _nickname_from_props(node_p.props)
        if not nid and (node_p.label or node_p.props):
            raise ParseError(
                f"relationship {verb} end needs id (label or property ends unsupported)",
                line_no,
            )
        ends.append(nid)
    if not directed and any(ends):
        raise ParseError(
            f"undirected relationship {verb} with an end id: use -> or <-",
            line_no,
        )
    if reverse:
        ends = [ends[1], ends[0]]
    return ends[0], ends[1], [left_p, right_p], remainder


def _needs_graphglot(stmt: str) -> bool:
    s = stmt.strip()
    if not s or s.startswith("#") or s.startswith("("):
        return False
    return _STMT_START.match(s) is not None


# GraphGlot accepts or rejects a statement by its shape, not by the text inside a
# string literal: its lexer keeps the text as the token value and nothing checks
# it. A bulk upload is thousands of lines of a few shapes, and GraphGlot costs
# ~3-8 ms a line, so a passed shape is remembered. Failures are never cached.
#
# A literal is folded only where our boundaries match GraphGlot's lexer (neo4j
# dialect: quotes ' and ", escapes ' doubling and backslash, comments // /* {#):
# - no backslash anywhere and no line break in the literal;
# - not doubled ('a''b'), not glued to a prefix (x'..', n'..', @'..');
# - a double-quoted literal must not hold ' before u/U: GraphGlot reads that as
#   a unicode escape;
# - outside literals: no stray quote, backtick, # or comment start.
# Anything else is parsed in full every time.
_FOLD_LITERAL = re.compile(r"'[^'\\\r\n]*'|\"[^\"\\\r\n]*\"")
_FOLD_SINGLE = re.compile(r"'[^'\\\r\n]*'")
_SHAPE_UNSAFE = re.compile(r"""["`\\'#]|//|/\*|--|\n|\r""")
_SHAPE_GLUED = re.compile(r"(['\"])(?:_\1\1|(?<=[\w@]['\"])_)")
_ACCEPTED_SHAPES: set[str] = set()
_ACCEPTED_SHAPES_MAX = 512


def _fold_literal(m: re.Match[str]) -> str:
    text = m.group(0)
    if text[0] == "'":
        return "'_'"
    if "'u" in text or "'U" in text:
        return "\\"  # unsafe marker: no fold, parse in full
    return '"_"'


def _accepted_shape(s: str) -> str | None:
    if '"' in s:
        shape = _FOLD_LITERAL.sub(_fold_literal, s)
    else:  # same result without a Python call per literal
        shape = _FOLD_SINGLE.sub("'_'", s)
    if _SHAPE_UNSAFE.search(shape.replace("'_'", "").replace('"_"', "")):
        return None
    if _SHAPE_GLUED.search(shape):
        return None
    return shape


def _accept_parse(stmt: str, line_no: int) -> None:
    """GraphGlot parse, then MemNet product gate. Does not lower."""
    s = stmt.strip()
    if looks_like_legacy_layer_or_tier_a(s):
        raise ParseError(
            "Layer / Tier A agent wire is retired (ADR-001 M2). "
            "Use gated GQL — see docs/grammar/gql-wire-profile.md",
            line_no,
            code="legacy_dialect_retired",
        )
    # GraphGlot gets every WHERE body as ``true`` (MN-REQ-14.15): it is
    # exponential in WHERE nesting; parse_statement honours or refuses the WHERE.
    s = check_statement_where_size(s, line_no)
    if not _needs_graphglot(s):
        return
    shape = _accepted_shape(s)
    if shape is not None and shape in _ACCEPTED_SHAPES:
        return
    try:
        programs = parse_program(s)
    except GraphGlotError as exc:
        raise ParseError(clean_graphglot_message(exc), line_no) from exc
    gate_msg = gate_programs(programs)
    if gate_msg:
        raise ParseError(gate_msg, line_no, code="product_gate")
    if shape is not None:
        if len(_ACCEPTED_SHAPES) >= _ACCEPTED_SHAPES_MAX:
            _ACCEPTED_SHAPES.clear()
        _ACCEPTED_SHAPES.add(shape)


def parse(text: str) -> Document:
    items: list[Section | NodeRec | EdgeRec] = []
    for line_no, stmt in _split_statements(text):
        _accept_parse(stmt, line_no)
        items.extend(parse_statement(stmt, line_no))
    return Document(items=items)


# ---------------------------------------------------------------------------
# Emit (shaped subgraph / ack)
# ---------------------------------------------------------------------------


def _escape_str(val: str) -> str:
    return (
        val.replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def _emit_value(val: str) -> str:
    if val == "":
        return "''"
    # JSON nested?
    if (val.startswith("{") and val.endswith("}")) or (val.startswith("[") and val.endswith("]")):
        try:
            obj = json.loads(val)
            return _emit_py(obj)
        except json.JSONDecodeError:
            pass
    # bool / number
    if val in ("true", "false"):
        return val
    try:
        if "." in val:
            float(val)
            return val
        int(val)
        return val
    except ValueError:
        pass
    return f"'{_escape_str(val)}'"


def _emit_py(obj: Any) -> str:
    if obj is None:
        return "null"
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, (int, float)):
        return str(obj)
    if isinstance(obj, str):
        return f"'{_escape_str(obj)}'"
    if isinstance(obj, list):
        return "[" + ", ".join(_emit_py(x) for x in obj) + "]"
    if isinstance(obj, dict):
        parts = [f"{k}: {_emit_py(v)}" for k, v in obj.items()]
        return "{" + ", ".join(parts) + "}"
    return f"'{_escape_str(str(obj))}'"


def _emit_props(props: dict[str, str], *, omit_empty: bool = True) -> str:
    parts: list[str] = []
    for k, v in props.items():
        if k in SHAPE_DROP_KEYS:
            continue
        if omit_empty and v == "":
            continue
        parts.append(f"{k}: {_emit_value(v)}")
    return "{" + ", ".join(parts) + "}"


def emit_node_shaped(
    kind: str,
    rid: str,
    fields: dict[str, str],
    *,
    include_nickname: bool = True,
) -> str:
    """Shaped present-form node. ``include_nickname=False`` for pin_map emit."""
    props: dict[str, str] = {}
    if include_nickname and rid:
        props["id"] = rid
    for k, v in fields.items():
        if k == "id" or k in SHAPE_DROP_KEYS:
            continue
        if k == "recycle" and v == "persistent":
            continue
        if v == "":
            continue
        props[k] = v
    if not kind:
        if not props:
            return "()"
        return f"({_emit_props(props)})"
    if not props:
        return f"(:{kind})"
    return f"(:{kind} {_emit_props(props)})"


def emit_edge_shaped(
    *,
    src_kind: str,
    src_id: str,
    rel: str,
    dst_kind: str,
    dst_id: str,
    edge_id: str,
    fields: dict[str, str],
    include_nickname: bool = True,
) -> str:
    rel_props: dict[str, str] = {}
    if include_nickname and edge_id:
        rel_props["id"] = edge_id
    # Prefer GQL fromPort/toPort names on the wire
    for store_key, wire_key in (
        ("fromPort", "fromPort"),
        ("toPort", "toPort"),
        ("src_port", "fromPort"),
        ("dist_port", "toPort"),
        ("carries", "carries"),
    ):
        if store_key in fields and fields[store_key]:
            rel_props[wire_key] = fields[store_key]
    for k, v in fields.items():
        if k in SHAPE_DROP_KEYS or k in (
            "id",
            "src",
            "dist",
            "relation",
            "fromPort",
            "toPort",
            "src_port",
            "dist_port",
            "carries",
            "wire",
            "at",
        ):
            continue
        if k == "recycle" and v == "persistent":
            continue
        if k == "attrs" and not v:
            continue
        if v == "":
            continue
        # note often lives in attrs
        if k == "attrs":
            rel_props.setdefault("note", v)
            continue
        rel_props[k] = v
    src_bit = emit_node_shaped(src_kind, src_id, {}, include_nickname=include_nickname)
    dst_bit = emit_node_shaped(dst_kind, dst_id, {}, include_nickname=include_nickname)
    rel_s = f":{rel} {_emit_props(rel_props)}" if rel_props else f":{rel}"
    return f"{src_bit}-[{rel_s}]->{dst_bit}"


def emit_item(it: NodeRec | EdgeRec | Section, *, as_mutate: bool = False) -> str:
    if isinstance(it, Section):
        return f"## {it.name}"
    if isinstance(it, EdgeRec):
        props = {f.key: f.value for f in it.fields}
        if it.edge_id:
            props = {"id": it.edge_id, **props}
        if as_mutate and it.op == Op.CREATE:
            # Prefer MATCH ends + CREATE when ends known; ack uses CREATE vars form
            return f"CREATE ({it.frm})-[:{it.rel} {_emit_props(props)}]->({it.to})"
        if as_mutate and it.op == Op.DROP:
            if it.edge_id:
                return f"MATCH ()-[r {{id: '{_escape_str(it.edge_id)}'}}]-() DELETE r"
            src_p = f"{{id: '{_escape_str(it.frm)}'}}" if it.frm else ""
            dst_p = f"{{id: '{_escape_str(it.to)}'}}" if it.to else ""
            rel_p = f":{it.rel}" if it.rel else ""
            return f"MATCH ({src_p})-[r{rel_p}]->({dst_p}) DELETE r"
        return emit_edge_shaped(
            src_kind="NODE",
            src_id=it.frm,
            rel=it.rel,
            dst_kind="NODE",
            dst_id=it.to,
            edge_id=it.edge_id or "",
            fields=props,
        )
    # NodeRec
    props = {f.key: f.value for f in it.fields}
    if it.id:
        props = {"id": it.id, **{k: v for k, v in props.items() if k != "id"}}
    if as_mutate and it.op == Op.CREATE:
        kind = f":{it.kind}" if it.kind else ""
        body = f"{kind} {_emit_props(props)}".strip() if props else kind
        return f"CREATE ({body})" if body else "CREATE ()"
    if as_mutate and it.op == Op.PATCH and it.same_thing:
        keep_p = dict(it.match_props) if it.match_props else {}
        drop_p = dict(it.absorb_match_props) if it.absorb_match_props else {}
        keep_l = f":{it.kind} " if it.kind else ""
        drop_l = f":{it.absorb_kind} " if it.absorb_kind else ""
        keep_m = _emit_props(keep_p) if keep_p else ""
        drop_m = _emit_props(drop_p) if drop_p else ""
        extra = ""
        if it.fields:
            extra = ", " + ", ".join(f"a.{f.key} = {_emit_value(f.value)}" for f in it.fields)
        return (f"MATCH (a {keep_l}{keep_m}), (b {drop_l}{drop_m}) SET a += b{extra}").replace(
            "  ", " "
        )
    if as_mutate and it.op == Op.PATCH:
        sets = ", ".join(f"n.{f.key} = {_emit_value(f.value)}" for f in it.fields)
        match_p = dict(it.match_props) if it.match_props else {}
        if it.id and "id" not in match_p:
            match_p["id"] = it.id
        label = f":{it.kind}" if it.kind else ""
        pat = f"{label} {_emit_props(match_p)}".strip() if match_p else label
        return f"MATCH (n {pat}) SET {sets}".replace("(n  ", "(n ")
    if as_mutate and it.op == Op.DROP:
        match_p = dict(it.match_props) if it.match_props else {}
        if it.id and "id" not in match_p:
            match_p["id"] = it.id
        label = f":{it.kind}" if it.kind else ""
        pat = f"{label} {_emit_props(match_p)}".strip() if match_p else label
        return f"MATCH (n {pat}) DETACH DELETE n".replace("(n  ", "(n ")
    return emit_node_shaped(it.kind or "", it.id, props)


def emit(doc: Document, *, as_mutate: bool = False) -> str:
    lines = [
        emit_item(it, as_mutate=as_mutate)
        for it in doc.items
        if not isinstance(it, Section) or True
    ]
    return "\n".join(lines) + ("\n" if lines else "")


def round_trip_ok(text: str) -> bool:
    try:
        doc = parse(text)
        soft_validate(doc)
        return True
    except ParseError:
        return False
