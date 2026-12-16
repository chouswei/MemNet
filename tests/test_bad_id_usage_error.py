"""A missing, empty or non-string positional id is a usage error, never internal (issue #366)."""

from __future__ import annotations

import asyncio
import json

import pytest

from memnet.in_process_engine import run_argv
from memnet.serve import _handle_request

BAD_ID_ARGV = [
    pytest.param(["session", "close", None], id="close-null"),
    pytest.param(["session", "close", 5], id="close-int"),
    pytest.param(["session", "close", ""], id="close-empty"),
    pytest.param(["session", "close", "   "], id="close-blank"),
    pytest.param(["session", "close"], id="close-missing"),
    pytest.param(["session", "resume", None], id="resume-null"),
    pytest.param(["session", "resume", ""], id="resume-empty"),
    pytest.param(["session", "save", None], id="save-null"),
    pytest.param(["query", "neighbors", None], id="neighbors-null"),
    pytest.param(["query", "neighbors", ""], id="neighbors-empty"),
    pytest.param(["query", "path", "a", None], id="path-null"),
    pytest.param(["query", "path", "", "b"], id="path-empty"),
    pytest.param(["session", "copy", "--from", ""], id="copy-from-empty"),
    pytest.param(["session", "copy", "--from", "  "], id="copy-from-blank"),
    pytest.param(["session", "copy", "--from", None], id="copy-from-null"),
]


def _assert_usage(exit_code: int, stderr: str) -> None:
    assert exit_code == 2
    assert stderr.startswith("@ERR: usage|"), stderr
    assert "internal" not in stderr


@pytest.mark.parametrize("argv", BAD_ID_ARGV)
def test_serve_bad_id_is_usage_error(memnet_temp, argv):
    resp = _handle_request({"args": argv})
    _assert_usage(resp["exit_code"], resp["stderr"])


@pytest.mark.parametrize("argv", BAD_ID_ARGV)
def test_in_process_bad_id_is_usage_error(memnet_temp, argv):
    resp = run_argv(argv)
    _assert_usage(resp["exit_code"], resp["stderr"])


def test_mcp_session_close_empty_id_is_usage_error(memnet_temp, monkeypatch):
    monkeypatch.setenv("MEMNET_TEST_INLINE", "1")
    from memnet_mcp.server import session_close

    for sid in ("", "  "):
        out = json.loads(asyncio.run(session_close(session=sid)))
        _assert_usage(out["exit_code"], out["stderr"])


def test_unknown_but_wellformed_id_is_still_session_not_found(memnet_temp):
    resp = _handle_request({"args": ["session", "close", "mn_no_such_session"]})
    assert resp["exit_code"] == 2
    assert resp["stderr"].startswith("@ERR: session_not_found|")


def test_real_click_usage_error_in_process_is_usage_not_internal(memnet_temp):
    resp = run_argv(["session", "no-such-verb"])
    _assert_usage(resp["exit_code"], resp["stderr"])
