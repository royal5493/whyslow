"""Unit tests for the zero-dependency JSON-RPC 2.0 Stdio MCP Server."""

from __future__ import annotations

import io
import json

from whyslow import __version__
from whyslow.mcp_server import MCP_PROTOCOL_VERSION, WhySlowMCPServer


def _run_stdio_session(messages: list[str], handlers: dict | None = None) -> tuple[list[dict], str]:
    in_buf = io.StringIO("\n".join(messages) + "\n")
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    server = WhySlowMCPServer(tool_handlers=handlers, err_stream=err_buf)
    server.serve(in_stream=in_buf, out_stream=out_buf)

    responses = [json.loads(line) for line in out_buf.getvalue().splitlines() if line.strip()]
    return responses, err_buf.getvalue()


def test_mcp_initialize_notifications_and_tools_list() -> None:
    reqs = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": MCP_PROTOCOL_VERSION}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "ping"}),
    ]
    responses, stderr_text = _run_stdio_session(reqs)

    # notifications/initialized MUST NOT emit a response, so we expect exactly 3 responses
    assert len(responses) == 3

    init_resp = responses[0]
    assert init_resp["id"] == 1
    assert init_resp["result"]["protocolVersion"] == "2024-11-05"
    assert init_resp["result"]["serverInfo"]["name"] == "whyslow"
    assert init_resp["result"]["serverInfo"]["version"] == __version__
    assert "tools" in init_resp["result"]["capabilities"]

    list_resp = responses[1]
    assert list_resp["id"] == 2
    tool_names = [t["name"] for t in list_resp["result"]["tools"]]
    assert tool_names == [
        "diagnose_system",
        "scan_disk_bloat",
        "audit_startup",
        "check_network",
        "check_hardware_health",
    ]

    ping_resp = responses[2]
    assert ping_resp["id"] == 3
    assert ping_resp["result"] == {}

    # Logs must go strictly to stderr
    assert "[whyslow-mcp]" in stderr_text


def test_mcp_tools_call_all_five_tools_and_errors() -> None:
    stub_handlers = {
        "diagnose_system": lambda args: {"health_score": 88, "top_n": args.get("top_n", 10)},
        "scan_disk_bloat": lambda args: {"total_human": "4.20 GB", "stale_days": args.get("stale_days", 30)},
        "audit_startup": lambda _args: {"high_impact_count": 2},
        "check_network": lambda _args: {"status": "healthy"},
        "check_hardware_health": lambda _args: {"overall_status": "healthy"},
    }
    reqs = [
        json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "diagnose_system", "arguments": {"top_n": 5}}}),
        json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "scan_disk_bloat", "arguments": {"stale_days": 14}}}),
        json.dumps({"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "audit_startup", "arguments": {}}}),
        json.dumps({"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "check_network", "arguments": {}}}),
        json.dumps({"jsonrpc": "2.0", "id": 14, "method": "tools/call", "params": {"name": "check_hardware_health", "arguments": {}}}),
        json.dumps({"jsonrpc": "2.0", "id": 15, "method": "tools/call", "params": {"name": "nonexistent_tool", "arguments": {}}}),
        json.dumps({"jsonrpc": "2.0", "id": 16, "method": "unknown/method"}),
        "{not valid json",
    ]
    responses, _ = _run_stdio_session(reqs, handlers=stub_handlers)
    assert len(responses) == 8

    # First 5 succeed with text JSON payloads
    for idx, expected_key in enumerate(("health_score", "total_human", "high_impact_count", "status", "overall_status")):
        res = responses[idx]["result"]
        assert res["isError"] is False
        parsed = json.loads(res["content"][0]["text"])
        assert expected_key in parsed

    # Unknown tool -> JSON-RPC -32602
    assert responses[5]["error"]["code"] == -32602
    # Unknown method -> JSON-RPC -32601
    assert responses[6]["error"]["code"] == -32601
    # Malformed JSON -> JSON-RPC -32700
    assert responses[7]["error"]["code"] == -32700


def test_mcp_real_diagnose_system_call() -> None:
    reqs = [
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {"name": "diagnose_system", "arguments": {"top_n": 3, "sample_interval": 0.05}},
            }
        )
    ]
    responses, _ = _run_stdio_session(reqs)
    assert len(responses) == 1
    res = responses[0]["result"]
    assert res["isError"] is False
    payload = json.loads(res["content"][0]["text"])
    assert payload["ram_total_gb"] > 0
    assert len(payload["top_processes"]) <= 3


def test_mcp_malformed_params_and_invalid_tool_arguments() -> None:
    reqs = [
        # Non-object JSON-RPC payload
        json.dumps([1, 2, 3]),
        # Non-dict params
        json.dumps({"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": ["bad"]}),
        # Missing tool name
        json.dumps({"jsonrpc": "2.0", "id": 21, "method": "tools/call", "params": {}}),
        # Non-dict arguments
        json.dumps({"jsonrpc": "2.0", "id": 22, "method": "tools/call", "params": {"name": "diagnose_system", "arguments": "bad"}}),
        # Invalid top_n type -> handled cleanly as isError: True
        json.dumps({"jsonrpc": "2.0", "id": 23, "method": "tools/call", "params": {"name": "diagnose_system", "arguments": {"top_n": "not-an-int"}}}),
        # Bare string paths instead of list -> handled cleanly as isError: True
        json.dumps({"jsonrpc": "2.0", "id": 24, "method": "tools/call", "params": {"name": "scan_disk_bloat", "arguments": {"paths": "C:\\Users"}}}),
        # Null optional args -> gracefully defaults
        json.dumps({"jsonrpc": "2.0", "id": 25, "method": "tools/call", "params": {"name": "diagnose_system", "arguments": {"top_n": None, "sample_interval": 0.05}}}),
    ]
    responses, _ = _run_stdio_session(reqs)
    assert len(responses) == 7
    assert responses[0]["error"]["code"] == -32600
    assert responses[1]["error"]["code"] == -32602
    assert responses[2]["error"]["code"] == -32602
    assert responses[3]["error"]["code"] == -32602
    assert responses[4]["result"]["isError"] is True
    assert responses[5]["result"]["isError"] is True
    assert responses[6]["result"]["isError"] is False
