"""Zero-dependency JSON-RPC 2.0 Stdio MCP Server for WhySlow (Protocol 2024-11-05).

Exposes 5 read-only system diagnostic tools to AI coding agents (Antigravity, Claude Code, Cursor).
Reads newline-delimited JSON-RPC messages from stdin, writes JSON-RPC responses strictly to stdout,
and logs diagnostics exclusively to stderr.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable, TextIO

from whyslow import __version__
from whyslow.hardware import run_hardware_health_check
from whyslow.network import run_network_diagnostics
from whyslow.scanner import scan_disk, scan_system
from whyslow.startup import scan_startup_items

MCP_PROTOCOL_VERSION = "2024-11-05"

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "diagnose_system",
        "description": (
            "Inspect live CPU, RAM, primary disk usage, health score, and top resource-consuming "
            "processes with plain-English explanations and safety guidance (read-only)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "top_n": {
                    "type": "integer",
                    "description": "Number of top resource-consuming processes to return (default 10).",
                    "minimum": 1,
                    "maximum": 30,
                },
                "sample_interval": {
                    "type": "number",
                    "description": "CPU sampling interval in seconds (default 0.25).",
                    "minimum": 0.05,
                    "maximum": 2.0,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "scan_disk_bloat",
        "description": (
            "Scan developer project folders and cross-platform OS/package caches (node_modules, "
            ".venv, pip, uv, Hugging Face, Ollama, npm/yarn/pnpm/cargo/gradle, brew, Xcode, apt, temp) "
            "for reclaimable disk space without deleting any files (read-only)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of directory paths to scan instead of default dev folders.",
                },
                "stale_days": {
                    "type": "integer",
                    "description": "Days untouched before node_modules is flagged stale (default 30).",
                    "minimum": 1,
                },
                "include_system_caches": {
                    "type": "boolean",
                    "description": "Whether to include global OS & package manager caches (default true).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "audit_startup",
        "description": (
            "Audit startup applications (HKCU/HKLM Run keys and Startup folder on Windows) with "
            "plain-English descriptions, boot impact ratings, and safety badges (read-only)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "check_network",
        "description": (
            "Run 1-Click Network Doctor: parallel ping (1.1.1.1, 8.8.8.8), System vs Cloudflare/Google "
            "DNS latency benchmark, live upload/download throughput, and active network processes (read-only)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "check_hardware_health",
        "description": (
            "Check laptop battery wear health (% of original design capacity & cycle count), "
            "SSD/HDD SMART health & temperature, and CPU frequency/thermal throttling (read-only)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
]


def _coerce_int(value: Any, default: int, name: str) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"Parameter '{name}' must be an integer.")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Parameter '{name}' must be an integer.") from exc


def _coerce_float(value: Any, default: float, name: str) -> float:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"Parameter '{name}' must be a number.")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Parameter '{name}' must be a number.") from exc


def _tool_diagnose_system(args: dict[str, Any]) -> dict[str, Any]:
    top_n = _coerce_int(args.get("top_n"), 10, "top_n")
    top_n = max(1, min(30, top_n))
    sample_interval = _coerce_float(args.get("sample_interval"), 0.25, "sample_interval")
    sample_interval = max(0.05, min(2.0, sample_interval))
    return scan_system(top_n=top_n, sample_interval=sample_interval).to_dict()


def _tool_scan_disk_bloat(args: dict[str, Any]) -> dict[str, Any]:
    paths = args.get("paths")
    if paths is not None:
        if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip() for p in paths):
            raise ValueError("Parameter 'paths' must be a list of non-empty directory path strings.")
    stale_days = max(1, _coerce_int(args.get("stale_days"), 30, "stale_days"))
    raw_sys_caches = args.get("include_system_caches")
    if raw_sys_caches is None:
        include_system_caches = True
    elif isinstance(raw_sys_caches, bool):
        include_system_caches = raw_sys_caches
    else:
        raise ValueError("Parameter 'include_system_caches' must be a boolean.")
    return scan_disk(
        roots=paths if paths else None,
        stale_days=stale_days,
        include_system_caches=include_system_caches,
    ).to_dict()


def _tool_audit_startup(_args: dict[str, Any]) -> dict[str, Any]:
    return scan_startup_items().to_dict()


def _tool_check_network(_args: dict[str, Any]) -> dict[str, Any]:
    return run_network_diagnostics().to_dict()


def _tool_check_hardware_health(_args: dict[str, Any]) -> dict[str, Any]:
    return run_hardware_health_check().to_dict()


DEFAULT_TOOL_HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "diagnose_system": _tool_diagnose_system,
    "scan_disk_bloat": _tool_scan_disk_bloat,
    "audit_startup": _tool_audit_startup,
    "check_network": _tool_check_network,
    "check_hardware_health": _tool_check_hardware_health,
}


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


class WhySlowMCPServer:
    """Minimal, spec-compliant JSON-RPC 2.0 Stdio MCP server for WhySlow."""

    def __init__(
        self,
        tool_handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
        err_stream: TextIO | None = None,
    ) -> None:
        self._handlers = dict(DEFAULT_TOOL_HANDLERS if tool_handlers is None else tool_handlers)
        self._err = err_stream or sys.stderr
        self.initialized = False

    def _log(self, message: str) -> None:
        print(f"[whyslow-mcp] {message}", file=self._err, flush=True)

    def handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Process a single parsed JSON-RPC 2.0 request/notification.

        Returns a JSON-RPC response dict, or `None` for notifications that expect no reply.
        """
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _jsonrpc_error(None, -32600, "Invalid Request: expected JSON-RPC 2.0 object.")

        method = message.get("method")
        req_id = message.get("id")
        is_notification = "id" not in message
        raw_params = message.get("params")
        if raw_params is not None and not isinstance(raw_params, dict):
            return None if is_notification else _jsonrpc_error(req_id, -32602, "Invalid params: expected JSON object.")
        params = raw_params or {}

        if not isinstance(method, str):
            return None if is_notification else _jsonrpc_error(req_id, -32600, "Invalid Request: missing method.")

        # Notifications (no response emitted)
        if method == "notifications/initialized":
            self.initialized = True
            self._log("Client initialized.")
            return None
        if method.startswith("notifications/"):
            return None

        # Standard MCP methods
        if method == "initialize":
            return _jsonrpc_result(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {},
                    },
                    "serverInfo": {
                        "name": "whyslow",
                        "version": __version__,
                    },
                },
            )

        if method == "ping":
            return _jsonrpc_result(req_id, {})

        if method == "tools/list":
            return _jsonrpc_result(req_id, {"tools": TOOL_DEFINITIONS})

        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments")
            if arguments is None:
                arguments = {}
            if not isinstance(tool_name, str) or tool_name not in self._handlers:
                return _jsonrpc_error(req_id, -32602, f"Unknown tool: {tool_name!r}")
            if not isinstance(arguments, dict):
                return _jsonrpc_error(req_id, -32602, "Tool arguments must be a JSON object.")

            try:
                data = self._handlers[tool_name](arguments)
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(data, indent=2),
                            }
                        ],
                        "isError": False,
                    },
                )
            except Exception as exc:  # pragma: no cover - defensive runtime guard
                self._log(f"Tool '{tool_name}' failed: {exc}")
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps({"error": str(exc)}),
                            }
                        ],
                        "isError": True,
                    },
                )

        if is_notification:
            return None
        return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")

    def serve(
        self,
        in_stream: TextIO | None = None,
        out_stream: TextIO | None = None,
    ) -> None:
        """Run the newline-delimited JSON-RPC 2.0 stdio loop until EOF."""
        reader = in_stream or sys.stdin
        writer = out_stream or sys.stdout
        self._log(f"WhySlow MCP server v{__version__} listening on stdio (protocol {MCP_PROTOCOL_VERSION}).")

        for raw_line in reader:
            line = raw_line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                self._log(f"Parse error: {exc}")
                resp = _jsonrpc_error(None, -32700, f"Parse error: {exc}")
                writer.write(json.dumps(resp) + "\n")
                writer.flush()
                continue

            response = self.handle_message(payload)
            if response is not None:
                writer.write(json.dumps(response) + "\n")
                writer.flush()


def run_stdio_mcp_server() -> None:
    """Entrypoint for `whyslow mcp`."""
    server = WhySlowMCPServer()
    server.serve()
