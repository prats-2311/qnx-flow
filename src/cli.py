import argparse
import os
import subprocess
import sys
import json
import time
from .config import load_config, QnxConfig, SUPPORTED_ACCELS, SUPPORTED_ARCHES, validate_accel, validate_target_arch
from .compiler import compile_test, is_native_host
from .image import assemble_test_image
from .runner import execute_qemu_test, build_runner_argv
from .serial_parser import overall_passed
from .abharness import ab_passed, verdicts_from_samples
from .agentcheck import agent_failures
from .reporter import print_terminal_report, export_junit_xml, export_github_summary, export_html_report

def cmd_init(args, workspace: str):
    config_path = os.path.join(workspace, "qnx-flow.json")
    if os.path.exists(config_path):
        print(f"[qnx-flow] Configuration already exists: {config_path}")
        return 0

    default_config = {
        "project_name": "qnx-app",
        "target_arch": "x86_64",
        "sdp_path": "qnx/sdp800",
        "docker_image": "qnx-dev",
        "timeout_sec": 25,
        "cflags": ["-O2", "-Wall", "-Iinclude"],
        "tests": ["tests/example_suite.c"]
    }
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(default_config, f, indent=2)

    os.makedirs(os.path.join(workspace, "tests"), exist_ok=True)
    os.makedirs(os.path.join(workspace, "include"), exist_ok=True)

    # Generate .vscode/tasks.json for seamless VS Code integration
    vscode_dir = os.path.join(workspace, ".vscode")
    os.makedirs(vscode_dir, exist_ok=True)
    tasks_config = {
        "version": "2.0.0",
        "tasks": [
            {
                "label": "QNX Flow: Test",
                "type": "shell",
                "command": "./qnx-flow test --junit reports/junit.xml --html reports/report.html",
                "group": {"kind": "test", "isDefault": True},
                "problemMatcher": []
            },
            {
                "label": "QNX Flow: Benchmark Microkernel IPC",
                "type": "shell",
                "command": "./qnx-flow bench",
                "group": "test",
                "problemMatcher": []
            },
            {
                "label": "QNX Flow: Watch Mode",
                "type": "shell",
                "command": "./qnx-flow watch",
                "problemMatcher": []
            },
            {
                "label": "QNX Flow: MCP Server",
                "type": "shell",
                "command": "./qnx-flow mcp",
                "problemMatcher": []
            }
        ]
    }
    with open(os.path.join(vscode_dir, "tasks.json"), "w", encoding="utf-8") as f:
        json.dump(tasks_config, f, indent=2)

    print(f"[qnx-flow] Initialized project with qnx-flow.json and .vscode/tasks.json")
    return 0

def resolve_native_mode(args):
    native_flag = getattr(args, "native", False)
    docker_flag = getattr(args, "docker", False)
    if native_flag and docker_flag:
        raise ValueError("Cannot specify both --native and --docker")
    if native_flag:
        return True
    if docker_flag:
        return False
    return None


def cmd_build(args, workspace: str):
    cfg = load_config(workspace, args.config)
    native = resolve_native_mode(args)
    os.makedirs(os.path.join(workspace, "build"), exist_ok=True)
    
    success = True
    for test_src in cfg.tests:
        bin_name = os.path.splitext(os.path.basename(test_src))[0]
        out_bin = os.path.join("build", bin_name)
        print(f"[qnx-flow] Cross-compiling {test_src} -> {out_bin}...")
        if not compile_test(workspace, test_src, out_bin, cfg, native=native):
            success = False
            break
            
    return 0 if success else 1

