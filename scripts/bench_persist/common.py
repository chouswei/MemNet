"""Sandbox `memnet serve` helper for the persist benchmark (see bench.py for how to run).

Configured by environment only, no fixed paths:
  BENCH_ROOT   work dir (default <system tmp>/memnet-bench-persist): sandbox/, data/, runs/
  BENCH_DATA   corpora dir (default $BENCH_ROOT/data): S.json, L.json, S.snap, L.snap
  BENCH_RUNS   raw run output (default $BENCH_ROOT/runs)
  BENCH_PY     interpreter that has memnet installed (default: this interpreter)
  BENCH_PORTS  loopback port range, LO-HI (default 28900-28999)

Every serve binds 127.0.0.1 inside $BENCH_ROOT/sandbox/<run>/ and drops every inherited
MEMNET_* variable except what the run sets. Session ids never leave this process: callers get
labels, and redact() scrubs ids from any text before it is written.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(os.environ.get("BENCH_ROOT") or Path(tempfile.gettempdir()) / "memnet-bench-persist")
DATA = Path(os.environ.get("BENCH_DATA") or ROOT / "data")
RUNS = Path(os.environ.get("BENCH_RUNS") or ROOT / "runs")
PY = os.environ.get("BENCH_PY") or sys.executable
PORT_LO, PORT_HI = (int(p) for p in os.environ.get("BENCH_PORTS", "28900-28999").split("-"))
SID_RE = re.compile(r"mn_[0-9a-zA-Z]+")


def redact(text: str) -> str:
    return SID_RE.sub("mn_REDACTED", text)


def free_port() -> int:
    for port in range(PORT_LO, PORT_HI + 1):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"no free port in {PORT_LO}-{PORT_HI}")


def sandbox(name: str) -> Path:
    root = ROOT / "sandbox" / name
    if root.exists():
        shutil.rmtree(root)
    for sub in ("home", "run", "snap", "state"):
        (root / sub).mkdir(parents=True)
    return root


def env_for(root: Path, port: int | None, extra: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
    env.update(
        HOME=str(root / "home"),
        XDG_RUNTIME_DIR=str(root / "run"),
        MEMNET_SNAPSHOT_DIR=str(root / "snap"),
        MEMNET_STATE_DIR=str(root / "state"),
        MEMNET_IPC_SOCKET=str(root / "run" / "ipc.sock"),
        MEMNET_SERVE_HOST="127.0.0.1",
    )
    if port is not None:
        env["MEMNET_SERVE_PORT"] = str(port)
    env.update(extra)
    return env


def send(port: int, args: list[str], stdin: str | None = None, timeout: float = 600.0) -> dict:
    from memnet.serve import send_command

    return send_command(args, stdin=stdin, host="127.0.0.1", port=port, timeout=timeout, retry_s=0)


def sid_of(out: dict) -> str:
    m = re.search(r"@SESSION: (\S+?)\|", out.get("stdout", ""))
    if not m:
        raise RuntimeError("no @SESSION in reply: " + redact(json.dumps(out)[:400]))
    return m.group(1)


def parse_status(stdout: str) -> dict:
    res = {}
    for line in stdout.splitlines():
        if line.startswith("@STAT: persist"):
            parts = line.removeprefix("@STAT: ").split("|")
            res[parts[0]] = dict(zip(parts[1::2], parts[2::2], strict=False))
    return res


def manifests(live: Path) -> dict[str, dict]:
    """sid dir name -> MANIFEST.json (unreadable ones skipped)."""
    out = {}
    if live.is_dir():
        for d in live.iterdir():
            try:
                out[d.name] = json.loads((d / "MANIFEST.json").read_text())
            except (OSError, ValueError):
                continue
    return out


class Serve:
    def __init__(self, name: str, *, taskset: str | None, extra: dict) -> None:
        self.name = name
        self.root = sandbox(name)
        self.port = free_port()
        self.env = env_for(self.root, self.port, extra)
        cmd = [PY, "-m", "memnet", "serve"]
        if taskset:
            cmd = ["taskset", "-c", taskset, *cmd]
        self.log = open(self.root / "serve.log", "w")  # noqa: SIM115 - closed in stop()
        self.proc = subprocess.Popen(cmd, env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"serve exited {self.proc.returncode}")
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.2).close()
                return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError("serve did not start")

    @property
    def pid(self) -> int:
        return self.proc.pid  # taskset execs, so this is the python serve pid

    def cmd(self, args, stdin=None, timeout=600.0) -> dict:
        return send(self.port, args, stdin, timeout)

    def status(self) -> dict:
        return parse_status(self.cmd(["session", "expire-status"])["stdout"])

    def live_dir(self) -> Path:
        return self.root / "state" / "live"

    def proc_status(self) -> dict:
        out = {}
        try:
            for line in Path(f"/proc/{self.pid}/status").read_text().splitlines():
                k, _, v = line.partition(":")
                if k in ("VmRSS", "VmHWM", "Threads"):
                    out[k] = int(v.split()[0])
        except OSError:
            pass
        return out

    def cpu_ticks(self) -> tuple[int, int]:
        try:
            f = Path(f"/proc/{self.pid}/stat").read_text().rsplit(")", 1)[1].split()
            return int(f[11]), int(f[12])  # utime, stime
        except OSError:
            return (0, 0)

    def stop(self, timeout: float = 300) -> int:
        """SIGTERM (full: drain + flush_all, then exit). Kill only if it hangs."""
        if self.proc.poll() is not None:
            return self.proc.returncode
        self.proc.terminate()
        try:
            rc = self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            rc = self.proc.wait()
        self.log.close()
        return rc
