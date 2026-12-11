const pptxgen=require('pptxgenjs');
const p=new pptxgen(); p.layout='LAYOUT_WIDE'; // 13.33 x 7.5
const NAVY='14213D',ORG='E07A1F',LIGHT='F4F6F8',TXT='1F2937',MUT='6B7280',RED='B42318',GRN='1B7F4B';
const H='Cambria',B='Calibri';
function title(s,t){s.background={color:'FFFFFF'};s.addText(t,{x:0.6,y:0.35,w:12.1,h:0.9,fontFace:H,fontSize:26,valign:"middle",bold:true,color:NAVY,margin:0,isTextBox:true});}
let PG=0;function foot(s){PG++;s.addText('GLD4 — Laporan Nulling | '+PG,{x:0.6,y:7.0,w:12.1,h:0.3,fontFace:B,fontSize:10,color:MUT,margin:0,isTextBox:true});}
function bullets(s,items,o){s.addText(items.map((t,i)=>({text:t,options:{bullet:true,breakLine:i<items.length-1,paraSpaceAfter:10}})),Object.assign({x:0.6,y:1.5,w:12.1,h:5,fontFace:B,fontSize:20,color:TXT,valign:'top',margin:0,isTextBox:true},o||{}));}
function table(s,rows,o){const hdr=rows[0].map(c=>({text:c,options:{bold:true,color:'FFFFFF',fill:{color:NAVY}}}));
 s.addTable([hdr].concat(rows.slice(1).map(r=>r.map(c=>({text:c,options:{color:TXT}})))),Object.assign({fontFace:B,fontSize:14,border:{type:'solid',color:'C9CED6',pt:0.75},valign:'middle',margin:[3,6,3,6]},o));}
