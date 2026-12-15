#include "GldNullingService.h"

#include <Arduino.h>
#include <Preferences.h>

#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "BoardPins.h"
#include "Gld4AdaptiveNullingExperiment.h"

// Test build: after a large MCP jump the sensor output shows a transient that
// has not decayed after the normal 10 ms settle. Wait longer before reading.
#if defined(PGL_GLD4_GLD1_NULLING_TRIAL) && PGL_GLD4_GLD1_NULLING_TRIAL && defined(PGL_GLD4_SEQUENTIAL_NULLING) && PGL_GLD4_SEQUENTIAL_NULLING
#define GLD4_JUMP_SETTLE 1
#else
#define GLD4_JUMP_SETTLE 0
#endif
#if GLD4_JUMP_SETTLE
constexpr uint16_t GLD4_JUMP_CODES = 8;
constexpr uint32_t GLD4_JUMP_SETTLE_MS = 1000;
static bool g_jumpSettlePending = false;
#endif

#ifndef PGL_GLD4_GLD1_NULLING_TRIAL
#define PGL_GLD4_GLD1_NULLING_TRIAL 0
#endif
#if PGL_GLD4_GLD1_NULLING_TRIAL && (!PGL_GLD_BOARD_PROFILE_GLD_ATEX || !PGL_GLD_BOARD_PROFILE_GLD2 || (defined(PGL_GLD1_FAST_NULLING) && PGL_GLD1_FAST_NULLING) || (defined(PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT) && PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT))
#error "GLD4 GLD1 nulling trial requires ATEX profile and excludes other trials"
#endif
#if (defined(PGL_GLD1_FAST_NULLING) && PGL_GLD1_FAST_NULLING && PGL_GLD_BOARD_PROFILE_WROOM_U1_N16R8 && !PGL_GLD_BOARD_PROFILE_GLD2) || PGL_GLD4_GLD1_NULLING_TRIAL
#define PGL_GLD1_LEGACY_PATH_FOR_SERVICE 1
#else
#define PGL_GLD1_LEGACY_PATH_FOR_SERVICE 0
#endif

#ifndef PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
#define PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT 0
#endif
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT && (!PGL_GLD_BOARD_PROFILE_GLD_ATEX || !PGL_GLD_BOARD_PROFILE_GLD2 || (defined(PGL_GLD1_FAST_NULLING) && PGL_GLD1_FAST_NULLING))
#error "GLD4 adaptive nulling experiment requires the GLD4 ATEX board profile, without GLD1 fast nulling"
#endif

