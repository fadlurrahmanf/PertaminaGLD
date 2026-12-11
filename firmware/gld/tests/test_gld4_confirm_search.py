"""Exercise the real legacy confirm function with GLD4 and GLD1 host doubles.

The fixed synthetic knee emulates a shifted rising edge. This is not a physical
ADC accuracy test. No device, profile, or package is touched.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'src' / 'GldNullingService.cpp'


def extract(text, signature):
    start = text.index(signature)
    brace = text.index('{', start)
    depth, pos = 1, brace + 1
    while depth:
        depth += (text[pos] == '{') - (text[pos] == '}')
        pos += 1
    return text[start:pos]


HARNESS = r'''
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <initializer_list>
#include <cstdio>
using std::min; using std::max;
#define PGL_GLD4_GLD1_NULLING_TRIAL TRIAL_VALUE
#define PGL_GLD_BOARD_PROFILE_GLD_ATEX TRIAL_VALUE
namespace board { constexpr int GLD_DAC_CODE_MIN=0, GLD_DAC_CODE_MAX=4095; }
enum class GldAds1256Status { Ok, NotReady };
struct Reading { GldAds1256Status status; float voltage; uint8_t gain; bool saturated; };
using GldAds1256Reading = Reading;
struct Snapshot { float voltage; bool valid; float spread; bool stable; int status; };
struct GldNullingConfig { float minFinalV=0; };
using GldNullingLogFn = void(*)(const char*); using GldNullingTickFn = void(*)();
static int knee=670, current=0, faultCode=-1, failCode=-1, wrongGainCode=-1;
static unsigned reads=0; static uint8_t lastChannel=0;
struct GldDacMux { bool writeDac(uint8_t ch, uint16_t code) { lastChannel=ch; if(code==failCode)return false; current=code; return true; } };
struct GldAds1256Reader {
 Reading readChannelFixedGain64(uint8_t ch) { assert(ch==lastChannel); ++reads; return {current==faultCode ? GldAds1256Status::NotReady : GldAds1256Status::Ok, current >= knee ? 0.002f : 0.0001f, static_cast<uint8_t>(current==wrongGainCode ? 32 : 64), false}; }
 Reading readChannel(uint8_t ch) { return readChannelFixedGain64(ch); }
};
static constexpr uint8_t GLD1_LEGACY_CONFIRM_COUNT=10, GLD1_LEGACY_CONFIRM_POSITIVE_SIDE=5, GLD1_LEGACY_CONFIRM_NEGATIVE_SIDE=10;
static void serviceTick(GldNullingTickFn){} static void settle(GldNullingTickFn){} static void pauseForMonitor(GldNullingTickFn,unsigned){}
static const char* sensorName(uint8_t){return "test";}
template<class... T> static void emitLog(GldNullingLogFn,const char*,T...){}
// REAL_FUNCTIONS
int main(){
 GldAds1256Reader ads; GldDacMux dac; GldNullingConfig cfg; uint16_t code=9999;float voltage=0;
#if PGL_GLD4_GLD1_NULLING_TRIAL
 // Both affected channels: initial window 615..625 is baseline, knee at 670.
 for(uint8_t ch: {uint8_t(3), uint8_t(7)}) { knee=670; failCode=faultCode=wrongGainCode=-1; reads=0;
  assert(gld1LegacyConfirm(ads,dac,ch,0.0001f,0.001f,620,code,voltage,nullptr,nullptr,cfg));
  assert(code==670 && voltage>=0.001f && lastChannel==ch && reads>0);
 }
 // Other GLD4 channels must retain their original confirm window.
 knee=670; assert(!gld1LegacyConfirm(ads,dac,0,0.0001f,0.001f,620,code,voltage,nullptr,nullptr,cfg));
 // At exactly 60 extra steps the crossing is still eligible.
 knee=685; assert(gld1LegacyConfirm(ads,dac,3,0.0001f,0.001f,620,code,voltage,nullptr,nullptr,cfg) && code==685);
 // More than 60 extra codes from the end must not return a false success.
 knee=690; assert(!gld1LegacyConfirm(ads,dac,3,0.0001f,0.001f,620,code,voltage,nullptr,nullptr,cfg));
 // Both communication and invalid ADC in the extended scan stay failures.
 knee=670;failCode=640;assert(!gld1LegacyConfirm(ads,dac,3,0.0001f,0.001f,620,code,voltage,nullptr,nullptr,cfg));failCode=-1;
 faultCode=640;assert(!gld1LegacyConfirm(ads,dac,7,0.0001f,0.001f,620,code,voltage,nullptr,nullptr,cfg));faultCode=-1;
 wrongGainCode=640;assert(!gld1LegacyConfirm(ads,dac,3,0.0001f,0.001f,620,code,voltage,nullptr,nullptr,cfg));
#else
 // GLD1 must not gain the GLD4-specific extended search.
 knee=670; assert(!gld1LegacyConfirm(ads,dac,3,0.0001f,0.001f,620,code,voltage,nullptr,nullptr,cfg));
#endif
 std::puts("PASS");
}
'''


class ConfirmSearchTest(unittest.TestCase):
    def test_actual_confirm_logic_gld4_and_gld1(self):
        compiler = os.environ.get('MINGW_CXX') or shutil.which('g++') or str(Path.home() / '.platformio/packages/toolchain-gccmingw32/bin/g++.exe')
        env = dict(os.environ)
        env['PATH'] = str(Path(compiler).parent) + os.pathsep + env['PATH']
        src = SOURCE.read_text(encoding='utf-8')
        functions = '\n\n'.join(extract(src, sig) for sig in (
            'Snapshot readGld1LegacyExactAverage(', 'bool writeGld1LegacyCode(', 'bool gld1LegacyConfirm('))
        with tempfile.TemporaryDirectory(prefix='gld4-confirm-search-') as temp:
            for trial in (0, 1):
                cpp = Path(temp) / f'test{trial}.cpp'
                exe = Path(temp) / f'test{trial}.exe'
                cpp.write_text(HARNESS.replace('TRIAL_VALUE', str(trial)).replace('// REAL_FUNCTIONS', functions), encoding='utf-8')
                subprocess.run([compiler, '-std=c++1z', '-static', '-Wall', '-Wextra', '-I', temp, str(cpp), '-o', str(exe)], check=True, env=env, timeout=60)
                subprocess.run([str(exe)], check=True, env=env, timeout=30)


if __name__ == '__main__':
    unittest.main()



