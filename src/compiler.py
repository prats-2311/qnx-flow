import os
import subprocess
import sys
from typing import List
from .config import QnxConfig

def compile_test(workspace_dir: str, source_file: str, output_binary: str, config: QnxConfig) -> bool:
    is_cpp = source_file.endswith((".cpp", ".cc", ".cxx"))
    
    if is_cpp:
        arch_flag = "12.2.0,gcc_ntox86_64_cxx" if config.target_arch == "x86_64" else "12.2.0,gcc_ntoaarch64le_cxx"
    else:
        arch_flag = "12.2.0,gcc_ntox86_64" if config.target_arch == "x86_64" else "12.2.0,gcc_ntoaarch64le"
        
    cflags_str = " ".join(config.cflags)
    
    # Run qcc inside Docker
    docker_cmd = [
        "docker", "run", "--rm",
        "--platform", "linux/amd64",
        "-v", f"{workspace_dir}/{config.sdp_path}:/opt/qnx800",
        "-v", f"{workspace_dir}/qnx/dot-qnx:/root/.qnx",
        "-v", f"{workspace_dir}:/workspace",
        "-w", "/workspace",
        config.docker_image,
        "bash", "-c",
        f"source /opt/qnx800/qnxsdp-env.sh >/dev/null && "
        f"qcc -V{arch_flag} {cflags_str} {source_file} -o {output_binary}"
    ]
    
    res = subprocess.run(docker_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        print(f"\n[qnx-flow] Cross-compilation failed for {source_file}:", file=sys.stderr)
        print(res.stderr, file=sys.stderr)
        return False
    return True
