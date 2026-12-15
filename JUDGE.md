# Judge Guide & Verification: `qnx-flow`

Welcome, QNX Hackathon Judges. This document points directly to the files and commands needed to inspect and run `qnx-flow`.

**Demo video (2:50):** https://youtu.be/AtsErFlF5T4

---

## QNX evidence in 30 seconds

Follow this 90-second path using the committed serial logs and pre-rendered reports:

1. **Raw QNX kernel & agent proof lines** (`examples/logs/2026-11-27-tcg.log`, lines 21–23):
   - Line 21: `[QNX-FLOW-AGENT] measure_policy=FIFO measure_prio=60 reporter_prio=10 runmask=0x1` (`SCHED_FIFO` priority `60`, reporter priority `10`, CPU 0 pinned)
   - Line 22: `[QNX-FLOW-AGENT] resmgr=/dev/qnxflow resmgr_read_ok=1` (`/dev/qnxflow` resource manager dispatch active)
   - Line 23: `[QNX-FLOW-AGENT] msgsend_batches=2 cps=1003554025` (`MsgSend` sample batches + `SYSPAGE_ENTRY(qtime)->cycles_per_sec`)
2. **Pre-rendered regression report** ([`examples/reports/steer_by_wire.txt`](examples/reports/steer_by_wire.txt)): shows `12.96x` `REGRESSION` (`steer_refactor_semaphore`, QEMU (emulated)), `AGENT CHECK: OK`, `OVERALL EXIT CODE: 1`. Re-render locally: `python3 examples/render_log.py examples/logs/2026-11-27-tcg.log`.
3. **Pre-rendered fixed report** ([`examples/reports/fixed.txt`](examples/reports/fixed.txt)): shows `PAR`, `AGENT CHECK: OK`, `OVERALL EXIT CODE: 0`. Re-render locally: `python3 examples/render_log.py examples/logs/fixed/2026-11-27-tcg.log`.
4. **In-guest C harness** ([`include/qnx_flow_agent.h`](include/qnx_flow_agent.h)): inspect the `SCHED_FIFO`, `_NTO_TCTL_RUNMASK`, `ChannelCreate`/`MsgSend`/`MsgReply`, `/dev/qnxflow` resource manager, `uname()`, and `ClockCycles()` agent implementation directly.
5. **Host verification suite**: run `python3 -m unittest discover -s tests/host` (no SDP or Docker required).

Re-running on QNX needs a licensed SDP 8.0 plus Docker (§ 1).

---

## 1. Verification Commands

Assuming Docker (`qnx-dev` built from [`qnx/Dockerfile`](qnx/Dockerfile)) and a licensed local QNX SDP 8.0 tree at `qnx/sdp800` (with credentials in `qnx/dot-qnx`), or a host with QNX SDP sourced on `PATH`:

```bash
# 1. Cross-compile, build IFS, boot QNX 8.0 in headless QEMU, and export JUnit XML:
./qnx-flow test --junit reports/junit.xml

# 2. Run the QNX microkernel IPC benchmark (MsgSend/MsgReply/MsgSendPulse — results are for local use; bench results are not published here):
./qnx-flow bench

# 3. Run the same-boot interleaved A/B smoke suite (1 PAR, 1 REGRESSION):
./qnx-flow ab --suite tests/live_ab_smoke.c

# 4. Run the steer-by-wire priority-inversion demo (simulated CAN burst, QEMU (emulated)):
./qnx-flow ab --suite examples/steer_by_wire_ab.c

# 5. Inspect Model Context Protocol (MCP) tool definitions over stdio:
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | ./qnx-flow mcp

# 6. Run host-side Python unit tests:
python3 -m unittest discover -s tests/host
```

`./qnx-flow test` compiles `tests/example_suite.c`, runs `mkqnximage`, boots `qemu-system-x86_64`, captures `[QNX-FLOW-REPORT-START]` ... `[QNX-FLOW-REPORT-END]` serial markers with `ClockCycles()` / QEMU (emulated) microsecond measurements, shuts down the guest cleanly, and writes `reports/junit.xml`. TCG timings on the M4 Max are labelled **QEMU (emulated)**, and KVM timings come from a GCP `n2-standard-4` VM with nested virtualisation, labelled **QEMU KVM (nested virtualisation)**.

