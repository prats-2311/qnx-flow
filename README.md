# qnx-flow

> **Catch the refactor that makes your real-time thread wait, before it merges.**
> Same-boot A/B timing gate for QNX Neutrino RTOS 8.0: CLI, CI exit code and MCP tool

Unit tests answer *"is it correct?"*, not *"did it get slower?"*. qnx-flow answers the second question on the real QNX kernel, before merge.

> **Judging?** Start with [`JUDGE.md`](JUDGE.md): a 90-second path and the evidence for each criterion.

[![QNX SDP 8.0](https://img.shields.io/badge/QNX_SDP-8.0-blue.svg)](https://qnx.software)
[![Microkernel](https://img.shields.io/badge/Architecture-Neutrino_Microkernel-green.svg)](https://blackberry.qnx.com)
[![License](https://img.shields.io/badge/License-Apache_2.0-orange.svg)](LICENSE)

<img src="docs/images/story-replay.png" alt="The steering replay from a real QNX run: the same driver input turns both wheels to +30 degrees; A (old, mutex) has its road wheels at +30 and reads SYNCED after an 18 microsecond lock wait, while B (new, semaphore) still has its road wheels at 0 and reads LAG 30 degrees after a 236 microsecond lock wait; time slowed 2,000 times, QEMU emulated" width="100%">

qnx-flow compiles the old and new versions of a function for QNX 8.0, boots QNX once in QEMU, and times both, interleaved, on a real-time thread. From inside QNX it proves the thread really ran at `SCHED_FIFO` priority 60 on CPU 0; then the host runs the statistics and returns one verdict, as a terminal table, a CI exit code, JSON, or an MCP tool result for AI coding agents. The steering controller above is the example; any QNX C/C++ function works the same way.

- **Demo video (2:50):** [youtu.be/AtsErFlF5T4](https://youtu.be/AtsErFlF5T4): the agent blocks the refactor, then passes the fix.
- **AI agents:** [`llms.txt`](llms.txt), a plain-text map of every claim and the file that proves it.
- **Judges:** [`JUDGE.md`](JUDGE.md), with every claim mapped to the file, log or command that shows it.
- **Step-by-step tutorial:** [`codelab/`](codelab/README.md), with a timed clean-clone run log.
- **Built for:** the [QNX Global Hackathon](https://qnx.devpost.com/) (Developer Tooling & Host Tools).

<img src="docs/images/result-numbers.png" alt="Headline results from committed runs, QEMU emulated: the steering thread's lock wait grew 12.96 times after a mutex to semaphore refactor (p = 1.41e-14) while 2 of 2 functional tests passed, so the gate returned REGRESSION and exit 1; pre-registered evals caught 10 of 11 (v1) and 8 of 9 (v2) seeded regressions with 0 false alarms; a fixed time limit caught 5 of 9 with 1 false alarm" width="100%">

**Built with:** QNX SDP 8.0 (`qcc`, `mkqnximage`) · QNX Neutrino 8.0 (`SCHED_FIFO`, `ThreadCtl` runmask, `ClockCycles()`, MsgSend/MsgReceive/MsgReply, resource manager) · QEMU (TCG and KVM) · Docker · Python 3 standard library · Model Context Protocol (stdio)

---

## Try it in two minutes

**Without QNX** (any machine with Python 3 and git; nothing to install):

```bash
git clone https://github.com/prats-2311/qnx-flow && cd qnx-flow
open docs/replay/steer-replay-tcg.html                             # 1. the steering replay (xdg-open on Linux)
python3 examples/render_log.py examples/logs/2026-11-27-tcg.log    # 2. the A/B report, re-rendered from the raw QNX serial log
python3 -m unittest discover -s tests/host                         # 3. the host test suite
```

1. **The replay** plays the committed run's real lock waits, slowed 2,000×: B's road wheels lag every move. Press **R** to restart.
2. **The report** shows `steer_ctl_same` at `PAR` and `steer_refactor_semaphore` at `12.96x` `REGRESSION`, `AGENT CHECK: OK` and `OVERALL EXIT CODE: 1`. Committed copies of both reports are in [`examples/reports/`](examples/reports/) ([`steer_by_wire.txt`](examples/reports/steer_by_wire.txt), and [`fixed.txt`](examples/reports/fixed.txt) for the mutex-restored run, rendered from [`examples/logs/fixed/2026-11-27-tcg.log`](examples/logs/fixed/2026-11-27-tcg.log)):

<img src="docs/images/report-terminal.png" alt="The committed A/B report: steer_ctl_same 15.30 vs 15.34 microseconds, 1.00x, PAR; steer_refactor_semaphore 15.36 vs 199.17 microseconds, 12.96x, p 1.41e-14, REGRESSION; agent check OK with policy FIFO, priority 60, reporter 10, runmask 0x1, resource manager /dev/qnxflow, 2 batches; overall exit code 1" width="100%">

3. **The host suite** checks the statistics, the parsers, the pre-registration hashes and every claim in these docs, with no QNX needed.

**With a licensed QNX SDP 8.0** (setup in [Quick Start](#quick-start)), the same demo live, about 15 s per run:

```bash
docker build --platform linux/amd64 -t qnx-dev qnx/
./qnx-flow test --suite examples/steer_by_wire_functional.c   # both lock versions PASS
./qnx-flow ab --suite examples/steer_by_wire_ab.c             # REGRESSION, exit 1: merge blocked
./qnx-flow ab --suite examples/steer_by_wire_fixed_ab.c       # mutex restored: PAR, exit 0
```

The ratio depends on the run and the accelerator (`12.96x` emulated above; `31.77x` and `33.99x` on KVM, see [Evaluation](#evaluation)); the verdict does not.

---

## How it uses QNX

| QNX feature | Where | Why |
|---|---|---|
| `qcc` (SDP 8.0) cross-compiler | `src/compiler.py` | Builds the old and new code into one QNX binary, so both run in the same boot |
| `mkqnximage` boot image | `src/image.py` | Packs the microkernel, startup and test binary into a bootable image that runs the suite and shuts down |
| QNX 8.0 in QEMU (`-serial stdio -no-reboot`) | `src/runner.py` | A headless QNX boot on any Mac or Linux host, with no board needed |
| `SCHED_FIFO` priority 60 + `ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET)` | `include/qnx_flow_agent.h:356-358`, `:402` | Puts the measuring thread on a real-time priority, pinned to CPU 0, then reads both back so the host can fail the run if QNX didn't apply them |
| `ClockCycles()` + `SYSPAGE_ENTRY(qtime)->cycles_per_sec` | `include/qnx_flow_agent.h:317-340`, `:519` | Times each call in CPU cycles, alternating A-then-B and B-then-A each pair |
| `ChannelCreate` / `ConnectAttach` / `MsgSend` / `MsgReceive` / `MsgReply` | `include/qnx_flow_agent.h:430`, `:274-296`, `:368-389` | Hands raw samples to a priority-10 reporter thread, so printing never disturbs the timing |
| Resource manager (`resmgr_attach`, `/dev/qnxflow`) | `include/qnx_flow_agent.h:209` | Exposes live progress the QNX way; the host requires a successful read from it |
| `uname()` | `include/qnx_flow_agent.h:522-524` | Records `QNX 8.0.0` from the kernel itself in every log |
| Priority inheritance on `pthread_mutex_t` | `examples/steer_by_wire_ab.c`, `examples/steer/` | The example's subject: swapping the mutex for an ownerless `sem_t` loses inheritance, and only timing shows it |

---

## The Problem

1. **Hardware Bottlenecks:** Embedded testing often depends on physical bench hardware or manual GUI tools, slowing down automated CI checks.
2. **Host Environment Friction:** Teams working on macOS (Apple Silicon) or Linux hosts need a repeatable headless flow to invoke QNX SDP 8.0 cross-compilers and boot test images.
3. **Lack of Automated Timing Checks:** Without cycle-level checks wired into CI, timing regressions in critical routines can slip into main branches unnoticed.

---

## What `qnx-flow` Does

**`qnx-flow`** wraps QNX SDP 8.0 cross-compilation, IFS boot-image synthesis, and headless QEMU execution into a single CLI, stdio MCP server, and CI-gateable A/B timing harness:

1. **Cross-compiles** C/C++ test suites targeting QNX 8.0 (`qcc`: `x86_64` verified end to end; `aarch64le` verified under QEMU TCG (emulated), smoke suite).
2. **Synthesizes** a QNX Image File System (**IFS**) using `mkqnximage` with `/proc/boot/ifs_start.custom` hooks that launch the test binary and call `/proc/boot/shutdown -f -S reboot` (paired with QEMU `-no-reboot`).
3. **Boots** headless QEMU (`qemu-system-x86_64` for `x86_64`; `qemu-system-aarch64 -machine virt -cpu cortex-a57` under TCG for `aarch64le`) without interactive prompts and captures virtual serial (`COM1`) output. `aarch64le`: TCG only (Apple Silicon HVF is not supported yet; see [`spikes/hvf-aarch64.md`](spikes/hvf-aarch64.md)), and KVM (`--accel kvm`) is `x86_64`-only in this tool.
4. **Measures & compares** cycle counts and QEMU (emulated) microsecond durations inside the guest using `ClockCycles()` and `SYSPAGE_ENTRY(qtime)->cycles_per_sec` via [`include/qnx_test.h`](include/qnx_test.h) (`test` / `bench`) and [`include/qnx_flow_agent.h`](include/qnx_flow_agent.h) (`ab`, including `QNX_AB_CASE_HOOKS`).
5. **Exports & gates** with identical verdict JSON from `ab --json` and `qnx_ab_compare` (MCP), readable A/B terminal tables (`A (old)` / `B (new)`), JUnit XML (`--junit`), Markdown (`--markdown` / `$GITHUB_STEP_SUMMARY`), and HTML (`--html`); any CI job can gate on the exit code.

---

## Feature reference

Everything `./qnx-flow --help` offers, in one place. Details for each are in [Quick Start](#quick-start) below.

| Command / option | What it does |
|---|---|
| `init` | Writes a starter `qnx-flow.json` (target, SDP path, Docker image, timeout, flags, tests), `tests/` and `include/` folders and a VS Code `tasks.json` |
| `build` | Cross-compiles the configured tests with QNX SDP 8.0 `qcc`, without booting |
| `test` | Builds, boots QNX 8.0 in headless QEMU and runs a `qnx_test.h` suite: PASS/FAIL, cycles and latency per test |
| `bench` | Microkernel IPC and scheduling latency benchmarks (`tests/ipc_benchmark.c` by default) |
| `ab` | Same-boot interleaved A/B timing gate: verdict per case, agent checks, exit code 1 on a regression |
| `watch` | Re-runs `test` whenever a file in `tests/`, `include/` or `src/` changes |
| `mcp` | stdio MCP server for AI coding agents, with five tools: `qnx_build`, `qnx_run_tests`, `qnx_ab_compare`, `qnx_system_info`, `qnx_benchmark_latency` |
| `mcp --config` | Prints a drop-in MCP JSON entry for your agent's settings |
| `--suite` (`test`, `bench`, `ab`, `watch`) | The C/C++ suite file to build and run |
| `--junit`, `--markdown`, `--html` (`test`, `bench`, `watch`) | JUnit XML, Markdown (also to `$GITHUB_STEP_SUMMARY`) and HTML reports. `watch` writes JUnit and Markdown; its `--html` is accepted but not written yet |
| `--json` (`ab`) | The verdict JSON; identical to what `qnx_ab_compare` returns |
| `--save-log` (`test`, `ab`) | Saves the raw serial log plus a `.env.json` sidecar; `examples/viz/steer_replay.py` turns an `ab` log into the steering replay page |
| `--tail` (`ab`) | Adds the pre-registered p95 tail rule (q = 0.95, over 25% slower, alpha 0.01, at least 100 pairs) |
| `--accel tcg\|kvm` (`ab`) | QEMU accelerator; KVM is `x86_64`-only |
| `--arch x86_64\|aarch64le` (`ab`) | Target architecture; `aarch64le` runs under TCG |
| `--timeout` (`ab`) | Overrides `timeout_sec` from the config |
| `--config`, `-c` | Path to the config file (default `qnx-flow.json`) |
| `--native` / `--docker` | Run `qcc` and `mkqnximage` from your PATH, or inside the `qnx-dev` container |
| `"threshold"`, `"alpha"` in `qnx-flow.json` | The `ab` merge rule (defaults 0.10 and 0.01). Cases with fewer than 10 pairs report `INSUFFICIENT` |
| `action.yml` | GitHub Action wrapper (runs `qnx-flow test`; needs a runner with a licensed SDP) |
| [`codelab/`](codelab/) | Step-by-step tutorial from an empty project to a blocked merge |

---

## Architecture Overview

![qnx-flow architecture](docs/img/architecture.svg)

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
│   - Invokes qcc -V12.2.0,gcc_ntox86_64 or gcc_ntoaarch64le (TCG smoke) │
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

`qnx-flow.json` can also set the `ab` decision rule (defaults shown; both must be between 0 and 1). `ab --json`, the MCP tool and the terminal report use it, and the JSON records it under `decision_rule`:
```json
{ "threshold": 0.10, "alpha": 0.01 }
```
For example, `"threshold": 0.05` blocks a merge when the new code is more than 5% slower; a smaller `"alpha"` asks for stronger evidence. The committed logs and pre-registered evals use the defaults.

### 3. Running Tests in Headless QEMU
```bash
./qnx-flow test --junit reports/junit.xml
```

### 4. Running QNX Microkernel IPC Benchmarks
Measure `MsgSend` -> `MsgReceive` -> `MsgReply` and `MsgSendPulse` latencies inside QEMU (emulated) using [`tests/ipc_benchmark.c`](tests/ipc_benchmark.c):
```bash
./qnx-flow bench
```
`qnx-flow bench` measures QNX's own IPC; its results are for local use and are not published in this repository (section 4.6(i) of the QNX non-commercial licence).

### 5. Same-Boot Interleaved A/B Comparison (`qnx-flow ab`) & Steer-by-Wire Demo
Compare a baseline function and a candidate function in **one QNX boot** using the in-guest agent ([`include/qnx_flow_agent.h`](include/qnx_flow_agent.h)):
1. **Measurement thread:** Created with `PTHREAD_EXPLICIT_SCHED`, `SCHED_FIFO` priority `60`, and pinned to CPU 0 and read back from the kernel via `ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, ...)`. Runs one discarded warm-up pair, then interleaved AB / BA pairs timed with `ClockCycles()` (printing stays out of the timed loop). Cases with per-call setup/teardown use `QNX_AB_CASE_HOOKS(suite, name, setup_fn, base_fn, cand_fn, teardown_fn, pairs)` so `setup_fn` and `teardown_fn` execute outside the `ClockCycles()` window around each call. Actual policy and priority are read back via `pthread_getschedparam()`.
2. **Message passing:** After each case, the measurement thread sends the case index over `ChannelCreate` / `ConnectAttach` / `MsgSend` to a lower-priority reporter thread (`priority 10`), separating measurement from serial printing.
3. **Resource manager:** A dispatch thread attaches `/dev/qnxflow` (`resmgr_attach` with `_RESMGR_FLAG_SELF` plus `iofunc`) exposing live status text; `qnx_flow_run` opens and reads `/dev/qnxflow` after the run and reports `resmgr_read_ok=1`.
4. **Host-side decision rules & runtime sidecar:** The host parses raw cycle samples (`[QNX-FLOW-AB-SAMPLES]`) and agent proof lines (`[QNX-FLOW-AGENT]`), fails the run unless the agent reports `FIFO`/`60`, mask `0x1`, one `MsgSend` per case, and a working `/dev/qnxflow`, and runs the two-sided Mann-Whitney U median rule (`threshold = 0.10`, `alpha = 0.01`, `min_n = 10`) in [`src/abstats.py`](src/abstats.py) / [`src/abharness.py`](src/abharness.py). Passing `--tail` adds the exact binomial + `p95` tail rule (`q = 0.95`, `threshold = 0.25`, `alpha = 0.01`, `min_n = 100`). Passing `--save-log <path>` records the raw serial log alongside `<path>.env.json` (capture-time `arch`, `accel`, sanitized `qemu_argv`, `git_commit`, `suite`, `timestamp`). Same JSON is produced by `ab --json` and the `qnx_ab_compare` MCP tool. TCG timings on the M4 Max are labelled **QEMU (emulated)**, and KVM timings come from a GCP `n2-standard-4` VM with nested virtualisation, labelled **QEMU KVM (nested virtualisation)**:
```bash
./qnx-flow ab --suite tests/live_ab_smoke.c --json reports/ab.json
```

**Steer-by-Wire Priority-Inversion Demo ([`examples/steer_by_wire_ab.c`](examples/steer_by_wire_ab.c)):**
Shares a torque-state lock across a priority-60 steering thread, a priority-10 diagnostics logger, and a priority-30 **simulated CAN burst** worker pinned to CPU 0 (no real CAN hardware bus). Log: [`examples/logs/2026-11-27-tcg.log`](examples/logs/2026-11-27-tcg.log), summarized via [`examples/demo_summary.py`](examples/demo_summary.py):
```bash
./qnx-flow ab --suite examples/steer_by_wire_ab.c
```
- `steer_ctl_same`: median `15.30 µs` vs `15.34 µs` (`1.00x`, `p=5.16e-01`, QEMU (emulated)) -> **PAR**
- `steer_refactor_semaphore`: median `15.36 µs` vs `199.17 µs` (`12.96x`, `p=1.41e-14`, QEMU (emulated)) -> **REGRESSION**

Same suite under **QEMU KVM (nested virtualisation)** (`examples/demo_summary.py --env` on [`examples/logs/kvm/run1/steer.log`](examples/logs/kvm/run1/steer.log) and [`examples/logs/kvm/run2/steer.log`](examples/logs/kvm/run2/steer.log)):

- KVM run 1:
  - `steer_ctl_same`: median `4.18 µs` vs `4.18 µs` (`1.00x`, `p=4.91e-01`, QEMU KVM (nested virtualisation)) -> **PAR**
  - `steer_refactor_semaphore`: median `4.29 µs` vs `145.85 µs` (`33.99x`, `p=1.43e-14`, QEMU KVM (nested virtualisation)) -> **REGRESSION**
- KVM run 2:
  - `steer_ctl_same`: median `4.18 µs` vs `4.18 µs` (`1.00x`, `p=5.80e-01`, QEMU KVM (nested virtualisation)) -> **PAR**
  - `steer_refactor_semaphore`: median `4.44 µs` vs `140.99 µs` (`31.77x`, `p=1.43e-14`, QEMU KVM (nested virtualisation)) -> **REGRESSION**

Without emulation overhead the base lock wait is about 4 µs, so the time lost to the missing priority inheritance stands out more on KVM, and the fixed demo ([`examples/logs/kvm/run1/fixed.log`](examples/logs/kvm/run1/fixed.log), [`examples/logs/kvm/run2/fixed.log`](examples/logs/kvm/run2/fixed.log)) is `PAR` on KVM too.

Both arms use a default QNX `pthread_mutex_t` (`PTHREAD_PRIO_INHERIT`) initially; swapping the mutex for a `sem_t` drops priority inheritance and delays steering control (`qnx-flow ab` exits `1`). An earlier version of this demo timed the whole control step and skipped the simulated CAN load in the mutex arm (4.64×). It now times only the steering thread's lock wait, with the load running in both arms. Supporting artifacts: [`examples/steer_by_wire_functional.c`](examples/steer_by_wire_functional.c) (functional check passes for both implementations) and [`examples/steer_by_wire_fixed_ab.c`](examples/steer_by_wire_fixed_ab.c) (`steer_fix_mutex_restored` passes at `PAR`).

**Slow-motion steering replay ([`docs/replay/steer-replay-tcg.html`](docs/replay/steer-replay-tcg.html)):** Side-by-side steering-wheel and road-wheel replay of A (old) vs. B (new) with time slowed 2,000× using that TCG run's real lock-wait samples (generated by [`examples/viz/steer_replay.py`](examples/viz/steer_replay.py)).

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

## CI Integration

Any CI job running on a host with QNX SDP 8.0 installed and licensed can gate directly on the `./qnx-flow ab` / `./qnx-flow test` exit code (and consume the JSON report — the same JSON from `ab --json` and the `qnx_ab_compare` MCP tool), because GitHub's hosted `ubuntu-latest` runners do not have QNX SDP 8.0 or a QNX licence (the same constraint handled by [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files)).

Note: the shipped GitHub Actions workflow definition ([`action.yml`](action.yml)) is **untested**.

---

## Evaluation

**Environment:** TCG timings run on an Apple M4 Max (`QEMU emulator version 6.2.0`, SDP `8.0.0.00141T202311271501L`) and are labelled **QEMU (emulated)**; KVM timings come from a GCP `n2-standard-4` VM with nested virtualisation and are labelled **QEMU KVM (nested virtualisation)**.

### v1 Benchmark Suite (22 cases × 40 pairs)
A pre-registered 22-case evaluation ([`eval/PREREGISTRATION.md`](eval/PREREGISTRATION.md), [`eval/labels.jsonl`](eval/labels.jsonl)) was executed once on QNX Neutrino 8.0 under **QEMU TCG (emulated)**:

- **Artifacts:** [`eval/seeded_cases.c`](eval/seeded_cases.c), raw serial log [`eval/logs/2026-11-27-qemu-tcg.log`](eval/logs/2026-11-27-qemu-tcg.log), scored output [`eval/results.json`](eval/results.json).
- **Results (from `eval/results.json`):** `tp=10`, `tn=11`, `fp=0`, `fn=1`, `missing=0` (`catch_rate_pct=90.9%`, `false_alarm_rate_pct=0.0%`), `agent_failures=[]`.
- **Detected regressions (`10 / 11`):** CPU scaling (`reg_cpu_25pct`, `reg_cpu_50pct`, `reg_cpu_2x`), allocation (`reg_malloc_in_loop`), kernel yield (`reg_kernel_call_per_item`), IPC (`reg_msgsend_roundtrip`), 16 KiB copy (`reg_memcpy_extra`), `snprintf` formatting (`reg_log_formatting`), and both priority-inversion cases (`reg_prio_inversion_sem`, `reg_prio_inversion_noinherit`).
- **Expected miss (`1 / 11`):** `reg_tail_spike` (every 10th call 3x slower) scored `PAR` (`median_ratio=0.992`), matching the pre-registered prediction for a median-based test.
- **Controls (`11 / 11`):** All `ctl_*` (including `ctl_below_threshold_5pct` and `ctl_prio_inheritance_both`) scored `PAR`, and both `faster_*` cases scored `FASTER`.
- **v1 Caveat:** Three of the v1 catches (`reg_malloc_in_loop`, `reg_kernel_call_per_item`, `reg_log_formatting`) had near-empty baselines (~167–292 cycles, giving ~179x to ~823x effects / 180x–1,100x scale), and the hardest v1 catch was `+25%` (`reg_cpu_25pct`). Additionally, v1's two priority-inversion cases timed the whole step, and cancelled the medium-priority load in the inheritance arm; they show the effect but overstate the ratio. v1 is published as run. See **v2** below for near-threshold sensitivity on a realistic ~60k-cycle CPU baseline and 16 KiB copy baseline, plus the p95 tail rule.

### v2 Sensitivity & Tail Evaluation (18 cases × 200 pairs, `--tail`)
A pre-registered 18-case v2 suite ([`eval/v2/PREREGISTRATION.md`](eval/v2/PREREGISTRATION.md), [`eval/v2/labels.jsonl`](eval/v2/labels.jsonl), [`eval/v2/seeded_cases.c`](eval/v2/seeded_cases.c)) was committed before its single run under **QEMU TCG (emulated)** (`eval/run_eval.py --prereg`):

- **Artifacts:** [`eval/v2/logs/2026-11-27-tcg.log`](eval/v2/logs/2026-11-27-tcg.log), runtime sidecar [`eval/v2/logs/2026-11-27-tcg.log.env.json`](eval/v2/logs/2026-11-27-tcg.log.env.json), [`eval/v2/ab.json`](eval/v2/ab.json), scored report [`eval/v2/results.json`](eval/v2/results.json).
- **Results (from `eval/v2/results.json`):** `tp=8`, `tn=9`, `fp=0`, `fn=1`, `missing=0` (`catch_rate_pct=88.9%`, `false_alarm_rate_pct=0.0%`), `agent_failures=[]`.
- **Sensitivity near threshold:** All CPU regressions from `+12%` through `+25%` (`v2_cpu_12pct` at `1.12x`, `p=9.87e-43`) and 16 KiB copy regressions (`v2_mem_15pct`, `v2_mem_25pct`) were caught cleanly; below-threshold shifts (`v2_cpu_5pct`, `v2_cpu_8pct`, `v2_mem_8pct`), identical controls, noisy control, code-layout control, and symmetric-tail control all scored `PAR`; `v2_faster_cpu_15pct` (`0.85x`) scored `FASTER`.
- **Tail rule (`q=0.95`, `threshold=0.25`, `alpha=0.01`) & expected miss:** Both 10% and 20% tail-spike cases (`v2_tail_10pct_3x`, `v2_tail_20pct_2x`) were caught cleanly despite `1.00x` medians. `v2_tail_2pct_3x` (every 50th call 3x slower) was missed (`PAR`, tail ratio `0.97x`), matching the pre-registered limit that spikes rarer than 5% sit below `p95`.

![v2 CPU Sensitivity Sweep (QEMU TCG emulated)](docs/img/v2-sweep.svg)

![v2 CPU Sensitivity Sweep: TCG (emulated) vs. KVM (nested virtualisation)](docs/img/v2-sweep-tcg-kvm.svg)

Generated from `eval/v2/results.json` by [`eval/table.py`](eval/table.py) (TCG chart generated by [`eval/sweep_chart.py`](eval/sweep_chart.py); TCG vs. KVM chart generated by [`docs/sweep_compare.py`](docs/sweep_compare.py)):

| Case | Category | Expected | Median Ratio | Median p-value | Tail Ratio (p95) | Tail Rule | Combined Verdict | Outcome |
|---|---|---|---:|---:|---:|---|---|---|
| `v2_cpu_12pct` | `cpu_sweep` | REGRESSION | 1.12x | 9.87e-43 | 1.09x | PAR | **REGRESSION** | TP |
| `v2_cpu_15pct` | `cpu_sweep` | REGRESSION | 1.15x | 3.04e-38 | 1.13x | PAR | **REGRESSION** | TP |
| `v2_cpu_20pct` | `cpu_sweep` | REGRESSION | 1.20x | 1.99e-55 | 1.14x | PAR | **REGRESSION** | TP |
| `v2_cpu_25pct` | `cpu_sweep` | REGRESSION | 1.25x | 3.88e-52 | 1.22x | PAR | **REGRESSION** | TP |
| `v2_mem_15pct` | `mem_sweep` | REGRESSION | 1.14x | 4.68e-33 | 1.10x | PAR | **REGRESSION** | TP |
| `v2_mem_25pct` | `mem_sweep` | REGRESSION | 1.25x | 3.48e-52 | 1.31x | TAIL_REGRESSION | **REGRESSION** | TP |
| `v2_tail_10pct_3x` | `tail_latency` | REGRESSION | 1.00x | 2.85e-01 | 2.53x | TAIL_REGRESSION | **REGRESSION** | TP |
| `v2_tail_20pct_2x` | `tail_latency` | REGRESSION | 1.00x | 4.04e-03 | 1.64x | TAIL_REGRESSION | **REGRESSION** | TP |
| `v2_tail_2pct_3x` | `tail_latency` | REGRESSION | 0.99x | 4.21e-01 | 0.97x | PAR | **PAR** | FN |
| `v2_cpu_5pct` | `below_threshold` | PAR / FASTER | 1.05x | 1.40e-15 | 1.08x | PAR | **PAR** | TN |
| `v2_cpu_8pct` | `below_threshold` | PAR / FASTER | 1.08x | 4.15e-23 | 1.10x | PAR | **PAR** | TN |
| `v2_mem_8pct` | `below_threshold` | PAR / FASTER | 1.08x | 1.91e-09 | 1.08x | PAR | **PAR** | TN |
| `v2_ctl_identical_cpu` | `identical` | PAR / FASTER | 1.00x | 9.48e-01 | 1.04x | PAR | **PAR** | TN |
| `v2_ctl_identical_mem` | `identical` | PAR / FASTER | 1.00x | 3.83e-01 | 0.92x | PAR | **PAR** | TN |
| `v2_ctl_identical_noisy` | `identical` | PAR / FASTER | 1.03x | 9.95e-01 | 1.03x | PAR | **PAR** | TN |
| `v2_ctl_code_layout` | `identical` | PAR / FASTER | 1.01x | 6.62e-03 | 1.01x | PAR | **PAR** | TN |
| `v2_ctl_tail_both` | `tail_control` | PAR / FASTER | 1.00x | 9.65e-01 | 1.07x | PAR | **PAR** | TN |
| `v2_faster_cpu_15pct` | `faster` | PAR / FASTER | 0.85x | 3.87e-53 | 0.86x | PAR | **FASTER** | TN |

### KVM Nested Virtualisation Runs (`eval/kvm/run1/`, `eval/kvm/run2/`)

Both KVM runs (`QEMU KVM (nested virtualisation)`) were executed on a GCP `n2-standard-4` VM with nested virtualisation at commit `fbad88c` and scored by [`docs/kvm_table.py`](docs/kvm_table.py):

| Run | Eval | TP | TN | FP | FN | `v2_mem_8pct` Median Ratio |
|---|---|---:|---:|---:|---:|---:|
| `run1` | v1 | 10 | 11 | 0 | 1 | — |
| `run1` | v2 | 8 | 8 | 1 | 1 | 1.102 |
| `run2` | v1 | 10 | 11 | 0 | 1 | — |
| `run2` | v2 | 8 | 9 | 0 | 1 | 1.089 |

- **Separate reporting & same rules:** Per [`eval/v2/PREREGISTRATION.md`](eval/v2/PREREGISTRATION.md), TCG and KVM results are reported separately and never merged; both KVM runs used the exact same pre-registered labels and decision rules (`eval/run_eval.py --prereg` SHA-256 verification).
- **Both runs published:** Run 1 executed from a `git archive` copy of `fbad88c` (so its sidecar records `git_commit: "unknown"`), while run 2 executed from a clone and records `fbad88c`.
- **`v2_mem_8pct` false alarm in run 1:** `v2_mem_8pct` copies 8% more bytes and is labelled below threshold. Our interpretation: on hardware virtualisation, caches likely make 8% more copied bytes cost roughly 9–10% more time (`1.102` in run 1 and `1.089` in run 2, vs `1.078` under TCG), so the case sits on the 10% (`1.100`) threshold and counted honestly as `fp=1` in run 1.

---

## Who needs this

- **Market:** As [qnx.devpost.com](https://qnx.devpost.com/) puts it, QNX runs "the systems people bet their lives on, from medical devices and factory floors to trains, robots, and more than 275 million vehicles". In steer-by-wire and ADAS controllers, high-priority control tasks share state with lower-priority diagnostics. The steer-by-wire demo here is a composite of that pattern with a simulated CAN load.
- **The bug class is real:** In July 1997, Mars Pathfinder reset repeatedly due to priority inversion while running **VxWorks** (cited here as the bug class, not a QNX incident); the fix was enabling priority inheritance on a single mutex ([Glenn Reeves, JPL](https://www.cs.unc.edu/~anderson/teach/comp790/papers/mars_pathfinder_long_version.html)).
- **Why QNX:** A default QNX `pthread_mutex_t` inherits priority (`PTHREAD_PRIO_INHERIT`). The regression risk comes from a refactor that silently replaces it with an ownerless primitive such as `sem_t`, which has no priority inheritance. Functional tests still pass ([`examples/steer_by_wire_functional.c`](examples/steer_by_wire_functional.c)); only timing on the real QNX kernel catches the `12.96x` lock-wait regression (`15.36 µs` vs `199.17 µs`, `p=1.41e-14`, QEMU (emulated), [`examples/steer_by_wire_ab.c`](examples/steer_by_wire_ab.c)).
- **Adoption:** One command, one exit code (`qnx-flow ab`). Any CI job that can run Docker with a licensed QNX SDP 8.0 can gate merges on it (the shipped GitHub Actions workflow in [`action.yml`](action.yml) is untested).

---

## Failure modes

| Situation | What qnx-flow prints | Exit code |
|---|---|---|
| No SDP / toolchain found or compile failure (default Docker mode without mounted `qnxsdp-env.sh`) | `[qnx-flow] Cross-compilation failed for` (plus compiler or environment stderr) | `1` |
| IFS image synthesis fails (mkqnximage error) | `[qnx-flow] Image synthesis failed:` (plus mkqnximage stderr) | `1` |
| QEMU boot timeout or incomplete serial report | `INCOMPLETE: [QNX-FLOW-REPORT-END] was not received.` | `1` |
| Agent check failed (scheduling policy, priority, CPU mask, `/dev/qnxflow`, IPC batches, or QNX OS identity) | `AGENT CHECK: FAILED` followed by each failing reason | `1` |
| Microkernel trap / guest crash during test execution | `CRASH DETECTED:` with the reported signal or trap reason | `1` |

---

## Limits and honest notes

- **Functions, not whole systems.** It compares two versions of a function under a scenario you set up with `QNX_AB_CASE_HOOKS`; it doesn't trace a full running system.
- **Both versions live in one suite file.** There is no automatic "build the baseline from git" step yet.
- **QEMU only.** Timings are emulated (TCG) or virtualised (KVM), labelled as such everywhere; compare A with B, not absolute times. Real target boards are not supported yet.
- **Needs a licensed QNX SDP 8.0** plus Docker or native `qcc`. GitHub's hosted runners have neither, so the QNX job runs on your own runner; the shipped workflow in [`action.yml`](action.yml) is untested and runs `qnx-flow test`.
- **A median rule misses rare slow calls.** Both pre-registered misses were of that kind and were predicted in writing; `--tail` adds a p95 rule for them.
- **The steering example is a composite** with a simulated CAN load, not production code.

---

## Related Work

- [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files): Docker SDP environment and GitHub Actions workflows for cross-compiling QNX ports. **Difference:** `qnx-flow` runs compiled test suites **on the QNX kernel** (via `mkqnximage` + headless QEMU) and gates builds on timing regressions and crash detection.

---

## Tutorial & Codelab

For a walkthrough on setting up `qnx-flow` locally, writing same-boot A/B checks, and running the steer-by-wire demo, see the [QNX Flow Codelab](codelab/README.md) (timed clean-clone log: [codelab/RUNLOG.md](codelab/RUNLOG.md)).

---

## AI Disclosure

**AI tools used:**
- **Claude Code (Anthropic):** code review, test design (test-first, mutation checks), evaluation design (pre-registered labels), independent reviews of claims and the pitch.
- **Antigravity (Google, Gemini models):** implementation of the CLI, the in-guest QNX agent, the demos and the docs, from written briefs.

I chose the problem, the scope and the approach, made the design decisions from the options the tools proposed, approved every brief, and required every result to be checked against real QNX runs. Every number comes from a committed log.

---

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.
*Note: QNX SDP 8.0, Neutrino RTOS, and related QNX binaries are proprietary technologies of BlackBerry Limited and are governed by the QNX Everywhere Non-Commercial License.*
