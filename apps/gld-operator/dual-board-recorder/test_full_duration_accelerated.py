"""Accelerated full-duration study: real state machine and CSV, simulated I/O.

This verifies the 600 + 3600 second state-machine behavior with a deterministic
monotonic clock. It does not establish physical sensor, serial, disk power-loss,
firmware or scheduler reliability.
"""
import csv
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import recorder
from stability import RunningStability
from study import Study


class AcceleratedStudyTest(unittest.TestCase):
    def test_every_half_second_for_full_cooling_and_one_hour(self):
        clock = {'now': 0.0, 'power': True}
        class Port:
            def close(self): pass
        ports = [Port(), Port()]
        class Stop:
            def is_set(self): return False
            def wait(self, delay): clock['now'] += delay
        class Future:
            def __init__(self, value): self.value = value
            def result(self): return self.value
        class Pool:
            def __init__(self, max_workers): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def submit(self, function, port): return Future(function(port))
        def power(_port, enabled): clock['power'] = enabled
        def poll(port):
            obj = {'deviceId': 1 if port is ports[0] else 2,
                   'uptimeMs': int(clock['now'] * 1000) + 1000,
                   'studyFan': False, 'study24v': True,
                   'studyValid': [True] * 8,
                   'studyPowerReadbackValid': True,
                   'studyPowerReadbackMask': 255 if clock['power'] else 0,
                   'studyPowerReadbackAgeMs': 1,
                   'environment': {'valid': True, 'temperatureC': 27.0,
                                   'relativeHumidityPct': 55.0, 'sampleAgeMs': 1},
                   'sensorPower': {'available': True, 'ready': True,
                                   'channels': [clock['power']] * 8},
                   'telemetry': {'valid': True, 'sampleMs': int(clock['now'] * 1000),
                                 'featureOrder': list(recorder.ORDER), 'sensorVoltage': [0.1] * 8}}
            return obj, '2026-01-01T00:00:00Z', int(clock['now'] * 1e9)
        fake_time = SimpleNamespace(monotonic=lambda: clock['now'])
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(recorder, 'time', fake_time), \
             patch.object(recorder, 'set_power', side_effect=power), \
             patch.object(recorder, 'poll', side_effect=poll), \
             patch.object(recorder.concurrent.futures, 'ThreadPoolExecutor', Pool), \
             patch.object(recorder.os, 'fsync'):
            path = Path(directory) / 'long.csv'
            service = recorder.Recorder()
            service.status.update(count=0, path=str(path))
            with path.open('w', newline='', encoding='utf-8-sig') as stream:
                writer = csv.DictWriter(stream, fieldnames=recorder.HEADERS)
                writer.writeheader()
                service._run(ports, stream, writer, 0.5, Stop(), True)
            self.assertEqual(service.snapshot()['state'], 'selesai')
            with path.open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            on = next(row for row in rows if row['kejadian'] == 'nyalakan_sensor')
            stable = next(row for row in rows if row['kejadian'] == 'semua_stabil')
            done = rows[-1]
            self.assertEqual(float(on['detik_sejak_mulai']), 600)
            self.assertGreater(float(stable['detik_sejak_mulai']), 600)
            self.assertEqual(float(done['detik_sejak_mulai']) - float(stable['detik_sejak_mulai']), 3600)
            self.assertEqual(done['kejadian'], 'selesai')
            self.assertEqual(len(rows), int(clock['now'] / .5) + 1)
            self.assertTrue(all(row['dalam_status'] == 'ok' and row['luar_status'] == 'ok' for row in rows))

    def test_missing_mq_and_gapped_history_cannot_indicate_stable(self):
        names = tuple(str(i) for i in range(8))
        s = RunningStability(names)
        for t in range(6): result = s.update(t, [1.] * 8)
        self.assertEqual(set(result.values()), {'Stabil'})
        self.assertIsNone(s.update(6, [1.] * 7 + [None]))
        for t in range(7, 12): self.assertIsNone(s.update(t, [1.] * 8))
        self.assertEqual(set(s.update(12, [1.] * 8).values()), {'Stabil'})
        self.assertIsNone(s.update(20, [1.] * 8))

    def test_stale_environment_and_control_readbacks_rejected(self):
        obj = {'environment': {'valid': True, 'temperatureC': 28., 'relativeHumidityPct': 60., 'sampleAgeMs': 5001},
               'sensorPower': {'available': True, 'ready': True, 'channels': [False] * 8},
               'studyPowerReadbackValid': True, 'studyPowerReadbackMask': 0, 'studyPowerReadbackAgeMs': 3001}
        self.assertFalse(recorder.fresh_environment(obj))
        self.assertIsNone(recorder.sensor_power(obj, study=True))
        s = Study()
        self.assertIsNone(s.tick(0, power=recorder.sensor_power(obj, study=True), fresh=False))
        self.assertIsNone(s.cool_started)
        self.assertEqual(s.tick(10, power=None, fresh=False), 'error')


if __name__ == '__main__':
    unittest.main()
