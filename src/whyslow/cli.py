"""Typer CLI entrypoint for WhySlow."""

from __future__ import annotations

import json
import webbrowser
from pathlib import Path
from typing import Optional

import typer
from rich import box
from rich.table import Table

from whyslow import __version__
from whyslow.cleaner import clean_items, load_history
from whyslow.knowledge import explain_process
from whyslow.report import write_html_report
from whyslow.scanner import DISK_CATEGORIES, scan_disk, scan_system
from whyslow.ui import (
    console,
    render_clean_report,
    render_disk_report,
    render_process_explanation,
    render_system_report,
)

app = typer.Typer(
    name="whyslow",
    help="1-Command 'Why Is My PC Slow?' Doctor & Safe Reversible Disk/RAM Optimizer.",
    no_args_is_help=False,
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"whyslow {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Show WhySlow version and exit.",
    ),
) -> None:
    """Run live bottleneck diagnostics and deep disk scan when invoked with no subcommand."""
    if ctx.invoked_subcommand is None:
        scan()


@app.command()
def scan(
    no_disk: bool = typer.Option(False, "--no-disk", help="Skip the deep disk space scan (instant CPU/RAM check)."),
    path: Optional[list[Path]] = typer.Option(
        None,
        "--path",
        "-p",
        help="Target directory to scan for stale node_modules / venvs / __pycache__ (repeatable).",
    ),
    stale_days: int = typer.Option(30, "--stale-days", min=1, help="Days untouched before node_modules is flagged stale."),
    top: int = typer.Option(10, "--top", min=1, max=30, help="Number of top resource-hog processes to display."),
    no_system_caches: bool = typer.Option(False, "--no-system-caches", help="Skip scanning global pip/uv/npm/HF/%TEMP% caches."),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON instead of Rich tables."),
) -> None:
    """Diagnose live CPU/RAM bottlenecks in plain English and scan for hidden disk space hogs."""
    with console.status("[cyan]Sampling live CPU, RAM, and top processes...[/cyan]", spinner="dots"):
        sys_snap = scan_system(top_n=top)

    disk_res = None
    if not no_disk:
        with console.status("[cyan]Scanning developer caches and stale folders...[/cyan]", spinner="dots"):
            disk_res = scan_disk(
                roots=path,
                stale_days=stale_days,
                include_system_caches=not no_system_caches,
            )

    if json_output:
        payload = {
            "system": sys_snap.to_dict(),
            "disk": disk_res.to_dict() if disk_res else None,
        }
        print(json.dumps(payload, indent=2))
        return

    render_system_report(sys_snap)
    if disk_res is not None:
        console.print()
        render_disk_report(disk_res)


