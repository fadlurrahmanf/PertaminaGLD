// Local bridge networking: fetch wrapper, health poll + reconnect, SSE
// wiring, and COM port scan/select. This is the only module that talks to
// bridge.py's REST/SSE surface directly.

import { elements, state, decoder } from "./state.js";
import { setBadge, setText, appendLog, showBanner, switchTab, setSetupOpen, wait, saveUiSession } from "./ui.js";
import { syncDeviceSummary, renderFleetPanel, updateFleetFromLine } from "./fleet.js";
import { handleLine, replayRunningTelemetry, clearSerialResponseWatch, clearSerialCommandQueue, resetSerialLiveness, sendCommand, resetDeviceSnapshot, stopPolling } from "./serial-protocol.js";
import { setDatasetState, handleDatasetMqttEvent, renderDatasetSession } from "./dataset.js";

const DEFAULT_BRIDGE_ORIGIN = "http://127.0.0.1:5174";
let bridgeToken = "";
let serialRecoveryInFlight = null;
let gld4UploadOwnsSerial = false;
let serialRecoveryListenerInstalled = false;
const telemetryCursors = new Map();
let telemetryVisibilityListenerInstalled = false;
const delayedTelemetry = new Map();

function flushDelayedTelemetry(slot) {
  const records = delayedTelemetry.get(slot) || [];
  delayedTelemetry.delete(slot);
  if (records.length && slot === state.activeSlot && !state.mock) replayRunningTelemetry(records);
}

function stageDelayedTelemetry(slot, payload) {
  if (!delayedTelemetry.has(slot)) {
    delayedTelemetry.set(slot, []);
    window.setTimeout(() => flushDelayedTelemetry(slot), 50);
  }
  const records = delayedTelemetry.get(slot);
  records.push({ line: payload.line, receivedMs: payload.receivedMs });
  if (records.length >= 100) flushDelayedTelemetry(slot);
}

function isRunningTelemetryLine(line) {
  try {
    const prefix = "GLD_TELEMETRY_JSON";
    if (!String(line).startsWith(prefix)) return false;
    const message = JSON.parse(String(line).slice(prefix.length).trim());
    return ["inference", "running"].includes(String(message.mode || "").toLowerCase());
  } catch { return false; }
}

function telemetryCursor(slot) {
  if (!telemetryCursors.has(slot)) telemetryCursors.set(slot, { stream: "", sequence: 0, retired: new Set(), chain: Promise.resolve() });
  return telemetryCursors.get(slot);
}

function adoptTelemetryStream(cursor, stream) {
  if (!stream || cursor.retired.has(stream)) return false;
  if (cursor.stream && cursor.stream !== stream) {
    cursor.retired.add(cursor.stream);
    if (cursor.retired.size > 32) cursor.retired.delete(cursor.retired.values().next().value);
    cursor.sequence = 0;
  }
  cursor.stream = stream;
  return true;
}

async function recoverTelemetry(slot, cursor) {
  if (slot === state.activeSlot && state.mock) return;
  const result = await bridgeFetch(`/api/serial/telemetry-replay?slot=${slot}&after=${cursor.sequence}&stream=${encodeURIComponent(cursor.stream)}`);
  if (!adoptTelemetryStream(cursor, result.stream)) return;
  if (result.streamChanged) cursor.sequence = 0;
  if (slot === state.activeSlot) {
    if (result.truncated) appendLog("TELEMETRY_REPLAY_GAP older samples are no longer retained", "in");
    replayRunningTelemetry(result.samples || []);
  }
  cursor.sequence = Math.max(cursor.sequence, Number(result.sequence) || 0);
}

function queueTelemetryRecovery(slot) {
  const cursor = telemetryCursor(slot);
  cursor.chain = cursor.chain.then(() => recoverTelemetry(slot, cursor)).catch((error) => {
    appendLog(`TELEMETRY_REPLAY_ERROR ${error.message}`, "in");
  });
}

export function recoverActiveSlotTelemetry(slot) {
  const cursor = telemetryCursor(slot);
  cursor.chain = cursor.chain.then(async () => {
    cursor.stream = "";
    cursor.sequence = 0;
    await recoverTelemetry(slot, cursor);
  }).catch((error) => appendLog(`TELEMETRY_REPLAY_ERROR ${error.message}`, "in"));
}

