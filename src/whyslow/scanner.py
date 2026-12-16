"""Live system bottleneck diagnostics and deep developer/laptop disk space scanner."""

from __future__ import annotations

import os
import platform
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import psutil

from whyslow.knowledge import ProcessInfo, explain_process, normalize_process_name
from whyslow.rules_loader import load_cache_rules, resolve_system_cache_targets

BYTES_PER_MB = 1024 * 1024
BYTES_PER_GB = 1024 * 1024 * 1024


def _load_disk_categories() -> dict[str, tuple[str, str, str]]:
    """Build `(display_label, safety_note, description)` map from YAML cache rules."""
    cat_rules, _ = load_cache_rules()
    return {
        key: (rule.label, rule.safety, rule.description)
        for key, rule in cat_rules.items()
    }


# Categories metadata: (display_label, safety_note, description) loaded from rules/caches.yaml + user rules.
DISK_CATEGORIES: dict[str, tuple[str, str, str]] = _load_disk_categories()

# Directories skipped during recursive project scanning to stay fast and safe.
SKIP_WALK_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "appdata",
        "application data",
        "local settings",
        "windows",
        "program files",
        "program files (x86)",
        "programdata",
        "$recycle.bin",
        "system volume information",
        "onedrive",
        "cookies",
        "nethood",
        "printhood",
        "recent",
        "sendto",
        "start menu",
        "templates",
        "intel",
        "amd",
        "nvidia",
        "library",
        "pictures",
        "music",
        "videos",
    }
)


def format_bytes(num_bytes: int | float) -> str:
    """Format byte counts into crisp human-readable units."""
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            if unit in ("B", "KB"):
                return f"{value:.0f} {unit}"
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{value:.2f} TB"


@dataclass
class ProcessHog:
    """Aggregated resource usage + plain-English explanation for a process group."""

    name: str
    friendly_name: str
    category: str
    instances: int
    cpu_percent: float
    memory_mb: float
    memory_percent: float
    safety: str
    what_it_is: str
    why_hungry: str
    action_tip: str
    pids: list[int] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SystemSnapshot:
    """Point-in-time live CPU, RAM, Disk, and top bottleneck processes."""

    timestamp: str
    hostname: str
    os_name: str
    cpu_percent: float
    cpu_cores_logical: int
    ram_total_gb: float
    ram_used_gb: float
    ram_available_gb: float
    ram_percent: float
    disk_mount: str
    disk_total_gb: float
    disk_used_gb: float
    disk_free_gb: float
    disk_percent: float
    uptime_hours: float
    health_score: int
    health_status: str
    bottleneck_summary: str
    top_processes: list[ProcessHog] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            **{k: v for k, v in asdict(self).items() if k != "top_processes"},
            "top_processes": [p.to_dict() for p in self.top_processes],
        }


@dataclass
class DiskItem:
    """A single reclaimable folder or cache target discovered on disk."""

    path: str
    category: str
    size_bytes: int
    age_days: float
    safety: str
    reason: str
    clear_contents_only: bool = False

    @property
    def size_human(self) -> str:
        return format_bytes(self.size_bytes)

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "category": self.category,
            "size_bytes": self.size_bytes,
            "size_human": self.size_human,
            "age_days": round(self.age_days, 1),
            "safety": self.safety,
            "reason": self.reason,
            "clear_contents_only": self.clear_contents_only,
        }


@dataclass
class CategorySummary:
    """Aggregated recoverable space for a single disk category."""

    category: str
    label: str
    safety: str
    description: str
    item_count: int
    total_bytes: int

    @property
    def size_human(self) -> str:
        return format_bytes(self.total_bytes)

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "label": self.label,
            "safety": self.safety,
            "description": self.description,
            "item_count": self.item_count,
            "total_bytes": self.total_bytes,
            "size_human": self.size_human,
        }


@dataclass
class DiskScanResult:
    """Complete result of a deep disk space scan."""

    scanned_roots: list[str]
    stale_days: int
    duration_seconds: float
    items: list[DiskItem] = field(default_factory=list)
    categories: list[CategorySummary] = field(default_factory=list)

    @property
    def total_bytes(self) -> int:
        return sum(item.size_bytes for item in self.items)

    @property
    def total_human(self) -> str:
        return format_bytes(self.total_bytes)

    def to_dict(self) -> dict:
        return {
            "scanned_roots": self.scanned_roots,
            "stale_days": self.stale_days,
            "duration_seconds": round(self.duration_seconds, 2),
            "total_bytes": self.total_bytes,
            "total_human": self.total_human,
            "categories": [c.to_dict() for c in self.categories],
            "items": [i.to_dict() for i in self.items],
        }


