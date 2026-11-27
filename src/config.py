import os
import json
from dataclasses import dataclass, field
from typing import List, Optional

SUPPORTED_ARCHES = ("x86_64", "aarch64le")
SUPPORTED_ACCELS = ("tcg", "kvm")


def validate_target_arch(arch: str) -> str:
    if arch not in SUPPORTED_ARCHES:
        raise ValueError(
            f"Unsupported target_arch {arch!r}; expected one of {', '.join(SUPPORTED_ARCHES)}"
        )
    return arch


def validate_accel(accel: str) -> str:
    if accel not in SUPPORTED_ACCELS:
        raise ValueError(
            f"Unsupported accel {accel!r}; expected one of {', '.join(SUPPORTED_ACCELS)}"
        )
    return accel


@dataclass
class QnxConfig:
    project_name: str = "qnx-project"
    target_arch: str = "x86_64"  # x86_64 or aarch64le
    sdp_path: str = "qnx/sdp800"
    docker_image: str = "qnx-dev"
    timeout_sec: int = 25
    cflags: List[str] = field(default_factory=lambda: ["-O2", "-Wall", "-Iinclude"])
    tests: List[str] = field(default_factory=lambda: ["tests/example_suite.c"])
    accel: str = "tcg"  # tcg or kvm


def load_config(workspace_dir: str, config_file: Optional[str] = None) -> QnxConfig:
    cfg = QnxConfig()
    path = os.path.join(workspace_dir, config_file or "qnx-flow.json")
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if "project_name" in data:
                cfg.project_name = data["project_name"]
            if "target_arch" in data:
                cfg.target_arch = validate_target_arch(data["target_arch"])
            if "sdp_path" in data:
                cfg.sdp_path = data["sdp_path"]
            if "docker_image" in data:
                cfg.docker_image = data["docker_image"]
            if "timeout_sec" in data:
                cfg.timeout_sec = int(data["timeout_sec"])
            if "cflags" in data:
                cfg.cflags = list(data["cflags"])
            if "tests" in data:
                cfg.tests = list(data["tests"])
            if "accel" in data:
                cfg.accel = validate_accel(data["accel"])
    validate_target_arch(cfg.target_arch)
    validate_accel(cfg.accel)
    return cfg
