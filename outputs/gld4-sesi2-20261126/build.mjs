import fs from 'node:fs/promises';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const dir='D:/Github/PertaminaGLD/outputs/gld4-sesi2-20261126';
const d=JSON.parse(await fs.readFile(`${dir}/data_excel.json`,'utf8'));
const wb=Workbook.create();
const summary=wb.worksheets.add('Summary'),graph=wb.worksheets.add('Grafik Rekaman'),raw=wb.worksheets.add('Raw Sesi 2'),helper=wb.worksheets.add('Data Grafik');
for(const s of [summary,graph,raw,helper]) s.showGridLines=false;
summary.getRange('A1:H1').merge();summary.getRange('A1').values=[['GLD4 — Sesi 2 pendinginan dan pemanasan']];
summary.getRange('A2:H2').merge();summary.getRange('A2').values=[['Rekaman ditutup setelah gangguan Wi-Fi. Data yang tersedia dipertahankan.']];
summary.getRange('A4:B11').values=[['Keterangan','Hasil'],['Pendinginan sensor OFF (menit)',(d.on-d.off)/60000],['Rentang sensor ON (menit)',(d.rows.at(-1)[0]-d.on)/60000],['Pembacaan SHT40 pendinginan',d.cold_count],['Sampel delapan MQ saat ON',d.on_count],['Interval MQ','±0,5 detik'],['Jeda di tengah rekaman (menit)',630.325/60],['Kondisi','Tidak lengkap: buffer penuh dan koneksi terputus']];
summary.getRange('A13:H13').merge();summary.getRange('A13').values=[['Waktu dimulai saat sensor dimatikan. Nilai MQ kosong selama pendinginan.']];
summary.getRange('A14:H14').merge();summary.getRange('A14').values=[['Grafik menggunakan cuplikan setiap 5 detik; seluruh data tersedia pada Raw Sesi 2.']];
summary.getRange('A15:H15').merge();summary.getRange('A15').values=[['Titik pada jeda tidak tersedia. SHT40 mengukur suhu di lokasinya, bukan elemen pemanas MQ.']];
summary.getRange('A1:H1').format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF',size:16}}; summary.getRange('A4:B4').format={fill:'#20778a',font:{bold:true,color:'#FFFFFF'}};
summary.getRange('A:A').format.columnWidth=42;summary.getRange('B:B').format.columnWidth=49;summary.getRange('B5:B6').setNumberFormat('0.00');summary.getRange('B10').setNumberFormat('0.00');
raw.getRangeByIndexes(0,0,1,d.headers.length).values=[d.headers];
for(let i=0;i<d.rows.length;i+=500){let x=d.rows.slice(i,i+500);raw.getRangeByIndexes(i+1,0,x.length,d.headers.length).values=x;}
raw.getRangeByIndexes(0,0,1,d.headers.length).format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF'}};
raw.getRange('A:A').format.columnWidth=20;raw.getRange('B:B').format.columnWidth=23;raw.getRange('C:C').format.columnWidth=20;raw.getRange('D:D').format.columnWidth=36;raw.getRange('E:AF').format.columnWidth=16;raw.getRange(`B2:B${d.rows.length+1}`).setNumberFormat('0.000');raw.freezePanes.freezeRows(1);
const h=['Menit',...['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2'].map(x=>`${x} (V)`),'Suhu (°C)','RH (%)',...['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2'].map(x=>`${x} MA 1 menit (V)`)];
helper.getRangeByIndexes(0,0,1,h.length).values=[h];for(let i=0;i<d.chart.length;i+=500){let x=d.chart.slice(i,i+500);helper.getRangeByIndexes(i+1,0,x.length,h.length).values=x;}
helper.getRange('A:S').format.columnWidth=17;helper.freezePanes.freezeRows(1);helper.getRange('A1:S1').format={fill:'#123946',font:{bold:true,color:'#FFFFFF'}};
graph.getRange('A1:P1').merge();graph.getRange('A1').values=[['Grafik sesi kedua — pendinginan hingga pemanasan']];graph.getRange('A2:P2').merge();graph.getRange('A2').values=[['Cuplikan tiap 5 detik. Jeda data ditandai kosong; data lengkap ada pada Raw Sesi 2.']];graph.getRange('A1:P1').format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF',size:15}};
let n=d.chart.length+1;const colors=['#f59e0b','#0891b2','#dc2626','#16a34a','#7c3aed','#ca8a04','#0f766e','#e11d48'];
function make(title,cols,start,end,y){const c=graph.charts.add('scatter',[helper.getRange(`A1:A${n}`),...cols.map(k=>helper.getRange(`${k}1:${k}${n}`))]); c.title=title;c.setPosition(start,end);c.titleTextStyle.typeface='Arial';c.titleTextStyle.fontSize=13;c.xAxis.title.text='Waktu sejak pendinginan (menit)';c.yAxis.title.text=y;c.series.items.forEach((s,i)=>{s.line={fill:colors[i%colors.length],style:'solid',width:1.4}});}
make('Delapan sensor MQ (V)',['B','C','D','E','F','G','H','I'],'A4','Q23','Tegangan (V)');
make('Suhu SHT40 (°C)',['J'],'A25','Q43','Suhu (°C)');make('Kelembapan relatif SHT40 (%)',['K'],'A45','Q63','RH (%)');make('Delapan sensor MQ — rata-rata bergerak 1 menit (V)',['L','M','N','O','P','Q','R','S'],'A65','Q84','Tegangan (V)');
wb.recalculate();
const out=await SpreadsheetFile.exportXlsx(wb);await out.save(`${dir}/GLD4_Sesi2_Pendinginan_Pemanasan.xlsx`);
console.log('saved',d.rows.length,'rows',d.chart.length,'graph points',graph.charts.items.length,'charts');
try{let v=await wb.render({sheetName:'Summary',range:'A1:H15',scale:1,format:'png'});await fs.writeFile(`${dir}/summary-preview.png`,new Uint8Array(await v.arrayBuffer()));}catch(e){console.log('render:',String(e));}