@app.command()
def clean(
    dry_run: bool = typer.Option(True, "--dry-run/--no-dry-run", help="Preview what would be cleaned without deleting anything (default)."),
    apply: bool = typer.Option(False, "--apply", help="Execute the cleanup (overrides --dry-run after confirmation)."),
    category: Optional[list[str]] = typer.Option(
        None,
        "--category",
        "-c",
        help=f"Filter by category key ({', '.join(DISK_CATEGORIES.keys())}). Repeatable.",
    ),
    path: Optional[list[Path]] = typer.Option(None, "--path", "-p", help="Target directory to scan before cleaning."),
    stale_days: int = typer.Option(30, "--stale-days", min=1, help="Stale threshold in days for node_modules."),
    no_system_caches: bool = typer.Option(False, "--no-system-caches", help="Exclude global pip/uv/npm/HF/%TEMP% caches."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip interactive confirmation prompt when using --apply."),
    history_file: Optional[Path] = typer.Option(None, "--history-file", hidden=True, help="Custom history.json path."),
) -> None:
    """Safely clean stale dev folders and caches (dry-run by default; logs every run to ~/.whyslow/history.json)."""
    if category:
        unknown = [c for c in category if c.lower() not in DISK_CATEGORIES]
        if unknown:
            console.print(
                f"[bold red]Unknown category:[/bold red] {', '.join(unknown)}. "
                f"Valid keys: {', '.join(DISK_CATEGORIES.keys())}"
            )
            raise typer.Exit(code=2)

    effective_dry_run = False if apply else dry_run

    with console.status("[cyan]Scanning reclaimable targets...[/cyan]", spinner="dots"):
        disk_res = scan_disk(
            roots=path,
            stale_days=stale_days,
            include_system_caches=not no_system_caches,
        )

    selected_cats = [c.lower() for c in category] if category else None
    preview_items = [
        i for i in disk_res.items if selected_cats is None or i.category.lower() in selected_cats
    ]

    if not preview_items:
        console.print("[green]Nothing to clean for the selected scope.[/green]")
        return

    if not effective_dry_run and not yes:
        preview = clean_items(preview_items, categories=selected_cats, dry_run=True, record_history=False)
        render_clean_report(preview)
        confirmed = typer.confirm(
            f"Proceed with cleaning {len(preview.records)} target(s) (~{preview.estimated_human})?",
            default=False,
        )
        if not confirmed:
            console.print("[yellow]Cleanup cancelled. No files were touched.[/yellow]")
            raise typer.Exit(code=0)

    result = clean_items(
        preview_items,
        categories=selected_cats,
        dry_run=effective_dry_run,
        history_path=history_file,
        record_history=True,
    )
    render_clean_report(result)


@app.command()
def report(
    output: Path = typer.Option(Path("whyslow_report.html"), "--output", "-o", help="Output path for the Liquid Glass HTML report."),
    no_disk: bool = typer.Option(False, "--no-disk", help="Skip disk scan in the generated report."),
    path: Optional[list[Path]] = typer.Option(None, "--path", "-p", help="Target directory to scan for the report."),
    stale_days: int = typer.Option(30, "--stale-days", min=1, help="Stale threshold in days for node_modules."),
    no_system_caches: bool = typer.Option(False, "--no-system-caches", help="Exclude global caches from disk scan."),
    open_browser: bool = typer.Option(False, "--open", help="Automatically open the generated report in your default browser."),
) -> None:
    """Generate a Liquid Glass transparent HTML diagnostic report (`whyslow_report.html`)."""
    with console.status("[cyan]Collecting live system diagnostics...[/cyan]", spinner="dots"):
        sys_snap = scan_system(top_n=12)

    disk_res = None
    if not no_disk:
        with console.status("[cyan]Scanning disk for reclaimable space...[/cyan]", spinner="dots"):
            disk_res = scan_disk(
                roots=path,
                stale_days=stale_days,
                include_system_caches=not no_system_caches,
            )

    written = write_html_report(output, sys_snap, disk_res)
    console.print(f"[bold green]Liquid Glass diagnostic report written to:[/bold green] {written}")

    if open_browser:
        webbrowser.open(written.as_uri())


@app.command()
def explain(
    process_name: str = typer.Argument(..., help="Process name to explain in plain English (e.g. vmmemWSL, MsMpEng.exe)."),
) -> None:
    """Explain what a Windows/dev process does, why it uses resources, and whether it's safe to close."""
    info = explain_process(process_name)
    render_process_explanation(process_name, info)


@app.command()
def history(
    limit: int = typer.Option(10, "--limit", "-n", min=1, max=50, help="Number of recent cleanup snapshots to show."),
    history_file: Optional[Path] = typer.Option(None, "--history-file", hidden=True, help="Custom history.json path."),
) -> None:
    """Show recent WhySlow cleanup snapshots logged in `~/.whyslow/history.json`."""
    entries = load_history(history_path=history_file)
    if not entries:
        console.print("[dim]No cleanup history recorded yet. Run `whyslow clean --dry-run` to start.[/dim]")
        return

    table = Table(title="WhySlow Action History", box=box.ROUNDED, header_style="bold cyan", expand=True)
    table.add_column("Timestamp (UTC)", style="dim", no_wrap=True)
    table.add_column("Mode", no_wrap=True)
    table.add_column("Categories", style="cyan")
    table.add_column("Items", justify="right")
    table.add_column("Est. / Freed", justify="right", style="bold green")

    for entry in reversed(entries[-limit:]):
        mode = entry.get("mode", "dry-run")
        mode_str = f"[yellow]{mode}[/yellow]" if mode == "dry-run" else f"[bold green]{mode}[/bold green]"
        amount = entry.get("total_estimated_human", "0 B") if mode == "dry-run" else entry.get("total_freed_human", "0 B")
        table.add_row(
            str(entry.get("timestamp", ""))[:19].replace("T", " "),
            mode_str,
            ", ".join(entry.get("categories", [])),
            str(entry.get("item_count", 0)),
            amount,
        )

    console.print(table)
