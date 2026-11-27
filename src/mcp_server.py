"""
mcp_server.py - Model Context Protocol (MCP) Server for QNX Flow

Enables AI coding agents (Claude Code, Cursor, Antigravity, etc.) to natively
cross-compile, boot, test, and profile QNX Neutrino 8.0 applications over JSON-RPC stdio.
"""

import sys
import os
import json
import traceback
from typing import Dict, Any, List

from .config import load_config, QnxConfig
from .compiler import compile_test
from .cli import run_test_pipeline
from .serial_parser import overall_passed

MCP_PROTOCOL_VERSION = "2024-11-05"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "qnx_build",
        "description": "Cross-compiles a C/C++ source file or test suite for QNX Neutrino 8.0 using SDP 8.0 qcc.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_file": {
                    "type": "string",
                    "description": "Path to the C or C++ source file to compile (e.g., tests/example_suite.c)"
                },
                "target_arch": {
                    "type": "string",
                    "enum": ["x86_64", "aarch64"],
                    "default": "x86_64",
                    "description": "Target CPU architecture for QNX compilation"
                }
            },
            "required": ["source_file"]
        }
    },
    {
        "name": "qnx_run_tests",
        "description": "Runs a test suite inside a live headless QNX Neutrino 8.0 microkernel in QEMU. Synthesizes a bootable micro-IFS, parses serial output, and catches kernel traps or timing budget violations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "suite": {
                    "type": "string",
                    "description": "Path to test suite C/C++ file (e.g., tests/example_suite.c, tests/test_shadow_hardware.c)"
                },
                "export_junit": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to export JUnit XML report to reports/junit.xml"
                }
            },
            "required": ["suite"]
        }
    },
    {
        "name": "qnx_benchmark_latency",
        "description": "Runs high-resolution QNX microkernel message passing (MsgSend/MsgReceive/MsgReply) and real-time scheduling latency benchmarks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "benchmark_suite": {
                    "type": "string",
                    "default": "tests/ipc_benchmark.c",
                    "description": "Path to benchmark C file"
                }
            }
        }
    },
    {
        "name": "qnx_shadow_test",
        "description": "Executes hardware shadow clone verification (Automotive CAN bus 0x120/0x130/0x140 or 6-axis Robotics IMU) on virtual QNX target without physical hardware.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "device_type": {
                    "type": "string",
                    "enum": ["automotive_can", "robotics_imu"],
                    "default": "automotive_can",
                    "description": "Shadow hardware device to verify"
                }
            }
        }
    },
    {
        "name": "qnx_system_info",
        "description": "Returns status of the local QNX SDP 8.0 installation, Docker environment, and supported architectures.",
        "inputSchema": {
            "type": "object",
            "properties": {}
        }
    }
]

def send_response(response_dict: Dict[str, Any]):
    line = json.dumps(response_dict)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()

def handle_initialize(msg_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "result": {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {
                "tools": {}
            },
            "serverInfo": {
                "name": "qnx-flow-mcp",
                "version": "1.0.0"
            }
        }
    }

def handle_tools_list(msg_id: Any) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "result": {
            "tools": TOOLS
        }
    }

