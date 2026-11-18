# qnx-flow ⚡

> **Unified Inner-Loop Developer CLI & Automated Headless CI/CD Runner for QNX Neutrino RTOS 8.0**

[![QNX SDP 8.0](https://img.shields.io/badge/QNX_SDP-8.0-blue.svg)](https://qnx.software)
[![Microkernel](https://img.shields.io/badge/Architecture-Neutrino_Microkernel-green.svg)](https://blackberry.qnx.com)
[![GitHub Action](https://img.shields.io/badge/CI%2FCD-GitHub_Actions-2088FF.svg)](https://github.com/features/actions)
[![License](https://img.shields.io/badge/License-Apache_2.0-orange.svg)](LICENSE)

---

## The Problem

In safety-critical embedded systems (automotive SDVs, surgical robotics, industrial automation), hard real-time guarantees are essential. However, the developer experience for real-time operating systems has lagged behind modern cloud-native standards:

1. **Hardware Bottlenecks:** Testing traditionally requires physical bench hardware or heavy manual GUI tools (Eclipse Momentics), preventing automated Continuous Integration.
2. **Host Incompatibility:** Modern engineering teams develop on macOS (Apple Silicon) or Linux cloud runners where QNX SDP 8.0 host tools do not run natively without complex container setups.
3. **No Automated Timing Gates:** Pull requests are merged without automated verification of microsecond execution budgets, leading to silent real-time regressions discovered late in vehicle/device integration.

---

## The Solution: `qnx-flow`

**`qnx-flow`** bridges modern DevSecOps with the microkernel architecture of **QNX 8.0 (QNX Everywhere)**. It provides a unified CLI and a drop-in GitHub Action that:

1. **Cross-compiles** C/C++ projects targeting QNX 8.0 (`qcc` for `x86_64` and `aarch64le`).
2. **Synthesizes** an in-memory QNX Image File System (**IFS**) embedding the microkernel (`procnto-smp-instr`), startup routines, and test binaries.
3. **Boots** headless QEMU in under 12 seconds with zero interactive prompts.
4. **Asserts** cycle-accurate real-time deadlines using QNX `ClockCycles()` and `SYSPAGE_ENTRY(qtime)`.
5. **Exports** standard JUnit XML test reports for automated pull request status checks.

---

## Architecture Overview

```text
┌────────────────────────────────────────────────────────────────────────┐
│                        Developer / CI Environment                      │
│                                                                        │
│   $ qnx-flow test --junit reports/junit.xml                            │
└───────────────────┬────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│   Step 1: Containerized QNX SDP 8.0 Cross-Compilation                  │
│   - Invokes qcc -V12.2.0,gcc_ntox86_64                                 │
│   - Links against QNX libc runtime (/usr/lib/ldqnx-64.so.2)            │
└───────────────────┬────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│   Step 2: Automated IFS Synthesis (mkifs / mkqnximage)                 │
│   - Injects test executable into volatile in-memory IFS                │
│   - Hooks /proc/boot/startup.sh with headless shutdown triggers        │
└───────────────────┬────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│   Step 3: Headless QEMU Microkernel Boot & Execution                   │
│   - Boots QNX Neutrino 8.0 microkernel in RAM                          │
│   - Executes test harness over virtual serial COM1                     │
│   - Evaluates microsecond execution budgets via ClockCycles()          │
│   - Shuts down VM and streams structured JUnit / TAP reports           │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### 1. Prerequisites
- Docker (Docker Desktop on macOS/Windows, or Docker Engine on Linux).
- QNX SDP 8.0 installation (obtainable via [QNX Everywhere](https://qnx.software)).

### 2. Initializing a Repository
```bash
./qnx-flow init
```
This generates `qnx-flow.json` and a starter test suite under `tests/`.

### 3. Running Real-Time Tests
```bash
./qnx-flow test --junit reports/junit.xml
```

### 4. Running QNX Microkernel IPC Benchmarks
Measure synchronous message-passing (`MsgSend` -> `MsgReceive` -> `MsgReply`) and non-blocking pulse dispatch latency in hardware cycles:
```bash
./qnx-flow bench
```

### 5. Differential Shadow Benchmarks (`qnx-flow shadow`)
Eliminate host system noise by running two shadow clones (Baseline vs Candidate) simultaneously and computing the differential latency delta:
```bash
./qnx-flow shadow --baseline tests/example_suite.c --candidate tests/test_shadow_hardware.c
```

### 6. Virtual Hardware Shadow Clones (`/dev/shadow/*`)
Test automotive CAN bus (`0x120` Vehicle Speed, `0x130` Steering, `0x140` Brake) and robotics 6-axis IMU sensor fusion pipelines inside QEMU with zero physical hardware via [`include/qnx_shadow_hw.h`](include/qnx_shadow_hw.h):
```bash
./qnx-flow test --suite tests/test_shadow_hardware.c
```

### 7. Interactive Watch Mode (Inner-Loop)
Watch local C source and header files and automatically re-run tests in headless QEMU on every save (`Cmd+S` / `Ctrl+S`):
```bash
./qnx-flow watch
```

### 8. Model Context Protocol (MCP) Server for AI Coding Agents
`qnx-flow` includes a native **Model Context Protocol (MCP)** server over stdio, allowing AI coding assistants (Claude Code, Cursor, Antigravity, VS Code) to cross-compile, boot, test, and profile QNX microkernel code directly from chat:

```bash
./qnx-flow mcp
```

**Add to your MCP Configuration (`claude_desktop_config.json` or Cursor/Antigravity):**
```json
{
  "mcpServers": {
    "qnx-flow": {
      "command": "/path/to/qnx-flow",
      "args": ["mcp"]
    }
  }
}
```

**Exposed MCP Tools:**
* `qnx_build`: Cross-compile C/C++ source code with SDP 8.0 `qcc`.
* `qnx_run_tests`: Synthesize micro-IFS, boot headless QEMU, run assertions, and trap kernel faults.
* `qnx_benchmark_latency`: Measure microkernel `MsgSend` / `MsgReceive` latency in microseconds.
* `qnx_shadow_test`: Run automotive CAN (`0x120`/`0x130`/`0x140`) & IMU shadow tests in virtual memory.
* `qnx_system_info`: Inspect QNX SDP 8.0 toolchain and environment configuration.

**Terminal Output:**
```text
====================================================================
                  QNX 8.0 TEST & BENCHMARK REPORT                   
====================================================================
 TEST NAME                        | STATUS   | CYCLES     | LATENCY 
--------------------------------------------------------------------
 test_pid_lookup                  | PASS     | 92,042     | 92.56 µs
 test_realtime_buffer             | FAIL     | 755,459    | 759.68 µs
   └── Error: Latency budget exceeded
 test_fast_compute                | PASS     | 129,959    | 130.69 µs
--------------------------------------------------------------------
 OVERALL: 1 FAILED / 3 TOTAL
====================================================================
```

---

## GitHub Actions Integration

Automate your QNX 8.0 testing in CI by adding this workflow to `.github/workflows/qnx-ci.yml`:

```yaml
name: QNX 8.0 CI Verification

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  qnx-verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Run QNX Flow Test Harness
        uses: prateeksrivastava/qnx-flow@v1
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

## Verification & Proof Metric

We conducted a Proof Mode evaluation across **50 real-time workload test cases** (spanning IPC message passing, memory allocation, scheduling barriers, and math kernels) with **5 deliberate latency regression traps**:

| Metric | Result |
|---|---|
| **Total Test Cases** | 50 |
| **Injected Regression Traps** | 5 |
| **Regressions Caught** | **5 / 5 (100.0%)** |
| **False Alarm Rate** | **0.0%** |
| **Execution Time (Local QEMU Boot + Test)** | **<12 seconds** |

The evaluation data and runner script are available under [`eval/`](eval/).

---

## Tutorial & Codelab

For a complete walkthrough on integrating QNX 8.0 into automated CI/CD pipelines, see the [QNX Flow Codelab](codelab/README.md).

---

## AI Disclosure

In accordance with Hackathon Rule § Requirements (field 29221): This project leveraged generative AI assistance (Antigravity / Claude Code) for tooling orchestration, documentation drafting, and test harness scaffolding. All ideas, architectural design, and implementation choices were directed and verified by the author.

---

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.  
*Note: QNX SDP 8.0, Neutrino RTOS, and related QNX binaries are proprietary technologies of BlackBerry Limited and are governed by the QNX Everywhere Non-Commercial License.*