function queueTelemetryLine(slot, payload) {
  if (slot === state.activeSlot && state.mock) return;
  const cursor = telemetryCursor(slot);
  cursor.chain = cursor.chain.then(async () => {
    if (!adoptTelemetryStream(cursor, payload.telemetryStream)) return;
    if (payload.telemetrySequence > cursor.sequence + 1) await recoverTelemetry(slot, cursor);
    if (payload.telemetryStream !== cursor.stream || payload.telemetrySequence <= cursor.sequence) return;
    if (slot === state.activeSlot && !state.mock) {
      if (Number.isFinite(payload.receivedMs) && Date.now() - payload.receivedMs > 1500 && isRunningTelemetryLine(payload.line)) {
        stageDelayedTelemetry(slot, payload);
      } else {
        flushDelayedTelemetry(slot);
        handleLine(payload.line, payload.receivedMs);
      }
    }
    else updateFleetFromLine(slot, payload.line);
    cursor.sequence = payload.telemetrySequence;
  }).catch((error) => appendLog(`TELEMETRY_STREAM_ERROR ${error.message}`, "in"));
}

export function bridgeUrl(path) {
  const onBridgeOrigin = location.protocol.startsWith("http")
    && location.hostname === "127.0.0.1"
    && location.port === "5174";
  return onBridgeOrigin ? path : `${DEFAULT_BRIDGE_ORIGIN}${path}`;
}

