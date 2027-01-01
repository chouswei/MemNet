"""MemNet product gateway — a memnet-mcp capability (MN-REQ-06.12).

One process routes a serve envelope to the owning ``memnet serve``.
Products never open a second product's sessions. Args and stdin are
forwarded unchanged. Engine ``@ERR`` / ``@WRN`` / ``@STAT`` lines and
``exit_code`` come back as the backend wrote them, except the session
list membership filter.

When ``MEMNET_GATEWAY_CONFIG`` is unset, this module is not started.
stdio and streamable-http memnet-mcp stay single-backend.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import re
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from memnet import cross_session
from memnet.config import DEFAULT_QUERY_MAX_ROWS
from memnet.serve import is_loopback_bind_host, send_command

DEFAULT_BIND = "127.0.0.1"
DEFAULT_PORT = 18770
DEFAULT_PATH = "/gateway"
DEFAULT_BODY_MAX = 4 * 1024 * 1024
DEFAULT_TIMEOUT_S = 30.0
DEFAULT_VERSION_CACHE_S = 15.0
# MN-REQ-06.24: a load-report probe has its own short timeout (capped by
# backend_timeout_s) and a failed report is remembered briefly as unknown.
DEFAULT_LOAD_PROBE_TIMEOUT_S = 1.0
DEFAULT_LOAD_FAIL_CACHE_S = 5.0
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_TAILSCALE_V6 = ipaddress.ip_network("fd7a:115c:a1e0::/48")
_STAT_SESSIONS = re.compile(r"^@STAT:\s*sessions\|(\d+)/(\d+)\s*$")
_CLIENT_TIMEOUT = "@ERR: serve_timeout|wait exceeded"
_PLACE_CMDS = frozenset({"open"})
_REFUSED_ARGV0 = frozenset({"admin", "serve"})
# MN-REQ-21.3: an opaque account id of the product, never an email address.
_ACCOUNT = re.compile(r"[A-Za-z0-9._:-]{1,128}")
# MN-REQ-21.1: the commands that take --record. The gateway stamps their owner.
_RECORD_CMDS = frozenset(
    {("session", "open"), ("session", "load"), ("session", "declare"), ("query", "history")}
)
# First release whose engine records a writer; older ones refuse the flags.
_WRITER_SINCE = (0, 25, 0)
_WRITE_SESSION_CMDS = frozenset(
    {"open", "declare", "copy", "load", "set-limits", "acl-enable", "acl-grant", "acl-bind"}
)


class GatewayConfigError(ValueError):
    """Registry file is not usable. The listener does not start."""


class GatewayBindError(RuntimeError):
    """Bind host is public, or is not loopback or tailnet."""


@dataclass
class HandleResult:
    http_status: int
    exit_code: int
    stdout: str
    stderr: str
    # One envelope per backend, each with its ``backend`` id (each_backend, #391).
    backends: list[dict[str, Any]] | None = None

    def envelope(self) -> dict[str, Any]:
        env: dict[str, Any] = {
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
        }
        if self.backends is not None:
            env["backends"] = self.backends
        return env


@dataclass
class Backend:
    id: str
    host: str
    port: int
    # Optional memory budget for placement (#388, MN-REQ-06.24): free slots are
    # scaled by the share of this budget the serve's reported rss leaves.
    memory_budget_bytes: int | None = None


@dataclass
class Credential:
    id: str
    sha256: str
    revoked: bool = False


@dataclass
class Product:
    id: str
    backends: list[str]
    houses: dict[str, str]
    pinned_version: str
    credentials: list[Credential]
    accounts: bool = False  # the product may name its end account per request


@dataclass
class OwnerRow:
    product: str
    backend: str


@dataclass
class Counts:
    requests: int = 0
    gateway_refusals: int = 0
    backend_errors: int = 0


@dataclass
class ProductGateway:
    """In-process router. ``start`` listens; ``handle`` is the contract."""

    backends: dict[str, Backend]
    products: dict[str, Product]
    bind_host: str
    bind_port: int
    path: str
    body_max_bytes: int
    state_path: str
    admin_sha256: str | None
    timeout_s: float = DEFAULT_TIMEOUT_S
    version_cache_s: float = DEFAULT_VERSION_CACHE_S
    load_probe_timeout_s: float = DEFAULT_LOAD_PROBE_TIMEOUT_S
    load_fail_cache_s: float = DEFAULT_LOAD_FAIL_CACHE_S
    owners: dict[str, OwnerRow] = field(default_factory=dict)
    counts: dict[str, Counts] = field(default_factory=dict)
    # MN-REQ-21.1: record id to owner, in its own file beside the sessions file so
    # that an older gateway cannot rewrite it away.
    records: dict[str, OwnerRow] = field(default_factory=dict)
    # Record ids held by calls still in flight: id to (row, number of calls).
    _claims: dict[str, tuple[OwnerRow, int]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _ver_cache: dict[str, tuple[float, str | None]] = field(default_factory=dict)
    # backend id -> (read at, free slots or None when unknown, memory share left)
    _load_cache: dict[str, tuple[float, int | None, float]] = field(default_factory=dict)
    _httpd: ThreadingHTTPServer | None = field(default=None, repr=False)
    _thread: threading.Thread | None = field(default=None, repr=False)
    # Open client connections. A kept-alive connection outlives ``shutdown()``, so
    # ``stop()`` closes them; otherwise a stopped gateway still answers on them.
    _conns: set[socket.socket] = field(default_factory=set, repr=False)
    _conns_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @classmethod
    def load(
        cls,
        path: str,
        *,
        bind_host: str | None = None,
        bind_port: int | None = None,
    ) -> ProductGateway:
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise GatewayConfigError(f"gateway config: {exc}") from exc
        if not isinstance(raw, dict):
            raise GatewayConfigError("gateway config must be a JSON object")
        return cls.from_dict(raw, bind_host=bind_host, bind_port=bind_port)

    @classmethod
    def from_dict(
        cls,
        raw: dict[str, Any],
        *,
        bind_host: str | None = None,
        bind_port: int | None = None,
    ) -> ProductGateway:
        backends = _parse_backends(raw.get("backends"))
        products = _parse_products(raw.get("products"), backends)
        host = bind_host if bind_host is not None else str(raw.get("bind") or DEFAULT_BIND)
        port = bind_port if bind_port is not None else int(raw.get("port") or DEFAULT_PORT)
        path = str(raw.get("path") or DEFAULT_PATH)
        if not path.startswith("/"):
            path = "/" + path
        body_max = int(raw.get("body_max_bytes") or DEFAULT_BODY_MAX)
        if body_max < 1:
            raise GatewayConfigError("body_max_bytes must be positive")
        state_path = str(raw.get("state_path") or "").strip()
        if not state_path:
            raise GatewayConfigError("state_path is required")
        admin = raw.get("admin") or {}
        admin_sha = None
        if isinstance(admin, dict) and admin.get("sha256"):
            admin_sha = _hex64(str(admin["sha256"]), what="admin.sha256")
        timeout_s = float(raw.get("backend_timeout_s") or DEFAULT_TIMEOUT_S)
        version_cache_s = float(
            raw["version_cache_s"] if "version_cache_s" in raw else DEFAULT_VERSION_CACHE_S
        )
        load_probe_timeout_s = _float_key(
            raw, "load_probe_timeout_s", min(DEFAULT_LOAD_PROBE_TIMEOUT_S, timeout_s)
        )
        if not load_probe_timeout_s > 0:
            raise GatewayConfigError("load_probe_timeout_s must be positive")
        load_fail_cache_s = _float_key(raw, "load_fail_cache_s", DEFAULT_LOAD_FAIL_CACHE_S)
        if not load_fail_cache_s >= 0:
            raise GatewayConfigError("load_fail_cache_s must be zero or positive")
        gw = cls(
            backends=backends,
            products=products,
            bind_host=host,
            bind_port=port,
            path=path.rstrip("/") or "/",
            body_max_bytes=body_max,
            state_path=state_path,
            admin_sha256=admin_sha,
            timeout_s=timeout_s,
            version_cache_s=version_cache_s,
            load_probe_timeout_s=load_probe_timeout_s,
            load_fail_cache_s=load_fail_cache_s,
            counts={pid: Counts() for pid in products},
        )
        gw._load_owners()
        gw._load_records()
        return gw

    @property
    def admin_path(self) -> str:
        return self.path.rstrip("/") + "/admin/counts"

    @property
    def bound_port(self) -> int:
        if self._httpd is not None:
            return int(self._httpd.server_address[1])
        return self.bind_port

    def start(self) -> None:
        validate_gateway_bind(self.bind_host)
        handler = _handler_factory(self)
        self._httpd = ThreadingHTTPServer((self.bind_host, self.bind_port), handler)
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="memnet-product-gateway",
            daemon=True,
        )
        self._thread.start()

    def serve_forever(self) -> None:
        validate_gateway_bind(self.bind_host)
        handler = _handler_factory(self)
        httpd = ThreadingHTTPServer((self.bind_host, self.bind_port), handler)
        self._httpd = httpd
        host, port = httpd.server_address[:2]
        names = ",".join(sorted(self.products))
        sys.stderr.write(f"MEMNET_GATEWAY={host}:{port}{self.path} products={names}\n")
        sys.stderr.flush()
        try:
            httpd.serve_forever()
        finally:
            httpd.server_close()

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        with self._conns_lock:
            conns = list(self._conns)
            self._conns.clear()
        for conn in conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def counts_public(self) -> dict[str, Any]:
        with self._lock:
            products = {
                pid: {
                    "requests": self.counts[pid].requests,
                    "gateway_refusals": self.counts[pid].gateway_refusals,
                    "backend_errors": self.counts[pid].backend_errors,
                }
                for pid in self.products
            }
        return {"products": products}

    def handle(
        self,
        *,
        method: str,
        path: str,
        authorization: str | None,
        body: bytes,
    ) -> HandleResult:
        route = urlsplit(path).path
        if method == "GET" and route == self.admin_path:
            return self._admin(authorization)
        if method != "POST" or route != self.path:
            return _gateway("bad_request", "POST " + self.path, http=404)
        if len(body) > self.body_max_bytes:
            return _gateway(
                "body_too_large",
                f"{len(body)} bytes exceeds {self.body_max_bytes}",
                http=413,
            )
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _gateway("bad_request", "body must be a JSON object", http=400)
        if not isinstance(payload, dict):
            return _gateway("bad_request", "body must be a JSON object", http=400)
        token = _bearer(authorization)
        principal = self._product_for_token(token) if token else None
        if principal is None:
            return _gateway("auth", "bearer required", http=401)
        product, cred = principal
        self._bump(product.id, requests=1)
        result = self._dispatch(product, cred, payload)
        _log_gateway_call(product.id, payload, result)
        if result.stderr.startswith("@ERR: gateway_"):
            self._bump(product.id, refusals=1)
        elif result.exit_code != 0:
            self._bump(product.id, backend_errors=1)
        return result

    def _admin(self, authorization: str | None) -> HandleResult:
        if not self.admin_sha256:
            return _gateway("unconfigured", "admin counts", http=404)
        token = _bearer(authorization)
        digest = hashlib.sha256(token.encode()).hexdigest() if token else ""
        if not token or not hmac.compare_digest(digest, self.admin_sha256):
            return _gateway("auth", "admin bearer required", http=401)
        body = json.dumps(self.counts_public(), ensure_ascii=False)
        return HandleResult(200, 0, body, "")

    def _dispatch(
        self, product: Product, cred: Credential, payload: dict[str, Any]
    ) -> HandleResult:
        namespace = payload.get("namespace", payload.get("product"))
        if namespace is not None and namespace != product.id:
            return _gateway("auth", "credential is not scoped to this namespace", http=401)
        args = payload.get("args")
        if not isinstance(args, list) or not all(isinstance(item, str) for item in args):
            return _gateway("bad_request", "args must be a list of strings", http=400)
        argv = list(args)
        stdin = payload.get("stdin", None)
        if stdin is not None and not isinstance(stdin, str):
            return _gateway("bad_request", "stdin must be a string", http=400)
        # "--" would hide the command words from the checks below and from the writer stamp.
        if not argv or argv[0] in _REFUSED_ARGV0:
            return _gateway("forbidden", "command is not forwarded", http=403)
        resolved: list[str] = []
        parsed = _parse_forwarded(argv, resolved)
        # A leading "--" is refused only when it would hide a write from the writer stamp.
        if argv[0] == "--" and (parsed is None or _command_words([*parsed.path, *parsed.args])):
            return _gateway("forbidden", "command is not forwarded", http=403)
        if resolved and resolved[0] in _REFUSED_ARGV0:
            return _gateway("forbidden", "command is not forwarded", http=403)
        if parsed is not None:
            # Later routing checks use the command path the backend parser resolved.
            argv = [*parsed.path, *parsed.args]
        try:
            session = _session_of(payload, argv, parsed)
        except ValueError as exc:
            return _gateway("bad_request", str(exc), http=400)
        kind = _kind(argv, parsed)
        house = payload.get("house")
        backend_pin = payload.get("backend")
        if house is not None and not isinstance(house, str):
            return _gateway("bad_request", "house must be a string", http=400)
        if backend_pin is not None and not isinstance(backend_pin, str):
            return _gateway("bad_request", "backend must be a string", http=400)
        each_backend = payload.get("each_backend", False)
        if not isinstance(each_backend, bool):
            return _gateway("bad_request", "each_backend must be true or false", http=400)
        account = payload.get("account")
        if account is not None:
            if not product.accounts:
                return _gateway("forbidden", "accounts not enabled for this product", http=403)
            if not isinstance(account, str) or not _ACCOUNT.fullmatch(account):
                return _gateway("invalid_field", "account", http=400)
        argv = _without_record_owner(argv)
        record = None
        if parsed is not None:
            value = parsed.params.get("record")
            if isinstance(value, str) and value:
                record = value
        if record is not None:
            if tuple(argv[:2]) not in _RECORD_CMDS or each_backend:
                return _gateway("forbidden", "--record is not forwarded here", http=403)
        argv = _with_principal(argv, product, cred, account)
        if record is not None:
            # Right after the command words, so no client flag can take it as its value.
            argv = [*argv[:2], "--record-owner", product.id, *argv[2:]]
            return self._with_record(
                product,
                argv,
                stdin,
                record,
                session,
                house=house,
                backend_pin=backend_pin,
            )
        if each_backend:
            if kind != "probe":
                return _gateway("bad_request", "each_backend is for probe verbs only", http=400)
            if house is not None or backend_pin is not None:
                return _gateway("bad_request", "each_backend takes no house or backend", http=400)
            return self._probe_each(product, argv, stdin)
        if kind == "list":
            return self._list(product, argv, stdin)
        if kind == "place":
            return self._place(product, argv, stdin, house=house, backend_pin=backend_pin)
        if kind == "probe":
            return self._probe(product, argv, stdin, house=house, backend_pin=backend_pin)
        if not session:
            return _gateway("bad_request", "session required", http=400)
        return self._owned(
            product,
            argv,
            stdin,
            session,
            house=house,
            backend_pin=backend_pin,
        )

    def _place(
        self,
        product: Product,
        argv: list[str],
        stdin: str | None,
        *,
        house: str | None,
        backend_pin: str | None,
    ) -> HandleResult:
        chosen, err = self._select_new(product, house=house, backend_pin=backend_pin)
        if err is not None or chosen is None:
            return err or _gateway("backend_unreachable", "no backend", http=502)
        raw = self._forward(chosen, argv, stdin)
        if raw is None:
            return _gateway("backend_unreachable", chosen.id, http=502)
        result = _from_backend(raw)
        if result.exit_code == 0:
            for sid in _sids(result.stdout, result.stderr):
                self._remember(sid, product.id, chosen.id)
        return result

    def _with_record(
        self,
        product: Product,
        argv: list[str],
        stdin: str | None,
        record: str,
        session: str | None,
        *,
        house: str | None,
        backend_pin: str | None,
    ) -> HandleResult:
        """A call naming a record goes to the record's backend, for its owner only.

        The engine checks the stamped owner too, so a lost records file opens nothing.
        """
        refused = _gateway("forbidden_record", "not owned by this product", http=403)
        row = self._record_row(record)
        if row is not None and (row.product != product.id or row.backend not in product.backends):
            return refused
        named = self._named_backend(product, house=house, backend_pin=backend_pin)
        if isinstance(named, HandleResult):
            return named
        if row is not None and named is not None and named.id != row.backend:
            return refused
        history = argv[:2] == ["query", "history"]
        # session load --file=F has no session either: it places like --file F.
        sessionless = history or argv[:2] == ["session", "load"]
        placed = _kind(argv) == "place" or (sessionless and not session)
        if not placed:
            if not session:
                return _gateway("bad_request", "session required", http=400)
            with self._lock:
                owner = self.owners.get(session)
            if owner is None or owner.product != product.id:
                return _gateway("forbidden_session", "not owned by this product", http=403)
            target = named.id if named is not None else owner.backend
            if row is not None and row.backend != target:
                return refused
        elif row is None:
            chosen, err = self._select_new(product, house=house, backend_pin=backend_pin)
            if err is not None or chosen is None:
                return err or _gateway("backend_unreachable", "no backend", http=502)
            target = chosen.id
        else:
            check = self._require_live(self.backends[row.backend], product)
            if check is not None:
                return check
            target = row.backend
        claim = self._claim_record(record, product.id, target)
        keep = False
        try:
            if claim.product != product.id or claim.backend != target:
                return refused
            if placed:
                raw = self._forward(self.backends[target], argv, stdin)
                if raw is None:
                    return _gateway("backend_unreachable", target, http=502)
                result = _from_backend(raw)
                if result.exit_code == 0:
                    for sid in _sids(result.stdout, result.stderr):
                        self._remember(sid, product.id, target)
            else:
                result = self._owned(
                    product,
                    argv,
                    stdin,
                    session or "",
                    house=house,
                    backend_pin=backend_pin,
                )
            keep = result.exit_code == 0 and not history
            return result
        finally:
            self._release_record(record, keep=keep)

    def _record_row(self, record: str) -> OwnerRow | None:
        with self._lock:
            held = self._claims.get(record)
            return self.records.get(record) or (held[0] if held else None)

    def _claim_record(self, record: str, product_id: str, backend_id: str) -> OwnerRow:
        """Hold a record id for one call, so two calls cannot place it on two backends."""
        with self._lock:
            held = self._claims.get(record)
            row = self.records.get(record) or (held[0] if held else None)
            row = row or OwnerRow(product=product_id, backend=backend_id)
            self._claims[record] = (row, (held[1] if held else 0) + 1)
            return row

    def _release_record(self, record: str, *, keep: bool) -> None:
        with self._lock:
            row, count = self._claims[record]
            if count > 1:
                self._claims[record] = (row, count - 1)
            else:
                del self._claims[record]
            if keep and record not in self.records:
                self.records[record] = row
                self._save_records_locked()

    def _probe(
        self,
        product: Product,
        argv: list[str],
        stdin: str | None,
        *,
        house: str | None,
        backend_pin: str | None,
    ) -> HandleResult:
        chosen, err = self._select_new(product, house=house, backend_pin=backend_pin)
        if err is not None or chosen is None:
            return err or _gateway("backend_unreachable", "no backend", http=502)
        raw = self._forward(chosen, argv, stdin)
        if raw is None:
            return _gateway("backend_unreachable", chosen.id, http=502)
        return _from_backend(raw)

    def _probe_each(self, product: Product, argv: list[str], stdin: str | None) -> HandleResult:
        """Ask every backend of the product, in list order (each_backend, #391).

        In parallel and without the restart pause: a status read waits for no one.
        A backend that is down or off the version pin is listed with its gateway
        error, never left out.
        """
        targets = [self.backends[bid] for bid in product.backends]

        def ask(backend: Backend) -> dict[str, Any]:
            version = self._version(backend, retry_s=0.0)
            if version is None:
                err = _gateway("backend_unreachable", backend.id, http=502)
            elif version != product.pinned_version:
                err = _gateway(
                    "backend_version_mismatch",
                    f"{backend.id}|got {version}|pin {product.pinned_version}",
                    http=409,
                )
            else:
                raw = self._forward(backend, argv, stdin)
                if raw is not None:
                    return {"backend": backend.id, **_from_backend(raw).envelope()}
                err = _gateway("backend_unreachable", backend.id, http=502)
            return {"backend": backend.id, **err.envelope()}

        if len(targets) == 1:
            entries = [ask(targets[0])]
        else:
            with ThreadPoolExecutor(
                max_workers=max(len(targets), 1), thread_name_prefix="memnet-gateway-each"
            ) as pool:
                entries = list(pool.map(ask, targets))
        answered = any(not e["stderr"].startswith("@ERR: gateway_") for e in entries)
        if answered:
            return HandleResult(200, 0, "", "", backends=entries)
        result = _gateway("backend_unreachable", "none", http=502)
        result.backends = entries
        return result

    def _owned(
        self,
        product: Product,
        argv: list[str],
        stdin: str | None,
        session: str,
        *,
        house: str | None,
        backend_pin: str | None,
    ) -> HandleResult:
        with self._lock:
            row = self.owners.get(session)
        if row is None or row.product != product.id or row.backend not in product.backends:
            return _gateway("forbidden_session", "not owned by this product", http=403)
        backend = self.backends[row.backend]
        pinned = self._named_backend(product, house=house, backend_pin=backend_pin)
        if isinstance(pinned, HandleResult):
            return pinned
        if pinned is not None and pinned.id != backend.id:
            if argv[:2] == ["session", "load"]:
                return self._recall(product, argv, stdin, session, pinned)
            return _gateway("forbidden_session", "session owned by another backend", http=403)
        check = self._require_live(backend, product)
        if check is not None:
            return check
        if argv[:2] == ["query", "pin-map"]:
            hops = _cross_hops(argv, _parse_forwarded(argv))
            if hops is not None:
                return self._cross_pin_map(product, argv, stdin, backend, hops)
        raw = self._forward(backend, argv, stdin)
        if raw is None:
            return _gateway("backend_unreachable", backend.id, http=502)
        result = _from_backend(raw)
        if argv[:2] == ["query", "follow"]:
            return self._follow_hop(product, argv, result, source_backend=backend)
        if result.exit_code == 0 and len(argv) >= 2 and argv[0] == "session" and argv[1] == "close":
            # A record session keeps its row, so its owner hears session_not_found
            # from the serve, as after expiry or takeover (MN-REQ-21.1).
            if "@STAT: record|kept" not in result.stdout:
                self._forget(session)
        elif result.exit_code == 0:
            for sid in _sids(result.stdout, result.stderr):
                self._remember_new(sid, product.id, backend.id)
        return result

    def _recall(
        self,
        product: Product,
        argv: list[str],
        stdin: str | None,
        session: str,
        target: Backend,
    ) -> HandleResult:
        """Recall an expired session on the pinned backend (MN-REQ-06.27.2).

        The loading backend becomes the session's one owner: on success the owner row
        moves to it (SessionOwnerRegistry). Failure leaves the row alone, so there is
        never a second owner. With the old owner down and no pin, ``_owned`` still
        fails loudly (loudFailOwnerDown).
        """
        check = self._require_live(target, product)
        if check is not None:
            return check
        raw = self._forward(target, argv, stdin)
        if raw is None:
            return _gateway("backend_unreachable", target.id, http=502)
        result = _from_backend(raw)
        if result.exit_code == 0:
            with self._lock:
                self.owners[session] = OwnerRow(product=product.id, backend=target.id)
                self._save_owners_locked()
        return result

    def _follow_hop(
        self,
        product: Product,
        argv: list[str],
        result: HandleResult,
        *,
        source_backend: Backend,
    ) -> HandleResult:
        """Second hop of ``query follow`` when the source serve said not_reachable.

        Routes by the owners map only (never by the PROXY's target_backend label).
        A target session this product does not own reads as not reachable, so a
        foreign product's session is never confirmed. One hop: the target
        backend's reply is returned as is, even if it is itself a PROXY.
        """
        pointer = _follow_pointer(result)
        if pointer is None:
            return result
        target_session, target = pointer
        with self._lock:
            row = self.owners.get(target_session)
        if (
            row is None
            or row.product != product.id
            or row.backend not in product.backends
            or row.backend == source_backend.id
        ):
            return result
        backend = self.backends[row.backend]
        check = self._require_live(backend, product)
        if check is not None:
            return check
        hop = ["query", "follow", "--resolved-id", target, "--session", target_session]
        hop.extend(_caller_flags(argv, _parse_forwarded(argv)))
        raw = self._forward(backend, hop, None)
        if raw is None:
            return _gateway("backend_unreachable", backend.id, http=502)
        return _from_backend(raw)

    def _cross_pin_map(
        self,
        product: Product,
        argv: list[str],
        stdin: str | None,
        source_backend: Backend,
        hops: int,
    ) -> HandleResult:
        """Cross-session walk through the gateway (#442, MN-REQ-15.1).

        The source serve reads with ``--cross-hops 0``, so no serve follows a
        link on its own (two products may share a backend). The gateway then
        walks the frontier itself: each hop is a ``--cross-seed`` read on the
        backend that owns the target session, by the owners map only (never the
        PROXY's target_backend label). A session this product does not own, a
        backend that is down and any refused hop read are ``not_reachable``, so
        another product's session is never followed or confirmed.

        With ``--as-of`` (MN-REQ-20.14) a hop back into the source session reads
        that revision too; another session is read as it stands, its revisions
        being its own.
        """
        parsed_source = _parse_forwarded(argv)
        source_args = _with_flag(argv, "--cross-hops", "0")
        if parsed_source is not None:
            expected = {**parsed_source.params, "cross_hops": 0}
            rewritten = _parse_forwarded(source_args)
            if (
                rewritten is None
                or rewritten.path != parsed_source.path
                or rewritten.params != expected
            ):
                source_args = list(parsed_source.source_read)
                rewritten = _parse_forwarded(source_args)
                if (
                    rewritten is None
                    or rewritten.path != parsed_source.path
                    or rewritten.params != expected
                ):
                    return _gateway("bad_request", "args cannot be read unambiguously", http=400)
        raw = self._forward(source_backend, source_args, stdin)
        if raw is None:
            return _gateway("backend_unreachable", source_backend.id, http=502)
        result = _from_backend(raw)
        if result.exit_code != 0:
            return result
        first = cross_session.split_reply(result.stdout)
        if first.rows is None:
            return result
        body = first.body
        if first.seed_status is not None:
            body = f"{cross_session.SEED_STAT_PREFIX}{first.seed_status}\n" + body
        parsed = _parse_forwarded(argv)
        params = parsed.params if parsed is not None else None
        if params is not None:
            max_rows = params.get("max_rows")
            if not isinstance(max_rows, int):
                max_rows = DEFAULT_QUERY_MAX_ROWS
            hop_flags = _hop_flags(argv, parsed)
            source = [params["session"]] if params.get("session") else []
            as_of = [str(params["as_of"])] if params.get("as_of") is not None else []
        else:
            max_rows = _int_flag(argv, "--max-rows", DEFAULT_QUERY_MAX_ROWS)
            hop_flags = _hop_flags(argv)
            source = _flag_values(argv, "--session")[-1:]
            as_of = _flag_values(argv, "--as-of")[-1:]

        def read(link: cross_session.Link, budget: int) -> cross_session.Hop:
            flags = hop_flags
            if as_of and link.session in source:
                flags = [*flags, "--as-of", as_of[0]]
            return self._cross_hop(product, link, budget, flags)

        tail = cross_session.walk(
            first.links, hops=hops, max_rows=max_rows, rows_used=first.rows, reader=read
        )
        return HandleResult(result.http_status, result.exit_code, body + tail, result.stderr)

    def _cross_hop(
        self,
        product: Product,
        link: cross_session.Link,
        budget: int,
        hop_flags: list[str],
    ) -> cross_session.Hop:
        """One hop read on the backend that owns ``link.session`` for this product."""
        unreachable = cross_session.Hop(cross_session.NOT_REACHABLE)
        if link.kind not in cross_session.SEED_KINDS:
            return unreachable
        with self._lock:
            row = self.owners.get(link.session)
        if row is None or row.product != product.id or row.backend not in product.backends:
            return unreachable
        backend = self.backends[row.backend]
        if self._require_live(backend, product) is not None:
            return unreachable
        hop = [
            "query",
            "pin-map",
            "--session",
            link.session,
            "--cross-seed",
            f"{link.kind}={link.target}",
            "--cross-hops",
            "0",
            "--max-rows",
            str(budget),
            *hop_flags,
        ]
        raw = self._forward(backend, hop, None)
        if raw is None:
            return unreachable
        got = _from_backend(raw)
        if got.exit_code != 0:
            return unreachable
        reply = cross_session.split_reply(got.stdout)
        if reply.seed_status != cross_session.OK:
            if reply.seed_status in (cross_session.DANGLING, cross_session.CUE_CONFLICT):
                return cross_session.Hop(reply.seed_status)
            return unreachable
        return cross_session.Hop(
            cross_session.OK, text=reply.body, rows=reply.rows or 0, links=reply.links
        )

    def _list(self, product: Product, argv: list[str], stdin: str | None) -> HandleResult:
        kept: list[str] = []
        others: list[str] = []
        stderr_parts: list[str] = []
        cap: str | None = None
        saw_ok = False
        gateway_err = False
        exit_code = 0
        for backend_id in product.backends:
            backend = self.backends[backend_id]
            check = self._require_live(backend, product)
            if check is not None:
                gateway_err = True
                stderr_parts.append(check.stderr)
                continue
            raw = self._forward(backend, argv, stdin)
            if raw is None:
                gateway_err = True
                stderr_parts.append(_gateway("backend_unreachable", backend.id, http=502).stderr)
                continue
            saw_ok = True
            if int(raw.get("exit_code", 1)) != 0 and exit_code == 0:
                exit_code = int(raw.get("exit_code", 1))
            stdout = raw.get("stdout") or ""
            stderr = raw.get("stderr") or ""
            if stderr:
                stderr_parts.append(stderr if stderr.endswith("\n") else stderr + "\n")
            owned = self._owned_sids(product.id, backend.id)
            piece, piece_cap = _filter_sessions(stdout, owned)
            kept.extend(piece)
            if piece_cap and cap is None:
                cap = piece_cap
            for line in stdout.splitlines():
                if line.startswith("@SESSION:"):
                    continue
                if _STAT_SESSIONS.match(line):
                    continue
                others.append(line)
        lines: list[str] = []
        if cap is not None or kept:
            lines.append(f"@STAT: sessions|{len(kept)}/{cap or 0}")
        lines.extend(kept)
        lines.extend(others)
        stdout_out = ("\n".join(lines) + "\n") if lines else ""
        if gateway_err:
            exit_code = 2
        if not saw_ok and gateway_err:
            return HandleResult(502, 2, stdout_out, "".join(stderr_parts))
        return HandleResult(200, exit_code, stdout_out, "".join(stderr_parts))

    def _select_new(
        self,
        product: Product,
        *,
        house: str | None,
        backend_pin: str | None,
    ) -> tuple[Backend | None, HandleResult | None]:
        named = self._named_backend(product, house=house, backend_pin=backend_pin)
        if isinstance(named, HandleResult):
            return None, named
        if named is not None:
            check = self._require_live(named, product)
            if check is not None:
                return None, check
            return named, None
        mismatch: HandleResult | None = None
        unreachable: HandleResult | None = None
        live: list[Backend] = []
        last = len(product.backends) - 1
        # Version probes stay serial: the last-candidate pause through a restart
        # depends on list order and on whether an earlier one is live
        # (MN-REQ-06.19). Only the load-report probes in ``_roomiest`` run in
        # parallel (MN-REQ-06.24).
        for i, backend_id in enumerate(product.backends):
            backend = self.backends[backend_id]
            # A down candidate with another behind it fails over at once; only the
            # last one, and only while none is live yet, pauses through a restart
            # (MN-REQ-06.19).
            pause = i == last and not live
            version = self._version(backend, retry_s=None if pause else 0.0)
            if version is None:
                unreachable = _gateway("backend_unreachable", backend.id, http=502)
                continue
            if version != product.pinned_version:
                mismatch = _gateway(
                    "backend_version_mismatch",
                    f"{backend.id}|got {version}|pin {product.pinned_version}",
                    http=409,
                )
                continue
            live.append(backend)
        if live:
            return self._roomiest(live), None
        if mismatch is not None:
            return None, mismatch
        return None, unreachable or _gateway("backend_unreachable", "none", http=502)

    def _roomiest(self, live: list[Backend]) -> Backend:
        """MN-REQ-06.24: rank by reported room.

        Room is the free session slots, scaled by the share of the backend's
        memory budget its rss leaves when a budget is set (#388). Reported room
        above zero first (most wins, ties keep list order), then unknown reports
        in list order, then reported zero room in list order (placing there
        evicts, MN-REQ-05.5, or goes over the memory budget). One live backend
        needs no probe.
        """
        if len(live) == 1:
            return live[0]
        room = self._headrooms(live)

        def rank(i: int) -> tuple[int, float, int]:
            r = room[i]
            if r is None:
                return (1, 0, i)
            if r > 0:
                return (0, -r, i)
            return (2, 0, i)

        best = min(range(len(live)), key=rank)
        self._take_slot(live[best])
        return live[best]

    def _take_slot(self, backend: Backend) -> None:
        """Spend one cached free slot so a burst inside the cache window spreads."""
        with self._lock:
            hit = self._load_cache.get(backend.id)
            if hit is not None and hit[1] is not None:
                self._load_cache[backend.id] = (hit[0], max(hit[1] - 1, 0), hit[2])

    def _headrooms(self, live: list[Backend]) -> list[float | None]:
        """Free slots per backend: cache first, then every miss probed in parallel.

        A cold cache costs about one ``load_probe_timeout_s``, not one per backend.
        """
        room: list[float | None] = [None] * len(live)
        misses: list[int] = []
        for i, backend in enumerate(live):
            fresh, cached = self._cached_headroom(backend)
            if fresh:
                room[i] = cached
            else:
                misses.append(i)
        if len(misses) == 1:
            room[misses[0]] = self._probe_headroom(live[misses[0]])
        elif misses:
            with ThreadPoolExecutor(
                max_workers=len(misses), thread_name_prefix="memnet-gateway-load"
            ) as pool:
                probed = pool.map(self._probe_headroom, [live[i] for i in misses])
                for i, value in zip(misses, probed, strict=True):
                    room[i] = value
        return room

    def _cached_headroom(self, backend: Backend) -> tuple[bool, float | None]:
        """``(fresh, room)``. A good report lives ``version_cache_s``; a failed one
        (room None) lives ``min(load_fail_cache_s, version_cache_s)``."""
        now = time.monotonic()
        with self._lock:
            hit = self._load_cache.get(backend.id)
        if hit is None:
            return False, None
        ttl = self.version_cache_s
        if hit[1] is None:
            ttl = min(self.load_fail_cache_s, self.version_cache_s)
        if ttl > 0 and (now - hit[0]) < ttl:
            return True, None if hit[1] is None else hit[1] * hit[2]
        return False, None

    def _probe_headroom(self, backend: Backend) -> float | None:
        """Ask ``session load-report`` with the short load-probe timeout; cache the answer.

        The room is the free session slots times the memory share left (#388).
        """
        now = time.monotonic()
        room: int | None = None
        share = 1.0
        try:
            raw = send_command(
                ["session", "load-report"],
                host=backend.host,
                port=backend.port,
                timeout=self.load_probe_timeout_s,
                retry_s=0.0,
            )
            if isinstance(raw, dict) and raw.get("exit_code") == 0:
                report = json.loads(raw.get("stdout") or "")
                value = report["headroom"]["sessions"]
                if isinstance(value, int) and not isinstance(value, bool):
                    room = value
                    share = _memory_share(backend, report.get("rss_bytes"))
        except (OSError, ValueError, KeyError, TypeError):
            room = None
        with self._lock:
            self._load_cache[backend.id] = (now, room, share)
        return None if room is None else room * share

    def _named_backend(
        self,
        product: Product,
        *,
        house: str | None,
        backend_pin: str | None,
    ) -> Backend | HandleResult | None:
        if backend_pin:
            if backend_pin not in product.backends or backend_pin not in self.backends:
                return _gateway("forbidden", "backend is not in this product", http=403)
            return self.backends[backend_pin]
        if house:
            target = product.houses.get(house)
            if not target or target not in product.backends:
                return _gateway("forbidden", "house is not in this product", http=403)
            return self.backends[target]
        return None

    def _require_live(self, backend: Backend, product: Product) -> HandleResult | None:
        version = self._version(backend)
        if version is None:
            return _gateway("backend_unreachable", backend.id, http=502)
        if version != product.pinned_version:
            return _gateway(
                "backend_version_mismatch",
                f"{backend.id}|got {version}|pin {product.pinned_version}",
                http=409,
            )
        return None

    def _version(self, backend: Backend, *, retry_s: float | None = None) -> str | None:
        now = time.monotonic()
        with self._lock:
            hit = self._ver_cache.get(backend.id)
            if (
                hit is not None
                and self.version_cache_s > 0
                and (now - hit[0]) < self.version_cache_s
            ):
                return hit[1]
        version: str | None = None
        # No probe gate: send_command pauses through a backend restart (MN-REQ-06.19).
        try:
            raw = send_command(
                ["version"],
                host=backend.host,
                port=backend.port,
                timeout=self.timeout_s,
                retry_s=retry_s,
            )
        except (OSError, json.JSONDecodeError):
            raw = None
        if isinstance(raw, dict):
            for line in (raw.get("stdout") or "").splitlines():
                if line.startswith("@VER: memnet|"):
                    version = line.split("|", 1)[1].strip()
                    break
        if version is not None:
            with self._lock:
                self._ver_cache[backend.id] = (now, version)
        return version

    def _forward(
        self, backend: Backend, argv: list[str], stdin: str | None
    ) -> dict[str, Any] | None:
        try:
            raw = send_command(
                list(argv),
                stdin=stdin,
                host=backend.host,
                port=backend.port,
                timeout=self.timeout_s,
            )
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(raw, dict):
            return None
        err = (raw.get("stderr") or "").strip()
        if err == _CLIENT_TIMEOUT and not (raw.get("stdout") or "").strip():
            return None
        return raw

    def product_id_for_authorization(self, authorization: str | None) -> str | None:
        """Product that owns this ``Authorization`` header's bearer, else None."""
        token = _bearer(authorization)
        principal = self._product_for_token(token) if token else None
        return principal[0].id if principal else None

    def _product_for_token(self, token: str) -> tuple[Product, Credential] | None:
        digest = hashlib.sha256(token.encode()).hexdigest()
        found: tuple[Product, Credential] | None = None
        for product in self.products.values():
            for cred in product.credentials:
                if cred.revoked:
                    continue
                if hmac.compare_digest(cred.sha256, digest):
                    if found is not None and found[0] is not product:
                        return None
                    found = product, cred
        return found

    def _remember(self, sid: str, product_id: str, backend_id: str) -> None:
        with self._lock:
            current = self.owners.get(sid)
            if current is not None and (
                current.product != product_id or current.backend != backend_id
            ):
                return
            self.owners[sid] = OwnerRow(product=product_id, backend=backend_id)
            self._save_owners_locked()

    def _remember_new(self, sid: str, product_id: str, backend_id: str) -> None:
        with self._lock:
            if sid in self.owners:
                return
            self.owners[sid] = OwnerRow(product=product_id, backend=backend_id)
            self._save_owners_locked()

    def _forget(self, sid: str) -> None:
        with self._lock:
            if sid in self.owners:
                del self.owners[sid]
                self._save_owners_locked()

    def _owned_sids(self, product_id: str, backend_id: str) -> set[str]:
        with self._lock:
            return {
                sid
                for sid, row in self.owners.items()
                if row.product == product_id and row.backend == backend_id
            }

    def _bump(
        self,
        product_id: str,
        *,
        requests: int = 0,
        refusals: int = 0,
        backend_errors: int = 0,
    ) -> None:
        with self._lock:
            row = self.counts.setdefault(product_id, Counts())
            row.requests += requests
            row.gateway_refusals += refusals
            row.backend_errors += backend_errors

    def _load_owners(self) -> None:
        if not os.path.exists(self.state_path):
            return
        try:
            raw = json.loads(Path(self.state_path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise GatewayConfigError(f"owner state: {exc}") from exc
        sessions = raw.get("sessions") if isinstance(raw, dict) else None
        if not isinstance(sessions, dict):
            raise GatewayConfigError("owner state sessions must be an object")
        owners: dict[str, OwnerRow] = {}
        for sid, row in sessions.items():
            if not isinstance(sid, str) or not isinstance(row, dict):
                raise GatewayConfigError("owner row must map a session id to an object")
            product = row.get("product")
            backend = row.get("backend")
            if product not in self.products or backend not in self.backends:
                raise GatewayConfigError("owner row names an unknown product or backend")
            if backend not in self.products[product].backends:
                raise GatewayConfigError("owner row backend is outside the product")
            owners[sid] = OwnerRow(product=str(product), backend=str(backend))
        self.owners = owners

    @property
    def records_path(self) -> str:
        return self.state_path + ".records.json"

    def _load_records(self) -> None:
        if not os.path.exists(self.records_path):
            return
        try:
            raw = json.loads(Path(self.records_path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise GatewayConfigError(f"record owner state: {exc}") from exc
        records = raw.get("records") if isinstance(raw, dict) else None
        if not isinstance(records, dict):
            raise GatewayConfigError("record owner state records must be an object")
        # A row of a product or backend no longer configured is kept: records
        # outlive config changes, and such a row matches no caller.
        out: dict[str, OwnerRow] = {}
        for record, row in records.items():
            if not isinstance(row, dict):
                raise GatewayConfigError("record owner row must be an object")
            out[record] = OwnerRow(product=str(row.get("product")), backend=str(row.get("backend")))
        self.records = out

    def _save_records_locked(self) -> None:
        parent = os.path.dirname(self.records_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        payload = {
            "records": {
                record: {"product": row.product, "backend": row.backend}
                for record, row in self.records.items()
            }
        }
        tmp = self.records_path + ".tmp"
        Path(tmp).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(tmp, self.records_path)

    def _save_owners_locked(self) -> None:
        parent = os.path.dirname(self.state_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        payload = {
            "sessions": {
                sid: {"product": row.product, "backend": row.backend}
                for sid, row in self.owners.items()
            }
        }
        tmp = self.state_path + ".tmp"
        Path(tmp).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(tmp, self.state_path)


def validate_gateway_bind(host: str) -> None:
    """Refuse a public bind unless MEMNET_GATEWAY_ALLOW_PUBLIC=1."""
    if is_loopback_bind_host(host) or _is_tailnet(host):
        return
    if _allow_public():
        sys.stderr.write(
            f"WARNING: memnet product gateway binding to public {host!r} "
            "(MEMNET_GATEWAY_ALLOW_PUBLIC=1).\n"
        )
        sys.stderr.flush()
        return
    raise GatewayBindError(
        f"refusing public gateway bind {host!r}: loopback or tailnet only "
        "(set MEMNET_GATEWAY_ALLOW_PUBLIC=1 to override)"
    )


def _log_gateway_call(product_id: str, payload: dict[str, Any], result: HandleResult) -> None:
    from memnet.request_log import op_of_argv, outcome_of
    from memnet_mcp.door_log import log_call

    args = payload.get("args")
    words = [w for w in args if isinstance(w, str)] if isinstance(args, list) else []
    outcome = outcome_of({"exit_code": result.exit_code, "stderr": result.stderr})
    log_call("gateway", op_of_argv(words), product_id, outcome)


def serve_from_env(*, host: str | None = None, port: int | None = None) -> None:
    path = os.environ.get("MEMNET_GATEWAY_CONFIG", "").strip()
    if not path:
        raise SystemExit(_unconfigured())
    try:
        gateway = ProductGateway.load(path, bind_host=host, bind_port=port)
    except (GatewayConfigError, GatewayBindError) as exc:
        sys.stderr.write(f"@ERR: gateway_bad_request|{exc}\n")
        raise SystemExit(2) from exc
    gateway.serve_forever()


def _unconfigured() -> int:
    sys.stderr.write("@ERR: gateway_unconfigured|set MEMNET_GATEWAY_CONFIG\n")
    return 2


def _allow_public() -> bool:
    raw = os.environ.get("MEMNET_GATEWAY_ALLOW_PUBLIC", "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _is_tailnet(host: str) -> bool:
    try:
        addr = ipaddress.ip_address(host.strip())
    except ValueError:
        return False
    if addr.version == 4:
        return addr in _CGNAT
    return addr in _TAILSCALE_V6


def _gateway(code: str, detail: str, *, http: int) -> HandleResult:
    return HandleResult(
        http_status=http,
        exit_code=2,
        stdout="",
        stderr=f"@ERR: gateway_{code}|{detail}\n",
    )


def _from_backend(raw: dict[str, Any]) -> HandleResult:
    return HandleResult(
        http_status=200,
        exit_code=int(raw.get("exit_code", 1)),
        stdout=raw.get("stdout") or "",
        stderr=raw.get("stderr") or "",
    )


def _bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, rest = authorization.strip().partition(" ")
    if scheme.lower() != "bearer":
        return None
    token = rest.strip()
    if not token or " " in token:
        return None
    return token


def _float_key(raw: dict[str, Any], key: str, default: float) -> float:
    """Optional numeric config key; absent or null takes ``default``."""
    value = raw.get(key)
    if value is None:
        return default
    if isinstance(value, bool):
        raise GatewayConfigError(f"{key} must be a number")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise GatewayConfigError(f"{key} must be a number") from exc


def _hex64(value: str, *, what: str) -> str:
    text = value.strip().lower()
    if len(text) != 64 or any(ch not in "0123456789abcdef" for ch in text):
        raise GatewayConfigError(f"{what} must be a sha256 hex digest")
    return text


def _memory_share(backend: Backend, rss: Any) -> float:
    """Share of the backend's memory budget its rss leaves, 0 to 1 (#388).

    1 with no budget, or when the serve did not report rss (counted by slots alone).
    """
    budget = backend.memory_budget_bytes
    if budget is None or not isinstance(rss, int) or isinstance(rss, bool) or rss < 0:
        return 1.0
    return max(0.0, 1.0 - rss / budget)


def _parse_backends(raw: Any) -> dict[str, Backend]:
    if not isinstance(raw, dict) or not raw:
        raise GatewayConfigError("backends must be a non-empty object")
    out: dict[str, Backend] = {}
    for key, row in raw.items():
        if not isinstance(key, str) or not isinstance(row, dict):
            raise GatewayConfigError("backend entry must be an object")
        host = str(row.get("host") or "").strip()
        if not host:
            raise GatewayConfigError(f"backend {key} needs host")
        try:
            port = int(row["port"])
        except (KeyError, TypeError, ValueError) as exc:
            raise GatewayConfigError(f"backend {key} needs port") from exc
        if port < 1 or port > 65535:
            raise GatewayConfigError(f"backend {key} port out of range")
        budget = row.get("memory_budget_bytes")
        if budget is not None and (
            not isinstance(budget, int) or isinstance(budget, bool) or budget < 1
        ):
            raise GatewayConfigError(
                f"backend {key} memory_budget_bytes must be a positive integer"
            )
        out[key] = Backend(id=key, host=host, port=port, memory_budget_bytes=budget)
    return out


def _parse_products(raw: Any, backends: dict[str, Backend]) -> dict[str, Product]:
    if not isinstance(raw, dict) or not raw:
        raise GatewayConfigError("products must be a non-empty object")
    out: dict[str, Product] = {}
    seen_hashes: dict[str, str] = {}
    for key, row in raw.items():
        if not isinstance(key, str) or not isinstance(row, dict):
            raise GatewayConfigError("product entry must be an object")
        allowed = row.get("backends")
        if not isinstance(allowed, list) or not allowed:
            raise GatewayConfigError(f"product {key} needs backends")
        if not all(isinstance(item, str) and item in backends for item in allowed):
            raise GatewayConfigError(f"product {key} names an unknown backend")
        houses_raw = row.get("houses") or {}
        if not isinstance(houses_raw, dict):
            raise GatewayConfigError(f"product {key} houses must be an object")
        houses: dict[str, str] = {}
        for house, backend_id in houses_raw.items():
            if not isinstance(house, str) or not isinstance(backend_id, str):
                raise GatewayConfigError(f"product {key} house must map to a backend id")
            if backend_id not in allowed:
                raise GatewayConfigError(f"product {key} house {house} is outside its backends")
            houses[house] = backend_id
        pin = str(row.get("pinned_version") or "").strip()
        if not pin:
            raise GatewayConfigError(f"product {key} needs pinned_version")
        creds_raw = row.get("credentials")
        if not isinstance(creds_raw, list) or not creds_raw:
            raise GatewayConfigError(f"product {key} needs credentials")
        creds: list[Credential] = []
        for cred in creds_raw:
            if not isinstance(cred, dict):
                raise GatewayConfigError(f"product {key} credential must be an object")
            cid = str(cred.get("id") or "").strip()
            if not cid:
                raise GatewayConfigError(f"product {key} credential needs id")
            digest = _hex64(str(cred.get("sha256") or ""), what=f"product {key} credential")
            revoked = bool(cred.get("revoked", False))
            if not revoked:
                other = seen_hashes.get(digest)
                if other is not None:
                    raise GatewayConfigError("credential hash is shared by two products")
                seen_hashes[digest] = key
            creds.append(Credential(id=cid, sha256=digest, revoked=revoked))
        accounts = row.get("accounts", False)
        if not isinstance(accounts, bool):
            raise GatewayConfigError(f"product {key} accounts must be true or false")
        out[key] = Product(
            id=key,
            backends=list(allowed),
            houses=houses,
            pinned_version=pin,
            credentials=creds,
            accounts=accounts,
        )
    return out


def _command_words(argv: list[str]) -> int:
    """How many leading words name a write command; 0 for any other command."""
    if argv[0] in ("mutate", "add"):
        return 1
    if len(argv) >= 2 and argv[0] == "session" and argv[1] in _WRITE_SESSION_CMDS:
        return 2
    if argv[:3] == ["housekeep", "prune", "dangling"]:
        return 3
    return 0


def _records_writer(version: str) -> bool:
    """False only for a pin that names a release older than ``_WRITER_SINCE``."""
    match = re.match(r"(\d+)\.(\d+)\.(\d+)", version)
    return match is None or tuple(int(part) for part in match.groups()) >= _WRITER_SINCE


def _with_principal(
    argv: list[str], product: Product, cred: Credential, account: str | None
) -> list[str]:
    """MN-REQ-21.3: the gateway, not the client, says who writes.

    A client's ``--writer`` and ``--key`` are dropped. The gateway's own flags go
    right after the command words, so no client flag can take one as its value.
    """
    words = _command_words(argv)
    if not words:
        return argv
    rest: list[str] = []
    i = words
    while i < len(argv):
        item = argv[i]
        if item in ("--writer", "--key"):
            # Its value goes with it; a following flag stays (ownership was checked on it).
            has_value = i + 1 < len(argv) and not argv[i + 1].startswith("--")
            i += 2 if has_value else 1
            continue
        if not item.startswith(("--writer=", "--key=")):
            rest.append(item)
        i += 1
    flags: list[str] = []
    if _records_writer(product.pinned_version):
        if account is None:
            flags = ["--writer", f"key:{product.id}/{cred.id}"]
        else:
            flags = ["--writer", f"account:{product.id}/{account}", "--key", cred.id]
    return [*argv[:words], *flags, *rest]


def _without_record_owner(argv: list[str]) -> list[str]:
    """A client's ``--record-owner`` is dropped: only the gateway names the owner."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        item = argv[i]
        if item == "--record-owner":
            has_value = i + 1 < len(argv) and not argv[i + 1].startswith("--")
            i += 2 if has_value else 1
            continue
        if not item.startswith("--record-owner="):
            out.append(item)
        i += 1
    return out


@dataclass(frozen=True)
class _ParsedCall:
    """The command path and parameter values the backend's own parser reads from argv."""

    path: tuple[str, ...]
    params: dict[str, Any]
    args: tuple[str, ...] = ()
    source_read: tuple[str, ...] = ()


def _parse_forwarded(argv: list[str], resolved: list[str] | None = None) -> _ParsedCall | None:
    """Parse argv as the backend serve does (same click command tree), or None.

    None means the backend parser rejects argv (usage error, unknown command,
    help or version exit), so the backend does not act on it either.
    Parsing stops before the command callback, so nothing runs here.
    """
    from memnet.in_process_engine import cli_command

    cmd = cli_command()
    args = list(argv)
    parent: Any = None
    path: list[str] = []
    from memnet.output import capture_request_stdio

    try:
        with capture_request_stdio():
            while hasattr(cmd, "list_commands"):
                ctx = cmd.make_context("memnet", args, parent=parent)
                if not ctx._protected_args:
                    return None
                rest = [*ctx._protected_args, *ctx.args]
                name, sub, args = cmd.resolve_command(ctx, rest)
                if sub is None or name is None:
                    return None
                path.append(name)
                if resolved is not None:
                    resolved.append(name)
                parent, cmd = ctx, sub
            leaf_args = tuple(args)
            ctx = cmd.make_context(path[-1] if path else "memnet", args, parent=parent)
    except Exception:  # noqa: BLE001 - any parser refusal means the backend refuses too
        return None
    except SystemExit:
        return None
    source_read: list[str] = []
    if path == ["query", "pin-map"]:
        source_read.extend(path)
        for param in cmd.get_params(ctx):
            source = ctx.get_parameter_source(param.name)
            if source is None or source.name != "COMMANDLINE" or param.name == "cross_hops":
                continue
            value = ctx.params.get(param.name)
            option = param.opts[0]
            values = value if getattr(param, "multiple", False) else [value]
            for item in values or ():
                if getattr(param, "is_flag", False):
                    if item:
                        source_read.append(option)
                else:
                    source_read.append(f"{option}={item}")
        source_read.extend(["--cross-hops", "0"])
    return _ParsedCall(tuple(path), dict(ctx.params), leaf_args, tuple(source_read))


def _session_of(
    payload: dict[str, Any], argv: list[str], parsed: _ParsedCall | None = None
) -> str | None:
    field_sid = payload.get("session")
    if field_sid is not None and not isinstance(field_sid, str):
        raise ValueError("session must be a string")
    from_field = field_sid.strip() if isinstance(field_sid, str) and field_sid.strip() else None
    from_args: str | None = None
    if parsed is None:
        parsed = _parse_forwarded(argv)
    if parsed is not None:
        # The value the backend uses: click takes the last of a repeated option,
        # accepts the --name=value form, and knows which tokens are option values.
        if parsed.path == ("session", "close"):
            value = parsed.params.get("session_id")
        elif parsed.path == ("session", "copy"):
            # The copy reads its source: ownership is checked on --from (MN-REQ-01.11).
            value = parsed.params.get("source")
        else:
            value = parsed.params.get("session")
        if isinstance(value, str) and value:
            from_args = value
        elif parsed.path == ("session", "copy") and not value:
            raise ValueError("copy needs one --from value")
    if from_field and from_args and from_field != from_args:
        raise ValueError("session field and args disagree")
    return from_field or from_args


def _kind(argv: list[str], parsed: _ParsedCall | None = None) -> str:
    if parsed is None:
        parsed = _parse_forwarded(argv)
    if parsed is not None:
        path = parsed.path
        if path == ("version",):
            return "probe"
        if path == ("session", "open"):
            return "place"
        if path == ("session", "list"):
            return "list"
        if path == ("session", "load"):
            if parsed.params.get("file") is not None and not parsed.params.get("session"):
                return "place"
        if path in (("session", "expire-status"), ("session", "load-report")):
            return "probe"
        return "owned"
    if argv[0] == "version":
        return "probe"
    if argv[0] == "session" and len(argv) >= 2:
        if argv[1] in _PLACE_CMDS:
            return "place"
        if argv[1] == "list":
            return "list"
        if argv[1] == "load" and "--file" in argv and "--session" not in argv:
            return "place"
        if argv[1] in ("expire-status", "load-report"):
            return "probe"
    return "owned"


_FOLLOW_NOT_REACHABLE = "@STAT: follow|not_reachable"
_FOLLOW_POINTER = "@FOLLOW: "


def _follow_pointer(result: HandleResult) -> tuple[str, str] | None:
    """(target_session, target) of a not_reachable follow reply, else None."""
    if result.exit_code != 0:
        return None
    lines = result.stdout.splitlines()
    if not any(line.startswith(_FOLLOW_NOT_REACHABLE) for line in lines):
        return None
    for line in lines:
        if line.startswith(_FOLLOW_POINTER):
            parts = line[len(_FOLLOW_POINTER) :].split("|")
            if len(parts) >= 2 and parts[0].strip() and parts[1].strip():
                return parts[0].strip(), parts[1].strip()
    return None


def _flag_values(argv: list[str], name: str) -> list[str]:
    """Values of ``name`` in argv, as ``--name v`` or ``--name=v``, in order."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        item = argv[i]
        if item == name and i + 1 < len(argv):
            out.append(argv[i + 1])
            i += 2
            continue
        if item.startswith(name + "="):
            out.append(item[len(name) + 1 :])
        i += 1
    return out


def _int_flag(argv: list[str], name: str, default: int) -> int:
    values = _flag_values(argv, name)
    try:
        return int(values[-1]) if values else default
    except ValueError:
        return default


def _cross_hops(argv: list[str], parsed: _ParsedCall | None = None) -> int | None:
    """The client's ``--cross-hops`` when the gateway walks it, else None.

    A missing, unparsable or out-of-range value is forwarded unchanged, so the
    serve answers it (no walk, or its own refusal). A ``--cross-seed`` read
    with hops is walked by the gateway too, so no serve follows on its own.
    """
    if parsed is not None:
        value = parsed.params.get("cross_hops")
        if not isinstance(value, int) or isinstance(value, bool):
            return None
        return value if 0 <= value <= cross_session.CROSS_HOPS_MAX else None
    values = _flag_values(argv, "--cross-hops")
    if not values:
        return None
    try:
        hops = int(values[-1])
    except ValueError:
        return None
    return hops if 0 <= hops <= cross_session.CROSS_HOPS_MAX else None


def _with_flag(argv: list[str], name: str, value: str) -> list[str]:
    """argv with every ``name`` value replaced by ``value``."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        item = argv[i]
        if item == name and i + 1 < len(argv):
            out.extend([name, value])
            i += 2
            continue
        if item.startswith(name + "="):
            out.append(f"{name}={value}")
        else:
            out.append(item)
        i += 1
    return out


def _hop_flags(argv: list[str], parsed: _ParsedCall | None = None) -> list[str]:
    """The walk flags a hop read repeats: depth, relations, dir and the caller."""
    out: list[str] = []
    if parsed is not None:
        params = parsed.params
        if params.get("depth") is not None:
            out.extend(["--depth", str(params["depth"])])
        for value in params.get("relation") or ():
            out.extend(["--relation", str(value)])
        if params.get("dir") is not None:
            out.extend(["--dir", str(params["dir"])])
        out.extend(_caller_flags(argv, parsed))
        return out
    for value in _flag_values(argv, "--depth")[-1:]:
        out.extend(["--depth", value])
    for value in _flag_values(argv, "--relation"):
        out.extend(["--relation", value])
    for value in _flag_values(argv, "--dir")[-1:]:
        out.extend(["--dir", value])
    out.extend(_caller_flags(argv))
    return out


def _caller_flags(argv: list[str], parsed: _ParsedCall | None = None) -> list[str]:
    """The client's ``--caller`` flag, repeated on the second hop (same ACL identity)."""
    if parsed is not None:
        caller = parsed.params.get("caller")
        return ["--caller", caller] if isinstance(caller, str) else []
    if "--caller" in argv:
        idx = argv.index("--caller")
        if idx + 1 < len(argv):
            return ["--caller", argv[idx + 1]]
    for item in argv:
        if item.startswith("--caller="):
            return [item]
    return []


def _sids(stdout: str, stderr: str) -> list[str]:
    found: list[str] = []
    for block in (stdout, stderr):
        for line in block.splitlines():
            if not line.startswith("@SESSION:"):
                continue
            sid = line.split(":", 1)[1].strip().split("|", 1)[0].strip()
            if sid and sid not in {"none", "closed"} and sid not in found:
                found.append(sid)
    return found


def _filter_sessions(stdout: str, owned: set[str]) -> tuple[list[str], str | None]:
    kept: list[str] = []
    cap: str | None = None
    for line in stdout.splitlines():
        match = _STAT_SESSIONS.match(line)
        if match:
            cap = match.group(2)
            continue
        if line.startswith("@SESSION:"):
            sid = line.split(":", 1)[1].strip().split("|", 1)[0].strip()
            if sid in owned:
                kept.append(line)
    return kept, cap


def _handler_factory(gateway: ProductGateway) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        # TCP_NODELAY: the headers and the body go out as two writes. With Nagle on, a
        # client that keeps its connection alive waits for its own delayed ACK (about
        # 40 ms) before the body arrives, on every call after the first.
        disable_nagle_algorithm = True

        def setup(self) -> None:
            super().setup()
            with gateway._conns_lock:
                gateway._conns.add(self.connection)

        def finish(self) -> None:
            with gateway._conns_lock:
                gateway._conns.discard(self.connection)
            super().finish()

        def do_POST(self) -> None:  # noqa: N802
            self._respond()

        def do_GET(self) -> None:  # noqa: N802
            self._respond()

        def _respond(self) -> None:
            length = int(self.headers.get("Content-Length") or "0")
            if length > gateway.body_max_bytes:
                result = _gateway(
                    "body_too_large",
                    f"{length} bytes exceeds {gateway.body_max_bytes}",
                    http=413,
                )
            else:
                data = self.rfile.read(length) if length else b""
                result = gateway.handle(
                    method=self.command,
                    path=self.path,
                    authorization=self.headers.get("Authorization"),
                    body=data,
                )
            encoded = json.dumps(result.envelope(), ensure_ascii=False).encode("utf-8")
            self.send_response(result.http_status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, fmt: str, *args: Any) -> None:
            return

    return Handler
