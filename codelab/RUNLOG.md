# Codelab Run Log

Run from a clean clone (`/tmp/codelab-run`) at git commit `08d154370f2093839d4c9310d786e505ae51de17` (`08d1543`). All steps were **run by the build agent (Antigravity) from a clean clone** on `Apple M4 Max` (macOS + Docker Desktop `29.6.2`), executing QNX Neutrino 8.0 inside **QEMU (emulated)** (`QEMU TCG (emulated)`).

| Step | Duration | Result | Notes |
|---|---:|---|---|
| Step 1 | 0.98 s | PASS | Symlinked `qnx/sdp800` and `qnx/dot-qnx` into `/tmp/codelab-run/qnx/`, verified `docker version`, `docker build -t qnx-dev qnx/` (cached layers), and `./qnx-flow ab --help`. |
| Step 2 | 12.46 s | PASS | `./qnx-flow test --suite tests/smoke_all_pass.c` -> `test_smoke_pid` PASS (`95,833` cycles, `95.56 µs` QEMU (emulated)), exited `0`. |
| Step 3 | 12.04 s | PASS (gate exited `1`) | Wrote `tests/my_ab_case.c`; `./qnx-flow ab --suite tests/my_ab_case.c` -> `my_par_control` `0.99x` `PAR` (`60.68 µs` vs `60.32 µs`), `my_regression` `1.25x` `REGRESSION` (`61.10 µs` vs `76.39 µs`), `agent_failures=[]`, exited `1`. |
| Step 4 | 11.87 s | PASS (gate exited `1`) | `./qnx-flow ab --suite examples/steer_by_wire_ab.c` (re-timed lock wait via `QNX_AB_CASE_HOOKS`) -> `steer_ctl_same` `1.00x` `PAR` (`15.59 µs` vs `15.54 µs`), `steer_refactor_semaphore` `12.77x` `REGRESSION` (`15.73 µs` vs `200.97 µs`, `p=1.42e-14`), `agent_failures=[]`. |
| Step 5 | 11.80 s | PASS (gate exited `1`) | `./qnx-flow ab --suite examples/steer_by_wire_ab.c --json reports/demo_ab.json` wrote valid JSON (`verdicts=['steer_ctl_same', 'steer_refactor_semaphore']`, `exit_code=1`, `agent_failures=[]`). |
| Step 6 | 11.64 s | PASS (gate exited `1`) | Wrote `tests/my_tail_case.c` (120 pairs, 10% 3x spikes); `./qnx-flow ab --suite tests/my_tail_case.c --tail` -> median `1.00x` (`62.42 µs` vs `62.42 µs`), p95 tail ratio `2.68x` (`TAIL_REGRESSION`), combined `REGRESSION`. |

## Fixes Applied While Running From the Clean Clone

1. Added explicit `ln -s` commands in Step 1 so a clean clone connects `qnx/sdp800` and `qnx/dot-qnx` cleanly without copying the SDP tree; Docker Desktop followed the symlinks cleanly for both `qcc` and `mkqnximage`.
2. Re-ran all six steps from clean clone `08d1543` after the Brief 05 `QNX_AB_CASE_HOOKS` demo re-timing (`afa0e38`) and readable `A (old)` / `B (new)` table update (`9097515`), replacing all captured outputs in Steps 2, 3, 4, and 6 with exact serial-derived outputs labelled **QEMU (emulated)**.
