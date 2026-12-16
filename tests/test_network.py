"""Unit tests for the 1-Click Network Doctor (mocked probes, no real network calls)."""

from __future__ import annotations

from whyslow.network import (
    DnsProbe,
    NetworkProcess,
    PingProbe,
    _parse_ping_latency_ms,
    build_network_verdict,
    run_network_diagnostics,
)


def test_parse_ping_latency_windows_and_posix() -> None:
    win_out = """
    Reply from 1.1.1.1: bytes=32 time=17ms TTL=56
    Reply from 1.1.1.1: bytes=32 time=19ms TTL=56
    Approximate round trip times in milli-seconds:
        Minimum = 17ms, Maximum = 19ms, Average = 18ms
    """
    assert _parse_ping_latency_ms(win_out) == 18.0

    posix_out = "rtt min/avg/max/mdev = 11.2/14.6/19.1/2.4 ms"
    assert _parse_ping_latency_ms(posix_out) == 14.6

    sub_ms = "Reply from 192.168.1.1: bytes=32 time<1ms TTL=64"
    assert _parse_ping_latency_ms(sub_ms) == 0.5


def test_network_verdict_healthy_high_dns_and_offline() -> None:
    # Healthy
    verdict, status = build_network_verdict(
        pings=[PingProbe("1.1.1.1", "Cloudflare", 18.0, True)],
        dns_probes=[
            DnsProbe("System Default", "System", 22.0, True),
            DnsProbe("1.1.1.1", "Cloudflare", 16.0, True),
        ],
    )
    assert status == "healthy"
    assert "healthy" in verdict.lower()

    # High system DNS latency compared to 1.1.1.1
    verdict, status = build_network_verdict(
        pings=[PingProbe("1.1.1.1", "Cloudflare", 18.0, True)],
        dns_probes=[
            DnsProbe("System Default", "System", 185.0, True),
            DnsProbe("1.1.1.1", "Cloudflare", 19.0, True),
            DnsProbe("8.8.8.8", "Google", 24.0, True),
        ],
    )
    assert status == "warning"
    assert "1.1.1.1" in verdict
    assert "High DNS latency" in verdict

    # Offline
    verdict, status = build_network_verdict(
        pings=[PingProbe("1.1.1.1", "Cloudflare", None, False, "Timed out")],
        dns_probes=[DnsProbe("System Default", "System", None, False, error="DNS fail")],
    )
    assert status == "critical"
    assert "No internet connectivity" in verdict


def test_run_network_diagnostics_parallel_with_mocks() -> None:
    diag = run_network_diagnostics(
        sample_seconds=0.05,
        ping_fn=lambda target, label: PingProbe(target, label, 15.0 if target == "1.1.1.1" else 21.0, True),
        system_dns_fn=lambda: DnsProbe("System Default", "System Default DNS", 28.0, True, "93.184.216.34"),
        direct_dns_fn=lambda ip, label: DnsProbe(ip, label, 14.0 if ip == "1.1.1.1" else 19.0, True),
        throughput_fn=lambda _s: (420.5, 88.2),
        process_fn=lambda: [NetworkProcess("chrome.exe", "Google Chrome", 3, 18, 12)],
    )
    assert diag.status == "healthy"
    assert len(diag.pings) == 2
    assert len(diag.dns_probes) == 3
    assert diag.download_kbps == 420.5
    assert diag.upload_kbps == 88.2
    assert diag.active_processes[0].friendly_name == "Google Chrome"
    as_dict = diag.to_dict()
    assert as_dict["status"] == "healthy"
    assert len(as_dict["pings"]) == 2
