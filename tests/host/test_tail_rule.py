"""Tail (worst-case) regression rule, added because the median rule misses tail-only spikes
(v1 eval: reg_tail_spike scored PAR, as pre-registered).

Contract: src/abstats.py exposes
  quantile(xs, q) -> float
      linear interpolation between closest ranks ("inclusive" method):
      sorted xs, position h = (n - 1) * q, result = xs[floor h] + (h - floor h) * (xs[floor h + 1] - xs[floor h])
  binom_sf(k, n, p) -> float
      exact P[X >= k] for X ~ Binomial(n, p), via math.comb (no approximation)
  compare_tails(baseline, candidate, q=0.95, threshold=0.25, alpha=0.01, min_n=100) -> dict
      verdict: "TAIL_REGRESSION" | "PAR" | "INSUFFICIENT"
      tail_ratio:  quantile(candidate, q) / quantile(baseline, q)
      exceed:      number of candidate samples strictly greater than quantile(baseline, q)
      expected:    len(candidate) * (1 - q)
      p_value:     binom_sf(exceed, len(candidate), 1 - q)   (None when INSUFFICIENT)
      TAIL_REGRESSION only if tail_ratio > 1 + threshold AND p_value < alpha.
      INSUFFICIENT if either arm has fewer than min_n samples.

Contract: src/abharness.verdicts_from_samples(ab_samples, threshold, alpha, min_n, tail=None)
  tail=None        -> exactly the v1 behaviour (v1 results must still reproduce).
  tail=dict(q=..., threshold=..., alpha=..., min_n=...) -> each result also has
      "median_verdict": the compare_samples verdict,
      "tail": the compare_tails result,
      "verdict": INSUFFICIENT if either rule is INSUFFICIENT; else REGRESSION if the median rule
                 says REGRESSION or the tail rule says TAIL_REGRESSION; else the median verdict.
"""
import os
import random
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.abstats import binom_sf, compare_tails, quantile  # noqa: E402
from src.abharness import verdicts_from_samples  # noqa: E402

TAIL = {"q": 0.95, "threshold": 0.25, "alpha": 0.01, "min_n": 100}


def base(n, seed, center=60000.0, spread=0.03):
    rng = random.Random(seed)
    return [center * (1 + rng.uniform(-spread, spread)) for _ in range(n)]


def with_spikes(xs, every, factor):
    return [x * factor if (i + 1) % every == 0 else x for i, x in enumerate(xs)]


class HelperTests(unittest.TestCase):
    def test_quantile_linear_interpolation(self):
        self.assertAlmostEqual(quantile([1, 2, 3, 4, 5], 0.5), 3.0)
        self.assertAlmostEqual(quantile([10, 20, 30, 40], 0.5), 25.0)
        self.assertAlmostEqual(quantile([4, 1, 3, 2], 0.75), 3.25)
        self.assertAlmostEqual(quantile([7], 0.95), 7.0)

    def test_binom_sf_exact(self):
        self.assertAlmostEqual(binom_sf(0, 20, 0.05), 1.0)
        self.assertAlmostEqual(binom_sf(1, 20, 0.05), 1 - 0.95 ** 20)
        self.assertAlmostEqual(binom_sf(20, 20, 0.05), 0.05 ** 20)
        self.assertAlmostEqual(binom_sf(5, 20, 0.05), 0.0025739403, places=9)  # 1 - P[X<=4]


class CompareTailsTests(unittest.TestCase):
    def test_identical_distributions_par(self):
        r = compare_tails(base(200, 1), base(200, 2))
        self.assertEqual(r["verdict"], "PAR")

    def test_ten_percent_spikes_flagged(self):
        r = compare_tails(base(200, 1), with_spikes(base(200, 2), 10, 3.0))
        self.assertEqual(r["verdict"], "TAIL_REGRESSION")
        self.assertGreater(r["tail_ratio"], 1.25)
        self.assertLess(r["p_value"], 0.01)

    def test_two_percent_spikes_are_below_what_p95_can_see(self):
        # Documented limit: spikes in fewer than 5% of calls don't move the 95th percentile.
        r = compare_tails(base(200, 1), with_spikes(base(200, 2), 50, 3.0))
        self.assertEqual(r["verdict"], "PAR")

    def test_same_spikes_in_both_arms_par(self):
        r = compare_tails(with_spikes(base(200, 1), 10, 3.0), with_spikes(base(200, 2), 10, 3.0))
        self.assertEqual(r["verdict"], "PAR")

    def test_insufficient_below_min_n(self):
        r = compare_tails(base(99, 1), base(200, 2))
        self.assertEqual(r["verdict"], "INSUFFICIENT")
        self.assertIsNone(r["p_value"])

    def test_reports_exceed_and_expected(self):
        r = compare_tails(base(200, 1), with_spikes(base(200, 2), 10, 3.0))
        self.assertAlmostEqual(r["expected"], 10.0)
        self.assertGreaterEqual(r["exceed"], 20)


class CombinedVerdictTests(unittest.TestCase):
    def samples(self, a, b):
        return {"c": {"A": a, "B": b}}

    def test_without_tail_params_behaviour_is_v1(self):
        v = verdicts_from_samples(self.samples(base(200, 1), with_spikes(base(200, 2), 10, 3.0)))
        self.assertEqual(v["c"]["verdict"], "PAR")
        self.assertNotIn("tail", v["c"])

    def test_tail_rule_turns_spike_into_regression(self):
        v = verdicts_from_samples(self.samples(base(200, 1), with_spikes(base(200, 2), 10, 3.0)), tail=TAIL)
        self.assertEqual(v["c"]["median_verdict"], "PAR")
        self.assertEqual(v["c"]["tail"]["verdict"], "TAIL_REGRESSION")
        self.assertEqual(v["c"]["verdict"], "REGRESSION")

    def test_median_regression_still_regression(self):
        v = verdicts_from_samples(self.samples(base(200, 1), [x * 1.5 for x in base(200, 2)]), tail=TAIL)
        self.assertEqual(v["c"]["verdict"], "REGRESSION")

    def test_tail_insufficient_makes_case_insufficient(self):
        v = verdicts_from_samples(self.samples(base(40, 1), base(40, 2)), tail=TAIL)
        self.assertEqual(v["c"]["verdict"], "INSUFFICIENT")

    def test_identical_par_with_tail(self):
        v = verdicts_from_samples(self.samples(base(200, 1), base(200, 2)), tail=TAIL)
        self.assertEqual(v["c"]["verdict"], "PAR")


if __name__ == "__main__":
    unittest.main()
