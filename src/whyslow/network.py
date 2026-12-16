"""1-Click Network Doctor: parallel ping, DNS benchmark, throughput & active process audit."""

from __future__ import annotations

import concurrent.futures
import os
import re
import socket
import struct
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, Literal

import psutil

from whyslow.knowledge import explain_process

NetworkStatus = Literal["healthy", "warning", "critical"]


@dataclass
class PingProbe:
    """Result of an ICMP ping probe to an endpoint."""

    target: str
    label: str
    latency_ms: float | None
    reachable: bool
    error: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DnsProbe:
    """Result of a DNS resolution speed probe."""

    resolver: str
    label: str
    latency_ms: float | None
    reachable: bool
    resolved_ip: str = ""
    error: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class NetworkProcess:
    """Active process holding open internet connections."""

    name: str
    friendly_name: str
    pid_count: int
    connections: int
    established: int

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class NetworkDiagnostics:
    """Complete 1-click Network Doctor diagnostic snapshot."""

    timestamp: str
    verdict: str
    status: NetworkStatus
    pings: list[PingProbe] = field(default_factory=list)
    dns_probes: list[DnsProbe] = field(default_factory=list)
    download_kbps: float = 0.0
    upload_kbps: float = 0.0
    active_processes: list[NetworkProcess] = field(default_factory=list)
    duration_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "verdict": self.verdict,
            "status": self.status,
            "download_kbps": round(self.download_kbps, 2),
            "upload_kbps": round(self.upload_kbps, 2),
            "duration_seconds": round(self.duration_seconds, 2),
            "pings": [p.to_dict() for p in self.pings],
            "dns_probes": [d.to_dict() for d in self.dns_probes],
            "active_processes": [p.to_dict() for p in self.active_processes],
        }


def _parse_ping_latency_ms(output: str) -> float | None:
    """Parse average or per-packet ping latency in milliseconds from Windows/POSIX ping output."""
    # Windows summary line: "Average = 18ms"
    avg_match = re.search(r"Average\s*=\s*(\d+(?:\.\d+)?)\s*ms", output, flags=re.IGNORECASE)
    if avg_match:
        return float(avg_match.group(1))

    # POSIX summary line: "rtt min/avg/max/mdev = 10.1/14.2/18.3/2.1 ms"
    posix_match = re.search(r"=\s*[\d.]+/([\d.]+)/[\d.]+", output)
    if posix_match:
        return float(posix_match.group(1))

    # Individual reply lines: "time=18ms" or "time<1ms"
    samples: list[float] = []
    for m in re.finditer(r"time\s*([<=])\s*(\d+(?:\.\d+)?)\s*ms", output, flags=re.IGNORECASE):
        op, val = m.group(1), float(m.group(2))
        samples.append(0.5 if op == "<" else val)
    if samples:
        return round(sum(samples) / len(samples), 1)
    return None


