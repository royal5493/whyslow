"""Windows Startup Impact Auditor with safe reversible disable/re-enable."""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from whyslow.knowledge import explain_process, normalize_process_name
from whyslow.snapshots import (
    DEFAULT_SNAPSHOTS_DIR,
    RestoreResult,
    SnapshotRecord,
    create_snapshot,
    restore_snapshot,
)

StartupSafety = Literal["Safe to Disable", "Review", "Keep"]
BootImpact = Literal["High", "Medium", "Low"]

RUN_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


@dataclass(frozen=True)
class StartupKnowledgeEntry:
    """Plain-English metadata for a known startup application."""

    friendly_name: str
    description: str
    safety: StartupSafety
    impact: BootImpact


# Expanded startup knowledge lookup (lowercase keys matched against entry name & executable stem).
STARTUP_KNOWLEDGE: dict[str, StartupKnowledgeEntry] = {
    # --- High-impact auto-starters (safe to disable) ---
    "onedrive": StartupKnowledgeEntry(
        friendly_name="Microsoft OneDrive",
        description="Starts cloud file syncing immediately at login; often spikes disk & network on boot.",
        safety="Safe to Disable",
        impact="High",
    ),
    "teams": StartupKnowledgeEntry(
        friendly_name="Microsoft Teams",
        description="Heavy Chromium/WebView2 chat & video client that slows down login.",
        safety="Safe to Disable",
        impact="High",
    ),
    "ms-teams": StartupKnowledgeEntry(
        friendly_name="Microsoft Teams",
        description="Heavy WebView2 chat & video client that consumes 500 MB+ RAM right after boot.",
        safety="Safe to Disable",
        impact="High",
    ),
    "com.squirrel.teams.teams": StartupKnowledgeEntry(
        friendly_name="Microsoft Teams Updater",
        description="Auto-launches Microsoft Teams desktop client on every Windows sign-in.",
        safety="Safe to Disable",
        impact="High",
    ),
    "discord": StartupKnowledgeEntry(
        friendly_name="Discord",
        description="Electron chat & voice app that checks for updates and loads overlays at boot.",
        safety="Safe to Disable",
        impact="High",
    ),
    "spotify": StartupKnowledgeEntry(
        friendly_name="Spotify Desktop",
        description="Music streaming client that pre-loads embedded Chromium processes at login.",
        safety="Safe to Disable",
        impact="High",
    ),
    "slack": StartupKnowledgeEntry(
        friendly_name="Slack Desktop",
        description="Electron messaging client that adds noticeable RAM & CPU load during startup.",
        safety="Safe to Disable",
        impact="High",
    ),
    "docker desktop": StartupKnowledgeEntry(
        friendly_name="Docker Desktop",
        description="Boots the WSL 2 Linux VM and container engine immediately on login (heavy RAM/CPU).",
        safety="Safe to Disable",
        impact="High",
    ),
    "steam": StartupKnowledgeEntry(
        friendly_name="Steam Client",
        description="Gaming store & updater that checks game patches and loads web UI at startup.",
        safety="Safe to Disable",
        impact="High",
    ),
    "epicgameslauncher": StartupKnowledgeEntry(
        friendly_name="Epic Games Launcher",
        description="Unreal/Epic store client that runs background update checks on boot.",
        safety="Safe to Disable",
        impact="High",
    ),
    "adobe creative cloud": StartupKnowledgeEntry(
        friendly_name="Adobe Creative Cloud",
        description="Spawns multiple Adobe updater, font sync, and cloud library helpers at login.",
        safety="Safe to Disable",
        impact="High",
    ),
    "creative cloud": StartupKnowledgeEntry(
        friendly_name="Adobe Creative Cloud",
        description="Spawns multiple Adobe updater, font sync, and cloud library helpers at login.",
        safety="Safe to Disable",
        impact="High",
    ),
    "ccxprocess": StartupKnowledgeEntry(
        friendly_name="Adobe Creative Cloud Experience",
        description="Adobe background helper for Creative Cloud libraries and notifications.",
        safety="Safe to Disable",
        impact="Medium",
    ),
    "adobegcinvoker": StartupKnowledgeEntry(
        friendly_name="Adobe Genuine Service Invoker",
        description="Background Adobe license integrity check launched at startup.",
        safety="Safe to Disable",
        impact="Low",
    ),
    "microsoftedgeautolaunch": StartupKnowledgeEntry(
        friendly_name="Microsoft Edge Auto-Launch",
        description="Pre-loads Microsoft Edge in the background at Windows sign-in (Startup Boost).",
        safety="Safe to Disable",
        impact="High",
    ),
    "msedge": StartupKnowledgeEntry(
        friendly_name="Microsoft Edge",
        description="Pre-launches Microsoft Edge browser at Windows startup.",
        safety="Safe to Disable",
        impact="High",
    ),
    "chrome": StartupKnowledgeEntry(
        friendly_name="Google Chrome",
        description="Launches Google Chrome or background Chrome apps automatically at login.",
        safety="Safe to Disable",
        impact="High",
    ),
    "zoom": StartupKnowledgeEntry(
        friendly_name="Zoom Workplace",
        description="Video conferencing client; can be launched manually before meetings instead.",
        safety="Safe to Disable",
        impact="Medium",
    ),
    "dropbox": StartupKnowledgeEntry(
        friendly_name="Dropbox Sync",
        description="Cloud file synchronization client that indexes folders right after boot.",
        safety="Safe to Disable",
        impact="High",
    ),
    "googledrivefs": StartupKnowledgeEntry(
        friendly_name="Google Drive for Desktop",
        description="Mounts Google Drive virtual drive and starts background syncing on login.",
        safety="Safe to Disable",
        impact="High",
    ),
    "ollama": StartupKnowledgeEntry(
        friendly_name="Ollama Local LLM",
        description="Starts the local AI model server daemon automatically on login.",
        safety="Safe to Disable",
        impact="Medium",
    ),
    "notion": StartupKnowledgeEntry(
        friendly_name="Notion Desktop",
        description="Electron workspace app; safe to launch on demand instead of at boot.",
        safety="Safe to Disable",
        impact="Medium",
    ),
    "skype": StartupKnowledgeEntry(
        friendly_name="Skype",
        description="Legacy chat & calling app auto-starting at login.",
        safety="Safe to Disable",
        impact="Medium",
    ),
    "ituneshelper": StartupKnowledgeEntry(
        friendly_name="Apple iTunes Helper",
        description="Monitors for connected iPhone/iPad devices in the background.",
        safety="Safe to Disable",
        impact="Low",
    ),
    "githubdesktop": StartupKnowledgeEntry(
        friendly_name="GitHub Desktop",
        description="Git GUI client auto-starting on login.",
        safety="Safe to Disable",
        impact="Medium",
    ),
    "icue": StartupKnowledgeEntry(
        friendly_name="Corsair iCUE",
        description="RGB lighting and peripheral suite; known for heavy background CPU/RAM usage.",
        safety="Review",
        impact="High",
    ),
    "lghub": StartupKnowledgeEntry(
        friendly_name="Logitech G HUB",
        description="Logitech mouse/keyboard macro & DPI profile utility.",
        safety="Review",
        impact="Medium",
    ),
    "razer": StartupKnowledgeEntry(
        friendly_name="Razer Synapse",
        description="Razer peripheral lighting and macro manager.",
        safety="Review",
        impact="Medium",
    ),
    "wallpaper64": StartupKnowledgeEntry(
        friendly_name="Wallpaper Engine",
        description="Animated desktop wallpaper renderer; uses GPU/RAM at startup.",
        safety="Safe to Disable",
        impact="Medium",
    ),
    "powertoys": StartupKnowledgeEntry(
        friendly_name="Microsoft PowerToys",
        description="Windows power-user utilities (FancyZones, PowerToys Run, Color Picker).",
        safety="Review",
        impact="Medium",
    ),
    # --- Security & Hardware Drivers (Keep) ---
    "securityhealth": StartupKnowledgeEntry(
        friendly_name="Windows Security Notification",
        description="System tray icon and health alerts for Windows Defender Antivirus.",
        safety="Keep",
        impact="Low",
    ),
    "windowsdefender": StartupKnowledgeEntry(
        friendly_name="Windows Defender",
        description="Built-in Windows real-time security and antivirus protection.",
        safety="Keep",
        impact="Low",
    ),
    "rtkauduservice": StartupKnowledgeEntry(
        friendly_name="Realtek HD Audio Universal Service",
        description="Manages headphone jack detection and audio output routing.",
        safety="Keep",
        impact="Low",
    ),
    "rtkngui64": StartupKnowledgeEntry(
        friendly_name="Realtek Audio Console",
        description="Realtek sound driver utility for speakers and microphones.",
        safety="Keep",
        impact="Low",
    ),
    "igfxtray": StartupKnowledgeEntry(
        friendly_name="Intel Graphics Tray",
        description="Intel integrated graphics display settings helper.",
        safety="Keep",
        impact="Low",
    ),
    "nvbackend": StartupKnowledgeEntry(
        friendly_name="NVIDIA GeForce Backend",
        description="NVIDIA driver update and GPU profile service.",
        safety="Review",
        impact="Medium",
    ),
    "ctfmon": StartupKnowledgeEntry(
        friendly_name="Windows Text Input Service",
        description="Handles keyboard layouts, IME languages, and emoji/touch keyboard input.",
        safety="Keep",
        impact="Low",
    ),
}


