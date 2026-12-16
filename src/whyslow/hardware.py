"""Hardware Health & Thermal Diagnostics (Battery Wear, SSD SMART, CPU Frequency/Thermals)."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

BYTES_PER_GB = 1024 * 1024 * 1024


@dataclass
class BatteryHealth:
    """Laptop battery wear health and charge status."""

    present: bool
    percent_charge: float | None = None
    plugged_in: bool | None = None
    designed_capacity_mwh: int | None = None
    full_charged_capacity_mwh: int | None = None
    health_percent: float | None = None
    cycle_count: int | None = None
    verdict: str = "Desktop / No Battery"
    details: str = "No battery detected (desktop or virtual machine)."

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DiskHealth:
    """Physical SSD / HDD SMART and operational health."""

    name: str
    media_type: str
    size_gb: float | None
    health_status: str
    operational_status: str
    temperature_c: int | None = None
    wear_percent: int | None = None
    read_errors: int | None = None
    power_on_hours: int | None = None
    verdict: str = "Healthy"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CpuThermalHealth:
    """CPU clock frequency ratio and thermal throttling check."""

    current_mhz: float | None
    min_mhz: float | None
    max_mhz: float | None
    freq_ratio_percent: float | None
    cpu_load_percent: float
    temperature_c: float | None
    throttling_suspected: bool
    verdict: str
    details: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HardwareHealthReport:
    """Complete hardware health & thermal diagnostic snapshot."""

    timestamp: str
    os_name: str
    overall_status: str  # "healthy" | "warning" | "critical"
    summary: str
    battery: BatteryHealth
    disks: list[DiskHealth] = field(default_factory=list)
    cpu_thermal: CpuThermalHealth = field(
        default_factory=lambda: CpuThermalHealth(
            current_mhz=None,
            min_mhz=None,
            max_mhz=None,
            freq_ratio_percent=None,
            cpu_load_percent=0.0,
            temperature_c=None,
            throttling_suspected=False,
            verdict="Normal",
            details="CPU frequency telemetry unavailable.",
        )
    )
    duration_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "os_name": self.os_name,
            "overall_status": self.overall_status,
            "summary": self.summary,
            "battery": self.battery.to_dict(),
            "disks": [d.to_dict() for d in self.disks],
            "cpu_thermal": self.cpu_thermal.to_dict(),
            "duration_seconds": round(self.duration_seconds, 2),
        }


def _run_powershell_json(script: str, timeout: float = 6.0) -> Any:
    """Execute a short PowerShell script returning JSON; return None on any error."""
    if sys.platform != "win32":
        return None
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    raw = (proc.stdout or "").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _to_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        iv = int(value)
        return iv if iv >= 0 else None
    except (TypeError, ValueError):
        return None


def compute_battery_verdict(health_percent: float | None) -> str:
    """Classify battery wear health percentage into Excellent / Good / Degraded."""
    if health_percent is None:
        return "Unavailable"
    if health_percent >= 85.0:
        return "Excellent"
    if health_percent >= 70.0:
        return "Good"
    return "Degraded"


def _query_windows_battery_wmi() -> dict[str, Any] | None:
    """Query ROOT\\WMI BatteryStaticData, BatteryFullChargedCapacity, and BatteryCycleCount."""
    ps_script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$s = Get-CimInstance -Namespace root\\wmi -ClassName BatteryStaticData | Select-Object -First 1;"
        "$f = Get-CimInstance -Namespace root\\wmi -ClassName BatteryFullChargedCapacity | Select-Object -First 1;"
        "$c = Get-CimInstance -Namespace root\\wmi -ClassName BatteryCycleCount | Select-Object -First 1;"
        "$designed = if ($s -and $s.DesignedCapacity) { $s.DesignedCapacity } else { $null };"
        "if (-not $designed) {"
        "  $wb = Get-CimInstance -ClassName Win32_Battery | Select-Object -First 1;"
        "  if ($wb -and $wb.DesignCapacity) { $designed = $wb.DesignCapacity }"
        "};"
        "if ($designed -or $f -or $c) {"
        "  [PSCustomObject]@{"
        "    DesignedCapacity = $designed;"
        "    FullChargedCapacity = if ($f) { $f.FullChargedCapacity } else { $null };"
        "    CycleCount = if ($c) { $c.CycleCount } else { $null }"
        "  } | ConvertTo-Json -Compress"
        "}"
    )
    data = _run_powershell_json(ps_script)
    return data if isinstance(data, dict) else None


def _query_linux_battery_sysfs() -> dict[str, int | None] | None:
    """Read Linux /sys/class/power_supply/BAT* wear capacity if present."""
    power_dir = Path("/sys/class/power_supply")
    if not power_dir.is_dir():
        return None
    for bat in sorted(power_dir.glob("BAT*")):
        def _read_int(fname: str) -> int | None:
            p = bat / fname
            try:
                return int(p.read_text(encoding="utf-8").strip())
            except (OSError, ValueError):
                return None

        designed = _read_int("energy_full_design") or _read_int("charge_full_design")
        full = _read_int("energy_full") or _read_int("charge_full")
        cycles = _read_int("cycle_count")
        if designed and full:
            # Convert uWh to mWh if values are in microwatt-hours
            if designed > 1_000_000:
                designed //= 1000
                full //= 1000
            return {
                "DesignedCapacity": designed,
                "FullChargedCapacity": full,
                "CycleCount": cycles,
            }
    return None


def check_battery_health() -> BatteryHealth:
    """Inspect laptop battery wear health, charge level, and cycle count."""
    try:
        sb = psutil.sensors_battery()
    except (AttributeError, OSError, NotImplementedError):
        sb = None

    wmi_data: dict[str, Any] | None = None
    if sys.platform == "win32":
        wmi_data = _query_windows_battery_wmi()
    elif sys.platform.startswith("linux"):
        wmi_data = _query_linux_battery_sysfs()

    if sb is None and not wmi_data:
        return BatteryHealth(
            present=False,
            verdict="Desktop / No Battery",
            details="No battery detected (desktop PC or virtual machine).",
        )

    percent_charge = round(float(sb.percent), 1) if sb and sb.percent is not None else None
    plugged_in = bool(sb.power_plugged) if sb and sb.power_plugged is not None else None

    designed = _to_int(wmi_data.get("DesignedCapacity")) if wmi_data else None
    full = _to_int(wmi_data.get("FullChargedCapacity")) if wmi_data else None
    cycles = _to_int(wmi_data.get("CycleCount")) if wmi_data else None
    if cycles == 0:
        # Many Windows ACPI drivers report 0 when cycle count is unsupported
        cycles = None

    health_pct: float | None = None
    if designed and full and designed > 0:
        health_pct = round((full / designed) * 100.0, 1)

    verdict = compute_battery_verdict(health_pct)

    parts: list[str] = []
    if health_pct is not None and designed and full:
        parts.append(f"{health_pct:.1f}% of original design capacity ({full:,} / {designed:,} mWh)")
    elif full:
        parts.append(f"Full charge capacity: {full:,} mWh (design capacity not exposed by ACPI)")
    else:
        parts.append("Battery detected, but wear capacity telemetry requires WMI/ACPI access")
    if cycles is not None:
        parts.append(f"{cycles} cycles")
    if percent_charge is not None:
        plug_str = "plugged in" if plugged_in else "on battery"
        parts.append(f"currently {percent_charge:.0f}% ({plug_str})")

    return BatteryHealth(
        present=True,
        percent_charge=percent_charge,
        plugged_in=plugged_in,
        designed_capacity_mwh=designed,
        full_charged_capacity_mwh=full,
        health_percent=health_pct,
        cycle_count=cycles,
        verdict=verdict,
        details=" · ".join(parts),
    )


def classify_disk_verdict(
    health_status: str,
    temperature_c: int | None,
    wear_percent: int | None,
    read_errors: int | None,
) -> str:
    """Compute a plain-English verdict for a physical SSD/HDD."""
    hs = (health_status or "").strip().lower()
    if hs == "unhealthy" or (wear_percent is not None and wear_percent >= 90) or (
        temperature_c is not None and temperature_c >= 70
    ):
        return "Critical"
    if (
        hs == "warning"
        or (wear_percent is not None and wear_percent >= 75)
        or (temperature_c is not None and temperature_c >= 60)
        or (read_errors is not None and read_errors > 0)
    ):
        return "Warning"
    if hs == "healthy":
        return "Healthy"
    return "Unknown"


def check_disk_health() -> list[DiskHealth]:
    """Query physical SSD/HDD SMART health on Windows (with graceful non-admin & cross-OS fallback)."""
    if sys.platform != "win32":
        return []

    ps_script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$disks = @(Get-PhysicalDisk | ForEach-Object {"
        "  $rel = $null;"
        "  try { $rel = $_ | Get-StorageReliabilityCounter -ErrorAction Stop } catch { $rel = $null };"
        "  [PSCustomObject]@{"
        "    FriendlyName = $_.FriendlyName;"
        "    MediaType = [string]$_.MediaType;"
        "    HealthStatus = [string]$_.HealthStatus;"
        "    OperationalStatus = ([string]($_.OperationalStatus -join ', '));"
        "    Size = $_.Size;"
        "    Temperature = if ($rel) { $rel.Temperature } else { $null };"
        "    Wear = if ($rel) { $rel.Wear } else { $null };"
        "    ReadErrorsTotal = if ($rel) { $rel.ReadErrorsTotal } else { $null };"
        "    PowerOnHours = if ($rel) { $rel.PowerOnHours } else { $null }"
        "  }"
        "});"
        "if ($disks.Count -gt 0) { $disks | ConvertTo-Json -Compress }"
    )
    raw = _run_powershell_json(ps_script)
    if raw is None:
        return []

    records = raw if isinstance(raw, list) else [raw]
    results: list[DiskHealth] = []
    for rec in records:
        if not isinstance(rec, dict):
            continue
        name = str(rec.get("FriendlyName") or "Physical Disk").strip()
        media_type = str(rec.get("MediaType") or "Unknown").strip()
        health_status = str(rec.get("HealthStatus") or "Unknown").strip()
        op_status = str(rec.get("OperationalStatus") or "Unknown").strip()
        size_bytes = _to_int(rec.get("Size"))
        size_gb = round(size_bytes / BYTES_PER_GB, 1) if size_bytes else None

        temp_c = _to_int(rec.get("Temperature"))
        if temp_c == 0:
            temp_c = None
        wear = _to_int(rec.get("Wear"))
        read_errors = _to_int(rec.get("ReadErrorsTotal"))
        power_on_hours = _to_int(rec.get("PowerOnHours"))

        verdict = classify_disk_verdict(health_status, temp_c, wear, read_errors)
        results.append(
            DiskHealth(
                name=name,
                media_type=media_type,
                size_gb=size_gb,
                health_status=health_status,
                operational_status=op_status,
                temperature_c=temp_c,
                wear_percent=wear,
                read_errors=read_errors,
                power_on_hours=power_on_hours,
                verdict=verdict,
            )
        )
    return results


def _read_cpu_temperature_c() -> float | None:
    """Return highest CPU/package sensor temperature in Celsius if available via psutil."""
    sensors_fn = getattr(psutil, "sensors_temperatures", None)
    if not callable(sensors_fn):
        return None
    try:
        temps = sensors_fn(fahrenheit=False)
    except (OSError, NotImplementedError, RuntimeError):
        return None
    if not temps:
        return None

    preferred_keys = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz", "package")
    candidates: list[float] = []
    for key in preferred_keys:
        for entry in temps.get(key, []):
            if getattr(entry, "current", None) is not None and entry.current > 0:
                candidates.append(float(entry.current))
    if not candidates:
        for entries in temps.values():
            for entry in entries:
                if getattr(entry, "current", None) is not None and entry.current > 0:
                    candidates.append(float(entry.current))
    return round(max(candidates), 1) if candidates else None


def check_cpu_thermal(sample_interval: float = 0.1) -> CpuThermalHealth:
    """Check CPU frequency scaling ratio under load and thermal sensor readings."""
    cpu_load = round(float(psutil.cpu_percent(interval=max(0.05, sample_interval))), 1)
    try:
        freq = psutil.cpu_freq()
    except (OSError, NotImplementedError, RuntimeError):
        freq = None

    current_mhz = round(float(freq.current), 0) if freq and freq.current else None
    min_mhz = round(float(freq.min), 0) if freq and freq.min else None
    max_mhz = round(float(freq.max), 0) if freq and freq.max else None

    freq_ratio: float | None = None
    if current_mhz is not None and max_mhz and max_mhz > 0:
        freq_ratio = round((current_mhz / max_mhz) * 100.0, 1)

    temp_c = _read_cpu_temperature_c()

    throttling = False
    if temp_c is not None and temp_c >= 90.0:
        throttling = True
    elif cpu_load >= 60.0 and freq_ratio is not None and freq_ratio < 65.0:
        throttling = True

    if throttling:
        verdict = "Throttling Suspected"
        if temp_c is not None and temp_c >= 90.0:
            details = f"CPU temperature is high ({temp_c:.1f}°C) — thermal throttling likely. Check vents and fan airflow."
        else:
            details = (
                f"CPU is under load ({cpu_load:.0f}%) but clocked at only {freq_ratio:.0f}% of max "
                f"({current_mhz:.0f}/{max_mhz:.0f} MHz) — thermal or power throttling suspected."
            )
    elif temp_c is not None and temp_c >= 80.0:
        verdict = "Warm"
        details = f"CPU temperature is elevated ({temp_c:.1f}°C) at {cpu_load:.0f}% load."
    else:
        verdict = "Normal"
        if current_mhz is not None and max_mhz:
            temp_note = f" · {temp_c:.1f}°C" if temp_c is not None else ""
            details = (
                f"Running at {current_mhz:,.0f} / {max_mhz:,.0f} MHz ({freq_ratio:.0f}% of max) "
                f"under {cpu_load:.0f}% load{temp_note}."
            )
        else:
            details = f"CPU load is {cpu_load:.0f}%; frequency/temperature sensors not exposed on this host."

    return CpuThermalHealth(
        current_mhz=current_mhz,
        min_mhz=min_mhz,
        max_mhz=max_mhz,
        freq_ratio_percent=freq_ratio,
        cpu_load_percent=cpu_load,
        temperature_c=temp_c,
        throttling_suspected=throttling,
        verdict=verdict,
        details=details,
    )


def run_hardware_health_check(sample_interval: float = 0.1) -> HardwareHealthReport:
    """Run full Battery Wear, SSD SMART, and CPU Thermal/Frequency diagnostics."""
    start = time.perf_counter()

    battery = check_battery_health()
    disks = check_disk_health()
    cpu_thermal = check_cpu_thermal(sample_interval=sample_interval)

    issues: list[str] = []
    overall = "healthy"

    if battery.present and battery.verdict == "Degraded":
        overall = "warning"
        issues.append(f"battery wear is degraded ({battery.health_percent:.1f}%)")

    for d in disks:
        if d.verdict == "Critical":
            overall = "critical"
            issues.append(f"disk '{d.name}' reports critical health ({d.health_status})")
        elif d.verdict == "Warning":
            if overall != "critical":
                overall = "warning"
            issues.append(f"disk '{d.name}' has a health/thermal warning")

    if cpu_thermal.throttling_suspected:
        if overall != "critical":
            overall = "warning"
        issues.append("CPU thermal/frequency throttling suspected")

    if not issues:
        parts: list[str] = ["Hardware health looks solid"]
        if battery.present and battery.health_percent is not None:
            parts.append(f"battery at {battery.health_percent:.1f}% ({battery.verdict})")
        if disks:
            healthy_cnt = sum(1 for d in disks if d.verdict == "Healthy")
            parts.append(f"{healthy_cnt}/{len(disks)} physical disk(s) healthy")
        parts.append(f"CPU clocks {cpu_thermal.verdict.lower()}")
        summary = " — ".join([parts[0], ", ".join(parts[1:])]) + "."
    else:
        summary = "Attention needed: " + "; ".join(issues) + "."

    return HardwareHealthReport(
        timestamp=datetime.now(timezone.utc).isoformat(),
        os_name=f"{platform.system()} {platform.release()}",
        overall_status=overall,
        summary=summary,
        battery=battery,
        disks=disks,
        cpu_thermal=cpu_thermal,
        duration_seconds=time.perf_counter() - start,
    )
