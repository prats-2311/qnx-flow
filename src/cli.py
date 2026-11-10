import argparse
import os
import sys
import json
import time
from .config import load_config, QnxConfig
from .compiler import compile_test
from .image import assemble_test_image
from .runner import execute_qemu_test
from .reporter import print_terminal_report, export_junit_xml, export_github_summary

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
    print(f"[qnx-flow] Initialized project with qnx-flow.json")
    return 0

def cmd_build(args, workspace: str):
    cfg = load_config(workspace, args.config)
    os.makedirs(os.path.join(workspace, "build"), exist_ok=True)
    
    success = True
    for test_src in cfg.tests:
        bin_name = os.path.splitext(os.path.basename(test_src))[0]
        out_bin = os.path.join("build", bin_name)
        print(f"[qnx-flow] Cross-compiling {test_src} -> {out_bin}...")
        if not compile_test(workspace, test_src, out_bin, cfg):
            success = False
            break
            
    return 0 if success else 1

def run_test_pipeline(workspace: str, test_src: str, cfg: QnxConfig, junit_path: str = None, markdown_path: str = None):
    os.makedirs(os.path.join(workspace, "build"), exist_ok=True)
    bin_name = "test_runner"
    out_bin = os.path.join("build", bin_name)
    
    print(f"\n[qnx-flow] Step 1/3: Cross-compiling {test_src} (QNX 8.0 {cfg.target_arch})...")
    if not compile_test(workspace, test_src, out_bin, cfg):
        return 1

    target_dir = os.path.join(workspace, "build", "qemu_target")
    print("[qnx-flow] Step 2/3: Synthesizing QNX IFS boot image...")
    if not assemble_test_image(workspace, f"/workspace/{out_bin}", target_dir, cfg):
        return 1

    print("[qnx-flow] Step 3/3: Booting headless QEMU & executing tests...")
    report = execute_qemu_test(workspace, target_dir, cfg)

    print_terminal_report(report)

    if junit_path:
        export_junit_xml(report, os.path.join(workspace, junit_path))
        print(f"[qnx-flow] JUnit XML report written to: {junit_path}")

    # Export GitHub Step Summary if in CI or explicitly requested
    export_github_summary(report, os.path.join(workspace, markdown_path) if markdown_path else None)

    summary = report.get("summary", {})
    if summary.get("failed", 0) > 0 or summary.get("total", 0) == 0:
        return 1
    return 0

def cmd_test(args, workspace: str):
    cfg = load_config(workspace, args.config)
    test_src = args.suite or (cfg.tests[0] if cfg.tests else "tests/example_suite.c")
    return run_test_pipeline(workspace, test_src, cfg, args.junit, args.markdown)

def cmd_bench(args, workspace: str):
    cfg = load_config(workspace, args.config)
    bench_src = args.suite or "tests/ipc_benchmark.c"
    print(f"[qnx-flow] Running QNX Neutrino Microkernel IPC & Latency Benchmark...")
    return run_test_pipeline(workspace, bench_src, cfg, args.junit, args.markdown)

def cmd_watch(args, workspace: str):
    cfg = load_config(workspace, args.config)
    test_src = args.suite or (cfg.tests[0] if cfg.tests else "tests/example_suite.c")
    
    watch_dirs = [os.path.join(workspace, d) for d in ["tests", "include", "src"] if os.path.isdir(os.path.join(workspace, d))]
    
    def get_max_mtime():
        max_mtime = 0
        for d in watch_dirs:
            for root, _, files in os.walk(d):
                for f in files:
                    if f.endswith((".c", ".h", ".json", ".py")):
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

    # Initial run
    run_test_pipeline(workspace, test_src, cfg, args.junit, args.markdown)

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
                run_test_pipeline(workspace, test_src, cfg, args.junit, args.markdown)
    except KeyboardInterrupt:
        print("\n[qnx-flow-watch] Stopped watching.")
        return 0

def main():
    parser = argparse.ArgumentParser(
        prog="qnx-flow",
        description="Unified Inner-Loop & Automated CI/CD Test Harness for QNX 8.0"
    )
    parser.add_argument("--config", "-c", help="Path to configuration file (default: qnx-flow.json)")
    
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # init
    p_init = subparsers.add_parser("init", help="Initialize a new qnx-flow project")

    # build
    p_build = subparsers.add_parser("build", help="Cross-compile tests and project binaries")

    # test
    p_test = subparsers.add_parser("test", help="Run tests inside live QNX 8.0 microkernel")
    p_test.add_argument("--suite", "-s", help="Path to test source file (overrides qnx-flow.json)")
    p_test.add_argument("--junit", "-j", help="Path to export JUnit XML report (e.g., reports/junit.xml)")
    p_test.add_argument("--markdown", "-m", help="Path to export Markdown report summary")

    # bench
    p_bench = subparsers.add_parser("bench", help="Run QNX microkernel IPC & latency benchmarks")
    p_bench.add_argument("--suite", "-s", help="Path to benchmark file (default: tests/ipc_benchmark.c)")
    p_bench.add_argument("--junit", "-j", help="Path to export JUnit XML report")
    p_bench.add_argument("--markdown", "-m", help="Path to export Markdown report summary")

    # watch
    p_watch = subparsers.add_parser("watch", help="Watch source files and re-run tests on save")
    p_watch.add_argument("--suite", "-s", help="Path to test source file")
    p_watch.add_argument("--junit", "-j", help="Path to export JUnit XML report")
    p_watch.add_argument("--markdown", "-m", help="Path to export Markdown report summary")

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
    elif args.command == "watch":
        sys.exit(cmd_watch(args, workspace))
    else:
        parser.print_help()
        sys.exit(1)

if __name__ == "__main__":
    main()
