"""FrozenSessionView: an off-lock save emits exactly what write_snapshot writes.

``capture_view`` copies what snapshot emission reads (rows in write order with
a private copy of each fields dict, tag map, relations, ACL, meta, caps, id
high-water, live nicknames). ``snapshot_text_from_view`` runs the same emit,
reload check and byte budget as ``write_snapshot``. These tests compare the
two on random write scripts, after later writes to the live session, and on
sessions save must refuse.
"""

from __future__ import annotations

import random

import pytest

from memnet.exceptions import MemNetError
from memnet.output import capture_request_stdio, reset_warn_budget
from memnet.session import open_session, set_session_limits
from memnet.snapshot import capture_view, snapshot_text_from_view, write_snapshot
from session_ops_lib import MAP, Script


def _live(ss, path) -> tuple[str, str]:
    """write_snapshot's bytes (or its refusal) and its @WRN lines."""
    reset_warn_budget()
    with capture_request_stdio(None) as (_out, err):
        try:
            write_snapshot(ss, path)
            got = path.read_text(encoding="utf-8")
        except MemNetError as exc:
            got = f"ERR {exc.code} {exc.message}"
    return got, err.getvalue()


def _view(view) -> tuple[str, str]:
    reset_warn_budget()
    with capture_request_stdio(None) as (_out, err):
        try:
            got = snapshot_text_from_view(view)
        except MemNetError as exc:
            got = f"ERR {exc.code} {exc.message}"
    return got, err.getvalue()


@pytest.mark.parametrize("seed", range(25))
def test_view_text_equals_live_save_at_every_step(memnet_temp, tmp_path, seed):
    ss = open_session(map_lines=list(MAP))
    script = Script(ss, random.Random(seed))
    path = tmp_path / "live.snap"
    for _ in range(80):
        with capture_request_stdio(None):
            script.step()
        before = ss.store.change_count
        view = capture_view(ss)
        assert ss.store.change_count == before  # capture writes nothing
        assert _view(view) == _live(ss, path), script.trace[-6:]


def _touch_everything(ss, script: Script) -> None:
    """Writes that reach every part of the capture, in place where stores do."""
    store = ss.store
    nodes = [r for r in store._by_hid.values() if r.tag in ("PRT", "TSK")]
    for rec in nodes[:5]:
        rec.fields["name"] = "edited in place"  # the record object the view copied from
        rec.fields["late"] = "new key"
        store.reindex(rec.hid)
        store.mark_dirty(rec.hid)
    nodes = [r for r in store._by_hid.values() if r.tag in ("PRT", "TSK") and r.fields.get("id")]
    if nodes:
        store.rename_id(nodes[0].hid, "RENAMED_LATE")  # in-place id edit
    for rec in list(store._by_hid.values())[-3:]:
        store.delete(rec.hid)
    ss.relations.add("lateRel")
    ss.grant_caller("late_caller")
    ss.set_bind("M_late", "lease_late")
    set_session_limits(ss, max_rows=4000, ttl=30)
    ss.mark_written()
    store.raise_id_high_water({"Z": 999})
    with capture_request_stdio(None):
        for _ in range(30):
            script.step()


@pytest.mark.parametrize("seed", range(12))
def test_view_is_isolated_from_later_writes(memnet_temp, tmp_path, seed):
    ss = open_session(map_lines=list(MAP))
    script = Script(ss, random.Random(seed))
    with capture_request_stdio(None):
        for _ in range(60):
            script.step()
    view = capture_view(ss)
    at_capture = _live(ss, tmp_path / "at.snap")
    _touch_everything(ss, script)
    assert _live(ss, tmp_path / "now.snap") != at_capture  # the live session did move
    assert _view(view) == at_capture


def _session_with_rows():
    ss = open_session(map_lines=list(MAP))
    script = Script(ss, random.Random(7))
    with capture_request_stdio(None):
        for _ in range(40):
            script.step()
    return ss


def _fixed_tag_extra(ss) -> None:
    edge = next(r for r in ss.store._by_hid.values() if r.tag == "EDG")
    edge.fields["bogus"] = "v"  # a key EDG cannot carry in SCHEMA


def _over_field_cap(ss) -> None:
    ss.caps.max_fields = 2


def _over_budget(ss) -> None:
    ss.caps.max_session_bytes = 400


@pytest.mark.parametrize(
    ("make_unsaveable", "code"),
    [
        (_fixed_tag_extra, "snapshot_unsaveable"),
        (_over_field_cap, "snapshot_unsaveable"),
        (_over_budget, "limit_exceeded"),
    ],
)
def test_refusal_parity(memnet_temp, tmp_path, make_unsaveable, code):
    ss = _session_with_rows()
    make_unsaveable(ss)
    path = tmp_path / "refused.snap"
    live = _live(ss, path)
    assert live[0].startswith(f"ERR {code} ")
    assert not path.exists()
    assert _view(capture_view(ss)) == live


def test_fixed_tag_extra_warns_the_same(memnet_temp, tmp_path):
    ss = _session_with_rows()
    _fixed_tag_extra(ss)
    live = _live(ss, tmp_path / "w.snap")
    assert "snapshot_schema_drop" in live[1]
    assert _view(capture_view(ss)) == live
    reset_warn_budget()
    with capture_request_stdio(None) as (_out, err):
        with pytest.raises(MemNetError):
            snapshot_text_from_view(capture_view(ss), warn=False)
    assert err.getvalue() == ""


def test_view_save_does_not_mark_the_live_session_saved(memnet_temp):
    ss = _session_with_rows()
    ss._entry.evict_unsaveable = True
    snapshot_text_from_view(capture_view(ss))
    assert ss._entry.evict_unsaveable is True


def test_scripts_reach_every_header_and_row_kind(memnet_temp):
    """The random scripts above are not vacuous: they reach every optional line."""
    import re

    want = {
        "#@IDHW:": r"^#@IDHW:",
        "#@LIM:": r"^#@LIM:",
        "acl on": r'"enabled":true',
        "bind": r'"bind":\{',
        "id-less edge": r"^@EDG: \|",
        "widened SCHEMA": r"^SCHEMA (PRT|TSK) ;.*\b(extra|note|w)\b",
        "LAW": r"^@LAW:",
        "sn_ nickname": r"\|sn_prt_",
        "added relation": r"^@REL: rel\d",
    }
    seen: set[str] = set()
    for seed in range(8):
        ss = open_session(map_lines=list(MAP))
        script = Script(ss, random.Random(seed))
        for _ in range(80):
            with capture_request_stdio(None):
                script.step()
            text, _err = _view(capture_view(ss))
            seen |= {k for k, pat in want.items() if re.search(pat, text, re.M)}
    assert seen == set(want)
