const fs = require('fs');
const vm = require('vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../js/nulling.js'), 'utf8')
  .replace(/^import .*\r?\n/gm, '').replace(/\bexport /g, '');
function el(tag='div') { return {tag, textContent:'', className:'', children:[], dataset:{},
  append(...v){this.children.push(...v)}, replaceChildren(...v){this.children=[...v]}}; }
const nodes = Object.create(null);
const state = { activeSlot:1, info:{boardProfile:'GLD ATEX MotherBoardGLDVer2',deviceId:'1001'},
  status:{}, qc:{channels:Array.from({length:8},()=>({}))}, history:[], nullingLogs:[] };
const names=['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2'];
const ctx = vm.createContext({state, SENSOR_NAMES:names, SENSOR_MUX_CHANNELS:[], elements:{},
  $:id=>nodes[id] ||= el(), document:{createElement:el}, setPanelOpen(){},
  tokenValue:(line,key)=>new RegExp('(?:^|\\s)'+key+'=([^\\s]+)').exec(line)?.[1],
  channelIndexFromLog:line=>{const v=/\bch=(\d+)/.exec(line); return v ? Number(v[1]) : undefined;},
  channelHistory:()=>[],formatMcpDelta:()=>'', validNullingProfile:()=>false });
vm.runInContext(source+'\nthis.parseChannels = nullingChannelsFromLogs; this.showDetails = openNullingDetails;',ctx);
ctx.resetNullingMcpIndicator=()=>{}; ctx.renderNullingLog=()=>{};
ctx.updateNullingMcpIndicator=()=>{}; ctx.renderNullingChannels=()=>{};
ctx.renderQcNullingViews=()=>{}; ctx.elements.nullingSummary=el();
const logs=[
 'NULLING_CH_START ch=2 sensor=MQ3 algorithm=gld1_legacy_deterministic',
 'NULLING_BASELINE_STEP ch=2 sensor=MQ3 code=0 voltage=0.000000000 valid=0',
 'NULLING_BASELINE_DONE ch=2 sensor=MQ3 baseline=0.000022802 target=0.000034202 threshold=0.000011401',
 'NULLING_EXP_START ch=2 sensor=MQ3 target=0.000034202',
 'NULLING_EXP_STEP ch=2 sensor=MQ3 code=2 voltage=0.000037755 valid=1',
 'NULLING_BIN_STEP ch=2 sensor=MQ3 code=2 voltage=0.000000000 valid=0',
 'NULLING_CONFIRM_START ch=2 sensor=MQ3 binary=2 target=0.000034202 minFinalV=0.000000000',
 'NULLING_CONFIRM_STEP ch=2 sensor=MQ3 code=5 voltage=0.000098265 target=0.000034202 valid=1',
 'NULLING_CONFIRM_STEP ch=2 sensor=MQ3 code=6 voltage=0.000000000 target=0.000034202 valid=0',
 'NULLING_CH_OK ch=2 sensor=MQ3 dac=5 baseline=0.000022802 after=0.000098265 target=0.000034202'
];
// The run may start before GET_INFO arrives. Its current-stream logs become
// GLD4-specific only after identity is known and must not leak to a new slot.
state.info=null;
ctx.appendNulling('NULLING_SERVICE_START algorithm=gld1_legacy_deterministic');
let channel=ctx.parseChannels(logs)[2];
assert.equal(channel.legacyGld4,false);
state.info={boardProfile:'GLD ATEX MotherBoardGLDVer2',deviceId:'1001'};
channel=ctx.parseChannels(logs)[2];
assert.equal(channel.legacyGld4,true);
assert.equal(channel.stages.baseline.target,'0.000034202');
assert.equal(channel.stages.baseline.threshold,'0.000011401');
assert.equal(channel.stages.baseline.rows[0].voltage,null);
assert.equal(channel.stages.exponential.rows[0].delta,'0.000014953');
assert.equal(channel.stages.binary.rows[0].mid,'2');
assert.equal(channel.stages.binary.rows[0].voltage,null);
assert.equal(channel.stages.confirm.rows[0].meetsTarget,true);
assert.equal(channel.stages.confirm.rows[0].delta,'0.000075463');
assert.equal(channel.stages.confirm.rows[1].voltage,null);
assert.equal(channel.stages.confirm.rows[1].meetsTarget,null);
const retryLogs=[
 'NULLING_CH_START ch=0 sensor=MQ8 algorithm=gld1_legacy_deterministic',
 'NULLING_BASELINE_STEP ch=0 sensor=MQ8 code=0 voltage=0.000353000 valid=1',
 'NULLING_BASELINE_DONE ch=0 sensor=MQ8 baseline=0.000353372 threshold=0.000370217 target=0.000723589',
 'NULLING_CONFIRM_START ch=0 sensor=MQ8 binary=1057 target=0.000723589 minFinalV=0',
 'NULLING_CONFIRM_STEP ch=0 sensor=MQ8 code=1058 voltage=0.002338291 valid=1',
 'NULLING_CROSSING_RECHECK ch=0 sensor=MQ8 code=1058 attempt=1 voltage=0.001741201 valid=1 saturated=0',
 'NULLING_CH_FAIL ch=0 sensor=MQ8 stage=confirm reason=final_recheck_failed code=1058',
 'NULLING_CHANNEL_RETRY ch=0 sensor=MQ8 attempt=2 max=2 previousError=3',
 'NULLING_CH_START ch=0 sensor=MQ8 algorithm=gld1_legacy_deterministic',
 'NULLING_BASELINE_STEP ch=0 sensor=MQ8 code=0 voltage=0.000365783 valid=1',
 'NULLING_BASELINE_DONE ch=0 sensor=MQ8 baseline=0.000349579 threshold=0.000174790 target=0.000524369',
 'NULLING_CONFIRM_START ch=0 sensor=MQ8 binary=1056 target=0.000524369 minFinalV=0',
 'NULLING_CONFIRM_STEP ch=0 sensor=MQ8 code=1057 voltage=0.003255852 valid=1',
 'NULLING_CROSSING_RECHECK ch=0 sensor=MQ8 code=1057 attempt=1 voltage=0.001881644 valid=1 saturated=0',
 'NULLING_CH_FAIL ch=0 sensor=MQ8 stage=confirm reason=final_recheck_failed code=1057'
];
const split=ctx.parseChannels(retryLogs)[0];
assert.equal(split.attempts.length,2);
assert.equal(split.attempts[0].stages.baseline.target,'0.000723589');
assert.equal(split.attempts[0].stages.baseline.threshold,'0.000370217');
assert.equal(split.attempts[0].stages.confirm.rows.length,1);
assert.equal(split.attempts[0].stages.confirm.rows[0].dac,'1058');
assert.equal(split.attempts[0].stages.confirm.rechecks[0].voltage,'0.001741201');
assert.equal(split.attempts[1].stages.baseline.target,'0.000524369');
assert.equal(split.attempts[1].stages.baseline.threshold,'0.000174790');
assert.equal(split.attempts[1].stages.confirm.rows.length,1);
assert.equal(split.attempts[1].stages.confirm.rows[0].dac,'1057');
assert.match(split.attempts[0].detail,/final_recheck_failed/);
assert.match(split.attempts[1].detail,/final_recheck_failed/);
ctx.showDetails(split);
const groups=nodes.nullingDetailsContent.children;
assert.equal(groups.length,3);
assert.equal(groups[1].children[0].textContent,'Percobaan 1');
assert.equal(groups[2].children[0].textContent,'Percobaan 2');
assert.match(groups[1].children[2].textContent,/Target: 0\.000723589 V/);
assert.match(groups[2].children[2].textContent,/Target: 0\.000524369 V/);
const partial=ctx.parseChannels(retryLogs.slice(1))[0];
assert.equal(partial.attempts.length,2);
assert.equal(partial.attempts[0].partialAttempt,true);
ctx.showDetails(partial);
assert.match(nodes.nullingDetailsContent.children[1].children[0].textContent,/parsial/);
const unknown=ctx.parseChannels([
 'NULLING_BASELINE_STEP ch=0 sensor=MQ8 code=0 voltage=0.000000000 valid=0',
 'NULLING_CONFIRM_STEP ch=0 sensor=MQ8 code=1 voltage=0.000000000 valid=0'
])[0];
assert.equal(unknown.attempts[0].partialAttempt,true);
assert.equal(unknown.attempts[0].stages.baseline.rows[0].voltage,null);
assert.equal(unknown.attempts[0].stages.confirm.rows[0].voltage,null);
ctx.showDetails(unknown);
assert.match(nodes.nullingDetailsSummary.textContent,/Sedang berjalan/);
assert.match(nodes.nullingDetailsContent.children[1].children[2].textContent,/tidak dapat dipastikan/);
ctx.showDetails(ctx.parseChannels([])[0]);
assert.match(nodes.nullingDetailsSummary.textContent,/Belum tersedia/);
const recovered=ctx.parseChannels([...retryLogs.slice(0,-1),
  'NULLING_CONFIRM_OK ch=0 sensor=MQ8 code=1057 voltage=0.001881644',
  'NULLING_CH_OK ch=0 sensor=MQ8 dac=1057 baseline=0.000349579 after=0.001881644'])[0];
