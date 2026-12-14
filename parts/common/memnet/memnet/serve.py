"""Local TCP server — holds the in-memory session registry for CLI clients.

Low-level TCP primitives:
- send_command: send argv+stdin to a running memnet serve and return the JSON envelope
  (through memnet.serve_pool.POOL, which keeps sockets alive between calls).
- probe: quick reachability check (parks the connection in the pool).
- run_serve: start the TCP server.

Most callers should use memnet.serve_client.dispatch (the canonical public client API)
which handles inline vs TCP routing, probe, and error surfacing.
"""

from __future__ import annotations

import importlib
import ipaddress
import json
import logging
import os
import select
import socket
import socketserver
import struct
import sys
import threading
import time
from typing import Any

from memnet.config import (
    Caps,
    serve_allow_remote,
    serve_host,
    serve_max_frame_bytes,
    serve_port,
)

_LOG = logging.getLogger(__name__)

# Client wait for one serve reply. Not a resource cap. Do not change.
SERVE_CLIENT_TIMEOUT_S = 30.0


class ServeBindError(RuntimeError):
    """Non-loopback bind refused without MEMNET_SERVE_ALLOW_REMOTE."""


def is_loopback_bind_host(host: str) -> bool:
    """Return True when host is a loopback literal (127.x, ::1, localhost)."""
    h = host.strip().lower()
    if h == "localhost":
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def validate_serve_bind_host(host: str) -> None:
    """Refuse non-loopback binds unless MEMNET_SERVE_ALLOW_REMOTE is set."""
    if is_loopback_bind_host(host):
        return
    if serve_allow_remote():
        sys.stderr.write(
            f"WARNING: memnet serve binding to non-loopback {host!r} "
            f"(MEMNET_SERVE_ALLOW_REMOTE=1). "
            "No session token or ACL yet — treat as LAN-trust exposure.\n"
        )
        sys.stderr.flush()
        return
    raise ServeBindError(
        f"refusing non-loopback bind {host!r}: set MEMNET_SERVE_ALLOW_REMOTE=1 "
        "to expose memnet serve beyond localhost (no session token/ACL yet)"
    )


def _protocol_envelope(code: str, detail: str) -> dict[str, Any]:
    return {
        "exit_code": 1,
        "stdout": "",
        "stderr": f"@ERR: {code}|{detail}\n",
    }


def _usage_error_types() -> tuple[type[BaseException], ...]:
    """UsageError classes of the click typer runs on (vendored in newer typer, else click)."""
    found: list[type[BaseException]] = []
    for mod in ("typer._click.exceptions", "click.exceptions"):
        try:
            found.append(importlib.import_module(mod).UsageError)
        except (ImportError, AttributeError):
            continue
    return tuple(found)


def _handle_request(payload: dict[str, Any]) -> dict[str, Any]:
    from memnet.admin_usage import (
        reset_caller_token,
        set_caller_token,
        usage_report_envelope,
    )

    admin_token = payload.get("admin_token")
    token_s = admin_token if isinstance(admin_token, str) else None
    if payload.get("admin_usage") is True:
        return usage_report_envelope(token_s)
    if payload.get("upgrade_prepare") is True:
        from memnet.upgrade import upgrade_prepare_envelope

        return upgrade_prepare_envelope(token_s, allow_unsaved=bool(payload.get("allow_unsaved")))
    if payload.get("checkpoint") is True:
        from memnet.checkpoint import checkpoint_envelope

        return checkpoint_envelope(token_s)

    argv = payload.get("args", [])
    if not isinstance(argv, list):
        return {"exit_code": 1, "stdout": "", "stderr": "@ERR: bad_request|args must be a list\n"}
    stdin_text = payload.get("stdin")
    if stdin_text is not None and not isinstance(stdin_text, str):
        return {
            "exit_code": 1,
            "stdout": "",
            "stderr": "@ERR: bad_request|stdin must be a string\n",
        }
    from memnet.upgrade import drain_gate, draining_envelope

    counted, refuse = drain_gate.begin(argv)
    if refuse:
        return draining_envelope()
    os.environ["MEMNET_SERVE_INTERNAL"] = "1"
    from memnet.in_process_engine import invoke_cli
    from memnet.output import capture_request_stdio

    code = 0
    stdout = ""
    stderr = ""
    from memnet import request_log

    token_ctx = set_caller_token(token_s)
    try:
        with capture_request_stdio(stdin_text if isinstance(stdin_text, str) else None) as (
            out,
            err,
        ):
            try:
                request_log.mark_work_start()
                result = invoke_cli(argv)
                if isinstance(result, int) and result != 0:
                    code = result
            except SystemExit as exc:
                code = int(exc.code) if isinstance(exc.code, int) else 1
            except _usage_error_types() as exc:
                code = 2
                err.write(f"@ERR: usage|{type(exc).__name__}: {exc.format_message()}\n")
            except Exception as exc:
                code = 1
                err.write(f"@ERR: internal|{type(exc).__name__}: {exc}\n")
            finally:
                reset_caller_token(token_ctx)
            stdout = out.getvalue()
            stderr = err.getvalue()
    finally:
        drain_gate.end(counted)
    return {"exit_code": code, "stdout": stdout, "stderr": stderr}


