"""Unit tests for the 1-Click Snapshot & Undo System."""

from __future__ import annotations

from pathlib import Path

from whyslow.snapshots import (
    create_snapshot,
    list_snapshots,
    load_snapshot,
    restore_snapshot,
)


def test_create_list_and_restore_registry_snapshot(tmp_path: Path) -> None:
    snap_dir = tmp_path / "snapshots"
    snap = create_snapshot(
        action_type="startup_disable_registry",
        target_name="Spotify",
        description="Disabled Spotify startup",
        payload={
            "hive": "HKCU",
            "subkey": r"Software\Microsoft\Windows\CurrentVersion\Run",
            "value_name": "Spotify",
            "value_data": r'"C:\Spotify\Spotify.exe"',
            "value_type": 1,
        },
        snapshots_dir=snap_dir,
    )

    listed = list_snapshots(snapshots_dir=snap_dir)
    assert len(listed) == 1
    assert listed[0].id == snap.id
    assert listed[0].restored is False

    # Prefix lookup should resolve unambiguously
    loaded = load_snapshot(snap.id[:12], snapshots_dir=snap_dir)
    assert loaded is not None
    assert loaded.target_name == "Spotify"

    written: list[tuple[str, str, str, str, int]] = []

    def fake_writer(hive: str, subkey: str, name: str, data: str, vtype: int) -> None:
        written.append((hive, subkey, name, data, vtype))

    res = restore_snapshot(latest=True, snapshots_dir=snap_dir, registry_writer=fake_writer)
    assert res.success is True
    assert len(written) == 1
    assert written[0][2] == "Spotify"

    # Snapshot should now be marked restored
    pending = list_snapshots(snapshots_dir=snap_dir, include_restored=False)
    assert pending == []
    all_snaps = list_snapshots(snapshots_dir=snap_dir, include_restored=True)
    assert all_snaps[0].restored is True
    assert all_snaps[0].restored_at is not None


def test_restore_folder_snapshot_restores_file(tmp_path: Path) -> None:
    snap_dir = tmp_path / "snapshots"
    backup_file = snap_dir / "files" / "app.lnk"
    backup_file.parent.mkdir(parents=True)
    backup_file.write_bytes(b"shortcut-content")

    orig_path = tmp_path / "Startup" / "app.lnk"
    snap = create_snapshot(
        action_type="startup_disable_folder",
        target_name="app.lnk",
        description="Disabled app.lnk",
        payload={
            "original_path": str(orig_path),
            "backup_path": str(backup_file),
        },
        snapshots_dir=snap_dir,
    )

    res = restore_snapshot(snap.id, snapshots_dir=snap_dir)
    assert res.success is True
    assert orig_path.is_file()
    assert orig_path.read_bytes() == b"shortcut-content"


def test_restore_missing_or_empty_snapshots(tmp_path: Path) -> None:
    snap_dir = tmp_path / "empty_snaps"
    res_latest = restore_snapshot(latest=True, snapshots_dir=snap_dir)
    assert res_latest.success is False
    assert "No pending snapshots" in res_latest.message

    res_missing = restore_snapshot("nonexistent_id", snapshots_dir=snap_dir)
    assert res_missing.success is False
    assert "not found" in res_missing.message
