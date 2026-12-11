import fs from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
const base='http://127.0.0.1:5174', env='gld_atex_model_1_running_dataset_candidate', expected='565a3d62eaab67a40a4ef3580e7379b7dd3993f513e452fb71cfe3e7b1ef441d';
async function req(path,token,body,timeout=10000){const r=await fetch(base+path,{method:body?'POST':'GET',headers:{...(token?{'X-GLD-Bridge-Token':token}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(timeout)});const j=await r.json();if(!r.ok)throw Error(`${path}: ${JSON.stringify(j)}`);return j}
const token=(await req('/api/health')).csrfToken, serial=await req('/api/serial/status?slot=1',token);
if(!serial.connected||serial.port.toUpperCase()!=='COM3'||!serial.telemetryStream)throw Error('COM3 tidak terhubung');
let cursor=(await req('/api/serial/recent?slot=1&after=0',token)).sequence;await req('/api/serial/write',token,{slot:1,line:'GET_STATUS'});await sleep(2500);
let recent=await req(`/api/serial/recent?slot=1&after=${cursor}`,token);const statusLine=(recent.lines||[]).map(x=>x.line).filter(x=>x.startsWith('GLD_STATUS_JSON ')).at(-1);if(!statusLine)throw Error('Tidak ada status GLD terbaru');const status=JSON.parse(statusLine.slice(16));
if(status.deviceId!=='1001'||status.power?.externalPower!==true||status.dataset?.state!=='idle')throw Error('Identitas, daya atau dataset tidak sesuai');
console.log(`BEFORE id=${status.deviceId} mode=${status.mode} profile=${status.model?.activeNullingProfileId} dataset=${status.dataset?.state}`);
const pkg=await req(`/api/firmware/package?env=${env}`,token);if(pkg.gld4BenchEvidence?.sha256!==expected||pkg.manifest.flashFiles[0].sha256!==expected)throw Error('Hash paket Hub tidak sesuai');
console.log('UPLOADING COM3 GLD4 Model 1; NVS dipertahankan');
const result=await req('/api/firmware/upload',token,{env,port:'COM3',targetDeviceId:'',resetNvs:false,benchConfirmed:true,expectedTelemetryStream:serial.telemetryStream,manifest:pkg.manifest,packageFiles:pkg.packageFiles,slot:1},750000);
fs.writeFileSync(new URL('./upload-seq-runobserve-result.json',import.meta.url),JSON.stringify(result,null,2));console.log(JSON.stringify(result));if(!result.ok||result.nvsReset!==false)throw Error('Upload tidak dapat diverifikasi');
