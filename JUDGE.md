# Judge Guide & Verification: `qnx-flow`

Welcome, QNX Hackathon Judges. This document points directly to the files and commands needed to inspect and run `qnx-flow`.

---

## 1. Verification Commands

Assuming Docker (`qnx-dev` built from [`qnx/Dockerfile`](qnx/Dockerfile)) and a licensed local QNX SDP 8.0 tree at `qnx/sdp800` (with credentials in `qnx/dot-qnx`), or a host with QNX SDP sourced on `PATH`:

```bash
# 1. Cross-compile, build IFS, boot QNX 8.0 in headless QEMU, and export JUnit XML:
./qnx-flow test --junit reports/junit.xml

# 2. Run the QNX microkernel IPC benchmark (MsgSend/MsgReply/MsgSendPulse):
./qnx-flow bench

# 3. Run the same-boot interleaved A/B smoke suite (1 PAR, 1 REGRESSION):
./qnx-flow ab --suite tests/live_ab_smoke.c

# 4. Inspect Model Context Protocol (MCP) tool definitions over stdio:
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | ./qnx-flow mcp

# 5. Run host-side Python unit tests:
python3 -m unittest discover -s tests/host
```

`./qnx-flow test` compiles `tests/example_suite.c`, runs `mkqnximage`, boots `qemu-system-x86_64`, captures `[QNX-FLOW-REPORT-START]` ... `[QNX-FLOW-REPORT-END]` serial markers with `ClockCycles()` / QEMU (emulated) microsecond measurements, shuts down the guest cleanly, and writes `reports/junit.xml`.

---

## 2. Same-Boot A/B Agent Architecture

[`include/qnx_flow_agent.h`](include/qnx_flow_agent.h) replaces sequential `shadow` comparisons by running baseline (A) and candidate (B) inside one QNX boot using native Neutrino primitives:

1. **Measurement thread:** `PTHREAD_EXPLICIT_SCHED`, `SCHED_FIFO` priority `60`, pinned to CPU 0 via `ThreadCtl(_NTO_TCTL_RUNMASK, (void *)0x1)`. Runs one discarded warm-up pair and interleaved AB / BA pairs timed with `ClockCycles()`, with no printing inside `QNX_FLOW_MEASURE_BEGIN` .. `QNX_FLOW_MEASURE_END`. Reads back actual policy and priority via `pthread_getschedparam()`.
2. **Message passing:** `ChannelCreate` / `ConnectAttach` / `MsgSend` / `MsgReceive` / `MsgReply` hands raw sample batches from the measurement thread to a lower-priority reporter thread (`priority 10`) that prints `[QNX-FLOW-AB-SAMPLES]`.
3. **Resource manager:** Dispatch thread attaches `/dev/qnxflow` (`resmgr_attach` with `_RESMGR_FLAG_SELF` plus `iofunc`) exposing live status text; `qnx_flow_run` reads `/dev/qnxflow` back after the run and emits `resmgr_read_ok=1`.
4. **Host-side verdict & proof check:** [`src/abharness.py`](src/abharness.py) computes two-sided Mann-Whitney U verdicts (`threshold = 0.10`, `alpha = 0.01`, `min_n = 10`), and [`src/agentcheck.py`](src/agentcheck.py) verifies all `[QNX-FLOW-AGENT]` runtime proof keys.

---

## 3. Criteria Evidence Map