export async function bridgeFetch(path, options = {}) {
  const { timeoutMs = 15_000, signal: callerSignal, ...fetchOptions } = options;
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  const abortFromCaller = () => controller.abort();
  callerSignal?.addEventListener("abort", abortFromCaller, { once: true });
  try {
    const response = await fetch(bridgeUrl(path), {
      ...fetchOptions,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(bridgeToken ? { "X-GLD-Bridge-Token": bridgeToken } : {}),
        ...(fetchOptions.headers || {})
      }
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || `${response.status} ${response.statusText}`);
    return payload;
  } catch (error) {
    if (controller.signal.aborted && !callerSignal?.aborted) {
      throw new Error(`bridge request timed out after ${Math.ceil(timeoutMs / 1000)} seconds`);
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
    callerSignal?.removeEventListener("abort", abortFromCaller);
  }
}

export async function initBridge() {
  try {
    const health = await bridgeFetch("/api/health");
    if (!health.csrfToken) throw new Error("bridge did not provide a request token");
    bridgeToken = health.csrfToken;
    installSerialRecoveryListener();
    const wasAvailable = state.bridgeAvailable;
    state.bridgeAvailable = Boolean(health.ok);
    state.bridgeFeatures = health.features || {};
    state.bridgeSlots = health.slots || {};
    setBadge(elements.connectionBadge, "bridge ready", "ok");
    setBadge(elements.bridgeBadge, "bridge: ok", "ok");
    setText("protocolLabel", "bridge");
    elements.protocolLabel.title = `bridge ${health.version}`;
    startBridgeEvents();
    await refreshPorts(true);
    const activeSlot = state.bridgeSlots?.[String(state.activeSlot)];
    if (activeSlot?.connected) {
      state.connected = true;
      if (activeSlot.port) {
        elements.portSelect.value = activeSlot.port;
        updateSelectedPortDetail();
      }
      updateConnectionUi("connected", "ok");
    }
    await initDatasetOutputDir();
    if (!state.bridgeFeatures.mqtt) {
      appendLog(`MQTT bridge unavailable: ${health.errors?.mqtt || "paho-mqtt not installed"}`, "in");
    }
    if (state.bridgeFeatures.mqttBroker) {
      appendLog(`MQTT_BROKER_READY ${health.mqttBroker?.host || "0.0.0.0"}:${health.mqttBroker?.port || 1884}`, "in");
    } else if (health.errors?.mqttBroker) {
      appendLog(`MQTT broker unavailable: ${health.errors.mqttBroker}`, "in");
    }
    if (!wasAvailable && state.bridgeReconnecting) {
      state.bridgeReconnecting = false;
      showBanner("Bridge reconnected.", "ok");
    }
  } catch {
    state.bridgeAvailable = false;
    setBadge(elements.bridgeBadge, "bridge: unreachable", "warn");
    if (!("serial" in navigator)) {
      setBadge(elements.connectionBadge, "Web Serial unavailable", "warn");
    }
  }
}

export async function holdGld4UploadSerial() {
  gld4UploadOwnsSerial = true;
  const release = () => { gld4UploadOwnsSerial = false; };
  try {
    await serialRecoveryInFlight;
    if (!(await stopPolling())) throw new Error("Polling belum berhenti. Upload GLD4 ditahan.");
    clearSerialResponseWatch();
    clearSerialCommandQueue();
    resetSerialLiveness();
    return release;
  } catch (error) {
    release();
    throw error;
  }
}

function installSerialRecoveryListener() {
  if (serialRecoveryListenerInstalled) return;
  serialRecoveryListenerInstalled = true;
  window.addEventListener("gld-serial-unresponsive", async (event) => {
    if (gld4UploadOwnsSerial || serialRecoveryInFlight || event.detail?.slot !== state.activeSlot || !state.bridgeAvailable) return;
    serialRecoveryInFlight = recoverUnresponsiveSerial();
    try {
      await serialRecoveryInFlight;
    } finally {
      serialRecoveryInFlight = null;
    }
  });
}

async function recoverUnresponsiveSerial() {
  appendLog("SERIAL_RECOVERY closing and reopening the active COM port", "in");
  try {
    await disconnectSerial();
    await wait(600);
    if (gld4UploadOwnsSerial) return;
    const connected = await connectBridgeSerialOnly({ resetSnapshot: true });
    if (!connected) return;
    resetSerialLiveness();
    await wait(300);
    await sendCommand("APP_PING");
    await wait(300);
    await sendCommand("GET_INFO");
    await wait(300);
    await sendCommand("GET_STATUS");
    await wait(300);
    // A full Nulling run restarts the ESP.  Its completion profile lives in
    // NVS, so fetch it explicitly after reconnect rather than relying on
    // transient NULLING_ lines that may have occurred during the reboot.
    await sendCommand("GET_QC_STATUS");
    appendLog("SERIAL_RECOVERY handshake sent; waiting for GLD response", "in");
  } catch (error) {
    appendLog(`SERIAL_RECOVERY_ERROR ${error.message}`, "in");
    setBadge(elements.connectionBadge, "GLD reconnect failed", "error");
  }
}

export function startBridgeHealthPoll() {
  clearInterval(state.bridgeHealthTimer);
  state.bridgeHealthTimer = setInterval(async () => {
    try {
      const response = await fetch(bridgeUrl("/api/health"));
      if (!response.ok) throw new Error(`${response.status}`);
      if (!state.bridgeAvailable) {
        state.bridgeReconnecting = true;
        await initBridge();
      }
    } catch {
      if (state.bridgeAvailable) {
        state.bridgeAvailable = false;
        state.bridgeReconnecting = true;
        setBadge(elements.bridgeBadge, "bridge: reconnecting...", "warn");
        showBanner("Lost contact with the local bridge. Retrying...", "warn");
      } else {
        setBadge(elements.bridgeBadge, "bridge: unreachable", "warn");
      }
    }
  }, 5000);
}

async function initDatasetOutputDir() {
  try {
    const result = await bridgeFetch("/api/dataset/output-dir");
    if (result.path && state.dataset.outputPath === "Waiting for session") {
      state.dataset.outputPath = result.path;
      renderDatasetSession();
    }
  } catch (error) {
    appendLog(`DATASET_OUTPUT_DIR_ERROR ${error.message}`, "in");
  }
}

function startBridgeEvents() {
  if (state.eventSource) state.eventSource.close();
  const source = new EventSource(bridgeUrl(`/api/events?token=${encodeURIComponent(bridgeToken)}`));
  source.addEventListener("open", () => {
    queueTelemetryRecovery(state.activeSlot);
    window.dispatchEvent(new Event("gld-bridge-events-open"));
  });
  if (!telemetryVisibilityListenerInstalled) {
    telemetryVisibilityListenerInstalled = true;
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && state.bridgeAvailable) queueTelemetryRecovery(state.activeSlot);
    });
  }
  source.addEventListener("wireless_dataset", (event) => {
    window.dispatchEvent(new CustomEvent("gld-wireless-dataset", { detail: JSON.parse(event.data) }));
  });
  source.addEventListener("wireless_dataset_replay", (event) => {
    window.dispatchEvent(new CustomEvent("gld-wireless-dataset-replay", { detail: JSON.parse(event.data) }));
  });
  source.addEventListener("dataset_workflow", (event) => {
    window.dispatchEvent(new CustomEvent("gld-dataset-workflow", { detail: JSON.parse(event.data) }));
  });
  source.onerror = () => {
    if (!state.bridgeAvailable) return;
    setBadge(elements.connectionBadge, "bridge event lost", "warn");
  };
  source.addEventListener("serial_line", (event) => {
    const payload = JSON.parse(event.data);
    const slot = payload.slot || 1;
    if (Number.isSafeInteger(payload.telemetrySequence) && typeof payload.telemetryStream === "string") {
      queueTelemetryLine(slot, payload);
      return;
    }
    if (slot !== state.activeSlot) {
      updateFleetFromLine(slot, payload.line);
      return;
    }
    if (state.mock) return;
    handleLine(payload.line);
  });
  source.addEventListener("telemetry_poll_error", (event) => {
    const payload = JSON.parse(event.data);
    if ((payload.slot || 1) !== state.activeSlot || !state.polling) return;
    appendLog(`POLL_ERROR ${payload.message}`, "in");
    showBanner(`Polling latar berhenti: ${payload.message}`, "warn");
    stopPolling();
  });
  source.addEventListener("serial_tx", (event) => {
    const payload = JSON.parse(event.data);
    if ((payload.slot || 1) !== state.activeSlot) return;
    appendLog(payload.line, "out");
  });
  source.addEventListener("serial_status", (event) => {
    const payload = JSON.parse(event.data);
    const slot = payload.slot || 1;
    updateFleetFromLine(slot, "");
    if (slot !== state.activeSlot) return;
    state.connected = Boolean(payload.connected);
    if (!payload.connected) {
      clearSerialResponseWatch();
      clearSerialCommandQueue();
      resetDeviceSnapshot();
    }
    updateConnectionUi(payload.connected ? "connected" : "bridge ready", "ok");
    if (payload.port) elements.portLabel.textContent = payload.port;
  });
  source.addEventListener("serial_error", (event) => {
    const payload = JSON.parse(event.data);
    if ((payload.slot || 1) !== state.activeSlot) return;
    clearSerialResponseWatch();
    clearSerialCommandQueue();
    state.connected = false;
    resetDeviceSnapshot();
    appendLog(`SERIAL_ERROR ${payload.message}`, "in");
    setBadge(elements.connectionBadge, "serial error", "error");
    updateConnectionUi("serial error", "error");
  });
  source.addEventListener("upload_start", (event) => {
    const payload = JSON.parse(event.data);
    appendLog(`UPLOAD_START ${payload.cmd}`, "in");
    switchTab("log");
  });
  source.addEventListener("upload_line", (event) => {
    const payload = JSON.parse(event.data);
    appendLog(payload.line, "in");
  });
  source.addEventListener("upload_progress", (event) => {
    window.dispatchEvent(new CustomEvent("gld-upload-progress", { detail: JSON.parse(event.data) }));
  });
  source.addEventListener("upload_done", (event) => {
    const payload = JSON.parse(event.data);
    appendLog(`UPLOAD_DONE code=${payload.code}`, "in");
  });
  source.addEventListener("upload_error", (event) => {
    const payload = JSON.parse(event.data);
    appendLog(`UPLOAD_ERROR ${payload.message}`, "in");
  });
  source.addEventListener("mqtt_publish", (event) => {
    const payload = JSON.parse(event.data);
    appendLog(`MQTT_PUBLISH ${payload.topic} ${payload.payload}`, "in");
  });
  source.addEventListener("dataset_monitor", (event) => {
    const payload = JSON.parse(event.data);
    if (payload.status === "started") {
      setDatasetState(state.dataset.state === "Idle" ? "Monitor Ready" : state.dataset.state, "MQTT dataset monitor started", `Dataset monitor ${payload.host}:${payload.port}`);
    } else if (payload.status === "subscribed") {
      setDatasetState(state.dataset.state, "Subscribed to dataset MQTT topics", `Subscribed ${payload.topics?.length || 0} dataset topics`);
    }
  });
  source.addEventListener("dataset_mqtt", (event) => {
    const payload = JSON.parse(event.data);
    appendLog(`DATASET_MQTT ${payload.topic} ${payload.payload}`, "in");
    handleDatasetMqttEvent(payload);
  });
  source.addEventListener("dataset_saved", (event) => {
    const payload = JSON.parse(event.data);
    state.dataset.outputName = payload.filename || state.dataset.outputName;
    state.dataset.outputPath = payload.path || state.dataset.outputPath;
    state.dataset.saved = true;
    renderDatasetSession();
  });
  state.eventSource = source;
}

