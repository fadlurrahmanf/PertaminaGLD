const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const read = (relativePath) => fs.readFileSync(path.join(__dirname, relativePath), "utf8");
const markup = read("../index.html");
const protocol = read("../js/serial-protocol.js");
const gauge = { dataset: {}, title: "" };
const value = { textContent: "" };
const verification = { textContent: "" };
const elements = new Map([
  ["targetChGauge", gauge],
  ["targetChValue", value],
  ["targetChVerification", verification],
]);
const context = vm.createContext({ $: (id) => elements.get(id), Date });

function extract(name) {
  const start = protocol.indexOf(`function ${name}(`);
  assert.ok(start >= 0, `function ${name} in serial protocol`);
  return protocol.slice(start, protocol.indexOf("\n}", start) + 2);
}

vm.runInContext([
  extract("setTargetChReadback"),
  extract("setTargetChReadbackPending"),
].join("\n"), context);

assert.match(markup, /id="targetChGauge"[^>]*data-state="unknown"/);
assert.match(markup, /id="targetChValue">Unknown/);
assert.match(extract("updateInfo"), /setTargetChReadback\(info\.targetChId, "GET_INFO"\)/);
assert.match(extract("updateStatus"), /setTargetChReadback\(status\.targetChId, "GET_STATUS"\)/);
assert.match(extract("handleLine"), /ack\.cmd === "SET_CH_ADDRESS" && ack\.status === "ok"\) setTargetChReadbackPending\(\)/);

assert.equal(context.setTargetChReadback("0010", "GET_INFO"), true);
assert.equal(gauge.dataset.state, "verified");
assert.equal(value.textContent, "0x0010");
assert.match(verification.textContent, /^Verified GET_INFO/);
assert.match(gauge.title, /does not confirm that the CH is online/);

assert.equal(context.setTargetChReadback("0x0fff", "GET_STATUS"), true);
assert.equal(value.textContent, "0x0FFF");
assert.match(verification.textContent, /^Verified GET_STATUS/);

assert.equal(context.setTargetChReadback("1000", "GET_INFO"), false);
assert.equal(gauge.dataset.state, "unknown");
assert.equal(value.textContent, "Unknown");

context.setTargetChReadbackPending();
assert.equal(gauge.dataset.state, "pending");
assert.equal(value.textContent, "Pending");
assert.match(verification.textContent, /Waiting for reboot readback/);

console.log("PASS Expert header only verifies valid GLD target CH readbacks");
