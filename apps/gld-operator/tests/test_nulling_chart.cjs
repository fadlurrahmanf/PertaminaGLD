const fs = require('fs');
const vm = require('vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../js/nulling-chart.js'), 'utf8')
  .replace(/^import .*\r?\n/gm, '').replace(/\bexport /g, '');
const ctx = vm.createContext({ elements: {}, drawOneChart() {} });
vm.runInContext(source + '\nthis.api={parseNullingChartLine,applyNullingChartLine,newNullingChartState,nullingChartTitle,nullingChartDrawArgs};', ctx);
const { parseNullingChartLine: parse, applyNullingChartLine: apply, newNullingChartState: fresh, nullingChartTitle: title, nullingChartDrawArgs: args } = ctx.api;

// parser
assert.deepEqual({ ...parse('NULLING_SEQ_OBS ch=1 sensor=MQ135 waitedMs=500 mcp=1000 voltage=0.548507 valid=1') }, { type: 'sample', ch: 1, sensor: 'MQ135', voltage: 0.548507 });
assert.equal(parse('NULLING_SEQ_OBS ch=1 sensor=MQ135 waitedMs=500 mcp=1000 voltage=0.5 valid=0'), null);
assert.equal(parse('NULLING_SEQ_RAISE ch=2 sensor=MQ3 value=5 readback=5 voltage=0.1 samples=3 saturated=0').voltage, 0.1);
assert.equal(parse('NULLING_SEQ_RAISE_FAIL ch=2 sensor=MQ3 reason=mcp_write'), null);
assert.equal(parse('NULLING_BIN_STEP ch=2 sensor=MQ3 code=2 voltage=0.25 valid=1').voltage, 0.25);
assert.deepEqual({ ...parse('NULLING_CH_START ch=3 sensor=MQ5') }, { type: 'start', ch: 3, sensor: 'MQ5' });
assert.equal(parse('NULLING_SEQ_OBS ch=9 sensor=X voltage=1 valid=1'), null);
assert.equal(parse('hello'), null);

// reset per sensor
const c = fresh();
apply(c, 'NULLING_CH_START ch=0 sensor=MQ8', 1000);
apply(c, 'NULLING_SEQ_OBS ch=0 sensor=MQ8 waitedMs=1 mcp=1 voltage=0.5 valid=1', 2000);
apply(c, 'NULLING_SEQ_OBS ch=0 sensor=MQ8 waitedMs=2 mcp=1 voltage=0.4 valid=1', 3000);
assert.equal(c.points.length, 2);
assert.equal(title(c), 'Grafik Nulling — MQ8 (CH1)');
assert.equal(apply(c, 'NULLING_SEQ_OBS ch=5 sensor=MQ7 voltage=0.1 valid=1', 3500), false); // kanal lain diabaikan
apply(c, 'NULLING_CH_START ch=1 sensor=MQ135', 4000);
assert.equal(c.points.length, 0);
assert.equal(title(c), 'Grafik Nulling — MQ135 (CH2)');
apply(c, 'NULLING_SEQ_OBS ch=1 sensor=MQ135 voltage=0.3 valid=1', 5000);
apply(c, 'NULLING_SERVICE_START', 6000);
assert.equal(c.points.length, 0);
assert.equal(c.ch, null);

// draw args: X span auto, Y auto, hanya kanal aktif
apply(c, 'NULLING_CH_START ch=2 sensor=MQ3', 10000);
apply(c, 'NULLING_SEQ_OBS ch=2 sensor=MQ3 voltage=0.1 valid=1', 11000);
apply(c, 'NULLING_SEQ_OBS ch=2 sensor=MQ3 voltage=0.2 valid=1', 17000);
const a = args(c);
assert.equal(a.channel, 2);
assert.equal(a.rangeSelect.value, 6);
assert.equal(a.dataSource.now, 17000);
assert.equal(a.dataSource.autoY, true);
assert.equal(a.dataSource.history[1].sensorVoltage[2], 0.2);
assert.equal(a.dataSource.history[0].featureOrder[2], 'MQ3');
console.log('nulling chart ok');
