"""Product gateway: the session it checks is the session the backend parser uses."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from memnet_mcp.product_gateway import ProductGateway
from test_product_gateway import (
    ATELIER,
    ENDLEAF,
    SCHEMA,
    _config,
    _free_port,
    _sid,
    _start_serve,
    _stop,
)

_FORBIDDEN_PORTS = {18765, 18766, 18770, 18795, *range(28766, 28773)}


def _port() -> int:
    port = _free_port()
    assert port != 0 and port not in _FORBIDDEN_PORTS
    return port


class _Rig:
    def __init__(self, gw: ProductGateway, tmp: Path) -> None:
        self.gw = gw
        self.tmp = tmp

    def call(self, token: str, args: list[str], **extra: object) -> tuple[int, int, str, str]:
        payload = {"args": args, **extra}
        r = self.gw.handle(
            method="POST",
            path="/gateway",
            authorization=f"Bearer {token}",
            body=json.dumps(payload).encode(),
        )
        return r.http_status, r.exit_code, r.stdout or "", r.stderr or ""

    def open(self, token: str, backend: str) -> str:
        r = self.gw.handle(
            method="POST",
            path="/gateway",
            authorization=f"Bearer {token}",
            body=json.dumps(
                {"args": ["session", "open", "--map-file", str(SCHEMA)], "backend": backend}
            ).encode(),
        )
        assert r.exit_code == 0, r.stderr
        return _sid({"stdout": r.stdout})


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MEMNET_STATE_DIR", str(tmp_path / "state"))
    port_a, port_b = _port(), _port()
    serve_a = _start_serve(port_a, tmp_path / "serve-a.log")
    serve_b = _start_serve(port_b, tmp_path / "serve-b.log")
    cfg = tmp_path / "gw.json"
    _config(cfg, tmp_path / "owners.json", port_a, port_b)
    gw = ProductGateway.load(str(cfg))
    rig = _Rig(gw, tmp_path)
    # Both products hold a session on backend b, so a misread session id
    # would reach the other product's session on the same serve.
    rig.atelier = rig.open(ATELIER, "b")
    rig.endleaf = rig.open(ENDLEAF, "b")
    status, code, _, err = rig.call(
        ATELIER,
        ["mutate", "--stdin", "--session", rig.atelier],
        stdin="CREATE (:TSK {id: 'TSK_secret', lbl: 'atelier-only'})\n",
        session=rig.atelier,
    )
    assert code == 0, err
    try:
        yield rig
    finally:
        _stop(serve_a)
        _stop(serve_b)


def _refused(result: tuple[int, int, str, str]) -> bool:
    status, _, stdout, stderr = result
    return "TSK_secret" not in stdout and (
        "gateway_forbidden_session" in stderr or "gateway_bad_request" in stderr
    )


OTHER_READS = {
    "equals_with_own_field": lambda o, m: (["read", "list", f"--session={o}"], {"session": m}),
    "repeat_own_then_other": lambda o, m: (["read", "list", "--session", m, "--session", o], {}),
    "repeat_own_then_other_equals": lambda o, m: (
        ["read", "list", f"--session={m}", f"--session={o}"],
        {},
    ),
    "repeat_equals_then_space": lambda o, m: (
        ["read", "list", "--session", m, f"--session={o}"],
        {},
    ),
    "pin_map_equals_with_own_field": lambda o, m: (
        ["query", "pin-map", "--cue", "TSK_secret", f"--session={o}"],
        {"session": m},
    ),
    "save_equals_with_own_field": lambda o, m: (
        ["session", "save", "--file", "SAVEPATH", f"--session={o}"],
        {"session": m},
    ),
    "load_equals_with_own_field": lambda o, m: (
        ["session", "load", f"--session={o}"],
        {"session": m},
    ),
    "space_other": lambda o, m: (["read", "list", "--session", o], {}),
    "equals_other_no_field": lambda o, m: (["read", "list", f"--session={o}"], {}),
}


@pytest.mark.parametrize("case", sorted(OTHER_READS))
def test_other_products_session_is_refused_in_every_argument_form(rig: _Rig, case: str) -> None:
    args, extra = OTHER_READS[case](rig.atelier, rig.endleaf)
    args = [str(rig.tmp / "copy.snap") if a == "SAVEPATH" else a for a in args]
    result = rig.call(ENDLEAF, args, **extra)
    assert _refused(result), result
    assert not (rig.tmp / "copy.snap").exists()


OWN_READS = {
    "space": lambda m: (["read", "list", "--session", m], {}),
    "equals": lambda m: (["read", "list", f"--session={m}"], {}),
    "equals_with_same_field": lambda m: (["read", "list", f"--session={m}"], {"session": m}),
    "repeat_last_is_own": lambda m, o=None: (["read", "list", "--session", m], {}),
    "field_only": lambda m: (["read", "list"], {"session": m}),
}


@pytest.mark.parametrize("case", ["space", "equals", "equals_with_same_field"])
def test_own_session_reads_in_every_argument_form(rig: _Rig, case: str) -> None:
    status, code, _, err = rig.call(
        ENDLEAF,
        ["mutate", "--stdin", "--session", rig.endleaf],
        stdin="CREATE (:TSK {id: 'TSK_mine', lbl: 'endleaf-own'})\n",
        session=rig.endleaf,
    )
    assert code == 0, err
    args, extra = OWN_READS[case](rig.endleaf)
    status, code, stdout, stderr = rig.call(ENDLEAF, args, **extra)
    assert code == 0, (status, stderr)
    assert "TSK_mine" in stdout


def test_repeat_last_own_is_allowed(rig: _Rig) -> None:
    rig.call(
        ENDLEAF,
        ["mutate", "--stdin", "--session", rig.endleaf],
        stdin="CREATE (:TSK {id: 'TSK_mine', lbl: 'endleaf-own'})\n",
        session=rig.endleaf,
    )
    status, code, stdout, stderr = rig.call(
        ENDLEAF, ["read", "list", "--session", rig.atelier, "--session", rig.endleaf]
    )
    assert code == 0, (status, stderr)
    assert "TSK_mine" in stdout
    assert "TSK_secret" not in stdout


def test_field_and_equals_form_must_agree(rig: _Rig) -> None:
    status, _, _, stderr = rig.call(
        ENDLEAF, ["read", "list", f"--session={rig.endleaf}"], session=rig.atelier
    )
    assert status == 400 and "disagree" in stderr


def test_copy_checks_the_from_value_the_backend_uses(rig: _Rig) -> None:
    for args in (
        ["session", "copy", "--from", rig.endleaf, "--from", rig.atelier],
        ["session", "copy", f"--from={rig.endleaf}", "--from", rig.atelier],
        ["session", "copy", "--from", rig.endleaf, f"--from={rig.atelier}"],
    ):
        status, _, stdout, stderr = rig.call(ENDLEAF, args)
        assert "gateway_forbidden_session" in stderr or "gateway_bad_request" in stderr, (
            args[2:],
            status,
            stdout,
            stderr,
        )
    status, code, stdout, stderr = rig.call(
        ENDLEAF, ["session", "copy", "--from", rig.atelier, f"--from={rig.endleaf}"]
    )
    assert code == 0, (status, stderr)


def test_close_checks_the_positional_id_the_backend_uses(rig: _Rig) -> None:
    for args in (
        ["session", "close", "--caller", "x", rig.atelier],
        ["session", "close", "--", rig.atelier],
    ):
        status, _, stdout, stderr = rig.call(ENDLEAF, args)
        assert "gateway_forbidden_session" in stderr, (args[:2], status, stdout, stderr)
    status, code, _, stderr = rig.call(ATELIER, ["read", "list", "--session", rig.atelier])
    assert code == 0, stderr


def test_abbreviated_or_uppercase_session_flag_reaches_no_session(rig: _Rig) -> None:
    for flag in ("--sess", "--SESSION", "--sessio"):
        status, code, stdout, stderr = rig.call(
            ENDLEAF, ["read", "list", flag, rig.atelier], session=rig.endleaf
        )
        assert "TSK_secret" not in stdout
        assert code != 0
