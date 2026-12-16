"""Typer CLI entrypoint for WhySlow."""

from __future__ import annotations

import contextlib
import json
import webbrowser
from pathlib import Path
from typing import Iterator, Optional

import typer
from rich import box
from rich.table import Table

from whyslow import __version__
from whyslow.cleaner import clean_items, load_history
from whyslow.hardware import run_hardware_health_check
from whyslow.knowledge import explain_process
from whyslow.mcp_server import run_stdio_mcp_server
from whyslow.network import run_network_diagnostics
from whyslow.report import write_html_report
from whyslow.scanner import DISK_CATEGORIES, scan_disk, scan_system
from whyslow.snapshots import list_snapshots, restore_snapshot
from whyslow.startup import disable_startup_item, scan_startup_items
from whyslow.ui import (
    console,
    console_supports_utf8,
    render_clean_report,
    render_disk_report,
    render_hardware_report,
    render_network_report,
    render_process_explanation,
    render_quick_summary,
    render_snapshots_list,
    render_startup_report,
    render_system_report,
)

app = typer.Typer(
    name="whyslow",
    help="1-Command 'Why Is My PC Slow?' Doctor & Safe Reversible Disk/RAM Optimizer.",
    epilog=(
        "Examples:\n"
        "  whyslow quick                   Friendly plain-English checkup (great for beginners)\n"
        "  whyslow scan --no-disk --json   Instant CPU/RAM JSON for scripts, jq & PowerShell\n"
        "  whyslow report --open           Generate Liquid Glass HTML report & open in browser\n"
        "  whyslow startup --json          Audit Windows startup apps as JSON\n"
        "  whyslow net --json              Run ping, DNS & throughput diagnostics as JSON\n"
        "  whyslow health --json           Check battery wear, SSD SMART & CPU thermals as JSON"
    ),
    no_args_is_help=False,
    add_completion=False,
)


@contextlib.contextmanager
def _status(message: str, *, silent: bool = False) -> Iterator[None]:
    """Show a Rich spinner only when not emitting machine-readable JSON."""
    if silent:
        yield
        return
    spinner = "dots" if console_supports_utf8(console) else "line"
    with console.status(message, spinner=spinner):
        yield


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
def quick(
    no_disk: bool = typer.Option(False, "--no-disk", help="Skip the disk space check for an instant 1-second summary."),
    path: Optional[list[Path]] = typer.Option(None, "--path", "-p", help="Optional folder to check for reclaimable junk."),
    stale_days: int = typer.Option(30, "--stale-days", min=1, help="Days untouched before old folders are flagged."),
    no_system_caches: bool = typer.Option(False, "--no-system-caches", help="Skip scanning global OS/package caches."),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON instead of the friendly card."),
) -> None:
    """Beginner-friendly, jargon-free PC health checkup (never deletes anything)."""
    with _status("[cyan]Checking your PC health...[/cyan]", silent=json_output):
        sys_snap = scan_system(top_n=5)

    disk_res = None
    if not no_disk:
        with _status("[cyan]Checking how much junk space can be safely freed...[/cyan]", silent=json_output):
            disk_res = scan_disk(
                roots=path,
                stale_days=stale_days,
                include_system_caches=not no_system_caches,
            )

    if json_output:
        payload = {
            "health_score": sys_snap.health_score,
            "health_status": sys_snap.health_status,
            "summary": sys_snap.bottleneck_summary,
            "top_memory_apps": [p.to_dict() for p in sys_snap.top_processes[:3]],
            "reclaimable_bytes": disk_res.total_bytes if disk_res else None,
            "reclaimable_human": disk_res.total_human if disk_res else None,
            "safe_note": "Nothing is deleted unless you explicitly type `whyslow clean --apply`.",
        }
        print(json.dumps(payload, indent=2))
        return

    render_quick_summary(sys_snap, disk_res)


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
    with _status("[cyan]Sampling live CPU, RAM, and top processes...[/cyan]", silent=json_output):
        sys_snap = scan_system(top_n=top)

    disk_res = None
    if not no_disk:
        with _status("[cyan]Scanning developer caches and stale folders...[/cyan]", silent=json_output):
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

    with _status("[cyan]Scanning reclaimable targets...[/cyan]"):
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
    no_startup: bool = typer.Option(False, "--no-startup", help="Skip Startup Impact Auditor in the generated report."),
    no_net: bool = typer.Option(False, "--no-net", help="Skip 1-Click Network Doctor in the generated report."),
    no_health: bool = typer.Option(False, "--no-health", help="Skip Hardware Health & Thermals in the generated report."),
    path: Optional[list[Path]] = typer.Option(None, "--path", "-p", help="Target directory to scan for the report."),
    stale_days: int = typer.Option(30, "--stale-days", min=1, help="Stale threshold in days for node_modules."),
    no_system_caches: bool = typer.Option(False, "--no-system-caches", help="Exclude global caches from disk scan."),
    open_browser: bool = typer.Option(False, "--open", help="Automatically open the generated report in your default browser."),
) -> None:
    """Generate a Liquid Glass transparent HTML diagnostic report (`whyslow_report.html`)."""
    with _status("[cyan]Collecting live system diagnostics...[/cyan]"):
        sys_snap = scan_system(top_n=12)

    disk_res = None
    if not no_disk:
        with _status("[cyan]Scanning disk for reclaimable space...[/cyan]"):
            disk_res = scan_disk(
                roots=path,
                stale_days=stale_days,
                include_system_caches=not no_system_caches,
            )

    startup_res = None
    if not no_startup:
        with _status("[cyan]Auditing Windows startup items...[/cyan]"):
            startup_res = scan_startup_items()

    net_res = None
    if not no_net:
        with _status("[cyan]Running 1-Click Network Doctor...[/cyan]"):
            net_res = run_network_diagnostics()

    hw_res = None
    if not no_health:
        with _status("[cyan]Checking battery wear, SSD SMART & CPU thermals...[/cyan]"):
            hw_res = run_hardware_health_check()

    written = write_html_report(output, sys_snap, disk_res, startup_res, net_res, hw_res)
    console.print(f"[bold green]Liquid Glass diagnostic report written to:[/bold green] {written}")

    if open_browser:
        webbrowser.open(written.as_uri())