namespace pgl::gld {

namespace {

#if PGL_GLD1_LEGACY_PATH_FOR_SERVICE
// The three GLD1 model environments share this deterministic path. Keep GLD2
// and other board profiles on the shared stability/recovery path below.
constexpr bool GLD1_LEGACY_DETERMINISTIC_NULLING = true;
constexpr bool GLD1_STABILITY_GUARD = true;
#else
constexpr bool GLD1_LEGACY_DETERMINISTIC_NULLING = false;
constexpr bool GLD1_STABILITY_GUARD = false;
#endif
// Decision reads may retry the same DAC point; exploratory scans do not wait.
constexpr uint8_t STABILITY_DECISION_MAX_ATTEMPTS = 3;
// Bound recovery so a noisy channel cannot search indefinitely. These limits
// do not relax the per-channel stability tolerance or final acceptance rules.
constexpr uint8_t STABILITY_SEARCH_MAX_BRACKETS = 4;

enum class DecisionIssue : uint8_t { None, Unstable, AdcInvalid, DacWriteFailed };

const char* decisionIssueName(DecisionIssue issue) {
    switch (issue) {
        case DecisionIssue::Unstable: return "unstable";
        case DecisionIssue::AdcInvalid: return "adc_invalid";
        case DecisionIssue::DacWriteFailed: return "dac_write_failed";
        default: return "none";
    }
}

uint8_t decisionErrorCode(DecisionIssue issue, uint8_t fallback) {
    if (issue == DecisionIssue::DacWriteFailed) return 12;
    if (issue == DecisionIssue::AdcInvalid) return 13;
    return fallback;
}

#if defined(PGL_GLD1_FAST_NULLING) && PGL_GLD_BOARD_PROFILE_WROOM_U1_N16R8 && !PGL_GLD_BOARD_PROFILE_GLD2 || PGL_GLD4_GLD1_NULLING_TRIAL
// GLD1 Models 1/2/3: reduce ADC work per stability window without removing the
// baseline, crossing recheck, confirm, independent verification or final check.
constexpr uint8_t  AVG_COUNT            = 6;
constexpr uint8_t  CONFIRM_COUNT        = 8;
#else
// All other board profiles and model environments retain their prior counts.
constexpr uint8_t  AVG_COUNT            = 8;
constexpr uint8_t  CONFIRM_COUNT        = 10;
#endif
// Laboratory-only GLD1 experiment. Codes below 100 cannot pass the
// exponential bracket gate; begin at 63 so the first eligible bracket still
// uses the original 63 -> 127 endpoints.  This changes analog dwell/AGC timing
// and is NOT enabled in a production package without independent bench proof.
#if defined(PGL_GLD1_EXPERIMENT_EARLY_EXP_SKIP) && PGL_GLD1_EXPERIMENT_EARLY_EXP_SKIP && \
    defined(PGL_GLD1_FAST_NULLING) && PGL_GLD1_FAST_NULLING && \
    PGL_GLD_BOARD_PROFILE_WROOM_U1_N16R8 && !PGL_GLD_BOARD_PROFILE_GLD2
constexpr uint16_t EXP_FIRST_CODE       = 63;
constexpr uint16_t EXP_INIT_STEP        = 32;
#else
constexpr uint16_t EXP_FIRST_CODE       = 1;
constexpr uint16_t EXP_INIT_STEP        = 1;
#endif
// The MQ bridge can cross its clipped-baseline region within a narrow DAC
// interval.  Preserve exponential expansion at the start, then cap its
// increment so the 511-to-1023 type of jump cannot skip that transition.
constexpr uint16_t EXP_MAX_STEP         = 64;
// Do not let an early, noise-sized DAC response create an exponential bracket.
// Binary refinement may still choose below this code; this is a gate on the
// bracket-search phase only, not an absolute final-DAC floor.
constexpr uint16_t EXP_MIN_BRACKET_DAC  = 100;
constexpr uint8_t  CONFIRM_SIDE_SAMPLES = 10;
// Confirm scans the remaining verified exponential bracket, plus a small
// lower shoulder around the binary candidate. With EXP_MAX_STEP=64 this is
// bounded to 75 candidates, not an unbounded linear extension.
constexpr uint16_t CONFIRM_CANDIDATE_CAPACITY =
    EXP_MAX_STEP + CONFIRM_SIDE_SAMPLES + 1;
// Only the GLD1 Model 1 guarded path shortens the exploratory scan. Preserve
// the previously rechecked bracket endpoint even when it is far from the
// binary estimate, without relaxing any independent verification or final gate.
constexpr uint8_t GLD1_CONFIRM_MAX_CANDIDATES = 30;
// Every candidate found in the bounded window may be independently verified.
constexpr uint8_t STABILITY_VERIFY_MAX_CANDIDATES =
    GLD1_CONFIRM_MAX_CANDIDATES;
constexpr uint8_t  FINAL_CHECK_MAX_BUMPS = 20;
// MQ bridge/INA/ADS measurements continue to settle after a MCP4725 code
// change.  A single early sample can therefore bracket a transient rather
// than the real zero crossing.  Keep the existing four-stage algorithm, but
// make every decision from a small time-separated stability window.
// GLD1's local DAC path is allowed a short settle interval. GLD2 retains its
// longer 150 ms requirement because its powered, muxed MCP branches differ.
#if PGL_GLD4_GLD1_NULLING_TRIAL
// GLD4 trial only: advance from the unsuccessful 5 ms trial to 10 ms.
constexpr uint32_t SETTLE_MS               = 10;
#elif PGL_GLD_BOARD_PROFILE_WROOM_U1_N16R8 && !PGL_GLD_BOARD_PROFILE_GLD2
constexpr uint32_t SETTLE_MS               = 5;
#else
constexpr uint32_t SETTLE_MS               = 150;
#endif
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
// Trial-local state. The normal GLD4 and all GLD1 builds retain SETTLE_MS.
uint32_t trialSettleMs = SETTLE_MS;
#endif
#if defined(PGL_GLD1_FAST_NULLING) || PGL_GLD4_GLD1_NULLING_TRIAL
// GLD1 Model 1 has a direct local DAC/ADS path.  Its approved calibration
// path uses 5 ms settling between the three confirmation samples, with no
// extended retry observation or rail warm-up.  This deliberately does not
// affect GLD2/GLD3, whose powered/muxed paths keep the conservative timings.
constexpr uint32_t STABILITY_SAMPLE_GAP_MS = 5;
constexpr uint32_t STABILITY_MAX_OBSERVE_MS = 15;
constexpr uint32_t DAC_RAMP_STEP_DELAY_MS = 5;
constexpr uint32_t NULLING_ALL_SENSORS_WARMUP_MS = 0;
#else
constexpr uint32_t STABILITY_SAMPLE_GAP_MS = 50;
constexpr uint32_t STABILITY_MAX_OBSERVE_MS = 3000;
constexpr uint32_t DAC_RAMP_STEP_DELAY_MS = 25;
constexpr uint32_t NULLING_ALL_SENSORS_WARMUP_MS = 30000;
#endif
constexpr uint8_t  STABILITY_WINDOW_COUNT  = 3;
// Large MCP4725 jumps can leave the MQ bridge/INA path in a long transient.
// Keep the mandated nulling stages, but travel to each requested DAC point in
// bounded increments so the observation starts from a controlled transition.
constexpr uint16_t DAC_RAMP_STEP             = 64;
constexpr uint8_t  STABLE_GAIN_SAMPLES  = 3;
constexpr uint8_t  MAX_AVERAGE_ATTEMPTS = AVG_COUNT + 16;
constexpr float    BASELINE_THRESHOLD_RATIO = 0.5f;
constexpr float    BASELINE_NOISE_MULTIPLIER = 3.0f;
// In external-power operation all MQ rails remain ON during nulling. The TCA
// alone isolates the selected MCP4725 I2C channel; cycling TPS22919 rails here
// would cool/restart the MQ bridge and invalidate the calibration samples.
// No deliberate pause between algorithm phases. The transition log is retained
// for the operator UI, while the per-write DAC/ADC settle remains separate.
constexpr uint32_t STAGE_TRANSITION_DELAY_MS = 0;

constexpr const char* NVS_NAMESPACE = "gld-null";
constexpr const char* NVS_KEY       = "profile";
constexpr const char* NVS_CONFIG_NAMESPACE = "gld-nullcfg";
constexpr const char* NVS_CONFIG_KEY       = "config";

struct Snapshot {
    float   voltage;
    bool    valid;
    float   spreadV;
    bool    stable;
    uint32_t observeMs;
};

const char* sensorName(uint8_t ch) {
    return ch < board::SENSOR_COUNT ? board::SENSOR_NAMES[ch] : "?";
}

const char* channelErrorName(uint8_t errorCode) {
    switch (errorCode) {
        case 1: return "dac_zero_write_failed";
        case 2: return "baseline_no_valid_samples";
        case 3: return "exponential_range_not_found";
        case 4: return "confirm_failed";
        case 5: return "dac_final_write_failed";
        case 6: return "after_read_invalid";
        case 7: return "after_threshold_not_met";
        case 8: return "crossing_unstable_or_invalid";
        case 9: return "verify_unstable_or_invalid";
        case 10: return "final_unstable_or_invalid";
        case 11: return "baseline_incomplete";
        case 12: return "dac_search_write_failed";
        case 13: return "adc_search_read_invalid";
        default: return "none";
    }
}

void emitLog(GldNullingLogFn logFn, const char* fmt, ...) {
    if (!logFn) return;
    char line[384];
    va_list args;
    va_start(args, fmt);
    vsnprintf(line, sizeof(line), fmt, args);
    va_end(args);
    logFn(line);
}

void serviceTick(GldNullingTickFn tickFn) {
    if (tickFn) tickFn();
}

void settle(GldNullingTickFn tickFn) {
    serviceTick(tickFn);
#if GLD4_JUMP_SETTLE
    if (g_jumpSettlePending) {
        g_jumpSettlePending = false;
        uint32_t waited = 0;
        while (waited < GLD4_JUMP_SETTLE_MS) {
            delay(50);
            waited += 50;
            serviceTick(tickFn);
        }
    }
#endif
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
    delay(trialSettleMs);
#else
    delay(SETTLE_MS);
#endif
    serviceTick(tickFn);
}

// Chunked delay (ticks every 50ms) so WDT/serial stay serviced during the pause.
void pauseForMonitor(GldNullingTickFn tickFn, uint32_t durationMs = STAGE_TRANSITION_DELAY_MS) {
    uint32_t elapsed = 0;
    while (elapsed < durationMs) {
        serviceTick(tickFn);
        const uint32_t chunk = (durationMs - elapsed) > 50U ? 50U : (durationMs - elapsed);
        delay(chunk);
        elapsed += chunk;
    }
    serviceTick(tickFn);
}

bool writeDacRamped(GldDacMux& dac, uint8_t ch, uint16_t target,
                    GldNullingTickFn tickFn) {
    uint16_t current = dac.lastValue(ch);
#if GLD4_JUMP_SETTLE
    {
        const uint16_t from = current;
        const uint16_t diff = from > target ? static_cast<uint16_t>(from - target) : static_cast<uint16_t>(target - from);
        if (diff > GLD4_JUMP_CODES) g_jumpSettlePending = true;
    }
#endif
    if (current < target) {
        while (static_cast<uint32_t>(target) - current > DAC_RAMP_STEP) {
            current = static_cast<uint16_t>(current + DAC_RAMP_STEP);
            if (!dac.writeDac(ch, current)) return false;
            pauseForMonitor(tickFn, DAC_RAMP_STEP_DELAY_MS);
        }
    } else {
        while (static_cast<uint32_t>(current) - target > DAC_RAMP_STEP) {
            current = static_cast<uint16_t>(current - DAC_RAMP_STEP);
            if (!dac.writeDac(ch, current)) return false;
            pauseForMonitor(tickFn, DAC_RAMP_STEP_DELAY_MS);
        }
    }
    return dac.writeDac(ch, target);
}

void emitStability(GldNullingLogFn logFn, const char* stage, uint8_t ch,
                   uint16_t code, const Snapshot& sample) {
    emitLog(logFn, "NULLING_STABILITY stage=%s ch=%u sensor=%s code=%u stable=%u spread=%.9f observeMs=%lu",
            stage, static_cast<unsigned>(ch), sensorName(ch),
            static_cast<unsigned>(code), sample.stable ? 1u : 0u, sample.spreadV,
            static_cast<unsigned long>(sample.observeMs));
}

// Keep the long external-power warmup observable in the Expert Console while
// preserving the 50 ms service tick cadence used for WDT and serial handling.
void warmupAllSensorsWithCountdown(GldNullingLogFn logFn, GldNullingTickFn tickFn) {
    constexpr uint32_t kCountdownStepMs = 1000;
    const uint32_t totalSeconds =
        (NULLING_ALL_SENSORS_WARMUP_MS + kCountdownStepMs - 1U) / kCountdownStepMs;
    emitLog(logFn, "NULLING_WARMUP_START totalSec=%lu",
            static_cast<unsigned long>(totalSeconds));
    for (uint32_t remainingSeconds = totalSeconds; remainingSeconds > 0; --remainingSeconds) {
        emitLog(logFn, "NULLING_WARMUP remainingSec=%lu",
                static_cast<unsigned long>(remainingSeconds));
        pauseForMonitor(tickFn, kCountdownStepMs);
    }
    emitLog(logFn, "NULLING_WARMUP_DONE");
}

void emitStageTransition(GldNullingLogFn logFn, uint8_t ch, const char* from, const char* to) {
    emitLog(logFn, "NULLING_STAGE_TRANSITION ch=%u sensor=%s from=%s to=%s pauseMs=%lu",
            static_cast<unsigned>(ch), sensorName(ch), from, to,
            static_cast<unsigned long>(STAGE_TRANSITION_DELAY_MS));
}

Snapshot readAverage(GldAds1256Reader& ads, uint8_t ch, uint8_t count,
                     GldNullingTickFn tickFn) {
    float sum = 0.0f;
    uint8_t accepted = 0;
    uint8_t stableGain = 0;
    uint8_t consecutiveSameGain = 0;
    for (uint8_t attempt = 0; attempt < MAX_AVERAGE_ATTEMPTS && accepted < count; ++attempt) {
        serviceTick(tickFn);
        const GldAds1256Reading r = ads.readChannel(ch);
        if (r.status != GldAds1256Status::Ok || r.saturated ||
            (GLD1_STABILITY_GUARD && !std::isfinite(r.voltage))) {
            accepted = 0;
            consecutiveSameGain = 0;
            continue;
        }
        if (consecutiveSameGain == 0 || r.gain != stableGain) {
            stableGain = r.gain;
            consecutiveSameGain = 1;
            accepted = 0;
            sum = 0.0f;
            continue;
        }
        ++consecutiveSameGain;
        if (consecutiveSameGain < STABLE_GAIN_SAMPLES) continue;
        sum += r.voltage;
        ++accepted;
    }
    serviceTick(tickFn);
    return {accepted == count ? sum / static_cast<float>(count) : 0.0f,
            accepted == count, 0.0f, accepted == count, 0};
}

float medianOf(float* values, uint8_t count) {
    for (uint8_t i = 1; i < count; ++i) {
        const float value = values[i];
        uint8_t j = i;
        while (j > 0 && values[j - 1] > value) {
            values[j] = values[j - 1];
            --j;
        }
        values[j] = value;
    }
    return values[count / 2u];
}

float adaptiveStabilityToleranceV(const float* spreads, uint8_t count,
                                  float& medianSpreadV, float& madSpreadV) {
    float ordered[11]{};
    for (uint8_t i = 0; i < count; ++i) ordered[i] = spreads[i];
    medianSpreadV = medianOf(ordered, count);
    float deviations[11]{};
    for (uint8_t i = 0; i < count; ++i) {
        deviations[i] = fabsf(spreads[i] - medianSpreadV);
    }
    madSpreadV = medianOf(deviations, count);
    // Each board/channel derives its own band from the baseline's temporal
    // spread.  The multiplier is a robust-noise confidence factor, not an
    // absolute voltage setting.  The fallback only covers an ideal zero-noise
    // calculation so the comparison remains meaningful.
    const float derived = medianSpreadV + 3.0f * madSpreadV;
    return derived > 0.0f ? derived : 0.000001f;
}

float effectiveThresholdForChannel(float baselineV, float stabilityToleranceV,
                                   const GldNullingConfig& config) {
    const float baselineTerm = fabsf(baselineV) * BASELINE_THRESHOLD_RATIO;
    const float noiseTerm = stabilityToleranceV * BASELINE_NOISE_MULTIPLIER;
    return fmaxf(config.thresholdV, fmaxf(baselineTerm, noiseTerm));
}

Snapshot readSettledAverage(GldAds1256Reader& ads, uint8_t ch, uint8_t count,
                            GldNullingTickFn tickFn,
                            float toleranceV) {
    Snapshot last{0.0f, false, 0.0f, false, 0};
    const uint32_t startedMs = millis();
    for (;;) {
        float values[STABILITY_WINDOW_COUNT]{};
        bool allValid = true;
        for (uint8_t i = 0; i < STABILITY_WINDOW_COUNT; ++i) {
            const Snapshot sample = readAverage(ads, ch, count, tickFn);
            if (!sample.valid) {
                allValid = false;
                break;
            }
            values[i] = sample.voltage;
            if (i + 1u < STABILITY_WINDOW_COUNT) {
                pauseForMonitor(tickFn, STABILITY_SAMPLE_GAP_MS);
            }
        }
        if (!allValid) {
            last = {0.0f, false, 0.0f, false, millis() - startedMs};
            if (last.observeMs >= STABILITY_MAX_OBSERVE_MS) return last;
            pauseForMonitor(tickFn, STABILITY_SAMPLE_GAP_MS);
            continue;
        }
        float low = values[0];
        float high = values[0];
        for (uint8_t i = 1; i < STABILITY_WINDOW_COUNT; ++i) {
            if (values[i] < low) low = values[i];
            if (values[i] > high) high = values[i];
        }
        // Median avoids letting one residual settling sample choose the DAC.
        if (values[0] > values[1]) { const float tmp = values[0]; values[0] = values[1]; values[1] = tmp; }
        if (values[1] > values[2]) { const float tmp = values[1]; values[1] = values[2]; values[2] = tmp; }
        if (values[0] > values[1]) { const float tmp = values[0]; values[0] = values[1]; values[1] = tmp; }
        last = {values[1], true, high - low, (high - low) <= toleranceV,
                millis() - startedMs};
        if (last.stable) return last;
        if (last.observeMs >= STABILITY_MAX_OBSERVE_MS) return last;
        pauseForMonitor(tickFn, STABILITY_SAMPLE_GAP_MS);
    }
    return last;
}

// A valid ADC conversion is not necessarily a settled conversion. On GLD1
// Model 1, acceptance decisions require a stable three-window observation.
// Repeat the SAME DAC point at most three times; never widen its tolerance.
Snapshot readDecisionAverage(GldAds1256Reader& ads, uint8_t ch, uint16_t code,
                             uint8_t count, GldNullingTickFn tickFn,
                             float toleranceV, GldNullingLogFn logFn,
                             const char* stage) {
    Snapshot sample{};
    const uint8_t limit = GLD1_STABILITY_GUARD ? STABILITY_DECISION_MAX_ATTEMPTS : 1u;
    for (uint8_t attempt = 1; attempt <= limit; ++attempt) {
        sample = readSettledAverage(ads, ch, count, tickFn, toleranceV);
        if (GLD1_STABILITY_GUARD) {
            emitLog(logFn, "NULLING_DECISION_OBSERVE stage=%s ch=%u sensor=%s code=%u attempt=%u/%u valid=%u stable=%u spread=%.9f",
                    stage, static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(code),
                    static_cast<unsigned>(attempt), static_cast<unsigned>(limit),
                    sample.valid ? 1u : 0u, sample.stable ? 1u : 0u, sample.spreadV);
        }
        // An invalid decision window is a hard sensor/ADC failure, not a noisy
        // window that can be hidden by a subsequent valid decision window.
        if (GLD1_STABILITY_GUARD && !sample.valid) break;
        if (sample.valid && (!GLD1_STABILITY_GUARD || sample.stable)) break;
    }
    return sample;
}

bool decisionSampleUsable(const Snapshot& sample) {
    return sample.valid && (!GLD1_STABILITY_GUARD || sample.stable);
}

// First code at or above EXP_MIN_BRACKET_DAC that has cleared the zero-margin
// and risen from the measured baseline by the configured threshold.
bool findRange(GldAds1256Reader& ads, GldDacMux& dac,
                uint8_t ch, float baselineV,
                uint16_t& outLow, uint16_t& outHigh,
                GldNullingLogFn logFn, GldNullingTickFn tickFn,
                const GldNullingConfig& config, float stabilityToleranceV,
                DecisionIssue& issue,
                uint16_t resumeFrom = 0) {
    issue = DecisionIssue::None;
    uint16_t step     = resumeFrom == 0 ? EXP_INIT_STEP : EXP_MAX_STEP;
    uint16_t previous = resumeFrom;
    uint16_t current  = resumeFrom == 0
                            ? EXP_FIRST_CODE
                            : static_cast<uint16_t>(min<uint32_t>(
                                  static_cast<uint32_t>(resumeFrom) + step,
                                  board::GLD_DAC_CODE_MAX));
    if (resumeFrom != 0) {
        emitLog(logFn, "NULLING_EXP_RESUME ch=%u sensor=%s from=%u next=%u step=%u",
                static_cast<unsigned>(ch), sensorName(ch),
                static_cast<unsigned>(resumeFrom), static_cast<unsigned>(current),
                static_cast<unsigned>(step));
    }
    emitLog(logFn, "NULLING_EXP_START ch=%u sensor=%s baseline=%.6f threshold=%.6f minFinalV=%.6f minBracketDac=%u",
            static_cast<unsigned>(ch), sensorName(ch), baselineV, config.thresholdV, config.minFinalV,
            static_cast<unsigned>(EXP_MIN_BRACKET_DAC));

    while (current <= board::GLD_DAC_CODE_MAX) {
        if (!writeDacRamped(dac, ch, current, tickFn)) {
            if (GLD1_STABILITY_GUARD) issue = DecisionIssue::DacWriteFailed;
            emitLog(logFn, "NULLING_EXP_WRITE_FAIL ch=%u sensor=%s code=%u",
                    static_cast<unsigned>(ch), sensorName(ch),
                    static_cast<unsigned>(current));
            return false;
        }
        settle(tickFn);
        const Snapshot snap = readSettledAverage(ads, ch, AVG_COUNT, tickFn, stabilityToleranceV);
        emitStability(logFn, "exp", ch, current, snap);
        if (GLD1_STABILITY_GUARD && !snap.valid) {
            issue = DecisionIssue::AdcInvalid;
            return false;
        }
        const float delta = snap.voltage - baselineV;
        const bool zeroMargin = snap.voltage >= -config.thresholdV;
        const bool outBaseline = delta >= config.thresholdV;
        emitLog(logFn, "NULLING_EXP_STEP ch=%u sensor=%s code=%u voltage=%.6f delta=%.6f valid=%u zeroMargin=%u outBaseline=%u",
                static_cast<unsigned>(ch), sensorName(ch),
                static_cast<unsigned>(current), snap.voltage, delta,
                snap.valid ? 1u : 0u, zeroMargin ? 1u : 0u, outBaseline ? 1u : 0u);
        // A bridge may legitimately be noisy while it first leaves the
        // clipped baseline.  Do not skip that first valid crossing solely on
        // temporal spread; spread remains logged for diagnosis, while the
        // same-gain averaged reading and the independent Confirm verify guard
        // the selected result.
        if (current >= EXP_MIN_BRACKET_DAC && snap.valid && zeroMargin && outBaseline) {
            outLow  = previous;
            outHigh = current;
            emitLog(logFn, "NULLING_EXP_RANGE ch=%u sensor=%s low=%u high=%u",
                    static_cast<unsigned>(ch), sensorName(ch),
                    static_cast<unsigned>(outLow), static_cast<unsigned>(outHigh));
            return true;
        }
        previous = current;
        step = static_cast<uint16_t>(
            min<uint32_t>(static_cast<uint32_t>(step) * 2U, EXP_MAX_STEP));
        const uint32_t next = static_cast<uint32_t>(current) + step;
        current = next > board::GLD_DAC_CODE_MAX
                      ? board::GLD_DAC_CODE_MAX
                      : static_cast<uint16_t>(next);
        if (previous == current) break;
    }
    emitLog(logFn, "NULLING_EXP_FAIL ch=%u sensor=%s lastCode=%u maxCode=%u",
            static_cast<unsigned>(ch), sensorName(ch),
            static_cast<unsigned>(previous),
            static_cast<unsigned>(board::GLD_DAC_CODE_MAX));
    return false;
}

uint16_t binarySearch(GldAds1256Reader& ads, GldDacMux& dac,
                      uint8_t ch, float baselineV,
                      uint16_t low, uint16_t high,
                      GldNullingLogFn logFn, GldNullingTickFn tickFn,
                      const GldNullingConfig& config, float stabilityToleranceV,
                      DecisionIssue& issue) {
    issue = DecisionIssue::None;
    emitLog(logFn, "NULLING_BIN_START ch=%u sensor=%s low=%u high=%u",
            static_cast<unsigned>(ch), sensorName(ch),
            static_cast<unsigned>(low), static_cast<unsigned>(high));

    while (low + 1 < high) {
        const uint16_t mid = static_cast<uint16_t>((low + high) / 2);
        const bool writeOk = writeDacRamped(dac, ch, mid, tickFn);
        if (GLD1_STABILITY_GUARD && !writeOk) {
            issue = DecisionIssue::DacWriteFailed;
            return high;
        }
        settle(tickFn);
        const Snapshot snap = readSettledAverage(ads, ch, AVG_COUNT, tickFn, stabilityToleranceV);
        emitStability(logFn, "bin", ch, mid, snap);
        if (GLD1_STABILITY_GUARD && !snap.valid) {
            issue = DecisionIssue::AdcInvalid;
            return high;
        }
        const float delta = snap.voltage - baselineV;
        const bool zeroMargin = snap.voltage >= -config.thresholdV;
        const bool outBaseline = delta >= config.thresholdV;
        const bool passed = writeOk && snap.valid && zeroMargin && outBaseline;
        emitLog(logFn, "NULLING_BIN_STEP ch=%u sensor=%s low=%u high=%u mid=%u voltage=%.6f delta=%.6f valid=%u zeroMargin=%u outBaseline=%u write=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(low),
                static_cast<unsigned>(high), static_cast<unsigned>(mid), snap.voltage, delta,
                snap.valid ? 1u : 0u, zeroMargin ? 1u : 0u, outBaseline ? 1u : 0u,
                writeOk ? 1u : 0u);
        if (passed) high = mid;
        else low = mid;
    }
    emitLog(logFn, "NULLING_BIN_DONE ch=%u sensor=%s selected=%u",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(high));
    return high;
}

// The first crossing seen by exponential search can be a transient sample.
// Re-read exactly that same high endpoint before allowing binary search to use
// its bracket.  A false crossing is handled by resuming exponential search
// after the endpoint, never by returning to DAC 0.
bool recheckExponentialCrossing(GldAds1256Reader& ads, GldDacMux& dac,
                                uint8_t ch, float baselineV, uint16_t high,
                                GldNullingLogFn logFn, GldNullingTickFn tickFn,
                                const GldNullingConfig& config,
                                float stabilityToleranceV, DecisionIssue& issue) {
    const bool writeOk = writeDacRamped(dac, ch, high, tickFn);
    issue = DecisionIssue::None;
    if (GLD1_STABILITY_GUARD && !writeOk) {
        issue = DecisionIssue::DacWriteFailed;
        return false;
    }
    settle(tickFn);
    const Snapshot snap = readDecisionAverage(ads, ch, high, AVG_COUNT, tickFn,
                                              stabilityToleranceV, logFn, "exp_recheck");
    emitStability(logFn, "exp_recheck", ch, high, snap);
    const float delta = snap.voltage - baselineV;
    const bool zeroMargin = snap.voltage >= -config.thresholdV;
    const bool outBaseline = delta >= config.thresholdV;
    if (GLD1_STABILITY_GUARD && !snap.valid) issue = DecisionIssue::AdcInvalid;
    else if (GLD1_STABILITY_GUARD && !snap.stable) issue = DecisionIssue::Unstable;
    const bool passed = writeOk && decisionSampleUsable(snap) && zeroMargin && outBaseline;
    emitLog(logFn, "NULLING_EXP_RECHECK ch=%u sensor=%s code=%u voltage=%.9f delta=%.6f valid=%u zeroMargin=%u outBaseline=%u write=%u passed=%u",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(high),
            snap.voltage, delta, snap.valid ? 1u : 0u, zeroMargin ? 1u : 0u,
            outBaseline ? 1u : 0u, writeOk ? 1u : 0u, passed ? 1u : 0u);
    return passed;
}

// Scans around the binary-search boundary and toward the bracket endpoint;
// GLD1 Model 1 limits long windows to 30 scan points. Candidates are ordered
// by measured voltage and independently checked before acceptance.
//
// Right at the threshold boundary, one DAC LSB step can swing the reading by
// several hundred microvolts to a few millivolts, so the single code closest
// to the target can flip back below threshold on a fresh read. Each candidate
// is therefore re-verified with an independent read before being accepted.
bool confirmCode(GldAds1256Reader& ads, GldDacMux& dac,
                 uint8_t ch, float baselineV, uint16_t& dacCode,
                 uint16_t bracketHigh,
                 GldNullingLogFn logFn, GldNullingTickFn tickFn,
                 const GldNullingConfig& config, float stabilityToleranceV,
                 DecisionIssue& issue) {
    issue = DecisionIssue::None;
    int start = static_cast<int>(dacCode) - static_cast<int>(CONFIRM_SIDE_SAMPLES);
    int end = max<int>(static_cast<int>(dacCode) + static_cast<int>(CONFIRM_SIDE_SAMPLES),
                       static_cast<int>(bracketHigh));
    if (start < board::GLD_DAC_CODE_MIN) {
        end += board::GLD_DAC_CODE_MIN - start;
        start = board::GLD_DAC_CODE_MIN;
    }
    if (end > board::GLD_DAC_CODE_MAX) {
        start -= end - board::GLD_DAC_CODE_MAX;
        end = board::GLD_DAC_CODE_MAX;
        start = max<int>(board::GLD_DAC_CODE_MIN, start);
    }
    // For a long GLD1 bracket, scan 29 nearby consecutive codes and, when
    // outside that window, the independently rechecked bracket endpoint.
    // Otherwise preserve the original window's far endpoint (30 in total). The legacy path
    // retains its original complete window and ordering.
    const int originalEnd = end;
    const bool limited = GLD1_STABILITY_GUARD &&
        end - start + 1 > GLD1_CONFIRM_MAX_CANDIDATES;
    if (limited) end = start + GLD1_CONFIRM_MAX_CANDIDATES - 2;
    const int farCandidate = static_cast<int>(bracketHigh) > end ? bracketHigh : originalEnd;
    const int candidateCount = end - start + 1 + (limited ? 1 : 0);
    const int belowCount = static_cast<int>(dacCode) - start;
    const int aboveCount = candidateCount - belowCount - 1;
    emitLog(logFn, "NULLING_CONFIRM_START ch=%u sensor=%s selected=%u start=%d end=%d samples=%d below=%d above=%d baseline=%.6f threshold=%.6f minFinalV=%.6f",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(dacCode), start, originalEnd,
            candidateCount, belowCount, aboveCount, baselineV, config.thresholdV, config.minFinalV);
    if (limited) {
        emitLog(logFn, "NULLING_CONFIRM_LIMIT ch=%u max=30 nearbyEnd=%d endpoint=%d omitted=%d",
                static_cast<unsigned>(ch), end, farCandidate, originalEnd - end - 1);
    }

    struct Candidate { uint16_t code; float voltage; };
    Candidate positives[CONFIRM_CANDIDATE_CAPACITY];
    int positiveCount = 0;
    bool haveFallback = false;
    uint16_t fallbackCode = 0;
    float fallbackVoltage = 0.0f;
    for (int index = 0; index < candidateCount; ++index) {
        const int code = limited && index == candidateCount - 1 ? farCandidate : start + index;
        const bool writeOk = writeDacRamped(dac, ch, static_cast<uint16_t>(code), tickFn);
        if (GLD1_STABILITY_GUARD && !writeOk) {
            issue = DecisionIssue::DacWriteFailed;
            return false;
        }
        settle(tickFn);
        const Snapshot snap = readSettledAverage(ads, ch, CONFIRM_COUNT, tickFn, stabilityToleranceV);
        emitStability(logFn, "confirm", ch, static_cast<uint16_t>(code), snap);
        if (GLD1_STABILITY_GUARD && !snap.valid) {
            issue = DecisionIssue::AdcInvalid;
            return false;
        }
        const float delta = snap.voltage - baselineV;
        const bool aboveMin = snap.voltage >= config.minFinalV;
        const bool zeroMargin = snap.voltage >= -config.thresholdV;
        const bool outBaseline = delta >= config.thresholdV;
        emitLog(logFn, "NULLING_CONFIRM_STEP ch=%u sensor=%s code=%d voltage=%.9f delta=%.6f valid=%u aboveMin=%u zeroMargin=%u outBaseline=%u write=%u",
                static_cast<unsigned>(ch), sensorName(ch), code, snap.voltage, delta,
                snap.valid ? 1u : 0u, aboveMin ? 1u : 0u, zeroMargin ? 1u : 0u,
                outBaseline ? 1u : 0u,
                writeOk ? 1u : 0u);
        if (!writeOk || !snap.valid || !zeroMargin || !outBaseline || !aboveMin) continue;
        if (snap.voltage >= 0.0f && positiveCount < CONFIRM_CANDIDATE_CAPACITY) {
            positives[positiveCount++] = {static_cast<uint16_t>(code), snap.voltage};
        }
        else if (!haveFallback || snap.voltage > fallbackVoltage) {
            fallbackCode = static_cast<uint16_t>(code);
            fallbackVoltage = snap.voltage;
            haveFallback = true;
        }
    }
    uint8_t verifyCount = 0;
    bool sawUnstable = false;
    while (positiveCount > 0) {
        if (GLD1_STABILITY_GUARD && verifyCount >= STABILITY_VERIFY_MAX_CANDIDATES) break;
        ++verifyCount;
        int bestIdx = 0;
        for (int i = 1; i < positiveCount; ++i) {
            if (positives[i].voltage < positives[bestIdx].voltage) bestIdx = i;
        }
        const uint16_t candidate = positives[bestIdx].code;
        if (!writeDacRamped(dac, ch, candidate, tickFn)) {
            if (GLD1_STABILITY_GUARD) {
                issue = DecisionIssue::DacWriteFailed;
                return false;
            }
            positives[bestIdx] = positives[positiveCount - 1];
            --positiveCount;
            continue;
        }
        settle(tickFn);
        const Snapshot verify = readDecisionAverage(ads, ch, candidate, AVG_COUNT, tickFn,
                                                    stabilityToleranceV, logFn, "verify");
        emitStability(logFn, "verify", ch, candidate, verify);
        const float verifyDelta = verify.voltage - baselineV;
        const bool verifyAboveMin = verify.voltage >= config.minFinalV;
        const bool verifyZeroMargin = verify.voltage >= -config.thresholdV;
        const bool verifyOutBaseline = verifyDelta >= config.thresholdV;
        emitLog(logFn, "NULLING_CONFIRM_VERIFY ch=%u sensor=%s code=%u voltage=%.9f delta=%.6f valid=%u aboveMin=%u zeroMargin=%u outBaseline=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(candidate),
                verify.voltage, verifyDelta, verify.valid ? 1u : 0u,
                verifyAboveMin ? 1u : 0u, verifyZeroMargin ? 1u : 0u,
                verifyOutBaseline ? 1u : 0u);
        if (GLD1_STABILITY_GUARD && !verify.valid) {
            issue = DecisionIssue::AdcInvalid;
            return false;
        }
        if (GLD1_STABILITY_GUARD && !verify.stable) {
            sawUnstable = true;
            emitLog(logFn, "NULLING_VERIFY_REJECT ch=%u sensor=%s code=%u reason=unstable checked=%u max=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(candidate),
                    static_cast<unsigned>(verifyCount), static_cast<unsigned>(STABILITY_VERIFY_MAX_CANDIDATES));
        }
        if (decisionSampleUsable(verify) && verifyAboveMin && verifyZeroMargin && verifyOutBaseline) {
            dacCode = candidate;
            emitLog(logFn, "NULLING_CONFIRM_OK ch=%u sensor=%s code=%u voltage=%.9f mode=positive_verified",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(dacCode), verify.voltage);
            return true;
        }
        positives[bestIdx] = positives[positiveCount - 1];
        --positiveCount;
    }

    if (haveFallback && !GLD1_STABILITY_GUARD) {
        dacCode = fallbackCode;
        emitLog(logFn, "NULLING_CONFIRM_OK ch=%u sensor=%s code=%u voltage=%.9f mode=fallback_above_min",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(dacCode), fallbackVoltage);
        return true;
    }
    if (GLD1_STABILITY_GUARD && sawUnstable) issue = DecisionIssue::Unstable;
    emitLog(logFn, "NULLING_CONFIRM_FAIL ch=%u sensor=%s", static_cast<unsigned>(ch), sensorName(ch));
    return false;
}

struct ChannelResult {
    uint16_t dacCode;
    float    baselineV;
    float    afterV;
    bool     success;
    uint8_t  errorCode;
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
    float effectiveThresholdV;
#endif
};

#if PGL_GLD1_LEGACY_PATH_FOR_SERVICE
// GLD1 Model 1 intentionally uses this compact, deterministic path. It does
// not call the shared stability/recovery helpers, DAC ramp writer, candidate
// re-verification, or final DAC-bump logic below.
constexpr uint8_t  GLD1_LEGACY_AVG_COUNT = 8;
constexpr uint8_t  GLD1_LEGACY_CONFIRM_COUNT = 10;
constexpr uint16_t GLD1_LEGACY_BASELINE_MAX = 10;
constexpr uint16_t GLD1_LEGACY_EXP_MAX_STEP = 2048;
#if defined(PGL_GLD4_SEQUENTIAL_NULLING) && PGL_GLD4_SEQUENTIAL_NULLING
constexpr uint8_t  GLD1_LEGACY_CONFIRM_POSITIVE_SIDE = 10;  // confirm 10 codes each side
#else
constexpr uint8_t  GLD1_LEGACY_CONFIRM_POSITIVE_SIDE = 5;
#endif
constexpr uint8_t  GLD1_LEGACY_CONFIRM_NEGATIVE_SIDE = 10;

Snapshot readGld1LegacyExactAverage(GldAds1256Reader& ads, uint8_t ch,
                                    uint8_t count, const char* stage,
                                    uint16_t dacCode, GldNullingLogFn logFn,
                                    GldNullingTickFn tickFn,
                                    bool acceptSaturationAsUpperBound = false,
                                    bool* saturationUpperBound = nullptr,
                                    bool* saturationFailure = nullptr,
                                    float minimumSaturatedVoltage = 0.0f,
                                    uint8_t saturationRetry = 0) {
    float sum = 0.0f;
    bool saturated = false;
#if PGL_GLD4_GLD1_NULLING_TRIAL
    bool allAboveTarget = true;
#else
    (void)minimumSaturatedVoltage;
    (void)saturationRetry;
#endif
    if (saturationFailure != nullptr) *saturationFailure = false;
    for (uint8_t index = 0; index < count; ++index) {
        serviceTick(tickFn);
#if PGL_GLD4_GLD1_NULLING_TRIAL
        const GldAds1256Reading reading = ads.readChannelFixedGain64(ch);
#else
        const GldAds1256Reading reading = ads.readChannel(ch);
#endif
        if (reading.status != GldAds1256Status::Ok || !std::isfinite(reading.voltage)) {
            emitLog(logFn,
                    "NULLING_ADC_INVALID ch=%u sensor=%s stage=%s dac=%u sample=%u/%u status=%u saturated=%u finite=%u voltage=%.9f",
                    static_cast<unsigned>(ch), sensorName(ch), stage,
                    static_cast<unsigned>(dacCode), static_cast<unsigned>(index + 1u),
                    static_cast<unsigned>(count), static_cast<unsigned>(reading.status),
                    reading.saturated ? 1u : 0u,
                    std::isfinite(reading.voltage) ? 1u : 0u, reading.voltage);
            return {0.0f, false, 0.0f, false, 0};
        }
#if PGL_GLD4_GLD1_NULLING_TRIAL
        if (reading.gain != 64u) {
            emitLog(logFn, "NULLING_ADC_INVALID ch=%u sensor=%s stage=%s dac=%u reason=wrong_gain gain=%u",
                    static_cast<unsigned>(ch), sensorName(ch), stage,
                    static_cast<unsigned>(dacCode), static_cast<unsigned>(reading.gain));
            return {0.0f, false, 0.0f, false, 0};
        }
        if (acceptSaturationAsUpperBound && reading.voltage < minimumSaturatedVoltage)
            allAboveTarget = false;
        if (reading.saturated && acceptSaturationAsUpperBound &&
            (reading.voltage <= 0.0f || reading.voltage < minimumSaturatedVoltage)) {
            emitLog(logFn, "NULLING_ADC_INVALID ch=%u sensor=%s stage=%s dac=%u reason=unsafe_saturation voltage=%.9f target=%.9f",
                    static_cast<unsigned>(ch), sensorName(ch), stage,
                    static_cast<unsigned>(dacCode), reading.voltage, minimumSaturatedVoltage);
            return {0.0f, false, 0.0f, false, 0};
        }
#endif
        if (reading.saturated && !acceptSaturationAsUpperBound) {
            if (saturationFailure != nullptr) *saturationFailure = true;
#if PGL_GLD4_GLD1_NULLING_TRIAL
            if (saturationFailure != nullptr) {
                emitLog(logFn, "NULLING_CONFIRM_SATURATION ch=%u sensor=%s code=%u sample=%u gain=%u voltage=%.9f",
                        static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(dacCode),
                        static_cast<unsigned>(index + 1u), static_cast<unsigned>(reading.gain), reading.voltage);
            }
#endif
            emitLog(logFn,
                    "NULLING_ADC_INVALID ch=%u sensor=%s stage=%s dac=%u sample=%u/%u status=%u saturated=1 finite=1 voltage=%.9f",
                    static_cast<unsigned>(ch), sensorName(ch), stage,
                    static_cast<unsigned>(dacCode), static_cast<unsigned>(index + 1u),
                    static_cast<unsigned>(count), static_cast<unsigned>(reading.status),
                    reading.voltage);
            return {0.0f, false, 0.0f, false, 0};
        }
        saturated = saturated || reading.saturated;
        sum += reading.voltage;
    }
    serviceTick(tickFn);
#if PGL_GLD4_GLD1_NULLING_TRIAL
    if (saturated) {
        if (!allAboveTarget || saturationUpperBound == nullptr) return {0.0f, false, 0.0f, false, 0};
        *saturationUpperBound = true;
        emitLog(logFn, "NULLING_SATURATED_UPPER ch=%u sensor=%s stage=%s dac=%u target=%.9f gain=64",
                static_cast<unsigned>(ch), sensorName(ch), stage,
                static_cast<unsigned>(dacCode), minimumSaturatedVoltage);
        return {0.0f, false, 0.0f, false, 0};
    }
#endif
    if (saturationUpperBound != nullptr) *saturationUpperBound = saturated;
    return {sum / static_cast<float>(count), true, 0.0f, true, 0};
}

bool writeGld1LegacyCode(GldDacMux& dac, uint8_t ch, uint16_t code,
                         GldNullingTickFn tickFn) {
    if (!dac.writeDac(ch, code)) return false;
    settle(tickFn);
    return true;
}

float gld1LegacyThreshold(float baselineV, const GldNullingConfig& config) {
    return fmaxf(fabsf(baselineV) * BASELINE_THRESHOLD_RATIO, config.thresholdV);
}

float gld1LegacyTarget(float baselineV, const GldNullingConfig& config) {
    const float threshold = gld1LegacyThreshold(baselineV, config);
    // A negative sensor baseline must first return to physical zero, then cross
    // the same positive threshold.  This prevents a negative-relative target
    // from accepting a final MCP voltage below the displayed threshold.
    return (baselineV < 0.0f ? 0.0f : baselineV) + threshold;
}

#if PGL_GLD4_GLD1_NULLING_TRIAL
// GLD4: a single noisy sample must not create a search bracket. Recheck
// crossings at the same DAC; a failed ADC reading remains a hard failure.
bool gld4ConfirmCrossing(GldAds1256Reader& ads, uint8_t ch, uint16_t code,
                         float target, bool allowSaturation, bool& crossed,
                         GldNullingLogFn logFn, GldNullingTickFn tickFn,
                         float* lastVoltage = nullptr,
                         float* firstVoltage = nullptr,
                         bool* mixed = nullptr) {
    crossed = true;
    bool sawAbove = false;
    bool sawBelow = false;
    for (uint8_t attempt = 1; attempt <= 2; ++attempt) {
        bool saturated = false;
        const Snapshot sample = readGld1LegacyExactAverage(
            ads, ch, GLD1_LEGACY_AVG_COUNT, "crossing_recheck", code,
            logFn, tickFn, allowSaturation, &saturated, nullptr, target);
        emitLog(logFn, "NULLING_CROSSING_RECHECK ch=%u sensor=%s code=%u attempt=%u voltage=%.9f target=%.9f valid=%u saturated=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(code),
                static_cast<unsigned>(attempt), sample.voltage, target,
                sample.valid ? 1u : 0u, saturated ? 1u : 0u);
        if (!sample.valid && !saturated) return false;
        if (attempt == 1 && firstVoltage != nullptr) *firstVoltage = sample.voltage;
        if (lastVoltage != nullptr) *lastVoltage = sample.voltage;
        if (!saturated && sample.voltage < target) { crossed = false; sawBelow = true; }
        else sawAbove = true;
    }
    if (mixed != nullptr) *mixed = sawAbove && sawBelow;
    return true;
}
#endif

bool gld1LegacyFindRange(GldAds1256Reader& ads, GldDacMux& dac,
                         uint8_t ch, float target,
                         uint16_t& outLow, uint16_t& outHigh,
                         GldNullingLogFn logFn, GldNullingTickFn tickFn,
                         uint16_t startCode = 0) {
    uint16_t previous = startCode;
    uint32_t offset = 1;
    uint16_t current = static_cast<uint16_t>(
        startCode < board::GLD_DAC_CODE_MAX ? startCode + 1u : board::GLD_DAC_CODE_MAX);
    emitLog(logFn, "NULLING_EXP_START ch=%u sensor=%s target=%.6f maxStep=%u",
            static_cast<unsigned>(ch), sensorName(ch), target,
            static_cast<unsigned>(GLD1_LEGACY_EXP_MAX_STEP));
    while (true) {
        if (!writeGld1LegacyCode(dac, ch, current, tickFn)) {
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=exponential reason=dac_write_failed code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(current));
            return false;
        }
        bool saturatedUpperBound = false;
        const Snapshot sample = readGld1LegacyExactAverage(
            ads, ch, GLD1_LEGACY_AVG_COUNT, "exponential", current, logFn, tickFn,
            true, &saturatedUpperBound, nullptr, target);
        emitLog(logFn, "NULLING_EXP_STEP ch=%u sensor=%s code=%u voltage=%.9f target=%.9f valid=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(current),
                sample.voltage, target, sample.valid ? 1u : 0u);
        if (!sample.valid && !saturatedUpperBound) {
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=exponential reason=adc_invalid code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(current));
            return false;
        }
        bool crossed = sample.voltage >= target || saturatedUpperBound;
#if PGL_GLD4_GLD1_NULLING_TRIAL
        bool mixedRecheck = false;
#if PGL_GLD4_SEQUENTIAL_NULLING
        // Readings that straddle the target mean this code is at the crossing:
        // hand it to binary search. Two low rechecks only mean "keep going".
        if (crossed && !gld4ConfirmCrossing(ads, ch, current, target, true,
                                            crossed, logFn, tickFn, nullptr, nullptr, &mixedRecheck)) {
#else
        if (crossed && (!gld4ConfirmCrossing(ads, ch, current, target, true,
                                             crossed, logFn, tickFn, nullptr, nullptr, &mixedRecheck) ||
                        mixedRecheck || !crossed)) {
#endif
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=exponential reason=adc_invalid_recheck code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(current));
            return false;
        }
#if PGL_GLD4_SEQUENTIAL_NULLING
        if (mixedRecheck) crossed = true;
#endif
        if (!crossed && sample.voltage < target && !saturatedUpperBound) {
            // A false-low exponential sample would move the lower bound past
            // the true crossing; refuse to advance on inconsistent evidence.
            for (uint8_t attempt = 1; attempt <= 2; ++attempt) {
                bool saturated = false;
                const Snapshot check = readGld1LegacyExactAverage(
                    ads, ch, GLD1_LEGACY_AVG_COUNT, "exponential_recheck", current,
                    logFn, tickFn, true, &saturated, nullptr, target);
                emitLog(logFn, "NULLING_EXP_LOW_RECHECK ch=%u sensor=%s code=%u attempt=%u voltage=%.9f target=%.9f valid=%u saturated=%u",
                        static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(current),
                        static_cast<unsigned>(attempt), check.voltage, target,
                        check.valid ? 1u : 0u, saturated ? 1u : 0u);
#if PGL_GLD4_SEQUENTIAL_NULLING
                if (saturated || (check.valid && check.voltage >= target)) {
                    crossed = true;  // at the crossing, not an error
                    break;
                }
#endif
                if (!check.valid || saturated || check.voltage >= target) {
                    emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=exponential reason=inconsistent_or_invalid_recheck code=%u",
                            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(current));
                    return false;
                }
            }
        }
#endif
        if (crossed) {
            outLow = previous;
            outHigh = current;
            emitLog(logFn, "NULLING_EXP_RANGE ch=%u sensor=%s low=%u high=%u target=%.9f upper=%s",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(outLow),
                    static_cast<unsigned>(outHigh), target,
                    saturatedUpperBound ? "saturated" : "crossed");
            return true;
        }
        if (current == board::GLD_DAC_CODE_MAX) break;
        previous = current;
        // Probe the DAC at powers of two: 1, 2, 4, ..., 2048.  One final
        // 4095 probe preserves full DAC coverage without exceeding the
        // specified 2048 exponential step.
        offset *= 2u;
        if (offset <= GLD1_LEGACY_EXP_MAX_STEP && startCode + offset < board::GLD_DAC_CODE_MAX) {
            current = static_cast<uint16_t>(startCode + offset);
        } else {
            current = board::GLD_DAC_CODE_MAX;
        }
    }
    emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=exponential reason=range_not_found",
            static_cast<unsigned>(ch), sensorName(ch));
    return false;
}