export async function refreshPorts(bridgeAlreadyChecked = false) {
  const oldText = elements.refreshPortsBtn.textContent;
  const previousPort = elements.portSelect.value;
  elements.refreshPortsBtn.textContent = "Scanning";
  elements.refreshPortsBtn.disabled = true;
  if (!state.bridgeAvailable && !bridgeAlreadyChecked) {
    await initBridge();
  }
  if (!state.bridgeAvailable) {
    appendLog(`PORT_SCAN_SKIPPED bridge is not reachable at ${DEFAULT_BRIDGE_ORIGIN}`, "in");
    elements.refreshPortsBtn.textContent = oldText;
    elements.refreshPortsBtn.disabled = false;
    return;
  }
  try {
    const result = await bridgeFetch("/api/ports");
    elements.portSelect.innerHTML = "";
    const ports = result.ports || [];
    if (!ports.length) {
      elements.portSelect.append(new Option("No serial ports", ""));
      ensureManualPortOption(false);
      updateSelectedPortDetail();
      return;
    }
    for (const port of ports) {
      const option = new Option(port.path, port.path);
      option.dataset.description = port.description || "";
      option.dataset.manufacturer = port.manufacturer || "";
      elements.portSelect.append(option);
    }
    const manual = ensureManualPortOption(false);
    const activeSlotPort = state.bridgeSlots?.[String(state.activeSlot)]?.port;
    const preferred = ports.find((port) => port.path === activeSlotPort)
      || ports.find((port) => port.path === previousPort)
      // A manually entered port is retained only as an option; it must not
      // silently override a port the bridge actually detected.
      || ports[0]
      || (manual ? { path: manual } : null);
    elements.portSelect.value = preferred.path;
    elements.portLabel.textContent = preferred.path;
    updateSelectedPortDetail();
    const scanned = ports.map((port) => port.path).join(", ");
    appendLog(`PORT_SCAN_OK ${scanned}${manual && !ports.some((port) => port.path.toUpperCase() === manual) ? ` manual=${manual}` : ""}`, "in");
  } catch (error) {
    appendLog(`PORT_SCAN_ERROR ${error.message}`, "in");
  } finally {
    elements.refreshPortsBtn.textContent = oldText;
    elements.refreshPortsBtn.disabled = false;
  }
}

