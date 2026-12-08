#pragma once

#include <cmath>
#include <cstdint>

// GLD4 pre-nulling observations. This is a readiness indication only; it is
// not an air-quality classification or a guarantee of sensor accuracy.
namespace pgl { namespace gld {
struct Gld4StabilityChannel {
    bool stable = false;
    bool evaluated = false;
    int8_t direction = 0;
    uint32_t directionDurationMs = 0;
    float spanV = 0.0f;
    float trendVPerMin = 0.0f;
};

class Gld4NullingStability {
public:
    static constexpr uint32_t kWindowMs = 60000;
    static constexpr uint32_t kMaxGapMs = 3000;
    static constexpr uint32_t kDirectionWindowMs = 5000;
    static constexpr uint32_t kDirectionHoldMs = 10000;
    static constexpr uint8_t kMinimumSamples = 5;
    static constexpr uint8_t kChannels = 8;
    static constexpr uint16_t kCapacity = 128;

    void reset() {
        head_ = 0; count_ = 0;
        for (auto& state : direction_) state = {};
    }

    void observe(uint32_t now, const float values[kChannels], bool valid) {
        if (!valid) { reset(); return; }
        for (uint8_t ch = 0; ch < kChannels; ++ch) {
            if (!std::isfinite(values[ch])) { reset(); return; }
        }
        if (count_ && (now - last().ts > kMaxGapMs || now == last().ts)) reset();
        while (count_ && now - samples_[head_].ts > kWindowMs) pop();
        // Use the newest valid observation at least five seconds old, as the
        // original Running direction indicator does. An initial direction is
        // not evidence of a reversal and must not admit nulling by itself.
        const Sample* reference = nullptr;
        for (uint16_t i = count_; i > 0; --i) {
            const Sample& prior = samples_[(head_ + i - 1u) % kCapacity];
            if (now - prior.ts >= kDirectionWindowMs) { reference = &prior; break; }
        }
        if (reference) {
            for (uint8_t ch = 0; ch < kChannels; ++ch) {
                const int8_t next = values[ch] > reference->values[ch] ? 1 :
                                    values[ch] < reference->values[ch] ? -1 : 0;
                Direction& d = direction_[ch];
                if (next == 0) {
                    // Equal endpoints do not prove a flat signal: intermediate
                    // samples can oscillate and return to the same value.
                    bool flat = true;
                    for (uint16_t i = 0; i < count_; ++i) {
                        const Sample& prior = samples_[(head_ + i) % kCapacity];
                        if (now - prior.ts <= now - reference->ts && prior.values[ch] != values[ch]) {
                            flat = false; break;
                        }
                    }
                    if (!flat) { d = {}; continue; }
                }
                if (!d.observed) {
                    d.observed = true; d.value = next; d.since = now; d.fastReversal = false;
                } else if (d.value != next) {
                    const bool opposite = d.value != 0 && next != 0;
                    d.fastReversal = opposite && now - d.since < kDirectionHoldMs;
                    d.value = next; d.since = now;
                }
            }
        }
        if (count_ == kCapacity) pop();
        Sample& sample = samples_[(head_ + count_) % kCapacity];
        sample.ts = now;
        for (uint8_t ch = 0; ch < kChannels; ++ch) sample.values[ch] = values[ch];
        ++count_;
    }

    bool fresh(uint32_t now) const { return count_ && now - last().ts <= kMaxGapMs; }
    int32_t ageMs(uint32_t now) const { return count_ ? static_cast<int32_t>(now - last().ts) : -1; }
    uint16_t count(uint32_t now) const { return fresh(now) ? count_ : 0; }
    bool channel(uint32_t now, uint8_t ch, Gld4StabilityChannel& out) const {
        out = {};
        if (ch >= kChannels || !fresh(now) || count_ < kMinimumSamples || !direction_[ch].observed) return false;
        const Sample& first = samples_[head_];
        const Sample& end = last();
        const uint32_t elapsed = end.ts - first.ts;
        if (!elapsed) return false;
        float minV = first.values[ch], maxV = minV;
        for (uint16_t i = 1; i < count_; ++i) {
            const float v = samples_[(head_ + i) % kCapacity].values[ch];
            if (v < minV) minV = v;
            if (v > maxV) maxV = v;
        }
        out.spanV = maxV - minV;
        out.trendVPerMin = (end.values[ch] - first.values[ch]) * 60000.0f / elapsed;
        const Direction& d = direction_[ch];
        out.direction = d.value;
        out.directionDurationMs = end.ts - d.since;
        out.stable = d.value == 0 || (d.fastReversal && out.directionDurationMs < kDirectionHoldMs);
        out.evaluated = out.stable || out.directionDurationMs >= kDirectionHoldMs;
        return true;
    }
    bool ready(uint32_t now) const {
        for (uint8_t ch = 0; ch < kChannels; ++ch) {
            Gld4StabilityChannel state;
            if (!channel(now, ch, state) || !state.stable) return false;
        }
        return true;
    }
private:
    struct Sample { uint32_t ts; float values[kChannels]; };
    struct Direction { bool observed = false; int8_t value = 0; uint32_t since = 0; bool fastReversal = false; };
    Sample samples_[kCapacity]{};
    Direction direction_[kChannels]{};
    uint16_t head_ = 0, count_ = 0;
    void pop() { head_ = (head_ + 1u) % kCapacity; --count_; }
    const Sample& last() const { return samples_[(head_ + count_ - 1u) % kCapacity]; }
};
}}
