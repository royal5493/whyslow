"""Safe dry-run-first disk cleanup engine with local JSON action history."""

from __future__ import annotations

import json
import os
import shutil
import stat
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from whyslow.scanner import DiskItem, dir_size_bytes, format_bytes

DEFAULT_HISTORY_PATH = Path.home() / ".whyslow" / "history.json"

# Paths that WhySlow will NEVER delete under any circumstances.
FORBIDDEN_DIR_NAMES = frozenset(
    {
        "windows",
        "system32",
        "syswow64",
        "program files",
        "program files (x86)",
        "programdata",
        "users",
        "boot",
        "etc",
        "usr",
        "bin",
        "sbin",
        "lib",
    }
)


@dataclass
class CleanActionRecord:
    """Record of a single item evaluated or cleaned."""

    path: str
    category: str
    estimated_bytes: int
    freed_bytes: int
    status: str  # "would_clean" | "cleaned" | "partial" | "skipped" | "blocked" | "error"
    message: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CleanReport:
    """Summary of a dry-run or applied cleanup session."""

    timestamp: str
    mode: str  # "dry-run" | "apply"
    categories: list[str]
    total_estimated_bytes: int
    total_freed_bytes: int
    history_path: str
    records: list[CleanActionRecord] = field(default_factory=list)

    @property
    def estimated_human(self) -> str:
        return format_bytes(self.total_estimated_bytes)

    @property
    def freed_human(self) -> str:
        return format_bytes(self.total_freed_bytes)

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "mode": self.mode,
            "categories": self.categories,
            "total_estimated_bytes": self.total_estimated_bytes,
            "total_estimated_human": self.estimated_human,
            "total_freed_bytes": self.total_freed_bytes,
            "total_freed_human": self.freed_human,
            "item_count": len(self.records),
            "records": [r.to_dict() for r in self.records],
        }


def is_safe_target(target: Path) -> tuple[bool, str]:
    """Verify a target path is safe to clean (never root, home, or core OS dirs)."""
    try:
        resolved = target.resolve()
    except OSError as exc:
        return False, f"Cannot resolve path: {exc}"

    # Never allow filesystem root (e.g., C:\ or /)
    if resolved == resolved.parent:
        return False, "Refusing to clean filesystem root."

    # Never allow user home directory itself
    try:
        if resolved == Path.home().resolve():
            return False, "Refusing to clean user home directory."
    except OSError:
        pass

    # Never allow direct top-level OS directories (e.g., C:\Windows, C:\Users)
    parts = [p.lower().rstrip("\\/") for p in resolved.parts if p not in ("\\", "/")]
    if len(parts) <= 2 and any(p in FORBIDDEN_DIR_NAMES for p in parts):
        return False, f"Refusing to clean protected system path: {resolved}"

    return True, "ok"


