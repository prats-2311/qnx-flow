"""Host-side tests for same-boot A/B regression statistics.

Contract: src/abstats.py exposes
  compare_samples(baseline, candidate, threshold=0.10, alpha=0.01, min_n=10) -> dict
      verdict: "REGRESSION" | "FASTER" | "PAR" | "INSUFFICIENT"
      median_ratio: float   (median(candidate) / median(baseline))
      p_value: float | None (two-sided Mann-Whitney U, normal approximation with tie correction)
  REGRESSION only if median_ratio > 1 + threshold AND p_value < alpha.
  FASTER only if median_ratio < 1 - threshold AND p_value < alpha.
  Pure standard library; no numpy/scipy.
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.abstats import compare_samples  # noqa: E402


def noisy(center, n, spread, seed):
    rng = random.Random(seed)
    return [center * (1 + rng.uniform(-spread, spread)) for _ in range(n)]


class CompareSamplesTests(unittest.TestCase):
    def test_same_distribution_is_par(self):
        r = compare_samples(noisy(100, 60, 0.05, 1), noisy(100, 60, 0.05, 2))
        self.assertEqual(r["verdict"], "PAR")

    def test_thirty_percent_slower_is_regression(self):
        r = compare_samples(noisy(100, 60, 0.05, 3), noisy(130, 60, 0.05, 4))
        self.assertEqual(r["verdict"], "REGRESSION")
        self.assertAlmostEqual(r["median_ratio"], 1.30, delta=0.05)
        self.assertLess(r["p_value"], 0.01)

    def test_faster_is_reported(self):
        r = compare_samples(noisy(100, 60, 0.05, 5), noisy(70, 60, 0.05, 6))
        self.assertEqual(r["verdict"], "FASTER")

    def test_small_but_significant_shift_below_threshold_is_par(self):
        # 3% slower with tight noise is statistically real but under the 10% threshold.
        r = compare_samples(noisy(100, 200, 0.01, 7), noisy(103, 200, 0.01, 8))
        self.assertEqual(r["verdict"], "PAR")

    def test_large_ratio_but_high_noise_is_not_regression(self):
        # Huge emulator noise and few samples: ratio may exceed threshold by chance.
        r = compare_samples([100, 300, 90, 500, 110, 95, 400, 105, 98, 102],
                            [120, 115, 600, 130, 90, 125, 118, 450, 122, 119])
        self.assertNotEqual(r["verdict"], "REGRESSION")

    def test_too_few_samples_is_insufficient(self):
        r = compare_samples([1.0] * 5, [2.0] * 5)
        self.assertEqual(r["verdict"], "INSUFFICIENT")

    def test_identical_constant_samples_do_not_crash(self):
        r = compare_samples([50.0] * 20, [50.0] * 20)
        self.assertEqual(r["verdict"], "PAR")
        self.assertAlmostEqual(r["median_ratio"], 1.0)

    def test_threshold_is_configurable(self):
        base, cand = noisy(100, 100, 0.01, 9), noisy(106, 100, 0.01, 10)
        self.assertEqual(compare_samples(base, cand, threshold=0.10)["verdict"], "PAR")
        self.assertEqual(compare_samples(base, cand, threshold=0.03)["verdict"], "REGRESSION")


if __name__ == "__main__":
    unittest.main()
