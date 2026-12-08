const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const read = (relativePath) => fs.readFileSync(path.join(__dirname, relativePath), 'utf8');
const markup = read('../index.html');
const protocol = read('../js/serial-protocol.js');
const presenter = read('../js/gld4-cycle-status.js').replace(/^export /gm, '');
const fields = new Map();
const panel = {
  hidden: true,
  dataset: {},
  querySelector(selector) {
    assert.ok(markup.includes(selector.slice(1, -1)), `${selector} in Running markup`);
    if (!fields.has(selector)) fields.set(selector, { hidden: true, textContent: '' });
    return fields.get(selector);
  },
};
const field = (name) => fields.get(`[data-cycle-${name}]`);
assert.match(markup, /<section id="running"[\s\S]*?id="gld4CycleStatus"[^>]*\bhidden\b[\s\S]*?id="chartAnalysisTitle"/);

let now = 0;
let nextTimer = 0;
const timers = new Map();
function advance(ms) {
  now += ms;
  for (const [id, timer] of [...timers]) {
    if (timer.at <= now) {
      timers.delete(id);
      timer.callback();
    }
  }
}
const logs = [];
const responses = [];
let warmupResets = 0;
const context = vm.createContext({
  panel,
  performance: { now: () => now },
  setTimeout(callback, delay) {
    const id = ++nextTimer;
    timers.set(id, { callback, at: now + delay });
    return id;
  },
  clearTimeout(id) { timers.delete(id); },
  state: {},
  appendLog(line) { logs.push(line); },
  warmupNotice: { reset() { warmupResets++; } },
  parseBootDiagnosticLine() {},
  trackDatasetRuntimeLine() {},
  recordSerialResponse(kind) { responses.push(kind); },
  updateStatus() {},
  updateQcLoraFromDevice() {},
  maybeAppendTelemetry() {},
});

function extract(name) {
  const start = protocol.indexOf(`function ${name}(`);
  assert.ok(start >= 0, `function ${name} in serial protocol`);
  return protocol.slice(start, protocol.indexOf('\n}', start) + 2);
}

vm.runInContext([
  presenter,
  'const gld4CycleStatus = createGld4CycleStatus(panel);',
  extract('parseJsonAfter'), extract('updateCycleStatus'), extract('handleLine'),
  'globalThis.resetCycle = gld4CycleStatus.reset;',
].join('\n'), context);

const event = (status) => context.handleLine(`GLD_24V_CYCLE_STATUS_JSON ${JSON.stringify(status)}`);
const status = (snapshot) => context.handleLine(`GLD_STATUS_JSON ${JSON.stringify(snapshot)}`);
status({ mode: 'inference' });
assert.equal(panel.hidden, true, 'existing GLD firmwares keep the cycle panel hidden');
assert.equal(warmupResets, 0);
logs.length = 0;
responses.length = 0;

event({ phase: 'waiting', remainingMs: 180_000, sensorPower: false, fan: false });
assert.equal(panel.hidden, false);
assert.equal(warmupResets, 1);
assert.equal(field('timer').textContent, 'Mulai dalam 03:00');
assert.match(field('detail').textContent, /dijeda di antara siklus/);
assert.equal(field('power').textContent, 'Daya sensor OFF · Kipas OFF');
advance(1_001);
assert.equal(field('timer').textContent, 'Mulai dalam 02:59');
assert.deepEqual(logs, [], 'the periodic event does not flood the serial log');
assert.deepEqual(responses, [], 'the event does not satisfy a pending serial command');

event({ phase: 'warming', remainingMs: 11_001, sensorPower: true });
assert.equal(field('timer').textContent, 'Sampling dalam 00:12');
assert.equal(field('power').textContent, 'Daya sensor ON', 'omitted fan does not keep earlier state');
event({ phase: 'sampling', remainingMs: 500, batches: 4, batchesTotal: 16, fan: true });
assert.equal(field('timer').hidden, true);
assert.equal(field('samples').textContent, 'Batch 4/16');
assert.equal(field('power').textContent, 'Kipas ON');

event({ phase: 'power_off', sensorPower: false, fan: false });
assert.match(field('phase').textContent, /Mematikan/);
assert.equal(field('samples').hidden, true);
event({ phase: 'waiting_powered', remainingMs: 160_000, sensorPower: true, fan: false });
assert.match(field('detail').textContent, /sensor tetap menyala/);
assert.equal(field('power').textContent, 'Daya sensor ON · Kipas OFF');
event({ phase: 'checking_powered', sensorPower: true, fan: false });
assert.match(field('phase').textContent, /kesiapan sensor dan DAC/);
event({ phase: 'cold_cooling', remainingMs: 599_000, sensorPower: false, fan: false });
assert.match(field('detail').textContent, /SHT40 tetap dicatat/);
assert.equal(field('timer').textContent, 'Sisa pendinginan 09:59');
event({ phase: 'fan_off', sensorPower: true, fan: false });
assert.match(field('detail').textContent, /daya sensor tetap menyala/);
event({ phase: 'inference' });
assert.match(field('phase').textContent, /inferensi/);
event({ phase: 'transmit' });
assert.match(field('phase').textContent, /Mengirim/);
event({ phase: 'waiting_binding', remainingMs: 120_000, batches: 4, batchesTotal: 16 });
assert.match(field('detail').textContent, /profil nulling aktif/);
assert.equal(field('timer').hidden, true);
assert.equal(field('samples').hidden, true);
assert.equal(panel.dataset.warning, 'true');
event({ phase: 'fault', remainingMs: 5_000 });
assert.match(field('phase').textContent, /gangguan/);
assert.equal(field('timer').hidden, true);

status({ mode: 'dataset', cycle24v: { phase: 'dataset_warming', remainingMs: 5_100 } });
assert.equal(field('timer').textContent, 'Sisa pemanasan 00:06');
event({ phase: 'dataset', sensorPower: true, fan: true });
assert.match(field('detail').textContent, /Running dijeda/);
assert.equal(field('timer').hidden, true);
event({ phase: 'inactive' });
assert.match(field('phase').textContent, /tidak aktif/);

event({ phase: 'waiting', remainingMs: 2_000, sensorPower: false });
advance(2_500);
assert.equal(field('timer').textContent, 'Mulai dalam 00:00', 'never predicts a phase transition by itself');
event({ phase: 'unknown' });
context.handleLine('GLD_24V_CYCLE_STATUS_JSON {broken');
assert.match(logs.at(-1), /^PARSER_ERROR/);
advance(2_500);
assert.match(field('phase').textContent, /belum diperbarui/);
assert.equal(field('timer').hidden, true);
assert.equal(field('power').hidden, true);
assert.equal(timers.size, 0);

event({ phase: 'waiting', remainingMs: 3_000 });
assert.equal(field('timer').textContent, 'Mulai dalam 00:03', 'a fresh status restores the countdown');
context.resetCycle();
assert.match(extract('resetDeviceSnapshot'), /gld4CycleStatus\.reset\(\)/);
assert.equal(panel.hidden, true);
assert.equal(timers.size, 0);
status({ mode: 'inference' });
assert.equal(panel.hidden, true, 'slot or connection reset does not leak GLD4 state into a legacy slot');

console.log('PASS GLD4 Running cycle panel, firmware-driven countdown, sampling, connection reset, and stale status');
