import fs from 'node:fs';import {setTimeout as sleep} from 'node:timers/promises';
const base='http://127.0.0.1:5174';
async function req(p,t,body){const r=await fetch(base+p,{method:body?'POST':'GET',headers:{...(t?{'X-GLD-Bridge-Token':t}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(10000)});const j=await r.json();if(!r.ok)throw Error(JSON.stringify(j));return j}
const token=(await req('/api/health')).csrfToken;
const f=fs.createWriteStream(new URL('./sweep-mq5-d.log',import.meta.url),{flags:'wx'});
const stamp=()=>new Date().toISOString();
async function reconnect(){try{await req('/api/serial/connect',token,{slot:1,port:'COM3',baud:115200})}catch{}}
async function command(line){f.write(`${stamp()} HOST ${line}\n`);try{await req('/api/serial/write',token,{slot:1,line})}catch(e){await reconnect();await req('/api/serial/write',token,{slot:1,line})}}
let cursor=(await req('/api/serial/recent?slot=1&after=0',token)).sequence;
async function drain(onLine){const st=await req(`/api/serial/recent?slot=1&after=${cursor}`,token);cursor=st.sequence;for(const r of st.lines||[]){f.write(`${stamp()} SERIAL ${r.sequence} ${r.line}\n`);onLine(r.line)}}
const CH=3,SWEEPS=3;
for(let n=1;n<=SWEEPS;n++){
  let state='start',lastCode=0,bad=0,good=0,panic=false;const ts=Date.now();
  await command(`RUN_FULLSCALE_SWEEP_JSON {"channel":${CH}}`);console.log(stamp(),'sweep',n,'start');
  let lastPrint=0;
  while(Date.now()-ts<1500000){await sleep(2000);try{await drain(l=>{
    const m=l.match(/FULLSCALE_STEP ch=\d+ sensor=\w+ code=(\d+) .* write=(\d)/);if(m){lastCode=+m[1];if(m[2]==='1')good++;else bad++}
    if(l.startsWith('GLD_FULLSCALE_SWEEP_RESULT=')||l.startsWith('FULLSCALE_BLOCKED'))state='done:'+l;
    if(l.includes('Guru Meditation'))panic=true;
    if(l.includes('"status":"busy"'))state='refused:'+l.slice(0,100)})}catch{await reconnect()}
    if(state!=='start'||panic)break;
    if(bad>20){console.log(stamp(),'WRITE_FAILING bad',bad,'code',lastCode);state='write_failing';break}
    if(Date.now()-lastPrint>120000){lastPrint=Date.now();console.log(stamp(),'sweep',n,'code',lastCode,'good',good,'bad',bad)}}
  console.log(stamp(),'sweep',n,state,'panic',panic,'lastCode',lastCode,'good',good,'bad',bad,'sec',Math.round((Date.now()-ts)/1000));
  if(!state.startsWith('done:')||!/PASS/.test(state))break;
}
console.log('RUN_COMPLETE');f.end();
