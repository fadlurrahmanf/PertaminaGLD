const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../js/nulling.js'), 'utf8');
const start = source.indexOf('export async function requestFullNulling()');
const end = source.indexOf('\nfunction renderNullingLog()', start);
assert(start >= 0 && end > start);
const request = source.slice(start, end).replace('export async function', 'async function');

async function run({gld4, capability, rebootExpected}) {
  const prompts = [], logs = [];
  const elements = {nullingMeta:{textContent:''}};
  const state = {status:{alarmLatched:false}, info:{capabilities:{nullingNoReboot:capability}}};
  const ctx = vm.createContext({state, elements, isCurrentGld4:()=>gld4,
    showConfirm:async (message)=>{prompts.push(message);return true;},
    capturePreviousNullingProfile(){},
    sendCommandAndWaitAck:async (_, name)=> name === 'SET_MODE' ? {status:'ok',rebootExpected} : {status:'ok'},
    appendLog:line=>logs.push(line), showAlert:async message=>{throw Error(message)} });
  vm.runInContext(request+'\nthis.execute=requestFullNulling;',ctx);
  await ctx.execute();
  return {prompts,logs,elements};
}
(async()=>{
  const current = await run({gld4:true,capability:true,rebootExpected:false});
  assert.match(current.prompts[0], /tanpa restart/);
  assert.doesNotMatch(current.elements.nullingMeta.textContent, /akan restart/);
  assert.match(current.logs[0], /tanpa restart/);
  const legacy = await run({gld4:true,capability:undefined,rebootExpected:true});
  assert.match(legacy.prompts[0], /akan restart/);
  assert.match(legacy.elements.nullingMeta.textContent, /akan restart/);
  const gld1 = await run({gld4:false,capability:true,rebootExpected:true});
  assert.match(gld1.prompts[0], /akan restart/);
  assert.match(gld1.logs[0], /ESP will reboot/);
  console.log('PASS GLD4 no-reboot messaging and legacy/GLD1 restart');
})().catch(error=>{console.error(error);process.exitCode=1});