export function updateConnectionUi(text, kind) {
  setBadge(elements.connectionBadge, text, kind);
  elements.connectBtn.disabled = state.connected || state.mock;
  elements.disconnectBtn.disabled = !state.connected && !state.mock;
  if (state.mock) {
    elements.portLabel.textContent = "mock";
    elements.portDetail.textContent = "Mock GLD telemetry source.";
    elements.sidePortSummary.textContent = "mock";
  } else if (state.bridgeAvailable) {
    elements.portLabel.textContent = elements.portSelect.value || "bridge";
    updateSelectedPortDetail();
  } else {
    elements.portLabel.textContent = state.connected ? "selected" : "browser selected";
    elements.portDetail.textContent = state.connected ? "Browser-selected serial port." : "No serial port selected.";
    elements.sidePortSummary.textContent = state.connected ? "browser serial" : "No port selected";
  }
  syncDeviceSummary();
  renderFleetPanel();
}

export function updateSelectedPortDetail() {
  const option = elements.portSelect.selectedOptions[0];
  if (!option || !option.value) {
    elements.portDetail.textContent = state.bridgeAvailable ? "No serial port selected." : "Bridge not connected.";
    elements.portLabel.textContent = state.bridgeAvailable ? "bridge" : "browser selected";
    elements.sidePortSummary.textContent = "No port selected";
    return;
  }
  const parts = [option.value];
  if (option.dataset.manual === "true") parts.push("manual override");
  if (option.dataset.description) parts.push(option.dataset.description);
  if (option.dataset.manufacturer) parts.push(option.dataset.manufacturer);
  elements.portDetail.textContent = parts.join(" - ");
  elements.portLabel.textContent = option.value;
  elements.sidePortSummary.textContent = option.value;
}

function normalizePortName(value) {
  return String(value || "").trim().toUpperCase();
}

