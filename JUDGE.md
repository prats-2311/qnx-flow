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

# 3. Run baseline vs candidate sequentially in separate QEMU boots:
./qnx-flow shadow

# 4. Inspect Model Context Protocol (MCP) tool definitions over stdio:
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | ./qnx-flow mcp

# 5. Run host-side Python unit tests:
python3 -m unittest discover -s tests/host
```

`./qnx-flow test` compiles `tests/example_suite.c`, runs `mkqnximage`, boots `qemu-system-x86_64`, captures `[QNX-FLOW-REPORT-START]` ... `[QNX-FLOW-REPORT-END]` serial markers with `ClockCycles()` / QEMU (emulated) microsecond measurements, shuts down the guest cleanly, and writes `reports/junit.xml`.

---

## 2. Criteria Evidence Map

| Judging Criterion | What the Rules Ask | Where to Verify in Repository | Evidence / Call Sites |
|---|---|---|---|
| **1. Technological Implementation (Tie-Breaker)** | "Does the code reflect real engineering effort and a working, non-trivial implementation that genuinely builds for or runs on QNX?" | - [`src/compiler.py`](src/compiler.py)<br>- [`src/image.py`](src/image.py)<br>- [`include/qnx_test.h`](include/qnx_test.h)<br>- [`src/runner.py`](src/runner.py) | - Cross-compiles with QNX SDP 8.0 `qcc` (`x86_64` verified end to end; `aarch64le` compiler flags exist but are untested)<br>- Synthesizes bootable `ifs.bin` with `mkqnximage` and custom snippets (`ifs_files.custom`, `ifs_start.custom`)<br>- Executes user-space tests on QNX Neutrino in headless QEMU and shuts down via `/proc/boot/shutdown -f -S reboot` |
| **2. Design** | "Does the project deliver a complete, coherent product experience not just a technical proof of concept?" | - [`qnx-flow`](qnx-flow)<br>- [`src/cli.py`](src/cli.py)<br>- [`src/reporter.py`](src/reporter.py)<br>- [`action.yml`](action.yml) | - Single CLI entrypoint with `init`, `build`, `test`, `bench`, `shadow`, `watch`, `mcp`<br>- Outputs terminal summary, JUnit XML, GitHub Step Summary Markdown, and standalone HTML report<br>- GitHub Action (`action.yml`) intended for self-hosted runners with QNX SDP 8.0 installed and licensed |
| **3. Potential Impact** | "Credible, specific case for solving a real problem in a market QNX serves... and why a real-time foundation like QNX is the right choice" | - [`include/qnx_test.h`](include/qnx_test.h)<br>- [`tests/ipc_benchmark.c`](tests/ipc_benchmark.c)<br>- [`eval/run_eval.py`](eval/run_eval.py) | - Brings headless test execution and timing checks into developer inner-loops and CI<br>- Uses QNX `SYSPAGE_ENTRY(qtime)->cycles_per_sec` and `ClockCycles()` inside the guest |
| **4. Innovation & AI Creativity** | "Creative, non-obvious use of QNX... genuine understanding of problem space" | - [`src/mcp_server.py`](src/mcp_server.py)<br>- [`codelab/README.md`](codelab/README.md) | - Native stdio Model Context Protocol (MCP) server exposing `qnx_build`, `qnx_run_tests`, `qnx_benchmark_latency`, `qnx_shadow_test`, and `qnx_system_info` to AI coding assistants |

---

## 3. Evaluation Status

An honest, pre-registered evaluation is being built; results will be published from `eval/` with the raw QNX serial logs.

---

## 4. Related Work

- [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files): Docker SDP environment and GitHub Actions for building QNX ports. **Difference:** `qnx-flow` runs tests **on the QNX kernel** and gates on timing regressions.

---

## 5. Honest Limits & Known Scope

- **Emulated Execution:** Current `src/runner.py` executes `qemu-system-x86_64` inside Docker; reported microsecond timings are QEMU (emulated) measurements subject to host scheduler jitter, not bare-metal deterministic hardware timings.
- **Target Architecture Scope:** `x86_64` verified end to end; `aarch64le` compiler flags exist but are untested (and `startup-qemu-virt` is not installed in the local SDP tree; see [`spikes/hvf-aarch64.md`](spikes/hvf-aarch64.md)).
- **Sequential `shadow` Runs:** `qnx-flow shadow` runs the baseline and candidate images sequentially in two separate QEMU invocations rather than concurrently or in a single interleaved boot.
- **Synthetic Hardware Header:** `include/qnx_shadow_hw.h` provides deterministic in-memory structs (`qnx_shadow_can_poll`, `qnx_shadow_imu_poll`), not `/dev/shadow/*` resource managers.
- **CI Runner Requirement:** CI execution requires a self-hosted runner with QNX SDP 8.0 installed and licensed (the same approach used by `qnx-ports/build-files`); hosted `ubuntu-latest` runners do not have QNX SDP binaries or licences.
- **Telemetry Transport:** Telemetry uses COM1 virtual serial (`-serial stdio`) rather than a virtual NIC / SSH daemon to avoid host TAP/TUN networking privileges.
- **Redistribution Compliance:** In accordance with the QNX Everywhere non-commercial EULA, proprietary QNX SDP binaries and headers are not bundled in git and must be provided locally via `sdp_path` (`qnx/sdp800`).
