import unittest
from study import Study


class StudyTests(unittest.TestCase):
    def test_full_schedule_starts_at_power_confirmations(self):
        s = Study(600, 3600)
        self.assertIsNone(s.tick(100, power=False, fresh=True))
        self.assertIsNone(s.tick(699, power=False, fresh=True))
        self.assertEqual(s.tick(700, power=False, fresh=True), 'nyalakan_sensor')
        self.assertEqual(s.phase, 'menunggu_nyala')
        self.assertIsNone(s.tick(705, power=False, fresh=True))
        self.assertIsNone(s.tick(706, power=True, fresh=True))
        self.assertEqual(s.phase, 'pemanasan')
        statuses = {str(i): 'Stabil' for i in range(8)}
        self.assertIsNone(s.tick(707, power=True, fresh=False, statuses=statuses))
        self.assertEqual(s.tick(708, power=True, fresh=True, statuses=statuses), 'semua_stabil')
        self.assertIsNone(s.tick(4307, power=True, fresh=True, statuses=statuses))
        self.assertEqual(s.tick(4308, power=True, fresh=True, statuses=statuses), 'selesai')

    def test_no_false_stability_with_seven_channels(self):
        s = Study(1, 1)
        s.tick(0, power=False, fresh=True)
        s.tick(1, power=False, fresh=True)
        s.tick(2, power=True, fresh=True)
        self.assertIsNone(s.tick(3, power=True, fresh=True, statuses={str(i): 'Stabil' for i in range(7)}))
        self.assertEqual(s.phase, 'pemanasan')

    def test_unknown_or_wrong_power_stops(self):
        s = Study()
        s.tick(0, power=False, fresh=True)
        self.assertEqual(s.tick(5, power=True, fresh=True), 'error')
        self.assertEqual(s.phase, 'error')
        self.assertIn('pendinginan', s.reason)

    def test_unknown_never_starts_cooling(self):
        s = Study()
        self.assertIsNone(s.tick(0, power=None, fresh=False))
        self.assertIsNone(s.cool_started)
        self.assertEqual(s.tick(10, power=None, fresh=False), 'error')

    def test_unknown_readback_after_on_waits_boundedly(self):
        s = Study(1, 1, power_timeout_seconds=3)
        s.tick(0, power=False, fresh=True)
        s.tick(1, power=False, fresh=True)
        self.assertIsNone(s.tick(2, power=None, fresh=False))
        self.assertEqual(s.tick(4, power=None, fresh=False), 'error')

    def test_unconfirmed_off_or_on_times_out_without_false_progress(self):
        s = Study(1, 1, power_timeout_seconds=2)
        self.assertIsNone(s.tick(0, power=True, fresh=True))
        self.assertEqual(s.tick(2, power=True, fresh=True), 'error')
        self.assertIsNone(s.cool_started)
        s = Study(1, 1, power_timeout_seconds=2)
        s.tick(0, power=False, fresh=True)
        self.assertEqual(s.tick(1, power=False, fresh=True), 'nyalakan_sensor')
        self.assertEqual(s.tick(3, power=False, fresh=True), 'error')
        self.assertIsNone(s.warm_started)


if __name__ == '__main__':
    unittest.main()
