#include <cassert>
#include <cstdint>
#include "Gld24vCycle.h"

using pgl::gld::Gld24vCycle;
using State = Gld24vCycle::State;

int main() {
    Gld24vCycle cycle(180000, 30000, 10);
    cycle.start(100);
    assert(cycle.state() == State::PowerOn);
    cycle.acknowledge(true, 200);
    assert(cycle.remainingMs(200) == 30000);
    assert(cycle.remainingMs(30201) == 0);
    cycle.tick(30199);
    assert(cycle.state() == State::Warmup);
    assert(cycle.remainingMs(30199) == 1);
    cycle.tick(30200);
    assert(cycle.state() == State::FanOn);
    cycle.acknowledge(true, 30200);
    for (int i = 0; i < 9; ++i) cycle.sample(true);
    assert(cycle.state() == State::Sampling);
    cycle.sample(true);
    assert(cycle.state() == State::PowerOff);
    cycle.acknowledge(true, 35000);
    assert(cycle.state() == State::Infer);
    cycle.acknowledge(true, 35001);
    assert(cycle.state() == State::Transmit);
    cycle.acknowledge(true, 36000);
    assert(cycle.waitingForNextCycle() && cycle.remainingMs(36000) == 144100);
    cycle.tick(180099);
    assert(cycle.state() == State::Idle);
    cycle.tick(180100);
    assert(cycle.state() == State::PowerOn);
    cycle.acknowledge(false, 180101);
    assert(cycle.state() == State::Fault);
    cycle.reset();
    assert(!cycle.waitingForNextCycle() && cycle.remainingMs(500000) == 0);
    cycle.tick(500000);
    assert(cycle.state() == State::Idle);

    Gld24vCycle wrap(1000, 20, 1);
    wrap.start(UINT32_MAX - 50);
    wrap.acknowledge(true, UINT32_MAX - 50);
    assert(wrap.remainingMs(UINT32_MAX - 40) == 10);
    wrap.tick(0);
    assert(wrap.state() == State::FanOn);
    wrap.acknowledge(true, 0);
    wrap.sample(false);
    assert(wrap.state() == State::Fault);

    Gld24vCycle continuous(180000, 120000, 1, true);
    continuous.start(0);
    continuous.acknowledge(true, 10);
    continuous.tick(120009);
    assert(continuous.state() == State::Warmup);
    continuous.tick(120010);
    continuous.acknowledge(true, 120010);
    continuous.sample(true);
    continuous.acknowledge(true, 120011);
    continuous.acknowledge(true, 120012);
    continuous.acknowledge(true, 120013);
    continuous.tick(179999);
    assert(continuous.state() == State::Idle);
    continuous.tick(180000);
    continuous.acknowledge(true, 180001);
    assert(continuous.state() == State::FanOn);
    continuous.reset();
    continuous.start(200000);
    continuous.acknowledge(true, 200000);
    assert(continuous.state() == State::Warmup);
}
