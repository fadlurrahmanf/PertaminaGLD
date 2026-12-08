import fs from 'node:fs/promises';
import { Presentation, PresentationFile } from '@oai/artifact-tool';
import { pathToFileURL } from 'node:url';

const root = 'D:/Github/PertaminaGLD';
const build = `${root}/.codex-ppt-build/weekly-meeting`;
const skill = 'C:/Users/MSI/.codex/plugins/cache/openai-primary-runtime/presentations/26.1123.11515/skills/presentations';
const deck = Presentation.create({slideSize:{width:1280,height:720}});
function txt(s, text, x,y,w,h,size,color='#172C42',bold=false) {
  const a=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
  a.text=text; a.text.style={fontFamily:'Arial',fontSize:`${size}pt`,color,bold}; return a;
}
function base(title, n) {
  const s=deck.slides.add(); s.background.fill='#F7F9FB';
  txt(s,'PERTAMINA GLD  /  WEEKLY MEETING',65,35,1000,28,11,'#147F91',true);
  txt(s,title,65,92,1150,74,31,'#102B43',true);
  txt(s,`${String(n).padStart(2,'0')}  /  06`,1080,670,150,24,10,'#718395');
  return s;
}
function item(s, num, heading, body, y) {
  txt(s,num,70,y,60,45,22,'#138798',true);
  txt(s,heading,140,y,1050,38,21,'#15334C',true);
  txt(s,body,140,y+45,1040,76,17,'#485C6B');
}
{
 const s=deck.slides.add(); s.background.fill='#102B43';
 txt(s,'PERTAMINA GLD',72,70,1000,40,16,'#5DD5CF',true);
 txt(s,'Laporan Weekly\nMeeting',72,202,1060,176,44,'#FFFFFF',true);
 txt(s,'Status sistem, gateway, dan kebutuhan komponen',76,435,1050,60,22,'#C9DCE4');
 txt(s,'Pembaruan proyek',76,617,800,30,13,'#8FB7C4');
}
{
 const s=base('Ringkasan perkembangan',2);
 item(s,'01','Koneksi jaringan lokal','Sistem sudah terhubung ke router TP-LINK. Uji keamanan jaringan masih perlu dilakukan.',195);
 item(s,'02','Gateway menggunakan Node Besar V2','Sistem dilaporkan berjalan normal selama 12 hari sejak penggantian node gateway.',325);
 item(s,'03','Prioritas tindak lanjut','Integrasi dashboard server, antena Wi-Fi, serta penyiapan panel surya dan gland.',455);
}
{
 const s=base('Jaringan dan dashboard',3);
 item(s,'01','Router lokal TP-LINK','Koneksi sistem ke router lokal sudah tersedia.',195);
 item(s,'02','Uji keamanan','Lakukan uji keamanan jaringan dan catat hasil serta temuan yang perlu ditangani.',320);
 item(s,'03','Dashboard server Kak Farhan','Koordinasikan akses dan integrasi dengan dashboard sesungguhnya, lalu uji aliran data.',445);
}
{
 const s=base('Gateway dan rencana antena Wi-Fi',4);
 item(s,'01','Kondisi gateway','Node Besar V2 sudah digunakan. Gateway mendapat catu 5 V dari adaptor melalui kabel micro-USB.',185);
 item(s,'02','Kebutuhan jangkauan','Posisi gateway akan berjarak dari router sehingga diperlukan antena Wi-Fi 2,4 GHz eksternal.',315);
 item(s,'03','Rencana pemasangan','Manfaatkan posisi port LoRa STAR yang tidak digunakan untuk jalur antena keluar casing. Periksa kompatibilitas konektor ESP32 dan kekedapan casing.',445);
}
{
 const s=base('Kebutuhan komponen',5);
 item(s,'01','Panel surya','Pesan panel untuk mengganti konfigurasi panel paralel sebelumnya. Panel 10 W pernah diuji, tetapi baterai masih defisit.',185);
 item(s,'02','Kapasitas panel','Periksa pilihan yang tersedia di atas 10 W. Tentukan kapasitas berdasarkan konsumsi energi, pengisian, dan kondisi lokasi.',315);
 item(s,'03','Gland CH kecil dan CH besar','Ukur ukuran lubang dan diameter kabel sebelum memesan online. Untuk CH besar, bahas apakah gland atau sealant paling sesuai.',455);
}
{
 const s=base('Tindak lanjut dan keputusan meeting',6);
 item(s,'01','Integrasi dan keamanan','Jadwalkan uji keamanan router dan koordinasi integrasi dashboard dengan Kak Farhan.',185);
 item(s,'02','Antena dan casing','Tentukan antena 2,4 GHz, konektor, serta cara pemasangan pada jalur port LoRa STAR. Uji sinyal pada lokasi pemasangan.',315);
 item(s,'03','Pengadaan','Konfirmasi pilihan panel >10 W yang tersedia. Ukur gland dan putuskan metode sealing CH besar sebelum pemesanan.',445);
}
await fs.mkdir(build,{recursive:true});
for (let i=0;i<deck.slides.items.length;i++) {
 const blob=await deck.export({slide:deck.slides.items[i],format:'png',scale:1});
 await fs.writeFile(`${build}/slide-${i+1}.png`,new Uint8Array(await blob.arrayBuffer()));
}
const candidate=`${build}/candidate.pptx`;
await (await PresentationFile.exportPptx(deck)).save(candidate);
const {finalizePresentation}=await import(pathToFileURL(`${skill}/container_tools/artifact_tool_utils.mjs`).href);
const result=await finalizePresentation({workspaceDir:root,candidatePath:candidate,finalPath:`${root}/outputs/weekly-meeting-gld/Laporan_Weekly_Meeting_GLD.pptx`,pythonExecutable:'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe',integrityValidatorPath:`${skill}/container_tools/inspect_presentation_package_integrity.py`,layoutValidatorPath:`${skill}/container_tools/inspect_presentation_layout_geometry.py`,layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],fontPolicy:{basis:'design',families:['Arial']},verifyArtifactToolImport:true,receiptPath:`${build}/validation.json`});
console.log(JSON.stringify(result));
