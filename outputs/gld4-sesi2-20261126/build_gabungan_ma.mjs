import fs from 'node:fs/promises';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const dir='D:/Github/PertaminaGLD/outputs/gld4-sesi2-20261126';
const d=JSON.parse(await fs.readFile(`${dir}/data_gabungan_ma.json`,'utf8'));
const analysis=JSON.parse(await fs.readFile(`${dir}/analisis_angka.json`,'utf8'));
const wb=Workbook.create();
const summary=wb.worksheets.add('Summary');
const g1=wb.worksheets.add('Grafik Sesi 1'),g2=wb.worksheets.add('Grafik Sesi 2');
const r1=wb.worksheets.add('Raw Sesi 1'),r2=wb.worksheets.add('Raw Sesi 2');
const h1=wb.worksheets.add('Data Grafik Sesi 1'),h2=wb.worksheets.add('Data Grafik Sesi 2');
for(const s of [summary,g1,g2,r1,r2,h1,h2])s.showGridLines=false;
summary.getRange('A1:F1').merge();summary.getRange('A1').values=[['GLD4 — Laporan pengujian sesi 1 dan sesi 2']];
summary.getRange('A2:F2').merge();summary.getRange('A2').values=[['Waktu masing-masing sesi dihitung dari awal pendinginannya sendiri.']];
summary.getRange('A4:C10').values=[['Keterangan','Sesi 1','Sesi 2'],['Pendinginan sensor OFF (menit)',(d.a.on-d.a.off)/60000,(d.b.on-d.b.off)/60000],['Rentang sensor ON (menit)',(d.a.rows.at(-1)[0]-d.a.on)/60000,(d.b.rows.at(-1)[0]-d.b.on)/60000],['Pembacaan SHT40 pendinginan',d.a.cold_count,d.b.cold_count],['Sampel delapan MQ',d.a.on_count,d.b.on_count],['Jeda terekam (menit)','Lihat catatan sesi 1',630.325/60],['Status','Berhenti sebelum target','Tidak lengkap: koneksi / buffer']];
summary.getRange('A12:F12').merge();summary.getRange('A12').values=[['Data sumber lengkap pada setiap tab Raw. Grafik mengambil cuplikan 5 detik.']];
summary.getRange('A13:F13').merge();summary.getRange('A13').values=[['Sesi 2 memiliki jeda 10 menit 30 detik dan berakhir lebih awal setelah buffer penuh.']];
summary.getRange('A1:F1').format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF',size:16}};summary.getRange('A4:C4').format={fill:'#20778a',font:{bold:true,color:'#FFFFFF'}};summary.getRange('A:A').format.columnWidth=37;summary.getRange('B:C').format.columnWidth=36;summary.getRange('B5:C6').setNumberFormat('0.00');
function table(sheet,headers,rows){sheet.getRangeByIndexes(0,0,1,headers.length).values=[headers];for(let i=0;i<rows.length;i+=500){const x=rows.slice(i,i+500);sheet.getRangeByIndexes(i+1,0,x.length,headers.length).values=x;}sheet.getRangeByIndexes(0,0,1,headers.length).format={fill:'#123946',font:{bold:true,color:'#FFFFFF'}};sheet.getRange('A:A').format.columnWidth=20;sheet.getRange('B:B').format.columnWidth=24;sheet.getRange('C:C').format.columnWidth=20;sheet.getRange('D:D').format.columnWidth=34;sheet.getRange('E:AN').format.columnWidth=15;sheet.freezePanes.freezeRows(1);}
table(r1,d.a.headers,d.a.rows);table(r2,d.b.headers,d.b.rows);
const names=['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2'];const h=['Menit',...names.map(x=>`${x} (V)`),'Suhu (°C)','RH (%)',...names.map(x=>`${x} MA 1 menit (V)`),'Suhu MA 1 menit (°C)','RH MA 1 menit (%)'];table(h1,h,d.ha);table(h2,h,d.hb);
const colors=['#f59e0b','#0891b2','#dc2626','#16a34a','#7c3aed','#ca8a04','#0f766e','#e11d48'];
function graphs(g,source,n,which){g.getRange('A1:P1').merge();g.getRange('A1').values=[[`Grafik sesi ${which} — pendinginan hingga pemanasan`]];g.getRange('A2:P2').merge();g.getRange('A2').values=[['Cuplikan 5 detik; waktu dihitung dari awal pendinginan sesi ini.']];g.getRange('A1:P1').format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF',size:15}};
const a=analysis[String(which)];g.getRange('S:S').format.columnWidth=26;g.getRange('T:X').format.columnWidth=15;
function mqTable(row,title,data){g.getRange(`S${row}:X${row}`).merge();g.getRange(`S${row}`).values=[[title]];g.getRange(`S${row}:X${row}`).format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF',size:11}};g.getRange(`S${row+1}:X${row+1}`).values=[['Sensor','Awal (V)','Akhir (V)','Min (V)','Maks (V)','Selisih (V)']];g.getRange(`S${row+1}:X${row+1}`).format={fill:'#20778a',font:{bold:true,color:'#FFFFFF'}};g.getRangeByIndexes(row+1,18,data.length,6).values=data;g.getRange(`T${row+2}:X${row+9}`).setNumberFormat('0.000000');}
function envTable(row,entry){const [label,awal,on,akhir,min,max,delta]=entry;g.getRange(`S${row}:T${row}`).merge();g.getRange(`S${row}`).values=[[`Analisis ${label}`]];g.getRange(`S${row}:T${row}`).format={fill:'#123946',font:{name:'Arial',bold:true,color:'#FFFFFF',size:11}};g.getRange(`S${row+1}:T${row+6}`).values=[['Awal pendinginan',awal],['Saat sensor ON',on],['Akhir rekaman',akhir],['Minimum',min],['Maksimum',max],['Selisih akhir − awal',delta]];g.getRange(`T${row+1}:T${row+6}`).setNumberFormat('0.00');}
mqTable(4,'Analisis sensor MQ',a.mq);envTable(25,a.env[0]);envTable(45,a.env[1]);mqTable(65,'Analisis MQ rata-rata 1 menit',a.ma);
g.getRange('S15:X16').merge();g.getRange('S15').values=[['Awal dan akhir adalah sampel pertama dan terakhir saat sensor ON. Semua statistik dihitung dari data lengkap.']];g.getRange('S15:X16').format.wrapText=true;
g.getRange('S76:X77').merge();g.getRange('S76').values=[['Rata-rata bergerak memakai jendela 1 menit; perhitungan diulang setelah jeda data.']];g.getRange('S76:X77').format.wrapText=true;
function make(title,cols,start,end,y){const c=g.charts.add('scatter',[source.getRange(`A1:A${n+1}`),...cols.map(k=>source.getRange(`${k}1:${k}${n+1}`))]);c.title=title;c.setPosition(start,end);c.titleTextStyle.typeface='Arial';c.titleTextStyle.fontSize=13;c.xAxis.title.text='Waktu sejak pendinginan (menit)';c.yAxis.title.text=y;c.series.items.forEach((s,i)=>{s.line={fill:colors[i%8],style:'solid',width:1.4}});}
make('Delapan sensor MQ (V)',['B','C','D','E','F','G','H','I'],'A4','Q23','Tegangan (V)');make('Suhu SHT40 (°C)',['J'],'A25','Q43','Suhu (°C)');make('Kelembapan relatif SHT40 (%)',['K'],'A45','Q63','RH (%)');make('MQ — rata-rata bergerak 1 menit (V)',['L','M','N','O','P','Q','R','S'],'A65','Q84','Tegangan (V)');make('Suhu — rata-rata bergerak 1 menit (°C)',['T'],'A85','Q103','Suhu (°C)');make('RH — rata-rata bergerak 1 menit (%)',['U'],'A105','Q123','RH (%)');}
graphs(g1,h1,d.ha.length,1);graphs(g2,h2,d.hb.length,2);wb.recalculate();
let out=await SpreadsheetFile.exportXlsx(wb);await out.save(`${dir}/GLD4_Gabungan_Sesi1_Sesi2_Moving_Average.xlsx`);console.log('saved combined',d.a.rows.length,d.b.rows.length,'charts',g1.charts.items.length+g2.charts.items.length);
try{let v=await wb.render({sheetName:'Summary',range:'A1:F13',scale:1,format:'png'});await fs.writeFile(`${dir}/ma-summary-preview.png`,new Uint8Array(await v.arrayBuffer()));}catch(e){console.log('render:',String(e));}
try{let v=await wb.render({sheetName:'Grafik Sesi 2',range:'R3:Y20',scale:1,format:'png'});await fs.writeFile(`${dir}/ma-analysis-preview.png`,new Uint8Array(await v.arrayBuffer()));}catch(e){console.log('render analysis:',String(e));}
