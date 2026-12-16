"""Crisp Rich terminal rendering for WhySlow diagnostics, disk scans, and cleanups."""

from __future__ import annotations

import sys

from rich import box
from rich.console import Console
from rich.markup import escape as markup_escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from whyslow import __version__
from whyslow.cleaner import CleanReport
from whyslow.hardware import HardwareHealthReport
from whyslow.knowledge import ProcessInfo
from whyslow.network import NetworkDiagnostics
from whyslow.scanner import DiskScanResult, SystemSnapshot
from whyslow.snapshots import SnapshotRecord
from whyslow.startup import StartupAuditResult


def _ensure_safe_stdio() -> None:
    """Prevent UnicodeEncodeError on legacy Windows consoles (CP437/CP1252)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


_ensure_safe_stdio()
console = Console()

_ASCII_FALLBACKS = str.maketrans(
    {
        "\u2014": "--",  # em dash
        "\u2013": "-",   # en dash
        "\u00b7": "|",   # middle dot
        "\u2022": "*",   # bullet
        "\u2026": "...", # ellipsis
        "\u00b0": " deg ",  # degree sign
    }
)


def console_supports_utf8(target_console: Console | None = None) -> bool:
    """Return True if the target console encoding is UTF-8."""
    c = target_console or console
    enc = (getattr(c, "encoding", None) or "").lower()
    return enc.startswith("utf")


def _safe_str(value: object, target_console: Console | None = None) -> str:
    """Normalize text for safe rendering on both UTF-8 and legacy Windows CP437/CP1252 consoles."""
    text = str(value)
    if not console_supports_utf8(target_console):
        text = text.translate(_ASCII_FALLBACKS)
    return text


def _esc(value: object, target_console: Console | None = None) -> str:
    """Escape Rich markup tags and normalize Unicode for the target console."""
    return markup_escape(_safe_str(value, target_console))


def _safety_styled(safety: str) -> Text:
    if safety == "safe":
        return Text("Safe to close", style="bold green")
    if safety == "caution":
        return Text("Caution", style="bold yellow")
    return Text("Keep running", style="bold red")


def _disk_safety_styled(safety: str) -> Text:
    if safety == "safe":
        return Text("Safe", style="bold green")
    return Text("Re-creatable", style="bold yellow")


def _score_style(score: int) -> str:
    if score >= 80:
        return "bold green"
    if score >= 55:
        return "bold yellow"
    return "bold red"


def render_system_report(snapshot: SystemSnapshot, *, target_console: Console | None = None) -> None:
    """Render live CPU, RAM, Disk summary and plain-English process table."""
    c = target_console or console

    score_text = Text(f"Health {snapshot.health_score}/100 ({snapshot.health_status})", style=_score_style(snapshot.health_score))
    header = Text()
    header.append(f"WhySlow v{__version__}  ", style="bold cyan")
    header.append("|  ", style="dim")
    header.append(f"{_safe_str(snapshot.hostname, c)} ({_safe_str(snapshot.os_name, c)})  ", style="bold white")
    header.append("|  ", style="dim")
    header.append_text(score_text)

    stats = (
        f"[bold cyan]CPU:[/bold cyan] {snapshot.cpu_percent:.1f}% ({snapshot.cpu_cores_logical} cores)   "
        f"[bold magenta]RAM:[/bold magenta] {snapshot.ram_used_gb:.2f}/{snapshot.ram_total_gb:.2f} GB ({snapshot.ram_percent:.1f}%)   "
        f"[bold blue]Disk ({_esc(snapshot.disk_mount, c)}):[/bold blue] {snapshot.disk_used_gb:.1f}/{snapshot.disk_total_gb:.1f} GB ({snapshot.disk_percent:.1f}%)   "
        f"[dim]Uptime: {snapshot.uptime_hours:.1f}h[/dim]\n\n"
        f"[bold white]Diagnosis:[/bold white] {_esc(snapshot.bottleneck_summary, c)}"
    )

    c.print(Panel(stats, title=header, border_style="cyan", box=box.ROUNDED, padding=(1, 2)))

    table = Table(
        title="Plain-English Bottleneck Explainer (Top Resource Consumers)",
        box=box.ROUNDED,
        header_style="bold cyan",
        show_lines=True,
        expand=True,
    )
    table.add_column("Process", style="bold white", ratio=2)
    table.add_column("RAM", justify="right", style="magenta", no_wrap=True)
    table.add_column("CPU", justify="right", style="cyan", no_wrap=True)
    table.add_column("Safety", no_wrap=True)
    table.add_column("What It Is & Quick Fix", ratio=4)

    for proc in snapshot.top_processes:
        inst = f" [dim]x{proc.instances}[/dim]" if proc.instances > 1 else ""
        proc_cell = f"{_esc(proc.friendly_name, c)}{inst}\n[dim]{_esc(proc.name, c)} ({_esc(proc.category, c)})[/dim]"
        ram_cell = f"{proc.memory_mb:,.0f} MB\n[dim]{proc.memory_percent:.1f}%[/dim]"
        cpu_cell = f"{proc.cpu_percent:.1f}%"
        explain_cell = (
            f"{_esc(proc.what_it_is, c)}\n"
            f"[dim]Why:[/dim] {_esc(proc.why_hungry, c)}\n"
            f"[cyan]Tip:[/cyan] {_esc(proc.action_tip, c)}"
        )
        table.add_row(proc_cell, ram_cell, cpu_cell, _safety_styled(proc.safety), explain_cell)

    c.print(table)


def render_disk_report(disk: DiskScanResult, *, target_console: Console | None = None) -> None:
    """Render recoverable disk space breakdown by category and top space hogs."""
    c = target_console or console

    if not disk.categories:
        c.print(
            Panel(
                _safe_str(
                    f"Scanned {len(disk.scanned_roots)} root(s) in {disk.duration_seconds:.2f}s — no hidden GB space hogs found!",
                    c,
                ),
                title="[bold green]Deep Disk Space Scanner[/bold green]",
                border_style="green",
                box=box.ROUNDED,
            )
        )
        return

    table = Table(
        title=f"Deep Disk Space Scanner  |  Total Reclaimable: [bold green]{disk.total_human}[/bold green]  ({disk.duration_seconds:.2f}s)",
        box=box.ROUNDED,
        header_style="bold cyan",
        expand=True,
    )
    table.add_column("Category", style="bold white", ratio=2)
    table.add_column("Filter Key", style="dim cyan", no_wrap=True)
    table.add_column("Items", justify="right", no_wrap=True)
    table.add_column("Recoverable", justify="right", style="bold green", no_wrap=True)
    table.add_column("Safety", no_wrap=True)
    table.add_column("Notes", ratio=3)

    for cat in disk.categories:
        table.add_row(
            _esc(cat.label, c),
            _esc(cat.category, c),
            str(cat.item_count),
            cat.size_human,
            _disk_safety_styled(cat.safety),
            _esc(cat.description, c),
        )

    c.print(table)

    top_table = Table(
        title="Largest Individual Targets (Top 8)",
        box=box.SIMPLE_HEAVY,
        header_style="bold magenta",
        expand=True,
    )
    top_table.add_column("Size", justify="right", style="bold green", no_wrap=True)
    top_table.add_column("Category", style="cyan", no_wrap=True)
    top_table.add_column("Path", style="white", overflow="fold")

    for item in disk.items[:8]:
        top_table.add_row(item.size_human, _esc(item.category, c), _esc(item.path, c))

    c.print(top_table)
    c.print(
        "[dim]Next step:[/dim] Preview safe cleanup with [bold cyan]whyslow clean --dry-run[/bold cyan] "
        "or generate a visual report with [bold cyan]whyslow report[/bold cyan]."
    )


def render_clean_report(report: CleanReport, *, target_console: Console | None = None) -> None:
    """Render dry-run preview or applied cleanup results."""
    c = target_console or console
    is_dry = report.mode == "dry-run"
    title = (
        f"[bold yellow]DRY-RUN Preview[/bold yellow] (Est. Reclaimable: {report.estimated_human})"
        if is_dry
        else f"[bold green]Cleanup Complete[/bold green] (Freed: {report.freed_human})"
    )

    table = Table(title=title, box=box.ROUNDED, header_style="bold cyan", expand=True)
    table.add_column("Status", no_wrap=True)
    table.add_column("Category", style="cyan", no_wrap=True)
    table.add_column("Size", justify="right", style="bold green", no_wrap=True)
    table.add_column("Path", overflow="fold")
    table.add_column("Details", style="dim")

    status_styles = {
        "would_clean": "yellow",
        "cleaned": "bold green",
        "partial": "yellow",
        "skipped": "dim",
        "blocked": "bold red",
        "error": "bold red",
    }

    for rec in report.records:
        style = status_styles.get(rec.status, "white")
        size_bytes = rec.estimated_bytes if is_dry else (rec.freed_bytes or rec.estimated_bytes)
        from whyslow.scanner import format_bytes

        table.add_row(
            f"[{style}]{rec.status}[/{style}]",
            _esc(rec.category, c),
            format_bytes(size_bytes),
            _esc(rec.path, c),
            _esc(rec.message, c),
        )

    c.print(table)
    c.print(f"[dim]Action snapshot logged to:[/dim] {_esc(report.history_path, c)}")
    if is_dry and report.records:
        c.print("[yellow]No files were deleted.[/yellow] Re-run with [bold]--apply[/bold] to execute.")


def render_process_explanation(name: str, info: ProcessInfo, *, target_console: Console | None = None) -> None:
    """Render a standalone plain-English explanation card for a single process."""
    c = target_console or console
    body = (
        f"[bold white]{_esc(info.friendly_name, c)}[/bold white] [dim]({_esc(name, c)} | {_esc(info.category, c)})[/dim]\n\n"
        f"[bold cyan]What it is:[/bold cyan] {_esc(info.what_it_is, c)}\n"
        f"[bold magenta]Why it uses resources:[/bold magenta] {_esc(info.why_hungry, c)}\n"
        f"[bold green]Safety:[/bold green] {info.safety.upper()}\n"
        f"[bold yellow]Recommended action:[/bold yellow] {_esc(info.action_tip, c)}"
    )
    c.print(Panel(body, title="[bold cyan]WhySlow Process Explainer[/bold cyan]", border_style="cyan", box=box.ROUNDED))


def _startup_safety_styled(safety: str) -> Text:
    if safety == "Safe to Disable":
        return Text("Safe to Disable", style="bold green")
    if safety == "Review":
        return Text("Review", style="bold yellow")
    return Text("Keep", style="bold red")


def _impact_styled(impact: str) -> Text:
    if impact == "High":
        return Text("High", style="bold red")
    if impact == "Medium":
        return Text("Medium", style="bold yellow")
    return Text("Low", style="bold green")


def render_startup_report(audit: StartupAuditResult, *, target_console: Console | None = None) -> None:
    """Render Windows Startup Impact Auditor table with safety & boot impact badges."""
    c = target_console or console

    c.print(
        Panel(
            f"[bold white]{audit.summary}[/bold white]\n"
            "[dim]Tip: Safely disable an HKCU or Startup Folder entry with "
            "[bold cyan]whyslow startup --disable \"<Name>\"[/bold cyan] (1-click undo via [bold cyan]whyslow undo --latest[/bold cyan]).[/dim]",
            title=f"[bold cyan]WhySlow v{__version__}  |  Startup Impact Auditor[/bold cyan]",
            border_style="cyan",
            box=box.ROUNDED,
        )
    )

    if not audit.items:
        return

    table = Table(
        title=f"Startup Entries ({len(audit.items)} found)",
        box=box.ROUNDED,
        header_style="bold cyan",
        show_lines=True,
        expand=True,
    )
    table.add_column("Startup App", style="bold white", ratio=2)
    table.add_column("Source", style="dim", no_wrap=True)
    table.add_column("Impact", no_wrap=True)
    table.add_column("Safety", no_wrap=True)
    table.add_column("Plain-English Description", ratio=4)

    for item in audit.items:
        ro_tag = " [dim](read-only)[/dim]" if not item.can_disable else ""
        app_cell = f"{_esc(item.friendly_name, c)}\n[dim]{_esc(item.name, c)}[/dim]{ro_tag}"
        table.add_row(
            app_cell,
            _esc(item.source, c),
            _impact_styled(item.impact),
            _startup_safety_styled(item.safety),
            _esc(item.description, c),
        )

    c.print(table)


def render_snapshots_list(snapshots: list[SnapshotRecord], *, target_console: Console | None = None) -> None:
    """Render recent reversible snapshots stored in `~/.whyslow/snapshots/`."""
    c = target_console or console
    if not snapshots:
        c.print("[dim]No reversible snapshots found in ~/.whyslow/snapshots/.[/dim]")
        return

    table = Table(
        title="WhySlow Reversible Snapshots",
        box=box.ROUNDED,
        header_style="bold cyan",
        expand=True,
    )
    table.add_column("Snapshot ID", style="bold cyan", no_wrap=True)
    table.add_column("Timestamp (UTC)", style="dim", no_wrap=True)
    table.add_column("Target", style="bold white")
    table.add_column("Action", style="magenta", no_wrap=True)
    table.add_column("Status", no_wrap=True)

    for snap in snapshots:
        status = "[dim green]Restored[/dim green]" if snap.restored else "[bold yellow]Active (Can Undo)[/bold yellow]"
        table.add_row(
            snap.id,
            snap.timestamp[:19].replace("T", " "),
            snap.target_name,
            snap.action_type,
            status,
        )

    c.print(table)
    c.print("[dim]Restore the latest snapshot with[/dim] [bold cyan]whyslow undo --latest[/bold cyan] [dim]or[/dim] [bold cyan]whyslow undo <id>[/bold cyan].")


def render_network_report(net: NetworkDiagnostics, *, target_console: Console | None = None) -> None:
    """Render 1-Click Network Doctor verdict, latency/DNS tables, throughput, and active processes."""
    c = target_console or console

    border = {"healthy": "green", "warning": "yellow", "critical": "red"}.get(net.status, "cyan")
    status_badge = {
        "healthy": "[bold green]HEALTHY[/bold green]",
        "warning": "[bold yellow]NEEDS ATTENTION[/bold yellow]",
        "critical": "[bold red]ISSUE DETECTED[/bold red]",
    }.get(net.status, "[bold cyan]INFO[/bold cyan]")

    summary_body = (
        f"{status_badge}  [bold white]{_esc(net.verdict, c)}[/bold white]\n\n"
        f"[bold cyan]Live Throughput:[/bold cyan]  Down [bold green]{net.download_kbps:,.1f} KB/s[/bold green]   "
        f"Up [bold magenta]{net.upload_kbps:,.1f} KB/s[/bold magenta]   "
        f"[dim](checked in {net.duration_seconds:.2f}s)[/dim]"
    )
    c.print(
        Panel(
            summary_body,
            title=f"[bold cyan]WhySlow v{__version__}  |  1-Click Network Doctor[/bold cyan]",
            border_style=border,
            box=box.ROUNDED,
            padding=(1, 2),
        )
    )

    # Ping + DNS comparison table
    probe_table = Table(
        title="Internet Latency & DNS Speed Comparison",
        box=box.ROUNDED,
        header_style="bold cyan",
        expand=True,
    )
    probe_table.add_column("Check", style="bold white", ratio=2)
    probe_table.add_column("Target", style="dim", no_wrap=True)
    probe_table.add_column("Latency", justify="right", no_wrap=True)
    probe_table.add_column("Status", no_wrap=True)

    sep = "·" if console_supports_utf8(c) else "-"
    for p in net.pings:
        lat = f"[bold green]{p.latency_ms:.1f} ms[/bold green]" if (p.reachable and p.latency_ms is not None) else "[bold red]Timeout[/bold red]"
        st = "[green]Reachable[/green]" if p.reachable else f"[red]{_esc(p.error or 'Unreachable', c)}[/red]"
        probe_table.add_row(f"Ping {sep} {_esc(p.label, c)}", _esc(p.target, c), lat, st)

    for d in net.dns_probes:
        if d.reachable and d.latency_ms is not None:
            style = "bold green" if d.latency_ms < 60 else ("bold yellow" if d.latency_ms < 120 else "bold red")
            lat = f"[{style}]{d.latency_ms:.1f} ms[/{style}]"
            st = "[green]OK[/green]"
        else:
            lat = "[bold red]Failed[/bold red]"
            st = f"[red]{_esc(d.error or 'Unreachable', c)}[/red]"
        probe_table.add_row(f"DNS {sep} {_esc(d.label, c)}", _esc(d.resolver, c), lat, st)

    c.print(probe_table)

    if net.active_processes:
        proc_table = Table(
            title="Active Network-Heavy Processes",
            box=box.SIMPLE_HEAVY,
            header_style="bold magenta",
            expand=True,
        )
        proc_table.add_column("Application", style="bold white", ratio=3)
        proc_table.add_column("Process", style="dim", ratio=2)
        proc_table.add_column("Established", justify="right", style="bold green", no_wrap=True)
        proc_table.add_column("Total Sockets", justify="right", style="cyan", no_wrap=True)

        for proc in net.active_processes:
            proc_table.add_row(
                proc.friendly_name,
                proc.name,
                str(proc.established),
                str(proc.connections),
            )
        c.print(proc_table)


def _hw_verdict_styled(verdict: str) -> Text:
    v = verdict.lower()
    if v in ("excellent", "healthy", "normal"):
        return Text(verdict, style="bold green")
    if v in ("good", "warm", "warning"):
        return Text(verdict, style="bold yellow")
    if v in ("degraded", "critical", "throttling suspected"):
        return Text(verdict, style="bold red")
    return Text(verdict, style="dim")


def render_hardware_report(hw: HardwareHealthReport, *, target_console: Console | None = None) -> None:
    """Render Hardware Health & Thermal Diagnostics (Battery Wear, SSD SMART, CPU Frequency)."""
    c = target_console or console

    border = {"healthy": "green", "warning": "yellow", "critical": "red"}.get(hw.overall_status, "cyan")
    badge = {
        "healthy": "[bold green]HEALTHY[/bold green]",
        "warning": "[bold yellow]NEEDS ATTENTION[/bold yellow]",
        "critical": "[bold red]CRITICAL[/bold red]",
    }.get(hw.overall_status, "[bold cyan]INFO[/bold cyan]")

    summary_body = (
        f"{badge}  [bold white]{_esc(hw.summary, c)}[/bold white]\n"
        f"[dim]OS: {_esc(hw.os_name, c)}  |  Checked in {hw.duration_seconds:.2f}s[/dim]"
    )
    c.print(
        Panel(
            summary_body,
            title=f"[bold cyan]WhySlow v{__version__}  |  Hardware Health & Thermals[/bold cyan]",
            border_style=border,
            box=box.ROUNDED,
            padding=(1, 2),
        )
    )

    # Battery & CPU Thermal summary table
    overview = Table(
        title="Battery Wear & CPU Thermal / Frequency Check",
        box=box.ROUNDED,
        header_style="bold cyan",
        show_lines=True,
        expand=True,
    )
    overview.add_column("Subsystem", style="bold white", no_wrap=True)
    overview.add_column("Verdict", no_wrap=True)
    overview.add_column("Details", ratio=4)

    overview.add_row(
        "Laptop Battery",
        _hw_verdict_styled(hw.battery.verdict),
        _esc(hw.battery.details, c),
    )
    overview.add_row(
        "CPU Frequency & Thermals",
        _hw_verdict_styled(hw.cpu_thermal.verdict),
        _esc(hw.cpu_thermal.details, c),
    )
    c.print(overview)

    # Physical Disks / SSD SMART table
    if hw.disks:
        disk_table = Table(
            title=f"SSD / Physical Disk Health ({len(hw.disks)} drive(s))",
            box=box.ROUNDED,
            header_style="bold magenta",
            expand=True,
        )
        disk_table.add_column("Drive", style="bold white", ratio=3)
        disk_table.add_column("Type", style="cyan", no_wrap=True)
        disk_table.add_column("Size", justify="right", no_wrap=True)
        disk_table.add_column("Status", no_wrap=True)
        disk_table.add_column("Temp", justify="right", no_wrap=True)
        disk_table.add_column("Wear", justify="right", no_wrap=True)
        disk_table.add_column("Power-On", justify="right", no_wrap=True)
        disk_table.add_column("Verdict", no_wrap=True)

        dash = "—" if console_supports_utf8(c) else "-"
        deg = "°C" if console_supports_utf8(c) else "C"
        for d in hw.disks:
            size_str = f"{d.size_gb:,.1f} GB" if d.size_gb is not None else dash
            temp_str = f"{d.temperature_c}{deg}" if d.temperature_c is not None else f"[dim]{dash}[/dim]"
            wear_str = f"{d.wear_percent}%" if d.wear_percent is not None else f"[dim]{dash}[/dim]"
            poh_str = f"{d.power_on_hours:,}h" if d.power_on_hours is not None else f"[dim]{dash}[/dim]"
            disk_table.add_row(
                _esc(d.name, c),
                _esc(d.media_type, c),
                size_str,
                f"{_esc(d.health_status, c)} ({_esc(d.operational_status, c)})",
                temp_str,
                wear_str,
                poh_str,
                _hw_verdict_styled(d.verdict),
            )
        c.print(disk_table)
    else:
        c.print("[dim]No physical disk SMART telemetry available on this platform/privilege level.[/dim]")


def render_quick_summary(
    snapshot: SystemSnapshot,
    disk: DiskScanResult | None = None,
    *,
    target_console: Console | None = None,
) -> None:
    """Render a jargon-free, beginner-friendly plain-English PC checkup."""
    c = target_console or console
    score_style = _score_style(snapshot.health_score)

    if snapshot.health_score >= 80:
        mood = "Your PC is running smoothly right now."
    elif snapshot.health_score >= 55:
        mood = "Your PC is working moderately hard and may feel a bit sluggish."
    else:
        mood = "Your PC is under heavy load right now, which can make apps feel slow."

    lines: list[str] = [
        f"[{score_style}]Your PC health is {snapshot.health_score}/100 ({snapshot.health_status}).[/{score_style}] {mood}",
        "",
        "[bold cyan]Top 3 things using memory right now:[/bold cyan]",
    ]

    top3 = snapshot.top_processes[:3]
    if top3:
        for idx, proc in enumerate(top3, start=1):
            mem_str = f"{proc.memory_mb / 1024:.2f} GB" if proc.memory_mb >= 1024 else f"{proc.memory_mb:,.0f} MB"
            if proc.safety == "safe":
                hint = "safe to close if you aren't using it"
            elif proc.safety == "caution":
                hint = "save your work before closing"
            else:
                hint = "essential Windows/system part -- leave running"
            lines.append(f"  {idx}. [bold white]{_esc(proc.friendly_name, c)}[/bold white] -- {mem_str} ({hint})")
    else:
        lines.append("  No heavy apps detected right now.")

    lines.append("")
    lines.append("[bold cyan]Junk & temporary space you can safely free:[/bold cyan]")
    if disk is None:
        lines.append("  Disk scan was skipped (`--no-disk`). Run [bold]whyslow quick[/bold] without `--no-disk` to check reclaimable space.")
    elif disk.total_bytes > 0:
        lines.append(
            f"  You can safely free about [bold green]{disk.total_human}[/bold green] across "
            f"{len(disk.items)} old cache/temporary item(s)."
        )
    else:
        lines.append("  [bold green]0 B[/bold green] -- your folders already look clean!")

    lines.append(
        "  [dim]Safety promise: Nothing is deleted unless you explicitly type[/dim] [bold yellow]whyslow clean --apply[/bold yellow][dim].[/dim]"
    )
    lines.append("")
    lines.append("[bold cyan]Helpful next steps (copy and paste any one):[/bold cyan]")
    lines.append("  * [bold]whyslow report --open[/bold]   -- Open an easy-to-read visual report in your web browser")
    lines.append("  * [bold]whyslow clean --dry-run[/bold] -- Preview exactly which junk files can be removed (deletes nothing)")
    lines.append("  * [bold]whyslow startup[/bold]         -- See which apps slow down your PC when you turn it on")

    c.print(
        Panel(
            "\n".join(lines),
            title=f"[bold cyan]WhySlow v{__version__}  |  Quick Plain-English Checkup[/bold cyan]",
            border_style="cyan",
            box=box.ROUNDED,
            padding=(1, 2),
        )
    )
