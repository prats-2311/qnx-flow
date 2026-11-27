# Pre-registration v2: sensitivity sweep and the tail rule

Written 2026-11-27, after the v1 run and before any v2 case was implemented or run. **v1 stays published unchanged** (`eval/PREREGISTRATION.md`, `eval/results.json`, `eval/logs/2026-11-27-qemu-tcg.log`).

## Why v2 exists
The v1 review found two limits:
1. **Easy catches.** Three caught regressions had near-empty baselines (about 250 cycles), giving 180× to 1,100× effects. v1's hardest catch was +25%, so sensitivity between 10% and 25% was measured by a single case.
2. **The predicted miss.** The median rule missed a tail-only spike (`reg_tail_spike`).

v2 measures sensitivity on one realistic baseline (about 60,000 cycles, the v1 CPU workload) and adds a pre-registered tail rule.

## Design
- Each case runs **200 interleaved pairs** in one boot.
- Measurement uses the same agent as v1: SCHED_FIFO priority 60, pinned to CPU 0.
- Effect sizes are fixed by construction: the work multiplier or the byte count.

## Decision rule (fixed)
labels_sha256: 0626fbdef3810cf4a52a4b87a55369fc34e653c12784d2ee067c6d25a326bbed
threshold: 0.10
alpha: 0.01
min_n: 10
tail_q: 0.95
tail_threshold: 0.25
tail_alpha: 0.01
tail_min_n: 100
pairs: 200

A case is **REGRESSION** if either rule fires:
- **Median rule** (unchanged from v1): median(B) / median(A) > 1.10 and two-sided Mann-Whitney U p < 0.01.
- **Tail rule:** the candidate's 95th percentile is more than 25% above the baseline's, and the number of candidate samples above the baseline's 95th percentile is significantly higher than the 5% expected (exact one-sided binomial test, p < 0.01).

If either rule lacks enough samples, the case is INSUFFICIENT and counts as missing. Scoring is the same as in v1.

## Predictions stated in advance
- `v2_tail_2pct_3x` is **expected to be missed**: spikes in 2% of calls don't move the 95th percentile.
- `v2_cpu_12pct` sits just above the threshold and **may be missed**. A miss there is reported as such, not explained away.
- Adding a second rule raises the false-alarm risk. All 9 non-regression cases are scored under both rules.

## Environment
Recorded by the run itself (`--save-log` writes a `.env.json` next to the log): the accelerator, the QEMU argv and the git commit at run time. A TCG run and a KVM run are reported separately, never merged.
