import os
import subprocess
import sys
from typing import List, Optional
from .compiler import is_native_host
from .config import QnxConfig, validate_target_arch


def build_image_argv(
    workspace_dir: str,
    target_dir: str,
    config: QnxConfig,
    native: Optional[bool] = None,
) -> List[str]:
    """Build an argv list to run mkqnximage without interpolating paths into a shell string."""
    validate_target_arch(config.target_arch)
    mkqnx_argv = [
        "mkqnximage",
        "--type=qemu",
        f"--arch={config.target_arch}",
        "--clean",
        "--noprompt",
        "--ssh-ident=none",
    ]

    if is_native_host(native):
        return mkqnx_argv

    ws = os.path.abspath(workspace_dir)
    sdp_host = config.sdp_path if os.path.isabs(config.sdp_path) else os.path.join(ws, config.sdp_path)
    dot_qnx_host = os.path.join(ws, "qnx", "dot-qnx")
    target_rel = os.path.relpath(target_dir, ws)

    return [
        "docker", "run", "--rm",
        "--platform", "linux/amd64",
        "-v", f"{sdp_host}:/opt/qnx800",
        "-v", f"{dot_qnx_host}:/root/.qnx",
        "-v", f"{ws}:/workspace",
        "-w", f"/workspace/{target_rel}",
        config.docker_image,
        "bash", "-c",
        'source /opt/qnx800/qnxsdp-env.sh >/dev/null && exec "$@"',
        "_",
        *mkqnx_argv,
    ]


def render_ifs_start() -> str:
    """Return ifs_start.custom content that runs test_runner and triggers a clean reboot."""
    return (
        'display_msg ">>> [QNX-FLOW] STARTING TEST SUITE <<<"\n'
        "/proc/boot/test_runner\n"
        'display_msg ">>> [QNX-FLOW] TEST SUITE COMPLETE <<<"\n'
        "/proc/boot/shutdown -f -S reboot\n"
    )


def assemble_test_image(
    workspace_dir: str,
    binary_path: str,
    target_dir: str,
    config: QnxConfig,
    native: Optional[bool] = None,
) -> bool:
    snippets_dir = os.path.join(target_dir, "local", "snippets")
    os.makedirs(snippets_dir, exist_ok=True)
    options_file = os.path.join(target_dir, "local", "options")
    if os.path.exists(options_file):
        os.remove(options_file)

    # Write custom IFS entries with executable permissions and C++ shared libraries
    ifs_files_path = os.path.join(snippets_dir, "ifs_files.custom")
    with open(ifs_files_path, "w", encoding="utf-8") as f:
        f.write(f"[perms=0755] test_runner = {binary_path}\n")
        f.write("[perms=0755] shutdown = sbin/shutdown\n")
        f.write("libstdc++.so.6 = lib/libstdc++.so.6\n")
        f.write("libm.so.3 = lib/libm.so.3\n")

    ifs_start_path = os.path.join(snippets_dir, "ifs_start.custom")
    with open(ifs_start_path, "w", encoding="utf-8") as f:
        f.write(render_ifs_start())

    use_native = is_native_host(native)
    cmd = build_image_argv(workspace_dir, target_dir, config, native=use_native)

    res = subprocess.run(
        cmd,
        cwd=target_dir if use_native else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if res.returncode != 0:
        print("[qnx-flow] Image synthesis failed:", file=sys.stderr)
        if res.stdout:
            print(res.stdout, file=sys.stderr)
        print(res.stderr, file=sys.stderr)
        return False
    return True