def probe_ping(target: str, label: str, *, timeout_ms: int = 1500) -> PingProbe:
    """Run a fast 2-packet ping without requiring elevated privileges."""
    if sys.platform == "win32":
        cmd = ["ping", "-n", "2", "-w", str(timeout_ms), target]
    else:
        timeout_s = max(1, int(round(timeout_ms / 1000.0)))
        cmd = ["ping", "-c", "2", "-W", str(timeout_s), target]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(3.0, (timeout_ms / 1000.0) * 3),
            check=False,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        latency = _parse_ping_latency_ms(combined)
        if proc.returncode == 0 and latency is not None:
            return PingProbe(target=target, label=label, latency_ms=round(latency, 1), reachable=True)
        return PingProbe(
            target=target,
            label=label,
            latency_ms=latency,
            reachable=latency is not None and proc.returncode == 0,
            error="Timed out or unreachable" if proc.returncode != 0 else "",
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return PingProbe(target=target, label=label, latency_ms=None, reachable=False, error=str(exc))


def _build_dns_query(domain: str) -> bytes:
    """Build a minimal RFC 1035 standard A-record DNS query packet."""
    tx_id = os.urandom(2)
    flags = struct.pack("!HHHHH", 0x0100, 1, 0, 0, 0)  # RD=1, QDCOUNT=1
    qname = b"".join(bytes([len(part)]) + part.encode("ascii") for part in domain.strip(".").split(".")) + b"\x00"
    qtail = struct.pack("!HH", 1, 1)  # QTYPE=A, QCLASS=IN
    return tx_id + flags + qname + qtail


def probe_system_dns(domain: str = "example.com") -> DnsProbe:
    """Measure system default DNS resolution latency using `socket.getaddrinfo`."""
    start = time.perf_counter()
    try:
        infos = socket.getaddrinfo(domain, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
        ip = str(infos[0][4][0]) if infos else ""
        return DnsProbe(
            resolver="System Default",
            label="System Default DNS",
            latency_ms=elapsed_ms,
            reachable=True,
            resolved_ip=ip,
        )
    except OSError as exc:
        return DnsProbe(
            resolver="System Default",
            label="System Default DNS",
            latency_ms=None,
            reachable=False,
            error=str(exc),
        )


def probe_direct_dns(
    server_ip: str,
    label: str,
    domain: str = "example.com",
    *,
    timeout_s: float = 1.5,
) -> DnsProbe:
    """Measure direct DNS query latency to a public resolver (UDP/53 with TCP/53 fallback)."""
    packet = _build_dns_query(domain)
    start = time.perf_counter()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout_s)
            sock.sendto(packet, (server_ip, 53))
            resp, _ = sock.recvfrom(512)
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
            if len(resp) >= 12 and resp[:2] == packet[:2]:
                return DnsProbe(
                    resolver=server_ip,
                    label=label,
                    latency_ms=elapsed_ms,
                    reachable=True,
                )
    except OSError:
        pass

    # Fallback: direct TCP connect latency to port 53 (handles networks that block raw UDP/53)
    start = time.perf_counter()
    try:
        with socket.create_connection((server_ip, 53), timeout=timeout_s):
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
            return DnsProbe(
                resolver=server_ip,
                label=label,
                latency_ms=elapsed_ms,
                reachable=True,
            )
    except OSError as exc:
        return DnsProbe(
            resolver=server_ip,
            label=label,
            latency_ms=None,
            reachable=False,
            error=str(exc),
        )


def measure_throughput(sample_seconds: float = 0.5) -> tuple[float, float]:
    """Measure live download & upload throughput in KB/s using `psutil.net_io_counters`."""
    try:
        before = psutil.net_io_counters()
        if before is None:
            return 0.0, 0.0
        time.sleep(max(0.05, sample_seconds))
        after = psutil.net_io_counters()
        if after is None:
            return 0.0, 0.0
        dl_kbps = max(0.0, (after.bytes_recv - before.bytes_recv) / 1024.0 / max(0.05, sample_seconds))
        ul_kbps = max(0.0, (after.bytes_sent - before.bytes_sent) / 1024.0 / max(0.05, sample_seconds))
        return round(dl_kbps, 1), round(ul_kbps, 1)
    except OSError:
        return 0.0, 0.0


def scan_network_processes(top_n: int = 8) -> list[NetworkProcess]:
    """Identify processes with the most active internet connections."""
    try:
        conns = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, OSError):
        return []

    by_pid_total: dict[int, int] = defaultdict(int)
    by_pid_est: dict[int, int] = defaultdict(int)
    for c in conns:
        if not c.pid:
            continue
        by_pid_total[c.pid] += 1
        if c.status == psutil.CONN_ESTABLISHED:
            by_pid_est[c.pid] += 1

    grouped: dict[str, dict] = {}
    for pid, total in by_pid_total.items():
        try:
            proc_name = psutil.Process(pid).name() or f"pid-{pid}"
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
        key = proc_name.lower()
        if key not in grouped:
            info = explain_process(proc_name)
            grouped[key] = {
                "name": proc_name,
                "friendly_name": info.friendly_name,
                "pids": set(),
                "connections": 0,
                "established": 0,
            }
        grouped[key]["pids"].add(pid)
        grouped[key]["connections"] += total
        grouped[key]["established"] += by_pid_est[pid]

    results = [
        NetworkProcess(
            name=g["name"],
            friendly_name=g["friendly_name"],
            pid_count=len(g["pids"]),
            connections=g["connections"],
            established=g["established"],
        )
        for g in grouped.values()
    ]
    results.sort(key=lambda r: (r.established, r.connections), reverse=True)
    return results[:top_n]


