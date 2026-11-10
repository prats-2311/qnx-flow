import os
import subprocess
import re
from typing import Dict, List, Any
from .config import QnxConfig

def execute_qemu_test(workspace_dir: str, target_dir: str, config: QnxConfig) -> Dict[str, Any]:
    target_rel = os.path.relpath(target_dir, workspace_dir)
    
    docker_cmd = [
        "docker", "run", "--rm",
        "--platform", "linux/amd64",
        "-v", f"{workspace_dir}:/workspace",
        "-w", f"/workspace/{target_rel}",
        config.docker_image,
        "bash", "-c",
        f"timeout {config.timeout_sec} qemu-system-x86_64 "
        "-m 1024 -smp 2 -cpu max "
        "-kernel output/ifs.bin "
        "-drive file=output/disk-qemu.vmdk,if=ide,id=drv0 "
        "-nographic -monitor none -serial stdio -no-reboot"
    ]

    proc = subprocess.Popen(
        docker_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1
    )

    tests: List[Dict[str, Any]] = []
    summary = {"total": 0, "passed": 0, "failed": 0}
    raw_lines: List[str] = []
    in_report = False
    crashed = False
    crash_reason = ""

    test_pattern = re.compile(r'\[QNX-FLOW-TEST\] name="([^"]+)" status=([A-Z]+) cycles=(\d+) us=([0-9.]+)(?: reason="([^"]+)")?')
    summary_pattern = re.compile(r'\[QNX-FLOW-SUMMARY\] total=(\d+) passed=(\d+) failed=(\d+)')
    crash_pattern = re.compile(r'(Process \d+ \(.*\) terminated (?:SIG[A-Z]+|code \d+)|Memory fault|core dumped|Trap \w+)', re.IGNORECASE)

    while True:
        line = proc.stdout.readline()
        if not line and proc.poll() is not None:
            break
        if line:
            raw_lines.append(line)
            clean = line.strip()

            # Check for QNX microkernel crash / trap
            m_crash = crash_pattern.search(clean)
            if m_crash and not crashed:
                crashed = True
                crash_reason = m_crash.group(1)

            if "[QNX-FLOW-REPORT-START]" in clean:
                in_report = True
                continue
            if "[QNX-FLOW-REPORT-END]" in clean:
                in_report = False
                continue
            
            m_test = test_pattern.search(clean)
            if m_test:
                tests.append({
                    "name": m_test.group(1),
                    "status": m_test.group(2),
                    "cycles": int(m_test.group(3)),
                    "us": float(m_test.group(4)),
                    "reason": m_test.group(5) if m_test.group(5) else ""
                })
                continue

            m_sum = summary_pattern.search(clean)
            if m_sum:
                summary["total"] = int(m_sum.group(1))
                summary["passed"] = int(m_sum.group(2))
                summary["failed"] = int(m_sum.group(3))
                continue

    proc.wait()

    # If the process crashed before emitting a complete summary
    if crashed and summary["total"] == 0:
        summary["total"] = 1
        summary["failed"] = 1
        tests.append({
            "name": "qnx_microkernel_execution",
            "status": "FAIL",
            "cycles": 0,
            "us": 0.0,
            "reason": f"Fatal Kernel Trap: {crash_reason}"
        })

    return {
        "tests": tests,
        "summary": summary,
        "crashed": crashed,
        "crash_reason": crash_reason,
        "exit_code": proc.returncode,
        "raw_output": "".join(raw_lines)
    }