@dataclass
class StartupItem:
    """A single Windows startup entry with plain-English impact metadata."""

    name: str
    command: str
    source: str  # "HKCU Run" | "HKLM Run" | "Startup Folder"
    scope: Literal["user", "machine"]
    can_disable: bool
    friendly_name: str
    description: str
    safety: StartupSafety
    impact: BootImpact
    registry_hive: str | None = None
    registry_subkey: str | None = None
    value_type: int = 1

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StartupAuditResult:
    """Summary of all discovered startup entries."""

    items: list[StartupItem] = field(default_factory=list)
    high_impact_count: int = 0
    safe_to_disable_count: int = 0
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "item_count": len(self.items),
            "high_impact_count": self.high_impact_count,
            "safe_to_disable_count": self.safe_to_disable_count,
            "summary": self.summary,
            "items": [item.to_dict() for item in self.items],
        }


class RegistryBackend(Protocol):
    """Minimal registry interface so unit tests can mock Windows Registry cleanly."""

    def enum_values(self, hive: str, subkey: str) -> list[tuple[str, str, int]]: ...

    def set_value(self, hive: str, subkey: str, name: str, value: str, value_type: int) -> None: ...

    def delete_value(self, hive: str, subkey: str, name: str) -> None: ...


class WinRegBackend:
    """Real Windows Registry backend using `winreg` (safe no-op on non-Windows)."""

    def _hive_const(self, hive: str) -> int:
        import winreg

        mapping = {
            "HKCU": winreg.HKEY_CURRENT_USER,
            "HKLM": winreg.HKEY_LOCAL_MACHINE,
        }
        return mapping[hive.upper()]

    def enum_values(self, hive: str, subkey: str) -> list[tuple[str, str, int]]:
        if sys.platform != "win32":
            return []
        import winreg

        results: list[tuple[str, str, int]] = []
        try:
            with winreg.OpenKey(self._hive_const(hive), subkey, 0, winreg.KEY_READ) as key:
                idx = 0
                while True:
                    try:
                        name, val, vtype = winreg.EnumValue(key, idx)
                        results.append((str(name), str(val), int(vtype)))
                        idx += 1
                    except OSError:
                        break
        except OSError:
            return []
        return results

    def set_value(self, hive: str, subkey: str, name: str, value: str, value_type: int) -> None:
        if sys.platform != "win32":
            raise OSError("Windows Registry is only available on Windows.")
        import winreg

        with winreg.CreateKeyEx(self._hive_const(hive), subkey, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, value_type, value)

    def delete_value(self, hive: str, subkey: str, name: str) -> None:
        if sys.platform != "win32":
            raise OSError("Windows Registry is only available on Windows.")
        import winreg

        with winreg.OpenKey(self._hive_const(hive), subkey, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, name)


