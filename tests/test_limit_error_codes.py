"""#350: one limit refusal naming on every verb (MN-REQ-04.6).

A missing limit refuses ``no_limit``; a limit value outside its range refuses
``limit_out_of_range``. ``bad_limit`` is retired, not aliased.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from memnet.cli import app
from memnet.config import examples_dir
from memnet.exceptions import MemNetError
from memnet.peak_l import peak_l
from memnet.session import get_session

runner = CliRunner()
_MAP = examples_dir() / "schema.sysml.example.txt"
_SRC = Path(__file__).resolve().parents[1] / "parts"


def _open(memnet_temp) -> str:
    del memnet_temp
    r = runner.invoke(app, ["session", "open", "--map-file", str(_MAP)])
    assert r.exit_code == 0, r.stderr
    return r.stdout.strip().split("|")[0].replace("@SESSION: ", "")


def _out(result) -> str:
    return (result.stdout or "") + (result.stderr or "")


@pytest.mark.parametrize("limit", [0, -3])
def test_cue_list_limit_below_one_refuses_limit_out_of_range(memnet_temp, limit):
    """The pin-map cue list (BoundedMatchFind; find folded in, #376) refuses limit < 1."""
    from memnet.pin_map_composer import bounded_match_find

    sid = _open(memnet_temp)
    store = get_session(sid).store
    with pytest.raises(MemNetError) as exc:
        bounded_match_find(store, kind="PRT", locators=[], keyword=None, limit=limit)
    assert exc.value.code == "limit_out_of_range"
    assert "bad_limit" not in exc.value.message


def test_set_limits_without_a_limit_refuses_no_limit(memnet_temp):
    sid = _open(memnet_temp)
    r = runner.invoke(app, ["session", "set-limits", "--session", sid])
    assert r.exit_code != 0
    assert "@ERR: no_limit|" in _out(r)


def test_peak_l_limit_below_one_refuses_limit_out_of_range(memnet_temp):
    sid = _open(memnet_temp)
    store = get_session(sid).store
    with pytest.raises(MemNetError) as exc:
        peak_l(store, limit=0)
    assert exc.value.code == "limit_out_of_range"


def test_set_limits_out_of_range_refuses_limit_out_of_range(memnet_temp):
    sid = _open(memnet_temp)
    r = runner.invoke(app, ["session", "set-limits", "--max-rows", "0", "--session", sid])
    assert r.exit_code != 0
    assert "@ERR: limit_out_of_range|" in _out(r)


def test_no_verb_still_raises_bad_limit():
    hits = [str(p) for p in _SRC.rglob("*.py") if "bad_limit" in p.read_text(encoding="utf-8")]
    assert hits == []
