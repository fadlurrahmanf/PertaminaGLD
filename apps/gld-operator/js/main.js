// GLD Operator entry point: wires DOM events and boots the app. Imports
// pull in every feature module; several are stubs until their milestone
// lands (see each module's header comment), so this file needs no further
// edits as those modules are fleshed out.

import { $, elements, state, SERIAL_RESPONSE_TIMEOUT_MS, DATASET_RUNTIME_READY_TIMEOUT_MS, DATASET_WAITING_STUCK_MS, loadTimeoutOverrides, applyTimeoutOverrides } from "./state.js";
import { setBadge, showBanner, hideBanner, withBusy, switchTab, setPanelOpen, numberField, saveForm, loadForm, exportLog, stamp, showAlert, showConfirm, initAppModal, appendLog, loadUiSession, togglePauseLog, applyLogPauseVisibility } from "./ui.js";
import { initTheme, toggleTheme } from "./theme.js";
import {
  initBridge, startBridgeHealthPoll, refreshPorts, ensureManualPortOption,
  updateSelectedPortDetail, connectSerial, disconnectSerial
} from "./bridge-client.js";
import { requireUnlock } from "./security.js";
import { modelBindingState } from "./model-binding.js";
import {
  sendCommand, applyAndAlert, setSensorPowerAndWait, setAlarmModeAndWait, setAlarmEnableAndWait, setManualAlarmAndWait, togglePolling, stopPolling, renderSensorCheck, toggleAlarmMute, updateAlarmState, updateTelemetryCollectionProgress
} from "./serial-protocol.js?v=20261201-target-ch-readback";
import { drawChart, renderLegend, exportCsv } from "./chart.js";
import { resetNullingChart, renderNullingChart } from "./nulling-chart.js";
import { applyNullingConfig, requestFullNulling, requestManualNullingRetry, requestFailedNullingRetry, updateNullingMeta, renderNullingChannels, toggleNullingLogPause, applyNullingLogPauseVisibility, copyNullingLog, exportNullingLog, resetNullingMcpIndicator } from "./nulling.js";
import {
  renderDatasetSession, applyGldSettings, publishDatasetCommand, confirmDatasetConfig,
  downloadDatasetCsv, openDatasetFolder, clearDatasetSession, useLocalhost,
  testMqttBroker, saveSessionLog, refreshDatasetWaitingState,
  beginDatasetSwitch, markDatasetWizardStarted, initDatasetWizard, refreshGldAesKeyStatus, syncGldAesKey
} from "./dataset.js?v=20260811-aes-provision-status-1";
import { loadManifestFile, uploadFirmware, initFirmwareUploadDialog, injectDeviceId, injectChAddress, applyLoraConfig, checkPortLock } from "./firmware.js?v=20261125-gld4-upload-readback";
import { syncDeviceSummary, renderFleetPanel, addFleetSlot } from "./fleet.js";
import { toggleMock } from "./mock.js";
import { initQcTab, switchQcTab, switchQcGroup, restoreQcLatch } from "./qc.js";

function requestFullNullingWithRealtime() {
  if (!state.polling) togglePolling();
  requestFullNulling();
}

