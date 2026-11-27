# Spike: QNX 8.0 `aarch64le` on macOS Apple Silicon (`-accel hvf`)

**Date:** 2026-11-27
**Goal:** Determine whether QNX 8.0 `aarch64le` boots under `qemu-system-aarch64 -M virt -accel hvf` on Apple Silicon macOS.
**Outcome:** **FAILED at Step 1 (image build) and BLOCKED at Step 2 (host QEMU missing).** Boot under `-accel hvf` was not reached.

---

## Host & Container Environment

Observed via commands on the host:

```text
$ uname -a
Darwin Prateeks-Mac-Studio.local 27.2.0 Darwin Kernel Version 27.2.0: Wed Oct 14 23:44:56 PDT 2026; root:xnu-13432.41.4~25/RELEASE_ARM64_T6041 arm64

$ which qemu-system-aarch64; qemu-system-aarch64 --version
qemu-system-aarch64 not found
zsh:1: command not found: qemu-system-aarch64

$ docker images qnx-dev
IMAGE            ID             DISK USAGE   CONTENT SIZE   EXTRA
qnx-dev:latest   46522244dd65        301MB         73.2MB
```

QEMU version on macOS host: **not installed** (`brew list` has no `qemu` formula).

---

## Step 1: Attempt to Build `aarch64le` Image in Docker

### Exact Command

```bash
mkdir -p build/spike_hvf_aarch64 && docker run --rm --platform linux/amd64 \
  -v "$(pwd)/qnx/sdp800:/opt/qnx800" \
  -v "$(pwd)/qnx/dot-qnx:/root/.qnx" \
  -v "$(pwd):/workspace" \
  -w /workspace/build/spike_hvf_aarch64 \
  qnx-dev bash -c 'source /opt/qnx800/qnxsdp-env.sh >/dev/null && mkqnximage --type=qemu --arch=aarch64le --clean --noprompt --ssh-ident=none'
```

### Failure Output (exit code 1)

```text
Options changed
Could not determine IP address of build machine. Will not be able to automatically detect IP address.
Generating output/build/mount_fs.sh
Generating output/build/expandfs.sh
Generating output/build/post_startup.sh
Generating output/build/start_net.sh
Generating output/build/startup.sh
Generating output/build/passwd
Generating output/build/group
Generating output/build/shadow
Generating output/build/ifs.build
Generating output/build/system.build
Generating output/build/data.build
Generating output/build/qemu_options
Building disk
Generating system partition . . .
Generating data partition . . .
Generating ifs . . .
output/build/ifs.build:23 Host file 'startup-qemu-virt' not available
Failed to create ifs boot image
Target type: qemu
Architecture: aarch64le
Security: no
Repositories:
    
    /opt/qnx800/target/qnx

Options with non-default values:


For full list of options, run "mkqnximage --options"
Failed
```

---

## Step 2: Host QEMU Execution

Not run: Step 1 produced no `ifs.bin`, and `qemu-system-aarch64` is not installed on the macOS host.

---

## Diagnosis

1. **Missing `startup-qemu-virt` in `qnx/sdp800`:**
   - `qnx/sdp800/host/common/mkqnximage/qemu/snippets/definitions.type_qemu` sets `#define __STARTUP__ startup-qemu-virt` for `OPT_ARCH_aarch64le`.
   - The generated `build/spike_hvf_aarch64/output/build/ifs.build` searches `/opt/qnx800/target/qnx/aarch64le:/opt/qnx800/target/qnx/aarch64le/boot/sys:/opt/qnx800/target/qnx:.` for `startup-qemu-virt`.
   - `qnx/sdp800/target/qnx/aarch64le/boot/sys/` contains `procnto-smp-instr`, `*.boot`, `kdumper`, and `libmod_*.a`, with no `startup-qemu-virt` binary.
   - The installed `com.qnx.qnx800.target.base.startup` package (`0.1.0.00165T202605250712L`) only ships `target/qnx/x86_64/boot/sys/startup-apic` and `target/qnx/x86_64/boot/sys/startup-x86`.
   - Package metadata cached at `qnx/dot-qnx/swupdate/cache/metadata/.packages/metadata/com.qnx.qnx800.target.qemuvirt/0.2.1.00087T202507241124L/ResourceDescriptor.afd` identifies `startup_qemu_virt` as belonging to package `com.qnx.qnx800.target.qemuvirt` (*"QNX® SDP 8.0 QEMU Virtualization Drivers (Startup)"*), which is neither installed in `qnx/sdp800` nor cached in `qnx/dot-qnx/swupdate/cache/binary/`. Installing it requires MyQNX credentials via `./qnx/qsc`.
2. **Missing host `qemu-system-aarch64`:**
   - Homebrew `qemu` is not installed on the macOS host.

## To Unblock & Re-test

1. Install `com.qnx.qnx800.target.qemuvirt` into `qnx/sdp800` via QNX Software Center (`./qnx/qsc` with MyQNX credentials).
2. Install Homebrew QEMU on the macOS host (`brew install qemu`).
3. Re-run Step 1 to generate `output/ifs.bin` and `output/disk-qemu.vmdk`, then time booting with `qemu-system-aarch64 -M virt -accel hvf ...` to shell prompt and `uname -a`.