// 3
s=p.addSlide(); title(s,'Masalah awal dan keputusan'); foot(s);
table(s,[['Masalah (urutan kejadian)','Keputusan'],
['1. Nulling dengan 8 sensor menyala: TCA (0x71) berhenti merespons\n2. Diuji menulis ke MCP berulang kali, 1 sensor menyala: 100 kali tulis, aman\n3. Diuji lagi dengan 8 sensor menyala: TCA berhenti di tulisan ke-11 sampai ke-27','Nulling satu-satu: nyalakan satu rail, tunggu stabil (maks 10 menit), nulling, matikan, lanjut\nUrutan ch 0 sampai 7\nProfil disimpan hanya bila 8/8 berhasil']],
{x:0.6,y:1.6,w:12.1,colW:[6.4,5.7],rowH:[0.6,2.9],fontSize:18});
s.addText([{text:'Sebelum (8 rail ON): ',options:{bold:true,color:RED}},{text:'TCA gagal di semua uji stres, mulai penulisan ke-11 sampai ke-27',options:{color:TXT,breakLine:true,paraSpaceAfter:10}},{text:'Sesudah (satu-satu): ',options:{bold:true,color:GRN}},{text:'0 gangguan TCA/MCP selama nulling di 11 run',options:{color:TXT}}],{x:0.6,y:5.2,w:12.1,h:1.2,fontFace:B,fontSize:20,margin:0,valign:'top',isTextBox:true});
// === Timeline per run ===
const RUNS={"1": {"total": 234.2, "rows": [{"s": "MQ8", "fails": [], "p": 0.0, "st": 43.2, "ok": 51.3}, {"s": "MQ135", "fails": [], "p": 51.3, "st": 59.4, "ok": 75.5}, {"s": "MQ3", "fails": [], "p": 76.5, "st": 88.5, "ok": 97.6}, {"s": "MQ5", "fails": [], "p": 98.6, "st": 127.7, "ok": 135.7}, {"s": "MQ4", "fails": [], "p": 136.8, "st": 148.8, "ok": 159.9}, {"s": "MQ7", "fails": [], "p": 159.9, "st": 166.9, "ok": 175.9}, {"s": "MQ6", "fails": [], "p": 176.9, "st": 184.0, "ok": 193.0}, {"s": "MQ2", "fails": [223.1], "p": 194.0, "st": 208.1, "ok": 233.2}]}, "2": {"total": 226.2, "rows": [{"s": "MQ8", "fails": [], "p": 0.0, "st": 45.3, "ok": 53.3}, {"s": "MQ135", "fails": [], "p": 53.3, "st": 61.4, "ok": 73.4}, {"s": "MQ3", "fails": [], "p": 74.4, "st": 82.5, "ok": 90.5}, {"s": "MQ5", "fails": [119.7], "p": 91.5, "st": 103.6, "ok": 127.7}, {"s": "MQ4", "fails": [], "p": 128.7, "st": 140.8, "ok": 152.8}, {"s": "MQ7", "fails": [], "p": 153.8, "st": 160.9, "ok": 169.9}, {"s": "MQ6", "fails": [], "p": 169.9, "st": 177.9, "ok": 187.0}, {"s": "MQ2", "fails": [217.1], "p": 188.0, "st": 202.0, "ok": 226.2}]}, "3": {"total": 196.0, "rows": [{"s": "MQ8", "fails": [], "p": 0.0, "st": 8.0, "ok": 16.1}, {"s": "MQ135", "fails": [], "p": 17.1, "st": 24.1, "ok": 37.2}, {"s": "MQ3", "fails": [], "p": 38.2, "st": 53.3, "ok": 61.3}, {"s": "MQ5", "fails": [90.5], "p": 62.3, "st": 74.4, "ok": 99.5}, {"s": "MQ4", "fails": [], "p": 99.5, "st": 111.6, "ok": 121.6}, {"s": "MQ7", "fails": [], "p": 122.6, "st": 129.7, "ok": 138.7}, {"s": "MQ6", "fails": [], "p": 138.7, "st": 146.8, "ok": 155.8}, {"s": "MQ2", "fails": [186.0], "p": 156.8, "st": 169.9, "ok": 195.0}]}, "4": {"total": 229.3, "rows": [{"s": "MQ8", "fails": [], "p": 0.0, "st": 12.1, "ok": 21.1}, {"s": "MQ135", "fails": [], "p": 21.1, "st": 28.2, "ok": 43.2}, {"s": "MQ3", "fails": [], "p": 43.2, "st": 71.4, "ok": 79.5}, {"s": "MQ5", "fails": [108.6], "p": 80.5, "st": 93.5, "ok": 117.7}, {"s": "MQ4", "fails": [], "p": 118.7, "st": 130.7, "ok": 140.8}, {"s": "MQ7", "fails": [], "p": 140.8, "st": 147.8, "ok": 156.9}, {"s": "MQ6", "fails": [], "p": 157.9, "st": 165.9, "ok": 175.0}, {"s": "MQ2", "fails": [], "p": 175.0, "st": 220.2, "ok": 228.3}]}, "5": {"total": 235.8, "rows": [{"s": "MQ8", "fails": [], "p": 0.0, "st": 25.3, "ok": 33.4}, {"s": "MQ135", "fails": [], "p": 33.4, "st": 40.5, "ok": 54.7}, {"s": "MQ3", "fails": [], "p": 55.8, "st": 90.5, "ok": 98.6}, {"s": "MQ5", "fails": [126.0], "p": 99.6, "st": 110.8, "ok": 135.2}, {"s": "MQ4", "fails": [], "p": 136.2, "st": 146.3, "ok": 161.6}, {"s": "MQ7", "fails": [], "p": 161.6, "st": 168.7, "ok": 177.9}, {"s": "MQ6", "fails": [], "p": 177.9, "st": 187.1, "ok": 196.2}, {"s": "MQ2", "fails": [226.7], "p": 197.2, "st": 210.5, "ok": 235.8}]}, "6": {"total": 220.2, "rows": [{"s": "MQ8", "fails": [], "p": 0.0, "st": 22.3, "ok": 30.5}, {"s": "MQ135", "fails": [], "p": 30.5, "st": 37.6, "ok": 53.8}, {"s": "MQ3", "fails": [], "p": 53.8, "st": 76.1, "ok": 84.3}, {"s": "MQ5", "fails": [111.8], "p": 84.3, "st": 96.5, "ok": 120.9}, {"s": "MQ4", "fails": [], "p": 120.9, "st": 132.1, "ok": 145.3}, {"s": "MQ7", "fails": [], "p": 146.3, "st": 152.4, "ok": 161.5}, {"s": "MQ6", "fails": [], "p": 162.5, "st": 171.6, "ok": 180.7}, {"s": "MQ2", "fails": [211.1], "p": 181.7, "st": 195.9, "ok": 220.2}]}, "7": {"total": 211.9, "rows": [{"s": "MQ8", "fails": [], "p": 0.0, "st": 9.1, "ok": 17.3}, {"s": "MQ135", "fails": [], "p": 18.3, "st": 25.4, "ok": 37.6}, {"s": "MQ3", "fails": [], "p": 37.6, "st": 58.9, "ok": 67.0}, {"s": "MQ5", "fails": [], "p": 68.0, "st": 107.6, "ok": 116.8}, {"s": "MQ4", "fails": [], "p": 116.8, "st": 128.9, "ok": 140.0}, {"s": "MQ7", "fails": [], "p": 140.0, "st": 147.1, "ok": 156.2}, {"s": "MQ6", "fails": [], "p": 156.2, "st": 163.3, "ok": 172.4}, {"s": "MQ2", "fails": [202.8], "p": 172.4, "st": 186.6, "ok": 210.9}]}};
Object.keys(RUNS).forEach(k=>{const R=RUNS[k];
s=p.addSlide(); const TT=Math.round(R.total); title(s,'Urutan nulling per sensor (run '+k+', total '+Math.floor(TT/60)+' menit '+(TT%60)+' detik)'); foot(s);
const X0=1.7,SC=10.9/240,Y0=1.9,RH=0.52;
R.rows.forEach((r,i)=>{const y=Y0+i*RH; const st=r.st, ok=r.ok, f=r.fails.length?r.fails[0]:null; const start=(i===0)?0:r.p;
 s.addText(r.s,{x:0.6,y,w:1.0,h:0.4,fontFace:B,fontSize:14,bold:true,color:TXT,margin:0,valign:'middle',isTextBox:true});
 if(start>0) s.addShape(p.ShapeType.line,{x:X0,y:y+0.2,w:start*SC,h:0,line:{color:'9CA3AF',width:1,dashType:'dash'}});
 const seg=(a,b,col,t)=>{s.addShape(p.ShapeType.rect,{x:X0+a*SC,y:y+0.03,w:(b-a)*SC,h:0.34,fill:{color:col},line:{color:'FFFFFF',width:0.5}});
  s.addText(t,{x:X0+a*SC,y:y+0.03,w:(b-a)*SC,h:0.34,fontFace:B,fontSize:12,bold:true,color:'FFFFFF',align:'center',valign:'middle',margin:0,isTextBox:true});};
 seg(start,st,ORG,String(Math.round(st-start)));
 if(f){seg(st,f,RED,String(Math.round(f-st)));seg(f,ok,GRN,String(Math.round(ok-f)));}
 else seg(st,ok,GRN,String(Math.round(ok-st)));});
const AY=Y0+8*RH+0.05;
s.addShape(p.ShapeType.line,{x:X0,y:AY,w:10.9,h:0,line:{color:MUT,width:1}});
[0,60,120,180,240].forEach(t=>s.addText(String(t/60),{x:X0+t*SC-0.3,y:AY+0.05,w:0.6,h:0.25,fontFace:B,fontSize:11,color:MUT,align:'center',margin:0,isTextBox:true}));
s.addText('menit sejak nulling dimulai',{x:X0,y:AY+0.3,w:10.9,h:0.25,fontFace:B,fontSize:12,color:MUT,align:'center',margin:0,isTextBox:true});
[[ORG,'Pemanasan sampai stabil'],[GRN,'Nulling'],[RED,'Nulling gagal, diulang']].forEach((l,i)=>{const x=1.7+i*3.3;
 s.addShape(p.ShapeType.rect,{x,y:6.35,w:0.22,h:0.22,fill:{color:l[0]},line:{color:l[0]}});
 s.addText(l[1],{x:x+0.3,y:6.3,w:2.9,h:0.32,fontFace:B,fontSize:13,color:TXT,margin:0,valign:'middle',isTextBox:true});});
s.addText('Angka di batang = lama dalam detik (semua di bawah 1 menit). Garis putus = rail mati. MQ8 sudah menyala sejak Running. Skala sama di semua run (0 sampai 4 menit).',{x:0.6,y:6.65,w:12.1,h:0.3,fontFace:B,fontSize:12,color:MUT,margin:0,isTextBox:true});
});
// === Total waktu per run ===
s=p.addSlide(); title(s,'Total waktu nulling 8 sensor per run'); foot(s);
const fm=t=>Math.floor(t/60)+' menit '+(t%60)+' detik';
const TOT=Object.keys(RUNS).map(k=>Math.round(RUNS[k].total));
table(s,[['Run','Total waktu']].concat(TOT.map((t,i)=>[String(i+1),fm(t)])),{x:0.6,y:1.4,w:12.1,colW:[3.0,9.1],rowH:0.48,fontSize:16});
const mn=Math.min(...TOT),mx=Math.max(...TOT),av=Math.round(TOT.reduce((a,b)=>a+b,0)/TOT.length);
s.addText([{text:'Rentang waktu nulling: '+fm(mn)+' sampai '+fm(mx),options:{bold:true,color:NAVY,breakLine:true,paraSpaceAfter:6}},{text:'Tercepat run '+(TOT.indexOf(mn)+1)+', terlama run '+(TOT.indexOf(mx)+1)+'. Rata-rata '+fm(av)+'.',options:{color:TXT}}],{x:0.6,y:5.45,w:12.1,h:1.2,fontFace:B,fontSize:18,margin:0,valign:'top',isTextBox:true});
// === Rata-rata ===
s=p.addSlide(); title(s,'Rata-rata waktu per sensor (7 run)'); foot(s);
table(s,[['Sensor','Rata-rata pemanasan sampai stabil','Rata-rata nulling (termasuk ulang)']].concat([["MQ8", "23.6 s", "8.2 s"], ["MQ135", "7.4 s", "14.1 s"], ["MQ3", "20.2 s", "8.2 s"], ["MQ5", "18.5 s", "19.9 s"], ["MQ4", "11.7 s", "11.8 s"], ["MQ7", "6.9 s", "9.1 s"], ["MQ6", "8.1 s", "9.1 s"], ["MQ2", "18.3 s", "22.3 s"], ["Rata-rata semua", "14.3 s", "12.8 s"]]),{x:0.6,y:1.5,w:12.1,colW:[3.5,4.3,4.3],rowH:0.5,fontSize:15});
s.addText('Waktu nulling mencakup percobaan yang gagal lalu diulang otomatis (terjadi di MQ5 dan MQ2).',{x:0.6,y:6.4,w:12.1,h:0.4,fontFace:B,fontSize:13,color:MUT,margin:0,isTextBox:true});
// === Hasil per sensor ===
s=p.addSlide(); title(s,'Hasil nulling per sensor (profil 5)'); foot(s);
table(s,[['Sensor','Tunggu stabil','Nilai MCP','Baseline (mV) di MCP 0 sampai 10','Gain','Target (mV)','Hasil nulling (mV)'],
['MQ8','8 s','904','1,55','64','2,32','3,46'],['MQ135','7 s','516','1,21','64','1,92','2,25'],['MQ3','20 s','856','0,06','64','0,50','1,70'],['MQ5','39 s','746','1,29','64','1,95','2,08'],
['MQ4','11 s','914','2,08','64','3,13','3,91'],['MQ7','6 s','1047','3,48','64','5,22','6,23'],['MQ6','6 s','1043','0,86','64','1,29','1,84'],['MQ2','13 s','718','2,11','64','3,17','3,61']],
{x:0.6,y:1.5,w:12.1,colW:[1.3,1.6,1.5,3.0,1.1,1.7,1.9],rowH:0.43,fontSize:14});
s.addText([{text:'Target = baseline + margin',options:{bold:true,color:NAVY,breakLine:true}},{text:'Margin = terbesar dari: batas minimum, 50% baseline, 3 × kebisingan baseline',options:{color:TXT,breakLine:true}},{text:'Contoh MQ8: baseline 1,55, 50% = 0,77, margin 0,77, target = 1,55 + 0,77 = 2,32 mV',options:{color:TXT,breakLine:true}},{text:'Contoh MQ3: baseline 0,06, 50% = 0,03, 3 × kebisingan = 0,44, margin 0,44, target = 0,06 + 0,44 = 0,50 mV',options:{color:TXT,breakLine:true}},{text:'MQ2 gagal di percobaan pertama, lulus di percobaan ulang. Hasil nulling diukur dengan 1 sensor menyala, gain 64.',options:{color:MUT}}],{x:0.6,y:5.5,w:12.1,h:1.45,fontFace:B,fontSize:14,margin:0,valign:'top',isTextBox:true});
// === Warming MCP 0 vs dinaikkan ===
s=p.addSlide(); title(s,'Dugaan: "stabil" di MCP 0 belum tentu stabil'); foot(s);
const mins=[0,1,2,3,4,5,6,7,8,9,10], lab=mins.map(String), ex=m=>Math.exp(-m/3);
s.addChart(p.charts.LINE,[
 {name:'Warming di MCP yang sudah dinaikkan (terbaca)',labels:lab,values:mins.map(m=>+(200+60*ex(m)).toFixed(1))},
 {name:'Yang terbaca di MCP 0 (datar)',labels:lab,values:mins.map(()=>1.3)},
 {name:'Warming di MCP 0: sinyal asli (tidak terbaca)',labels:lab,values:mins.map(m=>+(-660+60*ex(m)).toFixed(1))}],
 {x:0.5,y:1.4,w:8.0,h:5.4,chartColors:['378ADD',NAVY,'85B7EB'],lineSize:3,lineDataSymbol:'none',
  showLegend:true,legendPos:'b',legendFontFace:B,legendFontSize:12,
  catAxisLabelPos:'low',catAxisLabelFontFace:B,catAxisLabelFontSize:12,valAxisLabelFontFace:B,valAxisLabelFontSize:11,
  showCatAxisTitle:true,catAxisTitle:'Waktu sejak sensor dinyalakan (menit)',catAxisTitleFontFace:B,catAxisTitleFontSize:14,catAxisTitleColor:TXT,
  showValAxisTitle:true,valAxisTitle:'Tegangan sensor (mV, ilustrasi)',valAxisTitleFontFace:B,valAxisTitleFontSize:14,valAxisTitleColor:TXT,
  valGridLine:{color:'E5E7EB',size:0.5},catGridLine:{style:'none'}});
