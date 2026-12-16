"""Liquid Glass transparent HTML diagnostic report generator."""

from __future__ import annotations

import html
from pathlib import Path

from whyslow import __version__
from whyslow.hardware import HardwareHealthReport
from whyslow.network import NetworkDiagnostics
from whyslow.scanner import DiskScanResult, SystemSnapshot, format_bytes
from whyslow.startup import StartupAuditResult


def _esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def _safety_badge(safety: str) -> str:
    if safety == "safe":
        return '<span class="pill pill-safe">Safe to Close</span>'
    if safety == "caution":
        return '<span class="pill pill-caution">Use Caution</span>'
    return '<span class="pill pill-system">Keep Running</span>'


def _disk_safety_badge(safety: str) -> str:
    if safety == "safe":
        return '<span class="pill pill-safe">Safe to Clean</span>'
    return '<span class="pill pill-caution">Re-creatable</span>'


def _score_color(score: int) -> str:
    if score >= 80:
        return "#34d399"
    if score >= 55:
        return "#fbbf24"
    return "#fb7185"


def _startup_safety_badge(safety: str) -> str:
    if safety == "Safe to Disable":
        return '<span class="pill pill-safe">Safe to Disable</span>'
    if safety == "Review":
        return '<span class="pill pill-caution">Review</span>'
    return '<span class="pill pill-system">Keep</span>'


def _impact_badge(impact: str) -> str:
    if impact == "High":
        return '<span class="pill pill-system">High Impact</span>'
    if impact == "Medium":
        return '<span class="pill pill-caution">Medium</span>'
    return '<span class="pill pill-safe">Low</span>'


def _hw_pill(verdict: str) -> str:
    v = verdict.lower()
    if v in ("excellent", "healthy", "normal"):
        return f'<span class="pill pill-safe">{_esc(verdict)}</span>'
    if v in ("good", "warm", "warning"):
        return f'<span class="pill pill-caution">{_esc(verdict)}</span>'
    if v in ("degraded", "critical", "throttling suspected"):
        return f'<span class="pill pill-system">{_esc(verdict)}</span>'
    return f'<span class="cat-chip">{_esc(verdict)}</span>'