bool gld1LegacyBinarySearch(GldAds1256Reader& ads, GldDacMux& dac,
                            uint8_t ch, float target,
                            uint16_t low, uint16_t high, uint16_t& outCode,
                            GldNullingLogFn logFn, GldNullingTickFn tickFn) {
    emitLog(logFn, "NULLING_BIN_START ch=%u sensor=%s low=%u high=%u target=%.9f",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(low),
            static_cast<unsigned>(high), target);
    while (low + 1u < high) {
        const uint16_t mid = static_cast<uint16_t>((low + high) / 2u);
        if (!writeGld1LegacyCode(dac, ch, mid, tickFn)) {
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=binary reason=dac_write_failed code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(mid));
            return false;
        }
        bool binarySaturatedUpper = false;
        const Snapshot sample = readGld1LegacyExactAverage(
            ads, ch, GLD1_LEGACY_AVG_COUNT, "binary", mid, logFn, tickFn
#if PGL_GLD4_GLD1_NULLING_TRIAL
            , true, &binarySaturatedUpper, nullptr, target
#endif
        );
        emitLog(logFn, "NULLING_BIN_STEP ch=%u sensor=%s code=%u voltage=%.9f target=%.9f valid=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(mid),
                sample.voltage, target, sample.valid ? 1u : 0u);
        if (!sample.valid && !binarySaturatedUpper) {
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=binary reason=adc_invalid code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(mid));
            return false;
        }
        bool crossed = binarySaturatedUpper || sample.voltage >= target;
