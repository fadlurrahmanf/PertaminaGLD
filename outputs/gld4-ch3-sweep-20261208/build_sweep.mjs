import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';

const sourceDir = process.argv[2];
const outputPath = process.argv[3];
if (!sourceDir || !outputPath) throw Error('Usage: node build_sweep.mjs <source_dir> <output.xlsx>');
const log = await fs.readFile(path.join(sourceDir, 'sweep.log'), 'utf8');
let metadata = {};
try { metadata = JSON.parse(await fs.readFile(path.join(sourceDir, 'metadata.json'), 'utf8')); } catch {}
const re = /FULLSCALE_STEP\s+ch=2\s+sensor=MQ3\s+code=(\d+)\s+voltage=([-+\d.eE]+)\s+valid=([01])\s+write=([01])/g;
const records = new Map();
for (const m of log.matchAll(re)) {
  const code = Number(m[1]);
  if (code > 4095) continue;
  const entry = {code, voltage:Number(m[2]), valid:Number(m[3]), write:Number(m[4])};
  if (!records.has(code)) records.set(code, []);
  records.get(code).push(entry);
}
if (!records.size) throw Error('Tidak ada data sweep CH3 MQ3.');
const complete = /FULLSCALE_DONE\s+ch=2\s+sensor=MQ3/.test(log);
const rows = Array.from({length:4096}, (_,code) => {
  const matches=records.get(code)||[];
  return matches.length === 1 ? matches[0] : {code, voltage:null, valid:null, write:null, duplicate:matches.length>1};
});
const valid = r=>r.voltage!==null && Number.isFinite(r.voltage) && r.valid===1 && r.write===1;
const baselineRows=rows.slice(0,11);
const baseline = baselineRows.every(valid) ? baselineRows.reduce((s,r)=>s+r.voltage,0)/11 : null;
const configThreshold = Number(metadata.threshold_config_v);
if (!Number.isFinite(configThreshold) || configThreshold <= 0) throw Error('Threshold konfigurasi tidak tersedia di metadata.json.');
const threshold = baseline===null ? null : Math.max(Math.abs(baseline)*0.5,configThreshold);
const target = baseline===null ? null : Math.max(baseline,0)+threshold;
const missing=rows.filter(r=>r.voltage===null).length;
const duplicates=rows.filter(r=>r.duplicate).length;
const validCount=rows.filter(valid).length;
const invalidCount=rows.length-missing-validCount;
const start = (log.match(/FULLSCALE_START[^\r\n]*/)||[])[0]||'Tidak tercatat';
const done = (log.match(/FULLSCALE_DONE[^\r\n]*/)||[])[0]||'Tidak tercatat';
const wb=Workbook.create();
const overview=wb.worksheets.add('Ringkasan');
const details=wb.worksheets.add('Data sweep');
for (const s of [overview,details]) {
  s.showGridLines=false;
  s.getRange('A:A').format.columnWidth=2.83203125;
  s.getRange('B2:N2').format.borders={bottom:{style:'thin',color:'#9eb3c1'}};
  s.getRange('B2:N2').format.font={name:'Helvetica Neue',size:14,bold:true,color:'#233B50'};
  s.getRange('B3:N70').format.font={name:'Helvetica Neue',size:10,color:'#233B50'};
}
overview.getRange('B2').values=[['Sweep DAC GLD4 CH3 MQ3']];
overview.getRange('B3').values=[['Ringkasan']];
overview.getRange('B5:C17').values=[
  ['Hasil sweep',complete?'Perintah selesai':'Belum ada tanda selesai'],
  ['Titik terekam unik',4096-missing],['Titik valid (ADC dan tulis DAC)',validCount],
  ['Titik tidak valid',invalidCount],['Titik hilang / duplikat',missing],
  ['Estimasi baseline DAC 0–10 (V)',baseline],['Ambang konfigurasi (V)',configThreshold],
  ['Estimasi ambang efektif (V)',threshold],['Estimasi target (V)',target],
  ['Rentang kode DAC', '0–4095, langkah 1'],['Jeda / rata-rata', '5 ms / 6 sampel per titik'],
  ['Sumber baseline','Rata-rata titik 0–10 dari sweep ini'],
  ['Ketelitian log','Tegangan dicatat hingga 0,000001 V']
];
overview.getRange('B5:C5').format.fill='#DCE8EF';
overview.getRange('B5:C17').format.rowHeight=14;
overview.getRange('B10:C13').format.numberFormat='0.000000000';
overview.getRange('B19').values=[['Cara membaca hasil']];
overview.getRange('B19:H19').format.fill='#DCE8EF';
overview.getRange('B20').values=[['Valid: tulis DAC dan baca ADC dilaporkan berhasil. Ini belum membuktikan tegangan sudah stabil.']];
overview.getRange('B21').values=[['Di bawah ambang: kenaikan tegangan dari baseline belum mencapai ambang efektif; bukan bukti pasti sensor stabil.']];
overview.getRange('B22').values=[['Mencapai ambang: kenaikan dari baseline mencapai ambang efektif. Target memakai max(baseline, 0) + ambang.']];
overview.getRange('B23').values=[['DAC 0–50: ditolak sebagai hasil nulling oleh aturan paket baru; pengukuran ADC pada titik itu tetap dapat valid.']];
overview.getRange('B24').values=[['Sweep memakai firmware di board saat pengukuran. Kriteria DAC minimal 51 ditampilkan sebagai aturan paket baru.']];
overview.getRange('B25').values=[['Baseline dan target adalah estimasi dari sweep, 6 sampel per kode; baseline nulling aktual memakai 8 sampel per kode.']];
overview.getRange('B26').values=[['Sweep tunggal: tidak ada pengulangan atau uji waktu tahan, sehingga belum menetapkan toleransi stabilitas.']];
overview.getRange('B27').values=[['Grafik hanya menampilkan hasil pembacaan valid; data yang hilang atau gagal tercatat di Data sweep.']];
overview.getRange('B28').values=[['Ringkasan validitas menilai data yang tercatat, bukan keberhasilan nulling.']];
overview.getRange('B29').values=[['Jika titik baseline tidak lengkap atau tidak valid, baseline dan status terhadap ambang tidak dihitung.']];
overview.getRange('B30').values=[['Lolos awal: DAC minimal 51 dan tegangan mencapai target estimasi; belum membuktikan nulling berhasil.']];
overview.getRange('B:B').format.columnWidth=39;
overview.getRange('C:C').format.columnWidth=28;
for (const c of ['D','E','F','G','H','I','J','K','L','M','N']) overview.getRange(`${c}:${c}`).format.columnWidth=13;
overview.getRange('B20:N30').format.rowHeight=16;