function setupEvents() {
  let resumePollingAfterPageRestore = false;
  let pageHideStop = Promise.resolve(true);
  window.addEventListener("pagehide", (event) => {
    resumePollingAfterPageRestore = Boolean(event.persisted && state.polling);
    pageHideStop = stopPolling();
  });
  window.addEventListener("pageshow", async (event) => {
    if (!event.persisted || !resumePollingAfterPageRestore) return;
    resumePollingAfterPageRestore = false;
    if (await pageHideStop && state.connected && !state.polling) togglePolling();
  });
  elements.portSetupBtn.addEventListener("click", () => {
    setPanelOpen(elements.setupPanel, true);
    if (state.bridgeAvailable) refreshPorts(true);
  });
  $("firmwareUploadBtn")?.addEventListener("click", async () => {
    if (!state.bridgeAvailable) await initBridge();
    await uploadFirmware();
  });
  document.querySelectorAll("[data-close-dialog]").forEach((node) => {
    node.addEventListener("click", () => setPanelOpen($(node.dataset.closeDialog), false));
  });
  $("opsPanelBtn")?.addEventListener("click", () => setPanelOpen($("opsPanel"), true));
  $("restartGldBtn")?.addEventListener("click", async () => {
    const confirmed = await showConfirm(
      "Restart GLD sekarang? Board akan reboot, koneksi serial terputus sesaat, dan mode kembali ke default setelah boot.",
      "warn",
      "Restart GLD"
    );
    if (!confirmed) return;
    const button = $("restartGldBtn");
    await withBusy(button, "Restarting...", () => applyAndAlert("RESTART", "RESTART", "Restart GLD"));
  });
  $("runningSettingsBtn")?.addEventListener("click", () => {
    setPanelOpen($("runningSettingsPanel"), true);
    refreshGldAesKeyStatus();
  });
  $("bindModelToNullingProfileBtn")?.addEventListener("click", async () => {
    const binding = modelBindingState(state.status);
    if (binding.reason === "model_not_approved") {
      await showAlert(binding.text, "error", "Bind Model to Nulling Profile");
      return;
    }
    const profileId = state.status?.model?.activeNullingProfileId;
    const testWarning = state.status?.model?.testInferenceEnabled === true &&
      state.status?.model?.productionApproved === false
      ? "MODEL UJI: belum tervalidasi untuk produksi. Hasil dan alarm dapat dikirim normal. " : "";
    const confirmed = await showConfirm(
      `${testWarning}Use the latest complete Nulling profile${Number.isFinite(profileId) ? ` #${profileId}` : ""} for the installed model? This saves an explicit NVS binding. A later Nulling run will require this action again.`,
      "warn",
      "Bind Model to Nulling Profile"
    );
    if (!confirmed) return;
    await withBusy($("bindModelToNullingProfileBtn"), "Binding...", async () => {
      await applyAndAlert("BIND_MODEL_TO_ACTIVE_NULLING_PROFILE", "BIND_MODEL_TO_ACTIVE_NULLING_PROFILE", "Bind Model to Nulling Profile");
      sendCommand("GET_STATUS");
    });
  });
  $("datasetSettingsBtn")?.addEventListener("click", () => {
    setPanelOpen($("datasetSettingsPanel"), true);
    refreshGldAesKeyStatus();
  });
  $("nullingSettingsBtn")?.addEventListener("click", () => setPanelOpen($("nullingSettingsPanel"), true));
  $("themeToggleBtn")?.addEventListener("click", toggleTheme);
  elements.connectBtn.addEventListener("click", () => withBusy(elements.connectBtn, "Connecting...", connectSerial));
  elements.disconnectBtn.addEventListener("click", () => state.mock ? toggleMock() : disconnectSerial());
  elements.refreshPortsBtn.addEventListener("click", () => refreshPorts());
  elements.useManualPortBtn.addEventListener("click", () => ensureManualPortOption(true));
  elements.manualPortInput.addEventListener("change", saveForm);
  elements.portSelect.addEventListener("change", updateSelectedPortDetail);
  document.querySelectorAll(".poll-btn").forEach((button) => button.addEventListener("click", togglePolling));
  bindChartRangeSlider(elements.rangeSelect, $("rangeValue"));
  bindChartRangeSlider($("datasetRangeSelect"), $("datasetRangeValue"));
  $("clearChartBtn").addEventListener("click", () => {
    state.history = [];
    updateTelemetryCollectionProgress();
    drawChart();
  });
  $("datasetClearChartBtn")?.addEventListener("click", () => {
    state.history = [];
    updateTelemetryCollectionProgress();
    drawChart();
  });
  $("exportCsvBtn").addEventListener("click", exportCsv);
  $("datasetExportCsvBtn")?.addEventListener("click", exportCsv);
  ["chartYAxisFixed", "chartYAxisMin", "chartYAxisMax"].forEach((id) => {
    $(id)?.addEventListener("change", drawChart);
  });
  $("pauseLogBtn")?.addEventListener("click", togglePauseLog);
  $("downloadLogBtn").addEventListener("click", exportLog);
  $("pauseNullingLogBtn")?.addEventListener("click", toggleNullingLogPause);
  $("copyNullingLogBtn")?.addEventListener("click", () => { void copyNullingLog(); });
  $("downloadNullingLogBtn")?.addEventListener("click", exportNullingLog);
  $("clearLogBtn").addEventListener("click", () => {
    state.logs = [];
    elements.serialLog.textContent = "";
  });
  $("clearNullingBtn").addEventListener("click", () => {
    state.nullingLogs = [];
    state.nullingLogPausedCount = 0;
    elements.nullingLog.textContent = "";
    resetNullingChart();
    applyNullingLogPauseVisibility();
    elements.nullingSummary.textContent = "No nulling activity.";
    resetNullingMcpIndicator();
    updateNullingMeta();
    renderNullingChannels();
  });
  $("refreshSensorCheckBtn").addEventListener("click", () => withBusy(
    $("refreshSensorCheckBtn"),
    "Refreshing...",
    () => sendCommand("GET_STATUS")
  ));
  $("clearSensorCheckBtn").addEventListener("click", () => {
    state.status = null;
    state.bootDiagnostics = { reportSeen: false, bootRows: {}, probes: {}, lastLine: "" };
    renderSensorCheck();
  });
  $("applyConfigBtn").addEventListener("click", () => withBusy($("applyConfigBtn"), "Applying...", applyGldSettings));
  $("syncAesKeyBtn").addEventListener("click", () => withBusy($("syncAesKeyBtn"), "Syncing...", syncGldAesKey));
  $("syncRunningAesKeyBtn")?.addEventListener("click", () => withBusy($("syncRunningAesKeyBtn"), "Provisioning...", syncGldAesKey));
  $("refreshRunningAesKeyBtn")?.addEventListener("click", () => withBusy($("refreshRunningAesKeyBtn"), "Refreshing...", refreshGldAesKeyStatus));
  $("applyNullingConfigBtn").addEventListener("click", applyNullingConfig);
  $("refreshNullingConfigBtn").addEventListener("click", () => sendCommand("GET_STATUS"));
  $("retryNullingBtn")?.addEventListener("click", async () => {
    try {
      if (!state.polling) togglePolling();
      await withBusy($("retryNullingBtn"), "Memulai ulang…", requestManualNullingRetry);
    } catch (error) {
      await showAlert(`Retry Nulling gagal: ${error.message}`, "error", "Retry Nulling");
    }
  });
  $("retryFailedNullingBtn")?.addEventListener("click", async () => {
    try {
      if (!state.polling) togglePolling();
      await withBusy($("retryFailedNullingBtn"), "Mengulang gagal…", requestFailedNullingRetry);
    } catch (error) {
      await showAlert(`Retry Failed gagal: ${error.message}`, "error", "Retry Failed");
    }
  });
  $("switchDatasetBtn").addEventListener("click", () => withBusy($("switchDatasetBtn"), "Switching...", beginDatasetSwitch));
  $("startDatasetBtn").addEventListener("click", () => {
    markDatasetWizardStarted();
    if (!state.polling) togglePolling();
    withBusy($("startDatasetBtn"), "Starting...", () => publishDatasetCommand("START_DATASET"));
  });
  $("stopDatasetBtn").addEventListener("click", () => withBusy($("stopDatasetBtn"), "Stopping...", () => publishDatasetCommand("STOP_DATASET")));
  $("confirmDatasetConfigBtn").addEventListener("click", () => withBusy($("confirmDatasetConfigBtn"), "Confirming...", confirmDatasetConfig));
  $("downloadDatasetCsvBtn").addEventListener("click", downloadDatasetCsv);
  $("openDatasetFolderBtn").addEventListener("click", () => withBusy($("openDatasetFolderBtn"), "Opening...", openDatasetFolder));
  $("clearDatasetSessionBtn").addEventListener("click", clearDatasetSession);
  $("useThisPcBtn").addEventListener("click", () => withBusy($("useThisPcBtn"), "Reading PC info...", useLocalhost));
  $("unlockExpertBtn").addEventListener("click", () => requireUnlock());
  $("sendRawBtn").addEventListener("click", () => {
    const command = $("rawCommand").value.trim();
    if (command) sendCommand(command);
  });
  $("rawCommand").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !$("sendRawBtn").disabled) $("sendRawBtn").click();
  });
  initFirmwareUploadDialog();
  $("injectIdBtn")?.addEventListener("click", () => withBusy($("injectIdBtn"), "Injecting...", injectDeviceId));
  $("injectChBtn")?.addEventListener("click", () => withBusy($("injectChBtn"), "Applying...", injectChAddress));
  $("applyLoraConfigBtn")?.addEventListener("click", () => withBusy($("applyLoraConfigBtn"), "Applying...", applyLoraConfig));
  $("checkPortLockBtn")?.addEventListener("click", () => withBusy(elements.checkPortLockBtn, "Checking...", checkPortLock));
  $("testMqttBtn")?.addEventListener("click", () => withBusy(elements.testMqttBtn, "Testing...", testMqttBroker));
  elements.globalBannerDismiss.addEventListener("click", hideBanner);
  $("applyTimeoutsBtn")?.addEventListener("click", () => {
    applyTimeoutOverrides(numberField("timeoutSerialResponseMs"), numberField("timeoutDatasetReadyMs"), numberField("timeoutDatasetStuckMs"));
    showBanner("Timeout settings applied.", "ok");
    showAlert("Timeout settings applied.", "ok", "Timeout Settings");
  });
  elements.addSlotBtn.addEventListener("click", addFleetSlot);
  elements.runNullingNowBtn.addEventListener("click", () => {
    switchTab("nulling");
    requestFullNullingWithRealtime();
  });
  for (const container of [elements.sensorChannelsLeft, elements.sensorChannelsRight]) {
    container?.addEventListener("click", async (event) => {
      const button = event.target.closest("[data-sensor-power-channel]");
      if (!button || button.disabled) return;
      if (!await requireUnlock()) return;
      const channel = Number(button.dataset.sensorPowerChannel);
      const enabled = button.dataset.sensorPowerEnabled === "true";
      try {
        await withBusy(button, "Menunggu…", async () => {
          await setSensorPowerAndWait(channel, enabled);
        });
      } catch (error) {
        showBanner(`Power ${enabled ? "ON" : "OFF"} belum terkonfirmasi: ${error.message}`, "warn");
      }
    });
  }
  for (const [id, enabled] of [["sensorPowerAllOnBtn", true], ["sensorPowerAllOffBtn", false]]) {
    $(id)?.addEventListener("click", async () => {
      if (!await requireUnlock()) return;
      const button = $(id);
      try {
        await withBusy(button, "Menunggu…", async () => {
          await setSensorPowerAndWait("all", enabled);
        });
      } catch (error) {
        showBanner(`Power semua modul belum terkonfirmasi: ${error.message}`, "warn");
      }
    });
  }
  $("alarmModeApplyBtn")?.addEventListener("click", async () => {
    if (!await requireUnlock()) return;
    const button = $("alarmModeApplyBtn");
    const mode = $("alarmModeSelect")?.value === "manual" ? "manual" : "auto";
    try {
      await withBusy(button, "Menunggu…", async () => {
        await setAlarmModeAndWait(mode);
      });
    } catch (error) {
      showBanner(`Mode alarm ${mode.toUpperCase()} belum diterapkan: ${error.message}`, "warn");
    }
  });
  $("alarmEnableToggleBtn")?.addEventListener("click", async () => {
    if (!await requireUnlock()) return;
    const button = $("alarmEnableToggleBtn");
    const next = state.status?.alarmControl?.alarmEnabled !== true;
    if (!next) {
      const ok = await showConfirm(
        "Matikan Alarm Inferensi? Saat OFF, hasil inferensi SELALU dilaporkan clean air (UI, MQTT/Gateway/LoRa, dan output alarm fisik) walau ada gas. Reboot mengembalikan ON.",
        "warn", "Alarm Inferensi OFF");
      if (!ok) return;
    }
    try {
      await withBusy(button, "Menunggu…", async () => {
        await setAlarmEnableAndWait(next);
      });
    } catch (error) {
      showBanner(`Alarm Inferensi ${next ? "ON" : "OFF"} belum diterapkan: ${error.message}`, "warn");
    }
  });
  for (const [id, enabled] of [["manualAlarmOnBtn", true], ["manualAlarmOffBtn", false]]) {
    $(id)?.addEventListener("click", async () => {
      if (!await requireUnlock()) return;
      const button = $(id);
      try {
        await withBusy(button, "Menunggu…", async () => {
          await setManualAlarmAndWait(enabled);
        });
      } catch (error) {
        showBanner(`Alarm manual ${enabled ? "ON" : "OFF"} belum diterapkan: ${error.message}`, "warn");
      }
    });
  }
  $("saveSessionLogBtn")?.addEventListener("click", () => saveSessionLog(state.dataset.sessionId || stamp(), "serial"));

  document.querySelectorAll("[data-command]").forEach((button) => {
    button.addEventListener("click", () => sendCommand(button.dataset.command));
  });
  document.querySelectorAll("[data-mode]").forEach((button) => {
    button.addEventListener("click", () => {
      const mode = button.dataset.mode;
      if (mode === "nulling") requestFullNullingWithRealtime();
      else if (mode === "inference" && Number.isInteger(state.status?.hotspotStations ?? state.info?.hotspotStations)) {
        withBusy(button, "Memeriksa mode…", () => applyAndAlert("SET_MODE inference", "SET_MODE", "Pindah ke Running"));
      } else sendCommand(`SET_MODE ${mode}`);
    });
  });
  document.querySelectorAll(".tab").forEach((button) => {
    button.addEventListener("click", () => {
      switchTab(button.dataset.tab);
      if (button.dataset.tab === "qc") sendCommand("GET_QC_STATUS");
    });
  });
  document.querySelectorAll("input").forEach((input) => {
    if (input.id !== "datasetNullingFirst") input.addEventListener("change", saveForm);
  });
  window.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    document.querySelectorAll(".drawer.open").forEach((panel) => setPanelOpen(panel, false));
    document.querySelectorAll(".modal.open").forEach((panel) => {
      if (panel.id === "appModal") return;
      setPanelOpen(panel, false);
    });
  });
  window.addEventListener("resize", drawChart);
}

