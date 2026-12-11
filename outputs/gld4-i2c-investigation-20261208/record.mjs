import fs from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
const base='http://127.0.0.1:5174';
async function req(p,t){const r=await fetch(base+p,{headers:{'X-GLD-Bridge-Token':t},signal:AbortSignal.timeout(10000)});const j=await r.json();if(!r.ok)throw Error(p+JSON.stringify(j));return j}
const t=(await (await fetch(base+'/api/health')).json()).csrfToken;
const s=await req('/api/serial/status?slot=1',t);if(!s.connected)throw Error('serial tidak terhubung');
let cursor=(await req('/api/serial/recent?slot=1&after=0',t)).sequence;
const f=fs.createWriteStream(new URL('./nulling-diag.log',import.meta.url),{flags:'a'});
console.log('RECORDING passive; tidak mengirim perintah');
const start=Date.now();let doneAt=0;
while(Date.now()-start<2400000){await sleep(250);
 let st;try{st=await req(`/api/serial/recent?slot=1&after=${cursor}`,t)}catch(e){f.write(new Date().toISOString()+' HUB_ERROR '+e.message+'\n');console.log('HUB_ERROR',e.message);await sleep(1000);continue}
 cursor=st.sequence;
 for(const r of st.lines||[]){f.write(`${new Date().toISOString()} ${r.sequence} ${r.line}\n`);
  if(/^(GLD4_DAC_I2C|NULLING_(SERVICE_START|CH_FAIL|CH_DONE|CONFIRM|SERVICE_DONE|RUNTIME_RESULT|MCP_PREFLIGHT)|GLD2_ROOT_I2C|GLD4_NULLING_START|rst:|E \()/.test(r.line))console.log(r.line.slice(0,260));
  if(/NULLING_RUNTIME_RESULT=/.test(r.line)&&!doneAt)doneAt=Date.now()}
 if(doneAt&&Date.now()-doneAt>8000)break}
f.end();console.log('RECORDING_DONE',doneAt?'nulling selesai':'timeout')
