"""MN-REQ-01.11 session copy: the SysML SSOT and the code stay aligned."""

from __future__ import annotations

import re
from pathlib import Path

from memnet.cli import session_app
from memnet.serve_retry import _READ_VERBS

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models" / "models"
REQUIREMENTS = MODELS / "requirements.sysml"
VERIFY = MODELS / "verify.sysml"
DEPLOY = MODELS / "deploy.sysml"
IMPLEMENTATION = MODELS / "implementation.sysml"
RUNTIME = ROOT / "tests" / "test_session_copy.py"
SATISFY = "satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_11_SessionCopy;"


def _block(text: str, head: str) -> str:
    return text.split(head, 1)[1].split("\n  part def ", 1)[0].split("\n  verification def ", 1)[0]


def test_requirement_def_index_usage_and_derivation():
    req = REQUIREMENTS.read_text(encoding="utf-8")
    assert "requirement def MN_REQ_01_11_SessionCopy" in req
    assert 'attribute requirementId : String = "MN-REQ-01.11"' in req
    assert "    MN-REQ-01.11       Session copy --from" in req
    assert "requirement sessionCopyReq" in req
    assert "end #derive ::> sessionCopyReq;" in req
    assert "MN-VER-01-S06" in req


def test_deploy_command_flags_cite_runtime_tests_that_exist():
    block = _block(DEPLOY.read_text(encoding="utf-8"), "part def CmdSessionCopy {")
    assert SATISFY in block
    src = RUNTIME.read_text(encoding="utf-8")
    cited = re.findall(r"attribute \w+ : Boolean = \w+;\s+// (test_\w+)", block)
    assert len(cited) >= 10
    for name in cited:
        assert f"def {name}(" in src, name
    assert re.search(r'attribute sourcePermission : String = "pin_map";', block)
    assert re.search(r'attribute serveRetryClass : String = "write";', block)
    assert DEPLOY.read_text(encoding="utf-8").count("part sessionCopy : CmdSessionCopy;") == 2


def test_verify_case_names_real_tests_and_flags():
    ver = VERIFY.read_text(encoding="utf-8")
    block = _block(ver, "verification def MN_VER_01_S06_SessionCopy {")
    assert 'attribute verificationId : String = "MN-VER-01-S06"' in block
    assert "verify sessionCopyReq;" in block
    assert "verification sessionCopyVerify" in ver
    src = RUNTIME.read_text(encoding="utf-8")
    names = re.findall(r"::(test_\w+)", block)
    assert set(names) == set(re.findall(r"^def (test_\w+)\(", src, re.M))
    deploy = _block(DEPLOY.read_text(encoding="utf-8"), "part def CmdSessionCopy {")
    for flag in re.findall(r"sessionCopy\.(\w+) ==", block):
        assert f"attribute {flag} " in deploy, flag


def test_implementation_allocates_the_requirement():
    impl = IMPLEMENTATION.read_text(encoding="utf-8")
    mod = impl.split("part def SessionLifecycleMod", 1)[1].split("part def ", 1)[0]
    assert SATISFY in mod


def test_code_surfaces_match_the_model():
    assert "copy" in {c.name for c in session_app.registered_commands}
    assert ("session", "copy") not in _READ_VERBS