export async function connectSerial() {
  if (state.bridgeAvailable) {
    try {
      const connected = await connectBridgeSerialOnly({ resetSnapshot: true, openSetupOnMissingPort: true });
      if (!connected) return;
      resetSerialLiveness();
      await wait(180);
      await sendCommand("APP_PING");
      await wait(300);
      await sendCommand("GET_INFO");
      await wait(300);
      await sendCommand("GET_STATUS");
      await sendCommand("GET_QC_STATUS");
      setSetupOpen(false);
    } catch (error) {
      appendLog(`CONNECT_ERROR ${error.message}`, "in");
      setBadge(elements.connectionBadge, "error", "error");
    }
    return;
  }

  if (!("serial" in navigator)) {
    setBadge(elements.connectionBadge, "Web Serial unavailable", "error");
    appendLog("Browser does not expose Web Serial. Use Chrome or Edge over localhost/HTTPS.", "in");
    return;
  }
  try {
    const ports = await navigator.serial.getPorts();
    state.port = ports[0] || await navigator.serial.requestPort();
    await state.port.open({ baudRate: 115200, bufferSize: 4096 });
    state.writer = state.port.writable.getWriter();
    state.connected = true;
    resetSerialLiveness();
    updateConnectionUi("connected", "ok");
    readLoop();
    await sendCommand("APP_PING");
    await wait(300);
    await sendCommand("GET_INFO");
    await wait(300);
    await sendCommand("GET_STATUS");
    await sendCommand("GET_QC_STATUS");
    setSetupOpen(false);
  } catch (error) {
    setBadge(elements.connectionBadge, "error", "error");
    appendLog(`CONNECT_ERROR ${error.message}`, "in");
  }
}

export async function connectBridgeSerialOnly({ resetSnapshot = false, openSetupOnMissingPort = false } = {}) {
  const port = elements.portSelect.value;
  if (!port) {
    if (openSetupOnMissingPort) setSetupOpen(true);
    appendLog("CONNECT_SKIPPED select a COM port first", "in");
    return false;
  }
  if (resetSnapshot) {
    resetDeviceSnapshot();
  }
  await bridgeFetch("/api/serial/connect", {
    method: "POST",
    body: JSON.stringify({ port, baud: 115200, slot: state.activeSlot })
  });
  state.connected = true;
  updateConnectionUi("connected", "ok");
  saveUiSession({ port, connected: true });
  return true;
}

async function readLoop() {
  try {
    state.reader = state.port.readable.getReader();
    while (state.connected) {
      const { value, done } = await state.reader.read();
      if (done) break;
      if (value) processChunk(decoder.decode(value, { stream: true }));
    }
  } catch (error) {
    if (state.connected) appendLog(`READ_ERROR ${error.message}`, "in");
  } finally {
    if (state.reader) {
      try { state.reader.releaseLock(); } catch {}
      state.reader = null;
    }
  }
}

function processChunk(text) {
  state.buffer += text;
  const parts = state.buffer.split(/\r?\n/);
  state.buffer = parts.pop() || "";
  parts.forEach(handleLine);
}

export async function disconnectSerial() {
  clearSerialResponseWatch();
  stopPolling();
  saveUiSession({ connected: false });
  if (state.bridgeAvailable) {
    await bridgeFetch("/api/serial/disconnect", { method: "POST", body: JSON.stringify({ slot: state.activeSlot }) }).catch((error) => {
      appendLog(`DISCONNECT_ERROR ${error.message}`, "in");
    });
    state.connected = false;
    resetDeviceSnapshot();
    updateConnectionUi("bridge ready", "ok");
    return;
  }

  state.connected = false;
  resetDeviceSnapshot();
  try {
    if (state.reader) await state.reader.cancel();
  } catch {}
  try {
    if (state.writer) state.writer.releaseLock();
  } catch {}
  state.writer = null;
  try {
    if (state.port) await state.port.close();
  } catch {}
  state.port = null;
  updateConnectionUi("disconnected", "");
}

export function ensureManualPortOption(select = true) {
  const manual = normalizePortName(elements.manualPortInput.value);
  if (!/^COM\d+$/i.test(manual)) {
    appendLog(`MANUAL_PORT_REJECTED invalid COM port: ${elements.manualPortInput.value}`, "in");
    return "";
  }
  let option = Array.from(elements.portSelect.options).find((item) => item.value.toUpperCase() === manual);
  if (!option) {
    option = new Option(`${manual} (manual)`, manual);
    option.dataset.manual = "true";
    elements.portSelect.append(option);
  }
  if (select) {
    elements.portSelect.value = manual;
    updateSelectedPortDetail();
    appendLog(`MANUAL_PORT_SELECTED ${manual}`, "in");
  }
  return manual;
}