#if PGL_GLD4_GLD1_NULLING_TRIAL
        // Check both sides. Advancing the low bound on one false-low reading
        // can skip the real crossing just as a false-high can misplace it.
        for (uint8_t attempt = 1; attempt <= 2; ++attempt) {
            bool checkUpper = false;
            const Snapshot check = readGld1LegacyExactAverage(
                ads, ch, GLD1_LEGACY_AVG_COUNT, "binary_recheck", mid,
                logFn, tickFn, true, &checkUpper, nullptr, target);
            emitLog(logFn, "NULLING_BINARY_RECHECK ch=%u sensor=%s code=%u attempt=%u voltage=%.9f target=%.9f valid=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(mid),
                    static_cast<unsigned>(attempt), check.voltage, target, check.valid ? 1u : 0u);
            if (!check.valid && !checkUpper) {
                emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=binary reason=inconsistent_or_invalid_recheck code=%u",
                        static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(mid));
                return false;
            }
            if ((checkUpper || check.voltage >= target) != crossed) {
                // Do not advance either bracket on ambiguous evidence. Three
                // fresh windows must agree before the search resumes.
                emitLog(logFn, "NULLING_BIN_UNCERTAIN ch=%u sensor=%s low=%u high=%u code=%u target=%.9f action=retry_same_code",
                        static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(low),
                        static_cast<unsigned>(high), static_cast<unsigned>(mid), target);
                bool retrySide = false;
                for (uint8_t retry = 1; retry <= 3; ++retry) {
                    bool retryUpper = false;
                    const Snapshot resample = readGld1LegacyExactAverage(
                        ads, ch, GLD1_LEGACY_AVG_COUNT, "binary_ambiguous_retry", mid,
                        logFn, tickFn, true, &retryUpper, nullptr, target);
                    emitLog(logFn, "NULLING_BIN_UNCERTAIN_RETRY ch=%u sensor=%s code=%u attempt=%u voltage=%.9f target=%.9f valid=%u",
                            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(mid),
                            static_cast<unsigned>(retry), resample.voltage, target, resample.valid ? 1u : 0u);
                    const bool side = retryUpper || resample.voltage >= target;
                    if ((!resample.valid && !retryUpper) || (retry > 1 && side != retrySide)) {
#if PGL_GLD4_SEQUENTIAL_NULLING
                        // Noise around the target: let confirm look at the window;
                        // without a crossing there the whole search repeats.
                        if (resample.valid) {
                            outCode = mid;
                            emitLog(logFn, "NULLING_BIN_AMBIGUOUS_TO_CONFIRM ch=%u sensor=%s low=%u high=%u code=%u target=%.9f",
                                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(low),
                                    static_cast<unsigned>(high), static_cast<unsigned>(mid), target);
                            return true;
                        }
#endif
                        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=binary reason=ambiguous_crossing code=%u",
                                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(mid));
                        return false;
                    }
                    retrySide = side;
                }
                crossed = retrySide;
                break;
            }
        }
