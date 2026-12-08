const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../js/serial-protocol.js'),'utf8');
function get(name){const i=src.indexOf(`function ${name}(`);return src.slice(i,src.indexOf('\n}',i)+2)}
const ctx=vm.createContext({});vm.runInContext(get('serialCommandName')+'\n'+get('expectedResponses'),ctx);
assert.deepEqual(Array.from(ctx.expectedResponses('SET_SENSOR_POWER_JSON {}')),['ack:SET_SENSOR_POWER']);
assert.deepEqual(Array.from(ctx.expectedResponses('GET_TELEMETRY')),['telemetry']);
assert.deepEqual(Array.from(ctx.expectedResponses('RUN_CURRENT_STATE_CHECK')),['current-state-done']);
console.log('PASS JSON serial commands match firmware ACK names');

async function testGld4RunningRefusal() {
  const message = 'Belum bisa pindah ke Running. Masih ada 1 perangkat tersambung ke hotspot GLD4. Putuskan koneksi Wi-Fi untuk kembali ke Running.';
  const ack = { cmd: 'SET_MODE', status: 'rejected', mode: 'dataset', message };
  const state = { mode: 'dataset', pendingAckWait: null };
  const banners = [], dialogs = [];
  const serial = vm.createContext({
    state, elements: {}, setText(){}, setBadge(){}, appendLog(){},
    trackDatasetRuntimeLine(){}, parseBootDiagnosticLine(){}, recordSerialResponse(){}, syncDeviceSummary(){},
    parseJsonAfter(prefix, line) { return line.startsWith(`${prefix} `) ? JSON.parse(line.slice(prefix.length + 1)) : null; },
    sendCommandAndWaitAck: async (command, expected) => {
      assert.equal(command, 'SET_MODE inference');
      assert.equal(expected, ack.cmd);
      return ack;
    },
    showBanner: (body, kind) => banners.push({ body, kind }),
    showAlert: async (body, kind) => dialogs.push({ body, kind }),
  });
  vm.runInContext(get('handleLine') + '\nasync ' + get('applyAndAlert'), serial);
  serial.handleLine(`GLD_CMD_ACK_JSON ${JSON.stringify(ack)}`);
  assert.deepEqual(banners, [{ body: message, kind: 'warn' }]);
  assert.equal(state.mode, 'dataset');
  await serial.applyAndAlert('SET_MODE inference', 'SET_MODE', 'Pindah ke Running');
  assert.match(dialogs[0].body, /Masih ada 1 perangkat tersambung ke hotspot GLD4/);
  assert.equal(dialogs[0].kind, 'error');
}
testGld4RunningRefusal().then(() => console.log('PASS GLD4 rejected Running command shows the firmware reason'))
  .catch((error) => { console.error(error); process.exitCode = 1; });