---

## 2. Same-Boot A/B Agent Architecture

[`include/qnx_flow_agent.h`](include/qnx_flow_agent.h) runs baseline (A) and candidate (B) inside one QNX boot using native Neutrino primitives:

1. **Measurement thread:** `PTHREAD_EXPLICIT_SCHED`, `SCHED_FIFO` priority `60`, pinned to CPU 0 and read back from the kernel via `ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, ...)`. Runs one discarded warm-up pair and interleaved AB / BA pairs timed with `ClockCycles()`; printing stays out of the timed loop, and `QNX_AB_CASE_HOOKS` runs untimed setup/teardown around each call. Reads back actual policy and priority via `pthread_getschedparam()`.
2. **Message passing:** `ChannelCreate` / `ConnectAttach` / `MsgSend` / `MsgReceive` / `MsgReply` hands raw sample batches from the measurement thread to a lower-priority reporter thread (`priority 10`) that prints `[QNX-FLOW-AB-SAMPLES]`.
3. **Resource manager:** Dispatch thread attaches `/dev/qnxflow` (`resmgr_attach` with `_RESMGR_FLAG_SELF` plus `iofunc`) exposing live status text; `qnx_flow_run` reads `/dev/qnxflow` back after the run and emits `resmgr_read_ok=1`.
4. **Host-side verdict & proof check:** [`src/abharness.py`](src/abharness.py) computes two-sided Mann-Whitney U median verdicts (`threshold = 0.10`, `alpha = 0.01`, `min_n = 10`) and, when `--tail` is set, exact binomial `p95` tail verdicts (`q = 0.95`, `tail_threshold = 0.25`, `tail_alpha = 0.01`, `tail_min_n = 100`). [`src/agentcheck.py`](src/agentcheck.py) fails the run unless the agent reports `FIFO`/`60`, mask `0x1`, one `MsgSend` per case, and a working `/dev/qnxflow`. Same JSON is returned from `ab --json` and the `qnx_ab_compare` MCP tool; any CI job can gate on the exit code, and `--save-log` writes `<path>.env.json` recording `arch`, `accel`, sanitized `qemu_argv`, and `git_commit` at run time (the shipped GitHub Actions workflow is untested).

---

## 3. Steer-by-Wire Priority-Inversion Demo

[`examples/steer_by_wire_ab.c`](examples/steer_by_wire_ab.c) demonstrates a priority-inversion regression caught in one boot on CPU 0 (`_NTO_TCTL_RUNMASK` = `0x1`, **simulated** CAN burst — no physical CAN bus). Recorded log: [`examples/logs/2026-11-27-tcg.log`](examples/logs/2026-11-27-tcg.log), generated via `python3 examples/demo_summary.py examples/logs/2026-11-27-tcg.log`:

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

With the default QNX `pthread_mutex_t` (`PTHREAD_PRIO_INHERIT`), the priority-10 diagnostics logger is boosted above the priority-30 simulated CAN burst (`PAR`). Replacing the mutex with a `sem_t` disables priority inheritance, so the simulated CAN burst preempts the logger and blocks priority-60 steering control (`REGRESSION`, exits `1`). An earlier version of this demo timed the whole control step and skipped the simulated CAN load in the mutex arm (4.64×). It now times only the steering thread's lock wait, with the load running in both arms. Supporting assets: [`examples/steer_by_wire_functional.c`](examples/steer_by_wire_functional.c) (log [`examples/logs/functional/2026-11-27-tcg.log`](examples/logs/functional/2026-11-27-tcg.log)) and [`examples/steer_by_wire_fixed_ab.c`](examples/steer_by_wire_fixed_ab.c) (log [`examples/logs/fixed/2026-11-27-tcg.log`](examples/logs/fixed/2026-11-27-tcg.log)).

---

## 4. Criteria Evidence Map