def _extract_executable_stem(command: str) -> str:
    """Extract the lowercase executable stem from a startup command line."""
    cmd = command.strip()
    if not cmd:
        return ""
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        exe_part = cmd[1:end] if end != -1 else cmd.strip('"')
    else:
        # Handle unquoted paths that may contain spaces before .exe/.lnk/.bat/.cmd
        m = re.match(r"^(.+?\.(?:exe|lnk|bat|cmd|vbs|ps1))\b", cmd, flags=re.IGNORECASE)
        exe_part = m.group(1) if m else cmd.split()[0]

    base = os.path.basename(exe_part.replace("\\", "/"))
    stem = os.path.splitext(base)[0]
    return normalize_process_name(stem)


def enrich_startup_item(name: str, command: str) -> StartupKnowledgeEntry:
    """Look up plain-English description, safety badge, and boot impact for a startup entry."""
    norm_name = normalize_process_name(name)
    exe_stem = _extract_executable_stem(command)
    candidates = [norm_name, exe_stem]

    # 1. Exact or prefix match in STARTUP_KNOWLEDGE
    for cand in candidates:
        if not cand:
            continue
        if cand in STARTUP_KNOWLEDGE:
            return STARTUP_KNOWLEDGE[cand]
        for key, entry in STARTUP_KNOWLEDGE.items():
            if cand.startswith(key) or key in cand:
                return entry

    # 2. Fallback to PROCESS_KNOWLEDGE from knowledge.py
    if exe_stem:
        proc_info = explain_process(exe_stem)
        if proc_info.category not in ("Application", "Background Service"):
            safety_map: dict[str, StartupSafety] = {
                "safe": "Safe to Disable",
                "caution": "Review",
                "system": "Keep",
            }
            impact: BootImpact = (
                "High"
                if proc_info.category in ("Browser", "Container / VM", "Cloud Sync", "Communication")
                else "Medium"
            )
            return StartupKnowledgeEntry(
                friendly_name=proc_info.friendly_name,
                description=proc_info.what_it_is,
                safety=safety_map.get(proc_info.safety, "Review"),
                impact=impact,
            )

    # 3. Heuristic fallback for unknown entries
    combined = f"{norm_name} {command.lower()}"
    if any(tok in combined for tok in ("security", "defender", "audio", "realtek", "driver", "intel", "amd", "synaptics")):
        return StartupKnowledgeEntry(
            friendly_name=name,
            description="Hardware driver or security helper launched at Windows sign-in.",
            safety="Keep",
            impact="Low",
        )
    if any(tok in combined for tok in ("update", "updater", "helper", "launcher", "tray", "sync")):
        return StartupKnowledgeEntry(
            friendly_name=name,
            description=f"Background updater or tray helper for `{name}` launched at login.",
            safety="Safe to Disable",
            impact="Medium",
        )

    return StartupKnowledgeEntry(
        friendly_name=name,
        description=f"User or vendor startup entry (`{name}`). Check if you need it on every boot.",
        safety="Review",
        impact="Medium",
    )


