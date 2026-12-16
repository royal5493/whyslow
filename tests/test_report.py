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


def test_render_v2_report_includes_startup_and_network_cards() -> None:
    from whyslow.network import DnsProbe, NetworkDiagnostics, NetworkProcess, PingProbe
    from whyslow.startup import StartupAuditResult, StartupItem

    snap = _sample_snapshot()
    disk = _sample_disk()
    startup = StartupAuditResult(
        items=[
            StartupItem(
                name="Spotify",
                command=r'"C:\Spotify\Spotify.exe"',
                source="HKCU Run",
                scope="user",
                can_disable=True,
                friendly_name="Spotify Desktop",
                description="Music client auto-starting at login.",
                safety="Safe to Disable",
                impact="High",
            )
        ],
        high_impact_count=1,
        safe_to_disable_count=1,
        summary="Found 1 startup item(s): 1 High-impact and 1 safely disableable.",
    )
    network = NetworkDiagnostics(
        timestamp="2026-12-16T17:30:00+00:00",
        verdict="Internet & DNS look healthy (18ms ping, 22ms DNS).",
        status="healthy",
        pings=[PingProbe("1.1.1.1", "Cloudflare (1.1.1.1)", 18.0, True)],
        dns_probes=[DnsProbe("System Default", "System Default DNS", 22.0, True)],
        download_kbps=125.0,
        upload_kbps=40.0,
        active_processes=[NetworkProcess("chrome.exe", "Google Chrome", 2, 10, 6)],
        duration_seconds=0.65,
    )

    html_doc = render_html_report(snap, disk, startup, network)
    assert "Startup Impact Auditor" in html_doc
    assert "Spotify Desktop" in html_doc
    assert "1-Click Network Doctor" in html_doc
    assert "Internet &amp; DNS look healthy (18ms ping, 22ms DNS)." in html_doc
    assert "125.0 KB/s" in html_doc


def test_render_v3_report_includes_hardware_health_card() -> None:
    from whyslow.hardware import BatteryHealth, CpuThermalHealth, DiskHealth, HardwareHealthReport

    snap = _sample_snapshot()
    disk = _sample_disk()
    hw = HardwareHealthReport(
        timestamp="2026-12-16T17:30:00+00:00",
        os_name="Windows 11",
        overall_status="healthy",
        summary="Hardware health looks solid — battery at 89.4% (Excellent), 1/1 physical disk(s) healthy, CPU clocks normal.",
        battery=BatteryHealth(
            present=True,
            percent_charge=80.0,
            plugged_in=True,
            designed_capacity_mwh=50000,
            full_charged_capacity_mwh=44700,
            health_percent=89.4,
            cycle_count=120,
            verdict="Excellent",
            details="89.4% of original design capacity (44,700 / 50,000 mWh)",
        ),
        disks=[
            DiskHealth(
                name="NVMe Samsung 990 PRO",
                media_type="SSD",
                size_gb=1000.0,
                health_status="Healthy",
                operational_status="OK",
                temperature_c=41,
                wear_percent=4,
                read_errors=0,
                power_on_hours=950,
                verdict="Healthy",
            )
        ],
        cpu_thermal=CpuThermalHealth(
            current_mhz=2800.0,
            min_mhz=800.0,
            max_mhz=3200.0,
            freq_ratio_percent=87.5,
            cpu_load_percent=22.0,
            temperature_c=58.0,
            throttling_suspected=False,
            verdict="Normal",
            details="Running at 2,800 / 3,200 MHz (88% of max) under 22% load · 58.0°C.",
        ),
        duration_seconds=0.35,
    )

    html_doc = render_html_report(snap, disk, hardware=hw)
    assert "Hardware Health &amp; Thermals" in html_doc
    assert "89.4%" in html_doc
    assert "NVMe Samsung 990 PRO" in html_doc
    assert "2,800 MHz" in html_doc
    assert "What Do These Terms Mean?" in html_doc
    assert "SSD SMART" in html_doc
    assert "Startup Items" in html_doc


def test_report_html_escapes_untrusted_strings() -> None:
    from whyslow.hardware import BatteryHealth, CpuThermalHealth, DiskHealth, HardwareHealthReport
    from whyslow.startup import StartupAuditResult, StartupItem

    xss = '<script>alert("xss")</script>'
    snap = _sample_snapshot()
    snap.hostname = f"HOST-{xss}"
    snap.top_processes[0].name = f"evil_{xss}.exe"
    snap.top_processes[0].friendly_name = f"Evil {xss}"

    disk = _sample_disk()
    disk.items[0].path = f"C:\\Projects\\{xss}\\node_modules"

    startup = StartupAuditResult(
        items=[
            StartupItem(
                name=f"App_{xss}",
                command=f'"{xss}"',
                source="HKCU Run",
                scope="user",
                can_disable=True,
                friendly_name=f"Friendly {xss}",
                description=f"Desc {xss}",
                safety="Safe to Disable",
                impact="High",
            )
        ],
        high_impact_count=1,
        safe_to_disable_count=1,
        summary=f"Summary {xss}",
    )
    hw = HardwareHealthReport(
        timestamp="2026-12-16T17:30:00+00:00",
        os_name="Windows 11",
        overall_status="healthy",
        summary=f"HW {xss}",
        battery=BatteryHealth(present=False, details=f"Bat {xss}"),
        disks=[
            DiskHealth(
                name=f"Drive {xss}",
                media_type="SSD",
                size_gb=512.0,
                health_status="Healthy",
                operational_status="OK",
            )
        ],
        cpu_thermal=CpuThermalHealth(
            current_mhz=2000.0,
            min_mhz=800.0,
            max_mhz=3000.0,
            freq_ratio_percent=66.7,
            cpu_load_percent=10.0,
            temperature_c=45.0,
            throttling_suspected=False,
            verdict="Normal",
            details=f"CPU {xss}",
        ),
    )

    html_doc = render_html_report(snap, disk, startup=startup, hardware=hw)
    assert "<script>alert(" not in html_doc
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html_doc