@app.command()
def startup(
    disable: Optional[str] = typer.Option(
        None,
        "--disable",
        "-d",
        help="Safely disable an HKCU or Startup Folder item by name (saves a 1-click undo snapshot first).",
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON instead of Rich tables."),
) -> None:
    """Audit Windows startup apps with plain-English boot impact & safe reversible disabling."""
    if disable:
        ok, message, snap = disable_startup_item(disable)
        if json_output:
            print(json.dumps({"success": ok, "message": message, "snapshot": snap.to_dict() if snap else None}, indent=2))
            if not ok:
                raise typer.Exit(code=1)
            return
        if ok:
            console.print(f"[bold green]Success:[/bold green] {message}")
        else:
            console.print(f"[bold red]Cannot disable:[/bold red] {message}")
            raise typer.Exit(code=1)
        return

    with _status("[cyan]Auditing Windows startup items (HKCU, HKLM, Startup Folder)...[/cyan]", silent=json_output):
        audit = scan_startup_items()

    if json_output:
        print(json.dumps(audit.to_dict(), indent=2))
        return

    render_startup_report(audit)


@app.command()
def undo(
    snapshot_id: Optional[str] = typer.Argument(
        None,
        help="Snapshot ID to restore (omit to list recent snapshots).",
    ),
    latest: bool = typer.Option(
        False,
        "--latest",
        "-l",
        help="Restore the most recent un-restored snapshot.",
    ),
    snapshots_dir: Optional[Path] = typer.Option(None, "--snapshots-dir", hidden=True, help="Custom snapshots directory."),
) -> None:
    """List reversible snapshots or undo a previous startup disable / tweak."""
    if not snapshot_id and not latest:
        snaps = list_snapshots(snapshots_dir=snapshots_dir)
        render_snapshots_list(snaps)
        return

    result = restore_snapshot(
        snapshot_id=snapshot_id,
        latest=latest,
        snapshots_dir=snapshots_dir,
    )
    if result.success:
        console.print(f"[bold green]Undo complete:[/bold green] {result.message}")
    else:
        console.print(f"[bold red]Undo failed:[/bold red] {result.message}")
        raise typer.Exit(code=1)


@app.command()
def net(
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON instead of Rich tables."),
) -> None:
    """Run 1-Click Network Doctor: ping latency, DNS benchmark, throughput & active processes."""
    with _status("[cyan]Running parallel ping, DNS benchmark & throughput checks...[/cyan]", silent=json_output):
        diag = run_network_diagnostics()

    if json_output:
        print(json.dumps(diag.to_dict(), indent=2))
        return

    render_network_report(diag)


@app.command()
def health(
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON instead of Rich tables."),
) -> None:
    """Check laptop battery wear health, SSD/HDD SMART status, and CPU thermal/frequency throttling."""
    with _status("[cyan]Inspecting battery wear, SSD health & CPU frequency/thermals...[/cyan]", silent=json_output):
        report_data = run_hardware_health_check()

    if json_output:
        print(json.dumps(report_data.to_dict(), indent=2))
        return

    render_hardware_report(report_data)


@app.command()
def mcp() -> None:
    """Start the WhySlow JSON-RPC 2.0 Stdio MCP Server for AI coding agents (Antigravity, Claude Code, Cursor)."""
    run_stdio_mcp_server()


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
