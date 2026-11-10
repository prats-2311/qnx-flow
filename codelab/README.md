# Codelab: Automating QNX Neutrino 8.0 CI/CD & Real-Time Verification in GitHub Actions

**Author:** Prateek Srivastava  
**Target Platform:** QNX Software Development Platform (SDP) 8.0 / QNX Everywhere  
**Category:** Best Codelab / Tutorial (Bonus Prize Target)  
**Time to Complete:** ~25 minutes  

---

## 1. Overview & Objectives

In safety-critical systems (automotive SDVs, surgical robotics, industrial automation), real-time determinism is not an optional optimization—it is a functional safety requirement. While modern cloud development teams rely on Continuous Integration (CI) and fast pull request feedback loops, embedded RTOS development has historically remained locked behind manual bench hardware, GUI-heavy IDEs, and brittle deployment scripts.

In this codelab, you will learn how to:
1. Cross-compile C/C++ applications for **QNX Neutrino RTOS 8.0** using `qcc` in a containerized environment.
2. Synthesize an in-memory Image File System (**IFS**) image using QNX `mkifs` and `mkqnximage`.
3. Boot a headless QNX 8.0 virtual machine under **QEMU** without manual interactive prompts.
4. Execute real-time test suites that assert hard microsecond deadlines using QNX `ClockCycles()`.
5. Integrate the entire workflow into **GitHub Actions** with standard JUnit test reports and automated pull request gates.

---

## 2. Prerequisites

- A GitHub repository containing your QNX project source code.
- Basic familiarity with C and POSIX APIs.
- A workstation with Docker (Linux, macOS with Apple Silicon, or Windows).
- A free **QNX Everywhere** license (accessible at [qnx.software](https://qnx.software)).

---

## 3. Step 1: Writing a QNX Real-Time Test

QNX Neutrino is a true microkernel operating system. Unlike generic Linux distributions where timing jitter is unpredictable without PREEMPT_RT patches, QNX provides cycle-accurate timing interfaces through the system page.

Create a file named `tests/my_realtime_test.c`:

```c
#include <stdio.h>
#include <sys/neutrino.h>
#include "qnx_test.h"

/* Critical function: Must complete within 150 microseconds */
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
`qnx_test.h` queries `SYSPAGE_ENTRY(qtime)->cycles_per_sec` to obtain the processor's exact frequency. It sandwiches the test invocation between calls to `ClockCycles()`. If elapsed microseconds exceed the budget (e.g., `150.0 µs`), the test fails automatically.

---

## 4. Step 2: Configuring `qnx-flow`

Create a `qnx-flow.json` file in your repository root:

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

Run the complete pipeline from your terminal with a single command:

```bash
./qnx-flow test --junit reports/junit.xml
```

You will see:
1. `qcc` cross-compiling the binary targeting `x86_64` QNX Neutrino.
2. `mkqnximage` packaging the IFS image.
3. Headless QEMU booting and outputting a rich terminal summary:

```text
====================================================================
                  QNX 8.0 TEST & BENCHMARK REPORT                   
====================================================================
 TEST NAME                        | STATUS   | CYCLES     | LATENCY 
--------------------------------------------------------------------
 test_sensor_processing           | PASS     | 84,210     | 84.72 µs
--------------------------------------------------------------------
 OVERALL: ALL 1 TESTS PASSED
====================================================================
```

---

## 6. Step 4: Adding the GitHub Actions CI Workflow

Now, automate this check on every commit and pull request. Create `.github/workflows/qnx-ci.yml`:

```yaml
name: QNX 8.0 Real-Time CI Verification

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  qnx-verify:
    runs-on: ubuntu-latest

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Execute QNX Flow Test Harness
        uses: prateeksrivastava/qnx-flow@v1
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

When an engineer introduces an unoptimized loop or a priority inversion that exceeds your microsecond budget, GitHub Actions will catch it before the code ever merges to `main`.

---

## 7. Conclusion & Next Steps

You now have a modern, automated DevSecOps pipeline for QNX Neutrino RTOS 8.0. You can:
- Add hardware-in-the-loop (HIL) targets using the Raspberry Pi 4/5 `aarch64le` architecture.
- Expand your suite with QNX IPC message-passing tests (`MsgSend`, `MsgReceive`).
- Monitor cycle-accurate latency regressions continuously across team branches.

