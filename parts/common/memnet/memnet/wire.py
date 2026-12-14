"""Wire-format line parsing and emission."""

from __future__ import annotations

import re

# Python str.splitlines() separators. Snapshot records split on LF only;
# these MUST be escaped so load cannot FIELD_COUNT-split a property.
_SPLITLINES_ESC: dict[str, str] = {
    "\n": "\\n",
    "\r": "\\r",
    "\x0b": "\\v",
    "\x0c": "\\f",
    "\x1c": "\\x1c",
    "\x1d": "\\x1d",
    "\x1e": "\\x1e",
    "\x85": "\\x85",
    "\u2028": "\\u2028",
    "\u2029": "\\u2029",
}
SPLITLINES_SEPARATORS: tuple[str, ...] = tuple(_SPLITLINES_ESC)
# Extra UTF-8 bytes each escaped char adds on the wire (backslash and pipe
# double; \x1c/\x1d/\x1e grow 4x, the worst case).
_ESC_EXTRA: dict[str, int] = {
    "\\": 1,
    "|": 1,
    **{ch: len(esc) - len(ch.encode("utf-8")) for ch, esc in _SPLITLINES_ESC.items()},
}
_ESC_TABLE = str.maketrans({"\\": "\\\\", "|": "\\|", **_SPLITLINES_ESC})
_HEX = frozenset("0123456789abcdefABCDEF")


def split_lf_lines(text: str) -> list[str]:
    """Split on LF only and strip one trailing CR from each line.

    Empty text is no lines. MUST NOT use str.splitlines() — that also
    breaks on CR, VT, FF, FS, GS, RS, NEL, LS, and PS. Snapshot records
    and mutate statement/stdin lines share this rule.
    """
    if text == "":
        return []
    if text.endswith("\n"):
        text = text[:-1]
    lines: list[str] = []
    for raw in text.split("\n"):
        if raw.endswith("\r"):
            raw = raw[:-1]
        lines.append(raw)
    return lines


def split_snapshot_lines(text: str) -> list[str]:
    """Record split for leftover snapshots: LF only, optional CRLF trim.

    MUST NOT use str.splitlines() — that splits on CR / VT / FF / NEL / LS / PS
    before unescape and yields FIELD_COUNT.
    """
    if text == "":
        return [""]
    return split_lf_lines(text)


# split_payload (issue #342). The per-char loop it replaced is kept as the reference in
# tests/test_split_payload_vectorised.py; both functions below match it exactly.
#
# A backslash either starts an escape or, with no valid escape after it, stays literal.
# No escape token holds a second backslash except ``\\\\``, so in a run of backslashes
# the loop paired them left to right, as ``str.replace`` does. After the pairs (and then
# ``\\|``) become placeholders, every backslash left starts its own token, and the
# simple escapes and the hex escapes can be decoded by plain replaces and one regex.
# The placeholders are outside the BMP, so no ``\\xHH`` or ``\\uHHHH`` decodes to one;
# a payload that already holds one takes the token scan instead.
_P_BACKSLASH = "\U0010fffe"
_P_PIPE = "\U0010ffff"
_HEX_ESC = re.compile(r"\\(?:x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4})")
_SPLIT_TOKEN = re.compile(r"\\(?:[|\\nrvf]|x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4})|\|")
_UNESCAPE_2 = {
    "\\|": "|",
    "\\\\": "\\",
    "\\n": "\n",
    "\\r": "\r",
    "\\v": "\x0b",
    "\\f": "\x0c",
}


def _hex_char(m: re.Match[str]) -> str:
    return chr(int(m.group()[2:], 16))


def _split_scan(payload: str) -> list[str]:
    """One regex scan over escape tokens and separators (the placeholder fallback)."""
    fields: list[str] = []
    parts: list[str] = []
    pos = 0
    for m in _SPLIT_TOKEN.finditer(payload):
        start = m.start()
        if start > pos:
            parts.append(payload[pos:start])
        token = m.group()
        if token == "|":
            fields.append("".join(parts))
            parts = []
        elif len(token) == 2:
            parts.append(_UNESCAPE_2[token])
        else:
            parts.append(chr(int(token[2:], 16)))
        pos = m.end()
    parts.append(payload[pos:])
    fields.append("".join(parts))
    return fields


