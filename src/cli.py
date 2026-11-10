import argparse
import os
import sys
import json
from .config import load_config, QnxConfig
from .compiler import compile_test
from .image import assemble_test_image
from .runner import execute_qemu_test
from .reporter import print_terminal_report, export_junit_xml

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

def cmd_test(args, workspace: str):
    cfg = load_config(workspace, args.config)
    os.makedirs(os.path.join(workspace, "build"), exist_ok=True)
    
    # Step 1: Compile test binary
    test_src = cfg.tests[0] if cfg.tests else "tests/example_suite.c"
    bin_name = "test_runner"
    out_bin = os.path.join("build", bin_name)
    
    print(f"\n[qnx-flow] Step 1/3: Cross-compiling {test_src} (QNX 8.0 {cfg.target_arch})...")
    if not compile_test(workspace, test_src, out_bin, cfg):
        return 1

    # Step 2: Build IFS image
    target_dir = os.path.join(workspace, "build", "qemu_target")
    print("[qnx-flow] Step 2/3: Synthesizing QNX IFS boot image...")
    if not assemble_test_image(workspace, f"/workspace/{out_bin}", target_dir, cfg):
        return 1

    # Step 3: Run in QEMU
    print("[qnx-flow] Step 3/3: Booting headless QEMU & executing tests...")
    report = execute_qemu_test(workspace, target_dir, cfg)

    # Print Report
    print_terminal_report(report)

    # Export JUnit XML if requested
    if args.junit:
        export_junit_xml(report, os.path.join(workspace, args.junit))
        print(f"[qnx-flow] JUnit XML report written to: {args.junit}")

    summary = report.get("summary", {})
    if summary.get("failed", 0) > 0 or summary.get("total", 0) == 0:
        return 1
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
    p_test.add_argument("--junit", "-j", help="Path to export JUnit XML report (e.g., reports/junit.xml)")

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
    else:
        parser.print_help()
        sys.exit(1)

if __name__ == "__main__":
    main()
