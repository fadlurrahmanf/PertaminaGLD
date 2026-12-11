import fs from 'node:fs';import {setTimeout as sleep} from 'node:timers/promises';
const base='http://127.0.0.1:5174';
async function req(p,t,body){const r=await fetch(base+p,{method:body?'POST':'GET',headers:{...(t?{'X-GLD-Bridge-Token':t}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(10000)});const j=await r.json();if(!r.ok)throw Error(JSON.stringify(j));return j}
const token=(await req('/api/health')).csrfToken;let cursor=(await req('/api/serial/recent?slot=1&after=0',token)).sequence;
const f=fs.createWriteStream(new URL('./controller-retry.log',import.meta.url),{flags:'wx'});
const stamp=()=>new Date().toISOString();
async function command(line){f.write(`${stamp()} HOST ${line}\n`);await req('/api/serial/write',token,{slot:1,line})}
const t0=Date.now();let done=false,lastStatus=0;
console.log(stamp(),'HOST RETRY_NULLING');await command('RETRY_NULLING');
try{while(Date.now()-t0<14400000&&!done){await sleep(1000);
 if(Date.now()-lastStatus>20000){lastStatus=Date.now();await command('GET_STATUS')}
 const st=await req(`/api/serial/recent?slot=1&after=${cursor}`,token);cursor=st.sequence;
 for(const r of st.lines||[]){const l=r.line;f.write(`${stamp()} SERIAL ${r.sequence} ${l}\n`);
  if(l.startsWith('GLD_CMD_ACK_JSON ')&&l.includes('NULLING')){console.log(stamp(),l.slice(0,220))}
  else if(/^(GLD4_DAC_I2C|NULLING_(SEQ|SEQUENTIAL|NVS|AUTO|SERVICE_BLOCKED|SERVICE_START|SERVICE_DONE|ATTEMPT_DONE|CHANNEL_RETRY|CH_FAIL|RETRY|RUN=|RUNTIME_RESULT)|RUNTIME_DAC_VERIFY)/.test(l)){console.log(stamp(),l.slice(0,200));
   if(/NULLING_RUNTIME_RESULT=/.test(l)||l.includes('NULLING_RUN=BLOCKED'))done=true}}}
 console.log(done?'RUN_COMPLETE':'TIMEOUT')}finally{f.end()}
