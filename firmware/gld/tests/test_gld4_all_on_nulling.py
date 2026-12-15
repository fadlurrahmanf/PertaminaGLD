"""Exercise actual GLD4 transition and all-on preflight with host doubles.

No serial port or hardware access. These tests prove software calls and
failure admission, not the physical TPS22919/MCP electrical behaviour.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'firmware/gld/src/GldUnifiedMain.cpp'


def function(text, signature):
    start = text.index(signature)
    opening = text.index('{', start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[start:end]


class AllOnNulling(unittest.TestCase):
    def test_runtime_transition_and_fail_closed_preflight(self):
        text = SOURCE.read_text(encoding='utf-8')
        funcs = '\n'.join(function(text, name) for name in (
            'void onModeCmd(', 'bool ensureNullingSensorPowerReady(const char* source) {',
            'bool runNullingMcpWritePreflight(', 'bool armNullingMcpIsolation(',
            'bool restoreNullingMcpIsolation(', 'bool verifyAllOnNullingProfile(const pgl::gld::GldNullingProfile& profile, const char* source) {',
            'bool gld4AllowSerialDuringNulling('))
        harness = r'''
#include <cstdint>
#include <cstdio>
#include <cassert>
#include <string>
#define PGL_GLD4_GLD1_NULLING_TRIAL 1
#define PGL_GLD_BOARD_PROFILE_GLD2 1
#define PGL_GLD4_HOTSPOT_MODE 0
constexpr bool GLD4_NULLING_REQUIRES_ALL_STABLE = true;  // non-sequential gate
namespace pgl { namespace gld {
enum class GldMode { INFERENCE, NULLING };
enum class GldSerialCommandType { AppPing, GetInfo, GetStatus, GetTelemetry, GetQcStatus, SetMode, RetryNulling, RetryFailedNulling, RunNullingSingleJson, RunBootCheck, SetSensorPowerJson, Restart };
struct GldNullingProfile { uint16_t dacCode[8]{}; };
namespace board { constexpr int SENSOR_COUNT=8; constexpr bool HAS_PCF8574=true; constexpr uint8_t PCF8574_ALL_LOAD_SWITCHES_ON=0xff; }
bool writeGldMode(GldMode) { assert(false && "in-place must not persist one-shot mode"); return false; }
const char* gldModeName(GldMode) { return "test"; }
}}
struct FakeESP { void restart(){ assert(false && "in-place must not restart"); } } ESP;
struct Stability { bool result=true; bool ready(uint32_t){return result;} void reset(){} } gld4NullingStability;
struct PCF { uint8_t outputs=0xff; bool ok=true; unsigned reads=0, writes=0; bool readOutputs(uint8_t& x){++reads;x=outputs;return ok;} } pcf8574;
struct DAC { bool autoPower=true,restore=false; int failedWrite=-1, failedRead=-1, mismatch=-1; unsigned writes=0, reads=0; uint16_t codes[8]{};
 void setAutomaticSensorPowerControl(bool x){autoPower=x;} void setRestoreSensorPowerAfterWrite(bool x){restore=x;}
 bool writeDac(uint8_t ch,uint16_t x){++writes; if(ch==failedWrite)return false;codes[ch]=x;return true;}
 bool readDac(uint8_t ch,uint16_t& x){++reads;if(ch==failedRead)return false;x=codes[ch]+(ch==mismatch);return true;}
} dac;
uint32_t millis(){return 100;}
bool latestTelemetryValid=true,batteryPowerMode=false,external24VPowerMode=true,pcfReady=true,pcfAllLoadSwitchesOn=true;
bool nullDone=false,nullingRetryArmed=false,nullingRetryAvailable=true,nullingRetryFailedAvailable=true,pendingNullingResultValid=true;
bool gld4WaitingForStability=false,nullingProfileApplied=true,modelProfileReady=true,lastInferenceValid=true;
bool runtimeMcpReadbackVerified[8]{};
bool gld4NullingServiceActive=false;
uint8_t nullingRetryChannelMask=0,nullingProfileId=2; uint32_t nextNullingRetryMs=0;
pgl::gld::GldMode currentMode=pgl::gld::GldMode::INFERENCE;
std::string ack; bool ackReboot=true; unsigned offlineCalls=0;
void emitCommandAck(const char*,const char* status,const char*,bool reboot){ack=status;ackReboot=reboot;}
void logPrintln(const char*){} template<class... T> void logPrintf(const char*,T...){}
void disableNetworkForOfflineMode(const char*){++offlineCalls;}
bool modelProfileMatchesActiveNulling(){return false;}
void emitStatusJson(){}
void recordRuntimeDacVerification(uint8_t ch,uint16_t expected,uint16_t readback,bool ok,const char*,bool) {runtimeMcpReadbackVerified[ch]=ok && expected==readback;}
'''
        main = r'''
int main(){
 using pgl::gld::GldMode;
 // Insufficient/stale stability cannot start the mode or touch power.
 gld4NullingStability.result=false; onModeCmd(GldMode::NULLING);
 assert(ack=="rejected" && currentMode==GldMode::INFERENCE && pcf8574.writes==0);
 gld4NullingStability.result=true; pcf8574.outputs=0xfe; onModeCmd(GldMode::NULLING);
 assert(ack=="rejected" && currentMode==GldMode::INFERENCE && pcf8574.writes==0);
 pcf8574.outputs=0xff; onModeCmd(GldMode::NULLING);
 assert(ack=="ok" && !ackReboot && currentMode==GldMode::NULLING);
 assert(nullingRetryArmed && gld4WaitingForStability && !dac.autoPower);
 assert(!nullingProfileApplied && nullingProfileId==0 && !lastInferenceValid);
 assert(offlineCalls==1 && pcf8574.writes==0);
 assert(ensureNullingSensorPowerReady("test"));
 assert(runNullingMcpWritePreflight("test") && dac.writes==8 && dac.reads==8);
 assert(armNullingMcpIsolation() && !dac.autoPower && restoreNullingMcpIsolation());
 assert(pcf8574.writes==0 && pcf8574.outputs==0xff);
 // Failed write, read, mismatch, or power state blocks preflight without
 // switching off any channel or pretending the profile is valid.
 dac.failedWrite=3; assert(!runNullingMcpWritePreflight("test")); dac.failedWrite=-1;
 dac.failedRead=3; assert(!runNullingMcpWritePreflight("test")); dac.failedRead=-1;
 dac.mismatch=3; assert(!runNullingMcpWritePreflight("test")); dac.mismatch=-1;
 pcf8574.outputs=0; assert(!runNullingMcpWritePreflight("test"));
 assert(pcf8574.writes==0);
 pcf8574.outputs=0xff;
 pgl::gld::GldNullingProfile merged{};
 for (unsigned i=0;i<8;i++) {merged.dacCode[i]=100+i;dac.codes[i]=100+i;}
 assert(verifyAllOnNullingProfile(merged,"test"));
 // A failed-only retry can produce a merged 8-channel profile; a mismatch
 // on any previously successful channel must still block its persistence.
 dac.mismatch=6; assert(!verifyAllOnNullingProfile(merged,"merged_retry"));
 for (bool verified : runtimeMcpReadbackVerified) assert(!verified);
 assert(pcf8574.writes==0);
 // A command may enter the queue while Running; dispatch rechecks it after
 // the mode changes and rejects diagnostics/restart while keeping status.
 using T=pgl::gld::GldSerialCommandType;
 currentMode=GldMode::INFERENCE; assert(gld4AllowSerialDuringNulling(T::RunBootCheck));
 currentMode=GldMode::NULLING; gld4NullingServiceActive=true;
 assert(!gld4AllowSerialDuringNulling(T::RunBootCheck));
 assert(!gld4AllowSerialDuringNulling(T::Restart));
 assert(!gld4AllowSerialDuringNulling(T::SetMode));
 assert(!gld4AllowSerialDuringNulling(T::SetSensorPowerJson));
 assert(gld4AllowSerialDuringNulling(T::GetStatus));
 gld4NullingServiceActive=false; assert(gld4AllowSerialDuringNulling(T::SetMode));
 // Exit back to Running is also in-place and never switches a rail.
 onModeCmd(GldMode::INFERENCE); assert(ack=="ok" && !ackReboot && currentMode==GldMode::INFERENCE);
 assert(pcf8574.writes==0);
}
'''
        compiler = shutil.which('g++') or str(Path.home()/'.platformio/packages/toolchain-gccmingw32/bin/g++.exe')
        env = dict(os.environ)
        env['PATH'] = str(Path(compiler).parent) + os.pathsep + env['PATH']
        with tempfile.TemporaryDirectory(prefix='gld4-all-on-') as tmp:
            src, exe = Path(tmp)/'test.cpp', Path(tmp)/'test.exe'
            src.write_text(harness + '\n' + funcs + '\n' + main, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-static', str(src), '-o', str(exe)], env=env, check=True, timeout=60)
            subprocess.run([str(exe)], env=env, check=True, timeout=30)

    def test_rail_commands_and_save_remain_guarded(self):
        text = SOURCE.read_text(encoding='utf-8')
        control = function(text, 'void onSetSensorPowerJson(')
        self.assertIn('currentMode == pgl::gld::GldMode::NULLING', control)
        self.assertLess(control.index('Daya seluruh sensor dipertahankan selama nulling'), control.index('writeOutputs'))
        verify = function(text, 'bool verifyAllOnNullingProfile(const pgl::gld::GldNullingProfile& profile, const char* source) {')
        self.assertIn('dac.readDac(ch, readback)', verify)
        self.assertIn('readback != expected', verify)
        save = function(text, 'bool saveCompleteNullingProfile(')
        self.assertIn('result.status != pgl::gld::GldNullingStatus::Ok', save)
        self.assertIn('result.successCount != pgl::gld::board::SENSOR_COUNT', save)
        self.assertLess(save.index('verifyAllOnNullingProfile(toSave'), save.index('saveNullingProfile(toSave)'))
        single = function(text, 'void onRunNullingSingleJson(')
        self.assertLess(single.index('verifyAllOnNullingProfile(toSave'), single.index('saveNullingProfile(toSave)'))
        success = single[single.index('if (!pgl::gld::saveNullingProfile(toSave))'):]
        self.assertIn('currentMode = pgl::gld::GldMode::INFERENCE', success)
        self.assertIn('modelProfileReady = modelProfileMatchesActiveNulling()', success)
        self.assertIn('DAC terverifikasi; Running tanpa restart', success)
        retry = function(text, 'void runNullingRetryAttempt(')
        self.assertLess(retry.index('mergeFailedOnlyRetry('), retry.index('saveCompleteNullingProfile('))
        serial = function(text, 'void checkSerial() {')
        self.assertLess(serial.index('gld4AllowSerialDuringNulling(parsed.type)'), serial.index('restartFromSerialCommand()'))
        dispatch = function(text, 'void handleSerialCommand(')
        self.assertLess(dispatch.index('gld4AllowSerialDuringNulling(command.type)'), dispatch.index('switch (command.type)'))


if __name__ == '__main__':
    unittest.main()
