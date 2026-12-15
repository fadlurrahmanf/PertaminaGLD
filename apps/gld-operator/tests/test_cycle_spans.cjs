const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../js/cycle-spans.js'),'utf8').replace(/\bexport /g,'');
const ctx=vm.createContext({});
vm.runInContext(src+'\nthis.api={recordCyclePhase,cycleSpansForDraw,cycleSpanLabel};',ctx);
const {recordCyclePhase:rec,cycleSpansForDraw:draw,cycleSpanLabel:label}=ctx.api;
const J=(v)=>JSON.parse(JSON.stringify(v));
const s=[];
rec(s,'warming',1000); assert.equal(s.length,0);
rec(s,'sampling',2000,0,10); rec(s,'sampling',3000,4,10);
assert.equal(s.length,1);
let d=J(draw(s,3500));
assert.deepEqual(d[0],{start:2000,end:3500,open:true,batches:4,total:10,complete:false,inferAt:null});
assert.equal(label(d[0]),'Sampling ML ▶ · batch 4/10');
rec(s,'sampling',4000,10,10); rec(s,'fan_off',5000);
d=J(draw(s,9000));
assert.equal(d[0].open,false); assert.equal(d[0].end,5000); assert.equal(d[0].complete,true);
assert.equal(d[0].inferAt,null);
assert.equal(label(d[0]),'Jendela ML 10 batch ✓');
rec(s,'inference',6000); rec(s,'inference',7000);
assert.equal(J(draw(s,9000))[0].inferAt,6000); // hanya pertama kali terlihat
// inferensi tanpa sampling sebelumnya tidak ditandai
const t=[]; rec(t,'inference',1000); assert.equal(t.length,0);
// sampling putus sebelum 10/10 -> belum lengkap
rec(s,'sampling',100000,3,10); rec(s,'waiting_powered',101000);
const inc=J(draw(s,200000))[1];
assert.equal(inc.complete,false); assert.equal(label(inc),'Sampling ML · batch 3/10 (belum lengkap)');
// status berhenti datang -> span tidak memanjang terus
rec(s,'sampling',300000,1,10);
assert.equal(J(draw(s,400000))[2].end,300000); assert.equal(J(draw(s,400000))[2].open,false);
// celah > stale di dalam span terbuka memecah span
rec(s,'sampling',500000,1,10); assert.equal(s.length,4);
console.log('cycle spans ok');
