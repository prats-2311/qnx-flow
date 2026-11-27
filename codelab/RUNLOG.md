# Codelab Run Log

Run from a clean clone (`/tmp/codelab-run`) at git commit `a1478986d9a35107935702be45f7ac4b39145fd9` (`a147898`). All steps were **run by the build agent (Antigravity) from a clean clone** on `Apple M4 Max` (macOS + Docker Desktop `29.6.2`), executing QNX Neutrino 8.0 inside **QEMU (emulated)** (`QEMU TCG (emulated)`).

| Step | Duration | Result | Notes |
|---|---:|---|---|
| Step 1 | 0.98 s | PASS | Symlinked `qnx/sdp800` and `qnx/dot-qnx` into `/tmp/codelab-run/qnx/`, verified `docker version`, `docker build -t qnx-dev qnx/` (cached layers), and `./qnx-flow ab --help`. |
| Step 2 | 12.70 s | PASS | `./qnx-flow test --suite tests/smoke_all_pass.c` -> `test_smoke_pid` PASS (`84,458` cycles, `85.04 µs` QEMU (emulated)), exited `0`. |
| Step 3 | 12.13 s | PASS (gate exited `1`) | Wrote `tests/my_ab_case.c`; `./qnx-flow ab --suite tests/my_ab_case.c` -> `my_par_control` `1.00x` `PAR`, `my_regression` `1.26x` `REGRESSION`, `agent_failures=[]`, exited `1`. |
| Step 4 | 13.43 s | PASS (gate exited `1`) | `./qnx-flow ab --suite examples/steer_by_wire_ab.c` -> `steer_ctl_same` `1.00x` `PAR` (`54.89 µs` vs `54.93 µs`), `steer_refactor_semaphore` `4.66x` `REGRESSION` (`58.33 µs` vs `271.53 µs`), `agent_failures=[]`. |
| Step 5 | 13.72 s | PASS (gate exited `1`) | `./qnx-flow ab --suite examples/steer_by_wire_ab.c --json reports/demo_ab.json` wrote valid JSON (`exit_code=1`, `agent_failures=[]`). |
| Step 6 | 12.21 s | PASS (gate exited `1`) | Wrote `tests/my_tail_case.c` (120 pairs, 10% 3x spikes); `./qnx-flow ab --suite tests/my_tail_case.c --tail` -> median `1.02x`, p95 tail ratio `2.53x` (`TAIL_REGRESSION`), combined `REGRESSION`. |

## Fixes Applied While Running From the Clean Clone

1. Added explicit `ln -s` commands in Step 1 so a clean clone connects `qnx/sdp800` and `qnx/dot-qnx` cleanly without copying the SDP tree; Docker Desktop followed the symlinks cleanly for both `qcc` and `mkqnximage`.
2. Replaced placeholder output blocks in Steps 2, 3, 4, and 6 with exact serial-derived outputs captured during the clean-clone run, labelled **QEMU (emulated)**.
