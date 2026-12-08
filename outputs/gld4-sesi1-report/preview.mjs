import fs from 'node:fs/promises';
import {FileBlob,SpreadsheetFile} from '@oai/artifact-tool';
const base='D:/Github/PertaminaGLD/outputs/gld4-sesi1-report';
const wb=await SpreadsheetFile.importXlsx(await FileBlob.load(`${base}/GLD4_Sesi1_Pendinginan_Pemanasan.xlsx`));
const img=await wb.render({sheetName:'Grafik Rekaman',range:'A1:Q43',scale:0.8,format:'png'});
await fs.writeFile(`${base}/graph-preview.png`,new Uint8Array(await img.arrayBuffer()));
console.log('preview saved');
