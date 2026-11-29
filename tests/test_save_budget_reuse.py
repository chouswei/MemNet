"""Save counts the byte budget on the lines it already emitted (MN-REQ-14.11).

``write_snapshot`` must refuse exactly as the stock check ``refuse_session_budget``
does: same code, same ``session_bytes|<running total>/<budget>`` message, the same
check order (emit and verify first), and on success the same file bytes.
"""

from __future__ import annotations

import pytest

from memnet.config import Caps
from memnet.exceptions import MemNetError
from memnet.mutate_gate import MutateGate
from memnet.session import open_session
from memnet.snapshot import refuse_session_budget, snapshot_text, write_snapshot

_SCHEMA_MARK = "# map"
_REC_MARK = "# records"


def _session(schema_file, *, proxy: bool = True, edges: bool = True, acl: bool = False):
    ss = open_session(map_file=str(schema_file), caps=Caps())
    gate = MutateGate(ss)
    for n in range(6):
        gate.apply(
            [
                f"CREATE (:PLR {{id: 'PLR_{n}', identity: '{'x' * (n * 7)}', wealth: {n}, "
                "cashflow: 0, monopoly: 0, reputation: 0, inventory: 'bag é'})"
            ],
            mode="add",
        )
    if edges:
        for n in range(5):
            gate.apply(
                [
                    f"MATCH (a:PLR {{id: 'PLR_{n}'}}), (b:PLR {{id: 'PLR_{n + 1}'}}) "
                    "CREATE (a)-[:knows]->(b)"
                ],
                mode="mutate",
            )
    if proxy:
        gate.apply(
            ["CREATE (:PROXY {id: 'P1', target_session: 'other_sess', target: 'T1'})"],
            mode="mutate",
        )
    if acl:
        ss.enable_acl()
        ss.acl.grant("alice", can_pin_map=True, can_mutate=False)
    return ss


def _schema_and_records(ss) -> tuple[list[str], list[str]]:
    """SCHEMA lines and record lines of the stock snapshot text, in file order."""
    schema: list[str] = []
    recs: list[str] = []
    section = ""
    for ln in snapshot_text(ss).splitlines():
        if ln in (_SCHEMA_MARK, "# relations", _REC_MARK):
            section = ln
            continue
        if section == _SCHEMA_MARK and ln.startswith("SCHEMA "):
            schema.append(ln)
        elif section == _REC_MARK and ln.startswith("@"):
            recs.append(ln)
    return schema, recs


def _outcome(fn):
    try:
        fn()
    except MemNetError as exc:
        return (exc.code, exc.message)
    return None


def _boundaries(ss) -> list[int]:
    """Every running-total boundary (+-1): inside SCHEMA, at each record, at the total."""
    schema, recs = _schema_and_records(ss)
    assert schema and recs
    points = [1]
    total = 0
    for ln in schema:
        total += len(ln.encode("utf-8"))
        points.append(total)
    for ln in recs:
        total += len(ln.encode("utf-8"))
        points.append(total)
    out = sorted({p + d for p in points for d in (-1, 0, 1) if p + d > 0})
    assert total in out and total - 1 in out and total + 1 in out
    return out


def _check_same(ss, tmp_path, budget: int) -> tuple | None:
    ss.caps.max_session_bytes = budget
    want = _outcome(lambda: refuse_session_budget(ss))
    want_text = snapshot_text(ss) if want is None else None
    dest = tmp_path / f"b{budget}.snap"
    got = _outcome(lambda: write_snapshot(ss, dest))
    assert got == want, budget
    if want is None:
        assert dest.read_bytes() == want_text.encode("utf-8")
    else:
        assert not dest.exists()
    return want


@pytest.mark.parametrize(
    "shape",
    [
        {"proxy": True, "edges": True, "acl": False},
        {"proxy": True, "edges": True, "acl": True},
        {"proxy": False, "edges": False, "acl": False},
    ],
    ids=["proxy_edges", "acl", "nodes_only"],
)
def test_save_budget_matches_stock_at_every_boundary(memnet_temp, schema_file, tmp_path, shape):
    ss = _session(schema_file, **shape)
    outcomes = [_check_same(ss, tmp_path, b) for b in _boundaries(ss)]
    refused = [o for o in outcomes if o is not None]
    assert refused and len(refused) < len(outcomes)  # both sides of the line were hit
    assert {o[0] for o in refused} == {"limit_exceeded"}


def test_save_budget_total_minus_one_total_and_plus_one(memnet_temp, schema_file, tmp_path):
    ss = _session(schema_file)
    schema, recs = _schema_and_records(ss)
    total = sum(len(ln.encode("utf-8")) for ln in (*schema, *recs))
    assert _check_same(ss, tmp_path, total - 1) == (
        "limit_exceeded",
        f"session_bytes|{total}/{total - 1}",
    )
    assert _check_same(ss, tmp_path, total) is None
    assert _check_same(ss, tmp_path, total + 1) is None


