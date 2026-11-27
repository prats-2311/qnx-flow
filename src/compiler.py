import os
import shutil
import subprocess
import sys
from typing import List, Optional
from .config import QnxConfig, validate_target_arch


def is_native_host(native: Optional[bool] = None) -> bool:
    """Return True if tools should run directly on the host rather than via Docker."""
    if native is not None:
        return native
    return shutil.which("qcc") is not None


def _arch_variant(target_arch: str, is_cpp: bool) -> str:
    validate_target_arch(target_arch)
    base = "12.2.0,gcc_ntox86_64" if target_arch == "x86_64" else "12.2.0,gcc_ntoaarch64le"
    return f"{base}_cxx" if is_cpp else base


def build_compile_argv(
    config: QnxConfig,
    source: str,
    output: str,
    native: Optional[bool] = None,
    workspace_dir: Optional[str] = None,
) -> List[str]:
    """Build an argv list to compile `source` to `output` with qcc without shell interpolation."""
    is_cpp = source.endswith((".cpp", ".cc", ".cxx"))
    arch_flag = _arch_variant(config.target_arch, is_cpp)
    qcc_argv = ["qcc", f"-V{arch_flag}", *config.cflags, source, "-o", output]

    if is_native_host(native):
        return qcc_argv

    ws = os.path.abspath(workspace_dir) if workspace_dir else os.getcwd()
    sdp_host = config.sdp_path if os.path.isabs(config.sdp_path) else os.path.join(ws, config.sdp_path)
    dot_qnx_host = os.path.join(ws, "qnx", "dot-qnx")

    return [
        "docker", "run", "--rm",
        "--platform", "linux/amd64",
        "-v", f"{sdp_host}:/opt/qnx800",
        "-v", f"{dot_qnx_host}:/root/.qnx",
        "-v", f"{ws}:/workspace",
        "-w", "/workspace",
        config.docker_image,
        "bash", "-c",
        'source /opt/qnx800/qnxsdp-env.sh >/dev/null && exec "$@"',
        "_",
        *qcc_argv,
    ]


def compile_test(
    workspace_dir: str,
    source_file: str,
    output_binary: str,
    config: QnxConfig,
    native: Optional[bool] = None,
) -> bool:
    use_native = is_native_host(native)
    cmd = build_compile_argv(
        config,
        source_file,
        output_binary,
        native=use_native,
        workspace_dir=workspace_dir,
    )

    res = subprocess.run(
        cmd,
        cwd=workspace_dir if use_native else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if res.returncode != 0:
        print(f"\n[qnx-flow] Cross-compilation failed for {source_file}:", file=sys.stderr)
        print(res.stderr, file=sys.stderr)
        return False
    return True
