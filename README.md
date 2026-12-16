![WhySlow Hero](assets/hero.jpg)

<div align="center">

<img src="assets/logo.jpg" width="84" alt="WhySlow Logo" />

# WhySlow

**1-Command "Why Is My PC Slow?" Doctor, Hardware Health Monitor & Local MCP Server**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-34D399?style=for-the-badge)](LICENSE)
[![Run with uvx](https://img.shields.io/badge/Run-uvx%20whyslow-6366F1?style=for-the-badge&logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![Windows | macOS | Linux](https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-38BDF8?style=for-the-badge)](#quick-start)
[![MCP Ready](https://img.shields.io/badge/MCP-Stdio%20Server-A855F7?style=for-the-badge)](#mcp-server-for-ai-coding-agents)
[![100% Local & Privacy-First](https://img.shields.io/badge/Telemetry-Zero%20(100%25%20Local)-F472B6?style=for-the-badge)](#safety--reversibility)

</div>

---

**WhySlow v0.3.0** turns cryptic Task Manager / Activity Monitor names (`vmmemWSL`, `MsMpEng.exe`, `SearchIndexer.exe`, `kernel_task`, `systemd-journald`) into plain-English explanations powered by **community-editable YAML rulesets**, uncovers gigabytes of hidden cross-platform dev & AI caches, audits startup items with **1-click reversible undo snapshots**, diagnoses slow Wi-Fi/DNS, inspects **laptop battery wear & SSD SMART health**, generates a **Liquid Glass** HTML diagnostic report, and runs as a **zero-dependency Stdio MCP Server** for AI coding agents.

---

## How It Works

```mermaid
flowchart LR
    A["1-Command Run<br/>uvx whyslow"] --> B["Live Bottleneck Doctor<br/>(psutil + 70+ YAML Process KB)"]
    A --> C["Cross-Platform Disk Scanner<br/>(node_modules, venv, HF, Ollama, brew, Xcode, apt)"]
    A --> S["Startup Impact Auditor<br/>(HKCU, HKLM, Startup Folder)"]
    A --> N["1-Click Network Doctor<br/>(Ping, DNS, Throughput)"]
    A --> H["Hardware Health & Thermals<br/>(Battery Wear, SSD SMART, CPU Freq)"]
    S --> U["Snapshot & Undo Vault<br/>~/.whyslow/snapshots/"]
    B --> F["Liquid Glass HTML Report v3<br/>whyslow_report.html"]
    C --> F
    S --> F
    N --> F
    H --> F
    M["AI Agents (Antigravity / Claude / Cursor)"] <-->|"JSON-RPC 2.0 Stdio"| P["whyslow mcp<br/>(5 Read-Only Tools)"]
```

---

## Quick Start

<details>
<summary><strong>New to GitHub or Terminals? Beginner's 3-Step Guide</strong></summary>

No coding experience needed — and **WhySlow never deletes anything** unless you explicitly ask it to.

1. **Open your computer's Terminal:**
   - **Windows:** Press the **Windows key**, type `PowerShell`, and press **Enter**.
   - **Mac:** Press **Command + Space**, type `Terminal`, and press **Enter**.
2. **Run a 1-second plain-English checkup:**
   Copy and paste this command, then press **Enter**:
   ```bash
   uvx whyslow quick
   ```
   *(If your computer says `uvx` is not recognized, install `uv` first in 10 seconds from [docs.astral.sh/uv](https://docs.astral.sh/uv/), or use `pip install whyslow`.)*
3. **Open a visual report in your web browser:**
   ```bash
   uvx whyslow report --open
   ```
   This opens an easy-to-read report page with a **"What Do These Terms Mean?"** guide at the bottom. Nothing on your PC is changed or deleted.

</details>

### 1-Command Run (No Install Required)

```bash
# Friendly beginner checkup
uvx whyslow quick

# Full bottleneck + disk scan
uvx whyslow
```

### Local Development / Editable Install

```bash
# With uv (recommended)
uv sync --extra dev
uv run whyslow

# Or with standard pip
pip install -e ".[dev]"
python -m whyslow scan
```

---

## Key Features (v0.3.0)

| Feature | Command | What It Does |
| :--- | :--- | :--- |
| **Beginner Quick Checkup** | `whyslow quick` | Jargon-free plain-English summary: your PC health score, top 3 memory users, how much junk space you can safely free, and a guarantee that nothing is deleted unless you pass `--apply` (supports `--json`). |
| **Plain-English Bottleneck Doctor** | `whyslow` / `whyslow scan` | Inspects live CPU, RAM, and Disk via `psutil`, groups multi-process apps, and explains **70+ Windows, macOS & Linux processes** from curated YAML rulesets (`~/.whyslow/rules/*.yaml` auto-loaded). |
| **Hardware Health & Thermals** | `whyslow health` | Checks **laptop battery wear %** (`ROOT\WMI` design vs full-charged capacity & cycle count), **SSD/HDD SMART health & temperature**, and **CPU frequency/thermal throttling** (supports `--json`). |
| **Stdio MCP Server** | `whyslow mcp` | Zero-extra-dependency JSON-RPC 2.0 Stdio MCP server (`2024-11-05`) exposing 5 read-only diagnostic tools to Antigravity, Claude Code, and Cursor. |
| **Startup Impact Auditor** | `whyslow startup` | Scans `HKCU\...\Run`, `HKLM\...\Run` (read-only), and the user Startup folder with plain-English descriptions, safety badges (`Safe to Disable`, `Review`, `Keep`), and boot impact (`High`, `Medium`, `Low`). |
| **Safe Startup Disabling & Undo** | `whyslow startup --disable "Spotify"` / `whyslow undo --latest` | Saves a reversible JSON snapshot to `~/.whyslow/snapshots/` *before* disabling any HKCU or Startup Folder entry, with 1-click rollback. |
| **1-Click Network Doctor** | `whyslow net` | Parallel ping (`1.1.1.1`, `8.8.8.8`), System vs Cloudflare/Google DNS speed benchmark, live upload/download throughput (KB/s), and active network-heavy processes. |
| **Cross-Platform Disk Scanner** | `whyslow scan -p ~/Projects` | YAML-driven scanner for stale `node_modules` (>30d), `.venv`, `__pycache__`, `pip`/`uv`, Hugging Face, Ollama, `npm`/`yarn`/`pnpm`/`cargo`/`gradle`, Homebrew, Xcode `DerivedData`, `apt`/`flatpak`, and `%TEMP%`. |
| **Safe Dry-Run Cleaner** | `whyslow clean --dry-run` / `whyslow clean --apply -c windows_temp` | Previews exact folders and bytes recoverable without touching a file; enforces system-path guardrails and logs every run to `~/.whyslow/history.json`. |
| **Liquid Glass HTML Report v3** | `whyslow report --open` | Generates a self-contained frosted-glassmorphism `whyslow_report.html` featuring CPU/RAM/Disk, **Startup Impact**, **Network Doctor**, and **Hardware Health & Thermals** cards. |
| **Quick Process Lookup** | `whyslow explain vmmemWSL` | Explains any Windows, macOS, or Linux process on demand. |
| **Audit History** | `whyslow history` | Lists past dry-run and applied cleanup snapshots from `~/.whyslow/history.json`. |

---

## MCP Server for AI Coding Agents

Let your AI assistant (**Antigravity**, **Claude Code**, **Cursor**) diagnose slow builds, RAM hogs, disk bloat, battery wear, or Wi-Fi lag directly via **Model Context Protocol (MCP)**—with zero extra dependencies and strictly read-only tools:

- `diagnose_system` — live CPU/RAM/Disk & plain-English bottleneck explainer
- `scan_disk_bloat` — deep cross-platform dev/AI cache scanner
- `audit_startup` — startup impact auditor
- `check_network` — parallel ping, DNS, and throughput doctor
- `check_hardware_health` — battery wear, SSD SMART health, and CPU frequency/thermal check

Add this to your MCP configuration (`mcp_config.json`, `.mcp.json`, or Cursor `mcp.json`):

```json
{
  "mcpServers": {
    "whyslow": {
      "command": "uvx",
      "args": ["whyslow", "mcp"]
    }
  }
}
```

Or if running from a local clone:

```json
{
  "mcpServers": {
    "whyslow": {
      "command": "uv",
      "args": ["--directory", "/path/to/whyslow", "run", "whyslow", "mcp"]
    }
  }
}
```

---

## Community YAML Rulesets

WhySlow's process explanations (`src/whyslow/rules/processes.yaml`) and cross-platform cache rules (`src/whyslow/rules/caches.yaml`) are 100% YAML-driven, and any custom `.yaml` file placed in `~/.whyslow/rules/` is automatically merged at runtime.

Want to add a process or cache rule in 5 lines of YAML? Read **[CONTRIBUTING_RULES.md](CONTRIBUTING_RULES.md)**.

---

## Safety & Reversibility

- **Dry-run by default:** `whyslow clean` never deletes anything unless you explicitly pass `--apply`.
- **Read-only MCP tools:** Every tool exposed by `whyslow mcp` is strictly diagnostic and never deletes files or edits the registry.
- **Protected path guardrails:** Refuses to delete filesystem roots, your home directory, or protected OS directories (`Windows`, `System32`, `Program Files`, etc.).
- **Local audit trail & undo vault:** Cleanups are logged to `~/.whyslow/history.json` and startup edits are snapshotted in `~/.whyslow/snapshots/`.
- **100% offline:** Zero telemetry, zero cloud uploads, zero background daemons.

---

## Roadmap

### Phase 1 — Core Doctor & Safe Disk Optimizer *(Shipped — v0.1.0)*
- [x] Live CPU, RAM, and Disk diagnostics via `psutil`
- [x] Built-in plain-English Windows & developer process explanations
- [x] Deep dev & laptop disk space scanner (`node_modules`, `.venv`, `__pycache__`, `pip`/`uv`, Hugging Face, `npm`/`yarn`/`pnpm`/`cargo`/`gradle`, `%TEMP%`)
- [x] Dry-run-first safe cleaner with category filtering and `~/.whyslow/history.json` audit log
- [x] Self-contained **Liquid Glass** HTML diagnostic report (`whyslow_report.html`)

### Phase 2 — Startup Auditor, 1-Click Undo & Network Doctor *(Shipped — v0.2.0)*
- [x] **Startup Impact Auditor (`whyslow startup`):** Scans `HKCU\...\Run`, `HKLM\...\Run` (read-only), and the user Startup folder with plain-English descriptions, safety badges, and boot impact ratings
- [x] **1-Click Snapshot & Undo (`whyslow undo`):** Saves timestamped JSON snapshots to `~/.whyslow/snapshots/` before disabling any startup item, with instant rollback via `whyslow undo --latest` or `whyslow undo <id>`
- [x] **1-Click Network Doctor (`whyslow net`):** Parallel ping (`1.1.1.1`, `8.8.8.8`), System vs Cloudflare/Google DNS speed benchmark, live throughput (KB/s), active network-heavy processes, and plain-English Network Verdict
- [x] **Liquid Glass HTML Report v2 (`whyslow report`):** Adds frosted-glass Startup Impact & Network Doctor cards alongside CPU/RAM/Disk diagnostics

### Phase 3 — Community YAML Rulesets, Hardware Health & MCP Server *(Shipped — v0.3.0)*
- [x] **Curated Community YAML Rulesets:** 70+ Windows/macOS/Linux process rules (`processes.yaml`), cross-platform cache rules (`caches.yaml` incl. Ollama, Homebrew, Xcode DerivedData, apt/flatpak), auto-loaded `~/.whyslow/rules/*.yaml`, and [CONTRIBUTING_RULES.md](CONTRIBUTING_RULES.md)
- [x] **Hardware Health & Thermal Diagnostics (`whyslow health`):** Laptop battery wear % & cycle count (`ROOT\WMI`), SSD/HDD SMART health & temperature (`Get-PhysicalDisk` + `Get-StorageReliabilityCounter`), CPU frequency/thermal throttling check, and a **Hardware Health** glass card in `whyslow report`
- [x] **Zero-Dependency Stdio MCP Server (`whyslow mcp`):** JSON-RPC 2.0 MCP server (`2024-11-05`) exposing 5 read-only diagnostic tools for Antigravity, Claude Code, and Cursor

---

## Development & Testing

```bash
uv sync --extra dev
uv run pytest -v
```

## License

MIT License — see [LICENSE](LICENSE).
