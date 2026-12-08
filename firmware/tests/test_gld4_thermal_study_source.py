"""Source/preprocessor contracts only; these are not physical-device proof."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'firmware/gld/src/GldUnifiedMain.cpp'
CXX = os.environ.get('CXX', str(Path.home() / '.platformio/packages/toolchain-gccmingw32/bin/g++.exe'))
FLAGS = ['-DPGL_GLD_DATASET_WORKFLOW=1', '-DPGL_GLD_DATASET_WIFI=1',
         '-DPGL_GLD_24V_CYCLE_CANDIDATE=1', '-DPGL_GLD4_HOTSPOT_MODE=1',
         '-DPGL_GLD_BOARD_PROFILE_GLD2=1', '-DPGL_GLD_BOARD_PROFILE_GLD_ATEX=1']
TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]', re.DOTALL)


def function(source, signature):
    start = source.index(signature)
    opening = source.index('{', start)
    depth = 0
    for match in TOKEN.finditer(source, opening):
        token = match.group(0)
        if token == '{':
            depth += 1
        elif token == '}':
            depth -= 1
            if depth == 0:
                return source[start:match.end()]
    raise AssertionError('unclosed function: ' + signature)


def selected(source, study):
    """Evaluate real C preprocessor guards, not an approximate string filter."""
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / 'fragment.cpp'
        path.write_text(source, encoding='utf-8')
        env = dict(os.environ)
        env['PATH'] = str(Path(CXX).parent) + os.pathsep + env.get('PATH', '')
        result = subprocess.run([CXX, '-E', '-P', '-x', 'c++', *FLAGS,
                                 '-DPGL_GLD4_STUDY=' + str(int(study)), str(path)],
                                capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
        if result.returncode:
            raise AssertionError('preprocessing failed: ' + result.stderr)
        return result.stdout


class StudyFirmwareContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding='utf-8')
        cls.loop = function(cls.source, 'void loop() {')

    def test_study_build_is_explicitly_opt_in(self):
        ini = (ROOT / 'firmware/platformio.ini').read_text(encoding='utf-8')
        start = ini.index('[env:gld4_dual_thermal_study]')
        end = ini.find('\n[', start + 1)
        study = ini[start:end]
        self.assertIn('extends = env:gld_atex_model_1_running_dataset_candidate', study)
        self.assertIn('-DPGL_GLD4_STUDY=1', study)
        self.assertEqual(ini.count('-DPGL_GLD4_STUDY=1'), 1)

    def test_boot_mode_is_ram_only_and_does_not_consume_nvs_intent(self):
        marker = '    // Final hotspot is additive: keep the ordinary stored boot intent.'
        pos = self.source.index(marker)
        start = self.source.rfind('#if defined(PGL_GLD4_STUDY)', 0, pos)
        end = self.source.index('    logPrintln("");', pos)
        block = self.source[start:end]
        study = selected(block, True)
        self.assertIn('currentMode = pgl::gld::GldMode::INFERENCE;', study)
        for forbidden in ('readGldMode(', 'writeGldMode(', 'switchGldMode(', 'saveNullingProfile('):
            self.assertNotIn(forbidden, study, 'study mode must not consume/write the saved NVS mode')
        self.assertIn('readGldMode(', selected(block, False))

    def test_power_recovery_does_not_consume_saved_mode_or_restart_study(self):
        recovery = function(self.source, 'void applyRuntimePowerReading(')
        study, normal = selected(recovery, True), selected(recovery, False)
        self.assertNotIn('readGldMode(', study)
        self.assertNotIn('writeGldMode(', study)
        self.assertNotIn('DATASET_POWER_RECOVERY_RESTART', study)
        self.assertIn('readGldMode()', normal)
        self.assertIn('DATASET_POWER_RECOVERY_RESTART', normal)

    def test_comparator_without_mq_skips_only_expensive_mcp_edge_probe(self):
        diagnostic = function(self.source, 'BootDiagnosticsResult runBootHardwareDiagnostics(')
        study, normal = selected(diagnostic, True), selected(diagnostic, False)
        self.assertIn('const bool shouldProbeMcpControl = result.i2c.mcpOkCount > 0;', study)
        self.assertIn('const bool shouldProbeMcpControl = true;', normal)
        for build in (study, normal):
            self.assertIn('if (rootI2cReadyForMcpControl && shouldProbeMcpControl)', build)
            self.assertIn('result.mcpControl = testBootMcpControl(externalPower);', build)
        self.assertIn('reason=root_or_mcp_unavailable', study)
        self.assertIn('reason=root_i2c_unavailable', normal)

    def test_hotspot_stays_inactive_but_sht_and_serial_loop_remain(self):
        begin = function(self.source, 'void beginDatasetWorkflowIfNeeded() {')
        study_begin = selected(begin, True)
        self.assertRegex(study_begin, r'beginDatasetWorkflowIfNeeded\(\)\s*\{\s*return;')
        study_loop = selected(self.loop, True)
        self.assertNotIn('serviceGld4HotspotMode(millis())', study_loop)
        self.assertNotIn('datasetworkflowwifi::refreshRuntime(', study_loop)
        self.assertIn('serviceSht40();', study_loop)
        self.assertIn('serviceGld4HotspotMode(millis())', selected(self.loop, False))

    def test_study_suppresses_boot_recovery_restarts_for_missing_mq(self):
        recovery = function(self.source, 'void armBootReportRecoveryIfNeeded(')
        study = selected(recovery, True)
        prefix = study[study.index('{') + 1:study.index('return;')]
        self.assertIn('bootRecoveryArmed = false;', prefix)
        self.assertIn('bootRecoveryRestartAllowed = false;', prefix)
        self.assertNotIn('restart(', prefix)
        ordinary = selected(recovery, False)
        self.assertNotIn('GLD4_STUDY_BOOT_RECOVERY', ordinary)

    def test_power_control_requires_all_24v_and_actual_readback(self):
        handler = function(self.source, 'void onSetSensorPowerJson(const char* payload) {')
        study = selected(handler, True)
        self.assertNotIn('cyclic acquisition owns sensor power', study)
        self.assertIn('!all || !external24VPowerMode', study)
        write = study.index('pcf8574.writeOutputs(next)')
        read = study.index('pcf8574.readOutputs(studyReadback)')
        ok = study.index('emitCommandAck("SET_SENSOR_POWER", "ok"')
        self.assertLess(write, read)
        self.assertLess(read, ok)
        self.assertIn('studyReadback != next', study)
        self.assertIn('gld4StudyPowerReadbackValid = false;', study)
        self.assertIn('gld4StudyPowerReadbackValid = true;', study)
        for forbidden in ('writeGldMode(', 'switchGldMode(', 'saveNullingProfile(', 'Preferences '):
            self.assertNotIn(forbidden, study)
        self.assertIn('cyclic acquisition owns sensor power', selected(handler, False))

    def test_periodic_real_pcf_readback_and_age_are_exported(self):
        study_loop = selected(self.loop, True)
        self.assertIn('studyPowerNow - lastStudyPowerReadAttempt >= 500', study_loop)
        self.assertIn('pcf8574.readOutputs(mask)', study_loop)
        self.assertIn('gld4StudyPowerReadbackValid = pcfReady && pcf8574.ready()', study_loop)
        self.assertIn('gld4StudyPowerReadbackMs = studyPowerNow', study_loop)
        telemetry = selected(function(self.source, 'void emitTelemetryJson() {'), True)
        for field in ('studyPowerReadbackValid', 'studyPowerReadbackMask', 'studyPowerReadbackAgeMs', 'study24v'):
            self.assertIn('doc["' + field + '"]', telemetry)
        self.assertIn('millis() - gld4StudyPowerReadbackMs', telemetry)

    def test_raw_channels_have_independent_validity_and_nonstudy_keeps_moving_average(self):
        scan = function(self.source, 'bool runScan(bool requireCompleteBatch = false')
        study, ordinary = selected(scan, True), selected(scan, False)
        self.assertIn('gld4StudyValid[ch] = readings[ch].status == pgl::gld::GldAds1256Status::Ok && !readings[ch].saturated', study)
        self.assertIn('latestSensorVoltage[ch] = gld4StudyValid[ch] ? readings[ch].voltage : NAN;', study)
        self.assertNotIn('gld4StudyValid[ch] = allValid', study)
        self.assertIn('latestSensorVoltage[ch] = mavVoltage[ch];', ordinary)
        telemetry = selected(function(self.source, 'void emitTelemetryJson() {'), True)
        self.assertIn('studyValid.add(gld4StudyValid[ch])', telemetry)

    def test_study_fan_scheduler_runs_only_after_hold_released(self):
        study = selected(self.loop, True)
        self.assertIn('if (gld4StudyHold)', study)
        self.assertIn('gld4StudyFan.start(now)', study)
        self.assertIn('gld4StudyFanOn = gld4StudyFan.tick(now)', study)
        self.assertIn('optionalDigitalWrite(pgl::gld::board::PIN_DC_FAN, gld4StudyFanOn ? HIGH : LOW)', study)
        self.assertIn('runScan(true, nullptr, nullptr, true)', study)
        self.assertNotIn('service24vCycle(now)', study)
        self.assertIn('service24vCycle(now)', selected(self.loop, False))
        fan = (ROOT / 'firmware/gld/include/Gld4ThermalStudyFan.h').read_text(encoding='utf-8')
        self.assertIn('cycle_(180000, 120000, 10, true)', fan)


if __name__ == '__main__':
    unittest.main()
