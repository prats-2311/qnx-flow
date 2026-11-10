import os
import subprocess
import sys
from .config import QnxConfig

def assemble_test_image(workspace_dir: str, binary_path: str, target_dir: str, config: QnxConfig) -> bool:
    os.makedirs(f"{target_dir}/local/snippets", exist_ok=True)
    
    # Write custom IFS entries with executable permissions and C++ shared libraries
    ifs_files_path = f"{target_dir}/local/snippets/ifs_files.custom"
    with open(ifs_files_path, "w", encoding="utf-8") as f:
        f.write(f"[perms=0755] test_runner = {binary_path}\n")
        f.write("[perms=0755] shutdown = sbin/shutdown\n")
        f.write("libstdc++.so.6 = lib/libstdc++.so.6\n")
        f.write("libm.so.3 = lib/libm.so.3\n")

    ifs_start_path = f"{target_dir}/local/snippets/ifs_start.custom"
    with open(ifs_start_path, "w", encoding="utf-8") as f:
        f.write('display_msg ">>> [QNX-FLOW] STARTING TEST SUITE <<<"\n')
        f.write("/proc/boot/test_runner\n")
        f.write('display_msg ">>> [QNX-FLOW] TEST SUITE COMPLETE <<<"\n')
        f.write("/proc/boot/shutdown -b -S system\n")

    # Run mkqnximage inside Docker
    docker_cmd = [
        "docker", "run", "--rm",
        "--platform", "linux/amd64",
        "-v", f"{workspace_dir}/{config.sdp_path}:/opt/qnx800",
        "-v", f"{workspace_dir}/qnx/dot-qnx:/root/.qnx",
        "-v", f"{workspace_dir}:/workspace",
        "-w", f"/workspace/{os.path.relpath(target_dir, workspace_dir)}",
        config.docker_image,
        "bash", "-c",
        "source /opt/qnx800/qnxsdp-env.sh >/dev/null && "
        "mkqnximage --type=qemu --clean --noprompt --ssh-ident=none >/dev/null"
    ]
    
    res = subprocess.run(docker_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        print("[qnx-flow] Image synthesis failed:", file=sys.stderr)
        print(res.stderr, file=sys.stderr)
        return False
    return True
