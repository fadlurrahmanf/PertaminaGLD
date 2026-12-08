"""Reject partial provisioning with production functions and synthetic NVS.

The test verifies the interrupted-record guard; physical flash power failure
and actual AES bytes remain outside this host simulation.
"""
from pathlib import Path
import os,sys,subprocess,tempfile,unittest
sys.path.insert(0,str(Path(__file__).parent))
import test_a23_recovery as baseline
SRC=baseline.SRC
class Tests(unittest.TestCase):
 def test_partial_save_then_reboot_and_provision(self):
  src=SRC.read_text(encoding='utf8');pre=baseline.PRE
  marker='size_t getBytesLength(const char*)'
  methods='''size_t putString(const char*k,const char*v){strings[k]=v;return strlen(v);}bool remove(const char*k){nums.erase(k);return true;}size_t putUChar(const char*k,uint8_t v){nums[k]=v;return 1;}size_t putBool(const char*k,bool v){nums[k]=v;return 1;}size_t putUShort(const char*k,uint16_t v){if(std::string(k)=="mqttPort" && failSave)return 0;nums[k]=v;return 2;}size_t putShort(const char*k,int16_t v){nums[k]=v;return 2;}size_t putULong(const char*k,uint32_t v){nums[k]=v;return 4;}size_t putFloat(const char*k,float v){floats[k]=v;return 4;}size_t putBytes(const char*k,const void*,size_t n){nums[k]=1;return n;}'''
  nvs=r'''
using nvs_handle_t=unsigned; using esp_err_t=int;
constexpr int ESP_OK=0, ESP_ERR_NVS_NOT_FOUND=1, ESP_ERR_NVS_NOT_INITIALIZED=2, NVS_READONLY=0;
esp_err_t probeResult=ESP_ERR_NVS_NOT_INITIALIZED;
int probeClosed=0;
esp_err_t nvs_open(const char* name, int mode, nvs_handle_t*) {
 assert(std::string(name)=="gld_app" && mode==NVS_READONLY);return probeResult;
}
void nvs_close(nvs_handle_t){++probeClosed;}
'''
  pre=pre.replace('struct Preferences{',nvs+'bool failSave=false; bool fault=false; void latchAtexConfigPersistenceFault(){fault=true;}\nstruct Preferences{').replace(marker,methods+marker)
  a=pre.index('bool saveRuntimeConfig(){++saved;');b=pre.index('\nvoid rebootAfterAckIfRequested',a);pre=pre[:a]+'bool saveRuntimeConfig();'+pre[b:]
  signatures=['uint16_t nodeIdFromDeviceId(', 'int hexNibble(', 'bool validDeviceId(', 'void applySelfTestAesFallbackIfAllowed(', 'void resetRuntimeConfigDefaults(', 'void loadRuntimeConfig(', 'bool saveRuntimeConfig()', 'void onSetDeviceIdJson(']
  bodies='\n'.join(baseline.extract(src,s) for s in signatures)
  post=r'''int main(){
  beginOk=false;
  loadRuntimeConfig(); assert(atexConfigRecoveryRequired && !saveRuntimeConfig());
  probeResult=ESP_OK;
  loadRuntimeConfig(); assert(probeClosed==1 && atexConfigRecoveryRequired && !saveRuntimeConfig());
  probeResult=ESP_ERR_NVS_NOT_FOUND;
  loadRuntimeConfig(); assert(!atexConfigRecoveryRequired && runtimeConfig.ctrlword==0 && !runtimeConfig.aesKeyPresent && !loraAutoTransmit && nums.empty());
  beginOk=true;
  runtimeConfig.aesKeyPresent=true;runtimeConfig.aesKeyId=9;
  assert(saveRuntimeConfig());loadRuntimeConfig();
  assert(runtimeConfig.aesKeyPresent && runtimeConfig.aesKeyId==9 && runtimeConfig.ctrlword==0xA3 && !atexConfigRecoveryRequired);
  nums.clear();strings.clear();floats.clear();
  strings["schema"]="synthetic";strings["deviceId"]="1A2A";nums["ctrlword"]=0xA3;nums["chId"]=0x25;nums["aesKeySet"]=1;nums["aesKeyId"]=3;nums["aesKey"]=1;nums["loraQcAutoTx"]=1;
  loadRuntimeConfig();assert(runtimeConfig.chId==0x25 && runtimeConfig.aesKeyPresent);
  copyBounded(runtimeConfig.deviceId,sizeof(runtimeConfig.deviceId),"1A2B");assert(saveRuntimeConfig() && strings["deviceId"]=="1A2B");
  failSave=true;assert(!saveRuntimeConfig() && nums["ctrlword"]==0 && fault);
  failSave=false;fault=false;loadRuntimeConfig();assert(runtimeConfig.ctrlword==0 && runtimeConfig.chId==0x10 && !runtimeConfig.aesKeyPresent && !loraAutoTransmit);
  onSetDeviceIdJson("{\"deviceId\":\"1A2C\",\"reboot\":false}");assert(ack=="rejected" && nums["ctrlword"]==0 && strings["deviceId"]=="1A2B");
  assert(!saveRuntimeConfig() && nums["ctrlword"]==0);
  loadRuntimeConfig();assert(runtimeConfig.ctrlword==0 && atexConfigRecoveryRequired && runtimeConfig.chId==0x10 && !runtimeConfig.aesKeyPresent && !loraAutoTransmit);
 }'''
  env=dict(os.environ);env['PATH']=str(Path(baseline.CXX).parent)+os.pathsep+env['PATH']
  with tempfile.TemporaryDirectory() as d:
   file=Path(d)/'t.cpp';exe=Path(d)/'t.exe'
   def run(body):
    file.write_text(pre+body+post,encoding='utf8');subprocess.run([baseline.CXX,'-std=c++17','-static','-DPGL_GLD_BOARD_PROFILE_WROOM_U1_N16R8=1','-DPGL_GLD_BOARD_PROFILE_GLD_ATEX=1','-DPGL_GLD_BOARD_PROFILE_GLD2=1','-DPGL_GLD_DATASET_WORKFLOW=1','-DPGL_GLD4_HOTSPOT_MODE=1','-DGLD_ALLOW_SELFTEST_AES_FALLBACK=0','-I'+str(baseline.ROOT/'firmware/lib/ArduinoJson/src'),str(file),'-o',str(exe)],env=env,check=True);return subprocess.run([str(exe)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode
   self.assertEqual(run(bodies),0)
   old='ok = putStringChecked("deviceId", runtimeConfig.deviceId) && ok;';self.assertEqual(bodies.count(old),1)
   self.assertNotEqual(run(bodies.replace(old,'/* omitted */')),0)
   guard='    if (atexConfigRecoveryRequired) return false;'
   self.assertEqual(bodies.count(guard),1)
   self.assertNotEqual(run(bodies.replace(guard,'    /* recovery guard omitted */')),0)
   load_guard='atexConfigRecoveryRequired = storedRecordPresent && runtimeConfig.ctrlword != GLD_CTRL_WORD_VALUE;'
   self.assertEqual(bodies.count(load_guard),1)
   self.assertNotEqual(run(bodies.replace(load_guard,'atexConfigRecoveryRequired = false;')),0)
if __name__=='__main__':unittest.main()
