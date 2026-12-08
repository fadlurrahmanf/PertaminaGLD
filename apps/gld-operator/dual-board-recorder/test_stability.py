import unittest
from stability import RunningStability


class StabilityTests(unittest.TestCase):
    def test_eight_equal_channels_need_actual_history(self):
        s = RunningStability([str(i) for i in range(8)])
        self.assertIsNone(s.update(0, [1] * 8))
        for t in range(1, 6):
            result = s.update(t, [1] * 8)
        self.assertEqual(list(result.values()), ["Stabil"] * 8)

    def test_upward_direction_becomes_menaik_after_ten_seconds(self):
        s = RunningStability(["mq"])
        for t in range(16):
            result = s.update(t, [float(t)])
        self.assertEqual(result["mq"], "Menaik")

    def test_gap_or_missing_values_clears_history(self):
        s = RunningStability(["mq"])
        for t in range(6):
            s.update(t, [float(t)])
        self.assertIsNone(s.update(20, [20.]))
        self.assertIsNone(s.update(21, [None]))


if __name__ == '__main__':
    unittest.main()