_SERVE_IDLE_S_DEFAULT = 60.0


def serve_idle_s() -> float:
    """Seconds a kept-alive socket may sit idle before the serve closes it."""
    raw = os.environ.get("MEMNET_SERVE_IDLE_S", "").strip()
    try:
        value = float(raw) if raw else _SERVE_IDLE_S_DEFAULT
    except ValueError:
        return _SERVE_IDLE_S_DEFAULT
    return value if value > 0 else _SERVE_IDLE_S_DEFAULT


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        from memnet import request_log

        if self.request.family in (socket.AF_INET, socket.AF_INET6):
            try:
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
        conn_id = request_log.next_conn_id()
        seq = 0
        while True:
            # Between keep-alive frames: idle timeout or EOF closes quietly, no trace.
            if seq and not self._wait_next_frame():
                return
            seq += 1
            self._keep_alive = False
            self._trace = request_log.begin(conn_id)
            self._trace.seq = seq
            self._trace.client = request_log.client_label(self.request, self.client_address)
            try:
                self._handle_one()
            finally:
                request_log.finish(self._trace)
            if not self._keep_alive:
                return

    def _wait_next_frame(self) -> bool:
        """True when the kept socket has a next frame to read (not idle, not EOF)."""
        try:
            ready, _, _ = select.select([self.request], [], [], serve_idle_s())
        except (OSError, ValueError):
            return False
        return bool(ready) and not _peer_gone(self.request)

    def _handle_one(self) -> None:
        from memnet import request_log

        trace = self._trace
        try:
            raw_len = self._read_exact(4)
            if not raw_len:
                trace.skip = True  # bare connect (probe): not a request
                return
            (length,) = struct.unpack(">I", raw_len)
            max_frame = serve_max_frame_bytes()
            if length > max_frame:
                try:
                    from memnet.admin_usage import note_error

                    note_error("frame_too_large", "")
                except Exception:  # noqa: BLE001
                    pass
                self._send_envelope(
                    _protocol_envelope(
                        "frame_too_large",
                        f"request frame {length} bytes exceeds cap {max_frame}",
                    )
                )
                return
            body = self._read_exact(length)
            if body is None:
                trace.outcome = "incomplete_frame"
                return
            request_log.mark_received(trace, len(body))
            try:
                payload = json.loads(body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                self._send_envelope(_protocol_envelope("bad_frame", str(exc)))
                return
            if not isinstance(payload, dict):
                self._send_envelope(
                    _protocol_envelope("bad_request", "payload must be a JSON object")
                )
                return
            request_log.describe_payload(trace, payload)
            response = self._run_request(payload)
            trace.t_done = time.perf_counter()
            request_log.describe_response(trace, response)
            if response is None:
                return
            keep = payload.get("keep_alive") is True
            if keep:
                response = {**response, "keep_alive": True}
            self._send_envelope(response)
            self._keep_alive = keep and trace.outcome != "response_too_large"
        except Exception as exc:
            _LOG.exception("memnet serve handler error")
            try:
                self._send_envelope(
                    _protocol_envelope("serve_internal", f"{type(exc).__name__}: {exc}")
                )
            except OSError:
                pass

    def _run_request(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Run the CLI request; cancel Snap if the caller socket is gone."""
        from memnet.catalog_snap import reset_snap_cancel_check, set_snap_cancel_check

        cancel = threading.Event()
        stop_watch = threading.Event()

        def _watch() -> None:
            while not stop_watch.wait(0.05):
                if _peer_gone(self.request):
                    cancel.set()
                    return

        watcher = threading.Thread(target=_watch, daemon=True)
        token = set_snap_cancel_check(cancel.is_set)
        watcher.start()
        try:
            response = _handle_request(payload)
            if _peer_gone(self.request):
                return None
            return response
        finally:
            stop_watch.set()
            reset_snap_cancel_check(token)

    def _send_envelope(self, response: dict[str, Any]) -> None:
        data = json.dumps(response).encode("utf-8")
        max_frame = serve_max_frame_bytes()
        too_large = len(data) > max_frame
        if too_large:
            data = json.dumps(
                _protocol_envelope(
                    "response_too_large",
                    f"response {len(data)} bytes exceeds cap {max_frame}",
                )
            ).encode("utf-8")
        trace = getattr(self, "_trace", None)
        if trace is not None:
            from memnet import request_log

            trace.bytes_out = len(data)
            request_log.describe_response(trace, response)
            if too_large:
                trace.outcome = "response_too_large"
        frame = struct.pack(">I", len(data)) + data
        t_send = time.perf_counter()
        try:
            self.request.sendall(frame)
        except OSError:
            if trace is not None:
                trace.outcome = "peer_gone"
            raise
        finally:
            if trace is not None:
                request_log.add_send_time(trace, time.perf_counter() - t_send)

    def _read_exact(self, n: int) -> bytes | None:
        chunks: list[bytes] = []
        got = 0
        while got < n:
            part = self.request.recv(n - got)
            if not part:
                return None
            chunks.append(part)
            got += len(part)
        return b"".join(chunks)


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    # Default listen backlog is 5. A burst of clients (and the gateway's
    # probe plus command) would be refused before a thread accepts them.
    request_queue_size = 128


def run_serve(host: str | None = None, port: int | None = None) -> None:
    host = host or serve_host()
    port = port or serve_port()
    validate_serve_bind_host(host)
    # Refuses to start on conflicting snapshot dirs (config_conflict, MN-REQ-05.5).
    Caps()
    os.environ["MEMNET_SERVE_INTERNAL"] = "1"
    from memnet.upgrade import startup_restore_or_exit

    startup_restore_or_exit()
    # MN-REQ-06.20: live persist worker after restore; MEMNET_PERSIST=off starts nothing.
    from memnet.persist import install_stop_handler, start_from_env

    worker = start_from_env()
    try:
        from memnet.admin_usage import mark_serve_start

        mark_serve_start()
    except Exception:  # noqa: BLE001 — serve must start even if tally origin fails
        pass
    # Optional CheapLlmImportGuard when MEMNET_IMPORT_GUARD_API_KEY is set (#63).
    try:
        from memnet.cheap_llm_import_guard import maybe_install_cheap_llm_import_guard

        if maybe_install_cheap_llm_import_guard():
            _LOG.info("CheapLlmImportGuard installed (env key present)")
    except Exception:  # noqa: BLE001 — serve must start even if guard install fails
        _LOG.exception("CheapLlmImportGuard install skipped")
    with _Server((host, port), _Handler) as server:
        install_stop_handler(server, worker)
        server.serve_forever()


def send_command(
    args: list[str],
    *,
    stdin: str | None = None,
    host: str | None = None,
    port: int | None = None,
    admin_token: str | None = None,
    admin_usage: bool = False,
    timeout: float | None = None,
    retry_s: float | None = None,
) -> dict[str, Any]:
    host = host or serve_host()
    port = port or serve_port()
    wait = SERVE_CLIENT_TIMEOUT_S if timeout is None else timeout
    payload_obj: dict[str, Any] = {"args": args}
    if stdin is not None:
        payload_obj["stdin"] = stdin
    if admin_token is not None:
        payload_obj["admin_token"] = admin_token
    if admin_usage:
        payload_obj["admin_usage"] = True
    payload = json.dumps(payload_obj).encode("utf-8")
    max_frame = serve_max_frame_bytes()
    if len(payload) + 4 > max_frame:
        return _protocol_envelope(
            "frame_too_large",
            f"request payload {len(payload)} bytes exceeds cap {max_frame}",
        )
    from memnet.serve_pool import POOL

    return POOL.send(host, port, payload_obj, wait, retry_s=retry_s)


def _peer_gone(sock: socket.socket) -> bool:
    """True when the caller closed the serve socket (MN-REQ-11.17.4)."""
    try:
        ready, _, _ = select.select([sock], [], [], 0)
    except (OSError, ValueError):
        return True
    if not ready:
        return False
    try:
        data = sock.recv(1, socket.MSG_PEEK)
    except BlockingIOError:
        return False
    except OSError:
        return True
    return data == b""


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    chunks: list[bytes] = []
    got = 0
    while got < n:
        part = sock.recv(n - got)
        if not part:
            raise ConnectionError("connection closed")
        chunks.append(part)
        got += len(part)
    return b"".join(chunks)


def probe(host: str | None = None, port: int | None = None) -> bool:
    host = host or serve_host()
    port = port or serve_port()
    from memnet.serve_pool import POOL

    return POOL.probe(host, port)