def _handle_remove_readonly(func, path, _exc_info) -> None:
    """Clear read-only bit on Windows files (e.g., .git/pack or node_modules) before retrying."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def _remove_directory_contents(root: Path) -> tuple[int, int]:
    """Delete all children inside `root` while preserving `root` itself.

    Returns (removed_entries, skipped_locked_entries).
    """
    removed = 0
    skipped = 0
    try:
        entries = list(os.scandir(root))
    except OSError:
        return 0, 1

    for entry in entries:
        entry_path = Path(entry.path)
        try:
            if entry.is_symlink() or entry.is_file(follow_symlinks=False):
                os.chmod(entry_path, stat.S_IWRITE)
                entry_path.unlink()
                removed += 1
            elif entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry_path, onerror=_handle_remove_readonly)
                if not entry_path.exists():
                    removed += 1
                else:
                    skipped += 1
        except OSError:
            skipped += 1
    return removed, skipped


def append_history(report: CleanReport, history_path: Path | None = None) -> Path:
    """Append a cleanup snapshot to `~/.whyslow/history.json`."""
    target = history_path or DEFAULT_HISTORY_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    history: list[dict] = []
    if target.is_file():
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                history = raw
        except (OSError, json.JSONDecodeError):
            history = []

    history.append(report.to_dict())
    # Keep the most recent 200 snapshots
    history = history[-200:]
    target.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return target


def load_history(history_path: Path | None = None) -> list[dict]:
    """Load recorded cleanup snapshots from `~/.whyslow/history.json`."""
    target = history_path or DEFAULT_HISTORY_PATH
    if not target.is_file():
        return []
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        return raw if isinstance(raw, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def clean_items(
    items: Iterable[DiskItem],
    *,
    categories: Iterable[str] | None = None,
    dry_run: bool = True,
    history_path: Path | None = None,
    record_history: bool = True,
) -> CleanReport:
    """Preview (dry-run) or execute safe cleanup for discovered DiskItem targets."""
    selected_cats = {c.strip().lower() for c in categories} if categories else None
    filtered = [
        item for item in items if selected_cats is None or item.category.lower() in selected_cats
    ]

    records: list[CleanActionRecord] = []
    total_estimated = 0
    total_freed = 0

    for item in filtered:
        target = Path(item.path)
        total_estimated += item.size_bytes

        safe, reason = is_safe_target(target)
        if not safe:
            records.append(
                CleanActionRecord(
                    path=item.path,
                    category=item.category,
                    estimated_bytes=item.size_bytes,
                    freed_bytes=0,
                    status="blocked",
                    message=reason,
                )
            )
            continue

        if not target.exists():
            records.append(
                CleanActionRecord(
                    path=item.path,
                    category=item.category,
                    estimated_bytes=item.size_bytes,
                    freed_bytes=0,
                    status="skipped",
                    message="Path no longer exists.",
                )
            )
            continue

        if dry_run:
            action_desc = "Clear contents of folder" if item.clear_contents_only else "Delete folder"
            records.append(
                CleanActionRecord(
                    path=item.path,
                    category=item.category,
                    estimated_bytes=item.size_bytes,
                    freed_bytes=0,
                    status="would_clean",
                    message=f"[DRY-RUN] {action_desc} ({item.size_human})",
                )
            )
            continue

        # Apply mode
        before_bytes = dir_size_bytes(target) if target.is_dir() else target.stat().st_size
        try:
            if item.clear_contents_only and target.is_dir():
                removed, skipped = _remove_directory_contents(target)
                after_bytes = dir_size_bytes(target)
                freed = max(0, before_bytes - after_bytes)
                total_freed += freed
                status = "cleaned" if skipped == 0 else "partial"
                msg = (
                    f"Cleared {removed} entries ({format_bytes(freed)} freed)"
                    if skipped == 0
                    else f"Cleared {removed} entries, skipped {skipped} in-use ({format_bytes(freed)} freed)"
                )
                records.append(
                    CleanActionRecord(
                        path=item.path,
                        category=item.category,
                        estimated_bytes=item.size_bytes,
                        freed_bytes=freed,
                        status=status,
                        message=msg,
                    )
                )
            else:
                if target.is_dir():
                    shutil.rmtree(target, onerror=_handle_remove_readonly)
                else:
                    os.chmod(target, stat.S_IWRITE)
                    target.unlink()

                if not target.exists():
                    total_freed += before_bytes
                    records.append(
                        CleanActionRecord(
                            path=item.path,
                            category=item.category,
                            estimated_bytes=item.size_bytes,
                            freed_bytes=before_bytes,
                            status="cleaned",
                            message=f"Deleted ({format_bytes(before_bytes)} freed)",
                        )
                    )
                else:
                    after_bytes = dir_size_bytes(target)
                    freed = max(0, before_bytes - after_bytes)
                    total_freed += freed
                    records.append(
                        CleanActionRecord(
                            path=item.path,
                            category=item.category,
                            estimated_bytes=item.size_bytes,
                            freed_bytes=freed,
                            status="partial",
                            message=f"Some locked files remained ({format_bytes(freed)} freed)",
                        )
                    )
        except OSError as exc:
            records.append(
                CleanActionRecord(
                    path=item.path,
                    category=item.category,
                    estimated_bytes=item.size_bytes,
                    freed_bytes=0,
                    status="error",
                    message=str(exc),
                )
            )

    resolved_history = history_path or DEFAULT_HISTORY_PATH
    report = CleanReport(
        timestamp=datetime.now(timezone.utc).isoformat(),
        mode="dry-run" if dry_run else "apply",
        categories=sorted(selected_cats) if selected_cats else ["all"],
        total_estimated_bytes=total_estimated,
        total_freed_bytes=total_freed,
        history_path=str(resolved_history),
        records=records,
    )

    if record_history:
        append_history(report, history_path=resolved_history)

    return report
