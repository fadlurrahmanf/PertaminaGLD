"""Compile the real DAC driver with simulated I2C; never touches hardware."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "outputs/gld4-i2c-investigation-20261208/candidate/GldDacMux.cpp"
HDR = ROOT / "firmware/gld/include/GldDacMux.h"

ARDUINO = r'''#pragma once
#include <cstdint>
uint32_t millis(); void delay(uint32_t); int digitalRead(int);
struct SerialMock { int print(const char*); }; extern SerialMock Serial, Serial0;
'''
WIRE = r'''#pragma once
#include <cstdint>
#include <cstddef>
struct TwoWire { bool begin(int,int); void end(); void setTimeOut(uint16_t);
  void beginTransmission(uint8_t); void write(uint8_t); uint8_t endTransmission();
  size_t requestFrom(uint8_t,uint8_t); int available(); int read(); };
extern TwoWire Wire;
'''
BOARD = r'''#pragma once
#include <cstdint>
namespace pgl { namespace gld { namespace board { constexpr uint8_t SENSOR_COUNT=8, MCP4725_ADDR=0x60,
  TCA9548A_ADDR=0x71, PIN_I2C_SDA=8, PIN_I2C_SCL=9;
constexpr uint16_t GLD_DAC_CODE_MAX=4095;
constexpr bool HAS_PCF8574=true;
constexpr uint8_t PCF8574_ALL_LOAD_SWITCHES_OFF=0, SENSOR_TO_MUX_CH[8]={7,6,5,4,3,2,1,0},
  SENSOR_TO_POWER_EN[8]={0,6,7,3,4,5,2,1}; } } }
'''
PCF = r'''#pragma once
#include <cstdint>
namespace pgl { namespace gld { class GldPcf8574 { public: uint8_t outputs() const { return 255; }
 bool writeOutputs(uint8_t) { ++writes; return true; } static int writes; }; } }
'''
TCA = r'''#pragma once
#include <cstdint>
#include "Wire.h"
class TCA9548 { public: TCA9548(uint8_t,TwoWire*) {} void setForced(bool) {}
 bool begin() {return true;} bool selectChannel(uint8_t); int getError(); };
'''
MAIN = r'''
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <string>
#include "Arduino.h"
#include "Wire.h"
#include "TCA9548.h"
#include "GldPcf8574.h"
#include "GldDacMux.cpp"
static std::string logs;
static int muxFailures=0, mcpFailures=0, recoveryRc=0, transmissions=0;
static uint8_t address=0; static uint32_t clockMs=100;
TwoWire Wire; SerialMock Serial, Serial0; int pgl::gld::GldPcf8574::writes=0;
uint32_t millis(){return clockMs;} void delay(uint32_t t){clockMs+=t;}
int digitalRead(int p){return p==8 ? 0 : 1;}
int SerialMock::print(const char* value){logs+=value; return 0;}
bool TwoWire::begin(int,int){return true;} void TwoWire::end(){} void TwoWire::setTimeOut(uint16_t){}
void TwoWire::beginTransmission(uint8_t a){address=a;} void TwoWire::write(uint8_t){}
uint8_t TwoWire::endTransmission(){++transmissions; if(address==0x71)return recoveryRc; if(address==0x60 && mcpFailures>0){--mcpFailures;return 3;} return 0;}
size_t TwoWire::requestFrom(uint8_t,uint8_t){return 0;} int TwoWire::available(){return 0;} int TwoWire::read(){return -1;}
bool TCA9548::selectChannel(uint8_t){if(muxFailures>0){--muxFailures;return false;}return true;}
int TCA9548::getError(){return 2;}
int main(){using namespace pgl::gld; GldPcf8574 p; GldDacMux d; d.setAutomaticSensorPowerControl(false);
 assert(d.begin(Wire,&p)); muxFailures=3; recoveryRc=4; assert(!d.writeDac(0,576));
 assert(logs.find("stage=tca_select ch=0 mux=7 code=576 attempt=1 wireError=2 sda=0 scl=1")!=std::string::npos);
 assert(logs.find("stage=recovery_deselect ch=0 mux=7 code=576 attempt=2 wireError=4")!=std::string::npos);
 assert(logs.find("stage=mcp_write")==std::string::npos); assert(d.lastValue(0)==0); assert(p.writes==0);
 logs.clear(); recoveryRc=0; mcpFailures=3; assert(!d.writeDac(1,1234));
 assert(logs.find("stage=mcp_write ch=1 mux=6 code=1234 attempt=1 wireError=3 sda=0 scl=1")!=std::string::npos);
 assert(d.lastValue(1)==0); assert(p.writes==0); logs.clear(); assert(d.writeDac(1,1234));
 assert(d.lastValue(1)==1234); assert(logs.empty()); assert(p.writes==0);
 // The physical failure may repeat for all channels; serial diagnostics are
 // capped per boot while the actual operation still fails closed every time.
 for(int i=0;i<40;++i){muxFailures=3; assert(!d.writeDac(0,576));}
 size_t pos=0, emitted=0; while((pos=logs.find("GLD4_DAC_I2C_DIAG ",pos))!=std::string::npos){++emitted;++pos;}
 assert(emitted>0 && emitted<=64 && transmissions>0); // each diagnostic is sent to Serial and Serial0
 assert(p.writes==0);
 assert(logs.find("GLD4_DAC_I2C_PROBE")!=std::string::npos);
}
'''

class Gld4DacDiagnosticsTest(unittest.TestCase):
    def test_actual_driver_reports_first_failure_and_preserves_fail_safe(self):
        compiler = shutil.which("g++") or str(Path.home()/".platformio/packages/toolchain-gccmingw32/bin/g++.exe")
        env = dict(os.environ)
        env["PATH"] = str(Path(compiler).parent) + os.pathsep + env.get("PATH", "")
        with tempfile.TemporaryDirectory(prefix="gld4-i2c-diag-") as tmp:
            d = Path(tmp)
            for name, content in {"Arduino.h":ARDUINO,"Wire.h":WIRE,"BoardPins.h":BOARD,
                                  "GldPcf8574.h":PCF,"TCA9548.h":TCA,"main.cpp":MAIN}.items():
                (d/name).write_text(content, encoding="utf-8")
            for path in (SRC, HDR):
                text = path.read_text(encoding="utf-8").replace(
                    "namespace pgl::gld {", "namespace pgl { namespace gld {").replace(
                    "}  // namespace pgl::gld", "} }  // namespace pgl::gld")
                (d/path.name).write_text(text, encoding="utf-8")
            exe = d/"test.exe"
            subprocess.run([compiler,"-std=c++17","-static","-DARDUINO_ARCH_ESP32=1",
                            "-DPGL_GLD4_GLD1_NULLING_TRIAL=1","-I",str(d),str(d/"main.cpp"),
                            "-o",str(exe)], env=env, check=True, timeout=60)
            subprocess.run([str(exe)], env=env, check=True, timeout=30)

if __name__ == "__main__": unittest.main()
