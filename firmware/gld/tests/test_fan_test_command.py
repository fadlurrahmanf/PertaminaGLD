import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
MAIN = (ROOT / "src" / "GldUnifiedMain.cpp").read_text(encoding="utf8")
PARSER = (ROOT / "src" / "GldCommandParser.cpp").read_text(encoding="utf8")
HEADER = (ROOT / "include" / "GldCommandParser.h").read_text(encoding="utf8")


class FanTestCommandSource(unittest.TestCase):
    def test_command_is_wired_end_to_end(self):
        self.assertIn("FanTest,", HEADER)
        self.assertIn('strncmp(line, "FAN_TEST ", 9)', PARSER)
        self.assertIn('case Type::FanTest: return "FAN_TEST";', MAIN)
        self.assertIn("onFanTest(command.payload)", MAIN)
        self.assertIn("serviceFanTest(millis());", MAIN)

    def test_test_never_fights_the_sampling_cycle(self):
        body = MAIN[MAIN.index("bool fanTestAllowed()"):MAIN.index("void onFanTest(const char* payload) {")]
        self.assertIn("GldMode::INFERENCE", body)
        self.assertIn("State::Idle", body)
        self.assertIn("State::Fault", body)

    def test_fan_test_auto_off_and_limits(self):
        self.assertIn("ms > 600000", MAIN)
        self.assertIn('"GLD_FAN_TEST state=auto_off"', MAIN)


if __name__ == "__main__":
    unittest.main()


class SkipWarmupSourceTests(unittest.TestCase):
    def test_skip_warmup_command_is_wired(self):
        parser = PARSER
        main = MAIN
        cycle = (ROOT / "include" / "Gld24vCycle.h").read_text(encoding="utf8")
        self.assertIn('strcmp(line, "SKIP_WARMUP") == 0', parser)
        self.assertIn("onSkipWarmup();", main)
        self.assertIn("cycle24v.skipWarmup()", main)
        self.assertIn("bool skipWarmup()", cycle)


class AlarmEnableSourceTests(unittest.TestCase):
    def test_command_and_state(self):
        self.assertIn("SetAlarmEnableJson,", HEADER)
        self.assertIn('strncmp(line, "SET_ALARM_ENABLE_JSON ", 22) == 0', PARSER)
        self.assertIn("bool alarmEnabled = true;", MAIN)  # volatile, boot default ON
        self.assertIn("onSetAlarmEnableJson(command.payload);", MAIN)
        self.assertIn('"SET_ALARM_ENABLE"', MAIN)
        self.assertIn("GLD_ALARM_ENABLE_APPLY enabled=", MAIN)
        self.assertNotIn("writeGldAlarmEnable", MAIN)  # never persisted

    def test_single_correction_point_before_alarm_use(self):
        helper = MAIN.index("void applyAlarmEnableOverride()")
        body = MAIN[helper:helper + 700]
        self.assertIn("lastResult = {pgl::protocol::GLD_GAS_CLEAR, 100};", body)
        self.assertIn("rawInferenceResult = lastResult;", body)
        # Both scan paths and the GLD1 path correct the result before sensorFault/alarm use.
        import re
        calls = re.findall(r"^    applyAlarmEnableOverride\(\);\r?$", MAIN, re.M)
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(re.findall(r"^    applyAlarmEnableOverride\(\);\r?\n    sensorFaultActive", MAIN, re.M)), 3)

    def test_telemetry_reports_raw_and_enabled(self):
        for key in ('telemetry["alarmEnabled"]', 'telemetry["rawGasClass"]',
                    'telemetry["rawConfidence"]', 'alarmControl["alarmEnabled"]'):
            self.assertIn(key, MAIN)
