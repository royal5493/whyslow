"""1-Click Snapshot & Undo System for reversible WhySlow actions."""

from __future__ import annotations

import json
import shutil
import sys
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

DEFAULT_SNAPSHOTS_DIR = Path.home() / ".whyslow" / "snapshots"

RegistryWriter = Callable[[str, str, str, str, int], None]


@dataclass
class SnapshotRecord:
    """A timestamped reversible snapshot stored in `~/.whyslow/snapshots/`."""

    id: str
    timestamp: str
    action_type: str  # "startup_disable_registry" | "startup_disable_folder" | "system_tweak"
    target_name: str
    description: str
    payload: dict = field(default_factory=dict)
    restored: bool = False
    restored_at: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> SnapshotRecord:
        return cls(
            id=str(data.get("id", "")),
            timestamp=str(data.get("timestamp", "")),
            action_type=str(data.get("action_type", "system_tweak")),
            target_name=str(data.get("target_name", "")),
            description=str(data.get("description", "")),
            payload=dict(data.get("payload") or {}),
            restored=bool(data.get("restored", False)),
            restored_at=data.get("restored_at"),
        )


@dataclass
class RestoreResult:
    """Outcome of restoring a WhySlow snapshot."""

    success: bool
    snapshot: SnapshotRecord | None
    message: str


def _default_registry_writer(
    hive: str,
    subkey: str,
    value_name: str,
    value_data: str,
    value_type: int,
) -> None:
    """Write a registry value back on Windows via winreg."""
    if sys.platform != "win32":
        raise OSError("Windows Registry restoration is only supported on Windows.")

    import winreg

    hive_map = {
        "HKCU": winreg.HKEY_CURRENT_USER,
        "HKLM": winreg.HKEY_LOCAL_MACHINE,
    }
    root = hive_map.get(hive.upper())
    if root is None:
        raise ValueError(f"Unsupported registry hive: {hive}")

    with winreg.CreateKeyEx(root, subkey, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, value_name, 0, value_type, value_data)


def _snapshot_path(snapshot_id: str, snapshots_dir: Path | None = None) -> Path:
    base = snapshots_dir or DEFAULT_SNAPSHOTS_DIR
    return base / f"{snapshot_id}.json"


def create_snapshot(
    action_type: str,
    target_name: str,
    description: str,
    payload: dict,
    *,
    snapshots_dir: Path | None = None,
) -> SnapshotRecord:
    """Persist a new timestamped JSON snapshot before mutating system state."""
    base = snapshots_dir or DEFAULT_SNAPSHOTS_DIR
    base.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    snap_id = f"{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    record = SnapshotRecord(
        id=snap_id,
        timestamp=now.isoformat(),
        action_type=action_type,
        target_name=target_name,
        description=description,
        payload=payload,
        restored=False,
        restored_at=None,
    )

    out_path = _snapshot_path(snap_id, base)
    out_path.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")
    return record


def list_snapshots(
    *,
    snapshots_dir: Path | None = None,
    include_restored: bool = True,
) -> list[SnapshotRecord]:
    """Return snapshots sorted newest-first."""
    base = snapshots_dir or DEFAULT_SNAPSHOTS_DIR
    if not base.is_dir():
        return []

    records: list[SnapshotRecord] = []
    for json_file in base.glob("*.json"):
        try:
            raw = json.loads(json_file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                continue
            rec = SnapshotRecord.from_dict(raw)
            if not include_restored and rec.restored:
                continue
            records.append(rec)
        except (OSError, json.JSONDecodeError, TypeError):
            continue

    records.sort(key=lambda r: (r.timestamp, r.id), reverse=True)
    return records


def load_snapshot(
    snapshot_id: str,
    *,
    snapshots_dir: Path | None = None,
) -> SnapshotRecord | None:
    """Load a single snapshot by its ID (supports prefix match if unambiguous)."""
    cleaned_id = snapshot_id.strip()
    if not cleaned_id or "/" in cleaned_id or "\\" in cleaned_id or ".." in cleaned_id:
        return None
    base = snapshots_dir or DEFAULT_SNAPSHOTS_DIR
    exact = _snapshot_path(cleaned_id, base)
    if exact.is_file():
        try:
            return SnapshotRecord.from_dict(json.loads(exact.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            return None

    # Allow short prefix match for convenience
    matches = [s for s in list_snapshots(snapshots_dir=base) if s.id.startswith(cleaned_id)]
    if len(matches) == 1:
        return matches[0]
    return None


def _save_snapshot(record: SnapshotRecord, snapshots_dir: Path | None = None) -> None:
    out_path = _snapshot_path(record.id, snapshots_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")


def restore_snapshot(
    snapshot_id: str | None = None,
    *,
    latest: bool = False,
    snapshots_dir: Path | None = None,
    registry_writer: RegistryWriter | None = None,
) -> RestoreResult:
    """Restore a snapshot by ID or restore the latest pending snapshot."""
    base = snapshots_dir or DEFAULT_SNAPSHOTS_DIR

    record: SnapshotRecord | None
    if snapshot_id:
        record = load_snapshot(snapshot_id, snapshots_dir=base)
        if record is None:
            return RestoreResult(
                success=False,
                snapshot=None,
                message=f"Snapshot '{snapshot_id}' not found in {base}.",
            )
    elif latest:
        pending = list_snapshots(snapshots_dir=base, include_restored=False)
        if not pending:
            return RestoreResult(
                success=False,
                snapshot=None,
                message="No pending snapshots available to undo.",
            )
        record = pending[0]
    else:
        return RestoreResult(
            success=False,
            snapshot=None,
            message="Specify a snapshot ID or pass --latest to restore.",
        )

    writer = registry_writer or _default_registry_writer

    try:
        if record.action_type == "startup_disable_registry":
            hive = str(record.payload["hive"])
            subkey = str(record.payload["subkey"])
            value_name = str(record.payload["value_name"])
            value_data = str(record.payload["value_data"])
            value_type = int(record.payload.get("value_type", 1))
            writer(hive, subkey, value_name, value_data, value_type)
            msg = f"Restored registry startup item '{value_name}' to {hive}\\{subkey}."

        elif record.action_type == "startup_disable_folder":
            original_path = Path(record.payload["original_path"])
            backup_path = Path(record.payload["backup_path"])
            if not backup_path.exists():
                return RestoreResult(
                    success=False,
                    snapshot=record,
                    message=f"Backup file missing at {backup_path}; cannot restore '{record.target_name}'.",
                )
            original_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup_path, original_path)
            msg = f"Restored startup shortcut '{original_path.name}' to {original_path.parent}."

        else:
            return RestoreResult(
                success=False,
                snapshot=record,
                message=f"Unsupported snapshot action type: {record.action_type}",
            )
    except (OSError, KeyError, ValueError) as exc:
        return RestoreResult(
            success=False,
            snapshot=record,
            message=f"Failed to restore snapshot '{record.id}': {exc}",
        )

    record.restored = True
    record.restored_at = datetime.now(timezone.utc).isoformat()
    _save_snapshot(record, snapshots_dir=base)
    return RestoreResult(success=True, snapshot=record, message=msg)
