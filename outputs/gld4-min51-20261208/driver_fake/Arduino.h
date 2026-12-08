#pragma once
#include <cstdint>
#include <cmath>
constexpr int LOW=0, HIGH=1, OUTPUT=1, INPUT=0;
extern uint32_t fakeMs;
extern bool fakeDrdyTimeout;
inline uint32_t millis(){return fakeMs;}
inline void delay(uint32_t ms){fakeMs+=ms;}
inline void delayMicroseconds(uint32_t){}
inline int digitalRead(int){return fakeDrdyTimeout ? HIGH : LOW;}
inline void digitalWrite(int,int){}
inline void pinMode(int,int){}
