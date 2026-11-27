# Codelab: Automating QNX Neutrino 8.0 Testing & Self-Hosted GitHub Actions CI

**Author:** Prateek Srivastava
**Target Platform:** QNX Software Development Platform (SDP) 8.0 / QNX Everywhere
**Category:** Best Codelab / Tutorial (Bonus Prize Target)

---

## 1. Overview & Objectives

In safety-critical embedded projects, automated test execution and timing regression checks belong in the same CI loop as host code. In this codelab, you will learn how to:
1. Write a C test suite for **QNX Neutrino RTOS 8.0** using `ClockCycles()` and `SYSPAGE_ENTRY(qtime)`.
2. Cross-compile with `qcc` and synthesize an Image File System (**IFS**) using `mkqnximage`.
3. Boot a headless QNX 8.0 virtual machine under **QEMU** without manual interactive prompts.
4. Export JUnit XML, Markdown, and HTML reports from parsed serial output.
5. Wire the workflow into a **self-hosted GitHub Actions** runner with QNX SDP 8.0 installed and licensed.

---

## 2. Prerequisites

- A GitHub repository containing your QNX project source code.
- Basic familiarity with C and POSIX / QNX APIs.
- Docker (Linux, macOS, or Windows) with a local `qnx-dev` image built from `qnx/Dockerfile`, **or** a Linux/Windows host with QNX SDP 8.0 sourced on `PATH`.
- A licensed **QNX Everywhere** / QNX SDP 8.0 installation (accessible at [qnx.software](https://qnx.software)).

---

## 3. Step 1: Writing a QNX Real-Time Test

QNX Neutrino exposes a cycle-level hardware counter via `ClockCycles()` and the clock rate via `SYSPAGE_ENTRY(qtime)->cycles_per_sec`.

Create a file named `tests/my_realtime_test.c`:

```c
#include <stdio.h>
#include <sys/neutrino.h>
#include "qnx_test.h"

/* Critical function: budget checked against QEMU (emulated) elapsed microseconds */
static const char *test_sensor_processing(void) {
    volatile int checksum = 0;
    for (int i = 0; i < 2000; i++) {
        checksum ^= (i * 33);
    }
    QNX_ASSERT(checksum != 0, "Checksum calculation failed");
    return NULL; /* PASS */
}

int main(void) {
    qnx_test_suite_t suite;
    qnx_test_init_suite(&suite);

    qnx_test_begin_report();

    /* Assert that test_sensor_processing completes within 150.0 microseconds */
    QNX_RUN_TEST(&suite, test_sensor_processing, 150.0);

    qnx_test_end_report(&suite);

    return (suite.failed == 0) ? 0 : 1;
}
```

### How Timing Assertion Works
`qnx_test.h` queries `SYSPAGE_ENTRY(qtime)->cycles_per_sec` to obtain the timer frequency, reads `ClockCycles()` before and after the test function, and converts elapsed cycles to microseconds. Note that when executed inside QEMU, measurements reflect QEMU (emulated) timing rather than bare-metal hardware latency.

---

## 4. Step 2: Configuring `qnx-flow`

Create a `qnx-flow.json` file in your repository root (or run `./qnx-flow init`):

```json
{
  "project_name": "motor-controller",
  "target_arch": "x86_64",
  "sdp_path": "qnx/sdp800",
  "docker_image": "qnx-dev",
  "timeout_sec": 25,
  "cflags": ["-O2", "-Wall", "-Iinclude"],
  "tests": ["tests/my_realtime_test.c"]
}
```

---

## 5. Step 3: Running Tests Locally

Run the pipeline from your terminal:

```bash
./qnx-flow test --junit reports/junit.xml
```

`qnx-flow` will:
1. Cross-compile the binary with `qcc` targeting `x86_64` QNX Neutrino.
2. Package the IFS image with `mkqnximage` and custom snippets (`ifs_files.custom`, `ifs_start.custom`).
3. Boot headless `qemu-system-x86_64`, parse `[QNX-FLOW-REPORT-START]` ... `[QNX-FLOW-REPORT-END]` lines over serial stdio, and print a summary table:

```text
====================================================================
                  QNX 8.0 TEST & BENCHMARK REPORT
====================================================================
 TEST NAME                        | STATUS   | CYCLES     | LATENCY
--------------------------------------------------------------------
 test_sensor_processing           | PASS     | <cycles>   | <us> µs
--------------------------------------------------------------------
 OVERALL: ALL 1 TESTS PASSED
====================================================================
```

---

## 6. Step 4: Adding a Self-Hosted GitHub Actions CI Workflow

Because QNX SDP 8.0 binaries and licences are proprietary and not present on GitHub's hosted `ubuntu-latest` runners, CI requires a **self-hosted runner with QNX SDP 8.0 installed and licensed** (the same way [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files) sets up its runner environment).

Create `.github/workflows/qnx-ci.yml`:

```yaml
name: QNX 8.0 Real-Time CI Verification

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  qnx-verify:
    runs-on: self-hosted

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Execute QNX Flow Test Harness
        uses: ./
        with:
          config: 'qnx-flow.json'
          junit-report: 'reports/junit.xml'

      - name: Publish Test Results
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: qnx-junit-report
          path: reports/junit.xml
```

When a change fails a test, exceeds its timing budget, crashes the guest process, or times out before printing `[QNX-FLOW-REPORT-END]`, the workflow exits non-zero and blocks merge.

---

## 7. Related Work & Next Steps

- **Related work:** [`qnx-ports/build-files`](https://github.com/qnx-ports/build-files) provides a Docker SDP environment and GitHub Actions for building QNX ports. `qnx-flow` differs by running tests **on the QNX kernel** and gating on timing regressions.
- **Evaluation:** An honest, pre-registered evaluation is being built; results will be published from `eval/` with the raw QNX serial logs.
- **Next steps:** Expand your suite with QNX IPC message-passing tests (`MsgSend`, `MsgReceive`) as shown in `tests/ipc_benchmark.c`.
