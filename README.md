![WhySlow Hero](assets/hero.jpg)

<div align="center">

# WhySlow

**1-Command "Why Is My PC Slow?" Doctor & Safe Reversible Disk/RAM Optimizer**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-34D399?style=for-the-badge)](LICENSE)
[![Run with uvx](https://img.shields.io/badge/Run-uvx%20whyslow-6366F1?style=for-the-badge&logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![Windows | macOS | Linux](https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-38BDF8?style=for-the-badge)](#quick-start)
[![100% Local & Privacy-First](https://img.shields.io/badge/Telemetry-Zero%20(100%25%20Local)-F472B6?style=for-the-badge)](#safety--reversibility)

</div>

---

**WhySlow** turns cryptic Task Manager names (`vmmemWSL`, `MsMpEng.exe`, `SearchIndexer.exe`, `TiWorker.exe`) into plain-English explanations, uncovers gigabytes of hidden developer & laptop disk bloat, audits Windows startup items with **1-click reversible undo snapshots**, diagnoses slow Wi-Fi/DNS with **1-Click Network Doctor**, and generates a **Liquid Glass** HTML diagnostic report in one command.

---

## How It Works

```mermaid
flowchart LR
    A["1-Command Run<br/>uvx whyslow"] --> B["Live Bottleneck Doctor<br/>(psutil + 50+ Process KB)"]
    A --> C["Deep Disk Scanner<br/>(node_modules, venv, HF, caches)"]
    A --> S["Startup Impact Auditor<br/>(HKCU, HKLM, Startup Folder)"]
    A --> N["1-Click Network Doctor<br/>(Ping, DNS, Throughput)"]
    S --> U["Snapshot & Undo Vault<br/>~/.whyslow/snapshots/"]
    B --> F["Liquid Glass HTML Report v2<br/>whyslow_report.html"]
    C --> F
    S --> F
    N --> F
```

---

## Quick Start

### 1-Command Run (No Install Required)

```bash
uvx whyslow
```

### Local Development / Editable Install

```bash
# With uv (recommended)
uv venv
uv pip install -e ".[dev]"
whyslow

# Or with standard pip
pip install -e ".[dev]"
python -m whyslow scan
```

---

## Example Terminal Output

```text
╭─ WhySlow v0.2.0 | DEV-LAPTOP (Windows 11) | Health 68/100 (Moderate Load) ───────────────╮
│                                                                                           │
│  CPU: 24.3% (16 cores)   RAM: 13.84/16.00 GB (86.5%)   Disk (C:\): 412.6/476.0 GB (86.7%) │
│                                                                                           │
│  Diagnosis: Main bottleneck: RAM is tight (86% used) and primary drive space is getting   │
│  low (87% used) — primarily driven by Google Chrome, WSL 2 Linux Virtual Machine.         │
╰───────────────────────────────────────────────────────────────────────────────────────────╯

                       Plain-English Bottleneck Explainer (Top Consumers)
╭──────────────────────────────┬───────────┬───────┬───────────────┬──────────────────────────────╮
│ Process                      │       RAM │   CPU │ Safety        │ What It Is & Quick Fix       │
├──────────────────────────────┼───────────┼───────┼───────────────┼──────────────────────────────┤
│ Google Chrome x18            │  3,840 MB │  4.2% │ Safe to close │ Chrome tabs & extensions.    │
│ chrome.exe (Browser)         │     24.0% │       │               │ Tip: Enable Memory Saver or  │
│                              │           │       │               │ press Shift+Esc in Chrome.   │
├──────────────────────────────┼───────────┼───────┼───────────────┼──────────────────────────────┤
│ WSL 2 Linux Virtual Machine  │  3,120 MB │  1.1% │ Safe to close │ Linux VM for WSL 2 / Docker. │
│ vmmemWSL (Container / VM)    │     19.5% │       │               │ Tip: Run `wsl --shutdown` to │
│                              │           │       │               │ immediately reclaim RAM.     │
├──────────────────────────────┼───────────┼───────┼───────────────┼──────────────────────────────┤
│ Windows Defender Antivirus   │    390 MB │  6.8% │ Keep running  │ Real-time malware scanner.   │
│ MsMpEng.exe (Windows System) │      2.4% │       │               │ Tip: Do not kill. Exclude    │
│                              │           │       │               │ local dev build folders.     │
╰──────────────────────────────┴───────────┴───────┴───────────────┴──────────────────────────────╯

                  Deep Disk Space Scanner | Total Reclaimable: 18.42 GB (1.14s)
╭──────────────────────────────────────┬────────────────────┬───────┬─────────────┬──────────────╮
│ Category                             │ Filter Key         │ Items │ Recoverable │ Safety       │
├──────────────────────────────────────┼────────────────────┼───────┼─────────────┼──────────────┤
│ Hugging Face Model Cache             │ huggingface_cache  │     1 │     9.84 GB │ Re-creatable │
│ Stale node_modules (>30 days)        │ stale_node_modules │     6 │     4.12 GB │ Safe         │
│ pip & uv Package Caches              │ pip_uv_cache       │     2 │     2.35 GB │ Safe         │
│ Python Virtual Environments          │ python_venvs       │     4 │     1.48 GB │ Re-creatable │
│ Windows / User Temp Files            │ windows_temp       │     1 │   642.10 MB │ Safe         │
╰──────────────────────────────────────┴────────────────────┴───────┴─────────────┴──────────────╯
```

---

## Key Features (v0.2.0)

| Feature | Command | What It Does |
| :--- | :--- | :--- |
| **Plain-English Bottleneck Doctor** | `whyslow` / `whyslow scan` | Inspects live CPU, RAM, and Disk via `psutil`, groups multi-process apps, and explains 50+ Windows & dev processes with safety badges and actionable fixes. |
| **Startup Impact Auditor** | `whyslow startup` | Scans `HKCU\...\Run`, `HKLM\...\Run` (read-only), and the user Startup folder with plain-English descriptions, safety badges (`Safe to Disable`, `Review`, `Keep`), and boot impact (`High`, `Medium`, `Low`). |
| **Safe Startup Disabling** | `whyslow startup --disable "Spotify"` | Saves a full reversible JSON snapshot to `~/.whyslow/snapshots/` *before* removing any HKCU or Startup Folder entry. |
| **1-Click Snapshot & Undo** | `whyslow undo` / `whyslow undo --latest` | Lists recent snapshots and cleanly restores registry values or startup shortcuts in one command (`whyslow undo <id>` or `--latest`). |
| **1-Click Network Doctor** | `whyslow net` | Runs parallel ping (`1.1.1.1`, `8.8.8.8`), System vs Cloudflare/Google DNS benchmarks, live upload/download throughput (KB/s), and active network-heavy processes with a plain-English Network Verdict. |
| **Instant CPU/RAM Mode** | `whyslow scan --no-disk` | Skips disk crawling for a sub-second live slowdown diagnosis. |
| **Deep Dev Disk Scanner** | `whyslow scan -p ~/Projects` | Finds stale `node_modules` (>30d), `.venv`/`venv`, `__pycache__`, `pip`/`uv` caches, Hugging Face hub cache, `npm`/`yarn`/`pnpm`/`cargo`/`gradle` caches, and `%TEMP%`. |
| **Safe Dry-Run Cleaner** | `whyslow clean --dry-run` | Previews exact folders and bytes recoverable without touching a single file. |
| **Category-Filtered Cleanup** | `whyslow clean --apply -c windows_temp` | Safely cleans selected categories with confirmation prompts, system-path guardrails, and JSON audit logging to `~/.whyslow/history.json`. |
| **Liquid Glass HTML Report v2** | `whyslow report --open` | Generates a self-contained frosted-glassmorphism `whyslow_report.html` featuring CPU/RAM/Disk cards, **Startup Impact Auditor**, **1-Click Network Doctor**, and one-click copy cleanup commands. |
| **Quick Process Lookup** | `whyslow explain vmmemWSL` | Explains any Windows or dev process on demand. |
| **Audit History** | `whyslow history` | Lists past dry-run and applied cleanup snapshots from `~/.whyslow/history.json`. |

---

## Safety & Reversibility

- **Dry-run by default:** `whyslow clean` never deletes anything unless you explicitly pass `--apply`.
- **Protected path guardrails:** Refuses to delete filesystem roots, your home directory, or protected OS directories (`Windows`, `System32`, `Program Files`, etc.).
- **Local audit trail:** Every cleanup run is recorded in `~/.whyslow/history.json` with timestamps, categories, paths, and exact bytes freed.
- **100% offline:** Zero telemetry, zero cloud uploads, zero background daemons.

---

## Roadmap

### Phase 1 — Core Doctor & Safe Disk Optimizer *(Shipped)*
- [x] Live CPU, RAM, and Disk diagnostics via `psutil`
- [x] 50+ built-in plain-English Windows & developer process explanations
- [x] Deep dev & laptop disk space scanner (`node_modules`, `.venv`, `__pycache__`, `pip`/`uv`, Hugging Face, `npm`/`yarn`/`pnpm`/`cargo`/`gradle`, `%TEMP%`)
- [x] Dry-run-first safe cleaner with category filtering and `~/.whyslow/history.json` audit log
- [x] Self-contained **Liquid Glass** HTML diagnostic report (`whyslow_report.html`)

### Phase 2 — Startup Auditor, 1-Click Undo & Network Doctor *(Shipped — v0.2.0)*
- [x] **Startup Impact Auditor (`whyslow startup`):** Scans `HKCU\...\Run`, `HKLM\...\Run` (read-only), and the user Startup folder with plain-English descriptions, safety badges, and boot impact ratings
- [x] **1-Click Snapshot & Undo (`whyslow undo`):** Saves timestamped JSON snapshots to `~/.whyslow/snapshots/` before disabling any startup item, with instant rollback via `whyslow undo --latest` or `whyslow undo <id>`
- [x] **1-Click Network Doctor (`whyslow net`):** Parallel ping (`1.1.1.1`, `8.8.8.8`), System vs Cloudflare/Google DNS speed benchmark, live throughput (KB/s), active network-heavy processes, and plain-English Network Verdict
- [x] **Liquid Glass HTML Report v2 (`whyslow report`):** Adds frosted-glass Startup Impact & Network Doctor cards alongside CPU/RAM/Disk diagnostics

### Phase 3 — Continuous Watchdog & Cross-Platform Polish *(Future)*
- [ ] **Menu Bar / System Tray Pulse:** Optional lightweight tray indicator that alerts when RAM/Disk crosses thresholds
- [ ] **Historical Trend Sparklines:** Track RAM & disk recovery over weeks inside the Liquid Glass report
- [ ] **macOS & Linux Deep Caches:** Xcode DerivedData, Homebrew caches, systemd journald, and Flatpak/Snap caches
- [ ] **IDE & Plugin Integrations:** Exportable JSON schema for VS Code / terminal status bars

---

## Development & Testing

```bash
uv run --extra dev pytest -v
```

## License

MIT License — see [LICENSE](LICENSE).
