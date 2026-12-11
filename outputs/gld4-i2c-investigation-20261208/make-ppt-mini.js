const pptxgen=require('pptxgenjs');
const p=new pptxgen(); p.layout='LAYOUT_WIDE';
const NAVY='14213D',ORG='E07A1F',LIGHT='F4F6F8',TXT='1F2937',RED='B42318',GRN='1B7F4B';
const H='Cambria',B='Calibri';
function slide(t){const s=p.addSlide();s.background={color:'FFFFFF'};
 s.addText(t,{x:0.7,y:0.5,w:11.9,h:1.0,fontFace:H,fontSize:40,bold:true,color:NAVY,margin:0,valign:'top',isTextBox:true});return s;}
function card(s,x,w,fill,head,hc,body){s.addShape(p.ShapeType.roundRect,{x,y:1.9,w,h:4.4,fill:{color:fill},rectRadius:0.15,line:{color:fill}});
 s.addText([{text:head,options:{bold:true,color:hc,fontSize:30,breakLine:true,paraSpaceAfter:14}},{text:body,options:{fontSize:28}}],{x:x+0.35,y:2.2,w:w-0.7,h:3.8,fontFace:B,color:TXT,valign:'top',margin:0,isTextBox:true});}
let s=p.addSlide(); s.background={color:NAVY};
s.addText('Kalibrasi sensor GLD4',{x:0.8,y:2.4,w:11.7,h:1.2,fontFace:H,fontSize:56,bold:true,color:'FFFFFF',margin:0,isTextBox:true});
s.addText('Kalibrasinya berhasil. Satu masalah tersisa.',{x:0.8,y:3.7,w:11.7,h:0.8,fontFace:B,fontSize:28,color:ORG,margin:0,isTextBox:true});
s=slide('Kalibrasi sensor');
card(s,0.7,5.7,'FDECEA','Dulu',RED,'8 sensor dinyalakan bersamaan. Alat macet.');
card(s,6.9,5.7,'E7F5EC','Sekarang',GRN,'Satu per satu. Tidak macet lagi.');
s=slide('Hasil');
s.addText('8 dari 8',{x:0.7,y:2.0,w:11.9,h:1.8,fontFace:H,fontSize:96,bold:true,color:GRN,margin:0,isTextBox:true});
s.addText('sensor berhasil dikalibrasi dan hasilnya tersimpan.',{x:0.7,y:4.1,w:11.9,h:1.2,fontFace:B,fontSize:32,color:TXT,margin:0,valign:'top',isTextBox:true});
s=slide('Masalah tersisa');
card(s,0.7,5.7,LIGHT,'Yang terjadi',RED,'Saat dipakai, alat bilang ada gas LPG dan membunyikan alarm. Padahal udara bersih.');
card(s,6.9,5.7,LIGHT,'Langkah berikutnya',ORG,'Cari penyebabnya. Uji satu sensor, sekitar 13 menit.');
p.writeFile({fileName:'LAPORAN-NULLING-GLD4-MINI.pptx'}).then(()=>console.log('ok'));
