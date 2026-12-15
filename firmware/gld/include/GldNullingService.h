#pragma once

#include <cstdint>

#include "GldAds1256Reader.h"
#include "GldDacMux.h"
#include "GldNullingProfile.h"

namespace pgl::gld {

enum class GldNullingStatus : uint8_t {
    Ok = 0,
    AdsNotReady,
    DacNotReady,
    AllChannelsFailed,
    PartialSuccess,  // some channels failed; unified runtime must retry, not save as complete profile
    SingleChannelFailed,  // runNullingServiceSingleChannel() only: that one channel did not confirm
};

struct GldNullingServiceResult {
    GldNullingProfile profile;
    GldNullingStatus  status;
    uint8_t           successCount;  // out of attemptedCount
    uint8_t           attemptedCount;
};

struct GldNullingSingleResult {
    uint16_t          dacCode;
    float              baselineV;
    float              afterV;
    bool               success;
    GldNullingStatus   status;
};

struct GldFullScaleSweepResult {
    bool             success;
    bool             cancelled;
    GldNullingStatus status;
    uint16_t         restoredCode;
};

// Optional per-channel hooks for the GLD4 sequential nulling mode (one sensor
// rail powered at a time). All hooks are optional; a null struct keeps the
// original all-sensors-warm behaviour.
//   prepare(ch)       power only this sensor, wait until stable, verify MCP; false = channel not ready
//   commit(ch, code)  persist + read back the nulled DAC code while this rail is ON; false = not committed
//   finish(ch)        power this sensor off again (always called after prepare)
struct GldNullingChannelHooks {
    bool (*prepare)(uint8_t channel) = nullptr;
    bool (*commit)(uint8_t channel, uint16_t dacCode) = nullptr;
    void (*finish)(uint8_t channel) = nullptr;
};

using GldNullingLogFn = void (*)(const char* line);
using GldNullingTickFn = void (*)();
using GldFullScaleSweepCancelFn = bool (*)();

// Run the nulling algorithm on all 8 sensor channels.
// ads and dac must be initialized (begin() called) before calling.
// The profile dacCodes are applied to the DAC hardware after each channel.
// config.thresholdV is the requested maximum absolute bridge residual. The
// service scans coarse/mid/fine DAC candidates and selects the smallest stable
// absolute voltage; the hardware stability floor is enforced as well.
GldNullingServiceResult runNullingService(GldAds1256Reader& ads,
                                          GldDacMux& dac,
                                          GldNullingLogFn logFn = nullptr,
                                          GldNullingTickFn tickFn = nullptr,
                                          const GldNullingConfig& config = GldNullingConfig{},
                                          uint8_t channelMask = 0xFFu,
                                          const GldNullingChannelHooks* hooks = nullptr);

// Runs the same nulling algorithm as runNullingService(), but for exactly one
// sensor channel (0..7) instead of all 8 - used by the QC tab to test a
// single MQ sensor without pausing telemetry/LoRa for the whole board. The
// caller is responsible for merging the result into the persisted profile
// (see GldUnifiedMain.cpp's onRunNullingSingleJson) since a single-channel
// run should not overwrite the other 7 channels' saved state.
GldNullingSingleResult runNullingServiceSingleChannel(GldAds1256Reader& ads,
                                                      GldDacMux& dac,
                                                      uint8_t channel,
                                                      GldNullingLogFn logFn = nullptr,
                                                      GldNullingTickFn tickFn = nullptr,
                                                      const GldNullingConfig& config = GldNullingConfig{});

// Steps the DAC across its full range (GLD_DAC_CODE_MIN..GLD_DAC_CODE_MAX) for
// one sensor channel, in increments of stepSize, logging a FULLSCALE_STEP
// line with the resulting voltage at each code so the operator UI can plot a
// live voltage-vs-DAC-code characterization curve. Purely diagnostic - does
// not touch the persisted nulling profile. The DAC is restored to
// restoreCode (normally the channel's currently-nulled code) once the sweep
// finishes, including failure or a cancellation checked between sweep points.
GldFullScaleSweepResult runFullScaleSweep(GldAds1256Reader& ads,
                                          GldDacMux& dac,
                                          uint8_t channel,
                                          uint16_t restoreCode,
                                          uint16_t stepSize = 1,
                                          GldNullingLogFn logFn = nullptr,
                                          GldNullingTickFn tickFn = nullptr,
                                          GldFullScaleSweepCancelFn cancelFn = nullptr);

// NVS persistence via ESP32 Preferences.
bool saveNullingProfile(const GldNullingProfile& profile);
bool loadNullingProfile(GldNullingProfile& out);

// NVS persistence for tunable nulling thresholds (separate namespace from the profile).
bool saveNullingConfig(const GldNullingConfig& config);
bool loadNullingConfig(GldNullingConfig& out);

const char* gldNullingStatusName(GldNullingStatus s);

}  // namespace pgl::gld
