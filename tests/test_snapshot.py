"""Optional session save/load snapshots."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from memnet.cli import app
from memnet.exceptions import MemNetError
from memnet.registry import contains
from memnet.session import get_session, open_session, purge_expired, set_now_override
from memnet.snapshot import load_snapshot, snapshot_text, write_snapshot

runner = CliRunner()


def test_snapshot_roundtrip(memnet_temp, schema_file, workflow_file, tmp_path: Path):
    r1 = runner.invoke(app, ["session", "open", "--map-file", str(schema_file)])
    sid = r1.stdout.strip().split("|")[0].replace("@SESSION: ", "")
    runner.invoke(app, ["add", "--file", str(workflow_file), "--session", sid])

    snap_path = tmp_path / "game.snap"
    ss = get_session(sid)
    rows = write_snapshot(ss, snap_path)
    assert rows > 0
    assert "@SNAP:" in snap_path.read_text(encoding="utf-8")
    assert "@PLR:" in snap_path.read_text(encoding="utf-8")

    loaded = load_snapshot(snap_path)
    assert loaded.session_id != sid
    assert loaded.store.get("PLR01") is not None
    assert loaded.store.row_count_non_law() == rows


def test_cli_session_save_load(memnet_temp, schema_file, workflow_file, tmp_path: Path):
    r1 = runner.invoke(app, ["session", "open", "--map-file", str(schema_file)])
    sid = r1.stdout.strip().split("|")[0].replace("@SESSION: ", "")
    runner.invoke(app, ["add", "--file", str(workflow_file), "--session", sid])

    snap_path = tmp_path / "roundtrip.snap"
    save = runner.invoke(app, ["session", "save", "--file", str(snap_path), "--session", sid])
    assert save.exit_code == 0
    assert "@STAT: saved|" in save.stdout

    runner.invoke(app, ["session", "close", sid])
    assert not contains(sid)

    load = runner.invoke(app, ["session", "load", "--file", str(snap_path)])
    assert load.exit_code == 0
    new_sid = load.stdout.strip().split("|")[0].replace("@SESSION: ", "")
    assert new_sid.startswith("mn_")
    warm = runner.invoke(app, ["query", "pin-map", "--anchor", "PLR01", "--session", new_sid])
    assert warm.exit_code == 0
    assert "identity:" in warm.stdout
    assert "@PLR:" not in warm.stdout
    assert "(:PLR" in warm.stdout
    assert "id: 'PLR01'" not in warm.stdout


def test_snapshot_text_matches_file(memnet_temp, schema_file):
    ss = open_session(map_file=str(schema_file))
    text = snapshot_text(ss)
    assert text.startswith("# memnet-snapshot-v1\n")


def _instant(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def test_snapshot_preserves_modified_at(memnet_temp, schema_file, workflow_file, tmp_path: Path):
    r1 = runner.invoke(app, ["session", "open", "--map-file", str(schema_file)])
    sid = r1.stdout.strip().split("|")[0].replace("@SESSION: ", "")
    runner.invoke(app, ["add", "--file", str(workflow_file), "--session", sid])
    ss = get_session(sid)
    assert ss.meta.modified_at is not None

    snap_path = tmp_path / "mod.snap"
    write_snapshot(ss, snap_path)
    assert f"|{ss.meta.modified_at}" in snap_path.read_text(encoding="utf-8")

    # A load is a touch (MN-REQ-05.5): modified_at is the load time, never earlier.
    loaded = load_snapshot(snap_path)
    assert _instant(loaded.meta.modified_at) >= _instant(ss.meta.modified_at)
    # Only the upgrade restore keeps the snapshot's own clocks.
    kept = load_snapshot(snap_path, preserve_clocks=True)
    assert kept.meta.modified_at == ss.meta.modified_at


_MISSION_MAP = [
    "SCHEMA PRT ; fields=id name qname path sysml_kind recycle",
    "SCHEMA MOD ; fields=id path summary status recycle",
    "SCHEMA SYM ; fields=id name kind path line signature status recycle",
    "SCHEMA TSK ; fields=id goal anchor status recycle",
]


def _mission_graph(ss) -> None:
    from memnet.mutate_gate import MutateGate

    MutateGate(ss).apply(
        [
            "CREATE (:TSK {goal: 'TSK_model_vfdl2', status: 'open'})",
            "CREATE (:PRT {name: 'Valve', qname: 'Pkg::Valve', path: 'models/deploy-vfdl2.sysml'})",
            "CREATE (:SYM {name: 'edgePc', kind: 'port', path: 'models/deploy-vfdl2.sysml'})",
            "CREATE (:MOD {path: 'models/deploy-vfdl2.sysml', "
            "summary: 'interior', status: 'active'})",
            "MATCH (a:SYM {name: 'edgePc'}), (b:MOD {path: 'models/deploy-vfdl2.sysml'})",
            "CREATE (a)-[:inFile]->(b)",
            "MATCH (a:PRT {name: 'Valve'}), (b:SYM {name: 'edgePc'})",
            "CREATE (a)-[:declaredIn]->(b)",
        ],
        mode="add",
        allow_new_relation=True,
    )


def test_mission_empty_nick_infile_save_load(memnet_temp, tmp_path: Path):
    """CREATE without nickname + camelCase :inFile round-trips session_save/load."""
    del memnet_temp
    ss = open_session(map_lines=_MISSION_MAP)
    _mission_graph(ss)
    text = snapshot_text(ss)
    rec_lines = [
        ln for ln in text.splitlines() if ln.startswith("@") and not ln.startswith("@SNAP:")
    ]
    rec_lines = [
        ln for ln in rec_lines if ln.startswith(("@TSK:", "@PRT:", "@SYM:", "@MOD:", "@EDG:"))
    ]
    assert rec_lines
    for line in rec_lines:
        nick = line.split(":", 1)[1].strip().split("|", 1)[0]
        assert nick, line
        from memnet.tag_map import validate_id

        validate_id(nick)
        assert not nick.startswith("TSK_model_"), line
    assert "inFile" in text
    assert "declaredIn" in text
    assert "@REL: inFile" in text

    snap_path = tmp_path / "mission.snap"
    write_snapshot(ss, snap_path)
    loaded = load_snapshot(snap_path)
    tsks = [
        r for r in loaded.store.list_records("TSK") if r.fields.get("goal") == "TSK_model_vfdl2"
    ]
    assert len(tsks) == 1
    assert tsks[0].id
    rels = {r.fields.get("relation") for r in loaded.store.list_records("EDG")}
    assert "inFile" in rels
    assert "declaredIn" in rels
    from memnet.pin_map_composer import PinMapComposer

    look = PinMapComposer(loaded).compose(
        anchor=None, kind="SYM", locators=[("name", "edgePc")], depth=1
    )[1]
    assert "edgePc" in look
    assert ":inFile" in look or "inFile" in look
    assert tsks[0].hid not in look
    assert "id: '" not in look

    save = runner.invoke(
        app,
        ["session", "save", "--file", str(snap_path), "--session", ss.session_id],
    )
    assert save.exit_code == 0, save.stderr
    load = runner.invoke(app, ["session", "load", "--file", str(snap_path)])
    assert load.exit_code == 0, load.stderr
    assert "@ERR:" not in load.stdout
    assert "invalid_id" not in load.stderr
    assert "invalid_relation" not in load.stderr


def test_session_save_qname_not_in_schema_persists(memnet_temp, tmp_path: Path):
    """Undeclared RAM extras persist by widening snapshot SCHEMA (MN-REQ-01.9)."""
    del memnet_temp
    from memnet.snapshot import snapshot_locator_schema_warnings

    narrow = [
        "SCHEMA PRT ; fields=id name path sysml_kind recycle",
        "SCHEMA TSK ; fields=id goal anchor status recycle",
    ]
    ss = open_session(map_lines=narrow)
    from memnet.mutate_gate import MutateGate

    MutateGate(ss).apply(
        ["CREATE (:PRT {name: 'Valve', qname: 'Pkg::Valve', path: 'models/x.sysml'})"],
        mode="add",
    )
    prt = ss.store.list_records("PRT")[0]
    assert prt.fields.get("qname") == "Pkg::Valve"
    assert snapshot_locator_schema_warnings(ss) == []

    snap_path = tmp_path / "narrow.snap"
    save = runner.invoke(
        app,
        ["session", "save", "--file", str(snap_path), "--session", ss.session_id],
    )
    assert save.exit_code == 0, save.stderr
    mixed = save.stderr + save.stdout
    assert "snapshot_schema_drop" not in mixed
    text = snap_path.read_text(encoding="utf-8")
    assert "Pkg::Valve" in text
    assert "qname" in text
    loaded = load_snapshot(snap_path)
    got = next(r for r in loaded.store.list_records("PRT") if r.fields.get("name") == "Valve")
    assert got.fields.get("qname") == "Pkg::Valve"

    wide = open_session(map_lines=_MISSION_MAP)
    _mission_graph(wide)
    assert snapshot_locator_schema_warnings(wide) == []


def test_parse_line_mints_empty_id_and_accepts_infile(memnet_temp):
    del memnet_temp
    from memnet.tag_map import leftover_wire_nick, parse_line, validate_id

    ss = open_session(map_lines=_MISSION_MAP)
    used: set[str] = set()
    tsk = parse_line(
        "@TSK: |TSK_model_vfdl2||open|persistent",
        ss.tag_map,
        used_nicks=used,
    )
    assert tsk.id
    validate_id(tsk.id)
    assert tsk.id.startswith("sn_")
    assert tsk.fields["goal"] == "TSK_model_vfdl2"
    mod = parse_line(
        "@MOD: |models/deploy-vfdl2.sysml|interior|active|persistent",
        ss.tag_map,
        used_nicks=used,
    )
    edg = parse_line(
        f"@EDG: |{tsk.id}|inFile|{mod.id}|||persistent",
        ss.tag_map,
        used_nicks=used,
    )
    assert edg.fields["relation"] == "inFile"
    a = leftover_wire_nick("_el9", kind="TSK", used=set())
    b = leftover_wire_nick("_el9", kind="TSK", used=set())
    assert a == b
    validate_id(a)


def test_cli_session_save_expired_when_save_off(
    memnet_temp, schema_file, workflow_file, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "0")
    ss = open_session(map_file=str(schema_file), ttl_minutes=1)
    sid = ss.session_id
    runner.invoke(app, ["add", "--file", str(workflow_file), "--session", sid])
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    snap_path = tmp_path / "expired.snap"
    save = runner.invoke(app, ["session", "save", "--file", str(snap_path), "--session", sid])
    assert save.exit_code == 2
    assert "session_expired" in save.stderr
    assert not snap_path.is_file()
    assert not contains(sid)
    set_now_override(None)


def test_cli_session_save_after_ttl_expiry(
    memnet_temp, schema_file, workflow_file, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    ss = open_session(map_file=str(schema_file), ttl_minutes=1)
    sid = ss.session_id
    runner.invoke(app, ["add", "--file", str(workflow_file), "--session", sid])
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    snap_path = tmp_path / "expired.snap"
    save = runner.invoke(app, ["session", "save", "--file", str(snap_path), "--session", sid])
    assert save.exit_code == 0, save.output
    assert "@STAT: saved|" in save.stdout
    assert "session_expired_saved" in save.stderr
    assert snap_path.is_file()
    assert not contains(sid)
    loaded = load_snapshot(snap_path)
    assert loaded.store.get("PLR01") is not None
    with pytest.raises(MemNetError) as exc:
        get_session(sid)
    assert exc.value.code == "session_not_found"
    set_now_override(None)


def test_purge_expired_writes_dir_snapshot(
    memnet_temp, schema_file, workflow_file, tmp_path: Path, monkeypatch
):
    expire_dir = tmp_path / "expire"
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(expire_dir))
    ss = open_session(map_file=str(schema_file), ttl_minutes=1)
    sid = ss.session_id
    runner.invoke(app, ["add", "--file", str(workflow_file), "--session", sid])
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    purge_expired()
    snap = expire_dir / f"{sid}.snap"
    assert snap.is_file()
    assert not contains(sid)
    loaded = load_snapshot(snap)
    assert loaded.store.get("PLR01") is not None
    set_now_override(None)


def test_purge_expired_skips_snapshot_when_save_on_expire_off(
    memnet_temp, schema_file, tmp_path: Path, monkeypatch
):
    expire_dir = tmp_path / "expire"
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "0")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(expire_dir))
    ss = open_session(map_file=str(schema_file), ttl_minutes=1)
    sid = ss.session_id
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    purge_expired()
    assert not (expire_dir / f"{sid}.snap").is_file()
    assert not contains(sid)
    set_now_override(None)


def _assert_err_sid_free(*parts: str) -> None:
    blob = "\n".join(parts)
    assert "mn_" not in blob


def test_expire_get_session_snap_missing_when_save_off(memnet_temp, schema_file, monkeypatch):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "0")
    ss = open_session(map_file=str(schema_file), ttl_minutes=1)
    sid = ss.session_id
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    with pytest.raises(MemNetError) as exc:
        get_session(sid)
    assert exc.value.code == "session_expired"
    assert exc.value.message == "snap_missing"
    _assert_err_sid_free(exc.value.code, exc.value.message)
    set_now_override(None)


def test_load_by_sid_keep_id_after_expire_save(
    memnet_temp, schema_file, workflow_file, tmp_path: Path, monkeypatch
):
    expire_dir = tmp_path / "expire"
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(expire_dir))
    ss = open_session(map_file=str(schema_file), ttl_minutes=1)
    sid = ss.session_id
    runner.invoke(app, ["add", "--file", str(workflow_file), "--session", sid])
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    purge_expired()
    assert (expire_dir / f"{sid}.snap").is_file()
    assert not contains(sid)
    with pytest.raises(MemNetError) as exc:
        get_session(sid)
    assert exc.value.code == "session_expired"
    assert exc.value.message == "snap_available"
    _assert_err_sid_free(exc.value.code, exc.value.message)
    load = runner.invoke(app, ["session", "load", "--session", sid])
    assert load.exit_code == 0, load.output
    loaded_sid = load.stdout.strip().split("|")[0].replace("@SESSION: ", "")
    assert loaded_sid == sid
    restored = get_session(sid)
    assert restored.store.get("PLR01") is not None
    set_now_override(None)


def test_load_by_sid_save_on_expire_off_snap_missing(
    memnet_temp, schema_file, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "0")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(tmp_path / "expire"))
    ss = open_session(map_file=str(schema_file), ttl_minutes=1)
    sid = ss.session_id
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    load = runner.invoke(app, ["session", "load", "--session", sid])
    assert load.exit_code == 2
    assert "session_expired" in load.stderr
    assert "snap_missing" in load.stderr
    _assert_err_sid_free(load.stderr, load.stdout)
    set_now_override(None)


def test_load_by_sid_missing_file_snapshot_not_found(memnet_temp, tmp_path: Path, monkeypatch):
    expire_dir = tmp_path / "expire"
    expire_dir.mkdir()
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(expire_dir))
    load = runner.invoke(app, ["session", "load", "--session", "mn_abcd1234"])
    assert load.exit_code == 2
    assert "snapshot_not_found" in load.stderr
    assert "expire_snap" in load.stderr
    _assert_err_sid_free(load.stderr, load.stdout)


def test_session_expire_status_booleans(memnet_temp, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "0")
    monkeypatch.delenv("MEMNET_EXPIRE_SNAPSHOT_DIR", raising=False)
    off = runner.invoke(app, ["session", "expire-status"])
    assert off.exit_code == 0, off.output
    assert "@STAT: save_on_expire|0|" in off.stdout
    assert "@STAT: expire_snapshot_dir_set|0|" in off.stdout
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_SNAPSHOT_DIR", str(tmp_path / "expire"))
    on = runner.invoke(app, ["session", "expire-status"])
    assert on.exit_code == 0, on.output
    assert "@STAT: save_on_expire|1|" in on.stdout
    assert "@STAT: expire_snapshot_dir_set|1|" in on.stdout
    assert "@STAT: expire_snapshot_failed|0|" in on.stdout
    _assert_err_sid_free(on.stdout, on.stderr)