function bindChartRangeSlider(slider, output) {
  if (!slider || !output) return;
  const sync = () => {
    const minutes = Math.max(1, Math.round((Number(slider.value) || 60) / 60));
    const text = `${minutes} min`;
    output.value = text;
    output.textContent = text;
    slider.setAttribute("aria-valuetext", text);
    drawChart();
  };
  slider.addEventListener("input", sync);
  sync();
}

// Restores the operator's last session (active tab, QC sub-tab/latch, and -
// if the local bridge is reachable - the previously connected COM port and
// polling state) instead of always starting from a blank Running tab. The
// GLD itself doesn't buffer historical telemetry/nulling logs for replay, so
// this puts the UI back where the operator left it and lets fresh data
// (GET_STATUS, GET_QC_STATUS) repopulate it, rather than reconstructing
// exactly what was on screen at the moment of refresh.
async function restoreSession(session) {
  if (session.qcActiveGroup) switchQcGroup(session.qcActiveGroup);
  if (session.qcActiveTab) switchQcTab(session.qcActiveTab);
  if (session.qcLatchOn) restoreQcLatch(true);

  const validTabIds = new Set(Array.from(document.querySelectorAll(".view")).map((view) => view.id));
  if (session.activeTab && validTabIds.has(session.activeTab)) switchTab(session.activeTab);

  if (!state.bridgeAvailable || !session.connected || !session.port) return;
  const hasPort = Array.from(elements.portSelect.options).some((option) => option.value === session.port);
  if (!hasPort) {
    appendLog(`AUTO_RECONNECT_SKIPPED port ${session.port} not found`, "in");
    return;
  }
  elements.portSelect.value = session.port;
  updateSelectedPortDetail();
  try {
    await connectSerial();
    if (session.polling) togglePolling();
    if (session.activeTab === "qc") sendCommand("GET_QC_STATUS");
  } catch (error) {
    appendLog(`AUTO_RECONNECT_ERROR ${error.message}`, "in");
  }
}

