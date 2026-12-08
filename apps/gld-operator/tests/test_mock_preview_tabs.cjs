const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const read = (relativePath) => fs.readFileSync(path.join(__dirname, relativePath), "utf8");
const markup = read("../mock-preview.html");
const script = read("../js/mock-preview.js");
const names = ["running", "dataset", "nulling", "qc", "log", "expert"];

function makeClassList(initiallyActive) {
  const values = new Set(initiallyActive ? ["is-active"] : []);
  return {
    toggle(name, force) {
      if (force) values.add(name);
      else values.delete(name);
    },
    contains(name) { return values.has(name); },
  };
}

const listeners = [];
const tabs = names.map((name, index) => {
  const handlers = {};
  listeners.push(handlers);
  return {
    dataset: { view: name },
    classList: makeClassList(index === 0),
    attributes: { "aria-selected": String(index === 0) },
    addEventListener(type, handler) { handlers[type] = handler; },
    setAttribute(name, value) { this.attributes[name] = value; },
    focus() { this.focused = true; },
  };
});
const panels = names.map((name, index) => ({
  dataset: { panel: name },
  classList: makeClassList(index === 0),
  hidden: index !== 0,
}));

assert.deepEqual(Array.from(markup.matchAll(/data-view="([^"]+)"/g), (match) => match[1]), names);
assert.deepEqual(Array.from(markup.matchAll(/data-panel="([^"]+)"/g), (match) => match[1]), names);
const navEnd = markup.indexOf("</nav>");
const deviceControls = Array.from(markup.slice(navEnd).matchAll(/<button\b[^>]*>/g), (match) => match[0]);
assert.ok(deviceControls.length > 0);
assert.ok(deviceControls.every((button) => /\bdisabled\b/.test(button)), "preview device actions stay disabled");

const context = vm.createContext({
  document: {
    querySelectorAll(selector) {
      return selector === "[data-view]" ? tabs : panels;
    },
  },
});
vm.runInContext(script, context);

listeners[2].click();
assert.equal(tabs[2].classList.contains("is-active"), true);
assert.equal(tabs[2].attributes["aria-selected"], "true");
assert.equal(panels[2].hidden, false);
assert.equal(panels[0].hidden, true);

listeners[5].keydown({ key: "ArrowRight", preventDefault() {} });
assert.equal(tabs[0].classList.contains("is-active"), true, "arrow navigation wraps to the first tab");
assert.equal(tabs[0].focused, true);
listeners[0].keydown({ key: "ArrowLeft", preventDefault() {} });
assert.equal(tabs[5].classList.contains("is-active"), true, "arrow navigation wraps to the last tab");
assert.equal(panels[5].hidden, false);

console.log("PASS mock preview navigates all six tabs without device actions");
