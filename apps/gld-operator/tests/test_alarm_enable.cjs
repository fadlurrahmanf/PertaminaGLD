// Alarm Inferensi ON/OFF control: render + command (no hardware).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const src = fs.readFileSync(path.join(__dirname, "..", "js", "serial-protocol.js"), "utf8");
const start = src.indexOf("let alarmEnableApplyPending");
const end = src.indexOf("export async function setAlarmModeAndWait");
assert.ok(start > 0 && end > start, "alarm enable block present");
const block = src.slice(start, end).replace(/export /g, "");

const nodes = {};
const node = (id) => (nodes[id] ||= { id, disabled: false, textContent: "", classList: { toggle(name, on) { this.last = [name, on]; } } });
const sent = [];
const ctx = {
  $: node, state: { status: { alarmControl: { alarmEnabled: true } } },
  sendCommand: (c) => sent.push(["fire", c]),
  sendCommandAndWaitAck: async (c, name) => { sent.push([name, c]); return { status: "ok" }; },
};
vm.createContext(ctx);
vm.runInContext(`${block}; this.render = renderAlarmEnableControl; this.set = setAlarmEnableAndWait;`, ctx);

(async () => {
  ctx.render({ alarmEnabled: true });
  assert.equal(nodes.alarmEnableToggleBtn.textContent, "Alarm Inferensi: ON");
  assert.equal(nodes.alarmEnableToggleBtn.disabled, false);
  assert.match(nodes.alarmEnableNote.textContent, /hasil inferensi asli/);

  ctx.render({ alarmEnabled: false });
  assert.equal(nodes.alarmEnableToggleBtn.textContent, "Alarm Inferensi: OFF");
  assert.match(nodes.alarmEnableNote.textContent, /SELALU clean air/);
  assert.match(nodes.alarmEnableNote.textContent, /Reboot mengembalikan ON/);
  assert.deepEqual(nodes.alarmEnableTag.classList.last, ["bad", true]);

  ctx.render({});  // old firmware
  assert.equal(nodes.alarmEnableToggleBtn.disabled, true);
  assert.match(nodes.alarmEnableTag.textContent, /belum mendukung/);

  await ctx.set(false);
  assert.deepEqual(sent[0], ["SET_ALARM_ENABLE", 'SET_ALARM_ENABLE_JSON {"enabled":false}']);
  assert.deepEqual(sent[1], ["fire", "GET_STATUS"]);
  ctx.state.status = { alarmControl: {} };
  await assert.rejects(() => ctx.set(true), /belum melaporkan/);
  console.log("alarm enable ok");
})().catch((e) => { console.error(e); process.exit(1); });