assert.equal(recovered.attempts[0].tone,'fail');
assert.equal(recovered.attempts[1].tone,'pass');
assert.equal(recovered.attempts[1].dac,'1057');
ctx.showDetails(recovered);
assert.match(nodes.nullingDetailsContent.children[1].children[1].textContent,/Gagal/);
assert.match(nodes.nullingDetailsContent.children[2].children[1].textContent,/Berhasil/);
// New GLD4 firmware accepts the chosen initial Confirm measurement, without
// pretending that it performed an ADC recheck. Older logs remain separate.
const initialOnly=ctx.parseChannels([
 'NULLING_CH_START ch=0 sensor=MQ8 algorithm=gld1_legacy_deterministic',
 'NULLING_BASELINE_DONE ch=0 sensor=MQ8 baseline=0.000100000 threshold=0.000200000 target=0.000300000',
 'NULLING_CONFIRM_START ch=0 sensor=MQ8 binary=1056 target=0.000300000 minFinalV=0',
 'NULLING_CONFIRM_STEP ch=0 sensor=MQ8 code=1056 voltage=0.000529046 valid=1',
 'NULLING_CONFIRM_OK ch=0 sensor=MQ8 code=1056 voltage=0.000529046 mode=confirm_initial_only',
 'NULLING_CH_OK ch=0 sensor=MQ8 dac=1056 after=0.000529046'
])[0];
assert.equal(initialOnly.stages.confirm.okMode,'confirm_initial_only');
assert.equal(initialOnly.stages.confirm.okCode,'1056');
assert.equal(initialOnly.stages.confirm.rechecks.length,0);
ctx.showDetails(initialOnly);
function flatten(element) { return [element.textContent,...element.children.flatMap(flatten)].join(' '); }
const initialText=flatten(nodes.nullingDetailsContent);
assert.match(initialText,/Hasil Confirm awal: DAC 1056, 0\.000529046 V\. Tidak ada pembacaan ulang kandidat/);
assert.match(initialText,/Dipilih/);
assert.doesNotMatch(initialText,/Pemeriksaan ulang kandidat/);
ctx.showDetails(split);
assert.match(flatten(nodes.nullingDetailsContent),/Pemeriksaan ulang kandidat/);
ctx.showDetails(channel);
assert.match(nodes.nullingDetailsSummary.textContent,/tidak memenuhi batas GLD4 minimal 51/);
assert.match(nodes.nullingDetailsContent.children[1].textContent,/Target: 0\.000034202 V/);
state.qc.nullingProfile={valid:true,profileId:2,channelOk:Array(8).fill(true),dacCode:[100,100,5,100,100,100,100,100],baselineV:Array(8).fill(0),afterV:Array(8).fill(0)};
channel=ctx.parseChannels([])[2];
assert.equal(channel.stage,'Done (saved)');
ctx.showDetails(channel);
assert.match(nodes.nullingDetailsSummary.textContent,/profil tersimpan melaporkan berhasil.*DAC akhir 5/);
assert.match(nodes.nullingDetailsSummary.textContent,/firmware yang menerapkan batas ini dan nulling ulang/);
state.qc.nullingProfile=null;
channel=ctx.parseChannels(['NULLING_CH_START ch=2 sensor=MQ3 algorithm=gld1_legacy_deterministic',
  'NULLING_CH_FAIL ch=2 sensor=MQ3 stage=final reason=dac_below_min code=5 min=51'])[2];
