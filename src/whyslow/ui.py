"""Crisp Rich terminal rendering for WhySlow diagnostics, disk scans, and cleanups."""

from __future__ import annotations

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from whyslow import __version__
from whyslow.cleaner import CleanReport
from whyslow.knowledge import ProcessInfo
from whyslow.scanner import DiskScanResult, SystemSnapshot

console = Console()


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
    header.append(f"{snapshot.hostname} ({snapshot.os_name})  ", style="bold white")
    header.append("|  ", style="dim")
    header.append_text(score_text)

    stats = (
        f"[bold cyan]CPU:[/bold cyan] {snapshot.cpu_percent:.1f}% ({snapshot.cpu_cores_logical} cores)   "
        f"[bold magenta]RAM:[/bold magenta] {snapshot.ram_used_gb:.2f}/{snapshot.ram_total_gb:.2f} GB ({snapshot.ram_percent:.1f}%)   "
        f"[bold blue]Disk ({snapshot.disk_mount}):[/bold blue] {snapshot.disk_used_gb:.1f}/{snapshot.disk_total_gb:.1f} GB ({snapshot.disk_percent:.1f}%)   "
        f"[dim]Uptime: {snapshot.uptime_hours:.1f}h[/dim]\n\n"
        f"[bold white]Diagnosis:[/bold white] {snapshot.bottleneck_summary}"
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
        proc_cell = f"{proc.friendly_name}{inst}\n[dim]{proc.name} ({proc.category})[/dim]"
        ram_cell = f"{proc.memory_mb:,.0f} MB\n[dim]{proc.memory_percent:.1f}%[/dim]"
        cpu_cell = f"{proc.cpu_percent:.1f}%"
        explain_cell = (
            f"{proc.what_it_is}\n"
            f"[dim]Why:[/dim] {proc.why_hungry}\n"
            f"[cyan]Tip:[/cyan] {proc.action_tip}"
        )
        table.add_row(proc_cell, ram_cell, cpu_cell, _safety_styled(proc.safety), explain_cell)

    c.print(table)


def render_disk_report(disk: DiskScanResult, *, target_console: Console | None = None) -> None:
    """Render recoverable disk space breakdown by category and top space hogs."""
    c = target_console or console

    if not disk.categories:
        c.print(
            Panel(
                f"Scanned {len(disk.scanned_roots)} root(s) in {disk.duration_seconds:.2f}s — no hidden GB space hogs found!",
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
            cat.label,
            cat.category,
            str(cat.item_count),
            cat.size_human,
            _disk_safety_styled(cat.safety),
            cat.description,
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
        top_table.add_row(item.size_human, item.category, item.path)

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
            rec.category,
            format_bytes(size_bytes),
            rec.path,
            rec.message,
        )

    c.print(table)
    c.print(f"[dim]Action snapshot logged to:[/dim] {report.history_path}")
    if is_dry and report.records:
        c.print("[yellow]No files were deleted.[/yellow] Re-run with [bold]--apply[/bold] to execute.")


def render_process_explanation(name: str, info: ProcessInfo, *, target_console: Console | None = None) -> None:
    """Render a standalone plain-English explanation card for a single process."""
    c = target_console or console
    body = (
        f"[bold white]{info.friendly_name}[/bold white] [dim]({name} | {info.category})[/dim]\n\n"
        f"[bold cyan]What it is:[/bold cyan] {info.what_it_is}\n"
        f"[bold magenta]Why it uses resources:[/bold magenta] {info.why_hungry}\n"
        f"[bold green]Safety:[/bold green] {info.safety.upper()}\n"
        f"[bold yellow]Recommended action:[/bold yellow] {info.action_tip}"
    )
    c.print(Panel(body, title="[bold cyan]WhySlow Process Explainer[/bold cyan]", border_style="cyan", box=box.ROUNDED))
