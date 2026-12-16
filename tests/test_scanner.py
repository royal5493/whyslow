"""Unit tests for live system scanner and deep disk scanner."""

from __future__ import annotations

import os
import time
from pathlib import Path

from whyslow.scanner import format_bytes, scan_disk, scan_system


def _write_blob(path: Path, size_bytes: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size_bytes)


def test_format_bytes() -> None:
    assert format_bytes(512) == "512 B"
    assert format_bytes(2048) == "2 KB"
    assert format_bytes(5 * 1024 * 1024) == "5.00 MB"
    assert format_bytes(2 * 1024 * 1024 * 1024) == "2.00 GB"


def test_scan_disk_on_temp_fixture(tmp_path: Path) -> None:
    # 1. Stale node_modules (45 days old -> SHOULD be detected)
    stale_nm = tmp_path / "old-web-app" / "node_modules"
    _write_blob(stale_nm / "pkg" / "index.js", 20_000)
    old_ts = time.time() - (45 * 86400)
    os.utime(stale_nm, (old_ts, old_ts))

    # 2. Fresh node_modules (today -> should NOT be detected)
    fresh_nm = tmp_path / "active-web-app" / "node_modules"
    _write_blob(fresh_nm / "pkg" / "index.js", 20_000)

    # 3. Genuine Python .venv (has pyvenv.cfg -> SHOULD be detected)
    valid_venv = tmp_path / "ml-project" / ".venv"
    _write_blob(valid_venv / "pyvenv.cfg", 200)
    _write_blob(valid_venv / "Lib" / "site-packages" / "big.bin", 30_000)

    # 4. Unrelated folder named venv without pyvenv.cfg -> should NOT be detected
    fake_venv = tmp_path / "notes" / "venv"
    _write_blob(fake_venv / "readme.txt", 10_000)

    # 5. Python __pycache__ -> SHOULD be detected
    pycache = tmp_path / "ml-project" / "src" / "__pycache__"
    _write_blob(pycache / "mod.cpython-312.pyc", 8_000)

    result = scan_disk(
        roots=[tmp_path],
        stale_days=30,
        include_system_caches=False,
        min_item_bytes=1024,
    )

    found_by_cat = {item.category: item for item in result.items}
    assert set(found_by_cat.keys()) == {"stale_node_modules", "python_venvs", "python_pycache"}
    assert len(result.items) == 3
    assert Path(found_by_cat["stale_node_modules"].path) == stale_nm.resolve()
    assert Path(found_by_cat["python_venvs"].path) == valid_venv.resolve()
    assert Path(found_by_cat["python_pycache"].path) == pycache.resolve()
    assert result.total_bytes == 20_000 + 30_200 + 8_000

    cat_keys = {c.category for c in result.categories}
    assert cat_keys == {"stale_node_modules", "python_venvs", "python_pycache"}


def test_scan_system_live_snapshot() -> None:
    snap = scan_system(top_n=5, sample_interval=0.05)
    assert snap.ram_total_gb > 0
    assert 0 <= snap.cpu_percent <= 100
    assert 5 <= snap.health_score <= 100
    assert snap.bottleneck_summary
    assert len(snap.top_processes) >= 1
    first = snap.top_processes[0]
    assert first.friendly_name
    assert first.what_it_is
