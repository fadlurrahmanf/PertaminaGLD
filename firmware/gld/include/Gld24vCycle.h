#pragma once

#include <cstdint>

namespace pgl { namespace gld {

// Scheduler only: hardware actions must be acknowledged by the caller.
// No timing here constitutes sensor or gas-detection qualification.
class Gld24vCycle {
public:
    enum class State : uint8_t { Idle, PowerOn, Warmup, FanOn, Sampling, PowerOff, Infer, Transmit, Fault };
    Gld24vCycle(uint32_t periodMs, uint32_t warmupMs, uint8_t batches, bool warmupOnce = false)
        : periodMs_(periodMs), warmupMs_(warmupMs), batchesRequired_(batches), warmupOnce_(warmupOnce) {}

    State state() const { return state_; }
    uint8_t batches() const { return batches_; }
    bool waitingForNextCycle() const { return state_ == State::Idle && scheduled_; }
    uint32_t remainingMs(uint32_t now) const {
        if (state_ == State::Warmup) {
            const uint32_t elapsed = now - warmupStart_;
            return elapsed >= warmupMs_ ? 0 : warmupMs_ - elapsed;
        }
        if (waitingForNextCycle()) {
            const uint32_t elapsed = now - cycleStart_;
            return elapsed >= periodMs_ ? 0 : periodMs_ - elapsed;
        }
        return 0;
    }

    void start(uint32_t now) {
        cycleStart_ = now;
        batches_ = 0;
        state_ = State::PowerOn;
    }
    // Operator skip: end the warm-up wait now and continue with the fan/sampling.
    bool skipWarmup() {
        if (state_ != State::Warmup) return false;
        warmedUp_ = true;
        state_ = State::FanOn;
        return true;
    }
    void reset(bool keepWarm = false) { state_ = State::Idle; batches_ = 0; scheduled_ = false; if (!keepWarm) warmedUp_ = false; }
    void tick(uint32_t now) {
        if (state_ == State::Idle && scheduled_ && now - cycleStart_ >= periodMs_) start(now);
        else if (state_ == State::Warmup && now - warmupStart_ >= warmupMs_) { warmedUp_ = true; state_ = State::FanOn; }
    }
    void acknowledge(bool ok, uint32_t now) {
        if (!ok) { state_ = State::Fault; return; }
        switch (state_) {
        case State::PowerOn: warmupStart_ = now; state_ = warmupOnce_ && warmedUp_ ? State::FanOn : State::Warmup; break;
        case State::FanOn: state_ = State::Sampling; break;
        case State::PowerOff: state_ = State::Infer; break;
        case State::Infer: state_ = State::Transmit; break;
        case State::Transmit: scheduled_ = true; state_ = State::Idle; break;
        default: state_ = State::Fault; break;
        }
    }
    void sample(bool complete) {
        if (state_ != State::Sampling) { state_ = State::Fault; return; }
        if (!complete) { state_ = State::Fault; return; }
        if (++batches_ >= batchesRequired_) state_ = State::PowerOff;
    }

private:
    uint32_t periodMs_;
    uint32_t warmupMs_;
    uint32_t cycleStart_ = 0;
    uint32_t warmupStart_ = 0;
    uint8_t batchesRequired_;
    uint8_t batches_ = 0;
    bool scheduled_ = false;
    bool warmupOnce_ = false;
    bool warmedUp_ = false;
    State state_ = State::Idle;
};

}}  // namespace pgl::gld