s.addText([{text:'DUGAAN, belum terbukti',options:{bold:true,color:RED,breakLine:true,paraSpaceAfter:8}},{text:'Di MCP 0',options:{bold:true,color:NAVY,breakLine:true}},{text:'Dugaannya: sinyal asli ada di bawah 0 mV dan masih turun, tapi sistem tidak bisa membaca nilai minus. Yang terbaca datar, jadi tampak stabil.',options:{breakLine:true,paraSpaceAfter:12}},
 {text:'Di MCP yang sudah dinaikkan',options:{bold:true,color:NAVY,breakLine:true}},{text:'Seharusnya sinyal terbaca, jadi penurunan warming terlihat sampai benar-benar datar.',options:{breakLine:true,paraSpaceAfter:12}},
 {text:'Uji berikutnya: naikkan nilai MCP sampai bacaan terbaca, baru tunggu stabil, lalu bandingkan.',options:{bold:true,color:ORG,breakLine:true,paraSpaceAfter:12}},
 {text:'Ilustrasi konsep, bukan data terukur. Belum ada pengukuran yang membuktikan sinyal di MCP 0 benar-benar di bawah 0 mV.',options:{color:MUT,italic:true}}],{x:8.8,y:1.6,w:4.0,h:5.2,fontFace:B,fontSize:15,color:TXT,valign:'top',margin:0,isTextBox:true});
