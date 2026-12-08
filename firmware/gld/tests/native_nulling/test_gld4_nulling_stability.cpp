#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include "Gld4NullingStability.h"

using pgl::gld::Gld4NullingStability;
using pgl::gld::Gld4StabilityChannel;
#undef assert
#define assert(expr) do { if (!(expr)) { std::fprintf(stderr, "assertion failed at line %d: %s\n", __LINE__, #expr); std::exit(1); } } while (0)

int main() {
    Gld4NullingStability s;
    Gld4StabilityChannel ch;
    float v[8] = {};
    // A flat signal is known only after enough fresh samples and 5 seconds.
    for (uint32_t t=0; t<5000; t+=500) { s.observe(t,v,true); assert(!s.ready(t)); }
    s.observe(5000,v,true);
    assert(s.ready(5000));
    assert(s.channel(5000,0,ch) && ch.evaluated && ch.stable && ch.direction==0);
    // Lost / invalid samples clear the gate, including individual channel NaN.
    s.observe(5500,v,false); assert(!s.ready(5500));
    v[7]=std::numeric_limits<float>::quiet_NaN(); s.observe(6000,v,true); assert(!s.ready(6000));
    v[7]=0;
    s.reset();
    // Constant rising signal is not initially called stable. After 10 seconds
    // of a confirmed direction it becomes moving upward.
    for(uint32_t t=0;t<=15000;t+=500) {
        for(auto &x:v) x=static_cast<float>(t)/1000.0f;
        s.observe(t,v,true);
        if(t<15000) assert(!s.ready(t));
    }
    assert(s.channel(15000,0,ch) && ch.evaluated && !ch.stable && ch.direction==1 && ch.directionDurationMs==10000);
    // A direction reversal after a long rise does not immediately imply
    // stability; the next quick +/- reversal does.
    for(uint32_t t=15500;t<=20500;t+=500) { for(auto &x:v) x=15.0f-static_cast<float>(t-15000)/500.0f; s.observe(t,v,true); }
    assert(s.channel(20500,0,ch) && ch.direction==-1 && !ch.stable && !ch.evaluated);
    for(uint32_t t=21000;t<=25500;t+=500) { for(auto &x:v) x=4.0f+static_cast<float>(t-20500)/100.0f; s.observe(t,v,true); }
    assert(s.channel(25500,0,ch) && ch.direction==1 && ch.stable && ch.evaluated);
    assert(s.ready(25500)); // large amplitude is intentionally not a threshold
    // One channel continuing upwards must block the all-eight gate.
    for(uint32_t t=26000;t<=35500;t+=500) {
        for (unsigned i=0;i<7;++i) v[i]=(t/1000)%2 ? 30.0f : -30.0f;
        v[7]=100.0f+static_cast<float>(t-26000)/1000.0f;
        s.observe(t,v,true);
    }
    assert(s.channel(35500,7,ch) && !ch.stable);
    assert(!s.ready(35500));
    // Stale data and a long gap never retain a stable/ready state.
    assert(!s.ready(38501) && s.count(38501)==0);
    s.observe(39000,v,true); assert(!s.ready(39000) && s.count(39000)==1);
    s.reset();
    for(auto &x:v) x=0.0f;
    for(uint32_t t=0;t<=5000;t+=500) s.observe(t,v,true);
    assert(s.ready(5000)); s.reset(); assert(!s.ready(5000));
    // Matching endpoints must not hide an oscillation inside the 5 s window.
    for (uint32_t t=0;t<=5000;t+=500) {
        for(auto &x:v) x=(t==0 || t==5000) ? 0.0f : 1.0f;
        s.observe(t,v,true);
    }
    assert(!s.ready(5000));
    // Unsigned time differences remain valid across the millis() wrap.
    s.reset(); for(auto &x:v) x=0.0f;
    const uint32_t start=UINT32_MAX-2499u;
    for(uint32_t i=0;i<=10;++i) s.observe(start+i*500u,v,true);
    assert(s.ready(start+5000u));
    return 0;
}