def handle_tools_call(msg_id: Any, params: Dict[str, Any], workspace: str) -> Dict[str, Any]:
    name = params.get("name")
    args = params.get("arguments", {})
    cfg = load_config(workspace)

    try:
        if name == "qnx_build":
            source_file = args.get("source_file")
            target_arch = args.get("target_arch", "x86_64")
            cfg.target_arch = target_arch
            out_bin = os.path.join("build", os.path.splitext(os.path.basename(source_file))[0])
            os.makedirs(os.path.join(workspace, "build"), exist_ok=True)
            
            success = compile_test(workspace, source_file, out_bin, cfg)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": f"Build {'SUCCESS' if success else 'FAILED'}: {source_file} -> {out_bin} (Arch: {target_arch})"
                        }
                    ],
                    "isError": not success
                }
            }

        elif name == "qnx_run_tests":
            suite = args.get("suite")
            export_junit = args.get("export_junit", True)
            junit_path = os.path.join(workspace, "reports", "junit.xml") if export_junit else None

            results = run_test_pipeline(workspace, suite, cfg, junit_path=junit_path, quiet=True)
            summary = results.get("summary", {})
            total = summary.get("total", 0)
            failed = summary.get("failed", 0)
            passed = summary.get("passed", 0)
            crashed = results.get("crashed", False)
            crash_reason = results.get("crash_reason", "")
            ok = overall_passed(results, results.get("exit_code", 1))

            report_lines = [
                f"=== QNX Neutrino 8.0 Test Results ({suite}) ===",
                f"Status: {'PASSED' if ok else 'FAILED'}",
                f"Total: {total} | Passed: {passed} | Failed: {failed}"
            ]
            if not results.get("complete", False):
                report_lines.append("INCOMPLETE: [QNX-FLOW-REPORT-END] was not received.")
            if crashed:
                report_lines.append(f"CRASH: {crash_reason}")
            for t in results.get("tests", []):
                lat = f" (latency: {t['us']:.2f} µs)" if "us" in t else ""
                report_lines.append(f"  [{t['status']}] {t['name']}{lat}")

            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": "\n".join(report_lines)
                        }
                    ],
                    "isError": not ok
                }
            }

        elif name == "qnx_benchmark_latency":
            suite = args.get("benchmark_suite", "tests/ipc_benchmark.c")
            results = run_test_pipeline(workspace, suite, cfg, quiet=True)
            ok = overall_passed(results, results.get("exit_code", 1))
            report_lines = [
                "=== QNX Neutrino 8.0 Microkernel IPC Latency Benchmark ===",
                "Operation: MsgSend / MsgReceive / MsgReply Channel Round-trip"
            ]
            for t in results.get("tests", []):
                lat = f" | Latency: {t['us']:.2f} µs" if "us" in t else ""
                report_lines.append(f"  [{t['status']}] {t['name']}{lat}")

            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": "\n".join(report_lines)
                        }
                    ],
                    "isError": not ok
                }
            }

        elif name == "qnx_shadow_test":
            device_type = args.get("device_type", "automotive_can")
            suite = "tests/test_shadow_hardware.c"
            results = run_test_pipeline(workspace, suite, cfg, quiet=True)
            ok = overall_passed(results, results.get("exit_code", 1))
            report_lines = [
                f"=== QNX Shadow Hardware Verification: {device_type} ===",
                f"Virtual In-Memory Bus Simulation on QNX 8.0 Target"
            ]
            for t in results.get("tests", []):
                report_lines.append(f"  [{t['status']}] {t['name']}")

            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": "\n".join(report_lines)
                        }
                    ],
                    "isError": not ok
                }
            }

        elif name == "qnx_system_info":
            info = {
                "sdp_path": cfg.sdp_path,
                "target_arch": cfg.target_arch,
                "docker_image": cfg.docker_image,
                "supported_architectures": ["x86_64", "aarch64"],
                "qnx_version": "QNX Neutrino RTOS 8.0.0",
                "compiler": "qcc 12.2.0 (gcc_ntox86_64)",
                "features": [
                    "Headless QEMU Micro-IFS Synthesis",
                    "Real-Time Serial Trap Detection",
                    "Hardware Cycle Counter Latency Assertions",
                    "Automotive CAN & IMU Shadow Clones",
                    "Model Context Protocol (MCP) Server"
                ]
            }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(info, indent=2)
                        }
                    ]
                }
            }

        else:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {name}"
                }
            }

    except Exception as e:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {
                "code": -32603,
                "message": f"Internal error in tool {name}: {str(e)}",
                "data": traceback.format_exc()
            }
        }

def run_mcp_server(workspace: str):
    """Main JSON-RPC stdio event loop."""
    sys.stderr.write("[qnx-flow-mcp] QNX 8.0 MCP Server initialized on stdio.\n")
    sys.stderr.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            send_response({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"}
            })
            continue

        method = req.get("method")
        msg_id = req.get("id")
        params = req.get("params", {})

        if method == "initialize":
            send_response(handle_initialize(msg_id, params))
        elif method == "notifications/initialized":
            # Client notification acknowledgement, no response needed
            pass
        elif method == "tools/list":
            send_response(handle_tools_list(msg_id))
        elif method == "tools/call":
            send_response(handle_tools_call(msg_id, params, workspace))
        elif method == "ping":
            send_response({"jsonrpc": "2.0", "id": msg_id, "result": {}})
        else:
            if msg_id is not None:
                send_response({
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}
                })