def _compute_health(cpu_pct: float, ram_pct: float, disk_pct: float) -> tuple[int, str]:
    """Compute a 0-100 PC health score and label from CPU, RAM, and Disk pressure."""
    penalty = 0.0
    if cpu_pct > 50:
        penalty += (cpu_pct - 50) * 0.65
    if ram_pct > 65:
        penalty += (ram_pct - 65) * 1.15
    if disk_pct > 80:
        penalty += (disk_pct - 80) * 1.4

    score = max(5, min(100, int(round(100 - penalty))))
    if score >= 80:
        return score, "Healthy"
    if score >= 55:
        return score, "Moderate Load"
    return score, "Sluggish / Strained"


def _build_bottleneck_summary(
    cpu_pct: float,
    ram_pct: float,
    disk_pct: float,
    top_processes: list[ProcessHog],
) -> str:
    """Create a 1-2 sentence plain-English diagnosis of what is slowing the PC down."""
    pressures: list[str] = []
    if ram_pct >= 80:
        pressures.append(f"RAM is tight ({ram_pct:.0f}% used)")
    elif ram_pct >= 70:
        pressures.append(f"RAM usage is elevated ({ram_pct:.0f}% used)")

    if cpu_pct >= 75:
        pressures.append(f"CPU is heavily loaded ({cpu_pct:.0f}%)")
    elif cpu_pct >= 45:
        pressures.append(f"CPU is moderately busy ({cpu_pct:.0f}%)")

    if disk_pct >= 90:
        pressures.append(f"primary drive is nearly full ({disk_pct:.0f}% used)")
    elif disk_pct >= 80:
        pressures.append(f"primary drive space is getting low ({disk_pct:.0f}% used)")

    top_names = [p.friendly_name for p in top_processes[:3] if p.memory_mb >= 50 or p.cpu_percent >= 5]

    if not pressures:
        if top_names:
            return (
                f"Your system is running smoothly right now. Largest active memory users are "
                f"{', '.join(top_names[:2])}."
            )
        return "Your system is running smoothly with plenty of CPU, RAM, and disk headroom."

    lead = " and ".join(pressures)
    if top_names:
        return f"Main bottleneck: {lead} — primarily driven by {', '.join(top_names)}."
    return f"Main bottleneck: {lead}."