| Judging Criterion | What the Rules Ask | Where to Verify in Repository | Evidence / Call Sites |
|---|---|---|---|
| **1. Technological Implementation (Tie-Breaker)** | "Does the code reflect real engineering effort and a working, non-trivial implementation that genuinely builds for or runs on QNX?" | - [`src/compiler.py`](src/compiler.py)<br>- [`src/image.py`](src/image.py)<br>- [`include/qnx_flow_agent.h`](include/qnx_flow_agent.h)<br>- [`src/runner.py`](src/runner.py) | - Cross-compiles with QNX SDP 8.0 `qcc` (`x86_64` verified end to end; `aarch64le` verified under QEMU TCG (emulated), smoke suite)<br>- In-guest agent uses `SCHED_FIFO` + `_NTO_TCTL_RUNMASK_GET_AND_SET` read-back (`0x1`), `ChannelCreate`/`MsgSend`/`MsgReceive`/`MsgReply`, `QNX_AB_CASE_HOOKS`, and `/dev/qnxflow` `resmgr_attach`<br>- Synthesizes bootable `ifs.bin` with `mkqnximage` and shuts down via `/proc/boot/shutdown -f -S reboot` |
| **2. Design** | "Does the project deliver a complete, coherent product experience not just a technical proof of concept?" | - [`qnx-flow`](qnx-flow)<br>- [`src/cli.py`](src/cli.py)<br>- [`src/reporter.py`](src/reporter.py) | - Single CLI entrypoint (`init`, `build`, `test`, `bench`, `ab`, `watch`, `mcp`) plus same JSON from `ab --json` and MCP `qnx_ab_compare`<br>- Outputs readable `A (old)` / `B (new)` A/B tables, JUnit XML, GitHub Step Summary Markdown, and standalone HTML<br>- Any CI job can gate on the exit code; the shipped GitHub Actions workflow (`action.yml`) is untested |
| **3. Potential Impact** | "Credible, specific case for solving a real problem in a market QNX serves... and why a real-time foundation like QNX is the right choice" | - [`README.md`](README.md) (`## Who needs this`)<br>- [`examples/steer_by_wire_ab.c`](examples/steer_by_wire_ab.c)<br>- [`eval/v2/results.json`](eval/v2/results.json) | - QNX runs "the systems people bet their lives on, from medical devices and factory floors to trains, robots, and more than 275 million vehicles" ([qnx.devpost.com](https://qnx.devpost.com/)); steer-by-wire and ADAS controllers share state between high-priority control and lower-priority diagnostics (demo is a composite with a simulated CAN load)<br>- Same priority-inversion bug class hit Mars Pathfinder (July 1997, running **VxWorks**, not a QNX incident; fixed by enabling priority inheritance — [Glenn Reeves, JPL](https://www.cs.unc.edu/~anderson/teach/comp790/papers/mars_pathfinder_long_version.html))<br>- Default QNX `pthread_mutex_t` inherits priority, whereas swapping it for an ownerless `sem_t` passes functional checks and only surfaces in timing (`12.96x` lock-wait regression, QEMU (emulated))<br>- One command, one exit code: any CI job running Docker with a licensed SDP can gate on it (shipped GitHub Actions workflow is untested) |
| **4. Innovation & AI Creativity** | "Creative, non-obvious use of QNX... genuine understanding of problem space" | - [`src/mcp_server.py`](src/mcp_server.py)<br>- [`codelab/README.md`](codelab/README.md) | - Native stdio Model Context Protocol (MCP) server exposing `qnx_build`, `qnx_run_tests`, `qnx_benchmark_latency`, `qnx_ab_compare`, and `qnx_system_info` to AI coding assistants |

---

## 5. Pre-Registered Evaluation Results

**Environment:** TCG runs use `QEMU TCG (emulated)` on `Apple M4 Max (Darwin 27.2.0 arm64)` (`QEMU emulator version 6.2.0 (Debian 1:6.2+dfsg-2ubuntu6.31)`, QNX SDP `8.0.0.00141T202311271501L`) and are labelled **QEMU (emulated)**; KVM runs come from a GCP `n2-standard-4` VM with nested virtualisation and are labelled **QEMU KVM (nested virtualisation)**.

### v1 Suite (22 cases × 40 pairs) — Caveat
Pre-registration: [`eval/PREREGISTRATION.md`](eval/PREREGISTRATION.md) · Labels: [`eval/labels.jsonl`](eval/labels.jsonl) · Raw serial log: [`eval/logs/2026-11-27-qemu-tcg.log`](eval/logs/2026-11-27-qemu-tcg.log) · Scored output: [`eval/results.json`](eval/results.json).
- **Scores:** `tp=10`, `tn=11`, `fp=0`, `fn=1`, `missing=0`, `catch_rate_pct=90.9%`, `false_alarm_rate_pct=0.0%`, `agent_failures=[]`. Expected miss: `reg_tail_spike` (`PAR`, `median_ratio=0.992`).
- **v1 Caveat:** Three v1 catches (`reg_malloc_in_loop`, `reg_kernel_call_per_item`, `reg_log_formatting`) had near-empty baselines (~167–292 cycles, giving ~179x to ~823x effects, i.e. 180x–1,100x scale), and the hardest v1 catch was `+25%` (`reg_cpu_25pct`). See v2 below for near-threshold sensitivity and tail testing.

### v2 Suite (18 cases × 200 pairs, with `--tail`)
Pre-registration: [`eval/v2/PREREGISTRATION.md`](eval/v2/PREREGISTRATION.md) · Labels: [`eval/v2/labels.jsonl`](eval/v2/labels.jsonl) · Suite: [`eval/v2/seeded_cases.c`](eval/v2/seeded_cases.c) · Raw serial log: [`eval/v2/logs/2026-11-27-tcg.log`](eval/v2/logs/2026-11-27-tcg.log) ([sidecar](eval/v2/logs/2026-11-27-tcg.log.env.json)) · Scored output: [`eval/v2/results.json`](eval/v2/results.json) (scored via `eval/run_eval.py --prereg`).

- **Scores (`eval/v2/results.json`):** `tp=8`, `tn=9`, `fp=0`, `fn=1`, `missing=0`, `catch_rate_pct=88.9%`, `false_alarm_rate_pct=0.0%`, `agent_failures=[]`.
- **`v2_cpu_12pct`:** Flagged (`REGRESSION`, median ratio `1.12x`, `p=9.87e-43`) at `n=200` on the shared ~60k-cycle CPU baseline.
- **`v2_tail_2pct_3x` (expected miss):** Scored `PAR` (median `0.99x`, tail ratio `0.97x`), matching the pre-registered limit that spikes in 2% of calls sit below `p95` (`q=0.95`). Both 10% and 20% tail spikes (`v2_tail_10pct_3x`, `v2_tail_20pct_2x`) were caught while `v2_ctl_tail_both` stayed `PAR`.

Generated from `eval/v2/results.json` by [`eval/table.py`](eval/table.py):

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

## 6. Why this is not just a benchmark diff

Prior art in statistical benchmark comparison and CI gating:
- Google Benchmark [`compare.py`](https://github.com/google/benchmark/blob/main/docs/tools.md) (uses a Mann-Whitney U test);
- [`cbdr`](https://github.com/asayers/cbdr);
- RMIT randomized multiple interleaved trials ([arXiv:2405.15610](https://arxiv.org/abs/2405.15610));
- [CodSpeed](https://codspeed.io/) (CI benchmark noise isolation).

qnx-flow adopts these methods.

What is new here. A timing number means nothing unless the OS proves how it ran:
- Both versions run inside **one QNX boot**, on a measurement thread whose `SCHED_FIFO` priority `60` and CPU 0 pin (`runmask=0x1`) are **read back from the kernel and checked by the host**, and the run fails otherwise;
- It gates on an **RTOS-specific regression** (lost priority inheritance) that functional tests cannot see;
- **Pre-registered labels** (`eval/labels.jsonl`, `eval/v2/labels.jsonl`) with a published false-alarm bound and pre-predicted misses (`reg_tail_spike` in v1, `v2_tail_2pct_3x` in v2).
- [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files): Docker SDP environment and GitHub Actions for building QNX ports. **Difference:** `qnx-flow` runs tests **on the QNX kernel** and gates on timing regressions.

**Why not a fixed budget?**
A fixed limit asks "is it under X?". `qnx-flow` asks "is it slower than before?".
A fixed budget has to sit above normal run-to-run variation, so a slowdown smaller than that headroom passes while noisy unchanged code can still break it; comparing against the old code in the same boot makes the threshold relative (10%). To illustrate on the committed 18-case v2 dataset, [`docs/budget_compare.py`](docs/budget_compare.py) scores a **fixed budget** set to the **slowest baseline** (arm A) sample of each case in each run (the tightest limit the unchanged code itself never breaks), flagging arm B whenever its nearest-rank `p99` (`sorted(B)[min(n-1, floor(0.99*n))]`) exceeds that limit:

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

This comparison rule was **not pre-registered**: it was chosen after the runs as the tightest budget the baseline never breaks, and it was the only rule scored. An absolute fixed budget is for enforcing a hard deadline guarantee, which `qnx-flow` does not replace — use both when a deadline exists.

---

## 7. Honest Limits & Known Scope

- **Virtualised Execution Scope:** TCG timings on the M4 Max are labelled **QEMU (emulated)**, subject to software-emulation overhead and host scheduler jitter. **The KVM runs are nested virtualisation on a cloud VM (GCP `n2-standard-4`), not bare metal**, labelled **QEMU KVM (nested virtualisation)**. Real bare-metal hardware timing has not been run yet.
- **Run 1 Provenance:** **Run 1's `git_commit` is unknown** because it executed from a `git archive` copy of `fbad88c`, while run 2 executed from a clone and records `fbad88c`.
- **Two KVM Runs Only:** **There are 2 KVM runs.** Variance across runs is visible (`v2_mem_8pct`: `1.102` in run 1 vs `1.089` in run 2), not characterised.
- **v1 Priority-Inversion Measurement:** v1's two priority-inversion cases timed the whole step, and cancelled the medium-priority load in the inheritance arm; they show the effect but overstate the ratio. v1 is published as run.
- **Target Architecture Scope:** `x86_64` verified end to end (full suites + v1/v2 eval + demo); `aarch64le`: TCG only (smoke suite verified with `qemu-system-aarch64 -machine virt -cpu cortex-a57`; Apple Silicon HVF is not supported yet; see [`spikes/hvf-aarch64.md`](spikes/hvf-aarch64.md)), and KVM is `x86_64`-only in `qnx-flow`.
- **Rare-Tail Boundary:** With `--tail` at `q=0.95`, tail spikes occurring in fewer than 5% of calls (e.g., `v2_tail_2pct_3x` at 2%) do not move the 95th percentile and are missed.
- **Simulated CAN Burst in Demo:** [`examples/steer_by_wire_ab.c`](examples/steer_by_wire_ab.c) uses a priority-30 CPU spin to simulate a CAN burst; no physical CAN hardware bus is attached.
- **Timing-Inferred Inheritance:** Inheritance is inferred from timing; no kernel trace (tracelogger) is captured.
- **Pathfinder Reference Scope:** Pathfinder is cited as the bug class, not as a QNX incident.
- **CI Runner Requirement:** CI execution requires a self-hosted runner with QNX SDP 8.0 installed and licensed (the same approach used by `qnx-ports/build-files`); hosted `ubuntu-latest` runners do not have QNX SDP binaries or licences.
- **Telemetry Transport:** Telemetry uses COM1 virtual serial (`-serial stdio`) rather than a virtual NIC / SSH daemon to avoid host TAP/TUN networking privileges.
- **Redistribution Compliance:** In accordance with the QNX Everywhere non-commercial EULA, proprietary QNX SDP binaries and headers are not bundled in git and must be provided locally via `sdp_path` (`qnx/sdp800`).
