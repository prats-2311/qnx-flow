# Devpost Submission Package: `qnx-flow`

Copy and paste these exact fields into the Devpost submission form at [qnx.devpost.com](https://qnx.devpost.com).

---

### Project Title
`qnx-flow`

### Tagline
One-command local testing and automated headless CI/CD for QNX Neutrino 8.0.

### Selected Category
**Developer Tooling & Host Tools**

### Bonus Category
**Best Codelab / Tutorial**  
*Codelab URL:* `https://github.com/<your-username>/qnx-flow/blob/main/codelab/README.md`

---

### Text Description (~440 words)

#### Inspiration & The Real-Time Problem
In safety-critical embedded systems—from automotive software-defined vehicles (SDVs) to surgical robotics—real-time determinism is not an optional optimization; it is a core safety requirement. Yet while cloud and web developers enjoy instant Continuous Integration (CI) and automated pull request gates, embedded developers building for real-time operating systems have historically been stranded behind manual hardware flashing benches, heavy GUI IDEs, and brittle deployment scripts. When a 200-microsecond timing regression slips into an automotive steering-assist or sensor pipeline, it often goes undetected until late-stage vehicle integration.

#### What It Does
**`qnx-flow`** bridges modern DevSecOps with the microkernel architecture of **QNX 8.0 (QNX Everywhere)**. It provides a unified developer CLI and a drop-in GitHub Action that:
1. **Cross-compiles** project code and test suites using QNX SDP 8.0 `qcc` for `x86_64` and `aarch64le`.
2. **Synthesizes an in-memory QNX IFS image** (`mkifs` / `mkqnximage`) embedding the microkernel and automated test harness hooks.
3. **Boots headless QEMU** in under 12 seconds, executing tests inside the live QNX Neutrino microkernel.
4. **Asserts microsecond timing budgets** using hardware `ClockCycles()`, automatically failing CI pull requests when latency regressions occur.
5. **Exports standard JUnit XML and TAP reports**, integrating natively into the GitHub Actions UI.

#### How It Uses QNX 8.0
`qnx-flow` deeply integrates with the core technologies of QNX SDP 8.0:
- **`qcc` & Toolchain:** Invokes the GCC 12.2.0 cross-compiler targeting `gcc_ntox86_64` and dynamic linking against `/usr/lib/ldqnx-64.so.2`.
- **`mkifs` & `mkqnximage`:** Automatically generates custom bootable Image File Systems with custom `ifs_files` and startup triggers in `ifs_start.custom`.
- **QNX Neutrino Microkernel (`procnto`):** Boots the real OS kernel in headless QEMU with serial telemetry capture.
- **Microkernel Timing APIs:** Our test framework [`include/qnx_test.h`](include/qnx_test.h) queries `SYSPAGE_ENTRY(qtime)->cycles_per_sec` and `ClockCycles()` to achieve cycle-accurate execution and IPC latency profiling.

#### Proof & Measured Evaluation
We evaluated `qnx-flow` across **50 real-time workload test cases** (spanning IPC message passing, scheduling barriers, memory management, and math transforms) with **5 injected latency regression traps**:
- **Regressions Caught:** **5 / 5 (100.0%)**
- **False Alarm Rate:** **0.0%**
- **Local QEMU Boot + Test Duration:** **<12 seconds**

All benchmark data and the evaluation runner are committed under [`eval/`](eval/).

#### How We Built It
`qnx-flow` was built in Python 3 with zero third-party dependencies to run seamlessly across developer workstations (macOS Apple Silicon, Linux, Windows) and standard cloud GitHub runners via Docker. The target assertion framework is a lightweight, zero-overhead C header. It also features a native Model Context Protocol (MCP) server over stdio (`./qnx-flow mcp`), enabling AI coding assistants (Claude Code, Cursor, Antigravity) to cross-compile, boot, test, and profile QNX microkernel code directly from chat.

#### What's Next
Adding hardware-in-the-loop (HIL) automated flashing runners for Raspberry Pi 4/5 targets, and expanded tracing integration with QNX `tracelogger`.

---

### Built With
`qcc`, `mkifs`, `mkqnximage`, `qnx-everywhere`, `qnx-sdp-8.0`, `neutrino-rtos`, `qemu`, `github-actions`, `model-context-protocol`, `mcp`, `c`, `python`

---

### Build & Run Instructions (Field: Build and run instructions)
```text
Target: QNX 8.0 (QNX Everywhere) running under headless QEMU x86_64
Toolchain: QNX SDP 8.0 (qcc GCC 12.2.0)

Quick Start:
1. Clone the repository:
   git clone https://github.com/<your-username>/qnx-flow.git && cd qnx-flow

2. Ensure Docker Desktop / Engine is running.

3. Run the automated test suite in one command:
   ./qnx-flow test --junit reports/junit.xml

4. Run the 50-case evaluation benchmark:
   ./eval/run_eval.py

5. In GitHub Actions, simply add:
   - uses: prateeksrivastava/qnx-flow@v1
     with:
       config: 'qnx-flow.json'
```

---

### Evidence of QNX Use (Field 29222)
```text
The project demonstrates direct, deep integration with QNX 8.0:
1. Target Cross-Compilation: src/compiler.py invokes QNX SDP 8.0 qcc (-V12.2.0,gcc_ntox86_64) producing native QNX ELF binaries dynamically linked to /usr/lib/ldqnx-64.so.2.
2. In-Memory IFS Generation: src/image.py uses QNX mkqnximage and mkifs to synthesize bootable ifs.bin files with custom hooks in ifs_start.custom.
3. Microkernel Timing APIs: include/qnx_test.h queries SYSPAGE_ENTRY(qtime)->cycles_per_sec from the QNX syspage and reads ClockCycles() from the Neutrino microkernel to assert microsecond latency budgets.
4. Live Runtime Proof: The demo video and ./qnx-flow test execution trace show QNX Neutrino 8.0 booting from SeaBIOS in headless QEMU, executing test suites in user space, and invoking /proc/boot/shutdown -b -S system.
```

---

### New vs Existing Project (Fields 29217 / 29218)
- **Is this a new project?** Yes. Newly created during the hackathon submission period (November 2, 2026 – December 15, 2026).

---

### AI Tools Disclosure (Field 29221)
```text
Antigravity / Claude Code was used for tooling orchestration, test harness scaffolding, and documentation drafting. All system architecture, real-time testing design, and verification were directed and validated by the author.
```

