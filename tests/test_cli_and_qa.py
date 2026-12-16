"""QA, Power-User, and Beginner CLI tests (CP437/CP1252 safety, JSON output, quick mode)."""

from __future__ import annotations

import io
import json
from pathlib import Path

from rich.console import Console
from typer.testing import CliRunner

from whyslow import __version__
from whyslow.cli import app
from whyslow.hardware import BatteryHealth, CpuThermalHealth, DiskHealth, HardwareHealthReport
from whyslow.network import DnsProbe, NetworkDiagnostics, PingProbe, build_network_verdict
from whyslow.scanner import CategorySummary, DiskItem, DiskScanResult, ProcessHog, SystemSnapshot
from whyslow.snapshots import load_snapshot
from whyslow.ui import (
    render_disk_report,
    render_hardware_report,
    render_network_report,
    render_quick_summary,
    render_system_report,
)

runner = CliRunner()


class _StrictCP437Buffer(io.StringIO):
    """Simulates a legacy Windows CP437 console that raises UnicodeEncodeError on non-CP437 chars."""

    @property
    def encoding(self) -> str:
        return "cp437"

    def write(self, s: str) -> int:
        s.encode("cp437")  # raises UnicodeEncodeError if any unencodable char slips through
        return super().write(s)


def test_ui_renders_cleanly_on_cp437_and_with_markup_brackets() -> None:
    buf = _StrictCP437Buffer()
    c = Console(file=buf, force_terminal=False, width=100, legacy_windows=False)

    snap = SystemSnapshot(
        timestamp="2026-12-16T18:00:00+00:00",
        hostname="PC-[TEST]",
        os_name="Windows 11",
        cpu_percent=15.0,
        cpu_cores_logical=8,
        ram_total_gb=16.0,
        ram_used_gb=8.0,
        ram_available_gb=8.0,
        ram_percent=50.0,
        disk_mount="C:\\",
        disk_total_gb=500.0,
        disk_used_gb=250.0,
        disk_free_gb=250.0,
        disk_percent=50.0,
        uptime_hours=4.0,
        health_score=92,
        health_status="Healthy",
        bottleneck_summary="Running smoothly — no bottlenecks · [ok].",
        top_processes=[
            ProcessHog(
                name="app[1].exe",
                friendly_name="My [App]",
                category="Application",
                instances=1,
                cpu_percent=2.0,
                memory_mb=512.0,
                memory_percent=3.1,
                safety="safe",
                what_it_is="Test app — uses memory · 45°C.",
                why_hungry="Active tabs…",
                action_tip="Close unused tabs.",
                pids=[123],
            )
        ],
    )
    disk = DiskScanResult(
        scanned_roots=["C:\\Projects\\[archive]"],
        stale_days=30,
        duration_seconds=0.1,
        items=[
            DiskItem(
                path="C:\\Projects\\[archive]\\node_modules",
                category="stale_node_modules",
                size_bytes=50 * 1024 * 1024,
                age_days=45.0,
                safety="safe",
                reason="Untouched — 45d",
            )
        ],
        categories=[
            CategorySummary(
                category="stale_node_modules",
                label="Stale node_modules",
                safety="safe",
                description="Old JS packages — safe to remove.",
                item_count=1,
                total_bytes=50 * 1024 * 1024,
            )
        ],
    )
    net = NetworkDiagnostics(
        timestamp="2026-12-16T18:00:00+00:00",
        verdict="Internet looks healthy — 18ms ping.",
        status="healthy",
        pings=[PingProbe("1.1.1.1", "Cloudflare", 18.0, True)],
        dns_probes=[DnsProbe("System Default", "System DNS", 22.0, True)],
    )
    hw = HardwareHealthReport(
        timestamp="2026-12-16T18:00:00+00:00",
        os_name="Windows 11",
        overall_status="healthy",
        summary="Hardware health looks solid — 1/1 disk healthy · 42°C.",
        battery=BatteryHealth(present=True, verdict="Good", details="80% · 120 cycles"),
        disks=[
            DiskHealth(
                name="NVMe [0]",
                media_type="SSD",
                size_gb=512.0,
                health_status="Healthy",
                operational_status="OK",
                temperature_c=42,
            )
        ],
        cpu_thermal=CpuThermalHealth(
            current_mhz=2400.0,
            min_mhz=800.0,
            max_mhz=3200.0,
            freq_ratio_percent=75.0,
            cpu_load_percent=12.0,
            temperature_c=50.0,
            throttling_suspected=False,
            verdict="Normal",
            details="2,400 MHz · 50.0°C",
        ),
    )

    render_system_report(snap, target_console=c)
    render_disk_report(disk, target_console=c)
    render_network_report(net, target_console=c)
    render_hardware_report(hw, target_console=c)
    render_quick_summary(snap, disk, target_console=c)

    rendered = buf.getvalue()
    assert "Your PC health is 92/100" in rendered
    assert "whyslow clean --apply" in rendered


def test_cli_version_help_and_json_commands() -> None:
    ver = runner.invoke(app, ["--version"])
    assert ver.exit_code == 0
    assert __version__ in ver.stdout

    hlp = runner.invoke(app, ["--help"])
    assert hlp.exit_code == 0
    assert "whyslow quick" in hlp.stdout
    assert "whyslow report --open" in hlp.stdout

    quick_res = runner.invoke(app, ["quick", "--no-disk"])
    assert quick_res.exit_code == 0
    flat_quick = " ".join(quick_res.stdout.split())
    assert "Your PC health is" in flat_quick
    assert "--apply" in flat_quick

    quick_json = runner.invoke(app, ["quick", "--no-disk", "--json"])
    assert quick_json.exit_code == 0
    parsed_quick = json.loads(quick_json.stdout)
    assert "health_score" in parsed_quick
    assert "top_memory_apps" in parsed_quick

    scan_json = runner.invoke(app, ["scan", "--no-disk", "--json"])
    assert scan_json.exit_code == 0
    parsed_scan = json.loads(scan_json.stdout)
    assert "system" in parsed_scan

    startup_json = runner.invoke(app, ["startup", "--json"])
    assert startup_json.exit_code == 0
    parsed_startup = json.loads(startup_json.stdout)
    assert "items" in parsed_startup


def test_snapshot_path_traversal_rejected(tmp_path: Path) -> None:
    assert load_snapshot("../../etc/passwd", snapshots_dir=tmp_path) is None
    assert load_snapshot("..\\secret", snapshots_dir=tmp_path) is None


def test_network_verdict_ping_blocked_but_dns_ok() -> None:
    verdict, status = build_network_verdict(
        pings=[PingProbe("1.1.1.1", "Cloudflare", None, False, "Timed out")],
        dns_probes=[DnsProbe("System Default", "System DNS", 35.0, True)],
    )
    assert status == "warning"
    assert "firewall or VPN" in verdict
