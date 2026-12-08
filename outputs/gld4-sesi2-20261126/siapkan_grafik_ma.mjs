import fs from 'node:fs/promises';
const dir='D:/Github/PertaminaGLD/outputs/gld4-sesi2-20261126';
const data=JSON.parse(await fs.readFile(`${dir}/data_gabungan.json`,'utf8'));
for (const key of ['ha','hb']) {
  let windows=[[],[]], previous=null;
  for (const row of data[key]) {
    const t=row[0];
    if (previous!==null && (t-previous)>10/60) windows=[[],[]];
    for (let j=0;j<2;j++) {
      let w=windows[j];
      while(w.length && w[0][0]<t-1) w.shift();
      const v=row[9+j];
      if(typeof v==='number' && Number.isFinite(v)) { w.push([t,v]); row[19+j]=w.reduce((s,x)=>s+x[1],0)/w.length; }
      else row[19+j]=null;
    }
    previous=t;
  }
}
await fs.writeFile(`${dir}/data_gabungan_ma.json`,JSON.stringify(data));
let builder=await fs.readFile(`${dir}/build_gabungan.mjs`,'utf8');
builder=builder.replace('data_gabungan.json','data_gabungan_ma.json');
builder=builder.replace("...names.map(x=>`${x} MA 1 menit (V)`)];", "...names.map(x=>`${x} MA 1 menit (V)`),'Suhu MA 1 menit (°C)','RH MA 1 menit (%)'];");
builder=builder.replace("'A65','Q84','Tegangan (V)');}","'A65','Q84','Tegangan (V)');make('Suhu — rata-rata bergerak 1 menit (°C)',['T'],'A85','Q103','Suhu (°C)');make('RH — rata-rata bergerak 1 menit (%)',['U'],'A105','Q123','RH (%)');}");
builder=builder.replaceAll('GLD4_Gabungan_Sesi1_Sesi2_Analisis.xlsx','GLD4_Gabungan_Sesi1_Sesi2_Moving_Average.xlsx');
builder=builder.replaceAll('gabungan-preview.png','ma-summary-preview.png').replaceAll('analisis-preview.png','ma-analysis-preview.png');
await fs.writeFile(`${dir}/build_gabungan_ma.mjs`,builder);
let cache=await fs.readFile(`${dir}/perbaiki_cache_grafik.py`,'utf8');
cache=cache.replace("p/'data_gabungan.json'","p/'data_gabungan_ma.json'");
await fs.writeFile(`${dir}/cache_grafik_ma.py`,cache);
console.log('Disiapkan',data.ha.length,data.hb.length,'baris grafik');