// 6
s=p.addSlide(); title(s,'Dua perbaikan yang membuat profil tersimpan'); foot(s);
bullets(s,['Bug commit: nilai MCP tidak ditulis ke EEPROM bila nilai volatil sudah sama. Kini selalu ditulis.','Sapuan baca 8 rail selalu gagal di ch7 (767 / 1043 / 0); baca ulang tidak menolong','Pengganti: simpan hanya bila 8 verifikasi baca-balik per channel (saat commit) cocok semua','Catatan: sedikit lebih longgar dari sebelumnya; boot tetap membaca balik 8 nilai MCP','Akar masalah bacaan ch7 belum diketahui (dugaan: bus I2C/TCA)']);
// 8 chart
s=p.addSlide(); title(s,'Temuan terbuka: keluaran Running jauh dari target'); foot(s);
const names=['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2'];
s.addChart(p.charts.BAR,[{name:'Running (kipas ON, mV)',labels:names,values:[66.9,1.2,6.1,60.5,33.1,60.6,74.8,46.1]},{name:'Target nulling (mV)',labels:names,values:[2.3,1.9,0.5,1.9,3.1,5.2,1.3,3.2]}],
 {x:0.6,y:1.4,w:7.6,h:5.3,barDir:'col',showCatAxisTitle:true,catAxisTitle:'Sensor gas',catAxisTitleFontFace:B,catAxisTitleFontSize:14,catAxisTitleColor:TXT,showValAxisTitle:true,valAxisTitle:'Tegangan keluaran sensor (mV)',valAxisTitleFontFace:B,valAxisTitleFontSize:14,valAxisTitleColor:TXT,barGrouping:'clustered',chartColors:[RED,GRN],showLegend:true,legendPos:'b',legendFontFace:B,legendFontSize:12,showValue:true,dataLabelFontSize:10,dataLabelFontFace:B,dataLabelFormatCode:'0.0',catAxisLabelFontFace:B,catAxisLabelFontSize:12,valAxisLabelFontFace:B,valAxisLabelFontSize:11,valGridLine:{color:'E5E7EB',size:0.5},catGridLine:{style:'none'}});
