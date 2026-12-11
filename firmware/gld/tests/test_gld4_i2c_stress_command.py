"""Static safety contract for the GLD4 diagnostic RUN_I2C_STRESS_JSON command."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]
MAIN = (ROOT / "firmware/gld/src/GldUnifiedMain.cpp").read_text(encoding="utf-8")
PARSER = (ROOT / "firmware/gld/src/GldCommandParser.cpp").read_text(encoding="utf-8")
HEADER = (ROOT / "firmware/gld/include/GldCommandParser.h").read_text(encoding="utf-8")


def handler():
    start = MAIN.index("void onRunI2cStressJson(")
    end = MAIN.index("void onCancelFullScaleSweep()", start)
    return MAIN[start:end]


class I2cStressCommandTest(unittest.TestCase):
    def test_command_is_parsed_named_and_dispatched(self):
        self.assertIn("RunI2cStressJson", HEADER)
        self.assertIn('"RUN_I2C_STRESS_JSON "', PARSER)
        self.assertIn('return "RUN_I2C_STRESS"', MAIN)
        self.assertIn("onRunI2cStressJson(command.payload)", MAIN)

    def test_handler_and_dispatch_are_gated_to_gld4_trial_build(self):
        idx = MAIN.index("void onRunI2cStressJson(")
        self.assertIn("PGL_GLD4_GLD1_NULLING_TRIAL", MAIN[idx - 600:idx])
        d = MAIN.index("onRunI2cStressJson(command.payload)")
        self.assertIn("PGL_GLD4_GLD1_NULLING_TRIAL", MAIN[d - 200:d])
        self.assertIn("diagnostic build only", MAIN[d:d + 300])

    def test_never_writes_nvs_or_profile_and_uses_fixed_gain64(self):
        h = handler()
        for forbidden in ("Preferences", "saveNullingProfile", "saveCompleteNullingProfile",
                          "nvs", "writeDacPersistent", "readChannel("):
            self.assertNotIn(forbidden, h)
        self.assertIn("readChannelFixedGain64", h)
        self.assertIn("reading.gain != 64u", h)

    def test_restores_dac_and_power_and_invalidates_on_failed_restore(self):
        h = handler()
        self.assertIn("restoreCode[ch]", h)
        self.assertIn("outputsBefore", h)
        self.assertRegex(h, r"if \(!restoreOk\) \{\s*dacReady = false;")
        self.assertIn("Wire.setClock(100000U)", h)

    def test_bounds_and_mode_guard(self):
        h = handler()
        self.assertIn("iterations > 500", h)
        self.assertIn("150000UL", h)
        self.assertIn("GldMode::INFERENCE", h)
        self.assertRegex(h, r"clockHz != 100000U && clockHz != 50000U")


if __name__ == "__main__":
    unittest.main()
