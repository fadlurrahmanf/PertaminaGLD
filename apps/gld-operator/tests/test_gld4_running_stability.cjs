const assert = require('node:assert/strict');
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const source = fs.readFileSync(path.join(__dirname, '../js/chart.js'), 'utf8')
  .replace(/^import .*;\r?\n/gm, '').replace(/^export /gm, '');
function el() { return { children: [], textContent: '', className: '', style: {setProperty(){}},
  classList: {add(){}}, get firstChild(){return this.children[0]}, append(...children){this.children.push(...children)}, replaceChildren(...children){this.children=[...children]} }; }
const body=el(), now=1_000_000;
const entry={state:'stabil',spanV:0.0001,trendVPerMin:0.00001,direction:'+',directionDurationMs:2000};
const stability={available:true,fresh:true,ageMs:100,ready:true,sampleCount:5,channels:Array.from({length:8},()=>({...entry}))};
const state={connected:true,info:{boardProfile:'GLD ATEX MotherBoardGLDVer2',deviceId:'1001'},
  status:{deviceId:'1001',_operatorReceivedMs:now,telemetry:{valid:true,sensorVoltage:Array(8).fill(.1),sensorStatus:Array(8).fill(0),stability}}, history:[], hiddenSensorChartChannels:new Set()};
const ctx=vm.createContext({state,elements:{rangeSelect:{value:'60'}},CHART_COLORS:Array(8).fill('#000'),
  SENSOR_NAMES:['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2'], $:()=>body, document:{createElement:el},
  Date:class extends Date {static now(){return now;}}});
vm.runInContext(source+'\nthis.readStability=gld4FirmwareStability; this.renderTable=renderRunningAnalysisTable;',ctx);
assert.equal(ctx.readStability(0,now).text,'Stabil');
stability.saturatedMask=1; assert.equal(ctx.readStability(0,now).text,'Menunggu · ADC jenuh'); stability.saturatedMask=0;
stability.adcErrorMask=1; assert.equal(ctx.readStability(0,now).text,'Menunggu · ADC tidak valid'); stability.adcErrorMask=0;
assert.equal(ctx.readStability(0,now+3001).text,'Menunggu');
stability.ageMs=3001; assert.equal(ctx.readStability(0,now).text,'Menunggu'); stability.ageMs=100;
stability.sampleCount=4; assert.equal(ctx.readStability(0,now).text,'Menunggu'); stability.sampleCount=5;
stability.channels[0].direction=null; assert.equal(ctx.readStability(0,now).text,'Menunggu'); stability.channels[0].direction='+';
stability.channels[0].directionDurationMs=null; assert.equal(ctx.readStability(0,now).text,'Menunggu'); stability.channels[0].directionDurationMs=2000;
state.status.telemetry.sensorVoltage[0]=null; assert.equal(ctx.readStability(0,now).text,'Menunggu'); state.status.telemetry.sensorVoltage[0]=.1;
state.status.telemetry.sensorStatus[0]=2; assert.equal(ctx.readStability(0,now).text,'Menunggu'); state.status.telemetry.sensorStatus[0]=0;
stability.channels[0].state='bergerak'; assert.equal(ctx.readStability(0,now).text,'Menaik');
stability.channels[0].direction='-'; assert.equal(ctx.readStability(0,now).text,'Menurun');
stability.channels[0].direction='='; assert.equal(ctx.readStability(0,now).text,'Menunggu');
stability.channels[0].direction='+';
stability.channels[0].state='menunggu'; assert.equal(ctx.readStability(0,now).text,'Menunggu');
stability.channels[0].state='stabil'; state.status.deviceId='1002'; assert.equal(ctx.readStability(0,now).text,'Menunggu');
state.status.deviceId='1001'; state.connected=false; assert.equal(ctx.readStability(0,now).text,'Menunggu'); state.connected=true;
ctx.renderTable(); assert.equal(body.children.length,8); assert.equal(body.children[0].children[8].textContent,'Stabil');
assert.equal(body.children[0].children[8].className,'gld4-status gld4-status-stable');
stability.channels[0].state='bergerak'; stability.channels[0].direction='+'; ctx.renderTable();
assert.equal(body.children[0].children[8].className,'gld4-status gld4-status-up');
stability.channels[0].direction='-'; ctx.renderTable();
assert.equal(body.children[0].children[8].className,'gld4-status gld4-status-down');
stability.channels[0].state='menunggu'; ctx.renderTable();
assert.equal(body.children[0].children[8].className,'gld4-status gld4-status-collecting');
stability.channels[0].state='stabil'; stability.channels[0].direction='+'; ctx.renderTable();
assert.equal(body.children[0].children[4].textContent,'+', 'direction must come from firmware');
assert.equal(body.children[0].children[5].textContent,'02s', 'duration must come from firmware');
state.history=[{ts:now-100,mode:'inference',sensorVoltage:[null],sensorGain:[64],sensorStatus:[0],featureOrder:[]}];
ctx.renderTable(); assert.equal(body.children[0].children[1].textContent,'-', 'null is not zero volts');
state.history[0].sensorVoltage=[0.123]; state.history[0].sensorStatus=[2];
ctx.renderTable(); assert.equal(body.children[0].children[1].textContent,'-', 'invalid ADS status is not a reading');
state.history[0].sensorStatus=[0]; state.history[0].ts=now-5000;
ctx.renderTable(); assert.equal(body.children[0].children[1].textContent,'-', 'stale readings are not current');
state.history[0].ts=now-100; ctx.renderTable(); assert.equal(body.children[0].children[1].textContent,'0.123000 V');
state.history=[];
state.status.telemetry.stability=null; ctx.renderTable(); assert.equal(body.children[0].children[8].textContent,'Menunggu');
// Protected GLD1 path keeps the old empty-table behaviour.
state.info.boardProfile='GLD1'; ctx.renderTable(); assert.equal(body.children.length,1);
assert.equal(body.children[0].children[0].textContent,'Menunggu telemetri.');
console.log('PASS GLD4 firmware stability display, waiting, staleness and GLD1 isolation');