#endif
        if (crossed) high = mid;
        else low = mid;
    }
    outCode = high;
    emitLog(logFn, "NULLING_BIN_DONE ch=%u sensor=%s selected=%u target=%.9f",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(outCode), target);
    return true;
}

bool gld1LegacyConfirm(GldAds1256Reader& ads, GldDacMux& dac,
                       uint8_t ch, float baselineV, float target,
                       uint16_t binaryCode, uint16_t& outCode, float& outVoltage,
                       GldNullingLogFn logFn, GldNullingTickFn tickFn,
                       const GldNullingConfig& config,
                       int* retryFrom = nullptr) {
    const uint8_t side = baselineV >= 0.0f
        ? GLD1_LEGACY_CONFIRM_POSITIVE_SIDE
        : GLD1_LEGACY_CONFIRM_NEGATIVE_SIDE;
    const int start = max<int>(board::GLD_DAC_CODE_MIN,
                               static_cast<int>(binaryCode) - static_cast<int>(side));
    const int end = min<int>(board::GLD_DAC_CODE_MAX,
                             static_cast<int>(binaryCode) + static_cast<int>(side));
    float bestOvershoot = 0.0f;
    bool found = false;
    uint16_t bestCode = 0;
    float bestVoltage = 0.0f;
    uint8_t candidateCount = 0;
    uint8_t belowTarget = 0;
    emitLog(logFn, "NULLING_CONFIRM_START ch=%u sensor=%s binary=%u candidates=%u target=%.9f minFinalV=%.9f",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(binaryCode),
#if PGL_GLD4_GLD1_NULLING_TRIAL
            static_cast<unsigned>(end - start + 1),
#else
            static_cast<unsigned>(side * 2u),
#endif
            target, config.minFinalV);
    for (int code = start; code <= end; ++code) {
#if !PGL_GLD4_GLD1_NULLING_TRIAL
        if (code == static_cast<int>(binaryCode)) continue;
#endif
        ++candidateCount;
        if (!writeGld1LegacyCode(dac, ch, static_cast<uint16_t>(code), tickFn)) {
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm reason=dac_write_failed code=%d",
                    static_cast<unsigned>(ch), sensorName(ch), code);
            return false;
        }
        Snapshot sample{};
#if PGL_GLD4_GLD1_NULLING_TRIAL
        // Gain is fixed: saturation is not a usable final measurement.
        constexpr uint8_t kMaxConfirmAttempts = 1;
        for (uint8_t attempt = 1; attempt <= kMaxConfirmAttempts; ++attempt) {
            bool saturationFailure = false;
            sample = readGld1LegacyExactAverage(
                ads, ch, GLD1_LEGACY_CONFIRM_COUNT, "confirm",
                static_cast<uint16_t>(code), logFn, tickFn, false, nullptr,
                &saturationFailure);
            emitLog(logFn, "NULLING_CONFIRM_ATTEMPT ch=%u sensor=%s code=%d attempt=%u max=%u valid=%u saturated=%u",
                    static_cast<unsigned>(ch), sensorName(ch), code,
                    static_cast<unsigned>(attempt), static_cast<unsigned>(kMaxConfirmAttempts),
                    sample.valid ? 1u : 0u, saturationFailure ? 1u : 0u);
            if (sample.valid || !saturationFailure || attempt == kMaxConfirmAttempts) break;
            pauseForMonitor(tickFn, 50);
        }
#else
        sample = readGld1LegacyExactAverage(
            ads, ch, GLD1_LEGACY_CONFIRM_COUNT, "confirm",
            static_cast<uint16_t>(code), logFn, tickFn);
#endif
        emitLog(logFn, "NULLING_CONFIRM_STEP ch=%u sensor=%s code=%d voltage=%.9f target=%.9f valid=%u",
                static_cast<unsigned>(ch), sensorName(ch), code, sample.voltage,
                target, sample.valid ? 1u : 0u);
        if (!sample.valid) {
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm reason=adc_invalid code=%d",
                    static_cast<unsigned>(ch), sensorName(ch), code);
            return false;
        }
        if (sample.voltage < target) ++belowTarget;
        if (sample.voltage < target || sample.voltage < config.minFinalV) continue;
        const float overshoot = sample.voltage - target;
        if (!found || overshoot < bestOvershoot) {
            found = true;
            bestOvershoot = overshoot;
            bestCode = static_cast<uint16_t>(code);
            bestVoltage = sample.voltage;
        }
    }
#if PGL_GLD4_GLD1_NULLING_TRIAL && defined(PGL_GLD_BOARD_PROFILE_GLD_ATEX) && PGL_GLD_BOARD_PROFILE_GLD_ATEX
    // MQ5 and MQ2 can move their crossing beyond the initial confirm window.
    // Track the measured crossing instead of hard-coding a sweep DAC value.
    // Stop on any invalid measurement or I2C failure; never accept saturation.
    if (retryFrom == nullptr && !found && (ch == 3u || ch == 7u)) {
        constexpr int kMaxExtraCodes = 60;
        emitLog(logFn, "NULLING_KNEE_TRACK ch=%u sensor=%s dir=up from=%d limit=%d target=%.9f",
                static_cast<unsigned>(ch), sensorName(ch), end + 1, kMaxExtraCodes, target);
        for (int step = 1; step <= kMaxExtraCodes &&
                           end + step <= static_cast<int>(board::GLD_DAC_CODE_MAX); ++step) {
            const int code = end + step;
            if (!writeGld1LegacyCode(dac, ch, static_cast<uint16_t>(code), tickFn)) {
                emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm reason=dac_write_failed code=%d",
                        static_cast<unsigned>(ch), sensorName(ch), code);
                return false;
            }
            bool saturationFailure = false;
            const Snapshot sample = readGld1LegacyExactAverage(
                ads, ch, GLD1_LEGACY_CONFIRM_COUNT, "confirm",
                static_cast<uint16_t>(code), logFn, tickFn, false, nullptr,
                &saturationFailure);
            emitLog(logFn, "NULLING_KNEE_STEP ch=%u sensor=%s code=%d voltage=%.9f target=%.9f valid=%u saturated=%u",
                    static_cast<unsigned>(ch), sensorName(ch), code, sample.voltage, target,
                    sample.valid ? 1u : 0u, saturationFailure ? 1u : 0u);
            if (!sample.valid) {
                emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm reason=adc_invalid code=%d",
                        static_cast<unsigned>(ch), sensorName(ch), code);
                return false;
            }
            if (sample.voltage >= target && sample.voltage >= config.minFinalV) {
                found = true;
                bestCode = static_cast<uint16_t>(code);
                bestVoltage = sample.voltage;
                emitLog(logFn, "NULLING_KNEE_FOUND ch=%u sensor=%s code=%d steps=%d",
                        static_cast<unsigned>(ch), sensorName(ch), code, step);
                break;
            }
        }
    }
#endif
    if (retryFrom != nullptr && (!found || belowTarget == 0)) {
        // No crossing inside the window: the caller repeats exponential and
        // binary search. Upward from the window when everything stayed below.
        *retryFrom = (!found && belowTarget == candidateCount) ? end : 0;
        emitLog(logFn, "NULLING_CONFIRM_NO_CROSS ch=%u sensor=%s from=%d to=%d below=%u retryFrom=%d",
                static_cast<unsigned>(ch), sensorName(ch), start, end,
                static_cast<unsigned>(belowTarget), *retryFrom);
        return false;
    }
    if (!found) {
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm reason=no_valid_candidate count=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(candidateCount));
        return false;
    }
#if PGL_GLD4_GLD1_NULLING_TRIAL
    // GLD4 acceptance policy: reject the actual optimum if its code is too
    // low. Never force a larger code or alter the GLD1 acceptance path.
    if (bestCode <= 50u) {
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm reason=dac_below_min code=%u min=51",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(bestCode));
        return false;
    }
#endif
    if (!dac.writeDac(ch, bestCode)) {
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm reason=dac_select_write_failed code=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(bestCode));
        return false;
    }
    outCode = bestCode;
    outVoltage = bestVoltage;
#if PGL_GLD4_GLD1_NULLING_TRIAL
    emitLog(logFn, "NULLING_CONFIRM_OK ch=%u sensor=%s code=%u voltage=%.9f target=%.9f overshoot=%.9f candidates=%u mode=confirm_initial_only",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(outCode),
            outVoltage, target, bestOvershoot, static_cast<unsigned>(candidateCount));
#else
    emitLog(logFn, "NULLING_CONFIRM_OK ch=%u sensor=%s code=%u voltage=%.9f target=%.9f overshoot=%.9f candidates=%u",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(outCode),
            outVoltage, target, bestOvershoot, static_cast<unsigned>(candidateCount));
#endif
    return true;
}

ChannelResult nullOneChannelGld1Legacy(GldAds1256Reader& ads, GldDacMux& dac,
                                        uint8_t ch, GldNullingLogFn logFn,
                                        GldNullingTickFn tickFn,
                                        const GldNullingConfig& config) {
    ChannelResult result{};
    emitLog(logFn, "NULLING_CH_START ch=%u sensor=%s algorithm=gld1_legacy_deterministic",
            static_cast<unsigned>(ch), sensorName(ch));
    if (!writeGld1LegacyCode(dac, ch, 0, tickFn)) {
        result.errorCode = 1;
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=baseline reason=dac_zero_write_failed",
                static_cast<unsigned>(ch), sensorName(ch));
        return result;
    }

    float baselineSum = 0.0f;
#if PGL_GLD4_GLD1_NULLING_TRIAL
    float baselineMin = INFINITY;
    float baselineMax = -INFINITY;
#endif
#if PGL_GLD4_SEQUENTIAL_NULLING
    constexpr uint8_t kBaselineReads = 10;
    for (uint8_t index = 0; index < kBaselineReads; ++index) {
        const Snapshot sample = readGld1LegacyExactAverage(
            ads, ch, 1, "baseline", 0, logFn, tickFn);
        emitLog(logFn, "NULLING_BASELINE_STEP ch=%u sensor=%s code=0 sample=%u voltage=%.9f valid=%u samples=1",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(index + 1u),
                sample.voltage, sample.valid ? 1u : 0u);
        if (!sample.valid) {
            result.errorCode = 2;
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=baseline reason=adc_invalid code=0",
                    static_cast<unsigned>(ch), sensorName(ch));
            return result;
        }
        baselineSum += sample.voltage;
        baselineMin = fminf(baselineMin, sample.voltage);
        baselineMax = fmaxf(baselineMax, sample.voltage);
    }
    result.baselineV = baselineSum / static_cast<float>(kBaselineReads);
    constexpr unsigned baselinePoints = 1u;
    constexpr unsigned baselineSamples = kBaselineReads;
