"""One stderr line per call on the MCP and gateway doors: door, op or tool name, caller class.

Only a closed vocabulary reaches the line: a door name, a command word or MCP tool name, a
caller class and an outcome code. Never arguments, payloads, bearers or session ids.
"""

from __future__ import annotations

import contextvars
import re
import sys
import threading

_SAFE = re.compile(r"^[A-Za-z0-9_.:-]{1,48}( [A-Za-z0-9_.:-]{1,48})?$")
_lock = threading.Lock()

caller_class: contextvars.ContextVar[str] = contextvars.ContextVar(
    "memnet_door_caller", default="open"
)


def _safe(value: str | None) -> str:
    if value and _SAFE.match(value):
        return value
    return "-"


def log_call(
    door: str,
    name: str | None,
    caller: str | None,
    outcome: str | None = None,
) -> None:
    """``MEMNET_CALL door=gateway op=query pin-map caller=<class> outcome=ok``."""
    label = "tool" if door.startswith("mcp") else "op"
    line = f"MEMNET_CALL door={_safe(door)} {label}={_safe(name)} caller={_safe(caller)}"
    if outcome is not None:
        line += f" outcome={_safe(outcome)}"
    with _lock:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
