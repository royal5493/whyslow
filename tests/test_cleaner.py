"""Unit tests for dry-run and apply safe cleanup engine + history logging."""

from __future__ import annotations

import json
from pathlib import Path

from whyslow.cleaner import clean_items, is_safe_target, load_history
from whyslow.scanner import DiskItem


def _make_dir_with_file(path: Path, size: int = 4096) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "data.bin").write_bytes(b"a" * size)
    return path


def test_safety_guards_block_dangerous_paths() -> None:
    home_ok, _ = is_safe_target(Path.home())
    assert not home_ok

    root_path = Path(Path.home().anchor)
    root_ok, _ = is_safe_target(root_path)
    assert not root_ok


def test_clean_dry_run_preserves_files_and_logs_history(tmp_path: Path) -> None:
    target = _make_dir_with_file(tmp_path / "proj" / "__pycache__", 5000)
    history_file = tmp_path / ".whyslow" / "history.json"

    item = DiskItem(
        path=str(target),
        category="python_pycache",
        size_bytes=5000,
        age_days=2.0,
        safety="safe",
        reason="Python bytecode cache",
    )

    report = clean_items([item], dry_run=True, history_path=history_file)
    assert report.mode == "dry-run"
    assert report.total_estimated_bytes == 5000
    assert report.total_freed_bytes == 0
    assert target.exists()
    assert (target / "data.bin").exists()
    assert report.records[0].status == "would_clean"

    history = load_history(history_file)
    assert len(history) == 1
    assert history[0]["mode"] == "dry-run"
    assert history[0]["item_count"] == 1


def test_clean_apply_deletes_filtered_and_preserves_contents_only_root(tmp_path: Path) -> None:
    pycache_dir = _make_dir_with_file(tmp_path / "proj" / "__pycache__", 6000)
    temp_dir = _make_dir_with_file(tmp_path / "fake_temp", 7000)
    venv_dir = _make_dir_with_file(tmp_path / "proj" / ".venv", 9000)
    history_file = tmp_path / ".whyslow" / "history.json"

    items = [
        DiskItem(
            path=str(pycache_dir),
            category="python_pycache",
            size_bytes=6000,
            age_days=1.0,
            safety="safe",
            reason="bytecode",
            clear_contents_only=False,
        ),
        DiskItem(
            path=str(temp_dir),
            category="windows_temp",
            size_bytes=7000,
            age_days=1.0,
            safety="safe",
            reason="temp",
            clear_contents_only=True,
        ),
        DiskItem(
            path=str(venv_dir),
            category="python_venvs",
            size_bytes=9000,
            age_days=10.0,
            safety="caution",
            reason="venv",
            clear_contents_only=False,
        ),
    ]

    report = clean_items(
        items,
        categories=["python_pycache", "windows_temp"],
        dry_run=False,
        history_path=history_file,
    )

    assert report.mode == "apply"
    assert report.total_freed_bytes == 13_000
    # Full delete target is gone
    assert not pycache_dir.exists()
    # clear_contents_only root stays, contents are gone
    assert temp_dir.exists()
    assert list(temp_dir.iterdir()) == []
    # Unselected category untouched
    assert venv_dir.exists()

    raw = json.loads(history_file.read_text(encoding="utf-8"))
    assert len(raw) == 1
    assert raw[0]["mode"] == "apply"
    assert raw[0]["total_freed_bytes"] == 13_000