#else
    for (uint16_t code = 0; code <= GLD1_LEGACY_BASELINE_MAX; ++code) {
        if (!writeGld1LegacyCode(dac, ch, code, tickFn)) {
            result.errorCode = 1;
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=baseline reason=dac_write_failed code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(code));
            return result;
        }
        const Snapshot sample = readGld1LegacyExactAverage(
            ads, ch, GLD1_LEGACY_AVG_COUNT, "baseline", code, logFn, tickFn);
        emitLog(logFn, "NULLING_BASELINE_STEP ch=%u sensor=%s code=%u voltage=%.9f valid=%u samples=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(code),
                sample.voltage, sample.valid ? 1u : 0u,
                static_cast<unsigned>(GLD1_LEGACY_AVG_COUNT));
        if (!sample.valid) {
            result.errorCode = 2;
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=baseline reason=adc_invalid code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(code));
            return result;
        }
        baselineSum += sample.voltage;
#if PGL_GLD4_GLD1_NULLING_TRIAL
        baselineMin = fminf(baselineMin, sample.voltage);
        baselineMax = fmaxf(baselineMax, sample.voltage);
#endif
    }
    result.baselineV = baselineSum / static_cast<float>(GLD1_LEGACY_BASELINE_MAX + 1u);
    constexpr unsigned baselinePoints = GLD1_LEGACY_BASELINE_MAX + 1u;
    constexpr unsigned baselineSamples = GLD1_LEGACY_AVG_COUNT;
#endif
    float threshold = gld1LegacyThreshold(result.baselineV, config);
    float target = gld1LegacyTarget(result.baselineV, config);
#if PGL_GLD4_GLD1_NULLING_TRIAL
    // Three times the observed baseline span is a conservative provisional
    // noise guard. A noisy sensor may fail rather than silently accept noise.
    threshold = fmaxf(threshold, 3.0f * (baselineMax - baselineMin));
    target = fmaxf(result.baselineV, 0.0f) + threshold;
    emitLog(logFn, "NULLING_BASELINE_NOISE ch=%u sensor=%s min=%.9f max=%.9f span=%.9f multiplier=3 threshold=%.9f",
            static_cast<unsigned>(ch), sensorName(ch), baselineMin, baselineMax,
            baselineMax - baselineMin, threshold);
    constexpr float fixed64UnsaturatedLimit = 0.95f * (2.0f * GLD_ADS1256_VREF_VOLTS) / 64.0f;
    if (target >= fixed64UnsaturatedLimit || config.minFinalV >= fixed64UnsaturatedLimit) {
        result.errorCode = 2;
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=baseline reason=target_outside_gain64_range target=%.9f limit=%.9f",
                static_cast<unsigned>(ch), sensorName(ch), target, fixed64UnsaturatedLimit);
        return result;
    }
#endif
    emitLog(logFn, "NULLING_BASELINE_DONE ch=%u sensor=%s baseline=%.9f target=%.9f threshold=%.9f points=%u samples=%u",
            static_cast<unsigned>(ch), sensorName(ch), result.baselineV, target, threshold,
            baselinePoints, baselineSamples);

    uint16_t low = 0;
    uint16_t high = 0;
    uint16_t selected = 0;
#if PGL_GLD4_SEQUENTIAL_NULLING
    constexpr uint8_t kMaxSearchRounds = 8;
    int searchFrom = 0;
    bool confirmed = false;
    for (uint8_t round = 1; round <= kMaxSearchRounds && !confirmed; ++round) {
        if (!gld1LegacyFindRange(ads, dac, ch, target, low, high, logFn, tickFn,
                                 static_cast<uint16_t>(searchFrom)) ||
            !gld1LegacyBinarySearch(ads, dac, ch, target, low, high, selected, logFn, tickFn)) {
            result.errorCode = 3;
            return result;
        }
        int retryFrom = -1;
        confirmed = gld1LegacyConfirm(ads, dac, ch, result.baselineV, target, selected,
                                      selected, result.afterV, logFn, tickFn, config, &retryFrom);
        if (!confirmed) {
            if (retryFrom < 0) {  // hard failure, already logged
                result.errorCode = 4;
                return result;
            }
            searchFrom = retryFrom;
        }
    }
    if (!confirmed) {
        result.errorCode = 4;
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm reason=no_cross_after_repeat rounds=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(kMaxSearchRounds));
        return result;
    }
#else
    if (!gld1LegacyFindRange(ads, dac, ch, target, low, high, logFn, tickFn)) {
        result.errorCode = 3;
        return result;
    }
    if (!gld1LegacyBinarySearch(ads, dac, ch, target, low, high, selected, logFn, tickFn)) {
        result.errorCode = 3;
        return result;
    }
    if (!gld1LegacyConfirm(ads, dac, ch, result.baselineV, target, selected,
                           selected, result.afterV, logFn, tickFn, config)) {
        result.errorCode = 4;
        return result;
    }
#endif
    result.dacCode = selected;
    result.success = true;
    emitLog(logFn, "NULLING_CH_OK ch=%u sensor=%s dac=%u baseline=%.9f after=%.9f target=%.9f",
            static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(result.dacCode),
            result.baselineV, result.afterV, target);
    return result;
}
#endif

ChannelResult nullOneChannelExisting(GldAds1256Reader& ads, GldDacMux& dac,
                             uint8_t ch, GldNullingLogFn logFn,
                             GldNullingTickFn tickFn,
                             const GldNullingConfig& config) {
    ChannelResult r{};
    r.success = false;
    emitLog(logFn, "NULLING_CH_START ch=%u sensor=%s",
            static_cast<unsigned>(ch), sensorName(ch));

    const bool zeroWriteOk = writeDacRamped(dac, ch, 0, tickFn);
    emitLog(logFn, "NULLING_MCP_WRITE ch=%u sensor=%s mux=%u address=0x%02X code=0 ack=%u source=zero",
            static_cast<unsigned>(ch), sensorName(ch),
            static_cast<unsigned>(board::SENSOR_TO_MUX_CH[ch]),
            static_cast<unsigned>(board::MCP4725_ADDR), zeroWriteOk ? 1u : 0u);
    if (!zeroWriteOk) {
        r.errorCode = 1;
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=zero error=%u reason=%s",
                static_cast<unsigned>(ch), sensorName(ch),
                static_cast<unsigned>(r.errorCode), channelErrorName(r.errorCode));
        return r;
    }
    settle(tickFn);

    constexpr uint16_t BASELINE_PRESCAN_MAX = 10;
    emitLog(logFn, "NULLING_BASELINE_START ch=%u sensor=%s codeMin=%u codeMax=%u avgCount=%u",
            static_cast<unsigned>(ch), sensorName(ch),
            static_cast<unsigned>(board::GLD_DAC_CODE_MIN),
            static_cast<unsigned>(BASELINE_PRESCAN_MAX), static_cast<unsigned>(AVG_COUNT));
    float baselineSum = 0.0f;
    float baselineSpreads[11]{};
    uint8_t baselineCount = 0;
    for (uint16_t code = 0; code <= BASELINE_PRESCAN_MAX; ++code) {
        const bool writeOk = writeDacRamped(dac, ch, code, tickFn);
        settle(tickFn);
        // Baseline intentionally records the observed spread before deciding
        // the channel's own stability limit; do not apply a global gate here.
        const Snapshot sample = readSettledAverage(ads, ch, AVG_COUNT, tickFn, 1.0e9f);
        emitStability(logFn, "baseline", ch, code, sample);
        emitLog(logFn, "NULLING_BASELINE_STEP ch=%u sensor=%s code=%u voltage=%.9f valid=%u write=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(code),
                sample.voltage, sample.valid ? 1u : 0u, writeOk ? 1u : 0u);
        if (sample.valid && (!GLD1_STABILITY_GUARD || writeOk)) {
            baselineSum += sample.voltage;
            baselineSpreads[baselineCount] = sample.spreadV;
            ++baselineCount;
        }
    }
    if (baselineCount == 0 || (GLD1_STABILITY_GUARD && baselineCount != BASELINE_PRESCAN_MAX + 1u)) {
        r.errorCode = baselineCount == 0 ? 2 : 11;
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=baseline error=%u reason=%s",
                static_cast<unsigned>(ch), sensorName(ch),
                static_cast<unsigned>(r.errorCode), channelErrorName(r.errorCode));
        return r;
    }
    r.baselineV = baselineSum / static_cast<float>(baselineCount);
    float medianSpreadV = 0.0f;
    float madSpreadV = 0.0f;
    const float stabilityToleranceV = adaptiveStabilityToleranceV(
        baselineSpreads, baselineCount, medianSpreadV, madSpreadV);
    emitLog(logFn, "NULLING_BASELINE_DONE ch=%u sensor=%s baseline=%.6f validSamples=%u medianSpread=%.9f madSpread=%.9f stabilityTolerance=%.9f",
            static_cast<unsigned>(ch), sensorName(ch), r.baselineV,
            static_cast<unsigned>(baselineCount), medianSpreadV, madSpreadV, stabilityToleranceV);

    GldNullingConfig channelConfig = config;
    channelConfig.thresholdV = effectiveThresholdForChannel(
        r.baselineV, stabilityToleranceV, config);
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
    r.effectiveThresholdV = channelConfig.thresholdV;
