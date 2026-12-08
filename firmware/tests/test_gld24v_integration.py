"""Exercise the actual 24 V cycle integration with simulated hardware."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'firmware/gld/src/GldUnifiedMain.cpp'
COMPILER = os.environ.get('CXX') or shutil.which('g++') or str(Path.home() / '.platformio/packages/toolchain-gccmingw32/bin/g++.exe')

PREAMBLE = r'''
#include <cstdint>
#include <cassert>
#include <cstring>
#include <string>
#include <ArduinoJson.h>
#include "Gld24vCycle.h"
#include "Gld4HotspotMode.h"
namespace pgl { namespace gld {
constexpr uint8_t GLD_SENSOR_MOVING_AVERAGE_WINDOW = 10;
enum class GldMode { INFERENCE, DATASET };
struct GldWorkflowRadioSchedule { enum class State { Idle, Fault, Busy }; State state(){return State::Idle;} };
namespace board { constexpr uint8_t SENSOR_COUNT=8, PCF8574_ALL_LOAD_SWITCHES_ON=255, PCF8574_ALL_LOAD_SWITCHES_OFF=0; constexpr int PIN_DC_FAN=7; constexpr bool HAS_DC_FAN=true; }
} }
bool powerTransitionShutdownPending=false;
pgl::gld::GldWorkflowRadioSchedule workflowRadioScheduler;
uint32_t clockMs=0; uint32_t millis(){return clockMs;} void delay(uint32_t){}
constexpr int HIGH=1, LOW=0; constexpr uint32_t SCAN_INTERVAL_MS=500; constexpr uint8_t MIN_PRIMED_COUNT=10;
bool fan=false, pcfReady=true, pcfAllLoadSwitchesOn=false, dacReady=true, nullingProfileApplied=true;
bool batteryPowerMode=false, external24VPowerMode=true; pgl::gld::GldMode currentMode=pgl::gld::GldMode::INFERENCE;
bool lastInferenceValid=false, sensorFaultActive=false, adsReady=true, SENSORLESS_BENCH=false, lastLoraTxOk=false;
bool invalidScan=false, invalidDac=false, failOff=false, failInference=false, failRadio=false, bindingReady=true; int inferenceCount=0, txCount=0, dacReads=0, powerOffWrites=0; uint32_t lastScanMs=0;
uint16_t runtimeMcpExpected[8]={1,2,3,4,5,6,7,8};
void logPrintf(const char*,...){} void logPrintln(const char*){}
void optionalDigitalWrite(int, int value){fan=value==HIGH;}
int digitalRead(int){return fan ? HIGH : LOW;}
struct PCF { uint8_t mask=0, saved=0; unsigned droppedOnReads=0; bool ready(){return true;} uint8_t outputs(){return mask;}
 bool writeOutputs(uint8_t m){if(!m)++powerOffWrites; if(failOff && !m)return false; mask=m;return true;}
 bool readOutputs(uint8_t &m){if(mask && droppedOnReads){--droppedOnReads;return false;}m=mask;return true;} } pcf8574;
struct DAC { bool ready(){return true;} void captureSensorPowerState(){pcf8574.saved=pcf8574.mask;}
 void setAutomaticSensorPowerControl(bool){} void setRestoreSensorPowerAfterWrite(bool){} void setSensorPowerSettleMs(int){}
 bool readDac(uint8_t ch,uint16_t &v){++dacReads;v=runtimeMcpExpected[ch]+(invalidDac?1:0);return true;}
 bool restoreSensorPower(){pcf8574.mask=pcf8574.saved;return true;} } dac;
bool runtimeDacVerificationReady(){return true;}
bool modelProfileMatchesActiveNulling(){return bindingReady;}
void recordRuntimeDacVerification(uint8_t,uint16_t,uint16_t,bool,const char*,bool){}
struct Avg {uint8_t n=0;void reset(){n=0;} float value(uint8_t){return 1;} uint8_t count(uint8_t){return n;}} movingAvg;
bool runScan(bool,const volatile bool*,bool*,bool capture){assert(capture && fan && pcf8574.mask==255); if(invalidScan)return false; ++movingAvg.n;return true;}
void evaluateCapturedScan(bool all,bool primed,const float*){assert(!fan && pcf8574.mask==255);++inferenceCount;lastInferenceValid=all&&primed&&!failInference;}
bool transmitOnce(){assert(!fan && pcf8574.mask==255 && lastInferenceValid);++txCount;lastLoraTxOk=!failRadio;return lastLoraTxOk;}
bool powerGood=true, fullScaleSweepActive=false, workflowSharedSpiQuarantined=false, latestTelemetryValid=false;
struct QcSchedule { bool admissionHeld(){return false;} } atexQcSchedule;
uint8_t stations=0;
uint8_t hotspotStationCount(){return stations;}
pgl::gld::Gld4HotspotMode hotspotMode;
bool hotspotSensorsPowered=false;
uint32_t hotspotWarmupStartedMs=0;
unsigned endAcquisition=0;
namespace pgl { namespace gld {
bool readGldExternalPower(){return powerGood;}
namespace datasetworkflowwifi { void endHotspotAcquisition(){++endAcquisition;} bool ownsSession(){return false;} }
} }
void emitStatusJson(){}
std::string reportedPhase;
int reportedRemaining = -1, reportedSensorPower = -1, reportedFan = -1;
template <size_t N> void rawJsonLine(const char* command, const StaticJsonDocument<N>& doc) {
 assert(std::strcmp(command,"GLD_24V_CYCLE_STATUS_JSON")==0 && !doc.overflowed());
 reportedPhase=doc["phase"].template as<const char*>();
 reportedRemaining=doc["remainingMs"] | -1;
 reportedSensorPower=doc["sensorPower"].isNull() ? -1 : doc["sensorPower"].template as<bool>();
 reportedFan=doc["fan"].isNull() ? -1 : doc["fan"].template as<bool>();
}
'''

TEST = r'''
int main(){
 using S=pgl::gld::Gld24vCycle::State;
 bindingReady=false; service24vCycle(0); assert(!fan && pcf8574.mask==255 && !cycle24vStarted && txCount==0);
 publishGld4CycleStatus(0); assert(reportedPhase=="waiting_binding" && reportedSensorPower==1);
 bindingReady=true; clockMs=1; service24vCycle(clockMs);
 assert(cycle24v.state()==S::Warmup && pcf8574.mask==255 && !fan && dacReads==8 && powerOffWrites==1);
 publishGld4CycleStatus(clockMs); assert(reportedPhase=="warming" && reportedRemaining==120000);
 clockMs=120000; service24vCycle(clockMs); assert(!fan);
 clockMs=120001; service24vCycle(clockMs); assert(fan);
 for(int i=0;i<10;i++){ clockMs=120001+i*500; service24vCycle(clockMs); }
 assert(cycle24v.state()==S::PowerOff && pcf8574.mask==255);
 service24vCycle(clockMs); assert(!fan && pcf8574.mask==255);
 service24vCycle(clockMs); service24vCycle(clockMs); assert(txCount==1 && cycle24v.state()==S::Idle);
 publishGld4CycleStatus(clockMs); assert(reportedPhase=="waiting_powered" && reportedSensorPower==1 && reportedFan==0);
 clockMs=180000; service24vCycle(clockMs); assert(cycle24v.state()==S::Idle);
 clockMs=180001; service24vCycle(clockMs); assert(cycle24v.state()==S::FanOn && pcf8574.mask==255);
 assert(dacReads==8 && powerOffWrites==1);
 service24vCycle(clockMs); assert(fan);
 for(int i=0;i<10;i++){ clockMs=180001+i*500; service24vCycle(clockMs); }
 service24vCycle(clockMs); service24vCycle(clockMs); service24vCycle(clockMs);
 assert(txCount==2 && !fan && pcf8574.mask==255 && dacReads==8 && powerOffWrites==1);
 bindingReady=false; service24vCycle(clockMs+1); assert(!fan && pcf8574.mask==255 && txCount==2);
 bindingReady=true; clockMs=190000; service24vCycle(clockMs); assert(cycle24v.state()==S::FanOn && dacReads==8);
 batteryPowerMode=true; external24VPowerMode=false; serviceExit();
 assert(!cycle24vStarted && !cycle24vStartupDacVerified && pcf8574.mask==255 && !fan);
 // A bad startup DAC blocks warmup, inference and transmission.
 batteryPowerMode=false;external24VPowerMode=true;invalidDac=true;clockMs=200000;service24vCycle(clockMs);
 assert(cycle24v.state()==S::Fault && !fan && txCount==2 && sensorFaultActive);
}
'''


class IntegrationTest(unittest.TestCase):
    def test_production_cycle_functions(self):
        source = SOURCE.read_text(encoding='utf-8')
        start = source.index('constexpr uint32_t CYCLE_24V_PERIOD_MS')
        end = source.index('\n#endif\n\n#if PGL_GLD4_HOTSPOT_MODE\nvoid serviceGld4HotspotMode', start)
        hotspot_start = source.index('void serviceGld4HotspotMode(', end)
        hotspot_end = source.index('\n#endif', hotspot_start)
        exit_start = source.index('    if ((cycle24vStarted || cycle24vWaitingForBinding)', end)
        exit_end = source.index('\n#endif\n\n#if defined(PGL_GLD4_STUDY)', exit_start)
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            cpp = temp / 'test.cpp'
            exe = temp / 'test.exe'
            cpp.write_text(PREAMBLE + source[start:end] + '\nvoid serviceExit() {\n' +
                           source[exit_start:exit_end] + '\n}\n' + TEST, encoding='utf-8')
            env = dict(os.environ)
            env['PATH'] = str(Path(COMPILER).parent) + os.pathsep + env.get('PATH', '')
            command = [COMPILER, '-std=c++17', '-static', '-DPGL_GLD4_HOTSPOT_MODE=1',
                       '-I' + str(ROOT / 'firmware/gld/include'), '-I' + str(ROOT / 'firmware/lib/ArduinoJson/src'),
                       str(cpp), '-o', str(exe)]
            subprocess.run(command, check=True, env=env)
            subprocess.run([str(exe)], check=True, env=env)
            cpp.write_text(PREAMBLE + source[start:end] + source[hotspot_start:hotspot_end] + HOTSPOT_TEST, encoding='utf-8')
            subprocess.run(command, check=True, env=env)
            subprocess.run([str(exe)], check=True, env=env)


HOTSPOT_TEST = r'''
int main() {
 using S=pgl::gld::Gld24vCycle::State;
 auto tick=[](uint32_t now){clockMs=now;serviceGld4HotspotMode(now);if(!hotspotMode.dataset() && powerGood)service24vCycle(now);publishGld4CycleStatus(now);};
 tick(0); stations=1;tick(1); assert(cycle24v.state()==S::Warmup && !hotspotMode.dataset());
 tick(120000); for(unsigned i=0;i<10;i++)tick(120000+i*500);
 tick(124505);tick(124510);tick(124515);tick(124520);
 assert(txCount==1 && hotspotMode.dataset() && fan && pcf8574.mask==255 && dacReads==8);
 assert(reportedPhase=="dataset_warming" && reportedRemaining==30000 && reportedFan==1);
 tick(180000);assert(txCount==1 && hotspotMode.dataset() && fan && pcf8574.mask==255 && reportedPhase=="dataset");
 stations=0;tick(190000);tick(210000);
 assert(!hotspotMode.dataset() && endAcquisition==1 && cycle24v.state()==S::FanOn && !fan && pcf8574.mask==255);
 assert(dacReads==8 && powerOffWrites==1);
 stations=1;tick(210001);assert(!hotspotMode.dataset()); // finish current Running cycle before switching
 powerGood=false;tick(210002);assert(!fan || !hotspotMode.dataset());
}
'''


if __name__ == '__main__':
    unittest.main()
