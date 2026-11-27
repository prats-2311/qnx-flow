import os
import subprocess
import sys
from typing import Dict, List, Any
from .config import QnxConfig
from .serial_parser import parse_serial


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

    raw_lines: List[str] = []
    if proc.stdout is not None:
        for line in proc.stdout:
            raw_lines.append(line)

    stderr_text = proc.stderr.read() if proc.stderr is not None else ""
    proc.wait()

    if proc.returncode not in (0, 124) and stderr_text.strip():
        print(stderr_text, file=sys.stderr)

    report = parse_serial(raw_lines)
    report["exit_code"] = proc.returncode
    report["raw_output"] = "".join(raw_lines)
    return report
