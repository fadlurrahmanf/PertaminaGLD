"""Compile the exact GLD4 diagnostic function with simulated I/O and test exits.

This is a temporary-host fixture, not evidence of physical sensor behavior.
"""
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'firmware/.pio/gld4-eight-compare-src-20261208/GldUnifiedMain.cpp'
EXPECTED = 'f63237a1e8e3dd65f78e9efee2b5420fec9d683fc84c995ce64c3b98d074847d'

PRELUDE = r'''
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
static uint64_t clockUs=0;
uint32_t micros(){return static_cast<uint32_t>(clockUs);}
void delay(int ms){clockUs+=static_cast<uint64_t>(ms)*1000;}
void maintainWdtKeepalive(){}
namespace pgl { namespace gld {
 enum class GldMode { INFERENCE };
 struct GldNullingProfile {uint8_t profileId=2; uint16_t codes[8]={};};
 namespace board { constexpr uint8_t SENSOR_COUNT=8, PCF8574_ALL_LOAD_SWITCHES_ON=255; constexpr uint16_t GLD_DAC_CODE_MAX=4095; }
 bool loadNullingProfile(GldNullingProfile& p){p.profileId=2;return true;}
 bool isNullingProfileValid(const GldNullingProfile& p){return p.profileId==2;}
} }
struct {char deviceId[8]="1001";} runtimeConfig;
pgl::gld::GldMode currentMode=pgl::gld::GldMode::INFERENCE;
bool batteryPowerMode=false, adsReady=true,dacReady=true,pcfReady=true,debugEnabled=true;
struct FakePcf { uint8_t outputs(){return 255;} bool readOutputs(uint8_t& out){out=255;return true;} } pcf8574;
static int failureMode=0, cancelled=0, writeCalls=0;
struct FakeDac {
 uint16_t v[8]={100,100,100,100,100,100,100,100};
 void setAutomaticSensorPowerControl(bool){}
 bool readDac(uint8_t ch,uint16_t& value){value=v[ch];return true;}
 bool writeDac(uint8_t ch,uint16_t value){++writeCalls;
  if(failureMode==2 && ch==0 && value==104) return false;
  if(failureMode==3 && ch==0 && value==100 && v[ch]==104) return false;
  v[ch]=value;return true;}
} dac;
struct Read {int32_t raw=1;float voltage=.1f;uint8_t gain=16,status=0,saturated=0;};
struct FakeAds {Read readChannel(uint8_t){clockUs+=500000;return {};}} ads;
void recordRuntimeDacVerification(uint8_t,uint16_t,uint16_t,bool,const char*,bool){}
static std::vector<std::string> lines;
void logPrintf(const char* format,...){char b[512];va_list a;va_start(a,format);vsnprintf(b,sizeof(b),format,a);va_end(a);lines.emplace_back(b);}
void emitCommandAck(const char*,const char* status,const char*,bool){lines.emplace_back(std::string("ACK:")+status);}
static bool gld4CompareActive=false,gld4CompareCancel=false;
void checkSerial(){if(failureMode==1 && gld4CompareActive && dac.v[0]==104 && ++cancelled>=2)gld4CompareCancel=true;}
'''

POSTLUDE = r'''
bool contains(const char* x){for(const auto& s:lines)if(s.find(x)!=std::string::npos)return true;return false;}
void reset(int mode){clockUs=0;failureMode=mode;cancelled=0;writeCalls=0;dacReady=true;gld4CompareActive=false;gld4CompareCancel=false;lines.clear();for(auto& x:dac.v)x=100;}
int main(){
 reset(0);runGld4EightCompare();assert(contains("attempted=8 restoreOk=1 profileUnchanged=1 powerUnchanged=1 verifiedMask=255 complete=1"));for(auto x:dac.v)assert(x==100);assert(!gld4CompareActive);
 reset(1);runGld4EightCompare();assert(contains("GLD_COMPARE_CANCELLED"));assert(contains("restoreOk=1 profileUnchanged=1 powerUnchanged=1 verifiedMask=255 complete=0"));for(auto x:dac.v)assert(x==100);assert(!gld4CompareActive);
 reset(2);runGld4EightCompare();assert(contains("restoreOk=1 profileUnchanged=1 powerUnchanged=1 verifiedMask=255 complete=0"));for(auto x:dac.v)assert(x==100);assert(!gld4CompareActive);
 reset(3);runGld4EightCompare();assert(contains("restoreOk=0"));assert(contains("complete=0"));assert(!dacReady);assert(!gld4CompareActive);
 puts("PASS: success, cancel during active step, failed stimulus and failed restore");
}
'''

def main():
    raw = SRC.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EXPECTED:
        raise RuntimeError('Source hash differs; review before test')
    source = raw.decode('utf-8')
    start = source.index('void runGld4EightCompare() {')
    opening = source.index('{', start)
    depth = 1
    pos = opening + 1
    while depth:
        depth += (source[pos] == '{') - (source[pos] == '}')
        pos += 1
    function = source[start:pos]
    # Confirm production checkSerial handles cancellation before inProgress gate.
    check = source[source.index('void checkSerial() {'):]
    assert check.index('if (gld4CompareActive)') < check.index('if (inProgress)')
    assert 'CANCEL_GLD4_EIGHT_COMPARE' in check and 'gld4CompareCancel=true' in check
    compiler = os.environ.get('MINGW_CXX') or shutil.which('g++') or str(Path.home()/'.platformio/packages/toolchain-gccmingw32/bin/g++.exe')
    env = dict(os.environ)
    env['PATH'] = str(Path(compiler).parent) + os.pathsep + env.get('PATH', '')
    with tempfile.TemporaryDirectory() as d:
        src=Path(d)/'test.cpp'; exe=Path(d)/'test.exe'
        src.write_text(PRELUDE+function+POSTLUDE,encoding='utf-8')
        compile_run = subprocess.run([compiler,'-std=c++1z','-O0','-static',str(src),'-o',str(exe)],capture_output=True,text=True,env=env)
        if compile_run.returncode:
            raise RuntimeError(f'host compile failed: {compile_run.stdout}\n{compile_run.stderr}')
        subprocess.run([str(exe)],check=True,env=env)
    if hashlib.sha256(SRC.read_bytes()).hexdigest() != EXPECTED:
        raise RuntimeError('Source changed during test')

if __name__ == '__main__':
    main()
