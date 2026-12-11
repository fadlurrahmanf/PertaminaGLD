import fs from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
const base='http://127.0.0.1:5174';
const runs=JSON.parse(process.argv[2]);           // [{name,cfg}]
const logName=process.argv[3]||'stress.log';
const f=fs.createWriteStream(new URL('./'+logName,import.meta.url),{flags:'a'});
const rec=(s)=>f.write(`${new Date().toISOString()} ${s}\n`);
async function req(p,body){const t=(await (await fetch(base+'/api/health')).json()).csrfToken;
 const r=await fetch(base+p,{method:body?'POST':'GET',headers:{'X-GLD-Bridge-Token':t,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(10000)});
 const j=await r.json();if(!r.ok)throw Error(p+JSON.stringify(j));return j}
let cursor=(await req('/api/serial/recent?slot=1&after=0')).sequence;
async function pump(handler){const st=await req(`/api/serial/recent?slot=1&after=${cursor}`);cursor=st.sequence;
 for(const r of st.lines||[]){const l=r.line;
  if(!/^GLD_(TELEMETRY|STATUS|24V_CYCLE)/.test(l)||0)rec(`${r.sequence} ${l}`);
  handler&&handler(l)}}
async function send(line){rec('HOST '+line);await req('/api/serial/write',{slot:1,line})}
async function waitReady(maxMs=300000){const t0=Date.now();let last=0;
 let ok=false,info='';
 while(Date.now()-t0<maxMs&&!ok){await send('GET_STATUS');await sleep(1100);
  await pump(l=>{if(!l.startsWith('GLD_STATUS_JSON '))return;let d;try{d=JSON.parse(l.slice(16))}catch{return}
   const s=d.telemetry?.stability,n=(s?.channels||[]).filter(c=>c.state==='stabil').length;
   info=`mode=${d.mode} up=${d.uptimeMs} stable=${n} tca=${d.environment?.tca9548a?.detected} mask=${d.sensorPower?.outputMask}`;
   if(d.mode==='inference'&&s?.ready===true&&n===8&&d.telemetry?.valid===true&&d.sensorPower?.outputMask===255&&d.environment?.tca9548a?.detected===true)ok=true});
  if(Date.now()-last>30000){console.log('WAIT',info);last=Date.now()}}
 if(!ok)throw Error('Board tidak siap: '+info);return info}
const results=[];
for(const run of runs){
 try{
  console.log('READY',run.name,await waitReady());
  let res=null,ack=null;await send('RUN_I2C_STRESS_JSON '+JSON.stringify(run.cfg));
  const t0=Date.now();
  while(Date.now()-t0<220000&&!res){await sleep(500);await pump(l=>{
   if(l.startsWith('GLD_CMD_ACK_JSON ')&&l.includes('RUN_I2C_STRESS'))ack=l;
   if(/^(GLD4_I2C_STRESS|GLD4_DAC_I2C)/.test(l))console.log(l.slice(0,260));
   if(l.startsWith('GLD4_I2C_STRESS_RESULT='))res=l})}
  console.log('ACK',ack?.slice(0,200));
  results.push({run:run.name,result:res});console.log('RESULT',run.name,res);
  if(!res||res.includes('=FAIL')){console.log('STOP: kegagalan/timeout; menunggu keputusan');break}
  if(run!==runs.at(-1)){await send('RESTART');await sleep(8000);await pump()}
 }catch(e){console.log('ERROR',run.name,e.message);results.push({run:run.name,error:e.message});break}}
f.end();console.log('DONE',JSON.stringify(results));