assert.equal(channel.tone,'fail');
assert.match(channel.detail,/di bawah minimum GLD4 \(51\)/);
state.activeSlot=2;
assert.equal(ctx.parseChannels(logs)[2].legacyGld4,false);
state.activeSlot=1;
ctx.invalidateNullingRunContext();
assert.equal(ctx.parseChannels(logs)[2].legacyGld4,false);
state.status={deviceId:'1002'};
ctx.appendNulling('NULLING_SERVICE_START algorithm=gld1_legacy_deterministic');
assert.equal(ctx.parseChannels(logs)[2].legacyGld4,false);
state.status={};
ctx.appendNulling('NULLING_SERVICE_START algorithm=gld1_legacy_deterministic');
ctx.appendNulling('NULLING_CH_START ch=0 sensor=MQ8 algorithm=gld1_legacy_deterministic');
for(let i=0;i<1600;i++) ctx.appendNulling(`NULLING_TRACE ch=0 seq=${i}`);
assert.equal(state.nullingLogs.some(line=>line.startsWith('NULLING_CH_START ch=0')),true);
for(let i=0;i<4401;i++) ctx.appendNulling(`NULLING_TRACE ch=0 seq=${i}`);
assert.equal(state.nullingLogs.length,6000);
const truncated=ctx.parseChannels(state.nullingLogs)[0];
ctx.showDetails(truncated);
assert.match(nodes.nullingDetailsContent.children[1].textContent,/Log nulling terpotong/);
ctx.appendNulling('NULLING_SERVICE_START algorithm=gld1_legacy_deterministic');
ctx.showDetails(ctx.parseChannels([])[0]);
assert.notEqual(nodes.nullingDetailsContent.children[1].textContent,'Log nulling terpotong');
ctx.elements.nullingMeta=el(); state.connected=true;
state.status={deviceId:'1001',_operatorReceivedMs:Date.now(),telemetry:{stability:{waiting:true,fresh:true,ageMs:100,sampleCount:5,
  channels:Array.from({length:8},(_,i)=>({state:i<6?'stabil':'bergerak'}))}}};