def default_startup_folder() -> Path:
    """Return the current user's Windows Startup folder."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    return Path.home() / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def scan_startup_items(
    *,
    registry_backend: RegistryBackend | None = None,
    startup_folder: Path | None = None,
) -> StartupAuditResult:
    """Scan HKCU Run, HKLM Run (read-only), and the user Startup folder."""
    backend = registry_backend or WinRegBackend()
    folder = startup_folder if startup_folder is not None else default_startup_folder()

    items: list[StartupItem] = []

    # 1. HKCU\...\Run (safe to disable & snapshot)
    for name, val, vtype in backend.enum_values("HKCU", RUN_SUBKEY):
        info = enrich_startup_item(name, val)
        items.append(
            StartupItem(
                name=name,
                command=val,
                source="HKCU Run",
                scope="user",
                can_disable=True,
                friendly_name=info.friendly_name,
                description=info.description,
                safety=info.safety,
                impact=info.impact,
                registry_hive="HKCU",
                registry_subkey=RUN_SUBKEY,
                value_type=vtype,
            )
        )

    # 2. HKLM\...\Run (read-only unless elevated)
    for name, val, vtype in backend.enum_values("HKLM", RUN_SUBKEY):
        info = enrich_startup_item(name, val)
        items.append(
            StartupItem(
                name=name,
                command=val,
                source="HKLM Run",
                scope="machine",
                can_disable=False,
                friendly_name=info.friendly_name,
                description=info.description,
                safety=info.safety,
                impact=info.impact,
                registry_hive="HKLM",
                registry_subkey=RUN_SUBKEY,
                value_type=vtype,
            )
        )

    # 3. User Startup folder
    if folder.is_dir():
        try:
            for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
                if entry.name.lower() == "desktop.ini" or entry.is_dir():
                    continue
                stem = entry.stem
                info = enrich_startup_item(stem, str(entry))
                items.append(
                    StartupItem(
                        name=entry.name,
                        command=str(entry),
                        source="Startup Folder",
                        scope="user",
                        can_disable=True,
                        friendly_name=info.friendly_name,
                        description=info.description,
                        safety=info.safety,
                        impact=info.impact,
                    )
                )
        except OSError:
            pass

    impact_rank = {"High": 0, "Medium": 1, "Low": 2}
    safety_rank = {"Safe to Disable": 0, "Review": 1, "Keep": 2}
    items.sort(key=lambda i: (impact_rank[i.impact], safety_rank[i.safety], i.name.lower()))

    high_count = sum(1 for i in items if i.impact == "High")
    safe_count = sum(1 for i in items if i.safety == "Safe to Disable" and i.can_disable)

    if not items:
        summary = "No user or machine startup items detected."
    elif high_count > 0:
        summary = (
            f"Found {len(items)} startup item(s): {high_count} High-impact and "
            f"{safe_count} safely disableable with 1-click undo."
        )
    else:
        summary = (
            f"Startup looks lean ({len(items)} item(s), 0 High-impact). "
            f"{safe_count} optional item(s) can still be safely disabled."
        )

    return StartupAuditResult(
        items=items,
        high_impact_count=high_count,
        safe_to_disable_count=safe_count,
        summary=summary,
    )


def disable_startup_item(
    name: str,
    *,
    registry_backend: RegistryBackend | None = None,
    startup_folder: Path | None = None,
    snapshots_dir: Path | None = None,
) -> tuple[bool, str, SnapshotRecord | None]:
    """Safely disable a user startup entry AFTER saving a full reversible snapshot."""
    backend = registry_backend or WinRegBackend()
    snap_dir = snapshots_dir or DEFAULT_SNAPSHOTS_DIR
    audit = scan_startup_items(registry_backend=backend, startup_folder=startup_folder)

    target_lower = name.strip().lower()
    match: StartupItem | None = None
    for item in audit.items:
        if item.name.lower() == target_lower or item.friendly_name.lower() == target_lower:
            match = item
            break

    if match is None:
        return False, f"Startup item '{name}' not found.", None

    if not match.can_disable:
        return (
            False,
            f"'{match.name}' is a machine-wide ({match.source}) entry and is read-only to prevent system breakage.",
            None,
        )

    # Handle HKCU Registry startup item
    if match.source == "HKCU Run" and match.registry_hive and match.registry_subkey:
        snapshot = create_snapshot(
            action_type="startup_disable_registry",
            target_name=match.name,
            description=f"Disabled HKCU startup item '{match.friendly_name}' ({match.name})",
            payload={
                "hive": match.registry_hive,
                "subkey": match.registry_subkey,
                "value_name": match.name,
                "value_data": match.command,
                "value_type": match.value_type,
            },
            snapshots_dir=snap_dir,
        )
        try:
            backend.delete_value(match.registry_hive, match.registry_subkey, match.name)
        except OSError as exc:
            return False, f"Snapshot {snapshot.id} saved, but failed to remove registry value: {exc}", snapshot

        return (
            True,
            f"Disabled '{match.name}' from HKCU Run. Reversible snapshot saved: {snapshot.id} (run `whyslow undo --latest` to restore).",
            snapshot,
        )

    # Handle User Startup Folder shortcut/file
    if match.source == "Startup Folder":
        orig = Path(match.command)
        if not orig.exists():
            return False, f"Startup file '{orig}' no longer exists.", None

        files_dir = snap_dir / "files"
        files_dir.mkdir(parents=True, exist_ok=True)
        # Create snapshot first, backing up the file cleanly before unlinking
        temp_backup = files_dir / f"{orig.name}.bak"
        try:
            shutil.copy2(orig, temp_backup)
            snapshot = create_snapshot(
                action_type="startup_disable_folder",
                target_name=match.name,
                description=f"Disabled Startup Folder item '{match.friendly_name}' ({match.name})",
                payload={
                    "original_path": str(orig),
                    "backup_path": str(files_dir / f"{orig.name}"),
                },
                snapshots_dir=snap_dir,
            )
            final_backup = files_dir / f"{snapshot.id}_{orig.name}"
            temp_backup.replace(final_backup)
            snapshot.payload["backup_path"] = str(final_backup)
            # Re-save snapshot with final backup path
            (snap_dir / f"{snapshot.id}.json").write_text(
                __import__("json").dumps(snapshot.to_dict(), indent=2),
                encoding="utf-8",
            )
            orig.unlink()
        except OSError as exc:
            return False, f"Failed to safely disable startup shortcut '{match.name}': {exc}", None

        return (
            True,
            f"Disabled '{match.name}' from Startup Folder. Reversible snapshot saved: {snapshot.id} (run `whyslow undo --latest` to restore).",
            snapshot,
        )

    return False, f"Unsupported startup source '{match.source}'.", None


def enable_startup_item(
    snapshot_id: str | None = None,
    *,
    latest: bool = True,
    snapshots_dir: Path | None = None,
    registry_backend: RegistryBackend | None = None,
) -> RestoreResult:
    """Re-enable a previously disabled startup item from its snapshot."""
    writer = registry_backend.set_value if registry_backend is not None else None
    return restore_snapshot(
        snapshot_id=snapshot_id,
        latest=latest if snapshot_id is None else False,
        snapshots_dir=snapshots_dir,
        registry_writer=writer,
    )
