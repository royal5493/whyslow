"""Unit tests for the Liquid Glass transparent HTML diagnostic report generator."""

from __future__ import annotations

from pathlib import Path

from whyslow.report import render_html_report, write_html_report
from whyslow.scanner import CategorySummary, DiskItem, DiskScanResult, ProcessHog, SystemSnapshot


def _sample_snapshot() -> SystemSnapshot:
    return SystemSnapshot(
        timestamp="2026-12-16T17:30:00+00:00",
        hostname="TEST-WORKSTATION",
        os_name="Windows 11",
        cpu_percent=32.5,
        cpu_cores_logical=16,
        ram_total_gb=32.0,
        ram_used_gb=24.5,
        ram_available_gb=7.5,
        ram_percent=76.6,
        disk_mount="C:\\",
        disk_total_gb=512.0,
        disk_used_gb=410.0,
        disk_free_gb=102.0,
        disk_percent=80.1,
        uptime_hours=12.4,
        health_score=74,
        health_status="Moderate Load",
        bottleneck_summary="Main bottleneck: RAM usage is elevated (77% used) — primarily driven by WSL 2 Linux Virtual Machine.",
        top_processes=[
            ProcessHog(
                name="vmmemWSL",
                friendly_name="WSL 2 Linux Virtual Machine",
                category="Container / VM",
                instances=1,
                cpu_percent=4.5,
                memory_mb=6144.0,
                memory_percent=19.2,
                safety="safe",
                what_it_is="Linux VM powering WSL 2 and Docker Desktop.",
                why_hungry="Caches Linux files in RAM.",
                action_tip="Run `wsl --shutdown` to reclaim RAM.",
                pids=[4040],
            )
        ],
    )


def _sample_disk() -> DiskScanResult:
    item = DiskItem(
        path="C:\\Projects\\old-app\\node_modules",
        category="stale_node_modules",
        size_bytes=2 * 1024 * 1024 * 1024,
        age_days=60.0,
        safety="safe",
        reason="Untouched for 60 days",
    )
    cat = CategorySummary(
        category="stale_node_modules",
        label="Stale node_modules",
        safety="safe",
        description="Old JS dependencies.",
        item_count=1,
        total_bytes=item.size_bytes,
    )
    return DiskScanResult(
        scanned_roots=["C:\\Projects"],
        stale_days=30,
        duration_seconds=0.42,
        items=[item],
        categories=[cat],
    )


def test_render_and_write_liquid_glass_html_report(tmp_path: Path) -> None:
    snap = _sample_snapshot()
    disk = _sample_disk()

    html_doc = render_html_report(snap, disk)
    assert "<!DOCTYPE html>" in html_doc
    assert "backdrop-filter: blur(24px)" in html_doc
    assert "TEST-WORKSTATION" in html_doc
    assert "WSL 2 Linux Virtual Machine" in html_doc
    assert "Safe to Close" in html_doc
    assert "2.00 GB" in html_doc
    assert "whyslow clean --apply -c stale_node_modules" in html_doc

    out_file = write_html_report(tmp_path / "whyslow_report.html", snap, disk)
    assert out_file.is_file()
    assert out_file.stat().st_size > 4000
