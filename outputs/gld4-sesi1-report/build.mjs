import fs from 'node:fs/promises';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';

const dir='D:/Github/PertaminaGLD/outputs/gld4-sesi1-report';
const d=JSON.parse(await fs.readFile(`${dir}/data.json`,'utf8'));
const wb=Workbook.create();
const summary=wb.worksheets.add('Summary');
const graph=wb.worksheets.add('Grafik Rekaman');
const raw=wb.worksheets.add('Raw Sesi 1');
for(const s of [summary,graph,raw]) { s.showGridLines=false; }
summary.getRange('A1:H1').merge();
summary.getRange('A1').values=[['GLD4 — Pengujian pendinginan dan pemanasan']];
summary.getRange('A2:H2').merge();
summary.getRange('A2').values=[['Sesi pertama terhenti sebelum 2 jam; data disajikan sesuai rekaman yang tersedia.']];
summary.getRange('A4:B10').values=[
 ['Keterangan','Hasil'],['Pendinginan sensor OFF (menit)',(d.on-d.off)/60000],
 ['Sensor ON terekam (menit)',(d.rows.at(-1)[0]-d.on)/60000],
 ['Pembacaan SHT40 saat pendinginan',d.cold_count],['Sampel delapan MQ saat ON',d.on_count],
 ['Interval MQ','±0,5 detik'],['Kondisi','Sesi berakhir sebelum target 2 jam']];
summary.getRange('A12:H12').merge();
summary.getRange('A12').values=[['Waktu dimulai sejak sensor dimatikan. Nilai MQ kosong selama power sensor OFF.']];
summary.getRange('A13:H13').merge();
summary.getRange('A13').values=[['SHT40 mengukur suhu lokasi sensor, bukan suhu elemen pemanas MQ.']];
summary.getRange('A14:H14').merge();
summary.getRange('A14').values=[['Grafik MA memakai rata-rata bergerak 1 menit yang dihitung dari data sesi; jendela tetap.']];
summary.getRange('A1:H1').format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF',size:16}};
summary.getRange('A4:B4').format={fill:'#20778a',font:{bold:true,color:'#FFFFFF'}};
summary.getRange('A:A').format.columnWidth=42; summary.getRange('B:B').format.columnWidth=38;
summary.getRange('B5:B6').setNumberFormat('0.00');
summary.getRange('A2:H2').format.wrapText=true;
raw.getRangeByIndexes(0,0,1,d.headers.length).values=[d.headers];
for(let i=0;i<d.rows.length;i+=500) {const chunk=d.rows.slice(i,i+500); raw.getRangeByIndexes(i+1,0,chunk.length,d.headers.length).values=chunk;}
raw.getRangeByIndexes(0,0,1,d.headers.length).format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF'}};
raw.getRange('A:A').format.columnWidth=18;raw.getRange('B:B').format.columnWidth=23;raw.getRange('C:C').format.columnWidth=18;raw.getRange('D:D').format.columnWidth=30;
raw.getRange('E:AN').format.columnWidth=16;raw.getRange(`B2:B${d.rows.length+1}`).setNumberFormat('0.000');raw.getRange(`E2:P${d.rows.length+1}`).setNumberFormat('0.000000');raw.getRange(`AG2:AN${d.rows.length+1}`).setNumberFormat('0.000000');raw.freezePanes.freezeRows(1);
graph.getRange('A1:P1').merge();graph.getRange('A1').values=[['Grafik sesi pertama — pendinginan hingga pemanasan']];
graph.getRange('A2:P2').merge();graph.getRange('A2').values=[['Seluruh sampel asli; sumbu horizontal adalah menit sejak sensor dimatikan. MQ kosong selama pendinginan.']];
graph.getRange('A1:P1').format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF',size:15}};
const n=d.rows.length+1;
const make=(title,cols,start,end,ytitle)=>{
  const ranges=[raw.getRange(`B1:B${n}`),...cols.map(c=>raw.getRange(`${c}1:${c}${n}`))];
  const chart=graph.charts.add('scatter',ranges);chart.title=title;chart.setPosition(start,end);chart.titleTextStyle.typeface='Arial';chart.titleTextStyle.fontSize=13;
  chart.xAxis.title.text='Waktu sejak pendinginan (menit)';chart.yAxis.title.text=ytitle;
  const colors=['#f59e0b','#0891b2','#dc2626','#16a34a','#7c3aed','#ca8a04','#0f766e','#e11d48'];
  chart.series.items.forEach((s,i)=>{s.line={fill:colors[i%colors.length],style:'solid',width:1.4};});
  return chart;
};
make('Delapan sensor MQ (V)',['E','F','G','H','I','J','K','L'],'A4','Q23','Tegangan (V)');
make('Suhu SHT40 (°C)',['O'],'A25','Q43','Suhu (°C)');
make('Kelembapan relatif SHT40 (%)',['P'],'A45','Q63','RH (%)');
make('Delapan sensor MQ — rata-rata bergerak 1 menit (V)',['AG','AH','AI','AJ','AK','AL','AM','AN'],'A65','Q84','Tegangan (V)');
await fs.mkdir(dir,{recursive:true});
const out=await SpreadsheetFile.exportXlsx(wb); await out.save(`${dir}/GLD4_Sesi1_Pendinginan_Pemanasan_v2.xlsx`);
console.log('saved rows',d.rows.length,'charts',graph.charts.items.length);
try{const p=await wb.render({sheetName:'Summary',range:'A1:H14',scale:1,format:'png'});await fs.writeFile(`${dir}/summary-preview.png`,new Uint8Array(await p.arrayBuffer()));}catch(e){console.log('render summary error',String(e).slice(0,300));}