async function bootstrap() {
  const session = loadUiSession();
  loadForm();
  loadTimeoutOverrides();
  if ($("timeoutSerialResponseMs")) {
    $("timeoutSerialResponseMs").value = SERIAL_RESPONSE_TIMEOUT_MS;
    $("timeoutDatasetReadyMs").value = DATASET_RUNTIME_READY_TIMEOUT_MS;
    $("timeoutDatasetStuckMs").value = DATASET_WAITING_STUCK_MS;
  }
  initTheme();
  initAppModal();
  stopPolling();
  setupEvents();
  renderFleetPanel();
  renderLegend([]);
  initDatasetWizard();
  renderDatasetSession();
  setInterval(refreshDatasetWaitingState, 1000);
  updateNullingMeta();
  renderNullingChannels();
  renderNullingChart();
  applyNullingLogPauseVisibility();
  initQcTab();
  renderSensorCheck();
  drawChart();
  updateAlarmState(false);
  syncDeviceSummary();
  await initBridge();
  startBridgeHealthPoll();
  await restoreSession(session);
  // Optional transport: its load/render failure cannot stop established flows.
  import("./wireless-dataset.js?v=20261102-dual-recording")
    .then(({ initWirelessDataset }) => initWirelessDataset())
    .catch((error) => appendLog(`WIRELESS_UI_UNAVAILABLE ${error.message}`, "in"));
  import("./dataset-workflow.js?v=20261112-average-history-v8")
    .then(({ initDatasetWorkflow }) => initDatasetWorkflow())
    .catch((error) => appendLog(`WORKFLOW_UI_UNAVAILABLE ${error.message}`, "in"));
  // Local visual/device-contract simulation.  It is opt-in by URL and never
  // opens a COM port or sends a command to a physical GLD.
  if (new URLSearchParams(window.location.search).get("mock") === "1" && !state.mock) {
    toggleMock();
  }
  if (!window.isSecureContext) {
    console.info("WEB_SERIAL_NOTE Serve this page from http://127.0.0.1 or HTTPS for Web Serial.");
  }
  if (!state.bridgeAvailable && !("serial" in navigator)) {
    setBadge(elements.connectionBadge, "Web Serial unavailable", "warn");
  }
}

bootstrap();
