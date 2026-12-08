// Exercise the real upload picker in an inert VM; no ports or flashing.
const fs=require('fs'), path=require('path'), vm=require('vm'), assert=require('assert/strict');
const root=path.resolve(__dirname,'../../..');
const source=fs.readFileSync(path.join(root,'apps/operator-hub/public/js/hub.js'),'utf8');
function element(){return {value:'',checked:false,disabled:false,hidden:false,textContent:'',selectedOptions:[],
  listeners:{},focus(){},replaceChildren(){},addEventListener(name,fn){this.listeners[name]=fn}}}
function create(search){
  let dialog;
  const context=vm.createContext({window:{location:{search}},URLSearchParams,devices:{gld:{label:'GLD'}},Option:class{},
    overview:{firmwarePackageOptions:{gld:{models:[],environments:{gld4_thermal_study:'gld4_dual_thermal_study'},
      packages:{gld4_dual_thermal_study:{available:true,firmwareVersion:'0.8.30-gld4.4'}}}}},
    document:{body:{append(){}},createElement(){const nodes={};return dialog={querySelector(id){return nodes[id] ||= element()},
      close(){this.closed=true},remove(){},showModal(){},set innerHTML(v){this.html=v}}}}});
  for(const name of ['isGld4BenchEnvironment','requestFirmwareUploadOptions']){
    const start=source.indexOf(`function ${name}(`), end=source.indexOf('\n}',start);
    assert(start>=0 && end>start); vm.runInContext(source.slice(start,end+2),context);
  }
  const pending=context.requestFirmwareUploadOptions({device:'gld',port:'COM7'});
  return {dialog,pending};
}
(async()=>{
  const start=source.indexOf('function scheduleTargetChRefresh('), end=source.indexOf('\n}',start);
  function scheduleCount(search){let calls=0;const window={location:{search},setTimeout(){calls++;return 1}};
    const c=vm.createContext({window,URLSearchParams,simulationMode:false,targetChRefreshTimer:null,TARGET_CH_REFRESH_MS:30000});
    vm.runInContext(source.slice(start,end+2),c); c.scheduleTargetChRefresh(); return calls}
  assert.equal(scheduleCount('?thermal-study=1'),0,'study view must not poll serial while upload owns it');
  assert.equal(scheduleCount(''),1,'normal target CH refresh remains enabled');
  const ordinary=create('');
  assert(!ordinary.dialog.html.includes('value="gld4_thermal_study"'),'ordinary picker remains unchanged');
  ordinary.dialog.querySelector('#firmwareUploadCancel').onclick(); await ordinary.pending;
  const study=create('?thermal-study=1');
  assert(study.dialog.html.includes('value="gld4_thermal_study"'),'study route reveals candidate');
  const model=study.dialog.querySelector('#firmwareUploadModel');
  model.value='gld4_thermal_study';model.listeners.change();
  const reset=study.dialog.querySelector('#firmwareUploadReset');
  assert.equal(reset.checked,false);assert.equal(reset.disabled,true);
  study.dialog.querySelector('#firmwareUploadAccept').onclick({preventDefault(){}});
  const result=await study.pending;
  assert.equal(result.model,'gld4_thermal_study');assert.equal(result.resetNvs,false);assert.equal(result.benchConfirmed,true);
  for(const activeStudy of [true,false]) {
    const calls={tests:0,refresh:0,payload:null,renders:0};
    const state={connected:true,port:'COM7',info:{deviceId:'1001'}};
    const ctx=vm.createContext({window:{location:{search:activeStudy?'?thermal-study=1':''}},URLSearchParams,
      active:'gld',settingsOpened:false,reviewStep:0,initialFirmwareRequired:false,
      overview:{devices:{gld:{port:'COM7'}}},devices:{gld:{label:'GLD'}},
      $:()=>({value:'COM7'}),show(){},render(){calls.renders++},rememberTargetChReadback(){},
      refresh:async()=>{calls.refresh++},testDevice:async()=>{calls.tests++},
      api:async(_path,payload)=>{calls.payload=payload;return {...state}},
      requestFirmwareUploadOptions:async()=>({model:'gld4_thermal_study',resetNvs:false,benchConfirmed:true}),
      runFirmwareUpload:async()=>({readback:{...state}}),isPendingHotspotUpload:()=>false});
    for(const signature of ['function isThermalStudyView(', 'async function connectDevice(', 'async function manualFirmwareUpload(']) {
      const a=source.indexOf(signature), b=source.indexOf('\n}',a); assert(a>=0&&b>a); vm.runInContext(source.slice(a,b+2),ctx);
    }
    await ctx.connectDevice();
    assert.equal(calls.tests,activeStudy?0:1,'study connect skips automatic Test Device');
    assert.equal(calls.refresh,activeStudy?0:1,'study reuses fresh identity');
    assert.equal(calls.payload.thermalStudy,activeStudy?true:undefined);
    if(activeStudy){assert.equal(ctx.reviewStep,2);assert.equal(ctx.overview.devices.gld.info.deviceId,'1001')}
    await ctx.manualFirmwareUpload();
    assert.equal(calls.tests,activeStudy?0:2,'study upload skips automatic Test Device');
    assert.equal(calls.refresh,activeStudy?0:2,'study reuses backend verified readback');
  }
  assert(source.includes('$("testUploadFirmwareBtn").disabled = !identified;'),'identified board enables upload button');
  console.log('Thermal study UI: hidden by default, app-only and NVS preserved.');
})().catch(error=>{console.error(error);process.exitCode=1});
