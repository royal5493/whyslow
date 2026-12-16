"""Built-in plain-English knowledge base for 45+ common Windows & developer processes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SafetyLevel = Literal["safe", "caution", "system"]


@dataclass(frozen=True)
class ProcessInfo:
    """Plain-English explanation and safety guidance for a system process."""

    key: str
    friendly_name: str
    category: str
    what_it_is: str
    why_hungry: str
    safety: SafetyLevel
    action_tip: str


# Keys are lowercase base names (without .exe) for fast, case-insensitive lookup.
PROCESS_KNOWLEDGE: dict[str, ProcessInfo] = {
    # --- Virtualization, Containers & WSL ---
    "vmmemwsl": ProcessInfo(
        key="vmmemwsl",
        friendly_name="WSL 2 Linux Virtual Machine",
        category="Container / VM",
        what_it_is="The lightweight Linux VM powering Windows Subsystem for Linux (WSL 2) and Docker Desktop.",
        why_hungry="WSL 2 caches Linux files in RAM and holds onto memory until reclaimed or shut down.",
        safety="safe",
        action_tip="Run `wsl --shutdown` in a terminal to immediately reclaim gigabytes of RAM.",
    ),
    "vmmem": ProcessInfo(
        key="vmmem",
        friendly_name="Hyper-V / WSL Virtual Machine",
        category="Container / VM",
        what_it_is="Memory and CPU used by Hyper-V virtual machines, WSL 2, or Windows Sandbox.",
        why_hungry="Virtual machines reserve large RAM blocks and keep cached pages allocated.",
        safety="safe",
        action_tip="Stop unused VMs or run `wsl --shutdown` and set a memory cap in `%USERPROFILE%\\.wslconfig`.",
    ),
    "wslservice": ProcessInfo(
        key="wslservice",
        friendly_name="WSL Background Service",
        category="Container / VM",
        what_it_is="Windows background host managing WSL 2 Linux distributions.",
        why_hungry="Usually light, but spikes when starting distros or mounting Windows drives.",
        safety="caution",
        action_tip="Use `wsl --shutdown` instead of killing this service directly.",
    ),
    "docker": ProcessInfo(
        key="docker",
        friendly_name="Docker CLI / Engine",
        category="Container / VM",
        what_it_is="Docker container runtime and command-line interface.",
        why_hungry="Building images, pulling layers, or running active containers consumes CPU and disk I/O.",
        safety="safe",
        action_tip="Stop idle containers with `docker stop $(docker ps -q)` or quit Docker Desktop.",
    ),
    "com.docker.backend": ProcessInfo(
        key="com.docker.backend",
        friendly_name="Docker Desktop Backend",
        category="Container / VM",
        what_it_is="Core background daemon for Docker Desktop on Windows.",
        why_hungry="Manages container networking, file sharing, and VM orchestration.",
        safety="safe",
        action_tip="Quit Docker Desktop from the system tray when you aren't using containers.",
    ),
    "docker desktop": ProcessInfo(
        key="docker desktop",
        friendly_name="Docker Desktop UI",
        category="Container / VM",
        what_it_is="Electron desktop interface for Docker Desktop.",
        why_hungry="Runs a bundled Chromium UI that can hold 300-800 MB of RAM even when minimized.",
        safety="safe",
        action_tip="Close the Docker Desktop window or quit it from the tray when not needed.",
    ),
    # --- Windows Core & Background Services ---
    "searchindexer": ProcessInfo(
        key="searchindexer",
        friendly_name="Windows Search Indexer",
        category="Windows System",
        what_it_is="Indexes files, emails, and folders so Windows Start/Explorer search feels instant.",
        why_hungry="Spikes disk & CPU after large git clones, `npm install`, or OS updates.",
        safety="caution",
        action_tip="Exclude dev folders (e.g., `node_modules`, `.venv`) in Windows Indexing Options.",
    ),
    "searchhost": ProcessInfo(
        key="searchhost",
        friendly_name="Windows Search UI Host",
        category="Windows System",
        what_it_is="Renders the Windows taskbar search box and Start menu search results.",
        why_hungry="Uses WebView2 for Bing/web suggestions and local search previews.",
        safety="caution",
        action_tip="Safe to restart (Windows respawns it automatically) if stuck using high RAM.",
    ),
    "msmpeng": ProcessInfo(
        key="msmpeng",
        friendly_name="Windows Defender Antivirus",
        category="Windows System",
        what_it_is="Microsoft Defender real-time malware protection service (Antimalware Service Executable).",
        why_hungry="Scans every newly written file—heavily triggered by builds, `pip`/`npm` installs, and archives.",
        safety="system",
        action_tip="Do not kill. Add your local dev/build folder to Defender exclusions if builds crawl.",
    ),
    "svchost": ProcessInfo(
        key="svchost",
        friendly_name="Windows Service Host",
        category="Windows System",
        what_it_is="Shared host container that runs dozens of essential Windows services (networking, audio, updates).",
        why_hungry="Often spikes during Windows Update downloads, SysMain prefetching, or telemetry.",
        safety="system",
        action_tip="Do not kill blindly; check Windows Update status or wait a few minutes for background tasks to finish.",
    ),
    "tiworker": ProcessInfo(
        key="tiworker",
        friendly_name="Windows Modules Installer Worker",
        category="Windows System",
        what_it_is="Installs, updates, and cleans up Windows Update packages in the background.",
        why_hungry="Decompresses and verifies OS patches, causing temporary high CPU and disk bursts.",
        safety="system",
        action_tip="Let it finish—killing it can leave Windows Update in a broken state.",
    ),
    "trustedinstaller": ProcessInfo(
        key="trustedinstaller",
        friendly_name="Windows Modules Installer",
        category="Windows System",
        what_it_is="Core Windows Update service that coordinates `TiWorker.exe`.",
        why_hungry="Active during OS patching and component store maintenance.",
        safety="system",
        action_tip="Do not kill; wait for pending updates to complete and reboot when convenient.",
    ),
    "dwm": ProcessInfo(
        key="dwm",
        friendly_name="Desktop Window Manager",
        category="Windows System",
        what_it_is="Composites every window, transparency effect, and multi-monitor frame onto your screen.",
        why_hungry="High refresh monitors, 4K displays, or GPU driver leaks increase its RAM/GPU usage.",
        safety="system",
        action_tip="Do not kill. Update graphics drivers if RAM grows steadily over days.",
    ),
    "explorer": ProcessInfo(
        key="explorer",
        friendly_name="Windows File Explorer & Taskbar",
        category="Windows System",
        what_it_is="Provides your desktop icons, Start menu, taskbar, and File Explorer windows.",
        why_hungry="Many open Explorer tabs, thumbnail generation, or buggy shell extensions bloat RAM.",
        safety="caution",
        action_tip="Safe to restart via Task Manager if the taskbar freezes; avoid terminating permanently.",
    ),
    "runtimebroker": ProcessInfo(
        key="runtimebroker",
        friendly_name="Windows Runtime Broker",
        category="Windows System",
        what_it_is="Manages permissions for Microsoft Store / UWP apps (camera, location, notifications).",
        why_hungry="A misbehaving UWP app (like Photos or Widgets) can cause Runtime Broker to leak CPU/RAM.",
        safety="caution",
        action_tip="Close background Store apps or disable unused Widgets in Windows Settings.",
    ),
    "system": ProcessInfo(
        key="system",
        friendly_name="Windows Kernel & Drivers",
        category="Windows System",
        what_it_is="The core Windows NT kernel, hardware drivers, and Memory Compression.",
        why_hungry="High RAM usually means Windows is compressing inactive pages to avoid slow disk paging.",
        safety="system",
        action_tip="Essential OS process—never kill. Freeing RAM in other apps lowers kernel memory compression.",
    ),
    "memory compression": ProcessInfo(
        key="memory compression",
        friendly_name="Windows Memory Compression",
        category="Windows System",
        what_it_is="Compresses inactive RAM pages in-memory so Windows swaps to disk less often.",
        why_hungry="Grows when total RAM is tight (>75% used) across browsers and dev tools.",
        safety="system",
        action_tip="Close heavy apps like browsers or WSL to shrink compressed memory automatically.",
    ),
    "memcompression": ProcessInfo(
        key="memcompression",
        friendly_name="Windows Memory Compression",
        category="Windows System",
        what_it_is="Windows kernel process that compresses inactive RAM pages in-memory to avoid slow disk paging.",
        why_hungry="Grows automatically as browsers, IDEs, or VMs allocate more memory.",
        safety="system",
        action_tip="Essential OS process—never kill. Closing heavy apps shrinks compressed RAM automatically.",
    ),
    "wsappx": ProcessInfo(
        key="wsappx",
        friendly_name="Microsoft Store App Installer",
        category="Windows System",
        what_it_is="Installs and updates Microsoft Store apps in the background.",
        why_hungry="Bursts CPU and disk while unpacking Store app updates.",
        safety="system",
        action_tip="Wait a minute for Store updates to finish, or pause auto-updates in Microsoft Store.",
    ),
    "widgets": ProcessInfo(
        key="widgets",
        friendly_name="Windows 11 Widgets Board",
        category="Windows System",
        what_it_is="Powers the news, weather, and widget panel on the Windows 11 taskbar.",
        why_hungry="Hosts multiple Edge WebView2 web pages in the background even if you never open it.",
        safety="safe",
        action_tip="Disable Widgets in Taskbar Settings to permanently reclaim 200-400 MB of RAM.",
    ),
    # --- Web Browsers ---
    "chrome": ProcessInfo(
        key="chrome",
        friendly_name="Google Chrome",
        category="Browser",
        what_it_is="Google Chrome web browser (runs separate processes for tabs, extensions, and GPU).",
        why_hungry="Each open tab and extension runs in its own sandboxed process, rapidly stacking RAM.",
        safety="safe",
        action_tip="Enable Chrome Memory Saver, close idle tabs, or press Shift+Esc in Chrome to see heavy tabs.",
    ),
    "msedge": ProcessInfo(
        key="msedge",
        friendly_name="Microsoft Edge",
        category="Browser",
        what_it_is="Microsoft Edge browser (and background Startup Boost / Sleeping Tabs engine).",
        why_hungry="Many open tabs, sidebar apps, or Startup Boost keep Edge resident in RAM.",
        safety="safe",
        action_tip="Close extra tabs and turn on Sleeping Tabs in Edge Settings > System and performance.",
    ),
    "msedgewebview2": ProcessInfo(
        key="msedgewebview2",
        friendly_name="Edge WebView2 Embedded Browser",
        category="Browser",
        what_it_is="Embedded Chromium engine used by Teams, Outlook, Widgets, and modern Windows apps.",
        why_hungry="Multiple desktop apps each spawn their own WebView2 instances.",
        safety="caution",
        action_tip="Close the parent app (e.g., Teams, Widgets, Outlook) rather than killing WebView2 directly.",
    ),
    "firefox": ProcessInfo(
        key="firefox",
        friendly_name="Mozilla Firefox",
        category="Browser",
        what_it_is="Mozilla Firefox browser with multi-process tab isolation.",
        why_hungry="Heavy web apps (Docs, Figma, video streams) and extensions consume significant RAM.",
        safety="safe",
        action_tip="Open `about:processes` in Firefox to spot and close the heaviest tabs.",
    ),
    "brave": ProcessInfo(
        key="brave",
        friendly_name="Brave Browser",
        category="Browser",
        what_it_is="Chromium-based privacy browser.",
        why_hungry="Multiple active tabs and extensions accumulate RAM similar to Chrome.",
        safety="safe",
        action_tip="Enable Memory Saver in Brave Settings or close unused tab groups.",
    ),
    # --- Code Editors & IDEs ---
    "code": ProcessInfo(
        key="code",
        friendly_name="Visual Studio Code",
        category="Dev Tool",
        what_it_is="Electron-based code editor plus extension host and language servers.",
        why_hungry="Multiple open workspaces, TypeScript/Python language servers, and extensions add up fast.",
        safety="safe",
        action_tip="Close unused VS Code windows and disable heavy extensions you rarely use.",
    ),
    "cursor": ProcessInfo(
        key="cursor",
        friendly_name="Cursor AI Code Editor",
        category="Dev Tool",
        what_it_is="AI-native code editor built on VS Code / Electron.",
        why_hungry="Runs Electron renderer, language servers, and local codebase indexing.",
        safety="safe",
        action_tip="Close inactive Cursor workspaces when not coding to free 1-3 GB of RAM.",
    ),
    "devenv": ProcessInfo(
        key="devenv",
        friendly_name="Visual Studio IDE",
        category="Dev Tool",
        what_it_is="Microsoft Visual Studio full IDE for C#, C++, and .NET development.",
        why_hungry="IntelliSense, Roslyn analyzers, and large solution caches require gigabytes of RAM.",
        safety="safe",
        action_tip="Save your work and close Visual Studio when idle.",
    ),
    "idea64": ProcessInfo(
        key="idea64",
        friendly_name="IntelliJ IDEA",
        category="Dev Tool",
        what_it_is="JetBrains Java/Kotlin IDE running on the JVM.",
        why_hungry="JVM heap allocation plus background code indexing uses 2-6 GB of RAM.",
        safety="safe",
        action_tip="Close unused projects or adjust max heap in Help > Change Memory Settings.",
    ),
    "pycharm64": ProcessInfo(
        key="pycharm64",
        friendly_name="JetBrains PyCharm",
        category="Dev Tool",
        what_it_is="JetBrains Python IDE running on the JVM.",
        why_hungry="Indexes virtual environments and packages into memory for autocomplete.",
        safety="safe",
        action_tip="Mark build/cache folders as Excluded in PyCharm and close idle project windows.",
    ),
    # --- Runtimes, Compilers & Dev Tools ---
    "node": ProcessInfo(
        key="node",
        friendly_name="Node.js Runtime",
        category="Dev Tool",
        what_it_is="JavaScript/TypeScript runtime powering dev servers (Next.js, Vite), language servers, and build tools.",
        why_hungry="Orphaned dev servers, TypeScript type-checkers, or webpack/turbopack watchers hold lots of RAM.",
        safety="safe",
        action_tip="Stop forgotten `npm run dev` terminals or restart your IDE's TS server.",
    ),
    "python": ProcessInfo(
        key="python",
        friendly_name="Python Interpreter",
        category="Dev Tool",
        what_it_is="Running Python script, Jupyter kernel, local AI server, or CLI tool.",
        why_hungry="Dataframes, ML models, or long-running scripts keep large objects in memory.",
        safety="caution",
        action_tip="Check if it's an idle Jupyter kernel or background script before closing.",
    ),
    "pythonw": ProcessInfo(
        key="pythonw",
        friendly_name="Python GUI / Windowless Process",
        category="Dev Tool",
        what_it_is="Background or GUI Python application running without a console window.",
        why_hungry="May be a desktop utility or background agent holding memory.",
        safety="caution",
        action_tip="Verify which app launched it before terminating.",
    ),
    "java": ProcessInfo(
        key="java",
        friendly_name="Java Virtual Machine (JVM)",
        category="Dev Tool",
        what_it_is="Runs Gradle daemons, Android builds, Kafka, Minecraft, or Java backend services.",
        why_hungry="JVM pre-allocates large heap sizes and Gradle keeps warm daemons alive for hours.",
        safety="caution",
        action_tip="Run `gradle --stop` to cleanly shut down lingering Gradle build daemons.",
    ),
    "cargo": ProcessInfo(
        key="cargo",
        friendly_name="Rust Cargo Build Tool",
        category="Dev Tool",
        what_it_is="Rust package manager and build orchestrator.",
        why_hungry="Compiling Rust crates saturates all CPU cores and writes large `target/` artifacts.",
        safety="caution",
        action_tip="Normal during builds; wait for compilation to finish.",
    ),
    "rustc": ProcessInfo(
        key="rustc",
        friendly_name="Rust Compiler",
        category="Dev Tool",
        what_it_is="Compiles Rust source code and dependencies.",
        why_hungry="Heavy LLVM optimization passes use high CPU and RAM temporarily.",
        safety="caution",
        action_tip="Normal during Rust builds or rust-analyzer checks.",
    ),
    "git": ProcessInfo(
        key="git",
        friendly_name="Git Version Control",
        category="Dev Tool",
        what_it_is="Git CLI or background `git gc` / repository status check from your IDE.",
        why_hungry="Large repositories or background garbage collection can spike disk I/O.",
        safety="caution",
        action_tip="Let `git gc` or clones finish to avoid repository lock files.",
    ),
    "windowsterminal": ProcessInfo(
        key="windowsterminal",
        friendly_name="Windows Terminal",
        category="Dev Tool",
        what_it_is="Modern tabbed terminal application for PowerShell, CMD, and WSL.",
        why_hungry="Many open tabs with huge scrollback buffers gradually use more RAM.",
        safety="safe",
        action_tip="Close unused terminal tabs when done.",
    ),
    "pwsh": ProcessInfo(
        key="pwsh",
        friendly_name="PowerShell 7",
        category="Dev Tool",
        what_it_is="Cross-platform PowerShell shell session.",
        why_hungry="Usually light unless running a heavy script or large pipeline in memory.",
        safety="safe",
        action_tip="Close idle shell tabs you no longer need.",
    ),
    "powershell": ProcessInfo(
        key="powershell",
        friendly_name="Windows PowerShell",
        category="Dev Tool",
        what_it_is="Built-in Windows PowerShell 5.1 shell session.",
        why_hungry="Usually light unless running an active script or module.",
        safety="safe",
        action_tip="Close idle PowerShell windows when finished.",
    ),
    # --- Local AI / ML ---
    "ollama": ProcessInfo(
        key="ollama",
        friendly_name="Ollama Local LLM Server",
        category="AI / ML",
        what_it_is="Serves local AI/LLM models (Llama, Qwen, Gemma, DeepSeek) on your machine.",
        why_hungry="Keeps multi-gigabyte model weights loaded in RAM/VRAM for fast responses.",
        safety="safe",
        action_tip="Run `ollama stop <model>` or quit Ollama from the tray to free gigabytes of RAM.",
    ),
    "ollama_llama_server": ProcessInfo(
        key="ollama_llama_server",
        friendly_name="Ollama Model Runner",
        category="AI / ML",
        what_it_is="Active LLM inference worker holding a loaded local model in memory.",
        why_hungry="A single 7B-14B model uses 4-10 GB of RAM/VRAM while loaded.",
        safety="safe",
        action_tip="Unload the model with `ollama stop` when you finish chatting.",
    ),
    # --- Databases ---
    "postgres": ProcessInfo(
        key="postgres",
        friendly_name="PostgreSQL Database",
        category="Database",
        what_it_is="Local PostgreSQL relational database server.",
        why_hungry="Caches table indexes in shared buffers; usually modest unless running heavy queries.",
        safety="caution",
        action_tip="Stop the Postgres service cleanly if you only need it occasionally.",
    ),
    "mysqld": ProcessInfo(
        key="mysqld",
        friendly_name="MySQL Database Server",
        category="Database",
        what_it_is="Local MySQL / MariaDB database daemon.",
        why_hungry="InnoDB buffer pool reserves RAM even when no queries are running.",
        safety="caution",
        action_tip="Stop the MySQL Windows service when not developing against it.",
    ),
    # --- Cloud Sync & Backup ---
    "onedrive": ProcessInfo(
        key="onedrive",
        friendly_name="Microsoft OneDrive Sync",
        category="Cloud Sync",
        what_it_is="Continuously syncs your Desktop, Documents, and OneDrive folders to the cloud.",
        why_hungry="Spikes CPU, disk, and network when syncing large folders or dev files inside Desktop/Documents.",
        safety="safe",
        action_tip="Pause syncing for 2 hours from the tray, and never store git repos or `node_modules` inside OneDrive.",
    ),
    "dropbox": ProcessInfo(
        key="dropbox",
        friendly_name="Dropbox Sync Client",
        category="Cloud Sync",
        what_it_is="Background cloud file synchronization client.",
        why_hungry="Indexes thousands of small files and uploads changes continuously.",
        safety="safe",
        action_tip="Pause sync during heavy builds or exclude dev folders via Selective Sync.",
    ),
    "googledrivefs": ProcessInfo(
        key="googledrivefs",
        friendly_name="Google Drive for Desktop",
        category="Cloud Sync",
        what_it_is="Mounts Google Drive as a virtual drive and syncs local folders.",
        why_hungry="Streams file metadata and caches offline copies on disk and in RAM.",
        safety="safe",
        action_tip="Pause syncing from the system tray if disk/network feels sluggish.",
    ),
    # --- Communication & Productivity ---
    "ms-teams": ProcessInfo(
        key="ms-teams",
        friendly_name="Microsoft Teams",
        category="Communication",
        what_it_is="Chat and video conferencing app built on WebView2.",
        why_hungry="Video calls, animations, and chat caches routinely use 500 MB - 1.5 GB of RAM.",
        safety="safe",
        action_tip="Quit Teams from the system tray when off-hours (clicking X only minimizes it).",
    ),
    "teams": ProcessInfo(
        key="teams",
        friendly_name="Microsoft Teams (Classic)",
        category="Communication",
        what_it_is="Electron-based Microsoft Teams desktop app.",
        why_hungry="Notoriously RAM-heavy due to bundled Chromium and persistent background workers.",
        safety="safe",
        action_tip="Right-click the tray icon and choose Quit when not in meetings.",
    ),
    "slack": ProcessInfo(
        key="slack",
        friendly_name="Slack Desktop",
        category="Communication",
        what_it_is="Team messaging app built on Electron.",
        why_hungry="Each workspace loads its own Chromium renderer and message cache.",
        safety="safe",
        action_tip="Close Slack or use it in a single browser tab to save 500 MB+ of RAM.",
    ),
    "discord": ProcessInfo(
        key="discord",
        friendly_name="Discord",
        category="Communication",
        what_it_is="Voice, video, and community chat app (Electron).",
        why_hungry="Hardware acceleration, animated emojis, and overlays consume RAM and GPU.",
        safety="safe",
        action_tip="Quit Discord from the system tray when not actively chatting.",
    ),
    "zoom": ProcessInfo(
        key="zoom",
        friendly_name="Zoom Workplace",
        category="Communication",
        what_it_is="Video conferencing and screen-sharing client.",
        why_hungry="Video encoding/decoding and virtual backgrounds heavily use CPU and GPU.",
        safety="safe",
        action_tip="Quit Zoom after meetings end; disable virtual backgrounds on older laptops.",
    ),
    "spotify": ProcessInfo(
        key="spotify",
        friendly_name="Spotify Desktop",
        category="Media",
        what_it_is="Music streaming desktop client (Chromium Embedded Framework).",
        why_hungry="Runs multiple embedded browser processes and caches audio streams.",
        safety="safe",
        action_tip="Close Spotify or disable Hardware Acceleration in Spotify settings.",
    ),
    "notion": ProcessInfo(
        key="notion",
        friendly_name="Notion Desktop",
        category="Productivity",
        what_it_is="Workspace notes and docs app built on Electron.",
        why_hungry="Multiple open tabs and rich databases retain hundreds of MBs of RAM.",
        safety="safe",
        action_tip="Close Notion when not taking notes or keep it in your main browser.",
    ),
    "obsidian": ProcessInfo(
        key="obsidian",
        friendly_name="Obsidian Notes",
        category="Productivity",
        what_it_is="Local Markdown knowledge base app (Electron).",
        why_hungry="Large vaults with many community plugins increase memory usage.",
        safety="safe",
        action_tip="Disable unused community plugins or close Obsidian when idle.",
    ),
    # --- Drivers & Vendor Utilities ---
    "nvcontainer": ProcessInfo(
        key="nvcontainer",
        friendly_name="NVIDIA Container Service",
        category="Driver / Utility",
        what_it_is="Hosts NVIDIA GeForce Experience / App overlay, telemetry, and driver services.",
        why_hungry="Instant Replay / ShadowPlay overlay continuously buffers video in RAM/GPU.",
        safety="caution",
        action_tip="Turn off NVIDIA In-Game Overlay if you don't record gameplay.",
    ),
    "creative cloud": ProcessInfo(
        key="creative cloud",
        friendly_name="Adobe Creative Cloud",
        category="Media",
        what_it_is="Adobe app updater, font sync, and cloud library manager.",
        why_hungry="Spawns several background helpers that stay resident even when Photoshop/Premiere are closed.",
        safety="safe",
        action_tip="Disable 'Launch Creative Cloud at login' in Creative Cloud preferences.",
    ),
}


def normalize_process_name(name: str) -> str:
    """Normalize a process name (lowercase, strip trailing `.exe`)."""
    cleaned = name.strip().lower()
    if cleaned.endswith(".exe"):
        cleaned = cleaned[:-4]
    return cleaned


def explain_process(name: str) -> ProcessInfo:
    """Look up a plain-English explanation for any process name.

    Matches exact normalized names first, then prefix matches (e.g., `python3.12` -> `python`),
    and falls back to a helpful generic explanation so no process is left unexplained.
    """
    norm = normalize_process_name(name)
    if norm in PROCESS_KNOWLEDGE:
        return PROCESS_KNOWLEDGE[norm]

    # Prefix / variant matching (e.g., python3.12, docker-buildx, ollama_llama_server)
    for key, info in PROCESS_KNOWLEDGE.items():
        if norm.startswith(key) and (len(norm) == len(key) or norm[len(key)] in ("-", "_", ".", " ", "3", "2")):
            return info

    # Heuristic fallback for Windows services / unknown user apps
    if "service" in norm or "svc" in norm or "host" in norm or "broker" in norm:
        return ProcessInfo(
            key=norm,
            friendly_name=name,
            category="Background Service",
            what_it_is=f"Background system or application service (`{name}`).",
            why_hungry="Background services occasionally spike CPU/RAM during updates, indexing, or sync.",
            safety="caution",
            action_tip="Check which installed app owns this service before stopping it.",
        )

    return ProcessInfo(
        key=norm,
        friendly_name=name,
        category="Application",
        what_it_is=f"User-installed application or background helper (`{name}`).",
        why_hungry="Active workloads, open windows, or cached data are keeping it in memory.",
        safety="caution",
        action_tip="Save any open work in this app before closing it if you don't currently need it.",
    )
