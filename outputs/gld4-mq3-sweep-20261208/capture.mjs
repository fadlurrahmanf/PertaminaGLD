import fs from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
const base='http://127.0.0.1:5174';
const out=new URL('./sweep.log',import.meta.url);
async function req(path,token,body){const r=await fetch(base+path,{method:body?'POST':'GET',headers:{...(token?{'X-GLD-Bridge-Token':token}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(10000)});if(!r.ok)throw Error(`${path}: ${r.status}`);return r.json()}
const health=await req('/api/health');const token=health.csrfToken;
const status=await req('/api/serial/status?slot=1',token);
if(!status.connected||status.port.toUpperCase()!=='COM3')throw Error('COM3 tidak terhubung');
let cursor=(await req('/api/serial/recent?slot=1&after=0',token)).sequence;
const f=fs.createWriteStream(out,{flags:'wx'});let n=0;let last=-1;const started=Date.now();
await req('/api/serial/write',token,{slot:1,line:'RUN_FULLSCALE_SWEEP_JSON {"channel":2}'});
console.log('SWEEP_COMMAND_SENT');
try {while(Date.now()-started<3600000){const data=await req(`/api/serial/recent?slot=1&after=${cursor}`,token);for(const row of data.lines||[]){const line=row.line;if(line.includes('FULLSCALE_')){f.write(line+'\n');const m=line.match(/FULLSCALE_STEP ch=2 sensor=MQ3 code=(\d+)/);if(m){n++;last=Number(m[1]);if(n%100===0)console.log(`PROGRESS count=${n} code=${last} elapsed_s=${Math.round((Date.now()-started)/1000)}`)}if(/FULLSCALE_(START|DONE|BLOCKED|CANCELLED)|GLD_FULLSCALE_SWEEP_RESULT|GLD_CMD_ACK_JSON/.test(line))console.log(line);if(line.includes('GLD_FULLSCALE_SWEEP_RESULT=')){console.log(`CAPTURE_END count=${n} last=${last}`);f.end();process.exitCode=line.includes('=PASS')?0:2;await new Promise(r=>f.on('finish',r));process.exit() }if(line.includes('GLD_CMD_ACK_JSON')&&/"status":"(rejected|error|busy)"/.test(line)){f.end();process.exitCode=2;await new Promise(r=>f.on('finish',r));process.exit()}}}cursor=data.sequence;await sleep(400)}throw Error('Timeout tanpa completion; jangan mengulangi sweep otomatis')}catch(e){f.write(`CAPTURE_ERROR ${e.message}\n`);f.end();console.error(e);process.exitCode=2}