ctx.updateNullingMeta(); assert.match(ctx.elements.nullingMeta.textContent,/75% \(6\/8\) sensor stabil/);
state.status.telemetry.stability.saturatedMask=2; state.status.telemetry.stability.adcErrorMask=4;
ctx.updateNullingMeta(); assert.match(ctx.elements.nullingMeta.textContent,/ADC jenuh: MQ135/);
assert.match(ctx.elements.nullingMeta.textContent,/ADC tidak valid: MQ3/);
state.status._operatorReceivedMs=Date.now()-10000;
ctx.updateNullingMeta(); assert.match(ctx.elements.nullingMeta.textContent,/Menunggu data sensor segar/);
assert.doesNotMatch(ctx.elements.nullingMeta.textContent,/ADC jenuh/);
state.status={}; state.connected=false;
state.info.boardProfile='GLD1';
channel=ctx.parseChannels(logs)[2];
assert.equal(channel.legacyGld4,false);
assert.equal(channel.stages.baseline.target,null);
assert.equal(channel.stages.binary.rows[0].voltage,'0.000000000');
ctx.showDetails(channel);
assert.match(nodes.nullingDetailsSummary.textContent,/Selesai berhasil/);
console.log('PASS GLD4 legacy details, invalid readings and GLD1 preservation');