s.addText([{text:'Terukur',options:{bold:true,color:NAVY,breakLine:true}},{text:'Kipas tidak mengubah tegangan (selisih ±1 mV)',options:{bullet:true,breakLine:true}},{text:'LPG 99%, alarm=1 di 3 siklus, udara bersih',options:{bullet:true,breakLine:true,paraSpaceAfter:12}},{text:'Dugaan (belum terbukti)',options:{bold:true,color:ORG,breakLine:true}},{text:'Nilai MCP dihitung saat sensor baru ±30 detik hangat; di Running titik naik bergeser',options:{bullet:true}}],{x:8.5,y:1.6,w:4.3,h:5,fontFace:B,fontSize:16,color:TXT,valign:'top',margin:0,isTextBox:true,paraSpaceAfter:6});

s.addText('Data Running ini hanya diukur setelah run 7 (profil 5). Run 1 sampai 6 belum ada data Running.',{x:0.6,y:6.7,w:12.1,h:0.3,fontFace:B,fontSize:12,color:MUT,margin:0,isTextBox:true});
// === Selisih ===
s=p.addSlide(); title(s,'Nulling vs Running: selisih tegangan'); foot(s);
table(s,[['Sensor','Hasil nulling (mV)','Running (mV)','Selisih (mV)'],['MQ8','3,5','66,8','+63'],['MQ135','2,2','1,1','−1 (cocok)'],['MQ3','1,7','7,2','+5,5'],['MQ5','2,1','60,6','+58'],['MQ4','3,9','32,4','+29'],['MQ7','6,2','60,0','+54'],['MQ6','1,8','73,4','+72'],['MQ2','3,6','46,3','+43']],{x:0.6,y:1.5,w:12.1,colW:[2.5,3.3,3.2,3.1],rowH:0.5,fontSize:15});
s.addText('Nilai MCP yang tertulis sama (diverifikasi saat boot). Pengukuran tidak persis sama: nulling 1 sensor menyala gain 64; Running 8 sensor menyala gain 32/64. Data Running hanya dari setelah run 7 (profil 5).',{x:0.6,y:6.2,w:12.1,h:0.7,fontFace:B,fontSize:15,color:MUT,margin:0,isTextBox:true});
// 9
s=p.addSlide(); title(s,'Langkah berikutnya'); foot(s);
bullets(s,['Sapuan penuh nilai MCP pada satu sensor hangat (mis. MQ5, ±13 menit): cari nilai MCP yang benar-benar menghasilkan tegangan target','Bila jauh dari nilai MCP hasil nulling (746): nulling dihitung pada kondisi termal yang salah','Putuskan perlu tidaknya pemanasan lebih panjang sebelum nulling','Selidiki akar masalah bacaan ch7 pada sapuan 8 rail','Belum dikerjakan: panic saat CANCEL sweep, TCA "tidak terdeteksi" setelah nulling, MCP tertinggal di nilai 4095']);
p.writeFile({fileName:'LAPORAN-NULLING-GLD4.pptx'}).then(()=>console.log('ok'));
