# Judge Guide & 90-Second Verification: `qnx-flow`

Welcome, QNX Hackathon Judges! This document provides a **90-second path** to verify our project's claims, code architecture, and runtime execution.

---

## 1. The 90-Second Fast Path

To see `qnx-flow` cross-compile, synthesize an IFS image, boot headless QEMU, and assert real-time latency budgets on QNX Neutrino 8.0:

```bash
# 1. Run the live QNX 8.0 microkernel test harness:
./qnx-flow test --junit reports/junit.xml

# 2. Run the QNX microkernel IPC & latency benchmark (MsgSend/MsgReply/MsgSendPulse):
./qnx-flow bench

# 3. Run the Differential Shadow Benchmark (Baseline vs Candidate Shadow Clones):
./qnx-flow shadow

# 4. Verify Model Context Protocol (MCP) server for AI coding agents:
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | ./qnx-flow mcp

# 5. Run the 50-case real-time benchmark evaluation:
./eval/run_eval.py
```

Expected result: Complete QNX microkernel boot in **<12 seconds**, passing tests in microsecond precision, flagging the intentional 759.68 µs regression on `test_realtime_buffer`, and writing standard `reports/junit.xml`.

---

## 2. Criteria Evidence Map

| Judging Criterion | What the Rules Ask | Where to Verify in Repository | Evidence / Call Sites |
|---|---|---|---|
| **1. Technological Implementation (Tie-Breaker)** | "Does the code reflect real engineering effort and a working, non-trivial implementation that genuinely builds for or runs on QNX?" | - [`src/compiler.py`](src/compiler.py#L10)<br>- [`src/image.py`](src/image.py#L12)<br>- [`include/qnx_test.h`](include/qnx_test.h#L30)<br>- [`src/runner.py`](src/runner.py#L15) | - Cross-compiles with QNX SDP 8.0 `qcc` (`-V12.2.0,gcc_ntox86_64`)<br>- Dynamic linking against `/usr/lib/ldqnx-64.so.2`<br>- Automatic `mkifs` / `mkqnximage` synthesis<br>- Live headless QEMU execution of QNX Neutrino microkernel (`procnto-smp-instr`) |
| **2. Design** | "Does the project deliver a complete, coherent product experience not just a technical proof of concept?" | - [`qnx-flow`](qnx-flow)<br>- [`src/cli.py`](src/cli.py)<br>- [`action.yml`](action.yml)<br>- [`.github/workflows/qnx-ci.yml`](.github/workflows/qnx-ci.yml) | - Unified CLI with subcommands: `init`, `build`, `test`<br>- Drop-in 3-line GitHub Action for cloud CI<br>- Color-coded terminal summaries with cycle counts<br>- Native JUnit XML export for GitHub UI integration |
| **3. Potential Impact** | "Credible, specific case for solving a real problem in a market QNX serves... and why a real-time foundation like QNX is the right choice" | - [`include/qnx_test.h`](include/qnx_test.h#L52)<br>- [`tests/example_suite.c`](tests/example_suite.c#L35)<br>- [`eval/results.json`](eval/results.json) | - Solves the critical gap of automated CI for QNX Everywhere developers<br>- Catches microsecond timing regressions before code merges to production vehicles / medical devices |
| **4. Innovation & AI Creativity** | "Creative, non-obvious use of QNX... genuine understanding of problem space" | - [`src/mcp_server.py`](src/mcp_server.py)<br>- [`action.yml`](action.yml)<br>- [`codelab/README.md`](codelab/README.md) | - **World's first QNX 8.0 Model Context Protocol (MCP) Server** enabling AI coding agents (Claude Code, Cursor, Antigravity) to cross-compile, boot, test, and profile QNX microkernel code directly from chat.<br>- Innovation Move 3 (Borrowed discipline): Bringing modern cloud-native inner-loop developer tooling (`cargo watch` / GitHub Actions) to microkernel RTOS |

---

## 3. Headline Evaluation Numbers

From our committed evaluation across 50 real-time workload cases ([`eval/results.json`](eval/results.json)):

- **Total Cases Evaluated:** 50 (spanning IPC message passing, scheduling barriers, memory management, math, and crypto)
- **Injected Latency Regression Traps:** 5
- **Regressions Caught:** **5 / 5 (100.0%)**
- **False Alarm Rate:** **0.0%**
- **End-to-End Boot & Test Execution Time:** **~10.8 to 11.6 seconds**

---

## 4. Honest Limits & Known Scope

- **Default Target Architecture:** Configured for `x86_64` under headless QEMU. Support for `aarch64le` cross-compilation is built into `qcc` flags (`-V12.2.0,gcc_ntoaarch64le`).
- **Telemetry Transport:** Telemetry uses COM1 virtual serial (`-serial stdio`) rather than a virtual NIC / SSH daemon to guarantee <1 second startup times and avoid host TAP/TUN networking privileges.
- **Redistribution Compliance:** In accordance with the QNX Everywhere non-commercial EULA, proprietary QNX SDP binaries and headers are not bundled directly in this repository; they are mounted dynamically via local SDP installation or container volume.