def build_network_verdict(
    pings: list[PingProbe],
    dns_probes: list[DnsProbe],
    download_kbps: float = 0.0,
    upload_kbps: float = 0.0,
) -> tuple[str, NetworkStatus]:
    """Produce a plain-English Network Verdict and severity status."""
    reachable_pings = [p for p in pings if p.reachable and p.latency_ms is not None]
    reachable_dns = [d for d in dns_probes if d.reachable and d.latency_ms is not None]
    if not reachable_pings:
        if reachable_dns:
            best_dns = min(reachable_dns, key=lambda d: d.latency_ms or 9999.0)
            return (
                f"ICMP ping timed out (likely blocked by a firewall or VPN), but DNS resolved via "
                f"{best_dns.resolver} in {best_dns.latency_ms:.0f}ms — internet is reachable.",
                "warning",
            )
        return (
            "No internet connectivity detected — check Wi-Fi, Ethernet cable, or router.",
            "critical",
        )

    best_ping = min(reachable_pings, key=lambda p: p.latency_ms or 9999.0)
    ping_ms = best_ping.latency_ms or 0.0

    sys_dns = next((d for d in dns_probes if d.resolver == "System Default"), None)
    public_dns = [d for d in dns_probes if d.resolver != "System Default" and d.reachable and d.latency_ms is not None]
    best_public = min(public_dns, key=lambda d: d.latency_ms or 9999.0) if public_dns else None

    if sys_dns and not sys_dns.reachable:
        if best_public:
            return (
                f"System DNS failed while {best_public.resolver} responded in {best_public.latency_ms:.0f}ms — "
                f"switching DNS to {best_public.resolver} should restore browsing.",
                "critical",
            )
        return ("System DNS resolution failed — check your DNS settings or VPN.", "critical")

    if (
        sys_dns
        and sys_dns.latency_ms is not None
        and best_public
        and best_public.latency_ms is not None
        and sys_dns.latency_ms >= 80.0
        and sys_dns.latency_ms >= best_public.latency_ms * 1.8
    ):
        return (
            f"High DNS latency detected ({sys_dns.latency_ms:.0f}ms vs {best_public.latency_ms:.0f}ms on "
            f"{best_public.resolver}) — switching to {best_public.resolver} may help.",
            "warning",
        )

    if ping_ms >= 100.0:
        return (
            f"Elevated internet latency ({ping_ms:.0f}ms to {best_ping.target}) — "
            "check Wi-Fi signal, active VPN, or heavy background downloads.",
            "warning",
        )

    if download_kbps >= 5000.0 or upload_kbps >= 2500.0:
        return (
            f"Internet looks healthy ({ping_ms:.0f}ms), with active heavy transfer "
            f"({download_kbps:,.0f} KB/s down, {upload_kbps:,.0f} KB/s up).",
            "healthy",
        )

    dns_note = f", {sys_dns.latency_ms:.0f}ms DNS" if (sys_dns and sys_dns.latency_ms is not None) else ""
    return (f"Internet & DNS look healthy ({ping_ms:.0f}ms ping{dns_note}).", "healthy")


def run_network_diagnostics(
    *,
    sample_seconds: float = 0.5,
    ping_fn: Callable[[str, str], PingProbe] | None = None,
    system_dns_fn: Callable[[], DnsProbe] | None = None,
    direct_dns_fn: Callable[[str, str], DnsProbe] | None = None,
    throughput_fn: Callable[[float], tuple[float, float]] | None = None,
    process_fn: Callable[[], list[NetworkProcess]] | None = None,
) -> NetworkDiagnostics:
    """Run all Network Doctor checks in parallel and return a unified snapshot."""
    t0 = time.perf_counter()
    _ping = ping_fn or (lambda target, label: probe_ping(target, label))
    _sys_dns = system_dns_fn or (lambda: probe_system_dns("example.com"))
    _dir_dns = direct_dns_fn or (lambda ip, label: probe_direct_dns(ip, label))
    _tput = throughput_fn or measure_throughput
    _procs = process_fn or scan_network_processes

    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        f_ping_cf = pool.submit(_ping, "1.1.1.1", "Cloudflare (1.1.1.1)")
        f_ping_gg = pool.submit(_ping, "8.8.8.8", "Google (8.8.8.8)")
        f_dns_sys = pool.submit(_sys_dns)
        f_dns_cf = pool.submit(_dir_dns, "1.1.1.1", "Cloudflare DNS (1.1.1.1)")
        f_dns_gg = pool.submit(_dir_dns, "8.8.8.8", "Google DNS (8.8.8.8)")
        f_tput = pool.submit(_tput, sample_seconds)
        f_procs = pool.submit(_procs)

        pings = [f_ping_cf.result(), f_ping_gg.result()]
        dns_probes = [f_dns_sys.result(), f_dns_cf.result(), f_dns_gg.result()]
        dl_kbps, ul_kbps = f_tput.result()
        active_procs = f_procs.result()

    verdict, status = build_network_verdict(pings, dns_probes, dl_kbps, ul_kbps)
    duration = round(time.perf_counter() - t0, 2)

    return NetworkDiagnostics(
        timestamp=datetime.now(timezone.utc).isoformat(),
        verdict=verdict,
        status=status,
        pings=pings,
        dns_probes=dns_probes,
        download_kbps=dl_kbps,
        upload_kbps=ul_kbps,
        active_processes=active_procs,
        duration_seconds=duration,
    )
