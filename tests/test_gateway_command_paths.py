"""Gateway policy follows the command path resolved by the backend parser."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from memnet import __version__
from memnet_mcp import product_gateway as pg
from test_gateway_argument_forms import rig as rig
from test_product_gateway import ATELIER, ENDLEAF, _config, _sid


def _backend_params(argv: list[str]) -> dict:
    from memnet.in_process_engine import cli_command

    words = [word for word in argv[:3] if word != "--"]
    end = 3 if argv[0] == "--" or (len(argv) > 1 and argv[1] == "--") else 2
    assert words[:2] == ["query", "pin-map"], argv
    root = cli_command()
    root_ctx = root.context_class(root)
    query = root.get_command(root_ctx, "query")
    command = query.get_command(query.context_class(query), "pin-map")
    return dict(command.make_context("pin-map", list(argv[end:])).params)


@pytest.mark.parametrize("prefix", [[], ["--"]])
@pytest.mark.parametrize(
    "command",
    [["admin", "usage-report"], ["admin", "usage-report", "--help"], ["serve"]],
)
def test_nonforwarded_commands_are_refused_after_parsing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, prefix: list[str], command: list[str]
) -> None:
    forwarded: list[list[str]] = []

    def fake_send(args, **kwargs):
        if args == ["version"]:
            return {"exit_code": 0, "stdout": f"@VER: memnet|{__version__}\n", "stderr": ""}
        forwarded.append(list(args))
        return {"exit_code": 0, "stdout": "@SESSION: sid_own|soon|60\n", "stderr": ""}

    monkeypatch.setattr(pg, "send_command", fake_send)
    cfg = tmp_path / "gw.json"
    _config(cfg, tmp_path / "owners.json", 39001, 39002)
    gw = pg.ProductGateway.load(str(cfg))

    def call(args: list[str], **extra):
        return gw.handle(
            method="POST",
            path="/gateway",
            authorization=f"Bearer {ENDLEAF}",
            body=json.dumps({"args": args, **extra}).encode(),
        )

    assert call(["session", "open", "--map-file", "map.txt"], backend="b").exit_code == 0
    forwarded.clear()
    result = call([*prefix, *command], session="sid_own")
    assert result.http_status == 403, result
    assert forwarded == []


@pytest.mark.parametrize(
    "path,extra",
    [
        (["query", "pin-map"], []),
        (["--", "query", "pin-map"], []),
        (["query", "--", "pin-map"], []),
        (["query", "pin-map"], ["--keyword=--cross-hops=1"]),
        (["query", "pin-map"], ["--keyword", "--cross-hops", "--"]),
    ],
)
def test_cross_session_walk_uses_parsed_command_path(rig, path, extra) -> None:
    schema = rig.tmp / "cat.schema"
    schema.write_text("SCHEMA CAT ; fields=id name session qname requirementId\n")

    def open_session(token: str) -> str:
        status, code, stdout, stderr = rig.call(
            token, ["session", "open", "--map-file", str(schema)], backend="b"
        )
        assert code == 0, (status, stderr)
        return _sid({"stdout": stdout})

    other = open_session(ATELIER)
    own = open_session(ENDLEAF)
    assert (
        rig.call(
            ATELIER,
            ["mutate", "--stdin", "--session", other],
            stdin="CREATE (:CAT {id: 'c1', name: 'atelier-private', qname: 'Pkg::C1'})\n",
        )[1]
        == 0
    )
    assert (
        rig.call(
            ENDLEAF,
            ["mutate", "--stdin", "--session", own],
            stdin=(
                f"CREATE (:CAT {{id: 'L1', name: 'loc', session: '{other}', qname: 'Pkg::C1'}})\n"
            ),
        )[1]
        == 0
    )
    args = [*path, "--cue", "L1", "--session", own, "--cross-hops", "1", *extra]
    sent: list[list[str]] = []
    original = rig.gw._forward

    def record(backend, argv, stdin):
        sent.append(list(argv))
        return original(backend, argv, stdin)

    rig.gw._forward = record
    status, code, stdout, stderr = rig.call(ENDLEAF, args)
    assert "atelier-private" not in stdout, (status, stdout, stderr)
    assert code == 0, (status, stdout, stderr)
    assert "cross_session|followed=0" in stdout, stdout
    first = _backend_params(sent[0])
    expected = _backend_params(args)
    assert first == {**expected, "cross_hops": 0}


def test_close_with_command_separator_updates_ownership(rig) -> None:
    status, code, _, stderr = rig.call(ENDLEAF, ["session", "--", "close", rig.endleaf])
    assert code == 0, (status, stderr)
    assert rig.endleaf not in rig.gw.owners
