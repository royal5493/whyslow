"""Unit tests for Hardware Health & Thermal Diagnostics."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from whyslow.hardware import (
    check_battery_health,
    check_cpu_thermal,
    check_disk_health,
    classify_disk_verdict,
    compute_battery_verdict,
    run_hardware_health_check,
)


def test_battery_verdict_thresholds() -> None:
    assert compute_battery_verdict(92.5) == "Excellent"
    assert compute_battery_verdict(85.0) == "Excellent"
    assert compute_battery_verdict(78.2) == "Good"
    assert compute_battery_verdict(64.0) == "Degraded"
    assert compute_battery_verdict(None) == "Unavailable"


def test_disk_verdict_classification() -> None:
    assert classify_disk_verdict("Healthy", 38, 12, 0) == "Healthy"
    assert classify_disk_verdict("Warning", 45, 20, 0) == "Warning"
    assert classify_disk_verdict("Healthy", 63, 20, 0) == "Warning"
    assert classify_disk_verdict("Healthy", 40, 80, 0) == "Warning"
    assert classify_disk_verdict("Healthy", 40, 10, 3) == "Warning"
    assert classify_disk_verdict("Unhealthy", 40, 10, 0) == "Critical"
    assert classify_disk_verdict("Healthy", 72, 10, 0) == "Critical"
    assert classify_disk_verdict("Healthy", 40, 95, 0) == "Critical"


def test_check_battery_health_windows_wmi_mocked() -> None:
    fake_sb = SimpleNamespace(percent=82.0, power_plugged=True)
    fake_wmi = {
        "DesignedCapacity": 50000,
        "FullChargedCapacity": 44700,
        "CycleCount": 142,
    }
    with (
        patch("whyslow.hardware.sys.platform", "win32"),
        patch("whyslow.hardware.psutil.sensors_battery", return_value=fake_sb),
        patch("whyslow.hardware._query_windows_battery_wmi", return_value=fake_wmi),
    ):
        bat = check_battery_health()

    assert bat.present is True
    assert bat.health_percent == 89.4
    assert bat.cycle_count == 142
    assert bat.verdict == "Excellent"
    assert "89.4%" in bat.details


def test_check_battery_health_desktop_fallback() -> None:
    with (
        patch("whyslow.hardware.sys.platform", "win32"),
        patch("whyslow.hardware.psutil.sensors_battery", return_value=None),
        patch("whyslow.hardware._query_windows_battery_wmi", return_value=None),
    ):
        bat = check_battery_health()

    assert bat.present is False
    assert bat.verdict == "Desktop / No Battery"


def test_check_disk_health_windows_non_admin_fallback() -> None:
    fake_disks = [
        {
            "FriendlyName": "Samsung SSD 980 PRO 1TB",
            "MediaType": "SSD",
            "HealthStatus": "Healthy",
            "OperationalStatus": "OK",
            "Size": 1000 * 1024 * 1024 * 1024,
            "Temperature": None,
            "Wear": None,
            "ReadErrorsTotal": None,
            "PowerOnHours": None,
        }
    ]
    with (
        patch("whyslow.hardware.sys.platform", "win32"),
        patch("whyslow.hardware._run_powershell_json", return_value=fake_disks),
    ):
        disks = check_disk_health()

    assert len(disks) == 1
    assert disks[0].name == "Samsung SSD 980 PRO 1TB"
    assert disks[0].media_type == "SSD"
    assert disks[0].verdict == "Healthy"
    assert disks[0].temperature_c is None


def test_check_cpu_thermal_throttling_detection() -> None:
    fake_freq = SimpleNamespace(current=1400.0, min=800.0, max=3200.0)
    with (
        patch("whyslow.hardware.psutil.cpu_percent", return_value=85.0),
        patch("whyslow.hardware.psutil.cpu_freq", return_value=fake_freq),
        patch("whyslow.hardware._read_cpu_temperature_c", return_value=None),
    ):
        cpu = check_cpu_thermal(sample_interval=0.05)

    assert cpu.throttling_suspected is True
    assert cpu.verdict == "Throttling Suspected"
    assert cpu.freq_ratio_percent == 43.8


def test_live_hardware_health_check_smoke() -> None:
    report = run_hardware_health_check(sample_interval=0.05)
    assert report.overall_status in ("healthy", "warning", "critical")
    assert report.summary
    data = report.to_dict()
    assert "battery" in data
    assert "disks" in data
    assert "cpu_thermal" in data
