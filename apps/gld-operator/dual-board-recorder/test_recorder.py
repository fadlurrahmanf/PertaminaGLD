import csv
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import recorder


def reading(device, valid=True):
    return {"deviceId": device, "uptimeMs": 1234,
            "environment": {"valid": valid, "temperatureC": 26.5, "relativeHumidityPct": 65, "sampleAgeMs": 100},
            "telemetry": {"valid": True, "featureOrder": list(reversed(recorder.ORDER)),
                          "sensorVoltage": list(range(8))}}


class FakePort:
    def close(self):
        pass


class RecorderTests(unittest.TestCase):
    def test_fragmented_telemetry_is_reassembled_across_serial_timeouts(self):
        class FragmentedPort:
            def __init__(self, chunks): self.chunks, self.writes = iter(chunks), []
            def write(self, value): self.writes.append(value); return len(value)
            def read(self, _size): return next(self.chunks, b'')
        line = ('GLD_TELEMETRY_JSON ' + json.dumps(reading(1)) + '\r\n').encode()
        port = FragmentedPort([line[:37], b'', line[37:83], b'', line[83:]])
        data, _, _ = recorder.poll(port, timeout=.1)
        self.assertEqual(data['deviceId'], 1)
        self.assertEqual(port.writes, [b'GET_TELEMETRY\n'])

    def test_multiple_lines_are_buffered_and_ack_fragments_joined(self):
        class FragmentedPort:
            def __init__(self, chunks): self.chunks, self.writes = iter(chunks), []
            def write(self, value): self.writes.append(value); return len(value)
            def read(self, _size): return next(self.chunks, b'')
        ack = b'GLD_CMD_ACK_JSON {"cmd":"SET_SENSOR_POWER","status":"ok"}\r\n'
        telemetry = ('GLD_TELEMETRY_JSON ' + json.dumps(reading(7)) + '\n').encode()
        port = FragmentedPort([b'BOOT LOG\n' + ack[:25], b'', ack[25:] + telemetry])
        recorder.set_power(port, False, timeout=.1)
        obj, _, _ = recorder.poll(port, timeout=.1)
        self.assertEqual(obj['deviceId'], 7)
        self.assertEqual(len(port.writes), 2)
        self.assertTrue(port.writes[0].startswith(b'SET_SENSOR_POWER_JSON '))
        self.assertEqual(port.writes[1], b'GET_TELEMETRY\n')

    def test_serial_timeout_and_oversize_never_retry_commands(self):
        class FragmentedPort:
            def __init__(self, chunks): self.chunks, self.writes = iter(chunks), []
            def write(self, value): self.writes.append(value); return len(value)
            def read(self, _size): return next(self.chunks, b'')
        port = FragmentedPort([b'GLD_CMD_ACK_JSON {"cmd":'])
        with self.assertRaises(TimeoutError):
            recorder.set_power(port, False, timeout=.005)
        self.assertEqual(len(port.writes), 1)
        port2 = FragmentedPort([b'x' * (recorder.MAX_SERIAL_LINE_BYTES + 1)])
        with self.assertRaisesRegex(RuntimeError, 'melebihi'):
            recorder.poll(port2, timeout=.1)
        self.assertEqual(port2.writes, [b'GET_TELEMETRY\n'])

    def test_late_power_ack_is_not_accepted_after_deadline(self):
        class LatePort:
            def __init__(self): self.writes = []
            def write(self, value): self.writes.append(value); return len(value)
            def read(self, _size):
                time.sleep(.02)
                return b'GLD_CMD_ACK_JSON {"cmd":"SET_SENSOR_POWER","status":"ok"}\n'
        port = LatePort()
        with self.assertRaises(TimeoutError):
            recorder.set_power(port, False, timeout=.005)
        self.assertEqual(len(port.writes), 1)

    def test_short_write_never_retries_and_never_reads_ack(self):
        class ShortPort:
            def __init__(self): self.writes = []
            def write(self, value): self.writes.append(value); return len(value) - 1
            def read(self, _size): raise AssertionError('must not read after incomplete write')
        port = ShortPort()
        with self.assertRaisesRegex(RuntimeError, 'tidak lengkap'):
            recorder.set_power(port, False)
        self.assertEqual(len(port.writes), 1)

    def test_power_readback_requires_eight_equal_boolean_channels(self):
        obj = {'sensorPower': {'available': True, 'ready': True, 'channels': [False] * 8}}
        self.assertIs(recorder.sensor_power(obj), False)
        obj['sensorPower']['channels'][0] = True
        self.assertIsNone(recorder.sensor_power(obj))
        obj['sensorPower']['channels'] = [True] * 8
        self.assertIs(recorder.sensor_power(obj), True)

    def test_study_power_requires_recent_consistent_physical_pcf_readback(self):
        obj = {'sensorPower': {'available': True, 'ready': True, 'channels': [False] * 8},
               'studyPowerReadbackValid': True, 'studyPowerReadbackMask': 0,
               'studyPowerReadbackAgeMs': 3000}
        self.assertIs(recorder.sensor_power(obj, study=True), False)
        for key, invalid in [('studyPowerReadbackValid', False), ('studyPowerReadbackMask', 255),
                             ('studyPowerReadbackMask', False), ('studyPowerReadbackAgeMs', 3001),
                             ('studyPowerReadbackAgeMs', -1), ('studyPowerReadbackAgeMs', None)]:
            broken = {**obj, key: invalid}
            self.assertIsNone(recorder.sensor_power(broken, study=True), (key, invalid))
        on = {**obj, 'sensorPower': {**obj['sensorPower'], 'channels': [True] * 8},
              'studyPowerReadbackMask': 255}
        self.assertIs(recorder.sensor_power(on, study=True), True)

    def test_power_command_rejection_is_not_retried(self):
        class Port:
            def __init__(self): self.writes = []
            def write(self, value): self.writes.append(value); return len(value)
            def read(self, _size): return b'GLD_CMD_ACK_JSON {"cmd":"SET_SENSOR_POWER","status":"rejected"}\n'
        port = Port()
        with self.assertRaises(RuntimeError):
            recorder.set_power(port, False)
        self.assertEqual(len(port.writes), 1)

    def test_simulated_study_persists_all_phases_and_stops(self):
        from study import Study
        state = {'power': True, 'seq': 0}
        lock = threading.Lock()
        inside, outside = FakePort(), FakePort()
        def power(_port, enabled):
            state['power'] = enabled
        def poll_fake(port):
            with lock:
                state['seq'] += 1
                n = state['seq']
                value = state['power']
            obj = reading(1 if port is inside else 2)
            obj['uptimeMs'] = n
            obj['sensorPower'] = {'available': True, 'ready': True, 'channels': [value] * 8}
            obj['studyFan'] = False
            obj['studyValid'] = [True] * 8
            obj['study24v'] = True
            obj['studyPowerReadbackValid'] = True
            obj['studyPowerReadbackMask'] = 255 if value else 0
            obj['studyPowerReadbackAgeMs'] = 100
            obj['telemetry']['sampleMs'] = n
            return obj, '2026-01-01T00:00:00Z', time.time_ns()
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(recorder, 'OUTPUT', Path(temp)), \
             patch.object(recorder.list_ports, 'comports', return_value=[SimpleNamespace(device='COM1'), SimpleNamespace(device='COM2')]), \
             patch.object(recorder, 'open_port', side_effect=[inside, outside]), \
             patch.object(recorder, 'set_power', side_effect=power), \
             patch.object(recorder, 'poll', side_effect=poll_fake), \
             patch.object(recorder, 'Study', side_effect=lambda: Study(.01, .01)):
            service = recorder.Recorder()
            session = service.start('COM1', 'COM2', 1, study=True)
            service.thread.join(13)
            if service.thread.is_alive():
                service.stop()
                service.thread.join(3)
                self.fail('simulated study did not finish')
            self.assertEqual(service.snapshot()['state'], 'selesai', service.snapshot())
            with open(session['path'], encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            phases = {row['fase'] for row in rows}
            self.assertTrue({'pendinginan', 'menunggu_nyala', 'pemanasan', 'satu_jam', 'selesai'} <= phases, phases)
            self.assertEqual(rows[-1]['kejadian'], 'selesai')

    def test_sht_failure_is_preserved_and_stops_study(self):
        a, b = FakePort(), FakePort()
        def poll_fake(port):
            obj = reading(1 if port is a else 2, valid=(port is a))
            obj['studyFan'] = False
            return obj, '2026-01-01T00:00:00Z', time.time_ns()
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(recorder, 'OUTPUT', Path(temp)), \
             patch.object(recorder.list_ports, 'comports', return_value=[SimpleNamespace(device='COM1'), SimpleNamespace(device='COM2')]), \
             patch.object(recorder, 'open_port', side_effect=[a, b]), \
             patch.object(recorder, 'set_power'), \
             patch.object(recorder, 'poll', side_effect=poll_fake):
            service = recorder.Recorder()
            session = service.start('COM1', 'COM2', 1, study=True)
            service.thread.join(3)
            self.assertEqual(service.snapshot()['state'], 'error')
            csv_path = Path(session['path'])
            with csv_path.open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['luar_status'], 'SHT40 tidak valid')
            self.assertEqual(rows[0]['fase'], 'error')
            events = [json.loads(line) for line in csv_path.with_suffix('.events.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual(events[-1]['detail']['state'], 'error')

    def test_one_disconnected_port_preserves_other_board_sample(self):
        inside, outside = FakePort(), FakePort()
        def poll_fake(port):
            if port is outside:
                raise TimeoutError('tidak menjawab')
            return reading(1), '2026-01-01T00:00:00Z', 1000
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(recorder, 'OUTPUT', Path(temp)), \
             patch.object(recorder.list_ports, 'comports', return_value=[SimpleNamespace(device='COM1'), SimpleNamespace(device='COM2')]), \
             patch.object(recorder, 'open_port', side_effect=[inside, outside]), \
             patch.object(recorder, 'set_power'), \
             patch.object(recorder, 'poll', side_effect=poll_fake):
            service = recorder.Recorder()
            session = service.start('COM1', 'COM2', 1, study=True)
            service.thread.join(3)
            self.assertEqual(service.snapshot()['state'], 'error')
            with open(session['path'], encoding='utf-8-sig', newline='') as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row['dalam_suhu_C'], '26.5')
            self.assertEqual(row['luar_status'], 'tidak_ada_data')
            self.assertEqual(row['luar_suhu_C'], '')
            self.assertIn('luar:', row['kejadian'])

    def test_projection_by_name_and_invalid_sht(self):
        result = recorder.project(reading(1, False), "dalam")
        self.assertEqual(result["MQ8_V"], 7)
        self.assertEqual(result["MQ2_V"], 0)
        self.assertEqual(result["dalam_suhu_C"], "")
        self.assertEqual(result["dalam_status"], "SHT40 tidak valid")

    def test_real_csv_two_ports_and_graceful_stop(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(recorder, "OUTPUT", Path(temp)), \
             patch.object(recorder.list_ports, "comports", return_value=[SimpleNamespace(device="COM1"), SimpleNamespace(device="COM2")]), \
             patch.object(recorder, "open_port", side_effect=[FakePort(), FakePort()]), \
             patch.object(recorder, "poll", side_effect=[(reading(1), "2026-01-01T00:00:00Z", 1_000_000), (reading(2), "2026-01-01T00:00:00Z", 4_000_000)]):
            service = recorder.Recorder()
            result = service.start("COM1", "COM2", 60)
            for _ in range(100):
                if service.snapshot()["count"]:
                    break
                time.sleep(.01)
            service.stop()
            service.thread.join(3)
            self.assertEqual(service.snapshot()["state"], "selesai")
            with open(result["path"], encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["dalam_device_id"], "1")
            self.assertEqual(rows[0]["luar_device_id"], "2")
            self.assertEqual(rows[0]["selisih_waktu_ms"], "3.0")

    def test_timeout_stops_without_inventing_data(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(recorder, "OUTPUT", Path(temp)), \
             patch.object(recorder.list_ports, "comports", return_value=[SimpleNamespace(device="COM1"), SimpleNamespace(device="COM2")]), \
             patch.object(recorder, "open_port", side_effect=[FakePort(), FakePort()]), \
             patch.object(recorder, "poll", side_effect=TimeoutError("tidak menjawab")):
            service = recorder.Recorder()
            service.start("COM1", "COM2", 1)
            service.thread.join(3)
            self.assertEqual(service.snapshot()["state"], "error")
            self.assertEqual(service.snapshot()["count"], 1)
            with open(service.snapshot()['path'], encoding='utf-8-sig', newline='') as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row['dalam_status'], 'tidak_ada_data')
            self.assertEqual(row['luar_status'], 'tidak_ada_data')

    def test_sht_age_must_be_available_and_recent(self):
        obj = reading(1)
        self.assertTrue(recorder.fresh_environment(obj))
        obj['environment']['sampleAgeMs'] = 5001
        self.assertFalse(recorder.fresh_environment(obj))
        del obj['environment']['sampleAgeMs']
        self.assertFalse(recorder.fresh_environment(obj))

    def test_projection_matches_gain_and_adc_status_by_sensor_name(self):
        obj = reading(1)
        obj['telemetry']['sensorGain'] = list(range(8))
        obj['telemetry']['sensorStatus'] = list(range(10, 18))
        row = recorder.project(obj, 'dalam')
        self.assertEqual(row['gain_MQ8'], 7)
        self.assertEqual(row['status_adc_MQ2'], 10)

    def test_one_invalid_channel_preserves_the_other_seven(self):
        obj = reading(1)
        obj['telemetry']['valid'] = False
        # The feature order in reading() is reversed, so index zero is MQ2.
        obj['studyValid'] = [False] + [True] * 7
        row = recorder.project(obj, 'dalam')
        self.assertEqual(row['MQ2_V'], '')
        self.assertFalse(row['valid_MQ2'])
        self.assertEqual(row['MQ8_V'], 7)
        self.assertTrue(row['valid_MQ8'])
        self.assertEqual(sum(row[name + '_V'] != '' for name in recorder.ORDER), 7)

    def test_reject_same_port(self):
        with patch.object(recorder.list_ports, "comports", return_value=[SimpleNamespace(device="COM1")]):
            with self.assertRaises(ValueError):
                recorder.Recorder().start("COM1", "COM1", 1)


if __name__ == "__main__":
    unittest.main()
