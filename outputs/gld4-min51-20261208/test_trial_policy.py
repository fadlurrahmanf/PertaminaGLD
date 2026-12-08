"""Compile real private nulling candidate with host ADC/DAC doubles.

This test never opens hardware or modifies GLD1 sources. It exercises threshold
and transient/persistent ADC saturation at the actual confirmation function.
"""
from pathlib import Path
import os, shutil, subprocess, tempfile, re

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / 'firmware/gld/tests/native_nulling'
INC = ROOT / 'firmware/gld/include'
SOURCE = ROOT / 'firmware/.pio/gld4-null-min51-stage-20261208/GldNullingService.cpp'
UNIFIED = ROOT / 'firmware/.pio/gld4-null-min51-stage-20261208/GldUnifiedMain.cpp'

def function(text, signature):
    start=text.index(signature); opening=text.index('{',start); depth=1; end=opening+1
    while depth:
        depth += (text[end]=='{')-(text[end]=='}'); end+=1
    return text[start:end]

def legacy(s):
    s = s.replace('namespace pgl::gld {', 'namespace pgl { namespace gld {')
    s = s.replace('}  // namespace pgl::gld', '}}  // namespace pgl::gld')
    for name in ('SPI.h','Wire.h','Arduino.h','Preferences.h'):
        s = s.replace(f'#include <{name}>', f'#include "{name}"')
    return s

MAIN = r'''
int main() {
    using namespace pgl::gld;
    GldAds1256Reader ads; GldDacMux dac; SPIClass spi;
    assert(ads.begin(spi)); assert(dac.begin(Wire));
    GldNullingConfig config{}; config.thresholdV=0.001f;
    for (int desired : {0, 10, 50, 51}) {
        resetFake(); forcedCandidate=desired; saturationBudget=0; persistentSaturation=false;
        uint16_t selected=static_cast<uint16_t>(desired+1); float voltage=0;
        const bool ok=gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config);
#if PGL_GLD4_GLD1_NULLING_TRIAL
        assert(ok == (desired>=51));
        if (!ok) assert(hasLog("reason=dac_below_min"));
#else
        assert(ok); // Protected GLD1 algorithm remains unchanged.
#endif
    }
    resetFake(); forcedCandidate=103; saturationBudget=1; persistentSaturation=false;
    uint16_t selected=104; float voltage=0;
    const bool transient=gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config);
#if PGL_GLD4_GLD1_NULLING_TRIAL
    assert(transient); assert(hasLog("NULLING_CONFIRM_SATURATION"));
    assert(hasLog("attempt=2 max=3 valid=1"));
#else
    assert(!transient); // No retry added to GLD1.
#endif
    resetFake(); forcedCandidate=103; saturationBudget=0; persistentSaturation=true;
    selected=104; voltage=0;
    assert(!gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
#if PGL_GLD4_GLD1_NULLING_TRIAL
    assert(countLog("NULLING_CONFIRM_ATTEMPT")==3u);
#endif
    resetFake(); forcedCandidate=103; persistentSaturation=false; badSampleChannel=0;
    selected=104; voltage=0;
    assert(!gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
#if PGL_GLD4_GLD1_NULLING_TRIAL
    assert(countLog("NULLING_CONFIRM_ATTEMPT")==1u);
#endif
    GldNullingProfile old{}; old.validMagic=NULLING_PROFILE_VALID_MAGIC; old.profileId=2;
    old.algorithmVersion=NULLING_PROFILE_ALGORITHM_VERSION;
    for (unsigned ch=0;ch<8;++ch){old.channelOk[ch]=1;old.dacCode[ch]=100;}
    old.dacCode[2]=7; assert(saveNullingProfile(old)); const auto original=stored;
    assert(!gld4NullingProfileMeetsMinDac(old)); old.dacCode[2]=50;
    assert(!gld4NullingProfileMeetsMinDac(old)); old.dacCode[2]=51;
    assert(gld4NullingProfileMeetsMinDac(old));
    assert(stored==original); // Inspection does not delete or overwrite old profile.
    GldNullingServiceResult result{}; result.status=GldNullingStatus::Ok; result.successCount=8;
    result.profile=old; result.profile.dacCode[2]=50; GldNullingProfile toSave{};
#if PGL_GLD4_GLD1_NULLING_TRIAL
    assert(!saveCompleteNullingProfile(result,toSave)); assert(stored==original);
    result.profile.dacCode[2]=51; assert(saveCompleteNullingProfile(result,toSave));
    assert(toSave.profileId==3 && toSave.dacCode[2]==51);
#else
    assert(saveCompleteNullingProfile(result,toSave)); // GLD1 unchanged.
#endif
    const auto saved=stored; result.status=GldNullingStatus::PartialSuccess; result.successCount=7;
    assert(!saveCompleteNullingProfile(result,toSave)); assert(stored==saved);
    std::puts("PASS: boundary 0/10/50/51, saturation retry, invalid ADC, GLD1 protection");
}
'''

