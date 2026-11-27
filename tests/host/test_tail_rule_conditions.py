"""Each half of the tail rule must matter on its own (added after review: mutations that dropped
either condition, or counted ties as exceedances, survived test_tail_rule.py).

The exceedance test alone fires on any uniform slowdown, and the quantile ratio alone fires on a
small-sample fluke, so a TAIL_REGRESSION needs both. Contract as in test_tail_rule.py.
"""
import os
import random
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.abstats import compare_tails  # noqa: E402


def base(n, seed, center=60000.0, spread=0.03):
    rng = random.Random(seed)
    return [center * (1 + rng.uniform(-spread, spread)) for _ in range(n)]


class TailRuleConditionTests(unittest.TestCase):
    def test_small_uniform_shift_is_not_a_tail_regression(self):
        # +8% everywhere: almost every sample exceeds A's p95 (tiny p), but the ratio is ~1.08.
        r = compare_tails(base(200, 1), [x * 1.08 for x in base(200, 2)])
        self.assertLess(r["p_value"], 0.01)
        self.assertEqual(r["verdict"], "PAR")

    def test_ratio_jump_without_significant_exceedance_is_par(self):
        # n=20, fixed values: A = 100..119, so A's p95 = 118.05. B = A with 100 and 101 tripled.
        # B's p95 lands between the two spikes (~3x A's), but only 3 of 20 exceed 118.05
        # (119, 300, 303): P[X >= 3 | n=20, p=0.05] = 0.0755, not significant.
        a = [100.0 + i for i in range(20)]
        b = [x * 3 if i in (0, 1) else x for i, x in enumerate(a)]
        r = compare_tails(a, b, min_n=10)
        self.assertEqual(r["exceed"], 3)
        self.assertGreater(r["tail_ratio"], 1.25)
        self.assertGreater(r["p_value"], 0.01)
        self.assertEqual(r["verdict"], "PAR")

    def test_ties_at_the_quantile_do_not_count_as_exceedances(self):
        r = compare_tails([100.0] * 100, [100.0] * 100)
        self.assertEqual(r["exceed"], 0)


if __name__ == "__main__":
    unittest.main()