def run_test_pipeline(workspace: str, test_src: str, cfg: QnxConfig, junit_path: str = None, markdown_path: str = None, html_path: str = None, quiet: bool = False, native=None):
    os.makedirs(os.path.join(workspace, "build"), exist_ok=True)
    bin_name = "test_runner"
    out_bin = os.path.join("build", bin_name)
    use_native = is_native_host(native)
    
    if not quiet:
        print(f"\n[qnx-flow] Step 1/3: Cross-compiling {test_src} (QNX 8.0 {cfg.target_arch})...")
    if not compile_test(workspace, test_src, out_bin, cfg, native=use_native):
        return {
            "tests": [],
            "summary": {"total": 0, "passed": 0, "failed": 1},
            "crashed": False,
            "crash_reason": "",
            "complete": False,
            "exit_code": 1,
        }

    target_dir = os.path.join(workspace, "build", "qemu_target")
    binary_for_ifs = os.path.abspath(os.path.join(workspace, out_bin)) if use_native else f"/workspace/{out_bin}"
    if not quiet:
        print("[qnx-flow] Step 2/3: Synthesizing QNX IFS boot image...")
    if not assemble_test_image(workspace, binary_for_ifs, target_dir, cfg, native=use_native):
        return {
            "tests": [],
            "summary": {"total": 0, "passed": 0, "failed": 1},
            "crashed": False,
            "crash_reason": "",
            "complete": False,
            "exit_code": 1,
        }

    if not quiet:
        print("[qnx-flow] Step 3/3: Booting headless QEMU & executing tests...")
    report = execute_qemu_test(workspace, target_dir, cfg, native=use_native)

    if not quiet:
        print_terminal_report(report)

    if junit_path:
        export_junit_xml(report, os.path.join(workspace, junit_path))
        if not quiet:
            print(f"[qnx-flow] JUnit XML report written to: {junit_path}")

    if html_path:
        export_html_report(report, os.path.join(workspace, html_path), quiet=quiet)

    # Export GitHub Step Summary if in CI or explicitly requested
    export_github_summary(report, os.path.join(workspace, markdown_path) if markdown_path else None)

    return report