def main():
    compiler = shutil.which('g++') or str(Path.home()/'.platformio/packages/toolchain-gccmingw32/bin/g++.exe')
    env=dict(os.environ); env['PATH']=str(Path(compiler).parent)+os.pathsep+env['PATH']
    with tempfile.TemporaryDirectory(prefix='gld4-min51-host-') as tmp:
        folder=Path(tmp)
        for n in ('Arduino.h','SPI.h','Wire.h','Preferences.h'):
            shutil.copy2(HERE/n, folder/n)
        board=(HERE/'BoardPins.h').read_text(encoding='utf-8').replace(
            'namespace pgl::gld::board {', 'namespace pgl { namespace gld { namespace board {')
        board=board.rstrip()[:-1]+'}}}\n'; (folder/'BoardPins.h').write_text(board,encoding='utf-8')
        for n in ('GldAds1256Reader.h','GldDacMux.h','GldNullingProfile.h','GldNullingService.h','Gld4AdaptiveNullingExperiment.h'):
            (folder/n).write_text(legacy((INC/n).read_text(encoding='utf-8')),encoding='utf-8')
        (folder/'GldNullingService.cpp').write_text(legacy(SOURCE.read_text(encoding='utf-8')),encoding='utf-8')
        source=(HERE/'test_nulling_native.cpp').read_text(encoding='utf-8').split('int main() {',1)[0]
        source=source.replace('#include "../../src/GldNullingService.cpp"', '#include "GldNullingService.cpp"')
        source=source.replace('static bool negativeBaseline = false;', 'static bool negativeBaseline = false;\nstatic int forcedCandidate=-1;\nstatic int saturationBudget=0;\nstatic bool persistentSaturation=false;')
        source=source.replace('static float voltageFor(uint16_t code) {', 'static float voltageFor(uint16_t code) {\n    if (forcedCandidate >= 0) return code == forcedCandidate ? 0.020f : 0.0f;')
        source=source.replace('const bool saturated = saturateAt2048 && codeByChannel[ch] == 2048u;', 'const bool saturated = persistentSaturation || (saturationBudget>0 && --saturationBudget>=0) || (saturateAt2048 && codeByChannel[ch] == 2048u);')
        source=source.replace('namespace pgl::gld {','namespace pgl { namespace gld {').replace('\n}\n\nstatic void logLine','\n}}\n\nstatic void logLine')
        unified=UNIFIED.read_text(encoding='utf-8')
        helper=function(unified,'bool gld4NullingProfileMeetsMinDac(')
        save=function(unified,'bool saveCompleteNullingProfile(')
        for signature in ('bool initNulling(', 'bool applySavedNullingProfileOnly(', 'void onBindModelToActiveNullingProfile('):
            body=function(unified,signature)
            assert 'gld4NullingProfileMeetsMinDac(profile)' in body, signature
            assert body.index('gld4NullingProfileMeetsMinDac(profile)') < body.rfind('return'), signature
        single=function(unified,'void onRunNullingSingleJson(')
        assert single.index('gld4NullingProfileMeetsMinDac(toSave)') < single.index('saveNullingProfile(toSave)')
        support='\nuint8_t nullingProfileId=0;\nvoid logPrintln(const char*) {}\nvoid logPrintf(const char*, ...) {}\n'
        (folder/'test.cpp').write_text(source+support+helper+'\n'+save+'\n'+MAIN,encoding='utf-8')
        for name,flags in (
            ('gld4',['-DPGL_GLD4_GLD1_NULLING_TRIAL=1','-DPGL_GLD_BOARD_PROFILE_GLD_ATEX=1','-DPGL_GLD_BOARD_PROFILE_GLD2=1','-DPGL_GLD_BOARD_PROFILE_WROOM_U1_N16R8=0']),
            ('gld1',['-DPGL_GLD1_FAST_NULLING=1','-DPGL_GLD_BOARD_PROFILE_GLD_ATEX=0','-DPGL_GLD_BOARD_PROFILE_GLD2=0','-DPGL_GLD_BOARD_PROFILE_WROOM_U1_N16R8=1']),
        ):
            exe=folder/(name+'.exe'); args=[compiler,'-std=c++1z','-static','-DNATIVE_SCOPE_ONLY=1',*flags,'-I',str(folder),str(folder/'test.cpp'),'-o',str(exe)]
            subprocess.run(args,env=env,check=True,timeout=60); subprocess.run([str(exe)],env=env,check=True,timeout=30)

if __name__=='__main__': main()