#endif
    emitLog(logFn, "NULLING_THRESHOLD_DERIVED ch=%u sensor=%s effective=%.9f baselineTerm=%.9f noiseTerm=%.9f floor=%.9f ratio=%.3f noiseMultiplier=%.3f",
            static_cast<unsigned>(ch), sensorName(ch), channelConfig.thresholdV,
            fabsf(r.baselineV) * BASELINE_THRESHOLD_RATIO,
            stabilityToleranceV * BASELINE_NOISE_MULTIPLIER,
            config.thresholdV, BASELINE_THRESHOLD_RATIO, BASELINE_NOISE_MULTIPLIER);

    uint16_t low = 0;
    uint16_t high = 0;
    uint16_t resumeFrom = 0;
    uint8_t rejectedBrackets = 0;
    DecisionIssue issue = DecisionIssue::None;
    emitStageTransition(logFn, ch, "baseline", "exponential");
    uint16_t selected = 0;
    while (true) {
        if (!findRange(ads, dac, ch, r.baselineV, low, high, logFn, tickFn, channelConfig,
                       stabilityToleranceV, issue, resumeFrom)) {
            if (GLD1_STABILITY_GUARD && issue != DecisionIssue::None) {
                emitLog(logFn, "NULLING_SEARCH_HARD_FAIL stage=exp ch=%u reason=%s", static_cast<unsigned>(ch), decisionIssueName(issue));
            }
            r.errorCode = decisionErrorCode(issue, 3);
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=exponential error=%u reason=%s",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode),
                    channelErrorName(r.errorCode));
            return r;
        }
        if (!recheckExponentialCrossing(ads, dac, ch, r.baselineV, high, logFn, tickFn,
                                        channelConfig, stabilityToleranceV, issue)) {
            if (GLD1_STABILITY_GUARD &&
                (issue == DecisionIssue::AdcInvalid || issue == DecisionIssue::DacWriteFailed ||
                 high >= board::GLD_DAC_CODE_MAX || ++rejectedBrackets >= STABILITY_SEARCH_MAX_BRACKETS)) {
                r.errorCode = decisionErrorCode(issue, issue != DecisionIssue::None ? 8 : 3);
                emitLog(logFn, "NULLING_SEARCH_STOP stage=exp_recheck ch=%u reason=%s rejected=%u", static_cast<unsigned>(ch), decisionIssueName(issue), static_cast<unsigned>(rejectedBrackets));
                emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=exp_recheck error=%u reason=%s",
                        static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode), channelErrorName(r.errorCode));
                return r;
            }
            emitLog(logFn, "NULLING_EXP_BRACKET_REJECT ch=%u sensor=%s low=%u high=%u reason=recheck_failed",
                    static_cast<unsigned>(ch), sensorName(ch),
                    static_cast<unsigned>(low), static_cast<unsigned>(high));
            resumeFrom = high;
            continue;
        }
        emitStageTransition(logFn, ch, "exponential", "binary");
        selected = binarySearch(ads, dac, ch, r.baselineV, low, high, logFn, tickFn,
                                channelConfig, stabilityToleranceV, issue);
        if (GLD1_STABILITY_GUARD && issue != DecisionIssue::None) {
            r.errorCode = decisionErrorCode(issue, 8);
            emitLog(logFn, "NULLING_SEARCH_HARD_FAIL stage=bin ch=%u reason=%s", static_cast<unsigned>(ch), decisionIssueName(issue));
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=binary error=%u reason=%s", static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode), channelErrorName(r.errorCode));
            return r;
        }
        emitStageTransition(logFn, ch, "binary", "confirm");
        if (confirmCode(ads, dac, ch, r.baselineV, selected, high, logFn, tickFn,
                        channelConfig, stabilityToleranceV, issue)) {
            break;
        }
        if (GLD1_STABILITY_GUARD &&
            (issue == DecisionIssue::AdcInvalid || issue == DecisionIssue::DacWriteFailed ||
             high >= board::GLD_DAC_CODE_MAX || ++rejectedBrackets >= STABILITY_SEARCH_MAX_BRACKETS)) {
            r.errorCode = decisionErrorCode(issue, issue != DecisionIssue::None ? 9 : 4);
            emitLog(logFn, "NULLING_SEARCH_STOP stage=confirm ch=%u reason=%s rejected=%u", static_cast<unsigned>(ch), decisionIssueName(issue), static_cast<unsigned>(rejectedBrackets));
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=confirm error=%u reason=%s",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode), channelErrorName(r.errorCode));
            return r;
        }
        emitLog(logFn, "NULLING_CONFIRM_RESUME_EXP ch=%u sensor=%s low=%u high=%u selected=%u reason=confirm_failed",
                static_cast<unsigned>(ch), sensorName(ch),
                static_cast<unsigned>(low), static_cast<unsigned>(high),
                static_cast<unsigned>(selected));
        resumeFrom = high;
        emitStageTransition(logFn, ch, "confirm", "exponential_resume");
    }

    if (!writeDacRamped(dac, ch, selected, tickFn)) {
        r.errorCode = 5;
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=final_write error=%u reason=%s",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode),
                channelErrorName(r.errorCode));
        return r;
    }
    settle(tickFn);
    Snapshot after = readDecisionAverage(ads, ch, selected, AVG_COUNT, tickFn,
                                         stabilityToleranceV, logFn, "final");
    emitStability(logFn, "final", ch, selected, after);
    r.afterV = after.voltage;
    if (!decisionSampleUsable(after)) {
        r.errorCode = after.valid ? 10 : 6;
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=after_read error=%u reason=%s",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode),
                channelErrorName(r.errorCode));
        return r;
    }
    uint8_t finalBumps = 0;
    float afterDelta = after.voltage - r.baselineV;
    bool afterZeroMargin = after.voltage >= -channelConfig.thresholdV;
    while ((after.voltage < channelConfig.minFinalV || !afterZeroMargin || afterDelta < channelConfig.thresholdV) &&
           finalBumps < FINAL_CHECK_MAX_BUMPS &&
           selected < board::GLD_DAC_CODE_MAX) {
        ++selected;
        ++finalBumps;
        if (!writeDacRamped(dac, ch, selected, tickFn)) { r.errorCode = 5; return r; }
        settle(tickFn);
        after = readDecisionAverage(ads, ch, selected, AVG_COUNT, tickFn,
                                    stabilityToleranceV, logFn, "final_bump");
        emitStability(logFn, "final_bump", ch, selected, after);
        r.afterV = after.voltage;
        if (!decisionSampleUsable(after)) {
            r.errorCode = after.valid ? 10 : 6;
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=final_bump error=%u reason=%s",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode), channelErrorName(r.errorCode));
            return r;
        }
        afterDelta = after.voltage - r.baselineV;
        afterZeroMargin = after.voltage >= -channelConfig.thresholdV;
    }
    if (after.voltage < channelConfig.minFinalV || !afterZeroMargin || afterDelta < channelConfig.thresholdV) {
        r.errorCode = 7;
        emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=final_check error=%u reason=%s after=%.9f delta=%.6f threshold=%.6f min=%.9f zeroMargin=%u bumps=%u",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode),
                channelErrorName(r.errorCode), after.voltage, afterDelta, channelConfig.thresholdV, channelConfig.minFinalV,
                afterZeroMargin ? 1u : 0u, static_cast<unsigned>(finalBumps));
        return r;
    }
    // A bumped DAC code did not receive the original independent verify.
    // Require a second independent stable read at that final code as well.
    if (GLD1_STABILITY_GUARD && finalBumps > 0) {
        const Snapshot verifyFinal = readDecisionAverage(ads, ch, selected, AVG_COUNT, tickFn,
                                                         stabilityToleranceV, logFn, "final_bump_verify");
        emitStability(logFn, "final_bump_verify", ch, selected, verifyFinal);
        if (!decisionSampleUsable(verifyFinal) || verifyFinal.voltage < channelConfig.minFinalV ||
            verifyFinal.voltage < -channelConfig.thresholdV ||
            verifyFinal.voltage - r.baselineV < channelConfig.thresholdV) {
            r.errorCode = decisionSampleUsable(verifyFinal) ? 7 : (verifyFinal.valid ? 10 : 6);
            emitLog(logFn, "NULLING_CH_FAIL ch=%u sensor=%s stage=final_bump_verify error=%u reason=%s",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(r.errorCode), channelErrorName(r.errorCode));
            return r;
        }
        r.afterV = verifyFinal.voltage;
        afterDelta = verifyFinal.voltage - r.baselineV;
    }
    r.dacCode  = selected;
    r.success  = true;
    r.errorCode = 0;
    emitLog(logFn,
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
            "NULLING_TRIAL_CANDIDATE ch=%u sensor=%s dac=%u baseline=%.6f after=%.9f delta=%.6f threshold=%.6f",
#else
            "NULLING_CH_OK ch=%u sensor=%s dac=%u baseline=%.6f after=%.9f delta=%.6f threshold=%.6f",
#endif
            static_cast<unsigned>(ch), sensorName(ch),
            static_cast<unsigned>(r.dacCode), r.baselineV, r.afterV, afterDelta, channelConfig.thresholdV);
    return r;
}

ChannelResult nullOneChannel(GldAds1256Reader& ads, GldDacMux& dac,
                             uint8_t ch, GldNullingLogFn logFn,
                             GldNullingTickFn tickFn,
                             const GldNullingConfig& config) {
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
    // Exactly one attempt at the dwell selected by the enclosing batch.
    constexpr float kMinimumToleranceV = 0.00001f;
    const uint32_t dwell = trialSettleMs;
    emitLog(logFn, "NULLING_TRIAL_START ch=%u settleMs=%lu", static_cast<unsigned>(ch), static_cast<unsigned long>(dwell));
    ChannelResult result = nullOneChannelExisting(ads, dac, ch, logFn, tickFn, config);
    if (!result.success) {
        emitLog(logFn, "NULLING_TRIAL_REJECT ch=%u settleMs=%lu reason=channel_failed", static_cast<unsigned>(ch), static_cast<unsigned long>(dwell));
        return result;
    }
    // Separate delayed reference prevents accepting a fast transient or
    // the unverified fallback in the underlying legacy algorithm.
    pauseForMonitor(tickFn, 150);
    const float tolerance = fmaxf(config.thresholdV, kMinimumToleranceV);
    const Snapshot reference = readSettledAverage(ads, ch, CONFIRM_COUNT, tickFn, tolerance);
    const bool accepted = gld4TrialReferenceAccept(reference.valid, reference.stable,
        result.afterV, reference.voltage, result.baselineV, config.minFinalV,
        result.effectiveThresholdV, tolerance);
    emitLog(logFn, "NULLING_TRIAL_REFERENCE ch=%u settleMs=%lu fast=%.9f reference=%.9f spread=%.9f tolerance=%.9f valid=%u stable=%u accepted=%u",
            static_cast<unsigned>(ch), static_cast<unsigned long>(dwell), result.afterV, reference.voltage,
            reference.spreadV, tolerance, reference.valid ? 1u : 0u, reference.stable ? 1u : 0u, accepted ? 1u : 0u);
    if (accepted) {
        result.afterV = reference.voltage;
        emitLog(logFn, "NULLING_CH_OK ch=%u sensor=%s dac=%u baseline=%.6f after=%.9f settleMs=%lu reference=verified",
                static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(result.dacCode),
                result.baselineV, result.afterV, static_cast<unsigned long>(dwell));
        return result;
    }
    result.success = false;
    result.errorCode = 10;
    return result;
#elif PGL_GLD1_LEGACY_PATH_FOR_SERVICE
    return nullOneChannelGld1Legacy(ads, dac, ch, logFn, tickFn, config);
#else
    return nullOneChannelExisting(ads, dac, ch, logFn, tickFn, config);
#endif
}

}  // namespace

