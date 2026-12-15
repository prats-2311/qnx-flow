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


_IMAGE_NOT_FOUND_MARKERS = (
    "Unable to find image",
    "pull access denied",
    "does not match the specified platform",
)


def docker_failure_hint(stderr: str, image: str, run=None) -> Optional[str]:
    """Explain a Docker failure caused by a missing or wrong-platform image; None for any other failure."""
    if not any(marker in (stderr or "") for marker in _IMAGE_NOT_FOUND_MARKERS):
        return None
    run = run or subprocess.run
    fix = f"docker build --platform linux/amd64 -t {image} qnx/"
    res = run(
        ["docker", "image", "inspect", image, "--format", "{{.Os}}/{{.Architecture}}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    platform = res.stdout.strip() if res.returncode == 0 else ""
    if platform and not platform.endswith("/amd64"):
        return (f"[qnx-flow] Docker image '{image}' is {platform}, but qnx-flow runs it as linux/amd64. "
                f"Rebuild it: {fix}")
    return f"[qnx-flow] Docker image '{image}' is not built for linux/amd64. Build it: {fix}"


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

    try:
        res = subprocess.run(
            cmd,
            cwd=workspace_dir if use_native else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except FileNotFoundError as e:
        tool = e.filename or cmd[0]
        print(f"\n[qnx-flow] Cross-compilation failed for {source_file}: '{tool}' was not found on PATH.",
              file=sys.stderr)
        print("[qnx-flow] Fix: source the QNX SDP environment (source <sdp>/qnxsdp-env.sh), or run with --docker.",
              file=sys.stderr)
        return False
    if res.returncode != 0:
        print(f"\n[qnx-flow] Cross-compilation failed for {source_file}:", file=sys.stderr)
        print(res.stderr, file=sys.stderr)
        if not use_native:
            hint = docker_failure_hint(res.stderr, config.docker_image)
            if hint:
                print(hint, file=sys.stderr)
        return False
    return True