details.getRange('B2').values=[['Data hasil sweep CH3 MQ3']];
details.getRange('B3').values=[['Data sweep']];
details.getRange('B5').values=[[`Sumber: sweep.log; GLD4 ID ${metadata.device_id||'tidak tercatat'}; port ${metadata.port||'tidak tercatat'}; profil awal ${metadata.nulling_profile_before??'tidak tercatat'}; DAC awal ${metadata.dac_before??'tidak tercatat'}`]];
details.getRange('B6').values=[[`Mulai: ${start}`]];
details.getRange('B7').values=[[`Selesai: ${done}`]];
details.getRange('B8').values=[['Data ADC 0 V dengan flag tidak valid disimpan sebagai data mentah, bukan nilai valid.']];
details.getRange('B9').values=[[`Perkiraan waktu: ${metadata.started_local||'tidak tercatat'} sampai ${metadata.finished_local||'tidak tercatat'}`]];
const headers=['DAC','Tegangan mentah (V)','ADC valid','Tulis DAC','Kualitas pengukuran','Selisih baseline (V)','Terhadap ambang','Aturan hasil nulling baru','Tegangan valid (V)','Baseline (V)','Target (V)','Terhadap target','Syarat awal hasil nulling'];
details.getRange('B10:N10').values=[headers];
details.getRange('B10:N10').format={fill:'#233B50',font:{name:'Helvetica Neue',size:10,bold:true,color:'#FFFFFF'},rowHeight:28,wrapText:true};
const data=rows.map(r=>{
  const ok=valid(r);
  const quality=r.duplicate?'Duplikat':r.voltage===null?'Tidak tercatat':ok?'Valid':'Tidak valid';
  const delta=ok&&baseline!==null?r.voltage-baseline:null;
  const region=!ok?'Tidak dapat dinilai':baseline===null?'Baseline tidak tersedia':delta>=threshold?'Mencapai ambang':'Di bawah ambang';
  const targetStatus=!ok?'Tidak dapat dinilai':target===null?'Target tidak tersedia':r.voltage>=target?'Mencapai target':'Di bawah target';
  const initialStatus=!ok||target===null?'Tidak dapat dinilai':r.code<=50?'Ditolak: DAC 0–50':r.voltage>=target?'Lolos awal, perlu verifikasi':'Belum mencapai target';
  return [r.code,r.voltage,r.valid,r.write,quality,delta,region,r.code<=50?'Ditolak sebagai hasil':'Perlu verifikasi lain',ok?r.voltage:null,baseline,target,targetStatus,initialStatus];
});
details.getRange('B11:N4106').values=data;
details.getRange('B11:N4106').format.font={name:'Helvetica Neue',size:10,color:'#233B50'};
details.getRange('B11:N4106').format.rowHeight=14;
details.getRange('C11:C4106').format.numberFormat='0.000000';
details.getRange('G11:G4106').format.numberFormat='0.000000000';
details.getRange('J11:L4106').format.numberFormat='0.000000000';
details.getRange('B:B').format.columnWidth=10;
details.getRange('C:C').format.columnWidth=22;
details.getRange('D:E').format.columnWidth=14;
details.getRange('F:F').format.columnWidth=23;
details.getRange('G:G').format.columnWidth=24;
details.getRange('H:H').format.columnWidth=23;
details.getRange('I:I').format.columnWidth=26;
details.getRange('J:L').format.columnWidth=19;
details.getRange('M:M').format.columnWidth=22;
details.getRange('N:N').format.columnWidth=28;
details.freezePanes.freezeRows(10);
const chart=overview.charts.add('scatter',{});
for (const [name,col,color] of [['Tegangan valid','J','#233B50'],['Baseline','K','#336B87'],['Target','L','#B55734']]) {
 const s=chart.series.add(name); s.categoryFormula="'Data sweep'!$B$11:$B$4106"; s.formula=`'Data sweep'!$${col}$11:$${col}$4106`; s.line={fill:color,style:name==='Tegangan valid'?'solid':'dashed',width:2};
}
for (let i=0; i<3; i++) chart.applySeriesStyle(i,{marker:{symbol:'dot',size:2}});
chart.title='Tegangan terhadap DAC';
chart.titleTextStyle.typeface='Helvetica Neue';
chart.titleTextStyle.fontSize=12;
chart.legend={position:'top',textStyle:{typeface:'Helvetica Neue',fontSize:10}};
chart.xAxis.title.text='Kode DAC';
chart.yAxis.title.text='Tegangan (V)';
chart.yAxis.numberFormatCode='0.000';
chart.yAxis.numberFormatSourceLinked=false;
chart.setPosition('E5','N18');
const zoom=overview.charts.add('scatter',{});
for (const [name,col,color] of [['Tegangan valid','J','#233B50'],['Baseline','K','#336B87'],['Target','L','#B55734']]) {
 const s=zoom.series.add(name); s.categoryFormula="'Data sweep'!$B$11:$B$1111"; s.formula=`'Data sweep'!$${col}$11:$${col}$1111`; s.line={fill:color,style:name==='Tegangan valid'?'solid':'dashed',width:2};
}
for (let i=0; i<3; i++) zoom.applySeriesStyle(i,{marker:{symbol:'dot',size:2}});
zoom.title='Detail baseline dan target: DAC 0–1100';
zoom.titleTextStyle.typeface='Helvetica Neue';
zoom.titleTextStyle.fontSize=12;
zoom.legend={position:'top',textStyle:{typeface:'Helvetica Neue',fontSize:10}};
zoom.xAxis.title.text='Kode DAC';
zoom.yAxis={min:-0.003,max:0.01,numberFormatCode:'0.000',numberFormatSourceLinked:false};
zoom.yAxis.title.text='Tegangan (V)';
zoom.setPosition('B32','N48');
wb.recalculate();
await fs.mkdir(path.dirname(outputPath),{recursive:true});
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save(outputPath);
try {
 const p=await wb.render({sheetName:'Ringkasan',range:'A1:N48',scale:1,format:'png'});
 await fs.writeFile(path.join(path.dirname(outputPath),'ringkasan-preview.png'),new Uint8Array(await p.arrayBuffer()));
 const p2=await wb.render({sheetName:'Data sweep',range:'A1:N25',scale:1,format:'png'});
 await fs.writeFile(path.join(path.dirname(outputPath),'data-preview.png'),new Uint8Array(await p2.arrayBuffer()));
} catch(e) { console.error('Render error:',e.message); }
console.log(JSON.stringify({complete,unique:4096-missing,valid:validCount,invalid:invalidCount,missing,duplicates,baseline,configThreshold,threshold,target,metadata},null,2));