def scan_system(top_n: int = 10, sample_interval: float = 0.25) -> SystemSnapshot:
    """Inspect live CPU, RAM, Disk, and top resource-hogging processes in plain English."""
    logical_cores = psutil.cpu_count(logical=True) or 1

    # Prime per-process CPU counters before sampling
    procs: list[psutil.Process] = []
    for proc in psutil.process_iter(attrs=["pid", "name"]):
        try:
            proc.cpu_percent(interval=None)
            procs.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    # Measure overall CPU over the sample interval
    cpu_pct = psutil.cpu_percent(interval=max(0.05, sample_interval))
    vm = psutil.virtual_memory()

    # Primary disk mount
    disk_mount = os.environ.get("SystemDrive", "C:") + "\\" if os.name == "nt" else "/"
    try:
        du = psutil.disk_usage(disk_mount)
    except OSError:
        disk_mount = str(Path.home())
        du = psutil.disk_usage(disk_mount)

    # Aggregate processes by normalized name
    grouped: dict[str, dict] = {}
    for proc in procs:
        try:
            name = proc.name() or "unknown"
            norm = normalize_process_name(name)
            if norm in ("system idle process", "idle"):
                continue
            mem_info = proc.memory_info()
            raw_cpu = proc.cpu_percent(interval=None)
            # Normalize multi-core CPU % to 0-100% of total machine capacity
            norm_cpu = min(100.0, raw_cpu / logical_cores)
            mem_mb = mem_info.rss / BYTES_PER_MB

            entry = grouped.get(norm)
            if entry is None:
                grouped[norm] = {
                    "display_name": name,
                    "instances": 1,
                    "cpu_percent": norm_cpu,
                    "memory_mb": mem_mb,
                    "pids": [proc.pid],
                }
            else:
                entry["instances"] += 1
                entry["cpu_percent"] += norm_cpu
                entry["memory_mb"] += mem_mb
                entry["pids"].append(proc.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    total_ram_mb = max(1.0, vm.total / BYTES_PER_MB)
    hogs: list[ProcessHog] = []
    for _norm, data in grouped.items():
        info: ProcessInfo = explain_process(data["display_name"])
        mem_pct = (data["memory_mb"] / total_ram_mb) * 100.0
        hogs.append(
            ProcessHog(
                name=data["display_name"],
                friendly_name=info.friendly_name,
                category=info.category,
                instances=data["instances"],
                cpu_percent=round(min(100.0, data["cpu_percent"]), 1),
                memory_mb=round(data["memory_mb"], 1),
                memory_percent=round(mem_pct, 1),
                safety=info.safety,
                what_it_is=info.what_it_is,
                why_hungry=info.why_hungry,
                action_tip=info.action_tip,
                pids=data["pids"][:20],
            )
        )

    # Rank by combined RAM% + CPU% pressure so both CPU spikes and RAM hogs surface
    hogs.sort(key=lambda p: (p.memory_percent * 1.2 + p.cpu_percent * 1.5), reverse=True)
    top_hogs = hogs[:top_n]

    boot_time = psutil.boot_time()
    uptime_hours = max(0.0, (time.time() - boot_time) / 3600.0)
    health_score, health_status = _compute_health(cpu_pct, vm.percent, du.percent)
    summary = _build_bottleneck_summary(cpu_pct, vm.percent, du.percent, top_hogs)

    return SystemSnapshot(
        timestamp=datetime.now(timezone.utc).isoformat(),
        hostname=platform.node() or "local-pc",
        os_name=f"{platform.system()} {platform.release()}",
        cpu_percent=round(cpu_pct, 1),
        cpu_cores_logical=logical_cores,
        ram_total_gb=round(vm.total / BYTES_PER_GB, 2),
        ram_used_gb=round(vm.used / BYTES_PER_GB, 2),
        ram_available_gb=round(vm.available / BYTES_PER_GB, 2),
        ram_percent=round(vm.percent, 1),
        disk_mount=disk_mount,
        disk_total_gb=round(du.total / BYTES_PER_GB, 2),
        disk_used_gb=round(du.used / BYTES_PER_GB, 2),
        disk_free_gb=round(du.free / BYTES_PER_GB, 2),
        disk_percent=round(du.percent, 1),
        uptime_hours=round(uptime_hours, 1),
        health_score=health_score,
        health_status=health_status,
        bottleneck_summary=summary,
        top_processes=top_hogs,
    )


def dir_size_bytes(path: Path) -> int:
    """Fast, permission-safe recursive directory size calculation (ignores symlinks)."""
    total = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                        elif entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _path_age_days(path: Path, now_ts: float) -> float:
    """Return how many days ago a directory was last modified."""
    try:
        mtime = path.stat().st_mtime
        return max(0.0, (now_ts - mtime) / 86400.0)
    except OSError:
        return 0.0


def _is_python_venv(path: Path) -> bool:
    """Verify a `.venv`/`venv` folder is genuinely a Python virtual environment."""
    return (
        (path / "pyvenv.cfg").is_file()
        or (path / "Scripts" / "python.exe").is_file()
        or (path / "bin" / "python").is_file()
    )


def _known_system_cache_targets() -> list[tuple[str, Path, str, bool]]:
    """Return (category, path, reason, clear_contents_only) for standard cross-platform dev/OS caches."""
    return resolve_system_cache_targets(only_existing=True)


def default_scan_roots() -> list[Path]:
    """Smart default directories inside the user's profile where dev projects live."""
    home = Path.home()
    preferred = [
        home / "Projects",
        home / "projects",
        home / "Dev",
        home / "dev",
        home / "Code",
        home / "code",
        home / "repos",
        home / "workspace",
        home / "Documents",
        home / "Desktop",
        home / "Downloads",
    ]
    roots: list[Path] = []
    seen: set[str] = set()
    for p in preferred:
        if p.is_dir():
            key = str(p.resolve()).lower()
            if key not in seen:
                seen.add(key)
                roots.append(p)
    return roots or [home]


def scan_disk(
    roots: Iterable[str | Path] | None = None,
    stale_days: int = 30,
    include_system_caches: bool = True,
    max_depth: int = 6,
    min_item_bytes: int = 1024,
) -> DiskScanResult:
    """Safely scan target roots and global dev/OS caches for reclaimable disk space."""
    start = time.perf_counter()
    now_ts = time.time()

    scan_roots = [Path(r).expanduser() for r in roots] if roots else default_scan_roots()
    scan_roots = [r for r in scan_roots if r.is_dir()]

    items: list[DiskItem] = []
    seen_paths: set[str] = set()

    def _add_item(
        path: Path,
        category: str,
        reason: str,
        age_days: float,
        clear_contents_only: bool = False,
    ) -> None:
        try:
            resolved = str(path.resolve())
        except OSError:
            resolved = str(path)
        key = resolved.lower()
        if key in seen_paths:
            return
        size = dir_size_bytes(path)
        if size < min_item_bytes:
            return
        seen_paths.add(key)
        safety = DISK_CATEGORIES[category][1]
        items.append(
            DiskItem(
                path=resolved,
                category=category,
                size_bytes=size,
                age_days=age_days,
                safety=safety,
                reason=reason,
                clear_contents_only=clear_contents_only,
            )
        )

    # 1. Walk user/project roots for stale node_modules, Python venvs, and __pycache__
    for root in scan_roots:
        stack: list[tuple[Path, int]] = [(root, 0)]
        while stack:
            current, depth = stack.pop()
            if depth > max_depth:
                continue
            try:
                with os.scandir(current) as it:
                    for entry in it:
                        try:
                            if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
                                continue
                            name_lower = entry.name.lower()
                            entry_path = Path(entry.path)

                            if name_lower == "node_modules":
                                age = _path_age_days(entry_path, now_ts)
                                if age >= stale_days:
                                    _add_item(
                                        entry_path,
                                        "stale_node_modules",
                                        f"Untouched for {int(age)} days (> {stale_days}d threshold)",
                                        age,
                                    )
                                # Never descend into node_modules
                                continue

                            if name_lower in (".venv", "venv") and _is_python_venv(entry_path):
                                age = _path_age_days(entry_path, now_ts)
                                _add_item(
                                    entry_path,
                                    "python_venvs",
                                    f"Python virtual environment (last modified {int(age)}d ago)",
                                    age,
                                )
                                # Never descend into venv internals
                                continue

                            if name_lower == "__pycache__":
                                age = _path_age_days(entry_path, now_ts)
                                _add_item(
                                    entry_path,
                                    "python_pycache",
                                    "Python bytecode cache directory",
                                    age,
                                )
                                continue

                            if name_lower in SKIP_WALK_DIRS:
                                continue

                            if depth < max_depth:
                                stack.append((entry_path, depth + 1))
                        except OSError:
                            continue
            except OSError:
                continue

    # 2. Check standard OS & dev caches (pip, uv, Hugging Face, npm/yarn/pnpm/cargo/gradle, %TEMP%)
    if include_system_caches:
        for category, cache_path, reason, contents_only in _known_system_cache_targets():
            age = _path_age_days(cache_path, now_ts)
            _add_item(cache_path, category, reason, age, clear_contents_only=contents_only)

    # Sort items largest first
    items.sort(key=lambda i: i.size_bytes, reverse=True)

    # Build category summaries
    cat_map: dict[str, list[DiskItem]] = {}
    for item in items:
        cat_map.setdefault(item.category, []).append(item)

    summaries: list[CategorySummary] = []
    for cat_key, (label, safety, desc) in DISK_CATEGORIES.items():
        cat_items = cat_map.get(cat_key, [])
        if not cat_items:
            continue
        summaries.append(
            CategorySummary(
                category=cat_key,
                label=label,
                safety=safety,
                description=desc,
                item_count=len(cat_items),
                total_bytes=sum(i.size_bytes for i in cat_items),
            )
        )
    summaries.sort(key=lambda c: c.total_bytes, reverse=True)

    return DiskScanResult(
        scanned_roots=[str(r) for r in scan_roots],
        stale_days=stale_days,
        duration_seconds=time.perf_counter() - start,
        items=items,
        categories=summaries,
    )
