# qnx-flow

> **Unified Inner-Loop Developer CLI & Headless QEMU Runner for QNX Neutrino RTOS 8.0**

[![QNX SDP 8.0](https://img.shields.io/badge/QNX_SDP-8.0-blue.svg)](https://qnx.software)
[![Microkernel](https://img.shields.io/badge/Architecture-Neutrino_Microkernel-green.svg)](https://blackberry.qnx.com)
[![GitHub Action](https://img.shields.io/badge/CI%2FCD-GitHub_Actions-2088FF.svg)](https://github.com/features/actions)
[![License](https://img.shields.io/badge/License-Apache_2.0-orange.svg)](LICENSE)

---

## The Problem

1. **Hardware Bottlenecks:** Embedded testing often depends on physical bench hardware or manual GUI tools, slowing down automated CI checks.
2. **Host Environment Friction:** Teams working on macOS (Apple Silicon) or Linux hosts need a repeatable headless flow to invoke QNX SDP 8.0 cross-compilers and boot test images.
3. **Lack of Automated Timing Checks:** Without cycle-level checks wired into CI, timing regressions in critical routines can slip into main branches unnoticed.

---

## What `qnx-flow` Does

**`qnx-flow`** wraps the QNX SDP 8.0 toolchain into a single CLI and GitHub Action definition:

1. **Cross-compiles** C/C++ test suites targeting QNX 8.0 (`qcc`: `x86_64` verified end to end; `aarch64le` compiler flags exist but are untested).
2. **Synthesizes** a QNX Image File System (**IFS**) using `mkqnximage` with `/proc/boot/ifs_start.custom` hooks that launch the test binary and call `/proc/boot/shutdown -f -S reboot` (paired with QEMU `-no-reboot`).
3. **Boots** headless QEMU (`qemu-system-x86_64`) without interactive prompts and captures virtual serial (`COM1`) output.
4. **Measures** cycle counts and QEMU (emulated) microsecond durations inside the guest using QNX `ClockCycles()` and `SYSPAGE_ENTRY(qtime)->cycles_per_sec` via [`include/qnx_test.h`](include/qnx_test.h).
5. **Exports** terminal summaries, JUnit XML (`--junit`), GitHub Step Summary Markdown (`--markdown` or `$GITHUB_STEP_SUMMARY`), and HTML reports (`--html`).

---

## Architecture Overview

```text
┌────────────────────────────────────────────────────────────────────────┐
│                        Developer / Self-Hosted CI                      │
│                                                                        │
│   $ ./qnx-flow test --junit reports/junit.xml                          │
└───────────────────┬────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│   Step 1: QNX SDP 8.0 Cross-Compilation (src/compiler.py)              │
│   - Invokes qcc -V12.2.0,gcc_ntox86_64 (aarch64le flags untested)      │
└───────────────────┬────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│   Step 2: IFS Image Synthesis (src/image.py)                           │
│   - Writes ifs_files.custom and ifs_start.custom snippets              │
│   - Runs mkqnximage --type=qemu --clean --noprompt --ssh-ident=none    │
└───────────────────┬────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│   Step 3: Headless QEMU Boot & Serial Parse (src/runner.py)            │
│   - Boots QNX Neutrino 8.0 in qemu-system-x86_64 with -serial stdio    │
│   - Executes /proc/boot/test_runner and shuts down cleanly             │
│   - Parses [QNX-FLOW-REPORT-START]...[QNX-FLOW-REPORT-END] markers     │
│   - Writes JUnit XML, Markdown, and HTML reports (src/reporter.py)     │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### 1. Prerequisites
- Docker (Docker Desktop on macOS/Windows, or Docker Engine on Linux) with the local `qnx-dev` image built from [`qnx/Dockerfile`](qnx/Dockerfile).
- A licensed local QNX SDP 8.0 installation (e.g., via [QNX Everywhere](https://qnx.software)) placed at `sdp_path` (default `qnx/sdp800`) with credentials at `qnx/dot-qnx`.

### 2. Initializing a Repository
```bash
./qnx-flow init
```
This generates `qnx-flow.json`, `.vscode/tasks.json`, and ensures `tests/` and `include/` exist.

### 3. Running Tests in Headless QEMU
```bash
./qnx-flow test --junit reports/junit.xml
```

### 4. Running QNX Microkernel IPC Benchmarks
Measure `MsgSend` -> `MsgReceive` -> `MsgReply` and `MsgSendPulse` latencies inside QEMU (emulated) using [`tests/ipc_benchmark.c`](tests/ipc_benchmark.c):
```bash
./qnx-flow bench
```

### 5. Same-Boot Interleaved A/B Comparison (`qnx-flow ab`)
Compare a baseline function and a candidate function in **one QNX boot** using the in-guest agent ([`include/qnx_flow_agent.h`](include/qnx_flow_agent.h)):
1. **Measurement thread:** Created with `PTHREAD_EXPLICIT_SCHED`, `SCHED_FIFO` priority `60`, and pinned to CPU 0 via `ThreadCtl(_NTO_TCTL_RUNMASK, (void *)0x1)`. Runs one discarded warm-up pair, then interleaved AB / BA pairs timed with `ClockCycles()` (no printing inside the measurement loop). Actual policy and priority are read back via `pthread_getschedparam()`.
2. **Message passing:** After each case, the measurement thread sends the case index over `ChannelCreate` / `ConnectAttach` / `MsgSend` to a lower-priority reporter thread (`priority 10`), separating measurement from serial printing.
3. **Resource manager:** A dispatch thread attaches `/dev/qnxflow` (`resmgr_attach` with `_RESMGR_FLAG_SELF` plus `iofunc`) exposing live status text; `qnx_flow_run` opens and reads `/dev/qnxflow` after the run and reports `resmgr_read_ok=1`.
4. **Host-side decision rule:** The host parses raw cycle samples (`[QNX-FLOW-AB-SAMPLES]`) and agent proof lines (`[QNX-FLOW-AGENT]`), then runs a two-sided Mann-Whitney U test (`threshold = 0.10`, `alpha = 0.01`, `min_n = 10`) in [`src/abstats.py`](src/abstats.py) / [`src/abharness.py`](src/abharness.py):
```bash
./qnx-flow ab --suite tests/live_ab_smoke.c --json reports/ab.json
```

### 6. Watch Mode (Inner-Loop)
Poll local `.c`, `.cpp`, `.h`, `.json`, and `.py` files under `tests/`, `include/`, and `src/` every second and re-run the test pipeline on change:
```bash
./qnx-flow watch
```

### 7. Model Context Protocol (MCP) Server for AI Coding Agents
`qnx-flow` includes an MCP server over stdio (`./qnx-flow mcp`):

```bash
./qnx-flow mcp
```

Print the client configuration snippet with:
```bash
./qnx-flow mcp --config
```

**Exposed MCP Tools (`src/mcp_server.py`):**
* `qnx_build`: Cross-compile C/C++ source code with SDP 8.0 `qcc`.
* `qnx_run_tests`: Synthesize IFS, boot headless QEMU, and parse serial test reports.
* `qnx_benchmark_latency`: Run the `MsgSend` / `MsgReceive` / `MsgSendPulse` benchmark suite.
* `qnx_ab_compare`: Run a same-boot interleaved A/B suite (`tests/live_ab_smoke.c`) and return statistical verdicts and agent checks.
* `qnx_system_info`: Return local `qnx-flow.json` configuration and supported architectures.

**Report Format:**
```text
====================================================================
                  QNX 8.0 TEST & BENCHMARK REPORT
====================================================================
 TEST NAME                        | STATUS   | CYCLES     | LATENCY
--------------------------------------------------------------------
 <test_name>                      | PASS     | <cycles>   | <us> µs
--------------------------------------------------------------------
 OVERALL: ALL <N> TESTS PASSED
====================================================================
```

---

## GitHub Actions Integration

Running `qnx-flow` in GitHub Actions requires a **self-hosted runner with QNX SDP 8.0 installed and licensed** (the same way [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files) handles SDP tooling), because GitHub's hosted `ubuntu-latest` runners do not have QNX SDP 8.0 or a QNX licence.

Example workflow using the local repository action (`./` from [`action.yml`](action.yml)) on a self-hosted runner:

```yaml
name: QNX 8.0 CI Verification

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  qnx-verify:
    runs-on: self-hosted
    steps:
      - uses: actions/checkout@v4

      - name: Run QNX Flow Test Harness
        uses: ./
        with:
          config: 'qnx-flow.json'
          junit-report: 'reports/junit.xml'

      - name: Upload Test Report
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: qnx-junit-report
          path: reports/junit.xml
```

---

## Evaluation

A pre-registered 22-case evaluation ([`eval/PREREGISTRATION.md`](eval/PREREGISTRATION.md), [`eval/labels.jsonl`](eval/labels.jsonl)) was executed once on QNX Neutrino 8.0 under **QEMU TCG (emulated)** (`Apple M4 Max`, `QEMU emulator version 6.2.0`, SDP `8.0.0.00141T202311271501L`):

- **Artifacts:** [`eval/seeded_cases.c`](eval/seeded_cases.c), raw serial log [`eval/logs/2026-11-27-qemu-tcg.log`](eval/logs/2026-11-27-qemu-tcg.log), scored output [`eval/results.json`](eval/results.json).
- **Results (from `eval/results.json`):** `tp=10`, `tn=11`, `fp=0`, `fn=1`, `missing=0` (`catch_rate_pct=90.9%`, `false_alarm_rate_pct=0.0%`), `agent_failures=[]`.
- **Detected regressions (`10 / 11`):** CPU scaling (`reg_cpu_25pct`, `reg_cpu_50pct`, `reg_cpu_2x`), allocation (`reg_malloc_in_loop`), kernel yield (`reg_kernel_call_per_item`), IPC (`reg_msgsend_roundtrip`), 16 KiB copy (`reg_memcpy_extra`), `snprintf` formatting (`reg_log_formatting`), and both priority-inversion cases (`reg_prio_inversion_sem`, `reg_prio_inversion_noinherit`).
- **Expected miss (`1 / 11`):** `reg_tail_spike` (every 10th call 3x slower) was scored `PAR` (`median_ratio=0.992`), matching the pre-registered prediction for a median-based test.
- **Controls (`11 / 11`):** All `ctl_*` (including `ctl_below_threshold_5pct` and `ctl_prio_inheritance_both`) scored `PAR`, and both `faster_*` cases scored `FASTER`.

---

## Related Work

- [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files): Docker SDP environment and GitHub Actions workflows for cross-compiling QNX ports. **Difference:** `qnx-flow` runs compiled test suites **on the QNX kernel** (via `mkqnximage` + headless QEMU) and gates builds on timing regressions and crash detection.

---

## Tutorial & Codelab

For a walkthrough on setting up `qnx-flow` locally and in a self-hosted CI workflow, see the [QNX Flow Codelab](codelab/README.md).

---

## AI Disclosure

In accordance with Hackathon Rule § Requirements (field 29221): This project used generative AI assistance (Antigravity / Claude Code) for tooling orchestration, documentation drafting, and test harness scaffolding. All architectural design, verification, and implementation decisions were directed and reviewed by the author.

---

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.
*Note: QNX SDP 8.0, Neutrino RTOS, and related QNX binaries are proprietary technologies of BlackBerry Limited and are governed by the QNX Everywhere Non-Commercial License.*