GldNullingServiceResult runNullingService(GldAds1256Reader& ads,
                                          GldDacMux& dac,
                                          GldNullingLogFn logFn,
                                          GldNullingTickFn tickFn,
                                          const GldNullingConfig& config,
                                          uint8_t channelMask,
                                          const GldNullingChannelHooks* hooks) {
    GldNullingServiceResult out{};
    out.status = GldNullingStatus::Ok;

    const uint8_t validMask = static_cast<uint8_t>((1u << board::SENSOR_COUNT) - 1u);
    const uint8_t selectedMask = static_cast<uint8_t>(channelMask & validMask);
    for (uint8_t ch = 0; ch < board::SENSOR_COUNT; ++ch) {
        if ((selectedMask & static_cast<uint8_t>(1u << ch)) != 0u) ++out.attemptedCount;
    }

    out.profile.algorithmVersion = NULLING_PROFILE_ALGORITHM_VERSION;
#if PGL_GLD4_GLD1_NULLING_TRIAL
    emitLog(logFn, "NULLING_GLD4_GLD1_TRIAL enabled=1 profile=GLDATEX algorithm=gld1_legacy_deterministic");
    emitLog(logFn, "NULLING_FIXED_GAIN gain=64 autoGain=0 scope=all_nulling_reads");
#endif
#if PGL_GLD1_LEGACY_PATH_FOR_SERVICE
    emitLog(logFn, "NULLING_SERVICE_START algorithm=gld1_legacy_deterministic channels=%u channelMask=0x%02X baselineSamples=%u searchSamples=%u confirmSamples=%u confirmPositive=%u confirmNegative=%u settleMs=%lu expMaxStep=%u thresholdV=%.6f minFinalV=%.6f",
            static_cast<unsigned>(out.attemptedCount), static_cast<unsigned>(selectedMask),
            static_cast<unsigned>(GLD1_LEGACY_AVG_COUNT),
            static_cast<unsigned>(GLD1_LEGACY_AVG_COUNT),
            static_cast<unsigned>(GLD1_LEGACY_CONFIRM_COUNT),
            static_cast<unsigned>(GLD1_LEGACY_CONFIRM_POSITIVE_SIDE * 2u),
            static_cast<unsigned>(GLD1_LEGACY_CONFIRM_NEGATIVE_SIDE * 2u),
            static_cast<unsigned long>(SETTLE_MS),
            static_cast<unsigned>(GLD1_LEGACY_EXP_MAX_STEP), config.thresholdV, config.minFinalV);
#else
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
    emitLog(logFn, "NULLING_SERVICE_START algorithm=gld4_batch_experiment channels=%u channelMask=0x%02X firstSettleMs=5 referenceMs=150 thresholdV=%.6f minFinalV=%.6f",
            static_cast<unsigned>(out.attemptedCount), static_cast<unsigned>(selectedMask), config.thresholdV, config.minFinalV);
#else
    emitLog(logFn, "NULLING_SERVICE_START channels=%u channelMask=0x%02X avgCount=%u confirmCount=%u settleMs=%lu stabilityWindows=%u stabilityGapMs=%lu stability=adaptive_per_channel thresholdV=%.6f minFinalV=%.6f",
            static_cast<unsigned>(out.attemptedCount), static_cast<unsigned>(selectedMask),
            static_cast<unsigned>(AVG_COUNT),
            static_cast<unsigned>(CONFIRM_COUNT), static_cast<unsigned long>(SETTLE_MS),
            static_cast<unsigned>(STABILITY_WINDOW_COUNT), static_cast<unsigned long>(STABILITY_SAMPLE_GAP_MS),
            config.thresholdV, config.minFinalV);
#endif
    if (GLD1_STABILITY_GUARD) {
        emitLog(logFn, "NULLING_STABILITY_GUARD=ON decisionAttempts=%u requireStable=recheck,verify,final",
                static_cast<unsigned>(STABILITY_DECISION_MAX_ATTEMPTS));
        emitLog(logFn, "NULLING_RECOVERY=ON maxRejectedBrackets=%u maxVerifyCandidates=%u",
                static_cast<unsigned>(STABILITY_SEARCH_MAX_BRACKETS),
                static_cast<unsigned>(STABILITY_VERIFY_MAX_CANDIDATES));
        emitLog(logFn, "NULLING_CONFIRM_SCAN_MAX_POINTS=30");
    }
#endif

    if (!ads.ready()) {
        serviceTick(tickFn);
        out.status = GldNullingStatus::AdsNotReady;
        emitLog(logFn, "NULLING_SERVICE_BLOCKED status=%s", gldNullingStatusName(out.status));
        return out;
    }
    if (!dac.ready()) {
        serviceTick(tickFn);
        out.status = GldNullingStatus::DacNotReady;
        emitLog(logFn, "NULLING_SERVICE_BLOCKED status=%s", gldNullingStatusName(out.status));
        return out;
    }
    if (selectedMask == 0u) {
        out.status = GldNullingStatus::AllChannelsFailed;
        emitLog(logFn, "NULLING_SERVICE_BLOCKED status=%s reason=no_channels_selected", gldNullingStatusName(out.status));
        return out;
    }
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
    if (selectedMask != validMask) {
        out.status = GldNullingStatus::AllChannelsFailed;
        emitLog(logFn, "NULLING_SERVICE_BLOCKED status=%s reason=batch_requires_all_channels", gldNullingStatusName(out.status));
        return out;
    }
#endif

    // All sensor bridges warm up together before the caller begins its
    // board-specific DAC-write policy.  GLD2 may then isolate the active
    // module if an all-rails-on I2C path is not electrically reliable.
    emitLog(logFn, "NULLING_SENSOR_POWER_MODE=all_on_warmup_dac_policy=caller_managed warmupMs=%lu",
            static_cast<unsigned long>(NULLING_ALL_SENSORS_WARMUP_MS));
    if (hooks == nullptr || hooks->prepare == nullptr) {
        warmupAllSensorsWithCountdown(logFn, tickFn);
    } else {
        emitLog(logFn, "NULLING_SEQUENTIAL mode=one_sensor_at_a_time channels=%u", static_cast<unsigned>(out.attemptedCount));
    }

    uint8_t successes = 0;
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
    constexpr uint32_t kTrials[] = {5, 10, 20, 40, 80, 150};
    for (const uint32_t dwell : kTrials) {
        // Never combine channel results from different dwell batches.
        out.profile = GldNullingProfile{};
        out.profile.algorithmVersion = NULLING_PROFILE_ALGORITHM_VERSION;
        successes = 0;
        trialSettleMs = dwell;
        emitLog(logFn, "NULLING_BATCH_START settleMs=%lu", static_cast<unsigned long>(dwell));
#endif
    for (uint8_t ch = 0; ch < board::SENSOR_COUNT; ++ch) {
        if ((selectedMask & static_cast<uint8_t>(1u << ch)) == 0u) continue;
        serviceTick(tickFn);
#if PGL_GLD4_GLD1_NULLING_TRIAL
        emitLog(logFn, "NULLING_ATTEMPT_START ch=%u sensor=%s attempt=1 max=2",
                static_cast<unsigned>(ch), sensorName(ch));
#endif
        const bool sequential = hooks != nullptr && hooks->prepare != nullptr;
        ChannelResult cr{};
        bool prepared = true;
        if (sequential) {
            // Rail ON + stable + MCP check; a failed preparation is retried once.
            prepared = hooks->prepare(ch);
            if (!prepared) {
                emitLog(logFn, "NULLING_SEQ_PREPARE_RETRY ch=%u sensor=%s attempt=2 max=2",
                        static_cast<unsigned>(ch), sensorName(ch));
                prepared = hooks->prepare(ch);
            }
            if (!prepared) {
                emitLog(logFn, "NULLING_SEQ_PREPARE_FAILED ch=%u sensor=%s", static_cast<unsigned>(ch), sensorName(ch));
                cr.success = false;
                cr.errorCode = 1;
            }
        }
        if (prepared) {
        cr = nullOneChannel(ads, dac, ch, logFn, tickFn, config);
#if PGL_GLD4_GLD1_NULLING_TRIAL
        emitLog(logFn, "NULLING_ATTEMPT_DONE ch=%u sensor=%s attempt=1 max=2 success=%u error=%u code=%u",
                static_cast<unsigned>(ch), sensorName(ch), cr.success ? 1u : 0u,
                static_cast<unsigned>(cr.errorCode), static_cast<unsigned>(cr.dacCode));
        if (!cr.success) {
            emitLog(logFn, "NULLING_CHANNEL_RETRY ch=%u sensor=%s attempt=2 max=2 previousError=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(cr.errorCode));
            emitLog(logFn, "NULLING_ATTEMPT_START ch=%u sensor=%s attempt=2 max=2",
                    static_cast<unsigned>(ch), sensorName(ch));
            cr = nullOneChannel(ads, dac, ch, logFn, tickFn, config);
            emitLog(logFn, "NULLING_ATTEMPT_DONE ch=%u sensor=%s attempt=2 max=2 success=%u error=%u code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), cr.success ? 1u : 0u,
                    static_cast<unsigned>(cr.errorCode), static_cast<unsigned>(cr.dacCode));
        }
#endif
        if (sequential && cr.success && hooks->commit != nullptr && !hooks->commit(ch, cr.dacCode)) {
            emitLog(logFn, "NULLING_SEQ_COMMIT_FAILED ch=%u sensor=%s code=%u",
                    static_cast<unsigned>(ch), sensorName(ch), static_cast<unsigned>(cr.dacCode));
            cr.success = false;
        }
        }
        if (sequential && hooks->finish != nullptr) hooks->finish(ch);
        out.profile.dacCode[ch]   = cr.dacCode;
        out.profile.baselineV[ch] = cr.baselineV;
        out.profile.afterV[ch]    = cr.afterV;
        out.profile.channelOk[ch] = cr.success ? 1u : 0u;
        if (cr.success) ++successes;
    }
#if PGL_GLD4_ADAPTIVE_NULLING_EXPERIMENT
        emitLog(logFn, "NULLING_BATCH_RESULT settleMs=%lu passed=%u/%u", static_cast<unsigned long>(dwell),
                static_cast<unsigned>(successes), static_cast<unsigned>(out.attemptedCount));
        if (successes == out.attemptedCount) {
            emitLog(logFn, "NULLING_BATCH_ACCEPT settleMs=%lu", static_cast<unsigned long>(dwell));
            break;
        }
        emitLog(logFn, "NULLING_BATCH_REJECT settleMs=%lu", static_cast<unsigned long>(dwell));
    }
    trialSettleMs = SETTLE_MS;
#endif

    out.successCount = successes;
    if (successes == 0) {
        out.status = GldNullingStatus::AllChannelsFailed;
    } else if (successes < out.attemptedCount) {
        out.status = GldNullingStatus::PartialSuccess;
    }
    emitLog(logFn, "NULLING_SENSOR_POWER_RESTORE=CALLER_MANAGED");
    emitLog(logFn, "NULLING_SERVICE_DONE status=%s successCount=%u/%u",
            gldNullingStatusName(out.status),
            static_cast<unsigned>(out.successCount),
            static_cast<unsigned>(out.attemptedCount));
    return out;
}

GldNullingSingleResult runNullingServiceSingleChannel(GldAds1256Reader& ads,
                                                      GldDacMux& dac,
                                                      uint8_t channel,
                                                      GldNullingLogFn logFn,
                                                      GldNullingTickFn tickFn,
                                                      const GldNullingConfig& config) {
    GldNullingSingleResult out{};
    out.status = GldNullingStatus::Ok;

    if (!ads.ready()) {
        serviceTick(tickFn);
        out.status = GldNullingStatus::AdsNotReady;
        emitLog(logFn, "NULLING_SERVICE_BLOCKED status=%s channel=%u", gldNullingStatusName(out.status), static_cast<unsigned>(channel));
        return out;
    }
    if (!dac.ready()) {
        serviceTick(tickFn);
        out.status = GldNullingStatus::DacNotReady;
        emitLog(logFn, "NULLING_SERVICE_BLOCKED status=%s channel=%u", gldNullingStatusName(out.status), static_cast<unsigned>(channel));
        return out;
    }

    serviceTick(tickFn);
#if PGL_GLD4_GLD1_NULLING_TRIAL
    emitLog(logFn, "NULLING_ATTEMPT_START ch=%u sensor=%s attempt=1 max=2",
            static_cast<unsigned>(channel), sensorName(channel));
#endif
    ChannelResult cr = nullOneChannel(ads, dac, channel, logFn, tickFn, config);
#if PGL_GLD4_GLD1_NULLING_TRIAL
    emitLog(logFn, "NULLING_ATTEMPT_DONE ch=%u sensor=%s attempt=1 max=2 success=%u error=%u code=%u",
            static_cast<unsigned>(channel), sensorName(channel), cr.success ? 1u : 0u,
            static_cast<unsigned>(cr.errorCode), static_cast<unsigned>(cr.dacCode));
    if (!cr.success) {
        emitLog(logFn, "NULLING_CHANNEL_RETRY ch=%u sensor=%s attempt=2 max=2 previousError=%u",
                static_cast<unsigned>(channel), sensorName(channel), static_cast<unsigned>(cr.errorCode));
        emitLog(logFn, "NULLING_ATTEMPT_START ch=%u sensor=%s attempt=2 max=2",
                static_cast<unsigned>(channel), sensorName(channel));
        cr = nullOneChannel(ads, dac, channel, logFn, tickFn, config);
        emitLog(logFn, "NULLING_ATTEMPT_DONE ch=%u sensor=%s attempt=2 max=2 success=%u error=%u code=%u",
                static_cast<unsigned>(channel), sensorName(channel), cr.success ? 1u : 0u,
                static_cast<unsigned>(cr.errorCode), static_cast<unsigned>(cr.dacCode));
    }
#endif
    out.dacCode   = cr.dacCode;
    out.baselineV = cr.baselineV;
    out.afterV    = cr.afterV;
    out.success   = cr.success;
    out.status    = cr.success ? GldNullingStatus::Ok : GldNullingStatus::SingleChannelFailed;
    return out;
}

GldFullScaleSweepResult runFullScaleSweep(GldAds1256Reader& ads,
                                          GldDacMux& dac,
                                          uint8_t channel,
                                          uint16_t restoreCode,
                                          uint16_t stepSize,
                                          GldNullingLogFn logFn,
                                          GldNullingTickFn tickFn,
                                          GldFullScaleSweepCancelFn cancelFn) {
    GldFullScaleSweepResult out{};
    out.success = false;
    out.status = GldNullingStatus::Ok;
    out.restoredCode = restoreCode;

    if (!ads.ready()) {
        serviceTick(tickFn);
        out.status = GldNullingStatus::AdsNotReady;
        emitLog(logFn, "FULLSCALE_BLOCKED status=%s channel=%u", gldNullingStatusName(out.status), static_cast<unsigned>(channel));
        return out;
    }
    if (!dac.ready()) {
        serviceTick(tickFn);
        out.status = GldNullingStatus::DacNotReady;
        emitLog(logFn, "FULLSCALE_BLOCKED status=%s channel=%u", gldNullingStatusName(out.status), static_cast<unsigned>(channel));
        return out;
    }
    if (stepSize == 0) stepSize = 1;

    emitLog(logFn, "FULLSCALE_START ch=%u sensor=%s codeMin=%u codeMax=%u step=%u avgCount=%u",
            static_cast<unsigned>(channel), sensorName(channel),
            static_cast<unsigned>(board::GLD_DAC_CODE_MIN),
            static_cast<unsigned>(board::GLD_DAC_CODE_MAX),
            static_cast<unsigned>(stepSize),
            static_cast<unsigned>(AVG_COUNT));

    uint32_t code = board::GLD_DAC_CODE_MIN;
    bool anyValidSample = false;
    for (;;) {
        serviceTick(tickFn);
        if (cancelFn && cancelFn()) {
            const bool restoreOk = dac.writeDac(channel, restoreCode);
            settle(tickFn);
            out.cancelled = true;
            out.success = restoreOk;
            if (!restoreOk) out.status = GldNullingStatus::DacNotReady;
            emitLog(logFn, "FULLSCALE_CANCELLED ch=%u sensor=%s restoreCode=%u restoreOk=%u",
                    static_cast<unsigned>(channel), sensorName(channel),
                    static_cast<unsigned>(restoreCode), restoreOk ? 1u : 0u);
            return out;
        }
        const bool writeOk = dac.writeDac(channel, static_cast<uint16_t>(code));
        settle(tickFn);
        const Snapshot snap = readAverage(ads, channel, AVG_COUNT, tickFn);
        emitLog(logFn, "FULLSCALE_STEP ch=%u sensor=%s code=%u voltage=%.6f valid=%u write=%u",
                static_cast<unsigned>(channel), sensorName(channel),
                static_cast<unsigned>(code), snap.voltage,
                snap.valid ? 1u : 0u, writeOk ? 1u : 0u);
        if (writeOk && snap.valid) anyValidSample = true;

        if (code >= board::GLD_DAC_CODE_MAX) break;
        const uint32_t next = code + stepSize;
        code = next > board::GLD_DAC_CODE_MAX ? board::GLD_DAC_CODE_MAX : next;
    }

    const bool restoreOk = dac.writeDac(channel, restoreCode);
    settle(tickFn);
    out.success = anyValidSample && restoreOk;
    if (!anyValidSample) out.status = GldNullingStatus::SingleChannelFailed;
    emitLog(logFn, "FULLSCALE_DONE ch=%u sensor=%s status=%s restoreCode=%u restoreOk=%u",
            static_cast<unsigned>(channel), sensorName(channel),
            gldNullingStatusName(out.status), static_cast<unsigned>(restoreCode),
            restoreOk ? 1u : 0u);
    return out;
}

bool saveNullingProfile(const GldNullingProfile& profile) {
    Preferences prefs;
    if (!prefs.begin(NVS_NAMESPACE, false)) return false;
    const size_t written = prefs.putBytes(NVS_KEY, &profile, sizeof(profile));
    prefs.end();
    if (written != sizeof(profile)) return false;
    if (GLD1_STABILITY_GUARD) {
        // A successful write count alone does not prove the saved bytes can be
        // read back. This does not make the underlying NVS write power-fail atomic.
        GldNullingProfile readback{};
        return loadNullingProfile(readback) &&
               std::memcmp(&readback, &profile, sizeof(profile)) == 0;
    }
    return true;
}

bool loadNullingProfile(GldNullingProfile& out) {
    Preferences prefs;
    if (!prefs.begin(NVS_NAMESPACE, true)) return false;
    const size_t read = prefs.getBytes(NVS_KEY, &out, sizeof(out));
    prefs.end();
    return read == sizeof(GldNullingProfile) && isNullingProfileValid(out);
}

bool saveNullingConfig(const GldNullingConfig& config) {
    Preferences prefs;
    if (!prefs.begin(NVS_CONFIG_NAMESPACE, false)) return false;
    const size_t written = prefs.putBytes(NVS_CONFIG_KEY, &config, sizeof(config));
    prefs.end();
    return written == sizeof(config);
}

bool loadNullingConfig(GldNullingConfig& out) {
    Preferences prefs;
    if (!prefs.begin(NVS_CONFIG_NAMESPACE, true)) return false;
    const size_t read = prefs.getBytes(NVS_CONFIG_KEY, &out, sizeof(out));
    prefs.end();
    if (read != sizeof(GldNullingConfig) || !isNullingConfigValid(out)) return false;
    return true;
}

const char* gldNullingStatusName(GldNullingStatus s) {
    switch (s) {
        case GldNullingStatus::Ok:               return "Ok";
        case GldNullingStatus::AdsNotReady:      return "AdsNotReady";
        case GldNullingStatus::DacNotReady:      return "DacNotReady";
        case GldNullingStatus::AllChannelsFailed:return "AllChannelsFailed";
        case GldNullingStatus::PartialSuccess:   return "PartialSuccess";
        case GldNullingStatus::SingleChannelFailed: return "SingleChannelFailed";
    }
    return "Unknown";
}

}  // namespace pgl::gld
