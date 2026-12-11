import fs from 'node:fs';import {setTimeout as sleep} from 'node:timers/promises';
const base='http://127.0.0.1:5174';
async function req(p,t,body){const r=await fetch(base+p,{method:body?'POST':'GET',headers:{...(t?{'X-GLD-Bridge-Token':t}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(10000)});const j=await r.json();if(!r.ok)throw Error(JSON.stringify(j));return j}
const token=(await req('/api/health')).csrfToken;
const f=fs.createWriteStream(new URL('./sweep-mq5-c.log',import.meta.url),{flags:'wx'});
const stamp=()=>new Date().toISOString();
async function reconnect(){try{await req('/api/serial/connect',token,{slot:1,port:'COM3',baud:115200})}catch{}}
async function command(line){f.write(`${stamp()} HOST ${line}\n`);try{await req('/api/serial/write',token,{slot:1,line})}catch(e){await reconnect();await req('/api/serial/write',token,{slot:1,line})}}
let cursor=(await req('/api/serial/recent?slot=1&after=0',token)).sequence;
async function drain(onLine){const st=await req(`/api/serial/recent?slot=1&after=${cursor}`,token);cursor=st.sequence;for(const r of st.lines||[]){f.write(`${stamp()} SERIAL ${r.sequence} ${r.line}\n`);onLine(r.line)}}
const CH=3,CYCLES=6,STOP_CODE=900,GAP=60000;
for(let n=1;n<=CYCLES;n++){
  let state='start',cancelled=false,lastCode=0;const ts=Date.now();
  await command(`RUN_FULLSCALE_SWEEP_JSON {"channel":${CH}}`);console.log(stamp(),'cycle',n,'start');
  while(Date.now()-ts<900000){await sleep(1500);try{await drain(l=>{
    const m=l.match(/FULLSCALE_STEP ch=\d+ sensor=\w+ code=(\d+)/);if(m)lastCode=+m[1];
    if(l.startsWith('GLD_FULLSCALE_SWEEP_RESULT=')||l.startsWith('FULLSCALE_BLOCKED'))state='done:'+l;
    if(l.includes('"status":"busy"')||l.includes('"status":"rejected"')&&l.includes('SWEEP'))state='refused:'+l.slice(0,120)});}catch{await reconnect()}
    if(state!=='start'&&state!=='cancelling')break;
    if(lastCode>=STOP_CODE&&state==='start'){await command('CANCEL_FULLSCALE_SWEEP');state='cancelling'}}
  console.log(stamp(),'cycle',n,state,'lastCode',lastCode,'sec',Math.round((Date.now()-ts)/1000));
  if(state.startsWith('refused')||state==='start')break;
  await sleep(GAP);
}
console.log('RUN_COMPLETE');f.end();
