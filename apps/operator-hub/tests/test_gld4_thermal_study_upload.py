"""Thermal-study uploads keep NVS and never reuse a changed serial stream."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from test_gld4_cycle_bench import GLD4CycleBench, hub

ROOT = Path(__file__).resolve().parents[3]


class ThermalStudyUpload(GLD4CycleBench):
    def setup_study(self):
        self.package['manifest']['environment'] = hub.GLD4_THERMAL_STUDY_ENV
        self.payload['model'] = 'gld4_thermal_study'
        self.state['info']['model'] = {'activeNullingProfileId': 0}

    def test_study_comparator_does_not_require_mq_nulling_and_preserves_nvs(self):
        self.setup_study()
        calls = self.execute()
        self.assertEqual(calls[-1][1]['env'], hub.GLD4_THERMAL_STUDY_ENV)
        self.assertEqual(calls[-1][1]['expectedTelemetryStream'], 'same-board')
        self.assertIs(calls[-1][1]['resetNvs'], False)

    def test_study_still_requires_same_live_stream_and_24v(self):
        self.setup_study()
        with self.assertRaisesRegex(RuntimeError, 'serial stream'):
            self.execute(state={**self.state, 'telemetryStream': None})
        with self.assertRaises(RuntimeError):
            self.execute(state={**self.state, 'info': {**self.state['info'], 'power': {'mode': 'battery', 'externalPower': False}}})
        with self.assertRaises(ValueError):
            self.execute(payload={**self.payload, 'resetNvs': True})

    def test_study_hidden_from_regular_model_picker(self):
        with mock.patch.object(hub, 'package_manifest_summary', return_value={'available': True}):
            options = hub.firmware_package_options()['gld']
        self.assertEqual(options['environments']['gld4_thermal_study'], hub.GLD4_THERMAL_STUDY_ENV)
        self.assertNotIn(hub.GLD4_THERMAL_STUDY_ENV, [item['environment'] for item in options['models']])

    def legacy_com7_state(self):
        return {**self.state, 'info': {**self.state['info'], 'boardProfile': 'GLD2 WROOM-1U-N16R8',
                                       'firmwareVersion': '0.8.30', 'model': {'activeNullingProfileId': 0}}}

    def test_explicit_legacy_com7_study_migration_preserves_nvs_and_stream(self):
        self.setup_study()
        with mock.patch.dict(hub.os.environ, {'GLD4_STUDY_COM7_LEGACY_CONFIRMED': '1'}):
            calls = self.execute(state=self.legacy_com7_state())
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], '/api/firmware/upload')
        self.assertEqual(calls[0][1]['env'], hub.GLD4_THERMAL_STUDY_ENV)
        self.assertEqual(calls[0][1]['port'], 'COM7')
        self.assertEqual(calls[0][1]['expectedTelemetryStream'], 'same-board')
        self.assertIs(calls[0][1]['resetNvs'], False)
        self.assertNotIn('initialFirmware', calls[0][1])

    def test_legacy_study_refuses_without_explicit_process_confirmation(self):
        self.setup_study()
        for value in (None, '', '0', 'true', 'yes', ' 1'):
            flags = {} if value is None else {'GLD4_STUDY_COM7_LEGACY_CONFIRMED': value}
            with self.subTest(value=value), mock.patch.dict(hub.os.environ, flags, clear=True), self.assertRaises(RuntimeError):
                self.execute(state=self.legacy_com7_state())

    def test_legacy_study_refuses_other_board_version_port_power_and_stream(self):
        self.setup_study()
        base = self.legacy_com7_state()
        scenarios = [
            ('other board', self.payload, {**base, 'info': {**base['info'], 'boardProfile': 'WROOM-1U-N16R8'}}),
            ('other version', self.payload, {**base, 'info': {**base['info'], 'firmwareVersion': '0.8.31'}}),
            ('missing version', self.payload, {**base, 'info': {**base['info'], 'firmwareVersion': None}}),
            ('different COM', {**self.payload, 'port': 'COM6'}, {**base, 'port': 'COM6'}),
            ('battery', self.payload, {**base, 'info': {**base['info'], 'power': {'mode': 'battery', 'externalPower': False}}}),
            ('24v flag false', self.payload, {**base, 'info': {**base['info'], 'power': {'mode': '24v', 'externalPower': False}}}),
            ('24v flag numeric', self.payload, {**base, 'info': {**base['info'], 'power': {'mode': '24v', 'externalPower': 1}}}),
            ('no stream', self.payload, {**base, 'telemetryStream': ''}),
            ('missing stream', self.payload, {**base, 'telemetryStream': None}),
        ]
        with mock.patch.dict(hub.os.environ, {'GLD4_STUDY_COM7_LEGACY_CONFIRMED': '1'}):
            for name, payload, state in scenarios:
                with self.subTest(name=name), self.assertRaises(RuntimeError):
                    self.execute(payload=payload, state=state)
            for changes in ({'resetNvs': True}, {'initialFirmware': True}, {'benchConfirmed': False}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    self.execute(payload={**self.payload, **changes}, state=base)

    def test_legacy_exception_cannot_enable_other_candidate(self):
        self.setup_study()
        state = self.legacy_com7_state()
        state['info']['model']['activeNullingProfileId'] = 1
        with mock.patch.dict(hub.os.environ, {'GLD4_STUDY_COM7_LEGACY_CONFIRMED': '1'}):
            for other_model in ('gld4_cycle_bench', 'gld4_dataset_bench', 'gld4_model_1_bench', 'gld4_model_2_bench', 'gld4_model_3_bench'):
                with self.subTest(model=other_model), self.assertRaises(RuntimeError):
                    self.execute(payload={**self.payload, 'model': other_model}, state=state)

    def test_study_connection_waits_boundedly_for_fresh_identity_without_extra_write(self):
        calls = []
        def child(_host, _device, method, path, data=None, **_kwargs):
            calls.append((method, path, data))
            if path.startswith('/api/serial/status'):
                return {'connected': True, 'port': 'COM7', 'telemetryStream': 'stream'}
            if path.startswith('/api/serial/recent'):
                return {'sequence': 17, 'lines': []}
            return {}
        with (mock.patch.object(hub, 'child_request', side_effect=child),
              mock.patch.object(hub, 'recent_matching', side_effect=[{'deviceId': '1001'}, {}]) as matching):
            state = hub.simple_device_state('127.0.0.1', 'gld', query=True, info_timeout=30.0)
        self.assertEqual(state['info']['deviceId'], '1001')
        self.assertEqual(matching.call_args_list[0].args[-1], 30.0)
        self.assertEqual(matching.call_args_list[1].args[-1], 2.5)
        writes = [data['line'] for method, path, data in calls if method == 'POST' and path == '/api/serial/write']
        self.assertEqual(writes, ['GET_INFO', 'GET_STATUS'])

    def test_only_study_gld_connect_uses_extended_identity_wait(self):
        state = {'connected': True, 'port': 'COM7', 'info': {'deviceId': '1001'}}
        for device, study, expected in [('gld', True, 30.0), ('gld', False, None), ('ch', True, None)]:
            with self.subTest(device=device, study=study), \
                 mock.patch.object(hub, 'child_request', return_value={}), \
                 mock.patch.object(hub, 'simple_device_state', return_value=dict(state)) as get_state, \
                 mock.patch.object(hub, 'add_activity'), mock.patch.object(hub, 'json_response'):
                self.handler._simple_connect({'device': device, 'port': 'COM7', 'thermalStudy': study})
                self.assertEqual(get_state.call_args.kwargs.get('info_timeout'), expected)


class ThermalStudyChildGuard(TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        sys.path.insert(0, str(ROOT / 'apps/gld-operator'))
        spec = importlib.util.spec_from_file_location('gld_thermal_child_test', ROOT / 'apps/gld-operator/bridge.py')
        cls.child = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.child)

    def test_child_rejects_missing_or_changed_stream_before_serial_access(self):
        b = self.child
        env = b.GLD4_THERMAL_STUDY_ENV
        payload = {'env': env, 'port': 'COM7', 'targetDeviceId': '1001', 'benchConfirmed': True, 'resetNvs': False}
        serial = SimpleNamespace(status=lambda: {'connected': True, 'port': 'COM7', 'telemetryStream': 'live'})
        manifest = {'environment': env, 'boardProfile': 'GLD ATEX MotherBoardGLDVer2'}
        with (mock.patch.object(b, 'validate_firmware_package', return_value=(manifest, [])),
              mock.patch.object(b, 'validate_gld4_bench_image'),
              mock.patch.object(b, '_require_flash_reservation'),
              mock.patch.object(b, 'slot_holding_port', return_value=1),
              mock.patch.object(b, 'get_serial_bridge', return_value=serial)):
            for stream in (None, 'other-stream'):
                with self.subTest(stream=stream), self.assertRaisesRegex(RuntimeError, 'serial connection changed'):
                    b._firmware_upload_reserved({**payload, 'expectedTelemetryStream': stream})