| Judging Criterion | What the Rules Ask | Where to Verify in Repository | Evidence / Call Sites |
|---|---|---|---|
| **1. Technological Implementation (Tie-Breaker)** | "Does the code reflect real engineering effort and a working, non-trivial implementation that genuinely builds for or runs on QNX?" | - [`src/compiler.py`](src/compiler.py)<br>- [`src/image.py`](src/image.py)<br>- [`include/qnx_flow_agent.h`](include/qnx_flow_agent.h)<br>- [`src/runner.py`](src/runner.py) | - Cross-compiles with QNX SDP 8.0 `qcc` (`x86_64` verified end to end; `aarch64le` compiler flags exist but are untested)<br>- In-guest agent uses `SCHED_FIFO` + `_NTO_TCTL_RUNMASK`, `ChannelCreate`/`MsgSend`/`MsgReceive`/`MsgReply`, and `/dev/qnxflow` `resmgr_attach`<br>- Synthesizes bootable `ifs.bin` with `mkqnximage` and shuts down via `/proc/boot/shutdown -f -S reboot` |
| **2. Design** | "Does the project deliver a complete, coherent product experience not just a technical proof of concept?" | - [`qnx-flow`](qnx-flow)<br>- [`src/cli.py`](src/cli.py)<br>- [`src/reporter.py`](src/reporter.py)<br>- [`action.yml`](action.yml) | - Single CLI entrypoint with `init`, `build`, `test`, `bench`, `ab`, `watch`, `mcp`<br>- Outputs terminal summary, A/B table/JSON, JUnit XML, GitHub Step Summary Markdown, and standalone HTML report<br>- GitHub Action (`action.yml`) intended for self-hosted runners with QNX SDP 8.0 installed and licensed |
| **3. Potential Impact** | "Credible, specific case for solving a real problem in a market QNX serves... and why a real-time foundation like QNX is the right choice" | - [`eval/PREREGISTRATION.md`](eval/PREREGISTRATION.md)<br>- [`eval/seeded_cases.c`](eval/seeded_cases.c)<br>- [`eval/results.json`](eval/results.json) | - Brings headless test execution and statistical timing gates into developer inner-loops and CI<br>- Catches priority inversion (`reg_prio_inversion_sem`, `reg_prio_inversion_noinherit`) via QNX `PTHREAD_PRIO_INHERIT` behavior |
| **4. Innovation & AI Creativity** | "Creative, non-obvious use of QNX... genuine understanding of problem space" | - [`src/mcp_server.py`](src/mcp_server.py)<br>- [`codelab/README.md`](codelab/README.md) | - Native stdio Model Context Protocol (MCP) server exposing `qnx_build`, `qnx_run_tests`, `qnx_benchmark_latency`, `qnx_ab_compare`, and `qnx_system_info` to AI coding assistants |

---

## 4. Pre-Registered Evaluation Results

Pre-registration: [`eval/PREREGISTRATION.md`](eval/PREREGISTRATION.md) · Labels: [`eval/labels.jsonl`](eval/labels.jsonl) · Raw serial log: [`eval/logs/2026-11-27-qemu-tcg.log`](eval/logs/2026-11-27-qemu-tcg.log) · Scored output: [`eval/results.json`](eval/results.json).

- **Environment:** `QEMU TCG (emulated)`, `Apple M4 Max (Darwin 27.2.0 arm64)`, `QEMU emulator version 6.2.0 (Debian 1:6.2+dfsg-2ubuntu6.31)`, QNX SDP `8.0.0.00141T202311271501L`.
- **Scores (from `eval/results.json`):** `tp=10`, `tn=11`, `fp=0`, `fn=1`, `missing=0`, `catch_rate_pct=90.9%`, `false_alarm_rate_pct=0.0%`, `agent_failures=[]`.
- **Expected miss:** `reg_tail_spike` (every 10th call 3x slower) scored `PAR` (`median_ratio=0.992`), matching the pre-registered prediction that a median-based rule misses tail-only spikes.

---

## 5. Related Work

- [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files): Docker SDP environment and GitHub Actions for building QNX ports. **Difference:** `qnx-flow` runs tests **on the QNX kernel** and gates on timing regressions.

---

## 6. Honest Limits & Known Scope

- **Emulated Execution:** Current `src/runner.py` executes `qemu-system-x86_64` inside Docker; reported microsecond timings are QEMU (emulated) measurements subject to host scheduler jitter, not bare-metal deterministic hardware timings.
- **Target Architecture Scope:** `x86_64` verified end to end; `aarch64le` compiler flags exist but are untested (and `startup-qemu-virt` is not installed in the local SDP tree; see [`spikes/hvf-aarch64.md`](spikes/hvf-aarch64.md)).
- **Median Rule Limitation:** As pre-registered and observed on `reg_tail_spike`, the Mann-Whitney U median rule does not flag pure tail spikes (10% of calls); tail-quantile checks are deferred.
- **Unused Header Stub:** `include/qnx_shadow_hw.h` remains in `include/` pending steer-by-wire demo work; `qnx-flow shadow` and `tests/test_shadow_hardware.c` were removed in favor of `qnx-flow ab`.
- **CI Runner Requirement:** CI execution requires a self-hosted runner with QNX SDP 8.0 installed and licensed (the same approach used by `qnx-ports/build-files`); hosted `ubuntu-latest` runners do not have QNX SDP binaries or licences.
- **Telemetry Transport:** Telemetry uses COM1 virtual serial (`-serial stdio`) rather than a virtual NIC / SSH daemon to avoid host TAP/TUN networking privileges.
- **Redistribution Compliance:** In accordance with the QNX Everywhere non-commercial EULA, proprietary QNX SDP binaries and headers are not bundled in git and must be provided locally via `sdp_path` (`qnx/sdp800`).
