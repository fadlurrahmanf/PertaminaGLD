const pptxgen=require('pptxgenjs');
const p=new pptxgen(); p.layout='LAYOUT_WIDE';
const NAVY='14213D',ORG='E07A1F',LIGHT='F4F6F8',TXT='1F2937',MUT='6B7280',RED='B42318',GRN='1B7F4B';
const H='Cambria',B='Calibri';
function slide(t,n){const s=p.addSlide();s.background={color:'FFFFFF'};
 s.addText(t,{x:0.7,y:0.4,w:11.9,h:1.1,fontFace:H,fontSize:38,bold:true,color:NAVY,margin:0,valign:'top',isTextBox:true});
 if(n)s.addText(String(n),{x:12.2,y:7.0,w:0.5,h:0.3,fontFace:B,fontSize:10,color:MUT,align:'right',margin:0,isTextBox:true});return s;}
function big(s,t,y,o){s.addText(t,Object.assign({x:0.7,y,w:11.9,h:1.3,fontFace:B,fontSize:26,color:TXT,margin:0,valign:'top',isTextBox:true},o||{}));}
let s=p.addSlide(); s.background={color:NAVY};
s.addText('Kalibrasi sensor gas GLD4',{x:0.8,y:2.3,w:11.7,h:1.2,fontFace:H,fontSize:52,bold:true,color:'FFFFFF',margin:0,isTextBox:true});
s.addText('Sudah berhasil. Tinggal satu masalah.',{x:0.8,y:3.6,w:11.7,h:0.8,fontFace:B,fontSize:28,color:ORG,margin:0,isTextBox:true});
s=slide('Apa yang dikerjakan?',2);
big(s,'Sebelum dipakai, tiap sensor gas harus "dinolkan": diatur supaya di udara bersih bacaannya mendekati nol.',1.8);
big(s,'Proses ini disebut nulling. GLD4 punya 8 sensor.',3.7);
s=slide('Masalah awal dan cara memperbaikinya',3);
s.addShape(p.ShapeType.roundRect,{x:0.7,y:1.8,w:5.7,h:3.6,fill:{color:'FDECEA'},rectRadius:0.15,line:{color:'FDECEA'}});
s.addText([{text:'Dulu',options:{bold:true,color:RED,fontSize:24,breakLine:true}},{text:'8 sensor dinyalakan bersamaan. Papan penghubung (TCA) lalu berhenti merespons dan nulling gagal.',options:{fontSize:22}}],{x:1,y:2.0,w:5.1,h:3.2,fontFace:B,color:TXT,valign:'top',margin:0,isTextBox:true});
s.addShape(p.ShapeType.roundRect,{x:6.9,y:1.8,w:5.7,h:3.6,fill:{color:'E7F5EC'},rectRadius:0.15,line:{color:'E7F5EC'}});
s.addText([{text:'Sekarang',options:{bold:true,color:GRN,fontSize:24,breakLine:true}},{text:'Sensor dinulkan satu per satu: nyalakan satu, nulkan, matikan, lanjut ke berikutnya. Papan penghubung tidak pernah bermasalah lagi.',options:{fontSize:22}}],{x:7.2,y:2.0,w:5.1,h:3.2,fontFace:B,color:TXT,valign:'top',margin:0,isTextBox:true});
s=slide('Hasilnya: nulling berhasil',4);
[['8 dari 8','sensor lulus di setiap percobaan terakhir'],['2 kali','berturut-turut hasilnya tersimpan'],['±3,5 menit','waktu satu kali nulling']].forEach((c,i)=>{const x=0.7+i*4.1;
 s.addShape(p.ShapeType.roundRect,{x,y:1.9,w:3.8,h:3.4,fill:{color:LIGHT},rectRadius:0.15,line:{color:LIGHT}});
 s.addText(c[0],{x,y:2.3,w:3.8,h:1.2,fontFace:H,fontSize:44,bold:true,color:GRN,align:'center',margin:0,isTextBox:true});
 s.addText(c[1],{x:x+0.25,y:3.7,w:3.3,h:1.4,fontFace:B,fontSize:22,color:TXT,align:'center',valign:'top',margin:0,isTextBox:true});});
s=slide('Masalah yang tersisa',5);
big(s,'Saat alat dipakai (mode Running), 6 dari 8 sensor membaca jauh lebih tinggi dari target hasil nulling.',1.7,{h:1.2,fontSize:24});
const names=['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2'];
s.addChart(p.charts.BAR,[{name:'Bacaan saat dipakai (mV)',labels:names,values:[66.9,1.2,6.1,60.5,33.1,60.6,74.8,46.1]},{name:'Target setelah nulling (mV)',labels:names,values:[2.3,1.9,0.5,1.9,3.1,5.2,1.3,3.2]}],
 {x:0.7,y:2.9,w:7.4,h:4.0,barDir:'col',showCatAxisTitle:true,catAxisTitle:'Sensor gas',catAxisTitleFontFace:B,catAxisTitleFontSize:14,catAxisTitleColor:TXT,showValAxisTitle:true,valAxisTitle:'Tegangan keluaran sensor (mV)',valAxisTitleFontFace:B,valAxisTitleFontSize:14,valAxisTitleColor:TXT,chartColors:[RED,GRN],showLegend:true,legendPos:'b',legendFontFace:B,legendFontSize:12,catAxisLabelFontFace:B,catAxisLabelFontSize:12,valAxisLabelFontFace:B,valAxisLabelFontSize:11,valGridLine:{color:'E5E7EB',size:0.5},catGridLine:{style:'none'}});
s.addText([{text:'Akibatnya',options:{bold:true,color:RED,breakLine:true}},{text:'Alat menyatakan LPG 99% dan membunyikan alarm, padahal udara bersih.',options:{breakLine:true,paraSpaceAfter:14}},{text:'Penyebab',options:{bold:true,color:ORG,breakLine:true}},{text:'Belum diketahui. Dugaan: nulling dilakukan saat sensor baru menyala, padahal saat dipakai sensor sudah panas.'}],{x:8.5,y:2.9,w:4.2,h:4,fontFace:B,fontSize:19,color:TXT,valign:'top',margin:0,isTextBox:true});
s=slide('Langkah berikutnya',6);
big(s,'Uji satu sensor yang sudah panas: cari pengaturan yang benar-benar membuat bacaannya mendekati target.',1.8);
big(s,'Kalau hasilnya berbeda jauh dari hasil nulling sekarang, berarti nulling harus dilakukan setelah sensor cukup panas.',3.8);
big(s,'Waktu pengujian sekitar 13 menit.',5.7,{color:MUT,fontSize:22});
p.writeFile({fileName:'LAPORAN-NULLING-GLD4-RINGKAS.pptx'}).then(()=>console.log('ok'));
