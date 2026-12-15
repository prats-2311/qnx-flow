# Devpost Submission Package: `qnx-flow`

Copy and paste these exact fields into the Devpost submission form at [qnx.devpost.com](https://qnx.devpost.com).

---

### Project Title
`qnx-flow`

### Tagline
Catch the refactor that makes your real-time thread wait, before it merges.

### Selected Category
**Developer Tooling & Host Tools**

### Bonus Category
**Best Codelab / Tutorial**
*Codelab URL:* `https://github.com/prats-2311/qnx-flow/blob/main/codelab/qnx-same-boot-ab-timing-gate/qnx-same-boot-ab-timing-gate.md` (QNX codelab format; submitted to qnx/codelabs as PR #176)

---

### Text Description

#### Inspiration & The Real-Time Problem
Unit tests answer "is it correct?", not "did it get slower?". On a real-time system, slower can mean a steering thread that waits about 13× longer for its lock (`12.96x`, QEMU (emulated), details below) while every functional test still passes. `qnx-flow` answers the second question before merge.

QNX runs "the systems people bet their lives on, from medical devices and factory floors to trains, robots, and more than 275 million vehicles" ([qnx.devpost.com](https://qnx.devpost.com/)). In steer-by-wire and ADAS controllers, high-priority control threads share state with lower-priority diagnostics. That pattern is vulnerable to priority inversion: in July 1997, Mars Pathfinder reset repeatedly while running **VxWorks** (cited here as the bug class, not a QNX incident) until priority inheritance was enabled on a single mutex ([Glenn Reeves, JPL](https://www.cs.unc.edu/~anderson/teach/comp790/papers/mars_pathfinder_long_version.html)). A default QNX `pthread_mutex_t` inherits priority (`PTHREAD_PRIO_INHERIT`), but a refactor that swaps it for an ownerless `sem_t` passes functional tests and only exposes the stall through timing on the real kernel. Any CI job that can run Docker with a licensed SDP can gate on `qnx-flow` with one command and one exit code (the shipped GitHub Actions workflow is untested).

#### What It Does
**`qnx-flow`** packages QNX SDP 8.0 cross-compilation and headless QEMU execution into a Python 3 standard-library CLI, stdio MCP server, and CI-gateable A/B timing harness:
1. **Cross-compiles** C/C++ project tests using QNX SDP 8.0 `qcc` (`x86_64` verified end to end; `aarch64le` verified under QEMU TCG (emulated), smoke suite).
2. **Synthesizes a bootable QNX IFS image** (`mkqnximage`) embedding the microkernel, custom startup hooks (`ifs_start.custom`), and the compiled test binary.
3. **Boots headless QEMU** (`qemu-system-x86_64` for `x86_64`; `qemu-system-aarch64 -machine virt -cpu cortex-a57` under TCG for `aarch64le`) without interactive prompts and captures virtual serial (`COM1`) output. `aarch64le`: TCG only (Apple Silicon HVF is not supported yet), and KVM (`--accel kvm`) is `x86_64`-only in this tool.
4. **Runs same-boot interleaved A/B timing gates and unit checks** in QEMU (emulated) execution using `ClockCycles()`, `SYSPAGE_ENTRY(qtime)->cycles_per_sec`, `include/qnx_test.h`, and `include/qnx_flow_agent.h`, failing the command when regressions, missing proofs, crashes, or incomplete reports occur.
5. **Outputs identical verdict JSON from `ab --json` and `qnx_ab_compare` (MCP)** plus JUnit XML, GitHub Step Summary Markdown, and HTML reports; any CI job can gate on the exit code (the shipped GitHub Actions workflow is untested).
6. **Also in the box:** `init` (starter config), `build`, `test` with JUnit/HTML/Markdown reports, `bench` (microkernel IPC and latency), `watch` (re-run on save), `--tail` (pre-registered p95 rule), `--accel kvm`, `--arch aarch64le`, `--save-log` plus the steering replay page, `mcp --config` (drop-in agent config), a GitHub Action wrapper and a step-by-step `codelab/`. Every command and flag is listed in the README's Feature reference.

#### How It Uses QNX 8.0
`qnx-flow` integrates directly with QNX SDP 8.0 tooling and kernel APIs:
- **`qcc` & Toolchain:** Invokes GCC 12.2.0 `qcc` (`x86_64` verified end to end; `aarch64le` verified under QEMU TCG (emulated), smoke suite).
- **`mkqnximage`:** Builds bootable QEMU IFS images with custom `ifs_files.custom` and `ifs_start.custom` snippets, shutting down via `/proc/boot/shutdown -f -S reboot`.
- **QNX Neutrino Microkernel:** Runs a `SCHED_FIFO` priority-60 measurement thread pinned to CPU 0 and read back via `ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, ...)`, hands batches over `ChannelCreate`/`ConnectAttach`/`MsgSend`/`MsgReceive`/`MsgReply` to a priority-10 reporter (so printing stays out of the timed loop), and exposes `/dev/qnxflow` via `resmgr_attach`; the host fails the run unless `FIFO`/60, mask `0x1`, one `MsgSend` per case, and a working `/dev/qnxflow` are reported.
- **Microkernel Timing & Isolation APIs:** [`include/qnx_test.h`](include/qnx_test.h) and [`include/qnx_flow_agent.h`](include/qnx_flow_agent.h) query `SYSPAGE_ENTRY(qtime)->cycles_per_sec` and `ClockCycles()`, with `QNX_AB_CASE_HOOKS` running untimed setup/teardown around each call.

#### Evaluation
Pre-registered v1 (`22` cases × `40` pairs: `tp=10`, `tn=11`, `fp=0`, `fn=1` predicted tail miss; `eval/results.json`) and v2 (`18` cases × `200` pairs with `--tail`: `tp=8`, `tn=9`, `fp=0`, `fn=1` predicted `2%` tail miss; `eval/v2/results.json`) runs and raw serial logs are published under `eval/` for QEMU TCG (emulated). Note: v1's two priority-inversion cases timed the whole step, and cancelled the medium-priority load in the inheritance arm; they show the effect but overstate the ratio. v1 is published as run.

In the steer-by-wire priority-inversion demo (`examples/steer_by_wire_ab.c`, a composite of high-priority control and lower-priority diagnostics with a simulated CAN load), swapping `pthread_mutex_t` (`PTHREAD_PRIO_INHERIT`) for `sem_t` passes functional checks (`examples/steer_by_wire_functional.c`) but triggers a `12.96x` regression (`15.36 µs` vs `199.17 µs` QEMU (emulated), `p=1.41e-14`) in lock wait (`examples/logs/2026-11-27-tcg.log`). An earlier version of this demo timed the whole control step and skipped the simulated CAN load in the mutex arm (4.64×). It now times only the steering thread's lock wait, with the load running in both arms.

Under QEMU KVM (nested virtualisation) on a GCP `n2-standard-4` VM (two published runs at `fbad88c`: `eval/kvm/run1/`, `eval/kvm/run2/`), v1 scored `tp=10, tn=11, fp=0, fn=1` in both runs, while v2 scored `tp=8, tn=8, fp=1, fn=1` in run 1 (`git_commit` unknown from a `git archive` copy) and `tp=8, tn=9, fp=0, fn=1` in run 2. Run 1's false alarm is `v2_mem_8pct` (8% more bytes copied, labelled below threshold), which measured `1.102` in run 1 and `1.089` in run 2 (our interpretation: hardware caches likely make 8% more bytes cost roughly 9–10% more time, sitting on the 10% threshold). On the steer-by-wire demo, `steer_refactor_semaphore` measured `33.99x` (`4.29 µs` vs `145.85 µs`, QEMU KVM (nested virtualisation)) in run 1 and `31.77x` (`4.44 µs` vs `140.99 µs`, QEMU KVM (nested virtualisation)) in run 2 (with no emulation overhead, the ~4 µs base lock wait makes the lost inheritance stand out), and the fixed demo remained `PAR` in both runs.

#### Why this is not just a benchmark diff
Prior art:
- Google Benchmark `compare.py` (uses a Mann-Whitney U test);
- `cbdr` (https://github.com/asayers/cbdr);
- RMIT randomized multiple interleaved trials (https://arxiv.org/abs/2405.15610);
- CodSpeed (CI benchmark noise isolation).

qnx-flow adopts these methods.

What is new:
- Both versions run in **one QNX boot**, on a measurement thread whose `SCHED_FIFO` 60 and CPU 0 pin (`runmask=0x1`) are **read back from the kernel and checked by the host**, failing otherwise;
- It gates on an **RTOS-specific regression** (lost priority inheritance) that functional tests cannot see;
- **Pre-registered labels** (`eval/labels.jsonl`, `eval/v2/labels.jsonl`) with a published false-alarm bound and pre-predicted misses (`reg_tail_spike`, `v2_tail_2pct_3x`);
- [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files): Docker SDP environment and GitHub Actions for building QNX ports. **Difference:** `qnx-flow` runs tests **on the QNX kernel** and gates on timing regressions.

**Why not a fixed budget?**
A fixed budget has to sit above normal variation, so a slowdown smaller than that headroom passes while noisy unchanged code can still break it; comparing against the old code in the same boot makes the threshold relative (10%). [`docs/budget_compare.py`](docs/budget_compare.py) compares `qnx-flow` against a **fixed budget** set to the **slowest baseline** (arm A) sample of each case in each run, flagging arm B if its nearest-rank `p99` exceeds that limit:

| Run | Method | TP | TN | FP | FN |
|---|---|---:|---:|---:|---:|
| TCG (emulated) | fixed budget | 5 | 8 | 1 | 4 |
| TCG (emulated) | qnx-flow | 8 | 9 | 0 | 1 |
| KVM run 1 | fixed budget | 6 | 5 | 4 | 3 |
| KVM run 1 | qnx-flow | 8 | 8 | 1 | 1 |
| KVM run 2 | fixed budget | 6 | 8 | 1 | 3 |
| KVM run 2 | qnx-flow | 8 | 9 | 0 | 1 |

- **TCG (emulated) fixed-budget errors:** FP: `v2_ctl_identical_mem`; FN: `v2_cpu_12pct`, `v2_cpu_15pct`, `v2_cpu_20pct`, `v2_mem_15pct`
- **KVM run 1 fixed-budget errors:** FP: `v2_cpu_5pct`, `v2_ctl_identical_mem`, `v2_ctl_identical_noisy`, `v2_faster_cpu_15pct`; FN: `v2_cpu_12pct`, `v2_mem_15pct`, `v2_tail_20pct_2x`
- **KVM run 2 fixed-budget errors:** FP: `v2_ctl_identical_noisy`; FN: `v2_cpu_15pct`, `v2_mem_15pct`, `v2_tail_20pct_2x`

This comparison rule was **not pre-registered**: it was chosen after the runs as the tightest budget the baseline never breaks, and it was the only rule scored. An absolute fixed budget is for an absolute deadline guarantee, which `qnx-flow` does not replace — use both when a deadline exists.

#### How We Built It
`qnx-flow` is implemented with the Python 3 standard library only (zero third-party dependencies) alongside two header-only C libraries ([`include/qnx_test.h`](include/qnx_test.h) and [`include/qnx_flow_agent.h`](include/qnx_flow_agent.h)). It runs natively when `qcc` is on `PATH` or inside Docker (`qnx-dev`), returns the same JSON from `ab --json` and the `qnx_ab_compare` MCP tool over stdio, and lets any CI job gate on its exit code.

#### What's Next
Collecting physical hardware-in-the-loop timing on bare-metal targets and running the KVM gate in GitHub Actions following QNX's devblog *Setting up QNX build pipelines in open-source repositories* (2026-11-23).

---

### Built With
`qcc`, `mkqnximage`, `qnx-everywhere`, `qnx-sdp-8.0`, `neutrino-rtos`, `qemu`, `github-actions`, `model-context-protocol`, `mcp`, `c`, `python`

---

### Build & Run Instructions (Field: Build and run instructions)
```text
Target: QNX 8.0 (QNX Everywhere) running under headless QEMU (x86_64 and aarch64le TCG smoke)
Toolchain: QNX SDP 8.0 (qcc GCC 12.2.0)

Quick Start:
1. Clone the repository:
   git clone https://github.com/prats-2311/qnx-flow.git && cd qnx-flow

2. Provide a licensed local QNX SDP 8.0 installation at qnx/sdp800 (and qnx/dot-qnx),
   and build the Docker image from qnx/Dockerfile (or source qnxsdp-env.sh natively on Linux).

3. Run the smoke test and same-boot steer-by-wire demo (QEMU (emulated)):
   ./qnx-flow test --suite tests/smoke_all_pass.c
   ./qnx-flow ab --suite examples/steer_by_wire_ab.c

4. Run the host-side unit tests:
   python3 -m unittest discover -s tests/host

5. Any CI job on a runner with QNX SDP 8.0 installed and licensed can gate directly on the
   qnx-flow exit code (0 = pass/PAR, 1 = regression/failure). The shipped GitHub Actions
   workflow (action.yml) for self-hosted runners is untested.
```

---

### Evidence of QNX Use (Field 29222)
```text
The project integrates directly with QNX SDP 8.0 and Neutrino RTOS:
1. Target Cross-Compilation: src/compiler.py invokes QNX SDP 8.0 qcc (x86_64 verified end to end; aarch64le verified under QEMU TCG (emulated), smoke suite).
2. IFS Generation: src/image.py configures mkqnximage with custom ifs_files.custom and ifs_start.custom snippets.
3. Same-Boot Agent & IPC: include/qnx_flow_agent.h uses SCHED_FIFO prio 60, ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, ...) read-back to verify CPU 0 pinning (0x1), ChannelCreate/ConnectAttach/MsgSend/MsgReceive/MsgReply, and /dev/qnxflow resmgr_attach; tests/ipc_benchmark.c exercises MsgSend/MsgReply/MsgSendPulse.
4. Live Runtime Execution: ./qnx-flow ab and ./qnx-flow test boot QNX Neutrino 8.0 in headless QEMU, run /proc/boot/test_runner over serial stdio, and call /proc/boot/shutdown -f -S reboot.
```

---

### New vs Existing Project (Fields 29217 / 29218)
- **Is this a new project?** Yes. Newly created during the hackathon submission period (November 2, 2026 – December 15, 2026).

---

### AI Tools Disclosure (Field 29221)
**AI tools used:**
- **Claude Code (Anthropic):** code review, test design (test-first, mutation checks), evaluation design (pre-registered labels), independent reviews of claims and the pitch.
- **Antigravity (Google, Gemini models):** implementation of the CLI, the in-guest QNX agent, the demos and the docs, from written briefs.

I chose the problem, the scope and the approach, made the design decisions from the options the tools proposed, approved every brief, and required every result to be checked against real QNX runs. Every number comes from a committed log.
