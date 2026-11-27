# Pre-registration: qnx-flow same-boot A/B evaluation

Written 2026-11-27, before any seeded case was implemented or run. The labels, the decision rule and this file are committed first; results come later, in a separate commit. After the first run, nothing here changes. A fix goes into a new labels file and a new pre-registration, and the old results stay published.

## What is measured
Each case in `eval/seeded_cases.c` has a baseline (A) and a candidate (B) function. Both arms run in **one QNX boot**, interleaved as counterbalanced pairs (AB, BA, AB, …), on a measurement thread at SCHED_FIFO priority 60 pinned to one CPU. Each call is timed with `ClockCycles()`. The guest prints only raw cycle counts. The host computes every verdict.

## Decision rule (fixed)
labels_sha256: 3b76ff2fe6cc242645369ecda72140a7aa288262eb17d9394d514b57665ae93f
threshold: 0.10
alpha: 0.01
min_n: 10

The rule is `src/abstats.compare_samples`, with two-sided Mann-Whitney U (normal approximation, tie correction):
- **REGRESSION** if median(B) / median(A) > 1 + threshold and p < alpha.
- **FASTER** if median(B) / median(A) < 1 − threshold and p < alpha.
- **PAR** otherwise.
- **INSUFFICIENT** if either arm has fewer than min_n samples.

## Scoring
`src/evalscore.score`:
- A label with `expected_regression: true` scores TP if it is REGRESSION, and FN otherwise.
- A label with `expected_regression: false` scores FP if it is REGRESSION, and TN otherwise.
- INSUFFICIENT or absent counts as **missing**, never as a success.

Reported: tp, tn, fp, fn, missing, catch rate, false-alarm rate, the SHA-256 of the raw serial log, and the SHA-256 of the labels.

## Predictions stated in advance
- `reg_tail_spike` is a real regression that the median rule is **expected to miss** (FN). It is included so that limitation is measured, not hidden.
- `ctl_below_threshold_5pct` is a real slowdown below the threshold, labelled not-a-regression by design.
- 22 cases at alpha 0.01: about 0.1 false alarms are expected by chance under the null.

## Environment to record with every run
- Accelerator: QEMU TCG (emulated) or QEMU/KVM.
- Host CPU and OS, and the QEMU version.
- QNX SDP version.
- Git commit of the suite.

Emulated timings are labelled "QEMU (emulated)". No result from one environment is described as holding for another.
