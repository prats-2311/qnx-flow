# Codelab: Same-Boot A/B Timing Gates on QNX Neutrino 8.0

Learn how to run QNX Neutrino 8.0 tests in headless QEMU, catch microarchitectural and priority-inversion timing regressions in a single boot with `qnx-flow ab`, and wire the exit code into CI.

All timings shown in this codelab were executed under **QEMU (emulated)** (`QEMU TCG (emulated)`) and represent emulated execution rather than bare-metal hardware determinism.

---

## Step 1: Set up Docker, QNX SDP 8.0, and the `qnx-dev` image

You need:
- Docker Desktop (macOS/Windows) or Docker Engine (Linux) running locally.
- A licensed QNX SDP 8.0 tree (`sdp800`) and credentials directory (`dot-qnx`), which are excluded from git under the QNX Everywhere licence. On a clean clone, symlink or copy them into `qnx/`:

```bash
ln -s /path/to/qnx/sdp800 qnx/sdp800
ln -s /path/to/qnx/dot-qnx qnx/dot-qnx
```

Verify Docker and build the `qnx-dev` container image (includes `qemu-system-x86_64` and `qemu-system-arm`):

```bash
docker version
docker build --platform linux/amd64 -t qnx-dev qnx/
```

Check available host configuration and CLI flags:

```bash
./qnx-flow ab --help
```

---

## Step 2: Run the QNX 8.0 smoke test

Run the bundled smoke test to verify cross-compilation (`qcc`), IFS image assembly (`mkqnximage`), headless QEMU boot (`qemu-system-x86_64`), serial marker parsing, and clean guest shutdown (`/proc/boot/shutdown -f -S reboot`):

```bash
./qnx-flow test --suite tests/smoke_all_pass.c
```

Actual captured output (QEMU (emulated)):

```text
[qnx-flow] Step 1/3: Cross-compiling tests/smoke_all_pass.c (QNX 8.0 x86_64)...
[qnx-flow] Step 2/3: Synthesizing QNX IFS boot image...
[qnx-flow] Step 3/3: Booting headless QEMU & executing tests...

====================================================================
                  QNX 8.0 TEST & BENCHMARK REPORT
====================================================================
 TEST NAME                        | STATUS   | CYCLES     | LATENCY
--------------------------------------------------------------------
 test_smoke_pid                   | PASS     | 84,458     | 85.04 µs
--------------------------------------------------------------------
 OVERALL: ALL 1 TESTS PASSED
====================================================================
```

---

## Step 3: Write a two-function A/B case with `QNX_AB_CASE`

Create `tests/my_ab_case.c` using [`include/qnx_flow_agent.h`](../include/qnx_flow_agent.h). The agent spawns a `SCHED_FIFO` priority-60 measurement thread pinned to CPU 0 (`_NTO_TCTL_RUNMASK` = `0x1`), runs one discarded warm-up pair plus 40 interleaved AB / BA pairs using `ClockCycles()`, and sends batches over `MsgSend` to a priority-10 reporter thread:

```c
#include <stdint.h>
#include "qnx_flow_agent.h"

static volatile uint32_t g_sink = 0;

static void __attribute__((noinline)) work_loop(int iters) {
    volatile uint32_t acc = 0x13572468u;
    for (int i = 0; i < iters; i++) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
    }
    g_sink = acc;
}

static void fn_base(void)   { work_loop(20000); }
static void fn_slower(void) { work_loop(25000); } /* +25% iterations */

int main(void) {
    qnx_flow_suite_t s;
    qnx_flow_init(&s);
    QNX_AB_CASE(&s, my_par_control, fn_base, fn_base,   40);
    QNX_AB_CASE(&s, my_regression,  fn_base, fn_slower, 40);
    return qnx_flow_run(&s);
}
```

Run it with `qnx-flow ab`:

```bash
./qnx-flow ab --suite tests/my_ab_case.c
```

Actual captured output (QEMU (emulated), exits `1` due to `my_regression`):

```text
============================================================================================
                     QNX-FLOW SAME-BOOT A/B REGRESSION REPORT
============================================================================================
 CASE                         | MEDIAN A (µs)  | MEDIAN B (µs)  | RATIO   | P-VALUE   | VERDICT
--------------------------------------------------------------------------------------------
 my_par_control               | 61.93          | 61.91          | 1.00x   | 6.40e-01  | PAR
 my_regression                | 61.40          | 77.41          | 1.26x   | 1.36e-11  | REGRESSION
--------------------------------------------------------------------------------------------
 AGENT CHECK: OK (policy=FIFO prio=60 reporter=10 runmask=0x1 resmgr=/dev/qnxflow batches=2)
 OVERALL EXIT CODE: 1
============================================================================================
```

(To run the smoke A/B suite targeting ARM64 under QEMU TCG emulation, pass `./qnx-flow ab --suite tests/live_ab_smoke.c --arch aarch64le`.)

---

## Step 4: Run the steer-by-wire demo and read the verdict table

