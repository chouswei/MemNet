"""sysml-models/ must be the desk memnet export, byte for byte (offline, stdlib only).

Stamp format (sysml-models/.desk-rev, plain text):
    desk memnet
    rev <40-hex desk rev>
    sha256 <64-hex> models/<file>.sysml     (one line per exported file, sorted)

Fails when a stamped file differs or is missing, when any file under
sysml-models/ is neither stamped nor .desk-rev (hand-added file, proposals/),
or when the stamp lacks the desk or rev line.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models"
STAMP = MODELS / ".desk-rev"


def _parse(text: str):
    lines = [ln for ln in text.splitlines() if ln.strip()]
    desk = bool(lines) and lines[0].strip() == "desk memnet"
    rev = None
    files: dict[str, str] = {}
    for ln in lines[1:]:
        m = re.fullmatch(r"rev ([0-9a-f]{40})", ln.strip())
        if m:
            rev = m.group(1)
            continue
        m = re.fullmatch(r"sha256 ([0-9a-f]{64}) (\S+)", ln.strip())
        if m:
            files[m.group(2)] = m.group(1)
    return desk, rev, files


def test_stamp_names_desk_and_rev() -> None:
    desk, rev, files = _parse(STAMP.read_text(encoding="utf-8"))
    assert desk, "stamp must start with 'desk memnet'"
    assert rev, "stamp must carry 'rev <40-hex>'"
    assert files, "stamp lists no exported files"
    assert list(files) == sorted(files), "stamp lines must be sorted"


def test_stamped_files_present_and_identical() -> None:
    _, _, files = _parse(STAMP.read_text(encoding="utf-8"))
    for rel, want in files.items():
        p = MODELS / rel
        assert p.is_file(), f"stamped file missing: {rel}"
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        assert got == want, f"{rel} differs from desk export (hand edit?)"


def test_no_unstamped_files_under_sysml_models() -> None:
    _, _, files = _parse(STAMP.read_text(encoding="utf-8"))
    allowed = set(files) | {".desk-rev"}
    present = {
        p.relative_to(MODELS).as_posix() for p in MODELS.rglob("*") if p.is_file()
    }
    extra = sorted(present - allowed)
    assert not extra, f"files not in the desk export: {extra}"
