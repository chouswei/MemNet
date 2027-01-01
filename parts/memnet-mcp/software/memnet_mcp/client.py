"""Run MemNet CLI commands via in-process engine (primary) or TCP fallback."""

from __future__ import annotations

import base64
import http.client
import json
import os
import select
import socket
import threading
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit
from urllib.request import getproxies, proxy_bypass

from memnet.in_process_engine import run_argv
from memnet.serve import send_command
from memnet.serve_retry import RequestKind, argv_kind
from memnet_mcp.parse import extract_errors, extract_session_id, extract_warnings

_SERVE_REQUIRED = "@ERR: serve_required|run memnet serve in another terminal first"


@dataclass
class MemNetResponse:
    exit_code: int
    stdout: str
    stderr: str
    session_id: str | None
    errors: list[str]
    # The @WRN lines of stderr, so an agent sees advisories without reading stderr (#19).
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(
            {
                "exit_code": self.exit_code,
                "stdout": self.stdout,
                "stderr": self.stderr,
                "session_id": self.session_id,
                "errors": self.errors,
                "warnings": self.warnings,
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_raw(
        cls,
        raw: dict,
        *,
        session_hint: str | None = None,
    ) -> MemNetResponse:
        stdout = raw.get("stdout") or ""
        stderr = raw.get("stderr") or ""
        sid = extract_session_id(stdout, stderr) or session_hint
        errors = extract_errors(stderr)
        return cls(
            exit_code=int(raw.get("exit_code", 1)),
            stdout=stdout,
            stderr=stderr,
            session_id=sid,
            errors=errors,
            warnings=extract_warnings(stderr),
        )

    @classmethod
    def serve_required(cls, *, session_hint: str | None = None) -> MemNetResponse:
        return cls(
            exit_code=2,
            stdout="",
            stderr=_SERVE_REQUIRED + "\n",
            session_id=session_hint or os.environ.get("MEMNET_SESSION"),
            errors=[_SERVE_REQUIRED],
        )

    @classmethod
    def merge(cls, primary: MemNetResponse, follow: MemNetResponse) -> MemNetResponse:
        """Chain responses (e.g. session open then seed add). Keeps primary session_id."""
        if primary.exit_code != 0:
            return primary
        stdout = primary.stdout
        if follow.stdout:
            stdout = f"{stdout}{follow.stdout}" if stdout else follow.stdout
        stderr = primary.stderr
        if follow.stderr:
            stderr = f"{stderr}{follow.stderr}" if stderr else follow.stderr
        return cls(
            exit_code=follow.exit_code,
            stdout=stdout,
            stderr=stderr,
            session_id=primary.session_id or follow.session_id,
            errors=primary.errors + follow.errors,
            warnings=primary.warnings + follow.warnings,
        )


_NO_SESSION_ARG = frozenset(
    {
        ("session", "load"),
        ("session", "open"),
        ("session", "list"),
        ("session", "close"),
        ("session", "expire-status"),
        ("session", "verb-usage"),
        ("session", "load-report"),
    }
)


def _append_session(argv: list[str], session: str | None) -> list[str]:
    out = list(argv)
    key = (argv[0], argv[1]) if len(argv) >= 2 else ()
    if key in _NO_SESSION_ARG:
        return out
    if key == ("query", "history") and "--record" in out:
        return out  # a record is read without a session (MN-REQ-21.1)
    if session and "--session" not in out:
        out.extend(["--session", session])
    return out


def _transport() -> str:
    """inprocess (default) | tcp | gateway — MN-REQ-06.1 / 06.3 / 06.22."""
    explicit = os.environ.get("MEMNET_MCP_TRANSPORT", "").strip().lower()
    if explicit == "gateway":
        return "gateway"
    if explicit in ("tcp", "serve"):
        return "tcp"
    if explicit in ("inprocess", "inline", "local"):
        return "inprocess"
    # Legacy test flag forces in-process
    if os.environ.get("MEMNET_TEST_INLINE"):
        return "inprocess"
    return "inprocess"


_GATEWAY_TIMEOUT_S = 60
_GATEWAY_UNREACHABLE = "@ERR: gateway_unreachable|gateway did not answer"
# One kept-alive HTTP connection to the front desk per thread and gateway address,
# so each call does not pay a new TCP connect (MN-REQ-06.22).
_gateway_conns = threading.local()


@dataclass(frozen=True)
class _Proxy:
    """The proxy a gateway call goes through (#398): its scheme, address and auth header."""

    scheme: str
    host: str
    port: int | None
    auth: str | None


class _UnusableProxy(ValueError):
    """A proxy variable is set but cannot be used; the call fails closed (#407)."""


def _gateway_proxy(scheme: str, host: str, port: int | None) -> _Proxy | None:
    """The proxy for this gateway address, by urllib's rule (MN-REQ-06.22 (2), #398).

    HTTP_PROXY for an http URL, HTTPS_PROXY for an https one, none when NO_PROXY
    matches the host. Credentials in the proxy URL become Basic Proxy-Authorization.
    ALL_PROXY is not read, as in urllib. A set proxy that cannot be used (a scheme
    other than http or https, no host, a bad port) raises ``_UnusableProxy``, so the
    call fails closed and never goes direct (#407). The message names the variable
    and the scheme, never the proxy's credentials.
    """
    raw = getproxies().get(scheme)
    if not raw:
        return None
    if proxy_bypass(f"{host}:{port}" if port else host):
        return None
    var = f"{scheme.upper()}_PROXY"
    if "://" not in raw:
        raw = "http://" + raw
    try:
        parts = urlsplit(raw)
        p_scheme = parts.scheme.lower()
        p_host = parts.hostname or ""
        p_port = parts.port
    except ValueError:
        raise _UnusableProxy(f"{var} is not a usable proxy URL") from None
    if p_scheme not in ("http", "https"):
        raise _UnusableProxy(f"{var} scheme {p_scheme} is not supported (http or https only)")
    if not p_host:
        raise _UnusableProxy(f"{var} names no proxy host")
    auth = None
    if parts.username is not None:
        user_pass = f"{unquote(parts.username)}:{unquote(parts.password or '')}"
        auth = "Basic " + base64.b64encode(user_pass.encode("utf-8")).decode("ascii")
    return _Proxy(p_scheme, p_host, p_port, auth)


def _gateway_conn(
    scheme: str, host: str, port: int | None, proxy: _Proxy | None = None
) -> tuple[http.client.HTTPConnection, bool]:
    """Kept-alive connection for this thread, and whether it was already used.

    Through a proxy an https gateway is tunnelled with CONNECT; an http gateway is
    asked of the proxy itself (absolute URL, see ``_gateway_call``), as urllib does.
    """
    key = (scheme, host, port, proxy)
    conns: dict = getattr(_gateway_conns, "conns", None) or {}
    _gateway_conns.conns = conns
    # A changed proxy: close the connection kept for this gateway under the old one (#407).
    for old in [k for k in conns if k[:3] == key[:3] and k != key]:
        conns.pop(old).close()
    conn = conns.get(key)
    if conn is not None and _peer_closed(conn.sock):
        conn.close()
        conn = None
    if conn is not None:
        return conn, conn.sock is not None
    if proxy is None:
        cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        conn = cls(host, port, timeout=_GATEWAY_TIMEOUT_S)
    elif scheme == "https":
        conn = http.client.HTTPSConnection(proxy.host, proxy.port, timeout=_GATEWAY_TIMEOUT_S)
        tunnel_headers = {"Proxy-Authorization": proxy.auth} if proxy.auth else None
        conn.set_tunnel(host, port, headers=tunnel_headers)
    else:
        cls = http.client.HTTPSConnection if proxy.scheme == "https" else http.client.HTTPConnection
        conn = cls(proxy.host, proxy.port, timeout=_GATEWAY_TIMEOUT_S)
    conns[key] = conn
    return conn, False


def _peer_closed(sock: socket.socket | None) -> bool:
    """True when the gateway has closed a kept-alive connection (for example a restart)."""
    if sock is None:
        return False
    try:
        ready, _, _ = select.select([sock], [], [], 0)
        if not ready:
            return False
        return sock.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


def _drop_gateway_conn(
    scheme: str, host: str, port: int | None, proxy: _Proxy | None = None
) -> None:
    conns: dict = getattr(_gateway_conns, "conns", None) or {}
    conn = conns.pop((scheme, host, port, proxy), None)
    if conn is not None:
        conn.close()


def _gateway_call(argv: list[str], stdin: str | None, extra: dict | None = None) -> dict:
    """POST one call to the product gateway (MN-REQ-06.22); return its serve envelope.

    The HTTP connection is kept alive and reused by later calls on the same thread.
    A reused connection the gateway has since closed is retried once on a new one
    when the request cannot have run (the send failed) or the call only reads, the
    same rule as the serve pool (MN-REQ-06.19); a write is never sent twice.
    HTTP_PROXY, HTTPS_PROXY and NO_PROXY apply as in urllib (#398); a set proxy
    that cannot be used fails the call closed (#407).
    """
    url = os.environ.get("MEMNET_GATEWAY_URL", "").strip()
    token = os.environ.get("MEMNET_GATEWAY_TOKEN", "").strip()
    if not url or not token:
        err = "@ERR: gateway_unconfigured|set MEMNET_GATEWAY_URL and MEMNET_GATEWAY_TOKEN"
        return {"exit_code": 2, "stdout": "", "stderr": err + "\n"}
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        host = parts.hostname or ""
        port = parts.port
    except ValueError:
        scheme, host, port = "", "", None
    if scheme not in ("http", "https") or not host:
        return {"exit_code": 2, "stdout": "", "stderr": _GATEWAY_UNREACHABLE + "\n"}
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    body = json.dumps({**(extra or {}), "args": argv, "stdin": stdin}).encode("utf-8")
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
    try:
        proxy = _gateway_proxy(scheme, host, port)
    except _UnusableProxy as exc:
        err = f"@ERR: gateway_unreachable|{exc}"
        return {"exit_code": 2, "stdout": "", "stderr": err + "\n"}
    if proxy is not None and scheme == "http":
        # A plain-HTTP proxy is asked for the absolute URL (no tunnel), as urllib does.
        netloc = f"[{host}]" if ":" in host else host
        target = f"http://{netloc}{f':{port}' if port else ''}{target}"
        if proxy.auth:
            headers["Proxy-Authorization"] = proxy.auth
    read_only = argv_kind(argv) is RequestKind.READ
    for _attempt in range(2):
        conn, reused = _gateway_conn(scheme, host, port, proxy)
        sent = False
        try:
            conn.request("POST", target, body=body, headers=headers)
            sent = True
            resp = conn.getresponse()
            data = resp.read()
            if resp.will_close:
                _drop_gateway_conn(scheme, host, port, proxy)
        except (OSError, http.client.HTTPException):
            _drop_gateway_conn(scheme, host, port, proxy)
            if reused and (not sent or read_only):
                continue
            break
        try:
            reply = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            break
        if isinstance(reply, dict):
            return reply
        break
    return {"exit_code": 2, "stdout": "", "stderr": _GATEWAY_UNREACHABLE + "\n"}


def run_memnet(
    argv: list[str],
    *,
    stdin: str | None = None,
    session: str | None = None,
) -> MemNetResponse:
    """Execute a memnet CLI argv list; return structured wire output.

    Default: InProcessEngine. MEMNET_MCP_TRANSPORT=tcp uses TcpServeBridge,
    =gateway uses the product gateway (MN-REQ-06.22).
    """
    session = session or os.environ.get("MEMNET_SESSION")
    full_argv = _append_session(argv, session)
    mode = _transport()

    if mode == "gateway":
        return MemNetResponse.from_raw(_gateway_call(full_argv, stdin), session_hint=session)

    if mode == "tcp":
        # No probe gate: send_command pauses through a serve restart (MN-REQ-06.19).
        try:
            raw = send_command(full_argv, stdin=stdin)
        except OSError:
            return MemNetResponse.serve_required(session_hint=session)
        return MemNetResponse.from_raw(raw, session_hint=session)

    raw = run_argv(full_argv, stdin=stdin)
    return MemNetResponse.from_raw(raw, session_hint=session)
