import os
import subprocess
import sys
import threading
from typing import Dict, List, Any, Optional
from .compiler import is_native_host
from .config import QnxConfig, validate_target_arch, validate_accel
from .serial_parser import parse_serial


def build_runner_argv(
    workspace_dir: str,
    target_dir: str,
    config: QnxConfig,
    native: Optional[bool] = None,
) -> List[str]:
    """Build an argv list to boot the QNX IFS in QEMU without shell interpolation."""
    arch = validate_target_arch(config.target_arch)
    accel = validate_accel(getattr(config, "accel", "tcg"))
    if arch == "aarch64le":
        if accel == "kvm":
            raise ValueError("KVM acceleration is only supported on x86_64, not aarch64le")
        qemu_argv = [
            "qemu-system-aarch64",
            "-machine", "virt",
            "-cpu", "cortex-a57",
            "-m", "1024",
            "-smp", "2",
            "-kernel", "output/ifs.bin",
            "-nographic",
            "-monitor", "none",
            "-serial", "stdio",
            "-no-reboot",
        ]
    elif accel == "kvm":
        qemu_argv = [
            "qemu-system-x86_64",
            "-accel", "kvm",
            "-m", "1024",
            "-smp", "2",
            "-cpu", "host",
            "-kernel", "output/ifs.bin",
            "-drive", "file=output/disk-qemu.vmdk,if=ide,id=drv0",
            "-nographic",
            "-monitor", "none",
            "-serial", "stdio",
            "-no-reboot",
        ]
    else:
        qemu_argv = [
            "qemu-system-x86_64",
            "-m", "1024",
            "-smp", "2",
            "-cpu", "max",
            "-kernel", "output/ifs.bin",
            "-drive", "file=output/disk-qemu.vmdk,if=ide,id=drv0",
            "-nographic",
            "-monitor", "none",
            "-serial", "stdio",
            "-no-reboot",
        ]

    if is_native_host(native):
        return qemu_argv

    ws = os.path.abspath(workspace_dir)
    target_rel = os.path.relpath(target_dir, ws)
    docker_cmd = [
        "docker", "run", "--rm",
        "--platform", "linux/amd64",
        "-v", f"{ws}:/workspace",
        "-w", f"/workspace/{target_rel}",
    ]
    if accel == "kvm":
        docker_cmd.extend(["--device", "/dev/kvm"])
    docker_cmd.extend([
        config.docker_image,
        "timeout", str(int(config.timeout_sec)),
        *qemu_argv,
    ])
    return docker_cmd


def execute_qemu_test(
    workspace_dir: str,
    target_dir: str,
    config: QnxConfig,
    native: Optional[bool] = None,
) -> Dict[str, Any]:
    use_native = is_native_host(native)
    cmd = build_runner_argv(workspace_dir, target_dir, config, native=use_native)

    proc = subprocess.Popen(
        cmd,
        cwd=target_dir if use_native else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    timed_out = False
    timer = None
    if use_native and config.timeout_sec > 0:
        def _kill():
            nonlocal timed_out
            timed_out = True
            proc.kill()
        timer = threading.Timer(float(config.timeout_sec), _kill)
        timer.daemon = True
        timer.start()

    raw_lines: List[str] = []
    try:
        if proc.stdout is not None:
            for line in proc.stdout:
                raw_lines.append(line)
        stderr_text = proc.stderr.read() if proc.stderr is not None else ""
        proc.wait()
    finally:
        if timer is not None:
            timer.cancel()

    exit_code = 124 if timed_out else proc.returncode
    if exit_code not in (0, 124) and stderr_text.strip():
        print(stderr_text, file=sys.stderr)

    report = parse_serial(raw_lines)
    report["exit_code"] = exit_code
    report["raw_output"] = "".join(raw_lines)
    report["qemu_argv"] = cmd
    return report
