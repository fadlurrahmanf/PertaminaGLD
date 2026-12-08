const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert/strict');

const root = path.resolve(__dirname, '../../..');
const source = fs.readFileSync(path.join(root, 'apps/operator-hub/public/js/hub.js'), 'utf8');

function sourceFunction(name) {
  const start = source.indexOf(`function ${name}(`);
  assert.notEqual(start, -1, `${name} exists`);
  const end = source.indexOf('\n}', start);
  assert.notEqual(end, -1, `${name} closes`);
  return source.slice(start, end + 2);
}

const context = { TARGET_CH_STALE_MS: 30000 };
vm.createContext(context);
vm.runInContext(
  `${sourceFunction('normalizeTargetChId')}\n${sourceFunction('targetChStatus')}`,
  context,
);

assert.equal(context.normalizeTargetChId('0066'), '0x0066');
assert.equal(context.normalizeTargetChId('0x0066'), '0x0066');
assert.equal(context.normalizeTargetChId('0001'), '');
assert.equal(context.normalizeTargetChId('not-an-id'), '');

const connected = { connected: true };
assert.equal(
  context.targetChStatus(connected, { chId: '0x0066', verifiedAt: 1000, failed: false }, 2000).state,
  'verified',
);
assert.equal(
  context.targetChStatus(connected, { chId: '0x0066', verifiedAt: 1000, failed: true }, 2000).state,
  'stale',
);
assert.equal(
  context.targetChStatus(connected, { chId: '0x0066', verifiedAt: 1000, failed: false }, 32001).state,
  'stale',
);
assert.equal(context.targetChStatus(connected, { chId: '', verifiedAt: 0, failed: false }).state, 'pending');
assert.equal(context.targetChStatus({ connected: false }, { chId: '0x0066' }).state, 'offline');

console.log('Target CH status tests passed.');
