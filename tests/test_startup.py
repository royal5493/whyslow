"""Unit tests for the Windows Startup Impact Auditor (mocked registry & temp startup folder)."""

from __future__ import annotations

from pathlib import Path

from whyslow.startup import (
    RUN_SUBKEY,
    disable_startup_item,
    enable_startup_item,
    enrich_startup_item,
    scan_startup_items,
)


class FakeRegistryBackend:
    """In-memory Windows Registry mock that never touches the real registry."""

    def __init__(self) -> None:
        self.store: dict[tuple[str, str], dict[str, tuple[str, int]]] = {
            ("HKCU", RUN_SUBKEY): {},
            ("HKLM", RUN_SUBKEY): {},
        }

    def enum_values(self, hive: str, subkey: str) -> list[tuple[str, str, int]]:
        bucket = self.store.get((hive.upper(), subkey), {})
        return [(name, val, vtype) for name, (val, vtype) in bucket.items()]

    def set_value(self, hive: str, subkey: str, name: str, value: str, value_type: int) -> None:
        self.store.setdefault((hive.upper(), subkey), {})[name] = (value, value_type)

    def delete_value(self, hive: str, subkey: str, name: str) -> None:
        bucket = self.store.get((hive.upper(), subkey), {})
        if name not in bucket:
            raise FileNotFoundError(name)
        del bucket[name]


def test_enrich_known_and_unknown_startup_items() -> None:
    spotify = enrich_startup_item("Spotify", r'"C:\Users\dev\AppData\Roaming\Spotify\Spotify.exe" --minimized')
    assert spotify.friendly_name == "Spotify Desktop"
    assert spotify.safety == "Safe to Disable"
    assert spotify.impact == "High"

    sec = enrich_startup_item("SecurityHealth", r"%windir%\system32\SecurityHealthSystray.exe")
    assert sec.safety == "Keep"
    assert sec.impact == "Low"

    unknown = enrich_startup_item("AcmeCustomTool", r"C:\Tools\acme.exe")
    assert unknown.safety == "Review"
    assert unknown.impact == "Medium"


def test_scan_startup_items_merges_hkcu_hklm_and_folder(tmp_path: Path) -> None:
    reg = FakeRegistryBackend()
    reg.set_value("HKCU", RUN_SUBKEY, "Discord", r'"C:\Users\dev\AppData\Local\Discord\Update.exe"', 1)
    reg.set_value("HKLM", RUN_SUBKEY, "SecurityHealth", r"C:\Windows\System32\SecurityHealthSystray.exe", 2)

    startup_dir = tmp_path / "Startup"
    startup_dir.mkdir()
    (startup_dir / "Spotify.lnk").write_text("shortcut-bytes", encoding="utf-8")
    (startup_dir / "desktop.ini").write_text("[.ShellClassInfo]", encoding="utf-8")

    audit = scan_startup_items(registry_backend=reg, startup_folder=startup_dir)
    assert len(audit.items) == 3  # desktop.ini skipped
    assert audit.high_impact_count == 2  # Discord + Spotify
    assert audit.safe_to_disable_count == 2

    by_name = {i.name: i for i in audit.items}
    assert by_name["Discord"].can_disable is True
    assert by_name["Discord"].source == "HKCU Run"
    assert by_name["SecurityHealth"].can_disable is False
    assert by_name["SecurityHealth"].source == "HKLM Run"
    assert by_name["Spotify.lnk"].can_disable is True
    assert by_name["Spotify.lnk"].source == "Startup Folder"


def test_disable_and_reenable_hkcu_item_with_snapshot(tmp_path: Path) -> None:
    reg = FakeRegistryBackend()
    cmd = r'"C:\Users\dev\AppData\Local\OneDrive\OneDrive.exe" /background'
    reg.set_value("HKCU", RUN_SUBKEY, "OneDrive", cmd, 1)
    snap_dir = tmp_path / "snapshots"

    ok, msg, snap = disable_startup_item(
        "OneDrive",
        registry_backend=reg,
        startup_folder=tmp_path / "empty_startup",
        snapshots_dir=snap_dir,
    )
    assert ok is True
    assert snap is not None
    assert "OneDrive" in msg
    assert reg.enum_values("HKCU", RUN_SUBKEY) == []
    assert (snap_dir / f"{snap.id}.json").is_file()

    # Re-enable via snapshot
    restored = enable_startup_item(
        snap.id,
        snapshots_dir=snap_dir,
        registry_backend=reg,
    )
    assert restored.success is True
    assert reg.enum_values("HKCU", RUN_SUBKEY) == [("OneDrive", cmd, 1)]


def test_disable_hklm_item_is_blocked_safely(tmp_path: Path) -> None:
    reg = FakeRegistryBackend()
    reg.set_value("HKLM", RUN_SUBKEY, "SecurityHealth", r"C:\Windows\System32\SecurityHealthSystray.exe", 2)

    ok, msg, snap = disable_startup_item(
        "SecurityHealth",
        registry_backend=reg,
        startup_folder=tmp_path / "empty_startup",
        snapshots_dir=tmp_path / "snapshots",
    )
    assert ok is False
    assert snap is None
    assert "read-only" in msg.lower()
    assert len(reg.enum_values("HKLM", RUN_SUBKEY)) == 1


def test_disable_and_restore_startup_folder_shortcut(tmp_path: Path) -> None:
    reg = FakeRegistryBackend()
    startup_dir = tmp_path / "Startup"
    startup_dir.mkdir()
    shortcut = startup_dir / "Slack.lnk"
    shortcut.write_bytes(b"FAKE-LNK-PAYLOAD")
    snap_dir = tmp_path / "snapshots"

    ok, _msg, snap = disable_startup_item(
        "Slack.lnk",
        registry_backend=reg,
        startup_folder=startup_dir,
        snapshots_dir=snap_dir,
    )
    assert ok is True
    assert snap is not None
    assert not shortcut.exists()

    restored = enable_startup_item(latest=True, snapshots_dir=snap_dir, registry_backend=reg)
    assert restored.success is True
    assert shortcut.is_file()
    assert shortcut.read_bytes() == b"FAKE-LNK-PAYLOAD"
