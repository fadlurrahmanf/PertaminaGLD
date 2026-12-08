"""Compile real private nulling candidate with host ADC/DAC doubles.

This test never opens hardware or modifies GLD1 sources. It exercises threshold
and transient/persistent ADC saturation at the actual confirmation function.
"""
from pathlib import Path
import os, shutil, subprocess, tempfile, re

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / 'firmware/gld/tests/native_nulling'
INC = ROOT / 'firmware/gld/include'
SOURCE = ROOT / 'firmware/gld/src/GldNullingService.cpp'
UNIFIED = ROOT / 'firmware/gld/src/GldUnifiedMain.cpp'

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
#if PGL_GLD4_GLD1_NULLING_TRIAL
    static_assert(SETTLE_MS == 10, "GLD4 trial must use 10 ms");
#else
    static_assert(SETTLE_MS == 5, "protected GLD1 must remain 5 ms");
#endif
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
    assert(!transient); assert(hasLog("NULLING_CONFIRM_SATURATION"));
    assert(hasLog("attempt=1 max=1 valid=0"));
#else
    assert(!transient); // No retry added to GLD1.
#endif
    resetFake(); forcedCandidate=103; saturationBudget=0; persistentSaturation=true;
    selected=104; voltage=0;
    assert(!gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
#if PGL_GLD4_GLD1_NULLING_TRIAL
    assert(countLog("NULLING_CONFIRM_ATTEMPT")==1u);
#endif
    resetFake(); forcedCandidate=103; persistentSaturation=false; badSampleChannel=0;
    selected=104; voltage=0;
    assert(!gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
#if PGL_GLD4_GLD1_NULLING_TRIAL
    assert(countLog("NULLING_CONFIRM_ATTEMPT")==1u);
#endif
#if PGL_GLD4_GLD1_NULLING_TRIAL
    // GLD4 includes the binary endpoint, accepts its initial valid confirm,
    // and does not sample it again after restoring the selected DAC.
    resetFake(); noisySweep=false; forcedCandidate=-1; candidateScenario=1;
    candidateWritesA=0; candidateWritesB=0; selected=1056; voltage=0;
    assert(gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
    assert(selected==1056); assert(hasLog("NULLING_CONFIRM_STEP ch=0 sensor=MQ8 code=1056"));
    resetFake(); candidateScenario=2; candidateWritesA=0; candidateWritesB=0;
    const unsigned readsBeforeConfirm = fixedReads;
    selected=1056; voltage=0;
    assert(gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
    assert(selected==1056); assert(!hasLog("NULLING_CROSSING_RECHECK"));
    assert(hasLog("mode=confirm_initial_only"));
    assert(fixedReads - readsBeforeConfirm == 11u * GLD1_LEGACY_CONFIRM_COUNT);
    assert(codeByChannel[0]==1056 && candidateWritesA==2u);
    resetFake(); candidateScenario=3; candidateWritesA=0; candidateWritesB=0;
    selected=1056; voltage=0;
    assert(gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
    assert(selected==1056); assert(!hasLog("NULLING_CROSSING_RECHECK")); candidateScenario=0;
    resetFake(); candidateScenario=2; candidateWritesA=0; candidateWritesB=0;
    failFinalSelect=true; selected=1056; voltage=0;
    assert(!gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
    assert(hasLog("reason=dac_select_write_failed")); failFinalSelect=false; candidateScenario=0;
    config.thresholdV=0.00001f;
    for (int spike : {8,64}) for (uint8_t ch=0; ch<8; ++ch) {
        resetFake(); noisySweep=true; spikeCode=spike; spikeWrites=0;
        const auto noisy = nullOneChannelGld1Legacy(ads,dac,ch,logLine,nullptr,config);
        assert(noisy.success); assert(noisy.dacCode >= 944);
        assert(hasLog("NULLING_BASELINE_NOISE")); assert(hasLog("NULLING_EXP_LOW_RECHECK"));
        assert(hasLog("low=512 high=1024"));
    }
    resetFake(); noisySweep=true; spikeCode=64; spikeWrites=0; saturateSearch=true;
    const auto clippedSearch=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(clippedSearch.success); assert(clippedSearch.dacCode>=944 && clippedSearch.dacCode<=950);
    assert(hasLog("NULLING_SATURATED_UPPER")); saturateSearch=false;
    resetFake(); noisySweep=true; spikeCode=64; spikeWrites=0; spikeHigh=true;
    const auto spikeError=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(!spikeError.success); assert(hasLog("stage=exponential reason=adc_invalid_recheck"));
    resetFake(); noisySweep=true; spikeCode=64; spikeWrites=0; spikeHigh=true; mixedSpike=true;
    const auto mixedError=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(!mixedError.success); assert(hasLog("stage=exponential reason=adc_invalid_recheck"));
    spikeHigh=false; mixedSpike=false;
    resetFake(); noisySweep=true; crossingAt=944; falseExpLow=true; spikeCode=64; spikeWrites=0;
    const auto expLowError=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(!expLowError.success); assert(hasLog("stage=exponential reason=inconsistent_or_invalid_recheck"));
    falseExpLow=false;
    resetFake(); noisySweep=true; crossingAt=700; falseLow=true; spikeCode=64; spikeWrites=0;
    const auto lowError=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(lowError.success); assert(lowError.dacCode >= 700 && lowError.dacCode <= 706); assert(hasLog("NULLING_BIN_UNCERTAIN"));
    falseLow=false; resetFake(); unstableBinary=true; noisySweep=true; crossingAt=700; spikeCode=64; spikeWrites=0;
    const auto unstableError=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(!unstableError.success); assert(hasLog("reason=ambiguous_crossing"));
    unstableBinary=false; crossingAt=944;
    resetFake(); noisySweep=true; bool upper=false; gainScenario=1;
    const auto wrongGain=readGld1LegacyExactAverage(ads,0,8,"test",64,logLine,nullptr);
    assert(!wrongGain.valid); assert(hasLog("reason=wrong_gain")); gainScenario=0;
    resetFake(); negativeSat=true;
    const auto negativeSample=readGld1LegacyExactAverage(ads,0,8,"test",64,logLine,nullptr,true,&upper,nullptr,0.001f);
    assert(!negativeSample.valid && !upper); assert(hasLog("reason=unsafe_saturation")); negativeSat=false;
    resetFake(); positiveSatSmall=true;
    const auto smallSat=readGld1LegacyExactAverage(ads,0,8,"test",64,logLine,nullptr,true,&upper,nullptr,0.001f);
    assert(!smallSat.valid && !upper); assert(hasLog("reason=unsafe_saturation")); positiveSatSmall=false;
    resetFake(); noisySweep=false; persistentSaturation=true; forcedCandidate=103; assert(dac.writeDac(0,103));
    const auto highBound=readGld1LegacyExactAverage(ads,0,8,"test",103,logLine,nullptr,true,&upper,nullptr,0.001f);
    assert(!highBound.valid && upper); assert(hasLog("NULLING_SATURATED_UPPER"));
    persistentSaturation=false; resetFake(); mixedClip=true; assert(dac.writeDac(0,103)); upper=false;
    const auto mixedBound=readGld1LegacyExactAverage(ads,0,8,"test",103,logLine,nullptr,true,&upper,nullptr,0.001f);
    assert(!mixedBound.valid && !upper); mixedClip=false; persistentSaturation=true;
    upper=false;
    const auto clippedFinal=readGld1LegacyExactAverage(ads,0,8,"confirm",103,logLine,nullptr,false,&upper);
    assert(!clippedFinal.valid && !upper); persistentSaturation=false;
    resetFake(); noisySweep=false; forcedCandidate=-1; config.thresholdV=0.08f;
    const auto outOfRange=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(!outOfRange.success); assert(hasLog("reason=target_outside_gain64_range")); config.thresholdV=0.00001f;
    resetFake(); noisySweep=true; noCross=true; spikeCode=64; spikeWrites=0;
    const auto absent=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(!absent.success); assert(hasLog("reason=range_not_found")); noCross=false;
    resetFake(); failWrite=true;
    const auto writeFailed=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(!writeFailed.success); assert(hasLog("reason=dac_zero_write_failed")); failWrite=false;
    resetFake(); badSampleChannel=0;
    const auto adcFailed=nullOneChannelGld1Legacy(ads,dac,0,logLine,nullptr,config);
    assert(!adcFailed.success); assert(hasLog("reason=adc_invalid"));
    noisySweep=false; resetFake(); forcedCandidate=103; forcedWrites=0; dropFinal=true;
    selected=104; voltage=0;
    assert(gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
    assert(selected==103 && fabsf(voltage-0.020f)<0.000001f);
    assert(!hasLog("NULLING_CROSSING_RECHECK")); dropFinal=false;
    resetFake(); forcedCandidate=103; forcedWrites=0; dropFinal=true; finalValue=0.018f; config.minFinalV=0.019f;
    selected=104; voltage=0;
    assert(gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
    assert(selected==103 && fabsf(voltage-0.020f)<0.000001f); config.minFinalV=0.0f;
    resetFake(); forcedCandidate=103; forcedWrites=0; dropFinal=true; finalValue=0.031f;
    selected=104; voltage=0;
    assert(gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
    assert(selected==103 && fabsf(voltage-0.020f)<0.000001f); dropFinal=false; finalValue=0.0f;
    resetFake(); forcedCandidate=103; forcedWrites=0; dropFinal=true; finalValue=0.021f;
    selected=104; voltage=0;
    assert(gld1LegacyConfirm(ads,dac,0,0.010f,0.015f,selected,selected,voltage,logLine,nullptr,config));
    assert(fabsf(voltage-0.020f)<0.000001f); assert(!hasLog("NULLING_FINAL_RECHECK"));
    dropFinal=false; finalValue=0.0f;
    resetFake(); forcedCandidate=-1; noisySweep=true; writeFailsRemaining=1; spikeHigh=false;
    const auto retried=runNullingService(ads,dac,logLine,nullptr,config,1);
    assert(retried.successCount==1); assert(countLog("NULLING_CHANNEL_RETRY")==1u);
    assert(countLog("NULLING_CH_START ch=0 ")==2u);
    assert(countLog("NULLING_ATTEMPT_START ch=0 ")==2u); assert(countLog("NULLING_ATTEMPT_DONE ch=0 ")==2u);
    assert(hasLog("NULLING_ATTEMPT_DONE ch=0 sensor=MQ8 attempt=1 max=2 success=0"));
    assert(hasLog("NULLING_ATTEMPT_DONE ch=0 sensor=MQ8 attempt=2 max=2 success=1"));
    resetFake(); failWrite=true;
    const auto failedTwice=runNullingService(ads,dac,logLine,nullptr,config,3);
    assert(failedTwice.successCount==0); assert(countLog("NULLING_CHANNEL_RETRY")==2u);
    assert(countLog("NULLING_CH_START ch=0 ")==2u); assert(countLog("NULLING_CH_START ch=1 ")==2u);
    assert(failedTwice.profile.channelOk[0]==0 && failedTwice.profile.channelOk[1]==0);
    size_t second0=logs.size(), first1=logs.size(); unsigned seen0=0;
    for (size_t i=0; i<logs.size(); ++i) {
        if (logs[i].find("NULLING_CH_START ch=0 ")==0 && ++seen0==2) second0=i;
        if (logs[i].find("NULLING_CH_START ch=1 ")==0 && first1==logs.size()) first1=i;
    }
    assert(second0 < first1); failWrite=false;
    resetFake(); noisySweep=true; forcedCandidate=-1; writeFailsRemaining=1;
    const auto singleRetry=runNullingServiceSingleChannel(ads,dac,0,logLine,nullptr,config);
    assert(singleRetry.success); assert(countLog("NULLING_CHANNEL_RETRY")==1u);
    assert(countLog("NULLING_CH_START ch=0 ")==2u);
    assert(countLog("NULLING_ATTEMPT_START ch=0 ")==2u); assert(countLog("NULLING_ATTEMPT_DONE ch=0 ")==2u);
    assert(fixedReads>0 && autoReads==0);
#else
    assert(fixedReads==0 && autoReads>0);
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
    std::puts("PASS: fixed gain64, bounded saturation, nulling safety, GLD1 protection");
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
        source=source.replace('static bool negativeBaseline = false;', 'static bool negativeBaseline = false;\nstatic bool noisySweep=false;\nstatic bool mixedClip=false;\nstatic bool saturateSearch=false;\nstatic unsigned fixedReads=0;\nstatic unsigned autoReads=0;\nstatic int gainScenario=0;\nstatic int writeFailsRemaining=0;\nstatic bool falseLow=false;\nstatic bool unstableBinary=false;\nstatic bool falseExpLow=false;\nstatic bool negativeSat=false;\nstatic bool positiveSatSmall=false;\nstatic bool spikeHigh=false;\nstatic bool mixedSpike=false;\nstatic int crossingAt=944;\nstatic bool dropFinal=false;\nstatic float finalValue=0.0f;\nstatic bool noCross=false;\nstatic int spikeCode=64;\nstatic unsigned spikeWrites=0;\nstatic bool failWrite=false;\nstatic unsigned forcedWrites=0;\nstatic int forcedCandidate=-1;\nstatic int saturationBudget=0;\nstatic bool persistentSaturation=false;')
        source=source.replace('static bool noisySweep=false;', 'static int candidateScenario=0; static unsigned candidateWritesA=0; static unsigned candidateWritesB=0; static bool failFinalSelect=false;\nstatic bool noisySweep=false;')
        source=source.replace('static float voltageFor(uint16_t code) {', 'static float voltageFor(uint16_t code) {\n    if (saturateSearch && code >= 1024) return 0.078f; if (mixedClip) return readsSinceWrite == 1 ? 0.08f : 0.0001f; if (negativeSat) return -0.02f; if (positiveSatSmall) return 0.0001f; if (falseExpLow && code == 1024 && readsSinceWrite <= 8) return 0.0f; if (unstableBinary && code == 768) return (((readsSinceWrite-1)/8)%2) ? 0.01f : 0.0f; if (falseLow && code == 768 && readsSinceWrite <= 8) return 0.0f; if (dropFinal && code == forcedCandidate && forcedWrites >= 2) return finalValue; if (noisySweep) { if (noCross) return 0.0f; if (code == spikeCode && spikeWrites >= (spikeCode <= 10 ? 2u : 1u) && readsSinceWrite <= (mixedSpike ? 16u : 8u)) return spikeHigh ? 0.005f : 0.0002f; if (noCross) return 0.0f; if (code <= 10) return code % 2 ? 0.0001f : -0.0001f; return code >= crossingAt ? 0.01f : 0.0f; } if (forcedCandidate >= 0) return code == forcedCandidate ? 0.020f : 0.0f;')
        source=source.replace('lastValue_[ch] = codeByChannel[ch] = code;', 'if (failWrite) return false; if (writeFailsRemaining>0) { --writeFailsRemaining; return false; } lastValue_[ch] = codeByChannel[ch] = code; if (code == spikeCode) ++spikeWrites; if (code == forcedCandidate) ++forcedWrites;')
        source=source.replace('static float voltageFor(uint16_t code) {', 'static float voltageFor(uint16_t code) {\n    if (candidateScenario) { if (code==1056) return candidateScenario>=2 && candidateWritesA>=2 ? 0.0f : 0.020f; if (code==1057 && candidateScenario>=2) return candidateScenario==3 && candidateWritesB>=2 ? 0.0f : 0.021f; return 0.0f; }')
        source=source.replace('if (code == spikeCode) ++spikeWrites;', 'if (code==1056) ++candidateWritesA; if (code==1057) ++candidateWritesB; if (code == spikeCode) ++spikeWrites;')
        source=source.replace('if (failWrite) return false;', 'if (failWrite || (failFinalSelect && code==1056 && candidateWritesA>=1u)) return false;')
        source=source.replace('0, voltageFor(codeByChannel[ch]), 64, saturated}', '0, voltageFor(codeByChannel[ch]), (uint8_t)(gainScenario == 1 ? (readsSinceWrite == 1 ? 64 : 32) : gainScenario == 2 ? (readsSinceWrite % 2 ? 64 : 32) : 64), saturated}')
        source=source.replace('const bool saturated = saturateAt2048 && codeByChannel[ch] == 2048u;', 'const bool saturated = (saturateSearch && codeByChannel[ch] >= 1024) || (mixedClip && readsSinceWrite == 1) || positiveSatSmall || negativeSat || persistentSaturation || (saturationBudget>0 && --saturationBudget>=0) || (saturateAt2048 && codeByChannel[ch] == 2048u);')
        source=source.replace('GldAds1256Reading GldAds1256Reader::readChannel(uint8_t ch) {', 'GldAds1256Reading GldAds1256Reader::readChannel(uint8_t ch) { ++autoReads;')
        source=source.replace('bool GldDacMux::begin(', 'GldAds1256Reading GldAds1256Reader::readChannelFixedGain64(uint8_t ch) { ++fixedReads; const auto r=readChannel(ch); --autoReads; return r; }\n\nbool GldDacMux::begin(')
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