def test_budget_inside_schema_reports_schema_plus_first_record(memnet_temp, schema_file, tmp_path):
    """Stock sums every SCHEMA line, then adds the first record before it stops."""
    ss = _session(schema_file)
    schema, recs = _schema_and_records(ss)
    first = len(schema[0].encode("utf-8"))
    schema_total = sum(len(ln.encode("utf-8")) for ln in schema)
    want_total = schema_total + len(recs[0].encode("utf-8"))
    for budget in (first - 1, first, schema_total - 1):
        assert _check_same(ss, tmp_path, budget) == (
            "limit_exceeded",
            f"session_bytes|{want_total}/{budget}",
        )


def test_budget_inside_records_reports_running_total(memnet_temp, schema_file, tmp_path):
    ss = _session(schema_file)
    schema, recs = _schema_and_records(ss)
    running = sum(len(ln.encode("utf-8")) for ln in schema)
    for ln in recs[:3]:
        running += len(ln.encode("utf-8"))
    budget = running - 1  # the third record takes it over
    assert _check_same(ss, tmp_path, budget) == (
        "limit_exceeded",
        f"session_bytes|{running}/{budget}",
    )


def test_session_override_is_not_the_save_budget(memnet_temp, schema_file, tmp_path):
    """A #@LIM override below usage still saves: save checks the process cap."""
    ss = _session(schema_file)
    schema, recs = _schema_and_records(ss)
    total = sum(len(ln.encode("utf-8")) for ln in (*schema, *recs))
    ss.meta.max_session_bytes = 10
    assert "#@LIM:" in snapshot_text(ss)
    assert _check_same(ss, tmp_path, total + 50) is None  # LIM line is outside the count
    assert _check_same(ss, tmp_path, total - 1) == (
        "limit_exceeded",
        f"session_bytes|{total}/{total - 1}",
    )


def test_emit_refusal_wins_over_budget(memnet_temp, schema_file, tmp_path):
    """snapshot_unsaveable from the emit tag map comes first, as before."""
    ss = _session(schema_file)
    ss.caps.max_fields = 2
    ss.caps.max_session_bytes = 1
    dest = tmp_path / "x.snap"
    with pytest.raises(MemNetError) as ei:
        write_snapshot(ss, dest)
    assert ei.value.code == "snapshot_unsaveable"
    assert "fields|" in ei.value.message
    assert refuse_session_budget(ss) is None  # the stock check defers to save
    assert not dest.exists()


def test_format_refusal_wins_over_budget(memnet_temp, schema_file, tmp_path):
    ss = _session(schema_file)
    ss.relations.add("bad-name")
    ss.caps.max_session_bytes = 1
    with pytest.raises(MemNetError) as ei:
        write_snapshot(ss, tmp_path / "x.snap")
    assert ei.value.code != "limit_exceeded"
    assert not (tmp_path / "x.snap").exists()


def test_verify_refusal_wins_over_budget(memnet_temp, schema_file, tmp_path):
    """A blob that would not reload is refused by verify before the budget runs."""
    ss = _session(schema_file)
    ss.meta.max_rows = 0  # writes a #@LIM line that does not parse back
    ss.caps.max_session_bytes = 1
    with pytest.raises(MemNetError) as ei:
        write_snapshot(ss, tmp_path / "x.snap")
    assert (ei.value.code, ei.value.message) == ("bad_snapshot", "malformed LIM line")
    assert not (tmp_path / "x.snap").exists()


def test_save_budget_counts_utf8_bytes_not_chars(memnet_temp, schema_file, tmp_path):
    ss = _session(schema_file, proxy=False, edges=False)
    schema, recs = _schema_and_records(ss)
    chars = sum(len(ln) for ln in (*schema, *recs))
    total = sum(len(ln.encode("utf-8")) for ln in (*schema, *recs))
    assert total > chars  # the 'é' rows
    assert _check_same(ss, tmp_path, chars) is not None
    assert _check_same(ss, tmp_path, total) is None


def test_save_emits_each_record_line_once(memnet_temp, schema_file, tmp_path, monkeypatch):
    """The perf claim: save no longer re-emits every record just to count bytes."""
    import memnet.snapshot as snap

    ss = _session(schema_file)
    _schema, recs = _schema_and_records(ss)
    calls: list[int] = []
    real = snap._emit_one_record_line
    monkeypatch.setattr(
        snap, "_emit_one_record_line", lambda *a, **k: calls.append(1) or real(*a, **k)
    )
    write_snapshot(ss, tmp_path / "once.snap")
    assert len(calls) == len(recs)
