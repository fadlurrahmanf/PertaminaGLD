"""Static contract tests for GLD4 sequential (one sensor rail at a time) nulling."""
import re
import unittest
from pathlib import Path

GLD = Path(__file__).resolve().parents[1]
MAIN = (GLD / "src/GldUnifiedMain.cpp").read_text(encoding="utf-8")
SVC = (GLD / "src/GldNullingService.cpp").read_text(encoding="utf-8")
HDR = (GLD / "include/GldNullingService.h").read_text(encoding="utf-8")
INI = (GLD.parent / "platformio.ini").read_text(encoding="utf-8")
SEQ_IF = "PGL_GLD4_SEQUENTIAL_NULLING"


def body(src, start, end):
    a = src.index(start)
    return src[a:src.index(end, a)]


class SequentialNullingTest(unittest.TestCase):
    def test_flag_only_in_candidate_env(self):
        env = body(INI, "[env:gld_atex_model_1_running_dataset_candidate]", "; Thermal-study")
        self.assertIn("-DPGL_GLD4_SEQUENTIAL_NULLING=1", env)
        self.assertEqual(INI.count("PGL_GLD4_SEQUENTIAL_NULLING=1"), 3)  # Model 1, 2, 3

    def test_service_hooks_are_optional_and_ordered(self):
        self.assertIn("struct GldNullingChannelHooks", HDR)
        self.assertIn("const GldNullingChannelHooks* hooks = nullptr", HDR)
        loop = body(SVC, "const bool sequential =", "out.profile.dacCode[ch]")
        self.assertLess(loop.index("hooks->prepare(ch)"), loop.index("nullOneChannel("))
        self.assertLess(loop.index("nullOneChannel("), loop.index("hooks->commit("))
        self.assertLess(loop.index("hooks->commit("), loop.index("hooks->finish(ch)"))
        # failed preparation is retried exactly once
        self.assertEqual(loop.count("hooks->prepare(ch)"), 2)
        # the all-sensor warmup only runs without hooks
        self.assertRegex(SVC, r"hooks == nullptr \|\| hooks->prepare == nullptr\) \{\s+warmupAllSensorsWithCountdown")

    def test_one_rail_at_a_time_and_off_after(self):
        prep = body(MAIN, "bool gld4SeqPrepare(", "bool gld4SeqCommit(")
        self.assertIn("1u << pgl::gld::board::SENSOR_TO_POWER_EN[ch]", prep)
        self.assertIn('gld4SeqSetRails(mask, "prepare")', prep)
        fin = body(MAIN, "void gld4SeqFinish(", "pgl::gld::GldNullingServiceResult runNullingServiceWithMcpIsolation")
        self.assertIn("PCF8574_ALL_LOAD_SWITCHES_OFF", fin)
        self.assertIn("readOutputs(live) && live == mask", MAIN)

    def test_stability_rule_and_timeout(self):
        self.assertIn("GLD4_SEQ_STABLE_TIMEOUT_MS = 600000UL", MAIN)
        prep = body(MAIN, "bool gld4SeqPrepare(", "bool gld4SeqCommit(")
        self.assertIn("gld4SeqStability.channel(now, ch, st) && st.stable", prep)
        self.assertNotRegex(prep, r"[0-9.]+f?\s*(mV|V)\b.*threshold")
        self.assertIn("NULLING_SEQ_STABLE_TIMEOUT", prep)

    def test_all_stable_gate_removed_only_in_sequential_build(self):
        self.assertRegex(MAIN, r"#if defined\(PGL_GLD4_SEQUENTIAL_NULLING\) && PGL_GLD4_SEQUENTIAL_NULLING\s+constexpr bool GLD4_NULLING_REQUIRES_ALL_STABLE = false;\s+#else\s+constexpr bool GLD4_NULLING_REQUIRES_ALL_STABLE = true;")
        self.assertIn("newMode == pgl::gld::GldMode::NULLING && GLD4_NULLING_REQUIRES_ALL_STABLE", MAIN)
        retry = body(MAIN, "void runNullingRetryAttempt()", "nullingRetryArmed = false;")
        self.assertIn("GLD4_NULLING_REQUIRES_ALL_STABLE &&", retry)
        # power, mode and hardware readiness gates remain
        self.assertIn("Nulling memerlukan 24 V dan semua daya sensor ON", MAIN)

    def test_no_step_by_step_scan_after_confirm(self):
        self.assertNotIn("GLD4_KNEE_TRACKING", SVC)
        # the older step-by-step knee scan runs only for callers without a repeat loop
        self.assertIn("retryFrom == nullptr && !found && (ch == 3u || ch == 7u)", SVC)

    def test_no_cross_repeats_exponential_and_binary(self):
        self.assertIn("*retryFrom = (!found && belowTarget == candidateCount) ? end : 0;", SVC)
        self.assertIn("kMaxSearchRounds = 8", SVC)
        self.assertIn("static_cast<uint16_t>(searchFrom)", SVC)
        self.assertIn("reason=no_cross_after_repeat", SVC)

    def test_noisy_reading_at_target_goes_to_binary_not_failure(self):
        self.assertIn("if (mixedRecheck) crossed = true;", SVC)
        self.assertIn("crossed = true;  // at the crossing, not an error", SVC)

    def test_baseline_is_ten_reads_at_mcp_zero(self):
        self.assertIn("constexpr uint8_t kBaselineReads = 10;", SVC)
        self.assertIn("ads, ch, 1, \"baseline\", 0, logFn, tickFn", SVC)

    def test_acceptance_rules_unchanged(self):
        self.assertIn("if (bestCode <= 50u)", SVC)
        self.assertIn("mode=confirm_initial_only", SVC)
        self.assertEqual(SVC.count("constexpr uint8_t kMaxConfirmAttempts = 1;"), 1)

    def test_commit_always_persists_to_mcp_eeprom(self):
        commit = body(MAIN, "bool gld4SeqCommit(", "void gld4SeqFinish(")
        self.assertIn("dac.writeDacPersistent(ch, code)", commit)
        self.assertNotIn("matches", commit)
        self.assertNotIn("dac.writeDac(ch, code)", commit)

    def test_final_verify_rereads_only_in_sequential_build(self):
        v = body(MAIN, "bool verifyAllOnNullingProfile(const pgl::gld::GldNullingProfile& profile, const char* source) {", "void printBootIcReport(")
        self.assertIn("NULLING_ALL_ON_DAC_REREAD", v)
        self.assertIn("PGL_GLD4_SEQUENTIAL_NULLING", v)
        self.assertIn("readback != expected", v)

    def test_save_requires_all_commit_verifications_in_sequential_build(self):
        self.assertIn("bool verifyCommittedNullingProfile(const char* source) {", MAIN)
        h = body(MAIN, "bool verifyCommittedNullingProfile(const char* source) {", "void printBootIcReport(")
        self.assertIn("runtimeMcpReadbackVerified[ch]", h)
        self.assertIn("return false;", h)
        self.assertIn('verifyCommittedNullingProfile("nulling_before_save")', MAIN)
        self.assertIn('verifyAllOnNullingProfile(toSave, "nulling_before_save")', MAIN)

    def test_running_observes_sensors_while_waiting_for_sampling(self):
        self.assertIn("previousState == State::Warmup", MAIN)
        i = MAIN.index("previousState == State::Warmup")
        blk = MAIN[i - 400:i + 700]
        self.assertIn("runScan(true, nullptr, nullptr, true)", blk)  # captureOnly: no inference
        self.assertIn("cycle24v.waitingForNextCycle()", blk)
        i = MAIN.index("cycle24vLastSample = now - SCAN_INTERVAL_MS;")
        self.assertIn("movingAvg.reset()", MAIN[i - 200:i])

    def test_mcp_preflight_and_commit_verified(self):
        prep = body(MAIN, "bool gld4SeqPrepare(", "bool gld4SeqCommit(")
        self.assertIn("dac.writeDac(ch, 0)", prep)
        self.assertIn("readback == 0", prep)
        com = body(MAIN, "bool gld4SeqCommit(", "void gld4SeqFinish(")
        self.assertIn("dac.writeDacPersistent(ch, code)", com)
        self.assertIn("dac.readDac(ch, readback)", com)
        self.assertIn("read && readback == code", com)

    def test_failsafe_all_or_nothing(self):
        iso = body(MAIN, "(void)channelMask;  // sequential", "#else\npgl::gld::GldNullingServiceResult runNullingServiceWithMcpIsolation")
        self.assertIn("restore_all_on", iso)
        self.assertIn("applySavedNullingProfileOnly()", iso)
        self.assertIn("result.successCount == pgl::gld::board::SENSOR_COUNT", iso)
        self.assertIn("nullingProfileApplied = false", iso)
        # retries always run every channel
        self.assertRegex(MAIN, r"nullingRetryChannelMask = 0xFFu;\n#endif\n\s+nextNullingRetryMs")

    def test_profile_saved_only_after_readback(self):
        init = body(MAIN, "bool initNulling(", "const char* nullingRetryReason")
        a = init.index("init_nulling_before_save")
        self.assertLess(a, init.index("pgl::gld::saveNullingProfile(toSave)"))
        # sequential build never re-writes eight DACs with all rails on after saving
        seq_part = body(init, "init_nulling_before_save", "#else")
        self.assertNotIn("dac.writeDac(", seq_part)

    def test_no_all_on_preflight_sweep_in_sequential_build(self):
        pre = body(MAIN, "bool runNullingMcpWritePreflight(", "bool armNullingMcpIsolation")
        i = pre.index(SEQ_IF)
        self.assertLess(i, pre.index("dac.writeDac(channel, 0)"))
        self.assertIn("return true;", pre[i:pre.index("dac.writeDac(channel, 0)")])

    def test_gain_64_untouched(self):
        self.assertIn("NULLING_FIXED_GAIN gain=64", SVC)
        self.assertIn("reading.gain != 64u", SVC)

    def test_raise_mcp_before_stability_wait(self):
        prep = body(MAIN, "bool gld4SeqPrepare(uint8_t ch) {", "bool gld4SeqCommit(")
        self.assertIn("gld4SeqRaise(ch, raisedValue)", prep)
        self.assertLess(prep.index("gld4SeqRaise(ch, raisedValue)"), prep.index("gld4SeqStability.reset()"))
        # the zero preflight still happens only AFTER the sensor is stable
        self.assertLess(prep.index("NULLING_SEQ_STABLE ch"), prep.index("dac.writeDac(ch, 0)"))

    def test_raise_constants_and_logs(self):
        self.assertIn("GLD4_SEQ_RAISE_STEP = 200", MAIN)
        self.assertIn("GLD4_SEQ_RAISE_MAX = 4000", MAIN)
        self.assertIn("GLD4_SEQ_RAISE_MIN_V = 0.020f", MAIN)
        for tag in ("NULLING_SEQ_RAISE ", "NULLING_SEQ_RAISE_DONE", "NULLING_SEQ_RAISE_FAIL", "NULLING_SEQ_OBS"):
            self.assertIn(tag, MAIN)
        self.assertIn("mcp=%u voltage=%.6f", MAIN)

    def test_jump_settle_waits_after_large_mcp_jump(self):
        self.assertIn("GLD4_JUMP_CODES = 8", SVC)
        self.assertIn("GLD4_JUMP_SETTLE_MS = 1000", SVC)
        ramp = body(SVC, "bool writeDacRamped(", "void emitStability(")
        self.assertIn("g_jumpSettlePending = true", ramp)
        st = body(SVC, "void settle(GldNullingTickFn tickFn) {", "// Chunked delay")
        self.assertIn("g_jumpSettlePending", st)

    def test_flat_at_floor_is_not_stable(self):
        prep = body(MAIN, "bool gld4SeqPrepare(uint8_t ch) {", "bool gld4SeqCommit(")
        self.assertIn("r.voltage < GLD4_SEQ_RAISE_MIN_V", prep)
        self.assertIn("NULLING_SEQ_OUT_OF_RANGE", prep)
        # the out-of-range check must come before a reading is accepted as stable
        self.assertLess(prep.index("NULLING_SEQ_OUT_OF_RANGE"), prep.index("NULLING_SEQ_STABLE ch"))
        self.assertIn("gld4SeqRaise(ch, raisedValue)", prep[prep.index("NULLING_SEQ_OUT_OF_RANGE"):])


if __name__ == "__main__":
    unittest.main()
