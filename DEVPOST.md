# Devpost Submission Package: `qnx-flow`

Copy and paste these exact fields into the Devpost submission form at [qnx.devpost.com](https://qnx.devpost.com).

---

### Project Title
`qnx-flow`

### Tagline
One-command local testing and headless QEMU CI runner for QNX Neutrino 8.0.

### Selected Category
**Developer Tooling & Host Tools**

### Bonus Category
**Best Codelab / Tutorial**
*Codelab URL:* `https://github.com/<your-username>/qnx-flow/blob/main/codelab/README.md`

---

### Text Description

#### Inspiration & The Real-Time Problem
Embedded teams building for real-time operating systems often rely on physical bench hardware or manual GUI tools, making fast inner-loop testing and automated Continuous Integration difficult. When a timing regression slips into a control loop or IPC path, catching it late during hardware integration is costly.

#### What It Does
**`qnx-flow`** packages the QNX SDP 8.0 cross-compilation and QEMU boot pipeline into a single Python CLI and self-hosted GitHub Action workflow:
1. **Cross-compiles** C/C++ project tests using QNX SDP 8.0 `qcc` (`x86_64` verified end to end; `aarch64le` verified under QEMU TCG (emulated), smoke suite).
2. **Synthesizes a bootable QNX IFS image** (`mkqnximage`) embedding the microkernel, custom startup hooks (`ifs_start.custom`), and the compiled test binary.
3. **Boots headless QEMU** (`qemu-system-x86_64` for `x86_64`; `qemu-system-aarch64 -machine virt -cpu cortex-a57` under TCG for `aarch64le`) without interactive prompts and captures virtual serial (`COM1`) output. HVF on Apple Silicon does not boot `aarch64le` (GIC issue), and KVM (`--accel kvm`) is `x86_64`-only in this tool.
4. **Checks microsecond timing budgets** in QEMU (emulated) execution using QNX `ClockCycles()` and `SYSPAGE_ENTRY(qtime)->cycles_per_sec`, failing the command when tests fail, crash, or omit a complete report.
5. **Exports standard JUnit XML, GitHub Step Summary Markdown, and HTML reports**, integrating into self-hosted CI runners.

#### How It Uses QNX 8.0
`qnx-flow` integrates directly with QNX SDP 8.0 tooling and kernel APIs:
- **`qcc` & Toolchain:** Invokes GCC 12.2.0 `qcc` (`x86_64` verified end to end; `aarch64le` verified under QEMU TCG (emulated), smoke suite).
- **`mkqnximage`:** Builds bootable QEMU IFS images with custom `ifs_files.custom` and `ifs_start.custom` snippets, shutting down via `/proc/boot/shutdown -f -S reboot`.
- **QNX Neutrino Microkernel:** Boots QNX Neutrino 8.0 in headless QEMU with serial telemetry capture and tests synchronous `MsgSend` / `MsgReceive` / `MsgReply` and `MsgSendPulse` IPC (`tests/ipc_benchmark.c`).
- **Microkernel Timing APIs:** [`include/qnx_test.h`](include/qnx_test.h) reads `SYSPAGE_ENTRY(qtime)->cycles_per_sec` and `ClockCycles()` to measure elapsed cycles and QEMU (emulated) microseconds.

#### Evaluation
An honest, pre-registered evaluation is being built; results will be published from `eval/` with the raw QNX serial logs.

#### Related Work
- [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files): Docker SDP environment and GitHub Actions for building QNX ports. **Difference:** `qnx-flow` runs tests **on the QNX kernel** and gates on timing regressions.

#### How We Built It
`qnx-flow` is implemented with the Python 3 standard library only (zero third-party dependencies) alongside a lightweight C header (`include/qnx_test.h`). It invokes QNX SDP 8.0 either natively when `qcc` is on `PATH` or inside a local Docker container (`qnx-dev`), and exposes an MCP stdio server (`./qnx-flow mcp`) for AI coding assistants.

#### What's Next
Adding a same-boot interleaved A/B harness for timing comparisons under QEMU noise, real seeded regression cases in `eval/`, and hardware-in-the-loop targets.

---

### Built With
`qcc`, `mkqnximage`, `qnx-everywhere`, `qnx-sdp-8.0`, `neutrino-rtos`, `qemu`, `github-actions`, `model-context-protocol`, `mcp`, `c`, `python`

---

### Build & Run Instructions (Field: Build and run instructions)
```text
Target: QNX 8.0 (QNX Everywhere) running under headless QEMU x86_64
Toolchain: QNX SDP 8.0 (qcc GCC 12.2.0)

Quick Start:
1. Clone the repository:
   git clone https://github.com/<your-username>/qnx-flow.git && cd qnx-flow

2. Provide a licensed local QNX SDP 8.0 installation at qnx/sdp800 (and qnx/dot-qnx),
   and build the Docker image from qnx/Dockerfile (or source qnxsdp-env.sh natively on Linux).

3. Run the automated test suite in one command:
   ./qnx-flow test --junit reports/junit.xml

4. Run the host-side unit tests:
   python3 -m unittest discover -s tests/host

5. In GitHub Actions, run on a self-hosted runner that has QNX SDP 8.0 installed
   and licensed (the same way qnx-ports/build-files does it), using the local action:
   - uses: ./
     with:
       config: 'qnx-flow.json'
       junit-report: 'reports/junit.xml'
```

---

### Evidence of QNX Use (Field 29222)
```text
The project integrates directly with QNX SDP 8.0 and Neutrino RTOS:
1. Target Cross-Compilation: src/compiler.py invokes QNX SDP 8.0 qcc (x86_64 verified end to end; aarch64le verified under QEMU TCG (emulated), smoke suite).
2. IFS Generation: src/image.py configures mkqnximage with custom ifs_files.custom and ifs_start.custom snippets.
3. Microkernel Timing & IPC: include/qnx_test.h queries SYSPAGE_ENTRY(qtime)->cycles_per_sec and ClockCycles(), and tests/ipc_benchmark.c exercises ChannelCreate, ConnectAttach, MsgSend, MsgReceive, MsgReply, and MsgSendPulse.
4. Live Runtime Execution: ./qnx-flow test boots QNX Neutrino 8.0 in headless QEMU, runs /proc/boot/test_runner over serial stdio, and calls /proc/boot/shutdown -f -S reboot.
```

---

### New vs Existing Project (Fields 29217 / 29218)
- **Is this a new project?** Yes. Newly created during the hackathon submission period (November 2, 2026 – December 15, 2026).

---

### AI Tools Disclosure (Field 29221)
```text
Antigravity / Claude Code was used for tooling orchestration, test harness scaffolding, and documentation drafting. All system architecture, real-time testing design, and verification were directed and validated by the author.
```
