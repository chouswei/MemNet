"""InProcessEngine — primary binding: run CLI/API in the same process."""

from __future__ import annotations

import os
import threading
import time
from typing import Any

import click
import typer.main

from memnet.output import capture_request_stdio

_cli_command: click.Command | None = None
_cli_command_lock = threading.Lock()


def cli_command() -> click.Command:
    """Click command for ``memnet.cli.app``, built once per process."""
    global _cli_command
    cmd = _cli_command
    if cmd is not None:
        return cmd
    with _cli_command_lock:
        if _cli_command is None:
            from memnet import cli

            _cli_command = typer.main.get_command(cli.app)
        return _cli_command


def reset_cli_command() -> None:
    """Drop the cached click command (next use rebuilds it)."""
    global _cli_command
    with _cli_command_lock:
        _cli_command = None


def usage_error_types() -> tuple[type[BaseException], ...]:
    """UsageError classes of the click typer runs on (vendored in newer typer, else click)."""
    import importlib

    found: list[type[BaseException]] = []
    for mod in ("typer._click.exceptions", "click.exceptions"):
        try:
            found.append(importlib.import_module(mod).UsageError)
        except (ImportError, AttributeError):
            continue
    return tuple(found)


def invoke_cli(argv: list[str]) -> Any:
    """Run memnet argv on the cached click command (non-standalone).

    A non-string element (a JSON null id from a client) is a usage error, not an engine fault.
    """
    for i, word in enumerate(argv):
        if not isinstance(word, str):
            raise click.UsageError(f"argument {i} must be a string, got {type(word).__name__}")
    return cli_command().main(args=list(argv), prog_name="memnet", standalone_mode=False)


def run_argv(argv: list[str], *, stdin: str | None = None) -> dict[str, Any]:
    """Execute memnet CLI argv in-process; return JSON-shaped envelope.

    Counted once in the per-verb tally (MN-REQ-06.21) unless a serve request
    trace is open, which counts in ``request_log.finish`` instead.
    """
    from memnet import request_log, verb_usage

    if request_log.active():
        return _run_argv(argv, stdin=stdin)
    token = verb_usage.begin_rows()
    t0 = time.perf_counter()
    env: dict[str, Any] = {"exit_code": 1, "stderr": ""}
    try:
        env = _run_argv(argv, stdin=stdin)
        return env
    finally:
        ms = (time.perf_counter() - t0) * 1000
        rows = verb_usage.take_rows(token)
        words = [a for a in argv if isinstance(a, str)]
        verb_usage.record(request_log.op_of_argv(words), request_log.outcome_of(env), ms, rows)


def _run_argv(argv: list[str], *, stdin: str | None = None) -> dict[str, Any]:
    os.environ.setdefault("MEMNET_TEST_INLINE", "1")
    os.environ["MEMNET_SERVE_INTERNAL"] = "1"
    code = 0
    with capture_request_stdio(stdin) as (out, err):
        try:
            result = invoke_cli(argv)
            if isinstance(result, int) and result != 0:
                code = result
        except SystemExit as exc:
            code = int(exc.code) if isinstance(exc.code, int) else 1
        except usage_error_types() as exc:
            code = 2
            err.write(f"@ERR: usage|{type(exc).__name__}: {exc.format_message()}\n")
        except Exception as exc:
            code = 1
            err.write(f"@ERR: internal|{type(exc).__name__}: {exc}\n")
        stdout = out.getvalue()
        stderr = err.getvalue()
    return {"exit_code": code, "stdout": stdout, "stderr": stderr}


class InProcessEngine:
    """Primary GraphStore + SessionLifecycle binding (MN-REQ-06.1)."""

    def run(self, argv: list[str], *, stdin: str | None = None) -> dict[str, Any]:
        return run_argv(argv, stdin=stdin)
