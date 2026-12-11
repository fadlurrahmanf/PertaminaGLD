import fs from 'node:fs';import {setTimeout as sleep} from 'node:timers/promises';
const base='http://127.0.0.1:5174';
async function req(p,t,body){const r=await fetch(base+p,{method:body?'POST':'GET',headers:{...(t?{'X-GLD-Bridge-Token':t}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(10000)});const j=await r.json();if(!r.ok)throw Error(JSON.stringify(j));return j}
const token=(await req('/api/health')).csrfToken;
const f=fs.createWriteStream(new URL('./sweep-mq5.log',import.meta.url),{flags:'wx'});
const stamp=()=>new Date().toISOString();
async function reconnect(){try{await req('/api/serial/connect',token,{slot:1,port:'COM3',baud:115200})}catch{}}
async function command(line){f.write(`${stamp()} HOST ${line}\n`);try{await req('/api/serial/write',token,{slot:1,line})}catch(e){await reconnect();await req('/api/serial/write',token,{slot:1,line})}}
let cursor=(await req('/api/serial/recent?slot=1&after=0',token)).sequence;
async function drain(onLine){const st=await req(`/api/serial/recent?slot=1&after=${cursor}`,token);cursor=st.sequence;for(const r of st.lines||[]){f.write(`${stamp()} SERIAL ${r.sequence} ${r.line}\n`);onLine(r.line)}}
const CH=3, SWEEPS=3;
await command('RESTART');console.log(stamp(),'RESTART sent');
await sleep(15000);await reconnect();cursor=(await req('/api/serial/recent?slot=1&after=0',token)).sequence;
let booted=false,t0=Date.now();
while(!booted&&Date.now()-t0<120000){await command('GET_STATUS');await sleep(2000);try{await drain(l=>{if(l.startsWith('GLD_STATUS_JSON ')&&l.includes('"mode":"inference"'))booted=true})}catch{await reconnect()}}
console.log(stamp(),'booted',booted);
for(let n=1;n<=SWEEPS;n++){
  let result=null;const ts=Date.now();
  await command(`RUN_FULLSCALE_SWEEP_JSON {"channel":${CH}}`);console.log(stamp(),'sweep',n,'started');
  while(!result&&Date.now()-ts<1500000){await sleep(2000);try{await drain(l=>{if(l.startsWith('GLD_FULLSCALE_SWEEP_RESULT=')||l.startsWith('FULLSCALE_BLOCKED'))result=l;if(l.startsWith('GLD_CMD_ACK_JSON ')&&l.includes('FULLSCALE')&&!l.includes('"ok"'))result=l})}catch{await reconnect()}}
  console.log(stamp(),'sweep',n,'result',result,'sec',Math.round((Date.now()-ts)/1000));
  if(!result||!/PASS/.test(result))break;
}
console.log('RUN_COMPLETE');f.end();