[`examples/steer_by_wire_ab.c`](../examples/steer_by_wire_ab.c) demonstrates a real-time priority-inversion bug pinned to CPU 0 (`_NTO_TCTL_RUNMASK` = `0x1`):
- **Priority 60 (measured):** steering control reads/updates shared torque state.
- **Priority 10 (low):** diagnostics logger holds the torque lock across its snapshot.
- **Priority 30 (medium):** **simulated CAN burst** load (no physical CAN bus).

```bash
./qnx-flow ab --suite examples/steer_by_wire_ab.c
```

Actual captured output (QEMU (emulated)):

```text
============================================================================================
                     QNX-FLOW SAME-BOOT A/B REGRESSION REPORT
============================================================================================
 CASE                         | MEDIAN A (µs)  | MEDIAN B (µs)  | RATIO   | P-VALUE   | VERDICT
--------------------------------------------------------------------------------------------
 steer_ctl_same               | 54.89          | 54.93          | 1.00x   | 8.44e-01  | PAR
 steer_refactor_semaphore     | 58.33          | 271.53         | 4.66x   | 2.52e-13  | REGRESSION
--------------------------------------------------------------------------------------------
 AGENT CHECK: OK (policy=FIFO prio=60 reporter=10 runmask=0x1 resmgr=/dev/qnxflow batches=2)
 OVERALL EXIT CODE: 1
============================================================================================
```

Why the two verdicts differ:
- **`steer_ctl_same` (`PAR`):** Baseline and candidate both protect shared torque state with a default QNX `pthread_mutex_t` (`PTHREAD_PRIO_INHERIT`). When priority-60 steering blocks on the mutex, QNX boosts the priority-10 logger above the priority-30 simulated CAN burst so the logger unlocks immediately.
- **`steer_refactor_semaphore` (`REGRESSION`):** Swapping the mutex for an unnamed `sem_t` drops priority inheritance (semaphores have no owner). The priority-30 simulated CAN burst preempts the priority-10 logger while it holds the semaphore, blocking priority-60 steering across the burst.

---

## Step 5: Use the exit code as a merge gate

`qnx-flow ab` exits `0` only if every case is `PAR` or `FASTER`, QEMU exits `0` with `[QNX-FLOW-REPORT-END]`, no kernel crash occurred, and `agent_failures` is empty. It exits `1` on any `REGRESSION`, `INSUFFICIENT`, or agent proof failure:

```bash
./qnx-flow ab --suite examples/steer_by_wire_ab.c --json reports/demo_ab.json
```

Inspect `reports/demo_ab.json` for `verdicts`, `agent`, `agent_failures`, and `exit_code`.

### Optional CI workflow snippet (**untested**)

Note: The self-hosted GitHub Actions workflow below is **untested** and requires a self-hosted Linux runner with QNX SDP 8.0 installed and licensed:

```yaml
name: QNX 8.0 Timing Gate (untested)
on: [push, pull_request]
jobs:
  qnx-ab:
    runs-on: self-hosted
    steps:
      - uses: actions/checkout@v4
      - run: ./qnx-flow test --suite tests/smoke_all_pass.c --junit reports/junit.xml
```

---

## Step 6: Check worst-case tail latency with `--tail` (optional)

Median comparisons miss rare tail spikes (`<50%` of calls). Create `tests/my_tail_case.c` with 120 interleaved pairs (exceeding `min_n=100` required by the tail rule) where every 10th candidate call does 3x work:

```c
#include <stdint.h>
#include "qnx_flow_agent.h"

static volatile uint32_t g_sink = 0;
static int g_calls = 0;

static void __attribute__((noinline)) cpu_work(int iters) {
    volatile uint32_t acc = 0x13572468u;
    for (int i = 0; i < iters; i++) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
    }
    g_sink = acc;
}

static void tail_base(void) { cpu_work(20000); }
static void tail_spike_10pct(void) {
    g_calls++;
    cpu_work((g_calls % 10 == 0) ? 60000 : 20000);
}

int main(void) {
    qnx_flow_suite_t s;
    qnx_flow_init(&s);
    QNX_AB_CASE(&s, my_tail_10pct, tail_base, tail_spike_10pct, 120);
    return qnx_flow_run(&s);
}
```

Run with `--tail` (`q=0.95`, `threshold=0.25`, `alpha=0.01`, `min_n=100`):

```bash
./qnx-flow ab --suite tests/my_tail_case.c --tail
```

Actual captured output (QEMU (emulated), median stays near `1.02x` while the p95 `TAIL RATIO` reaches `2.53x` `TAIL_REGRESSION`, flipping the combined verdict to `REGRESSION` and exiting `1`):

```text
==================================================================================================================
                     QNX-FLOW SAME-BOOT A/B REGRESSION REPORT
==================================================================================================================
 CASE                     | MEDIAN A (µs) | MEDIAN B (µs) | RATIO   | P-VALUE   | TAIL RATIO | TAIL            | VERDICT
------------------------------------------------------------------------------------------------------------------
 my_tail_10pct            | 63.95         | 65.00         | 1.02x   | 1.01e-01  | 2.53x      | TAIL_REGRESSION | REGRESSION
------------------------------------------------------------------------------------------------------------------
 AGENT CHECK: OK (policy=FIFO prio=60 reporter=10 runmask=0x1 resmgr=/dev/qnxflow batches=1)
 OVERALL EXIT CODE: 1
==================================================================================================================
```