def _write_saved_log(save_log: str, workspace: str, suite_src: str, cfg: QnxConfig, use_native: bool, report: dict):
    log_path = os.path.join(workspace, save_log) if not os.path.isabs(save_log) else save_log
    os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as f:
        f.write(report.get("raw_output", ""))

    target_dir = os.path.join(workspace, "build", "qemu_target")
    raw_argv = report.get("qemu_argv") or build_runner_argv(
        workspace, target_dir, cfg, native=use_native
    )
    ws_abs = os.path.abspath(workspace)
    home_dir = os.path.expanduser("~")
    qemu_argv = []
    for item in raw_argv:
        s = str(item).replace(ws_abs, "<workspace>")
        if home_dir and home_dir != "/":
            s = s.replace(home_dir, "<home>")
        qemu_argv.append(s)

    env_sidecar = {
        "arch": cfg.target_arch,
        "accel": cfg.accel,
        "qemu_argv": qemu_argv,
        "git_commit": _detect_git_commit(workspace),
        "suite": suite_src,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(log_path + ".env.json", "w", encoding="utf-8") as f:
        json.dump(env_sidecar, f, indent=2)
    print(f"[qnx-flow] Raw serial log written to: {save_log}")


def cmd_test(args, workspace: str):
    cfg = load_config(workspace, args.config)
    native = resolve_native_mode(args)
    use_native = is_native_host(native)
    test_src = args.suite or (cfg.tests[0] if cfg.tests else "tests/example_suite.c")
    html_out = getattr(args, "html", None)
    report = run_test_pipeline(workspace, test_src, cfg, args.junit, args.markdown, html_path=html_out, native=native)
    save_log = getattr(args, "save_log", None)
    if save_log:
        _write_saved_log(save_log, workspace, test_src, cfg, use_native, report)
    return 0 if overall_passed(report, report.get("exit_code", 1)) else 1

def cmd_bench(args, workspace: str):
    cfg = load_config(workspace, args.config)
    native = resolve_native_mode(args)
    bench_src = args.suite or "tests/ipc_benchmark.c"
    html_out = getattr(args, "html", None)
    print(f"[qnx-flow] Running QNX Neutrino Microkernel IPC & Latency Benchmark...")
    report = run_test_pipeline(workspace, bench_src, cfg, args.junit, args.markdown, html_path=html_out, native=native)
    return 0 if overall_passed(report, report.get("exit_code", 1)) else 1

V2_TAIL_RULE = {"q": 0.95, "threshold": 0.25, "alpha": 0.01, "min_n": 100}


DEFAULT_THRESHOLD = 0.10
DEFAULT_ALPHA = 0.01
MEDIAN_MIN_N = 10


def build_ab_payload(report, tail=None, require_os=False, threshold=DEFAULT_THRESHOLD, alpha=DEFAULT_ALPHA):
    ab_samples = report.get("ab_samples", {})
    verdicts = verdicts_from_samples(ab_samples, threshold=threshold, alpha=alpha, min_n=MEDIAN_MIN_N, tail=tail)
    failures = agent_failures(report, expected_cases=len(ab_samples), require_os=require_os)
    ok = ab_passed(report, report.get("exit_code", 1), verdicts) and len(failures) == 0
    exit_code = 0 if ok else 1

    return {
        "verdicts": verdicts,
        "agent": report.get("agent", {}),
        "agent_failures": failures,
        "exit_code": exit_code,
        "decision_rule": {"threshold": threshold, "alpha": alpha, "min_n": MEDIAN_MIN_N},
    }


def run_ab_pipeline(workspace: str, suite_src: str, cfg: QnxConfig, quiet: bool = False, native=None, tail=None):
    os.makedirs(os.path.join(workspace, "build"), exist_ok=True)
    out_bin = os.path.join("build", "test_runner")
    use_native = is_native_host(native)

    if not quiet:
        print(f"\n[qnx-flow] Step 1/3: Cross-compiling {suite_src} (QNX 8.0 {cfg.target_arch})...")
    if not compile_test(workspace, suite_src, out_bin, cfg, native=use_native):
        report = {
            "tests": [],
            "summary": {"total": 0, "passed": 0, "failed": 1},
            "ab_verdicts": {},
            "ab_samples": {},
            "agent": {},
            "crashed": False,
            "crash_reason": "",
            "complete": False,
            "exit_code": 1,
        }
    else:
        target_dir = os.path.join(workspace, "build", "qemu_target")
        binary_for_ifs = os.path.abspath(os.path.join(workspace, out_bin)) if use_native else f"/workspace/{out_bin}"
        if not quiet:
            print("[qnx-flow] Step 2/3: Synthesizing QNX IFS boot image...")
        if not assemble_test_image(workspace, binary_for_ifs, target_dir, cfg, native=use_native):
            report = {
                "tests": [],
                "summary": {"total": 0, "passed": 0, "failed": 1},
                "ab_verdicts": {},
                "ab_samples": {},
                "agent": {},
                "crashed": False,
                "crash_reason": "",
                "complete": False,
                "exit_code": 1,
            }
        else:
            if not quiet:
                print("[qnx-flow] Step 3/3: Booting headless QEMU & running same-boot A/B suite...")
            report = execute_qemu_test(workspace, target_dir, cfg, native=use_native)

    payload = build_ab_payload(report, tail=tail, require_os=True, threshold=cfg.threshold, alpha=cfg.alpha)
    return payload, report


def _print_ab_report(payload, report):
    verdicts = payload["verdicts"]
    agent = payload["agent"]
    failures = payload["agent_failures"]
    has_tail = any("tail" in res for res in verdicts.values())

    cps = None
    try:
        raw_cps = agent.get("cps")
        if raw_cps is not None and float(raw_cps) > 0:
            cps = float(raw_cps)
    except (TypeError, ValueError):
        cps = None

    unit = "µs" if cps else "cyc"
    width = 114 if has_tail else 92
    print("\n" + "=" * width)
    print("                     QNX-FLOW SAME-BOOT A/B REGRESSION REPORT")
    print("=" * width)
    if has_tail:
        print(
            f" {'CASE':<24} | {'A (old) (' + unit + ')':<13} | {'B (new) (' + unit + ')':<13} | "
            f"{'RATIO':<7} | {'P-VALUE':<9} | {'TAIL RATIO':<10} | {'TAIL':<15} | {'VERDICT'}"
        )
    else:
        print(f" {'CASE':<28} | {'A (old) (' + unit + ')':<14} | {'B (new) (' + unit + ')':<14} | {'RATIO':<7} | {'P-VALUE':<9} | {'VERDICT'}")
    print("-" * width)

    for name, res in verdicts.items():
        med_a = res.get("baseline_median", 0.0)
        med_b = res.get("candidate_median", 0.0)
        if cps:
            a_str = f"{(med_a / cps) * 1e6:.2f}"
            b_str = f"{(med_b / cps) * 1e6:.2f}"
        else:
            a_str = f"{med_a:.0f}"
            b_str = f"{med_b:.0f}"
        ratio = res.get("median_ratio", 0.0)
        ratio_str = f"{ratio:.2f}x" if ratio != float("inf") else "inf"
        p_val = res.get("p_value")
        p_str = f"{p_val:.2e}" if p_val is not None else "N/A"
        verdict = res.get("verdict", "INSUFFICIENT")
        if has_tail:
            tail_res = res.get("tail") or {}
            t_ratio = tail_res.get("tail_ratio")
            if t_ratio is None:
                t_ratio_str = "N/A"
            elif t_ratio == float("inf"):
                t_ratio_str = "inf"
            else:
                t_ratio_str = f"{t_ratio:.2f}x"
            t_verdict = tail_res.get("verdict", "N/A")
            print(
                f" {name:<24} | {a_str:<13} | {b_str:<13} | {ratio_str:<7} | "
                f"{p_str:<9} | {t_ratio_str:<10} | {t_verdict:<15} | {verdict}"
            )
        else:
            print(f" {name:<28} | {a_str:<14} | {b_str:<14} | {ratio_str:<7} | {p_str:<9} | {verdict}")

    print("-" * width)
    print(" PAR = no significant change · REGRESSION = B slower beyond the threshold · FASTER = B faster")
    rule = payload.get("decision_rule") or {}
    if (rule.get("threshold", DEFAULT_THRESHOLD), rule.get("alpha", DEFAULT_ALPHA)) != (DEFAULT_THRESHOLD, DEFAULT_ALPHA):
        print(f" DECISION RULE: REGRESSION if B is over {rule['threshold'] * 100:g}% slower at p < {rule['alpha']:g} (qnx-flow.json)")
    if failures:
        print(" AGENT CHECK: FAILED")
        for f in failures:
            print(f"   - {f}")
    else:
        os_str = f" os={agent.get('sysname')} {agent.get('release', '')}".rstrip() if agent.get("sysname") else ""
        print(
            f" AGENT CHECK: OK (policy={agent.get('measure_policy')} prio={agent.get('measure_prio')} "
            f"reporter={agent.get('reporter_prio')} runmask={agent.get('runmask')} "
            f"resmgr={agent.get('resmgr')} batches={agent.get('msgsend_batches')}{os_str})"
        )
    if report.get("crashed"):
        print(f" CRASH DETECTED: {report.get('crash_reason')}")
    elif not report.get("complete"):
        print(" INCOMPLETE: [QNX-FLOW-REPORT-END] was not received.")
    print(f" OVERALL EXIT CODE: {payload['exit_code']}")
    print("=" * width + "\n")


def _detect_git_commit(workspace: str) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return "unknown"


def cmd_ab(args, workspace: str):
    cfg = load_config(workspace, args.config)
    if getattr(args, "timeout", None) is not None:
        cfg.timeout_sec = int(args.timeout)
    if getattr(args, "accel", None) is not None:
        cfg.accel = validate_accel(args.accel)
    if getattr(args, "arch", None) is not None:
        cfg.target_arch = validate_target_arch(args.arch)
    native = resolve_native_mode(args)
    use_native = is_native_host(native)
    tail_cfg = V2_TAIL_RULE if getattr(args, "tail", False) else None
    payload, report = run_ab_pipeline(workspace, args.suite, cfg, quiet=False, native=native, tail=tail_cfg)
    _print_ab_report(payload, report)

    save_log = getattr(args, "save_log", None)
    if save_log:
        _write_saved_log(save_log, workspace, args.suite, cfg, use_native, report)

    if args.json:
        json_path = os.path.join(workspace, args.json) if not os.path.isabs(args.json) else args.json
        os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        print(f"[qnx-flow] A/B JSON report written to: {args.json}")

    return payload["exit_code"]

def cmd_watch(args, workspace: str):
    cfg = load_config(workspace, args.config)
    native = resolve_native_mode(args)
    test_src = args.suite or (cfg.tests[0] if cfg.tests else "tests/example_suite.c")
    
    watch_dirs = [os.path.join(workspace, d) for d in ["tests", "include", "src"] if os.path.isdir(os.path.join(workspace, d))]
    
    def get_max_mtime():
        max_mtime = 0
        for d in watch_dirs:
            for root, _, files in os.walk(d):
                for f in files:
                    if f.endswith((".c", ".h", ".json", ".py", ".cpp")):
                        p = os.path.join(root, f)
                        try:
                            t = os.path.getmtime(p)
                            if t > max_mtime:
                                max_mtime = t
                        except OSError:
                            pass
        return max_mtime

    print(f"\n[qnx-flow-watch] Watching {len(watch_dirs)} directories for changes. (Press Ctrl+C to stop)")
    print(f"[qnx-flow-watch] Target test suite: {test_src}\n")

    report = run_test_pipeline(workspace, test_src, cfg, args.junit, args.markdown, native=native)
    last_passed = overall_passed(report, report.get("exit_code", 1))

    last_mtime = get_max_mtime()
    try:
        while True:
            time.sleep(1.0)
            current_mtime = get_max_mtime()
            if current_mtime > last_mtime:
                last_mtime = current_mtime
                print("\n" + "="*50)
                print("[qnx-flow-watch] File change detected! Re-executing...")
                print("="*50)
                report = run_test_pipeline(workspace, test_src, cfg, args.junit, args.markdown, native=native)
                last_passed = overall_passed(report, report.get("exit_code", 1))
    except KeyboardInterrupt:
        print("\n[qnx-flow-watch] Stopped watching.")
        return 0 if last_passed else 1

def cmd_mcp(args, workspace: str):
    if getattr(args, "config", False):
        exe_path = os.path.abspath(os.path.join(workspace, "qnx-flow"))
        mcp_cfg = {
            "mcpServers": {
                "qnx-flow": {
                    "command": exe_path,
                    "args": ["mcp"]
                }
            }
        }
        print("\n=== Drop-in MCP Configuration for Claude Code, Cursor, Windsurf, & Antigravity ===")
        print(json.dumps(mcp_cfg, indent=2))
        print("\nAdd this block to your claude_desktop_config.json or .cursor/mcp.json.\n")
        return 0
    from .mcp_server import run_mcp_server
    run_mcp_server(workspace)
    return 0

def main():
    parser = argparse.ArgumentParser(
        prog="qnx-flow",
        description="Unified Inner-Loop & Automated CI/CD Test Harness for QNX 8.0"
    )
    parser.add_argument("--config", "-c", help="Path to configuration file (default: qnx-flow.json)")
    top_mode = parser.add_mutually_exclusive_group()
    top_mode.add_argument("--native", action="store_true", default=False, help="Run QNX tools natively from PATH without Docker")
    top_mode.add_argument("--docker", action="store_true", default=False, help="Force running QNX tools inside Docker")

    mode_parent = argparse.ArgumentParser(add_help=False)
    sub_mode = mode_parent.add_mutually_exclusive_group()
    sub_mode.add_argument("--native", action="store_true", default=argparse.SUPPRESS, help="Run QNX tools natively from PATH without Docker")
    sub_mode.add_argument("--docker", action="store_true", default=argparse.SUPPRESS, help="Force running QNX tools inside Docker")
    
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # init
    p_init = subparsers.add_parser("init", help="Initialize a new qnx-flow project")

    # build
    p_build = subparsers.add_parser("build", parents=[mode_parent], help="Cross-compile tests and project binaries")

    # test
    p_test = subparsers.add_parser("test", parents=[mode_parent], help="Run tests inside live QNX 8.0 microkernel")
    p_test.add_argument("--suite", "-s", help="Path to test source file (overrides qnx-flow.json)")
    p_test.add_argument("--junit", "-j", help="Path to export JUnit XML report (e.g., reports/junit.xml)")
    p_test.add_argument("--markdown", "-m", help="Path to export Markdown report summary")
    p_test.add_argument("--html", "-H", help="Path to export interactive HTML dashboard (e.g., reports/report.html)")
    p_test.add_argument("--save-log", help="Path to save raw serial output and .env.json sidecar")

    # bench
    p_bench = subparsers.add_parser("bench", parents=[mode_parent], help="Run QNX microkernel IPC & latency benchmarks")
    p_bench.add_argument("--suite", "-s", help="Path to benchmark file (default: tests/ipc_benchmark.c)")
    p_bench.add_argument("--junit", "-j", help="Path to export JUnit XML report")
    p_bench.add_argument("--markdown", "-m", help="Path to export Markdown report summary")
    p_bench.add_argument("--html", "-H", help="Path to export interactive HTML dashboard")

    # ab
    p_ab = subparsers.add_parser("ab", parents=[mode_parent], help="Run same-boot interleaved A/B regression comparison")
    p_ab.add_argument("--suite", "-s", required=True, help="Path to A/B suite C/C++ file")
    p_ab.add_argument("--json", help="Path to write JSON results")
    p_ab.add_argument("--timeout", type=int, help="Override QEMU timeout_sec from config")
    p_ab.add_argument("--tail", action="store_true", default=False, help="Apply v2 pre-registered p95 tail rule (q=0.95, threshold=0.25, alpha=0.01, min_n=100)")
    p_ab.add_argument("--accel", choices=SUPPORTED_ACCELS, default=None, help="QEMU accelerator (tcg or kvm)")
    p_ab.add_argument("--arch", choices=SUPPORTED_ARCHES, default=None, help="Target architecture override (x86_64 or aarch64le)")
    p_ab.add_argument("--save-log", help="Path to save raw serial output and .env.json sidecar")

    # watch
    p_watch = subparsers.add_parser("watch", parents=[mode_parent], help="Watch source files and re-run tests on save")
    p_watch.add_argument("--suite", "-s", help="Path to test source file")
    p_watch.add_argument("--junit", "-j", help="Path to export JUnit XML report")
    p_watch.add_argument("--markdown", "-m", help="Path to export Markdown report summary")
    p_watch.add_argument("--html", "-H", help="Path to export interactive HTML dashboard")

    # mcp
    p_mcp = subparsers.add_parser("mcp", help="Run Model Context Protocol (MCP) server for AI coding agents")
    p_mcp.add_argument("--config", action="store_true", help="Print drop-in MCP JSON configuration for Claude Code, Cursor, & Antigravity")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    workspace = os.getcwd()

    if args.command == "init":
        sys.exit(cmd_init(args, workspace))
    elif args.command == "build":
        sys.exit(cmd_build(args, workspace))
    elif args.command == "test":
        sys.exit(cmd_test(args, workspace))
    elif args.command == "bench":
        sys.exit(cmd_bench(args, workspace))
    elif args.command == "ab":
        sys.exit(cmd_ab(args, workspace))
    elif args.command == "watch":
        sys.exit(cmd_watch(args, workspace))
    elif args.command == "mcp":
        sys.exit(cmd_mcp(args, workspace))
    else:
        parser.print_help()
        sys.exit(1)

if __name__ == "__main__":
    main()
