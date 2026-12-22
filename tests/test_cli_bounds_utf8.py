"""pin_map bound refusals (MN-REQ-04.3) and non-UTF-8 stdin on the proxy client (MN-REQ-08.1)."""

from __future__ import annotations

import io
import re
import sys

import pytest

from memnet import serve_client
from memnet.exceptions import MemNetError
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session


@pytest.fixture
def ss(memnet_temp):
    s = open_session(map_lines=["SCHEMA PART ; fields=id part_id name"])
    MutateGate(s).apply(
        ["CREATE (:PART {id: 'A', part_id: 'PN-A', name: 'a'})"],
        mode="mutate",
        allow_new_relation=True,
    )
    return s


def _code(r: dict) -> str:
    assert r["exit_code"] != 0, r
    m = re.search(r"@ERR: (\w+)\|", r["stderr"])
    assert m, r
    return m.group(1)


def _pin(ss, *args: str) -> dict:
    return run_argv(["query", "pin-map", "--cue", "A", *args, "--session", ss.session_id])


@pytest.mark.parametrize("bad", ["0", "-1"])
def test_max_rows_not_positive_refused(ss, bad):
    assert _code(_pin(ss, "--max-rows", bad)) == "limit_out_of_range"


def test_negative_depth_refused(ss):
    assert _code(_pin(ss, "--depth", "-1")) == "limit_out_of_range"


def test_valid_bounds_still_work(ss):
    assert _pin(ss, "--depth", "0", "--max-rows", "1")["exit_code"] == 0


def test_stdin_for_proxy_non_utf8_is_memnet_error(monkeypatch):
    class _Stdin:
        buffer = io.BytesIO(b"\xff\xfe bad")

    monkeypatch.setattr(sys, "stdin", _Stdin())
    with pytest.raises(MemNetError) as exc:
        serve_client._stdin_for_proxy(["add", "--stdin"])
    assert exc.value.code == "encoding"


def test_dispatch_non_utf8_stdin_emits_err_not_traceback(monkeypatch, capsys):
    class _Stdin:
        buffer = io.BytesIO(b"\xff\xfe bad")

    monkeypatch.setattr(sys, "stdin", _Stdin())
    monkeypatch.setattr(serve_client, "_stateful", lambda argv: True)
    monkeypatch.setattr(serve_client, "_inline_mode", lambda: False)
    monkeypatch.setattr(serve_client, "probe_tcp", lambda: True)
    assert serve_client.dispatch(["add", "--stdin", "--session", "s1"]) == 2
    assert "@ERR: encoding|" in capsys.readouterr().err
