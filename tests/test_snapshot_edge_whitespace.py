"""Snapshot emit is lossless at the two ends of a record payload.

The loader strips each line and the ``:\\s*`` after the tag, so whitespace at the
start of the first value or the end of the last value used to vanish on reload,
and save refused ``snapshot_unsaveable``. Emit now writes those characters as
``\\xHH`` or ``\\uHHHH``, which ``split_payload`` has always decoded. Claims:

- every value mutate accepts saves and reloads as stored (fuzz and every
  ``str.isspace`` character at both edges);
- a session with no edge whitespace emits the bytes it emitted before;
- the 0.21.0 loader reads the new lines back to the stored values.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
import sys
import tarfile
from io import BytesIO
from pathlib import Path

import pytest

from memnet.exceptions import MemNetError
from memnet.gql import _escape_str
from memnet.in_process_engine import run_argv
from memnet.session import SessionStore
from memnet.session_bytes import full_recount_total, incremental_total
from memnet.snapshot import load_snapshot_text, snapshot_text

REPO = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "snapshot-0.21.0-no-edge-space.snap"
RELEASE_0_21_0 = "cd371f6"  # "Release 0.21.0 (#291)"
MAPS = ("SCHEMA PRT ; fields=id name role", "SCHEMA DOC ; fields=title body")
# Every character str.strip() and the loader's ``\s`` remove.
STRIP_CHARS = [chr(c) for c in range(sys.maxunicode + 1) if chr(c).isspace()]
# Fuzz alphabet: strip whitespace, splitlines separators and escapes.
ALPHA = ["a", "b", " ", "\t", "\xa0", "　", "\x1f", " ", "\x85", "|", "\\"]
ALPHA += ["\n", "\r", "\x0b", " ", "x y", "-", "\\x20", "\\u3000"]


def _open() -> str:
    argv = ["session", "open", "--ttl", "60"]
    for line in MAPS:
        argv += ["--map", line]
    out = run_argv(argv)
    assert out["exit_code"] == 0, out
    return out["stdout"].split("@SESSION:", 1)[1].split("|", 1)[0].strip()


def _q(value: str) -> str:
    return "'" + _escape_str(value) + "'"


def _mutate(sid: str, statement: str) -> dict:
    return run_argv(["mutate", "--stdin", "--session", sid], stdin=statement + "\n")


def _values(ss: SessionStore) -> list[tuple[str, dict[str, str]]]:
    """Rows in write order: tag and non-empty fields, edge ends as endpoint ids.

    A reload adds empty columns and a minted id to an id-less row; neither is a
    value mutate stored.
    """
    by_hid = ss.store._by_hid
    rows = []
    for rid in ss.store.write_order:
        rec = by_hid.get(rid)
        if rec is None:
            continue
        fields = {k: v for k, v in rec.fields.items() if v}
        if rec.tag == "DOC":
            fields.pop("id", None)
        for end in ("src", "dist"):
            if end in fields and fields[end] in by_hid:
                fields[end] = by_hid[fields[end]].fields.get("id", "")
        rows.append((rec.tag, fields))
    return rows


def _assert_round_trip(sid: str) -> str:
    ss = SessionStore(sid)
    text = snapshot_text(ss)
    assert _values(load_snapshot_text(text)) == _values(ss)
    return text


@pytest.mark.parametrize("ch", STRIP_CHARS, ids=lambda c: f"U+{ord(c):04X}")
def test_every_strip_character_round_trips_at_both_edges(memnet_temp, ch):
    sid = _open()
    statements = [
        # last declared column, first column of an id-less tag, whole value
        f"CREATE (:PRT {{id: 'P1', name: {_q(ch + 'n' + ch)}, role: {_q('r' + ch)}}})",
        f"CREATE (:DOC {{title: {_q(ch + 't' + ch)}, body: {_q(ch)}}})",
        f"CREATE (:DOC {{title: {_q(ch * 2)}, body: 'b'}})",
        # last column is an undeclared key
        f"CREATE (:PRT {{id: 'P2', name: 'n', role: {_q(ch)}, zz: {_q('z' + ch * 2)}}})",
    ]
    for statement in statements:
        out = _mutate(sid, statement)
        assert out["exit_code"] == 0, out
    _assert_round_trip(sid)


def _statement(rng: random.Random, n: int) -> tuple[str | None, int]:
    def val() -> str:
        return "".join(rng.choice(ALPHA) for _ in range(rng.randint(0, 4)))

    k = rng.randrange(5)
    if k == 0:
        n += 1
        return f"CREATE (:PRT {{id: 'P{n}', name: {_q(val())}, role: {_q(val())}}})", n
    if k == 1:
        n += 1
        props = f"id: 'P{n}', name: {_q(val())}, role: {_q(val())}, zz: {_q(val())}"
        return f"CREATE (:PRT {{{props}}})", n
    if k == 2:
        return f"CREATE (:DOC {{title: {_q(val())}, body: {_q(val())}}})", n
    if k == 3 and n >= 2:
        a, b = rng.sample(range(1, n + 1), 2)
        return (
            f"MATCH (a:PRT {{id: 'P{a}'}}), (b:PRT {{id: 'P{b}'}}) "
            f"CREATE (a)-[:links {{note: {_q(val())}}}]->(b)",
            n,
        )
    if n >= 1:
        key = rng.choice(["name", "role", "zz"])
        return f"MATCH (x:PRT {{id: 'P{rng.randint(1, n)}'}}) SET x.{key} = {_q(val())}", n
    return None, n


@pytest.mark.parametrize("seed", range(40))
def test_every_accepted_mutate_leaves_the_session_saveable(memnet_temp, seed):
    """Fuzz public mutate; after each accepted statement the session saves and
    reloads as stored (the conftest ledger check runs on every write too)."""
    rng = random.Random(seed)
    sid = _open()
    n = accepted = 0
    for _ in range(12):
        statement, n = _statement(rng, n)
        if statement is None or _mutate(sid, statement)["exit_code"] != 0:
            continue
        accepted += 1
        try:
            _assert_round_trip(sid)
        except MemNetError as exc:
            pytest.fail(f"accepted {statement!r} left the session unsaveable: {exc}")
    assert accepted


# --- sessions that already saved: the same bytes


def _fixture_session() -> str:
    """The session the fixture was saved from at 0.21.0: inner whitespace,
    separators and escapes, but no whitespace at a payload edge."""
    sid = _open()
    rows = [
        ("PRT", {"id": "P1", "name": "a b", "role": "r"}),
        ("PRT", {"id": "P2", "name": " n", "role": "q\n"}),
        ("DOC", {"title": "\nt ", "body": "b "}),
        ("DOC", {"title": "\x1ct", "body": "a | b \\ c\\x20"}),
        ("PRT", {"id": "P3", "name": "n\t", "role": "　r\r", "zz": "\x85"}),
    ]
    statements = [
        f"CREATE (:{tag} {{{', '.join(f'{k}: {_q(v)}' for k, v in props.items())}}})"
        for tag, props in rows
    ]
    statements.append(
        "MATCH (a:PRT {id: 'P1'}), (b:PRT {id: 'P3'}) "
        f"CREATE (a)-[:links {{note: {_q(' hi ')}}}]->(b)"
    )
    for statement in statements:
        out = _mutate(sid, statement)
        assert out["exit_code"] == 0, out
    return sid


def _fixture_after_law_drop(fixture: str) -> str:
    """The 0.21.0 fixture as this build resaves it: its SCHEMA LAW line is dropped on load.

    Every old snapshot carries SCHEMA LAW, because LAW was a fixed tag in every map.
    MN-REQ-16.2 drops that line, so an old snapshot resaves without it; a snapshot
    this build writes has no SCHEMA LAW and still resaves byte for byte.
    """
    return "".join(
        ln for ln in fixture.splitlines(keepends=True) if not ln.startswith("SCHEMA LAW ")
    )


def _body(text: str) -> str:
    """From the map section on, minted nicks masked: the header carries the session
    id and clocks, and a minted nick hashes the process-wide row handle."""
    return re.sub(r"sn_doc_[0-9a-f]{16}", "sn_doc_*", text[text.index("# map") :])


def test_session_without_edge_whitespace_emits_the_0_21_0_bytes(memnet_temp):
    fixture = FIXTURE.read_text(encoding="utf-8")
    assert _body(snapshot_text(SessionStore(_fixture_session()))) == _body(
        _fixture_after_law_drop(fixture)
    )


def test_old_snapshot_loads_the_same_graph_and_resaves_byte_identical(memnet_temp):
    fixture = FIXTURE.read_text(encoding="utf-8")
    loaded = load_snapshot_text(fixture, keep_id=True, preserve_clocks=True)
    assert _values(loaded) == _values(SessionStore(_fixture_session()))
    assert snapshot_text(loaded) == _fixture_after_law_drop(fixture)


# --- the 0.21.0 loader reads the new lines


_OLD_LOADER = """
import json, sys
from memnet import __file__ as where
from memnet.snapshot import load_snapshot_text
assert where.startswith(sys.argv[2]), where
ss = load_snapshot_text(open(sys.argv[1], encoding="utf-8").read())
rows = [(r.tag, r.fields) for r in (ss.store._by_hid[h] for h in ss.store.write_order)]
print(json.dumps(rows))
"""


def _old_source(root: Path) -> Path:
    if shutil.which("git") is None:
        pytest.skip("git is not installed; the 0.21.0 loader comes from git history")
    git = ["git", "-C", str(REPO)]
    probe = subprocess.run([*git, "cat-file", "-e", f"{RELEASE_0_21_0}^{{commit}}"], timeout=60)
    if probe.returncode != 0:
        pytest.skip(f"commit {RELEASE_0_21_0} (0.21.0) is not in this clone (shallow?)")
    archive = subprocess.run(
        [*git, "archive", "--format=tar", RELEASE_0_21_0, "parts/common/memnet"],
        capture_output=True,
        timeout=60,
        check=True,
    )
    with tarfile.open(fileobj=BytesIO(archive.stdout)) as tar:
        tar.extractall(root, filter="data")
    return root / "parts" / "common" / "memnet"


def test_0_21_0_loader_reads_escaped_edges_as_the_stored_values(memnet_temp, tmp_path):
    src = _old_source(tmp_path / "old")
    sid = _open()
    edge = "".join(STRIP_CHARS)
    statements = [
        f"CREATE (:PRT {{id: 'P1', name: {_q(edge + 'n')}, role: {_q('r' + edge)}}})",
        f"CREATE (:DOC {{title: {_q(edge + 't')}, body: 'b'}})",
        f"CREATE (:PRT {{id: 'P2', name: 'n', role: 'q', zz: {_q('z' + edge)}}})",
    ]
    for statement in statements:
        out = _mutate(sid, statement)
        assert out["exit_code"] == 0, out
    ss = SessionStore(sid)
    path = tmp_path / "new.snap"
    path.write_text(snapshot_text(ss), encoding="utf-8")
    got = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            f"import sys; sys.path.insert(0, {str(src)!r})\n" + _OLD_LOADER,
        ]
        + [str(path), str(src)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert got.returncode == 0, got.stderr
    stored = [
        (rec.tag, dict(rec.fields)) for rec in (ss.store._by_hid[h] for h in ss.store.write_order)
    ]
    loaded = [(tag, fields) for tag, fields in json.loads(got.stdout)]
    for (tag, want), (old_tag, have) in zip(stored, loaded, strict=True):
        assert old_tag == tag
        assert {k: have[k] for k in want if k != "id" or tag != "DOC"} == {
            k: v for k, v in want.items() if k != "id" or tag != "DOC"
        }


# --- write-time caps count the escape bytes


def test_line_cap_counts_the_edge_escape_bytes(memnet_temp, monkeypatch):
    """``@PRT: P1|n|`` is 11 bytes and a trailing space emits as 4 (``\\x20``)."""
    monkeypatch.setenv("MEMNET_MAX_LINE_BYTES", "64")
    sid = _open()
    at_cap = _mutate(sid, f"CREATE (:PRT {{id: 'P1', name: 'n', role: {_q('r' * 49 + ' ')}}})")
    assert at_cap["exit_code"] == 0, at_cap
    over = _mutate(sid, f"MATCH (x:PRT {{id: 'P1'}}) SET x.role = {_q('r' * 50 + ' ')}")
    assert over["exit_code"] != 0
    assert "@ERR: limit_exceeded|line_bytes 65/64" in over["stderr"]
    line = next(ln for ln in _assert_round_trip(sid).splitlines() if ln.startswith("@PRT:"))
    assert len(line.encode("utf-8")) == 64


def test_byte_ledger_matches_the_file_as_a_tag_widens_and_narrows(memnet_temp):
    """The incremental total stays equal to a full recount of the emitted lines while
    the column that ends the line changes, an undeclared value ending in whitespace
    included."""
    sid = _open()
    steps = [
        "CREATE (:PRT {id: 'P1', name: 'n', role: 'r '})",
        "CREATE (:PRT {id: 'P2', name: 'n', role: 'q', zz: 'z'})",  # zz ends the line
        "MATCH (x:PRT {id: 'P2'}) SET x.zz = 'z '",
        "MATCH (x:PRT {id: 'P2'}) SET x.zz = 'z'",
        "MATCH (x:PRT {id: 'P2'}) DETACH DELETE x",  # role ends the line again
        "CREATE (:DOC {title: '　t', body: 'b'})",
    ]
    for statement in steps:
        out = _mutate(sid, statement)
        assert out["exit_code"] == 0, (statement, out)
        ss = SessionStore(sid)
        assert incremental_total(ss) == full_recount_total(ss), statement
        text = _assert_round_trip(sid)
        body = text[text.index("# map") :].splitlines()
        lines = [ln for ln in body if ln.startswith(("SCHEMA ", "@PRT:", "@DOC:", "@EDG:"))]
        assert full_recount_total(ss) == sum(len(ln.encode("utf-8")) for ln in lines)
