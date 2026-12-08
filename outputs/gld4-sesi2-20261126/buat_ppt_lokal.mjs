import fs from 'node:fs/promises';
import { Presentation, PresentationFile } from '@oai/artifact-tool';

const source = 'C:/Users/MSI/AppData/Roaming/Codex/web/Codex/artifact-sessions/exports/latest/e5b4afd1bb36d012a15af1eb196e0530f14d148bd030af4ddcb62f458fd722ab';
const dest = 'D:/Github/PertaminaGLD/outputs/gld4-sesi2-20261126/GLD4_Diagram_Waktu_dan_Hasil_Uji.pptx';
const deck = Presentation.create({slideSize:{width:1280,height:720}});
for (let i=1;i<=17;i++) {
  const slide=deck.slides.add();
  const bytes=await fs.readFile(`${source}/slide-${i}.png`);
  slide.images.add({blob:bytes, contentType:'image/png', alt:`Slide ${i}`, fit:'contain', position:{left:0,top:0,width:1280,height:720}});
}
const file=await PresentationFile.exportPptx(deck);
await file.save(dest);
console.log(dest);
