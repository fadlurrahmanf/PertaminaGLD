import fs from 'node:fs/promises';
import {Presentation, PresentationFile} from '@oai/artifact-tool';
import {pathToFileURL} from 'node:url';
const root='D:/Github/PertaminaGLD', build=`${root}/.codex-ppt-build/weekly-meeting`;
const skill='C:/Users/MSI/.codex/plugins/cache/openai-primary-runtime/presentations/26.1123.11515/skills/presentations';
const p=Presentation.create({slideSize:{width:1280,height:720}});
function text(s,t,x,y,w,h,z=20,c='#253D50',b=false){let a=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}}); a.text=t;a.text.style={fontFamily:'Arial',fontSize:`${z}pt`,color:c,bold:b};}
function page(title,n){const s=p.slides.add();s.background.fill='#F7F9FB';text(s,'PERTAMINA GLD  /  WEEKLY MEETING',60,30,1000,26,11,'#138497',true);text(s,title,60,78,1160,64,30,'#102B43',true);text(s,`${n} / 10`,1150,678,90,20,10,'#708396');return s;}
async function pic(s,path,x,y,w,h){const bytes=await fs.readFile(path);s.images.add({blob:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),contentType:/\.jpe?g$/i.test(path)?'image/jpeg':'image/png',alt:'Gambar disediakan pengguna',fit:'contain',position:{left:x,top:y,width:w,height:h}});}
const temp='C:/WINDOWS/TEMP/';
{
 const s=p.slides.add();s.background.fill='#102B43';text(s,'PERTAMINA GLD',64,58,700,35,16,'#5DD5CF',true);text(s,'Laporan Weekly\nMeeting',64,190,580,155,42,'#FFFFFF',true);text(s,'Jaringan, gateway, integrasi dan komponen',68,410,570,90,21,'#C9DCE4');await pic(s,temp+'codex-clipboard-20591fa4-b546-4cdf-a504-fa09307c7447.png',680,95,520,520);
}
{
 const s=page('Koneksi jaringan lokal',2);await pic(s,temp+'codex-clipboard-792a874a-dbda-43be-898e-1cc4ef07165b.png',60,170,690,380);text(s,'Terhubung ke router TP-LINK',790,185,410,68,23,'#102B43',true);text(s,'Router TP-LINK TL-WR820N\nSistem sudah terhubung\nUji keamanan masih diperlukan',790,265,415,110,18);text(s,'Integrasi berikutnya',790,405,410,36,20,'#138497',true);text(s,'Aplikasi frontend membutuhkan\nintegrasi dan pengujian data.',790,455,405,100,18);text(s,'Tampilan koneksi Wi-Fi pada komputer',60,570,700,30,12,'#697E8F');
}
{
 const s=page('Topologi sistem',3);await pic(s,temp+'codex-clipboard-b9829735-f21a-4ffd-9666-303a1cd29f65.png',55,150,800,500);text(s,'Gateway dan CH',895,185,320,48,23,'#102B43',true);text(s,'Gateway sebagai root.\nCH terhubung langsung atau\nmelalui CH lain (dua lapisan).',895,245,315,125,18);text(s,'Status pada layar',895,410,310,55,18,'#138497',true);text(s,'3 CH terlihat pada topologi.\nIndikator: 1 dari 4 CH pending\nsaat screenshot diambil.',895,475,310,95,17);
}
{
 const s=page('Gateway dan antena Wi-Fi',4);await pic(s,temp+'codex-clipboard-5e972d44-4fa9-41a3-96a9-6c4031ce92f8.png',45,150,620,505);text(s,'1 gateway · 1 antena',700,165,510,45,23,'#102B43',true);text(s,'Biru: konektor Wi-Fi 2,4 GHz\npada modul ESP32.',700,230,500,80,19,'#273D50');text(s,'Merah: LoRa STAR tidak digunakan\nuntuk fungsi gateway.',700,330,500,80,19,'#273D50');text(s,'Kabel antena Wi-Fi keluar melalui\nposisi port LoRa STAR pada casing.\nKebutuhan: 1 antena untuk 1 GW.',700,430,500,115,18);text(s,'Node Besar V2 · adaptor 5 V via micro-USB\n12 hari beroperasi tanpa masalah',700,575,500,70,15,'#138497',true);
}
{
 const s=page('Port LoRa STAR pada casing',5);await pic(s,temp+'codex-clipboard-d51d4a7c-e0aa-4345-a330-fc03a39c6fc0.png',80,160,480,480);text(s,'Port LoRa STAR tidak digunakan',640,230,530,80,22,'#102B43',true);text(s,'Port yang ditandai merah berada\ndi bagian atas casing.\n\nPosisinya direncanakan sebagai\njalur keluar antena Wi-Fi 2,4 GHz.',640,360,530,95,19);
}
{
 const s=page('Opsi panel surya 12 W / 6 V',6);await pic(s,temp+'codex-clipboard-06e9e7c7-1eb7-4844-ba5c-95db59d4a752.png',40,160,340,380);await pic(s,temp+'codex-clipboard-a241dcc8-e336-4865-b50d-9e8edac896cb.png',395,180,310,245);await pic(s,`${build}/qr-panel.png`,865,270,290,290);text(s,'Panel produk',75,555,280,30,15,'#627B8D');text(s,'Konektor produk',420,445,280,30,15,'#627B8D');text(s,'Pindai untuk tautan produk',790,585,420,30,15,'#138497',true);text(s,'Uji 10 W: baterai masih defisit.\n12 W / 6 V: opsi pengadaan.\nHitung kebutuhan energi dahulu.',395,500,395,120,17);
}
{
 const s=page('Perangkat yang sedang terpasang',7);await pic(s,'C:/Users/MSI/Downloads/WhatsApp Image 2026-11-25 at 16.27.21.jpeg',85,160,470,450);await pic(s,'C:/Users/MSI/Downloads/WhatsApp Image 2026-11-25 at 16.27.20.jpeg',665,160,470,450);text(s,'Gateway Node Besar V2',140,620,420,35,17,'#102B43',true);text(s,'Router TP-LINK TL-WR820N',700,620,440,35,17,'#102B43',true);
}
{
 const s=page('Casing: gland atau sealant',8);await pic(s,temp+'codex-clipboard-334ef4f1-f83b-4729-85f2-059bc20bf6f4.png',40,170,370,365);await pic(s,temp+'codex-clipboard-8cc722da-f808-4160-8138-39dcf828a267.png',440,170,370,365);await pic(s,temp+'codex-clipboard-69bf1319-a702-4c7c-aa7f-2dafe4dbf5f0.png',840,170,370,365);text(s,'Tampak bawah',100,545,300,30,16,'#102B43',true);text(s,'Detail bagian bawah',480,545,330,30,16,'#102B43',true);text(s,'Samping: port antena di atas',845,545,350,55,15,'#102B43',true);text(s,'Lubang tengah adalah jalur kabel. Kabel lebih kecil dari lubang.\nUkur diameter dan pilih gland atau sealant untuk menutup celah.',65,610,1100,70,16,'#138497',true);
}
{
 const s=page('Contoh integrasi aplikasi frontend',9);
 text(s,'KEBUTUHAN FRONTEND',60,170,350,35,17,'#138497',true);
 text(s,'Topologi: gateway, CH dan rute\n\nSensor: ID node, hasil, waktu\n\nAlarm: status dan waktu kejadian\n\nSumber data saat ini: MQTT → Node-RED',60,225,350,300,16);
 await pic(s,`${root}/outputs/weekly-meeting-gld/ilustrasi-integrasi.png`,60,465,350,130);
 text(s,'API / ANTARMUKA',455,170,350,35,17,'#138497',true);
 text(s,'Tersedia pada flow:',455,225,350,35,15,'#102B43',true);
 text(s,'GET /pertamina-gld/topology',455,265,350,65,14);
 text(s,'Usulan untuk dibahas:',455,345,350,35,15,'#102B43',true);
 text(s,'GET /api/nodes\nGET /api/alarms\nGET /api/history?nodeId={id}',455,385,350,110,14);
 text(s,'Endpoint usulan belum dikonfirmasi.',455,535,350,48,13,'#138497',true);
 text(s,'CONTOH JSON MOCK',850,170,355,35,17,'#138497',true);
 text(s,'{\n  "nodeId": "0x1001",\n  "gatewayId": "0x0001",\n  "status": "online",\n  "alarm": false,\n  "batteryMv": 3700,\n  "updatedAt": "2026-11-25T14:00:00+07:00"\n}',850,220,360,245,14);
 text(s,'Simulasi; field dan format masih perlu disepakati.',850,495,355,80,14,'#138497',true);
 text(s,'Integrasi frontend belum diuji dengan data nyata.',60,625,1120,35,14,'#102B43',true);
}
{
 const s=page('Tindak lanjut dan kebutuhan',10);text(s,'01',65,180,70,45,23,'#138497',true);text(s,'Integrasi dan keamanan',145,180,1020,45,22,'#102B43',true);text(s,'Uji keamanan jaringan. Sepakati API, format dan pembaruan data frontend.',145,230,1030,65,18);text(s,'02',65,320,70,45,23,'#138497',true);text(s,'Gateway dan antena',145,320,1020,45,22,'#102B43',true);text(s,'Siapkan 1 antena Wi-Fi 2,4 GHz dan uji jangkauan pada posisi gateway.',145,370,1030,70,18);text(s,'03',65,465,70,45,23,'#138497',true);text(s,'Panel surya dan gland',145,465,1020,45,22,'#102B43',true);text(s,'Hitung kebutuhan panel. Ukur lubang dan kabel CH kecil / besar; pilih sealing.',145,515,1030,90,18);
}
for(let i=0;i<p.slides.items.length;i++){let blob=await p.export({slide:p.slides.items[i],format:'png',scale:1});await fs.writeFile(`${build}/visual-${i+1}.png`,new Uint8Array(await blob.arrayBuffer()));}
const candidate=`${build}/visual-candidate.pptx`;await (await PresentationFile.exportPptx(p)).save(candidate);
const {finalizePresentation}=await import(pathToFileURL(`${skill}/container_tools/artifact_tool_utils.mjs`).href);
let r=await finalizePresentation({workspaceDir:root,candidatePath:candidate,finalPath:`${root}/outputs/weekly-meeting-gld/Laporan_Weekly_Meeting_GLD_Mock_API_v2.pptx`,pythonExecutable:'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe',integrityValidatorPath:`${skill}/container_tools/inspect_presentation_package_integrity.py`,layoutValidatorPath:`${skill}/container_tools/inspect_presentation_layout_geometry.py`,layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],fontPolicy:{basis:'design',families:['Arial']},verifyArtifactToolImport:true,receiptPath:`${build}/visual-validation-mock-api-v2.json`});console.log(JSON.stringify(r));





