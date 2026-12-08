#pragma once
#include "Gld24vCycle.h"

namespace pgl { namespace gld {

// Reuse Running's scheduler for the fan only. Study acquisition neither
// depends on model binding nor claims to perform inference or transmission.
class Gld4ThermalStudyFan {
public:
    Gld4ThermalStudyFan() : cycle_(180000, 120000, 10, true) {}
    void start(uint32_t now) {
        cycle_.reset();
        cycle_.start(now);
        lastSample_ = now;
        fan_ = false;
    }
    bool tick(uint32_t now) {
        cycle_.tick(now);
        switch (cycle_.state()) {
        case Gld24vCycle::State::PowerOn: cycle_.acknowledge(true, now); break;
        case Gld24vCycle::State::FanOn:
            fan_ = true;
            lastSample_ = now - 500;
            cycle_.acknowledge(true, now);
            break;
        case Gld24vCycle::State::Sampling:
            if (now - lastSample_ >= 500) { lastSample_ = now; cycle_.sample(true); }
            break;
        case Gld24vCycle::State::PowerOff:
            fan_ = false;
            cycle_.acknowledge(true, now);
            break;
        case Gld24vCycle::State::Infer:
        case Gld24vCycle::State::Transmit:
            cycle_.acknowledge(true, now);
            break;
        case Gld24vCycle::State::Fault: fan_ = false; break;
        default: break;
        }
        return fan_;
    }
private:
    Gld24vCycle cycle_;
    uint32_t lastSample_ = 0;
    bool fan_ = false;
};

}} // namespace pgl::gld