def split_payload(payload: str) -> list[str]:
    """Split a payload on unescaped ``|`` and decode the escapes that ``join_payload``
    and ``escape_payload_edges`` write."""
    if "\\" not in payload:
        return payload.split("|")
    if _P_BACKSLASH in payload or _P_PIPE in payload:
        return _split_scan(payload)
    held = payload.replace("\\\\", _P_BACKSLASH).replace("\\|", _P_PIPE)
    fields = held.split("|")
    for i, field in enumerate(fields):
        if "\\" in field:
            field = (
                field.replace("\\n", "\n")
                .replace("\\r", "\r")
                .replace("\\v", "\x0b")
                .replace("\\f", "\x0c")
            )
            if "\\x" in field or "\\u" in field:
                field = _HEX_ESC.sub(_hex_char, field)
        if _P_BACKSLASH in field:
            field = field.replace(_P_BACKSLASH, "\\")
        if _P_PIPE in field:
            field = field.replace(_P_PIPE, "|")
        fields[i] = field
    return fields


def join_payload(fields: list[str]) -> str:
    return "|".join(field.translate(_ESC_TABLE) for field in fields)


def escaped_utf8_len(value: str) -> int:
    """UTF-8 byte length of ``value`` once escaped by ``join_payload``."""
    n = len(value.encode("utf-8"))
    for ch, extra in _ESC_EXTRA.items():
        if ch in value:
            n += value.count(ch) * extra
    return n


# Snapshot load strips each line and the ``:\s*`` after the tag, so whitespace at
# either end of a payload would not reload. Snapshot emit writes it as \xHH or
# \uHHHH (every str.isspace character is in the BMP); split_payload has always
# decoded both, after the strip.
def _edge_escape(run: str) -> str:
    return "".join(f"\\x{ord(ch):02x}" if ord(ch) < 0x100 else f"\\u{ord(ch):04x}" for ch in run)


def _edge_extra(run: str) -> int:
    return len(_edge_escape(run)) - len(run.encode("utf-8"))


def escape_payload_edges(payload: str) -> str:
    """``payload`` with the whitespace that load would strip at its two ends escaped."""
    head = len(payload) - len(payload.lstrip())
    if head == len(payload):
        return _edge_escape(payload)
    tail = len(payload) - len(payload.rstrip())
    if not head and not tail:
        return payload
    end = len(payload) - tail
    return _edge_escape(payload[:head]) + payload[head:end] + _edge_escape(payload[end:])


def edge_escape_extra(values: list[str]) -> tuple[int, int]:
    """Bytes ``escape_payload_edges`` adds at the start and at the end of
    ``join_payload(values)``. ``|`` and every ``join_payload`` escape are not
    whitespace, so the start is inside the first value and the end inside the last."""
    first, last = values[0], values[-1]
    if not first[:1].isspace() and not last[-1:].isspace():
        return 0, 0
    lead = first.translate(_ESC_TABLE)
    head = lead[: len(lead) - len(lead.lstrip())]
    if len(values) == 1 and head == lead:
        return _edge_extra(head), 0
    trail = last.translate(_ESC_TABLE)
    return _edge_extra(head), _edge_extra(trail[len(trail.rstrip()) :])


def emit_snapshot_record_line(tag: str, values: list[str]) -> str:
    """A snapshot record line: ``emit_record_line`` with the payload edges escaped."""
    return f"@{tag}: {escape_payload_edges(join_payload(values))}"


def parse_tag_line(line: str) -> tuple[str, str]:
    m = re.match(r"^@([A-Za-z0-9_]+):\s*(.*)$", line.strip())
    if not m:
        raise ValueError("invalid wire line")
    return m.group(1).upper(), m.group(2)


def emit_record_line(tag: str, values: list[str]) -> str:
    return f"@{tag}: {join_payload(values)}"
