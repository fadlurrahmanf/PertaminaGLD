const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../js/cycle-spans.js'),'utf8').replace(/\bexport /g,'');
const ctx=vm.createContext({});
vm.runInContext(src+'\nthis.api={recordCyclePhase,cycleSpansForDraw};',ctx);
const {recordCyclePhase:rec,cycleSpansForDraw:draw}=ctx.api;
const s=[];
rec(s,'warming',1000); assert.equal(s.length,0);
rec(s,'sampling',2000); rec(s,'sampling',3000);
assert.equal(s.length,1);
assert.deepEqual(JSON.parse(JSON.stringify(draw(s,3500))),[{start:2000,end:3500,open:true}]);
rec(s,'inference',4000);
assert.deepEqual(JSON.parse(JSON.stringify(draw(s,9000))),[{start:2000,end:4000,open:false}]);
rec(s,'sampling',100000); rec(s,'sampling',101000);
assert.equal(s.length,2);
// status berhenti datang -> span tidak memanjang terus
assert.deepEqual(JSON.parse(JSON.stringify(draw(s,200000)[1])),{start:100000,end:101000,open:false});
// celah > stale di dalam span terbuka memecah span
rec(s,'sampling',300000); assert.equal(s.length,3);
console.log('cycle spans ok');