def render_html_report(
    system: SystemSnapshot,
    disk: DiskScanResult | None = None,
    startup: StartupAuditResult | None = None,
    network: NetworkDiagnostics | None = None,
    hardware: HardwareHealthReport | None = None,
) -> str:
    """Render a self-contained Liquid Glass frosted HTML diagnostic report."""
    score_hex = _score_color(system.health_score)
    circumference = 2 * 3.14159265 * 52
    dash_offset = circumference * (1 - system.health_score / 100.0)

    reclaimable_human = disk.total_human if disk else "Not scanned"
    reclaimable_sub = (
        f"{len(disk.items)} targets across {len(disk.categories)} categories"
        if disk
        else "Run without --no-disk to scan caches & stale folders"
    )

    # Build process rows
    process_rows: list[str] = []
    for proc in system.top_processes:
        mem_bar = min(100.0, max(2.0, proc.memory_percent * 2.5))
        cpu_bar = min(100.0, max(2.0, proc.cpu_percent * 1.5))
        inst_badge = f'<span class="inst-tag">&times;{proc.instances}</span>' if proc.instances > 1 else ""
        process_rows.append(
            f"""
            <tr>
              <td>
                <div class="proc-title">{_esc(proc.friendly_name)} {inst_badge}</div>
                <div class="proc-sub"><code>{_esc(proc.name)}</code> &middot; {_esc(proc.category)}</div>
              </td>
              <td>
                <div class="metric-val">{proc.memory_mb:,.1f} MB <span class="muted">({proc.memory_percent:.1f}%)</span></div>
                <div class="mini-bar"><span style="width:{mem_bar:.1f}%;background:linear-gradient(90deg,#38bdf8,#818cf8)"></span></div>
              </td>
              <td>
                <div class="metric-val">{proc.cpu_percent:.1f}%</div>
                <div class="mini-bar"><span style="width:{cpu_bar:.1f}%;background:linear-gradient(90deg,#c084fc,#f472b6)"></span></div>
              </td>
              <td>{_safety_badge(proc.safety)}</td>
              <td class="explain-col">
                <div class="explain-what">{_esc(proc.what_it_is)}</div>
                <div class="explain-why"><strong>Why:</strong> {_esc(proc.why_hungry)}</div>
                <div class="explain-tip"><strong>Tip:</strong> {_esc(proc.action_tip)}</div>
              </td>
            </tr>
            """
        )

    process_tbody = "\n".join(process_rows) or (
        '<tr><td colspan="5" class="muted">No active process data available.</td></tr>'
    )

    # Build disk breakdown section
    if disk and disk.categories:
        max_cat_bytes = max((c.total_bytes for c in disk.categories), default=1) or 1
        cat_cards: list[str] = []
        for cat in disk.categories:
            pct = max(4.0, (cat.total_bytes / max_cat_bytes) * 100.0)
            cmd = f"whyslow clean --apply -c {cat.category}"
            cat_cards.append(
                f"""
                <div class="disk-cat-card">
                  <div class="disk-cat-head">
                    <div>
                      <div class="disk-cat-title">{_esc(cat.label)}</div>
                      <div class="disk-cat-desc">{_esc(cat.description)}</div>
                    </div>
                    <div class="disk-cat-right">
                      <div class="disk-size">{_esc(cat.size_human)}</div>
                      <div class="muted">{cat.item_count} item(s) &middot; {_disk_safety_badge(cat.safety)}</div>
                    </div>
                  </div>
                  <div class="glow-bar"><span style="width:{pct:.1f}%"></span></div>
                  <div class="disk-cmd-row">
                    <code>{_esc(cmd)}</code>
                    <button class="copy-btn" data-cmd="{_esc(cmd)}" onclick="copyCmd(this)">Copy command</button>
                  </div>
                </div>
                """
            )

        top_items_rows = "\n".join(
            f"""
            <tr>
              <td><code>{_esc(item.path)}</code></td>
              <td><span class="cat-chip">{_esc(item.category)}</span></td>
              <td class="num-col"><strong>{_esc(item.size_human)}</strong></td>
              <td class="muted">{_esc(item.reason)}</td>
            </tr>
            """
            for item in disk.items[:15]
        )

        disk_section_html = f"""
        <section class="glass-card section-block">
          <div class="section-header">
            <div>
              <h2>Deep Disk Space Breakdown</h2>
              <p class="muted">Scanned in {disk.duration_seconds:.2f}s &middot; Stale threshold: {disk.stale_days} days &middot; Total reclaimable: <strong>{_esc(disk.total_human)}</strong></p>
            </div>
            <div class="total-pill">{_esc(disk.total_human)} Reclaimable</div>
          </div>
          <div class="disk-grid">
            {''.join(cat_cards)}
          </div>
          <h3 class="sub-heading">Largest Reclaimable Targets (Top {min(15, len(disk.items))})</h3>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Path</th>
                  <th>Category</th>
                  <th>Size</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {top_items_rows}
              </tbody>
            </table>
          </div>
        </section>
        """
    elif disk is not None:
        disk_section_html = """
        <section class="glass-card section-block">
          <h2>Deep Disk Space Breakdown</h2>
          <p class="muted">No stale caches or hidden space hogs found in the scanned paths. Your disk looks clean!</p>
        </section>
        """
    else:
        disk_section_html = """
        <section class="glass-card section-block">
          <h2>Deep Disk Space Breakdown</h2>
          <p class="muted">Disk scan was skipped (<code>--no-disk</code>). Run <code>whyslow report</code> without <code>--no-disk</code> to include reclaimable GB analysis.</p>
        </section>
        """

    # Build Startup Impact glass card
    startup_section_html = ""
    if startup is not None:
        if startup.items:
            startup_rows = "\n".join(
                f"""
                <tr>
                  <td>
                    <div class="proc-title">{_esc(item.friendly_name)}</div>
                    <div class="proc-sub"><code>{_esc(item.name)}</code> &middot; {_esc(item.source)}{' &middot; read-only' if not item.can_disable else ''}</div>
                  </td>
                  <td>{_impact_badge(item.impact)}</td>
                  <td>{_startup_safety_badge(item.safety)}</td>
                  <td class="explain-col">
                    <div class="explain-what">{_esc(item.description)}</div>
                    {f'<div class="explain-tip"><code>whyslow startup --disable "{_esc(item.name)}"</code></div>' if item.can_disable and item.safety == 'Safe to Disable' else ''}
                  </td>
                </tr>
                """
                for item in startup.items[:20]
            )
            startup_section_html = f"""
            <section class="glass-card section-block">
              <div class="section-header">
                <div>
                  <h2>Startup Impact Auditor</h2>
                  <p class="muted">{_esc(startup.summary)}</p>
                </div>
                <div class="total-pill">{startup.high_impact_count} High-Impact &middot; {startup.safe_to_disable_count} Safe to Disable</div>
              </div>
              <div class="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Startup App</th>
                      <th>Boot Impact</th>
                      <th>Safety</th>
                      <th>Description &amp; 1-Click Disable</th>
                    </tr>
                  </thead>
                  <tbody>
                    {startup_rows}
                  </tbody>
                </table>
              </div>
            </section>
            """
        else:
            startup_section_html = """
            <section class="glass-card section-block">
              <h2>Startup Impact Auditor</h2>
              <p class="muted">No user or machine startup entries detected.</p>
            </section>
            """

    # Build Network Doctor glass card
    network_section_html = ""
    if network is not None:
        net_pill_cls = (
            "pill-safe" if network.status == "healthy" else ("pill-caution" if network.status == "warning" else "pill-system")
        )
        net_status_lbl = (
            "Healthy" if network.status == "healthy" else ("Needs Attention" if network.status == "warning" else "Issue Detected")
        )
        probe_rows_list: list[str] = []
        for p in network.pings:
            lat_str = f"{p.latency_ms:.1f} ms" if (p.reachable and p.latency_ms is not None) else "Timeout"
            st_html = '<span class="pill pill-safe">Reachable</span>' if p.reachable else f'<span class="pill pill-system">{_esc(p.error or "Unreachable")}</span>'
            probe_rows_list.append(
                f"<tr><td>Ping &middot; {_esc(p.label)}</td><td><code>{_esc(p.target)}</code></td><td class=\"num-col\"><strong>{_esc(lat_str)}</strong></td><td>{st_html}</td></tr>"
            )
        for d in network.dns_probes:
            lat_str = f"{d.latency_ms:.1f} ms" if (d.reachable and d.latency_ms is not None) else "Failed"
            st_html = '<span class="pill pill-safe">OK</span>' if d.reachable else f'<span class="pill pill-system">{_esc(d.error or "Failed")}</span>'
            probe_rows_list.append(
                f"<tr><td>DNS &middot; {_esc(d.label)}</td><td><code>{_esc(d.resolver)}</code></td><td class=\"num-col\"><strong>{_esc(lat_str)}</strong></td><td>{st_html}</td></tr>"
            )

        net_proc_html = ""
        if network.active_processes:
            proc_chips = "".join(
                f'<span class="cat-chip" style="margin:0 6px 6px 0;display:inline-block">{_esc(p.friendly_name)} ({p.established} est. / {p.connections} total)</span>'
                for p in network.active_processes[:8]
            )
            net_proc_html = f'<h3 class="sub-heading">Active Network-Heavy Processes</h3><div>{proc_chips}</div>'

        network_section_html = f"""
        <section class="glass-card section-block">
          <div class="section-header">
            <div>
              <h2>1-Click Network Doctor</h2>
              <p class="muted">{_esc(network.verdict)}</p>
            </div>
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
              <span class="pill {net_pill_cls}">{net_status_lbl}</span>
              <span class="total-pill">&#8595; {network.download_kbps:,.1f} KB/s &nbsp;|&nbsp; &#8593; {network.upload_kbps:,.1f} KB/s</span>
            </div>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Diagnostic Probe</th>
                  <th>Endpoint</th>
                  <th>Latency</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {''.join(probe_rows_list)}
              </tbody>
            </table>
          </div>
          {net_proc_html}
        </section>
        """

    # Build Hardware Health glass card
    hardware_section_html = ""
    if hardware is not None:
        hw_pill_cls = (
            "pill-safe"
            if hardware.overall_status == "healthy"
            else ("pill-caution" if hardware.overall_status == "warning" else "pill-system")
        )
        hw_status_lbl = (
            "Healthy"
            if hardware.overall_status == "healthy"
            else ("Needs Attention" if hardware.overall_status == "warning" else "Critical")
        )
        disk_rows_html = ""
        if hardware.disks:
            d_rows = "\n".join(
                f"""
                <tr>
                  <td><strong>{_esc(d.name)}</strong></td>
                  <td><span class="cat-chip">{_esc(d.media_type)}</span></td>
                  <td class="num-col">{f'{d.size_gb:,.1f} GB' if d.size_gb is not None else '&mdash;'}</td>
                  <td>{_esc(d.health_status)} <span class="muted">({_esc(d.operational_status)})</span></td>
                  <td class="num-col">{f'{d.temperature_c}&deg;C' if d.temperature_c is not None else '&mdash;'}</td>
                  <td class="num-col">{f'{d.wear_percent}%' if d.wear_percent is not None else '&mdash;'}</td>
                  <td>{_hw_pill(d.verdict)}</td>
                </tr>
                """
                for d in hardware.disks
            )
            disk_rows_html = f"""
            <h3 class="sub-heading">Physical SSD / Disk Health</h3>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Drive</th>
                    <th>Media</th>
                    <th>Capacity</th>
                    <th>SMART / Status</th>
                    <th>Temp</th>
                    <th>Wear</th>
                    <th>Verdict</th>
                  </tr>
                </thead>
                <tbody>
                  {d_rows}
                </tbody>
              </table>
            </div>
            """

        hardware_section_html = f"""
        <section class="glass-card section-block">
          <div class="section-header">
            <div>
              <h2>Hardware Health &amp; Thermals</h2>
              <p class="muted">{_esc(hardware.summary)}</p>
            </div>
            <span class="pill {hw_pill_cls}">{hw_status_lbl}</span>
          </div>
          <div class="disk-grid">
            <div class="disk-cat-card">
              <div class="disk-cat-head">
                <div>
                  <div class="disk-cat-title">Laptop Battery Wear</div>
                  <div class="disk-cat-desc">{_esc(hardware.battery.details)}</div>
                </div>
                <div class="disk-cat-right">
                  <div class="disk-size">{f'{hardware.battery.health_percent:.1f}%' if hardware.battery.health_percent is not None else ('N/A' if not hardware.battery.present else '&mdash;')}</div>
                  <div>{_hw_pill(hardware.battery.verdict)}</div>
                </div>
              </div>
            </div>
            <div class="disk-cat-card">
              <div class="disk-cat-head">
                <div>
                  <div class="disk-cat-title">CPU Frequency &amp; Thermals</div>
                  <div class="disk-cat-desc">{_esc(hardware.cpu_thermal.details)}</div>
                </div>
                <div class="disk-cat-right">
                  <div class="disk-size">{f'{hardware.cpu_thermal.current_mhz:,.0f} MHz' if hardware.cpu_thermal.current_mhz is not None else f'{hardware.cpu_thermal.cpu_load_percent:.0f}%'}</div>
                  <div>{_hw_pill(hardware.cpu_thermal.verdict)}</div>
                </div>
              </div>
            </div>
          </div>
          {disk_rows_html}
        </section>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>WhySlow Diagnostic Report &mdash; {_esc(system.hostname)}</title>
  <style>
    :root {{
      --glass-bg: rgba(255, 255, 255, 0.075);
      --glass-bg-strong: rgba(255, 255, 255, 0.11);
      --glass-border: rgba(255, 255, 255, 0.18);
      --glass-highlight: rgba(255, 255, 255, 0.32);
      --text-main: #f8fafc;
      --text-muted: rgba(226, 232, 240, 0.72);
      --accent-cyan: #38bdf8;
      --accent-indigo: #818cf8;
      --accent-pink: #f472b6;
      --accent-emerald: #34d399;
      --accent-amber: #fbbf24;
      --accent-rose: #fb7185;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      color: var(--text-main);
      background: radial-gradient(circle at 15% 15%, #1e1b4b 0%, #090d1f 45%, #020617 100%);
      min-height: 100vh;
      overflow-x: hidden;
      padding: 36px 20px 64px;
      line-height: 1.5;
    }}
    /* Ambient Liquid Glass Aurora Orbs */
    .orb {{
      position: fixed;
      border-radius: 50%;
      filter: blur(90px);
      opacity: 0.42;
      z-index: 0;
      pointer-events: none;
      animation: floatOrb 18s ease-in-out infinite alternate;
    }}
    .orb-1 {{ width: 460px; height: 460px; top: -120px; left: -100px; background: radial-gradient(circle, #38bdf8, transparent 70%); }}
    .orb-2 {{ width: 520px; height: 520px; bottom: -160px; right: -120px; background: radial-gradient(circle, #a855f7, transparent 70%); animation-delay: -6s; }}
    .orb-3 {{ width: 340px; height: 340px; top: 38%; left: 55%; background: radial-gradient(circle, #ec4899, transparent 70%); opacity: 0.24; animation-delay: -11s; }}
    @keyframes floatOrb {{
      0% {{ transform: translate(0, 0) scale(1); }}
      100% {{ transform: translate(35px, 28px) scale(1.08); }}
    }}

    .container {{
      position: relative;
      z-index: 1;
      max-width: 1200px;
      margin: 0 auto;
    }}

    /* Liquid Glass Frosted Surface */
    .glass-card {{
      background: linear-gradient(135deg, rgba(255,255,255,0.12), rgba(255,255,255,0.04));
      backdrop-filter: blur(24px) saturate(170%);
      -webkit-backdrop-filter: blur(24px) saturate(170%);
      border: 1px solid var(--glass-border);
      border-top-color: var(--glass-highlight);
      border-left-color: rgba(255,255,255,0.24);
      border-radius: 24px;
      box-shadow:
        0 20px 50px rgba(0, 0, 0, 0.45),
        inset 0 1px 0 rgba(255, 255, 255, 0.25);
    }}

    .hero {{
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 28px;
      align-items: center;
      padding: 32px 36px;
      margin-bottom: 24px;
    }}
    .brand-tag {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 12px;
      font-weight: 600;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: var(--accent-cyan);
      background: rgba(56, 189, 248, 0.14);
      border: 1px solid rgba(56, 189, 248, 0.35);
      padding: 5px 12px;
      border-radius: 999px;
      margin-bottom: 14px;
    }}
    h1 {{
      font-size: 32px;
      font-weight: 700;
      letter-spacing: -0.02em;
      margin-bottom: 10px;
      background: linear-gradient(90deg, #ffffff, #bae6fd, #ddd6fe);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }}
    .verdict {{
      font-size: 16px;
      color: #e2e8f0;
      max-width: 720px;
      margin-bottom: 14px;
    }}
    .meta-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      font-size: 13px;
      color: var(--text-muted);
    }}

    /* Health Gauge */
    .gauge-box {{
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-width: 150px;
    }}
    .gauge-wrap {{
      position: relative;
      width: 132px;
      height: 132px;
    }}
    .gauge-wrap svg {{
      transform: rotate(-90deg);
      filter: drop-shadow(0 0 12px {score_hex}80);
    }}
    .gauge-center {{
      position: absolute;
      inset: 0;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
    }}
    .gauge-num {{
      font-size: 34px;
      font-weight: 800;
      line-height: 1;
      color: {score_hex};
    }}
    .gauge-label {{
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--text-muted);
      margin-top: 4px;
    }}
    .gauge-status {{
      margin-top: 8px;
      font-size: 13px;
      font-weight: 600;
      color: {score_hex};
    }}

    /* Metric Grid */
    .metrics-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 18px;
      margin-bottom: 24px;
    }}
    .metric-card {{
      padding: 22px 24px;
    }}
    .metric-kicker {{
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--text-muted);
      margin-bottom: 6px;
    }}
    .metric-big {{
      font-size: 30px;
      font-weight: 700;
      letter-spacing: -0.02em;
      margin-bottom: 6px;
    }}
    .metric-sub {{
      font-size: 13px;
      color: var(--text-muted);
      margin-bottom: 12px;
    }}
    .glow-bar {{
      height: 8px;
      width: 100%;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.1);
      overflow: hidden;
    }}
    .glow-bar span {{
      display: block;
      height: 100%;
      border-radius: 999px;
      background: linear-gradient(90deg, var(--accent-cyan), var(--accent-indigo), var(--accent-pink));
      box-shadow: 0 0 14px rgba(56, 189, 248, 0.65);
    }}

    /* Sections & Tables */
    .section-block {{
      padding: 28px 30px;
      margin-bottom: 24px;
    }}
    .section-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 20px;
    }}
    h2 {{
      font-size: 20px;
      font-weight: 700;
      letter-spacing: -0.01em;
    }}
    .sub-heading {{
      font-size: 15px;
      font-weight: 600;
      margin: 24px 0 12px;
      color: #e2e8f0;
    }}
    .total-pill {{
      padding: 8px 16px;
      border-radius: 999px;
      font-weight: 700;
      font-size: 14px;
      color: #ecfeff;
      background: linear-gradient(135deg, rgba(56,189,248,0.28), rgba(168,85,247,0.28));
      border: 1px solid rgba(186,230,253,0.4);
      box-shadow: 0 0 20px rgba(56,189,248,0.25);
    }}

    .table-wrap {{
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13.5px;
    }}
    th {{
      text-align: left;
      font-size: 11.5px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--text-muted);
      padding: 12px 12px;
      border-bottom: 1px solid rgba(255,255,255,0.14);
    }}
    td {{
      padding: 14px 12px;
      border-bottom: 1px solid rgba(255,255,255,0.08);
      vertical-align: top;
    }}
    tr:last-child td {{ border-bottom: none; }}
    .proc-title {{ font-weight: 600; color: #fff; font-size: 14px; }}
    .proc-sub {{ font-size: 12px; color: var(--text-muted); margin-top: 2px; }}
    .inst-tag {{
      display: inline-block;
      font-size: 11px;
      font-weight: 600;
      padding: 1px 6px;
      border-radius: 999px;
      background: rgba(255,255,255,0.12);
      color: #cbd5e1;
      margin-left: 4px;
    }}
    .metric-val {{ font-weight: 600; white-space: nowrap; }}
    .mini-bar {{
      margin-top: 6px;
      height: 5px;
      width: 110px;
      border-radius: 999px;
      background: rgba(255,255,255,0.1);
      overflow: hidden;
    }}
    .mini-bar span {{ display: block; height: 100%; border-radius: 999px; }}
    .explain-col {{ max-width: 440px; }}
    .explain-what {{ color: #f1f5f9; margin-bottom: 4px; }}
    .explain-why, .explain-tip {{ font-size: 12.5px; color: var(--text-muted); margin-top: 2px; }}
    .explain-tip strong {{ color: var(--accent-cyan); }}

    .pill {{
      display: inline-block;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 600;
      white-space: nowrap;
    }}
    .pill-safe {{ background: rgba(52, 211, 153, 0.16); color: #6ee7b7; border: 1px solid rgba(52, 211, 153, 0.38); }}
    .pill-caution {{ background: rgba(251, 191, 36, 0.16); color: #fde68a; border: 1px solid rgba(251, 191, 36, 0.38); }}
    .pill-system {{ background: rgba(251, 113, 133, 0.16); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.38); }}

    .disk-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 16px;
    }}
    .disk-cat-card {{
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid rgba(255, 255, 255, 0.13);
      border-radius: 18px;
      padding: 18px 20px;
    }}
    .disk-cat-head {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }}
    .disk-cat-title {{ font-weight: 600; font-size: 15px; }}
    .disk-cat-desc {{ font-size: 12.5px; color: var(--text-muted); margin-top: 3px; }}
    .disk-cat-right {{ text-align: right; white-space: nowrap; }}
    .disk-size {{ font-size: 20px; font-weight: 700; color: #bae6fd; }}
    .disk-cmd-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-top: 12px;
      padding: 7px 10px;
      border-radius: 10px;
      background: rgba(2, 6, 23, 0.45);
      border: 1px solid rgba(255, 255, 255, 0.09);
      font-size: 12px;
    }}
    .copy-btn {{
      background: rgba(56, 189, 248, 0.18);
      color: #bae6fd;
      border: 1px solid rgba(56, 189, 248, 0.35);
      border-radius: 8px;
      padding: 4px 10px;
      font-size: 11.5px;
      font-weight: 600;
      cursor: pointer;
    }}
    .copy-btn:hover {{ background: rgba(56, 189, 248, 0.32); }}
    .cat-chip {{
      font-size: 11.5px;
      padding: 2px 8px;
      border-radius: 8px;
      background: rgba(129, 140, 248, 0.18);
      color: #c7d2fe;
      border: 1px solid rgba(129, 140, 248, 0.3);
      white-space: nowrap;
    }}
    .num-col {{ white-space: nowrap; }}
    .glossary-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 14px;
    }}
    .glossary-item {{
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 16px;
      padding: 14px 16px;
    }}
    .glossary-term {{
      font-weight: 700;
      font-size: 13.5px;
      color: var(--accent-cyan);
      margin-bottom: 4px;
    }}
    .glossary-def {{
      font-size: 12.5px;
      color: var(--text-muted);
      line-height: 1.45;
    }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 12px;
      color: #cbd5e1;
      word-break: break-all;
    }}
    .muted {{ color: var(--text-muted); }}
    footer {{
      text-align: center;
      font-size: 12.5px;
      color: var(--text-muted);
      margin-top: 16px;
    }}
    @media (max-width: 760px) {{
      .hero {{ grid-template-columns: 1fr; text-align: left; }}
    }}
  </style>
</head>
<body>
  <div class="orb orb-1"></div>
  <div class="orb orb-2"></div>
  <div class="orb orb-3"></div>

  <main class="container">
    <header class="glass-card hero">
      <div>
        <div class="brand-tag">&#9889; WhySlow v{_esc(__version__)} &middot; Diagnostic Snapshot</div>
        <h1>Why Is My PC Slow?</h1>
        <p class="verdict">{_esc(system.bottleneck_summary)}</p>
        <div class="meta-row">
          <span><strong>Host:</strong> {_esc(system.hostname)}</span>
          <span><strong>OS:</strong> {_esc(system.os_name)}</span>
          <span><strong>Cores:</strong> {system.cpu_cores_logical} logical</span>
          <span><strong>Uptime:</strong> {system.uptime_hours:.1f} hrs</span>
          <span><strong>Captured:</strong> {_esc(system.timestamp[:19].replace('T', ' '))} UTC</span>
        </div>
      </div>
      <div class="gauge-box">
        <div class="gauge-wrap">
          <svg width="132" height="132" viewBox="0 0 132 132">
            <circle cx="66" cy="66" r="52" stroke="rgba(255,255,255,0.12)" stroke-width="10" fill="none" />
            <circle cx="66" cy="66" r="52" stroke="{score_hex}" stroke-width="10" fill="none"
              stroke-linecap="round" stroke-dasharray="{circumference:.1f}" stroke-dashoffset="{dash_offset:.1f}" />
          </svg>
          <div class="gauge-center">
            <div class="gauge-num">{system.health_score}</div>
            <div class="gauge-label">Health</div>
          </div>
        </div>
        <div class="gauge-status">{_esc(system.health_status)}</div>
      </div>
    </header>

    <section class="metrics-grid">
      <div class="glass-card metric-card">
        <div class="metric-kicker">CPU Load</div>
        <div class="metric-big">{system.cpu_percent:.1f}%</div>
        <div class="metric-sub">{system.cpu_cores_logical} logical cores active</div>
        <div class="glow-bar"><span style="width:{min(100.0, max(3.0, system.cpu_percent)):.1f}%"></span></div>
      </div>
      <div class="glass-card metric-card">
        <div class="metric-kicker">Memory (RAM)</div>
        <div class="metric-big">{system.ram_percent:.1f}%</div>
        <div class="metric-sub">{system.ram_used_gb:.2f} GB used / {system.ram_total_gb:.2f} GB total ({system.ram_available_gb:.2f} GB free)</div>
        <div class="glow-bar"><span style="width:{min(100.0, max(3.0, system.ram_percent)):.1f}%"></span></div>
      </div>
      <div class="glass-card metric-card">
        <div class="metric-kicker">Primary Disk ({_esc(system.disk_mount)})</div>
        <div class="metric-big">{system.disk_percent:.1f}%</div>
        <div class="metric-sub">{system.disk_used_gb:.1f} GB used / {system.disk_total_gb:.1f} GB ({system.disk_free_gb:.1f} GB free)</div>
        <div class="glow-bar"><span style="width:{min(100.0, max(3.0, system.disk_percent)):.1f}%"></span></div>
      </div>
      <div class="glass-card metric-card">
        <div class="metric-kicker">Reclaimable Space</div>
        <div class="metric-big">{_esc(reclaimable_human)}</div>
        <div class="metric-sub">{_esc(reclaimable_sub)}</div>
        <div class="glow-bar"><span style="width:{'100' if (disk and disk.total_bytes > 0) else '12'}%"></span></div>
      </div>
    </section>

    <section class="glass-card section-block">
      <div class="section-header">
        <div>
          <h2>Plain-English Bottleneck Explainer</h2>
          <p class="muted">Top resource consumers translated into human language with safety guidance.</p>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Process</th>
              <th>Memory</th>
              <th>CPU</th>
              <th>Safety</th>
              <th>Plain-English Explanation &amp; Quick Fix</th>
            </tr>
          </thead>
          <tbody>
            {process_tbody}
          </tbody>
        </table>
      </div>
    </section>

    {disk_section_html}

    {startup_section_html}

    {network_section_html}

    {hardware_section_html}

    <section class="glass-card section-block">
      <div class="section-header">
        <div>
          <h2>What Do These Terms Mean?</h2>
          <p class="muted">Plain-English glossary for anyone new to PC diagnostics.</p>
        </div>
      </div>
      <div class="glossary-grid">
        <div class="glossary-item">
          <div class="glossary-term">CPU (Processor)</div>
          <div class="glossary-def">Your computer&apos;s brain that runs calculations; when it stays near 100%, apps and clicks feel laggy.</div>
        </div>
        <div class="glossary-item">
          <div class="glossary-term">RAM (Memory)</div>
          <div class="glossary-def">Your PC&apos;s short-term workbench for open apps and browser tabs; when it fills up, switching windows slows down.</div>
        </div>
        <div class="glossary-item">
          <div class="glossary-term">SSD SMART</div>
          <div class="glossary-def">A built-in self-check inside your storage drive that warns you early if the drive is getting hot or wearing out.</div>
        </div>
        <div class="glossary-item">
          <div class="glossary-term">DNS</div>
          <div class="glossary-def">The internet&apos;s phonebook that turns website names like google.com into server addresses; slow DNS makes pages hesitate before loading.</div>
        </div>
        <div class="glossary-item">
          <div class="glossary-term">Startup Items</div>
          <div class="glossary-def">Apps that launch automatically the moment you turn on your PC, which can slow down boot time and use memory in the background.</div>
        </div>
      </div>
    </section>

    <footer>
      Generated locally by <strong>WhySlow v{_esc(__version__)}</strong> &middot; 100% offline &amp; privacy-first &middot; Zero telemetry.
    </footer>
  </main>

  <script>
    function copyCmd(btn) {{
      const cmd = btn.getAttribute("data-cmd");
      if (!navigator.clipboard) return;
      navigator.clipboard.writeText(cmd).then(() => {{
        const orig = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => btn.textContent = orig, 1500);
      }});
    }}
  </script>
</body>
</html>
"""


def write_html_report(
    output_path: str | Path,
    system: SystemSnapshot,
    disk: DiskScanResult | None = None,
    startup: StartupAuditResult | None = None,
    network: NetworkDiagnostics | None = None,
    hardware: HardwareHealthReport | None = None,
) -> Path:
    """Render and write the Liquid Glass HTML report to disk."""
    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html_report(system, disk, startup, network, hardware), encoding="utf-8")
    return out
