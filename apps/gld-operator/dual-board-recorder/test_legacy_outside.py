"""Host-only tests of optional GLD2 0.8.30 outside monitoring."""
import json
import csv
import tempfile
import time
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

import recorder
from study import Study


INFO = {'firmwareName': 'PertaminaGLD-GLD', 'firmwareVersion': '0.8.30',
        'boardProfile': 'GLD2 WROOM-1U-N16R8', 'deviceId': 42}
STATUS = {'deviceId': 42, 'uptimeMs': 1000,
          'power': {'mode': '24v', 'externalPower': True}}
TELEMETRY = {'deviceId': 42, 'uptimeMs': 1100,
             'environment': {'sensor': 'SHT40', 'valid': True, 'sampleAgeMs': 10,
                             'temperatureC': 27., 'relativeHumidityPct': 55.}}


class LegacyOutsideTests(unittest.TestCase):
    def test_identity_and_live_power_then_sensor_without_study_fields(self):
        clock = {'time': 0.}
        fake_time = SimpleNamespace(monotonic=lambda: clock['time'])
        requests = []
        def request(_port, command, prefix):
            requests.append((command, prefix))
            return INFO.copy() if command == 'GET_INFO' else STATUS.copy()
        with patch.object(recorder, 'time', fake_time), \
             patch.object(recorder, 'read_json_request', side_effect=request), \
             patch.object(recorder, 'poll', return_value=(TELEMETRY.copy(), 'utc', 123)):
            legacy = recorder.LegacyOutside(object())
            legacy.prepare()
            clock['time'] = 2.5
            obj, stamp, _ = legacy.poll()
            self.assertEqual(stamp, 'utc')
            self.assertIs(obj['_legacy24v'], True)
            self.assertEqual(obj['_legacyPowerAgeMs'], 2500)
            self.assertTrue(recorder.fresh_environment(obj))
            self.assertNotIn('studyFan', obj)
            self.assertEqual([c for c, _ in requests], ['GET_INFO', 'GET_STATUS'])

    def test_periodic_status_refresh_and_loss_stops(self):
        clock = {'time': 0., 'bad': False}
        fake_time = SimpleNamespace(monotonic=lambda: clock['time'])
        def request(_port, command, _prefix):
            if command == 'GET_INFO': return INFO.copy()
            return {**STATUS, 'power': {'mode': 'battery', 'externalPower': False}} if clock['bad'] else STATUS.copy()
        with patch.object(recorder, 'time', fake_time), \
             patch.object(recorder, 'read_json_request', side_effect=request), \
             patch.object(recorder, 'poll', return_value=(TELEMETRY.copy(), 'utc', 123)):
            legacy = recorder.LegacyOutside(object()); legacy.prepare()
            clock['time'], clock['bad'] = 5., True
            with self.assertRaisesRegex(RuntimeError, '24 V'):
                legacy.poll()

    def test_unrecognized_firmware_or_board_rejected_before_power_change(self):
        variants = [{**INFO, 'boardProfile': 'GLD ATEX MotherBoardGLDVer2'},
                    {**INFO, 'firmwareVersion': '0.8.31'},
                    {**INFO, 'firmwareName': 'not-gld'}]
        for item in variants:
            with self.subTest(item=item), patch.object(recorder, 'read_json_request', return_value=item) as request:
                with self.assertRaisesRegex(RuntimeError, 'bukan firmware'):
                    recorder.LegacyOutside(object()).prepare()
                self.assertEqual(request.call_count, 1)

    def test_reboot_or_non_sht40_rejected(self):
        with patch.object(recorder, 'read_json_request', side_effect=[INFO.copy(), STATUS.copy()]), \
             patch.object(recorder, 'poll', return_value=({**TELEMETRY, 'uptimeMs': 999}, 'utc', 0)):
            legacy = recorder.LegacyOutside(object()); legacy.prepare()
            with self.assertRaisesRegex(RuntimeError, 'uptime'):
                legacy.poll()
        with patch.object(recorder, 'read_json_request', side_effect=[INFO.copy(), STATUS.copy()]), \
             patch.object(recorder, 'poll', return_value=({**TELEMETRY, 'environment': {'sensor': 'other'}}, 'utc', 0)):
            legacy = recorder.LegacyOutside(object()); legacy.prepare()
            with self.assertRaisesRegex(RuntimeError, 'SHT40'):
                legacy.poll()

    def test_get_status_reassembles_fragments_and_sends_one_read_only_request(self):
        payload = ('GLD_STATUS_JSON ' + json.dumps(STATUS) + '\n').encode()
        class Port:
            def __init__(self): self.parts = iter([b'boot\n' + payload[:20], b'', payload[20:]]); self.writes = []
            def write(self, value): self.writes.append(value); return len(value)
            def read(self, _size): return next(self.parts, b'')
        port = Port()
        obj = recorder.read_json_request(port, 'GET_STATUS', 'GLD_STATUS_JSON ', timeout=.2)
        self.assertEqual(obj['power']['mode'], '24v')
        self.assertEqual(port.writes, [b'GET_STATUS\n'])

    def test_status_timeout_does_not_retry(self):
        class Port:
            def __init__(self): self.writes = []
            def write(self, value): self.writes.append(value); return len(value)
            def read(self, _size): return b''
        port = Port()
        with self.assertRaises(TimeoutError):
            recorder.read_json_request(port, 'GET_STATUS', 'GLD_STATUS_JSON ', timeout=.005)
        self.assertEqual(port.writes, [b'GET_STATUS\n'])

    def test_power_evidence_expires_if_telemetry_takes_too_long(self):
        clock = {'time': 0.}
        fake_time = SimpleNamespace(monotonic=lambda: clock['time'])
        def slow_poll(_port):
            clock['time'] = 11.
            return TELEMETRY.copy(), 'utc', 0
        with patch.object(recorder, 'time', fake_time), \
             patch.object(recorder, 'read_json_request', side_effect=[INFO.copy(), STATUS.copy()]), \
             patch.object(recorder, 'poll', side_effect=slow_poll):
            legacy = recorder.LegacyOutside(object()); legacy.prepare()
            with self.assertRaisesRegex(RuntimeError, 'usang'):
                legacy.poll()

    def test_device_uptime_rejects_a_stale_status_from_an_old_buffer(self):
        with patch.object(recorder, 'read_json_request', side_effect=[INFO.copy(), STATUS.copy()]), \
             patch.object(recorder, 'poll', return_value=({**TELEMETRY, 'uptimeMs': 11001}, 'utc', 0)):
            legacy = recorder.LegacyOutside(object()); legacy.prepare()
            with self.assertRaisesRegex(RuntimeError, 'uptime perangkat'):
                legacy.poll()

    def test_bad_outside_is_rejected_before_touching_inside_power(self):
        class Port:
            def close(self): pass
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(recorder, 'OUTPUT', Path(temp)), \
             patch.object(recorder.list_ports, 'comports', return_value=[SimpleNamespace(device='COM6'), SimpleNamespace(device='COM7')]), \
             patch.object(recorder, 'open_port', side_effect=[Port(), Port()]), \
             patch.object(recorder, 'read_json_request', return_value={**INFO, 'firmwareVersion': 'wrong'}), \
             patch.object(recorder, 'set_power') as set_power:
            service = recorder.Recorder()
            service.start('COM6', 'COM7', .5, study=True, outside_mode='gld2_legacy')
            service.thread.join(3)
            self.assertEqual(service.snapshot()['state'], 'error')
            set_power.assert_not_called()

    def test_stale_outside_is_rejected_before_touching_inside_power(self):
        class Port:
            def close(self): pass
        stale = {**TELEMETRY, 'environment': {**TELEMETRY['environment'], 'sampleAgeMs': 5001}}
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(recorder, 'OUTPUT', Path(temp)), \
             patch.object(recorder.list_ports, 'comports', return_value=[SimpleNamespace(device='COM6'), SimpleNamespace(device='COM7')]), \
             patch.object(recorder, 'open_port', side_effect=[Port(), Port()]), \
             patch.object(recorder, 'read_json_request', side_effect=[INFO.copy(), STATUS.copy()]), \
             patch.object(recorder.LegacyOutside, 'poll', return_value=(stale, 'utc', 0)), \
             patch.object(recorder, 'set_power') as set_power:
            service = recorder.Recorder()
            service.start('COM6', 'COM7', .5, study=True, outside_mode='gld2_legacy')
            service.thread.join(3)
            self.assertEqual(service.snapshot()['state'], 'error')
            set_power.assert_not_called()

    def test_legacy_outside_runs_study_and_records_power_evidence(self):
        class Port:
            def close(self): pass
        inside, outside = Port(), Port()
        state = {'power': False, 'sequence': 2000}
        def set_power(_port, enabled): state['power'] = enabled
        def request(_port, command, _prefix):
            return INFO.copy() if command == 'GET_INFO' else STATUS.copy()
        def poll(port):
            state['sequence'] += 1
            if port is outside:
                value = {**TELEMETRY, 'uptimeMs': state['sequence']}
            else:
                value = {'deviceId': 1, 'uptimeMs': state['sequence'], 'study24v': True,
                         'studyFan': False, 'studyValid': [True] * 8,
                         'studyPowerReadbackValid': True,
                         'studyPowerReadbackMask': 255 if state['power'] else 0,
                         'studyPowerReadbackAgeMs': 1,
                         'environment': {'valid': True, 'temperatureC': 30.,
                                         'relativeHumidityPct': 55., 'sampleAgeMs': 1},
                         'sensorPower': {'available': True, 'ready': True,
                                         'channels': [state['power']] * 8},
                         'telemetry': {'valid': True, 'sampleMs': state['sequence'],
                                       'featureOrder': list(recorder.ORDER), 'sensorVoltage': [0.1] * 8}}
            return value, 'utc', time.monotonic_ns()
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(recorder, 'OUTPUT', Path(temp)), \
             patch.object(recorder.list_ports, 'comports', return_value=[SimpleNamespace(device='COM6'), SimpleNamespace(device='COM7')]), \
             patch.object(recorder, 'open_port', side_effect=[inside, outside]), \
             patch.object(recorder, 'read_json_request', side_effect=request), \
             patch.object(recorder, 'set_power', side_effect=set_power), \
             patch.object(recorder, 'poll', side_effect=poll), \
             patch.object(recorder, 'Study', side_effect=lambda: Study(.01, .01)):
            service = recorder.Recorder()
            session = service.start('COM6', 'COM7', 1, study=True, outside_mode='gld2_legacy')
            service.thread.join(14)
            if service.thread.is_alive():
                service.stop(); service.thread.join(3)
                self.fail('Legacy study did not finish in simulation')
            self.assertEqual(service.snapshot()['state'], 'selesai', service.snapshot())
            with open(session['path'], encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertTrue(all(row['catu_24v_luar_sumber'] == 'GET_STATUS' for row in rows))
            self.assertTrue(all(row['catu_24v_luar'] == 'True' for row in rows))
            self.assertEqual(rows[-1]['kejadian'], 'selesai')


if __name__ == '__main__':
    unittest.main()
