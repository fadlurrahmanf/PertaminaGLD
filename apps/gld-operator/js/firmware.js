// Firmware tab: manifest load/validate, PlatformIO upload with COM-lock
// preflight, and device ID injection.

import { $, elements, state } from "./state.js";
import { appendLog, getField, switchTab, showBanner, showConfirm } from "./ui.js";
import { bridgeFetch, refreshPorts, updateSelectedPortDetail, connectBridgeSerialOnly, connectSerial, disconnectSerial, holdGld4UploadSerial } from "./bridge-client.js";
import { applyAndAlert, sendCommand } from "./serial-protocol.js";
import { requireUnlock } from "./security.js";
import { restoreGldConfigAfterReset } from "./dataset.js";

const GLD_MODEL_SLOTS = {
  model_1: { label: "Model 1", available: true, environment: "gld_model_1", detail: "Board 1 — Kelas: Clean Air, LPG." },
  model_2: { label: "Model 2", available: true, environment: "gld_model_2", detail: "Board 2 — Kelas: Clean Air, LPG." },
  model_3: { label: "Model 3", available: true, environment: "gld_model_3", detail: "Board 3 — Kelas: Clean Air, LPG." },
  model_1_dataset_wifi: { label: "Model 1 Hotspot Dataset 500 ms", available: true, environment: "gld_model_1_dataset_wifi", detail: "GLD1 Board 1 — Mode Dataset khusus; catu eksternal/24 V dan profil nulling tersimpan valid. Pertahankan NVS." },
  model_2_dataset_wifi: { label: "Model 2 Hotspot Dataset 500 ms", available: true, environment: "gld_model_2_dataset_wifi", detail: "GLD1 Board 2 — Mode Dataset khusus; catu eksternal/24 V dan profil nulling tersimpan valid. Pertahankan NVS." },
  model_3_dataset_wifi: { label: "Model 3 Hotspot Dataset 500 ms", available: true, environment: "gld_model_3_dataset_wifi", detail: "GLD1 Board 3 — Mode Dataset khusus; catu eksternal/24 V dan profil nulling tersimpan valid. Pertahankan NVS." },
  model_1_dataset_replay_wifi: { label: "Model 1 Hotspot buffer 5 menit", available: true, environment: "gld_model_1_dataset_replay_wifi", detail: "GLD1 Board 1 — Tahap 2, RAM replay 5 menit. Memerlukan paket replay yang sudah dibuild; pertahankan NVS." },
  model_2_dataset_replay_wifi: { label: "Model 2 Hotspot buffer 5 menit", available: true, environment: "gld_model_2_dataset_replay_wifi", detail: "GLD1 Board 2 — Tahap 2, RAM replay 5 menit. Memerlukan paket replay yang sudah dibuild; pertahankan NVS." },
  model_3_dataset_replay_wifi: { label: "Model 3 Hotspot buffer 5 menit", available: true, environment: "gld_model_3_dataset_replay_wifi", detail: "GLD1 Board 3 — Tahap 2, RAM replay 5 menit. Memerlukan paket replay yang sudah dibuild; pertahankan NVS." },
  model_1_dataset_workflow_wifi: { label: "Model 1 — Board 1 (LPG, Clean Air)", available: true, environment: "gld_model_1_dataset_workflow_wifi", detail: "Gunakan catu 24 V; pertahankan NVS." },
  model_2_dataset_workflow_wifi: { label: "Model 2 — Board 2 (LPG, Clean Air)", available: true, environment: "gld_model_2_dataset_workflow_wifi", detail: "Gunakan catu 24 V; pertahankan NVS." },
  model_3_dataset_workflow_wifi: { label: "Model 3 — Board 3 (LPG, Clean Air)", available: true, environment: "gld_model_3_dataset_workflow_wifi", detail: "Gunakan catu 24 V; pertahankan NVS." },
  model_1_h2_dataset_workflow_wifi: { label: "Model 1 (H2, LPG, Clean Air)", available: true, environment: "gld_model_1_h2_dataset_workflow_wifi", detail: "Disetujui operator untuk produksi; validasi gas pada board belum dilakukan. Nulling dan bind tetap diperlukan." },
  model_4: { label: "Model 4", available: false, detail: "Artefak dan package Model 4 belum tersedia." }
};

// Release gate stays closed until ATEX integration and physical checks pass.
// Never fall back to a GLD1 image.
const ATEX_MODEL_SLOTS = Object.fromEntries([1, 2, 3].map((model) => [
  `model_${model}_dataset_workflow_wifi`,
  { label: `Model ${model} — Board ${model}`, available: false,
    environment: `gld_atex_model_${model}_dataset_workflow_wifi`,
    detail: "Rilis Dataset Wi-Fi ATEX belum dibuka. Pilih board GLD4 untuk kandidat uji." }
]));

const GLD4_MODELS = new Map([1, 2, 3].map((model) => [String(model), {
  environment: `gld_atex_model_${model}_running_dataset_candidate`,
  label: `Model ${model} — LPG, Clean Air`,
}]));
const GLD4_BENCH_ENVIRONMENTS = new Set(Array.from(GLD4_MODELS.values(), ({ environment }) => environment));
let builtinPackageRequestId = 0;
let verifiedAtexPackage = null;
let gld4BenchUploadInProgress = false;
const isAtexWorkflow = (environment) => /^gld_atex_model_[123]_dataset_workflow_wifi$/.test(environment || "");

function isDatasetWifiEnvironment(environment) {
  return isAtexWorkflow(environment) || ["gld_model_1_dataset_wifi", "gld_model_2_dataset_wifi", "gld_model_3_dataset_wifi",
    "gld_model_1_dataset_replay_wifi", "gld_model_2_dataset_replay_wifi", "gld_model_3_dataset_replay_wifi",
    "gld_model_1_dataset_workflow_wifi", "gld_model_2_dataset_workflow_wifi", "gld_model_3_dataset_workflow_wifi", "gld_model_1_h2_dataset_workflow_wifi"].includes(environment);
}

function hasNativeWorkflowSerial(manifest) {
  return (isAtexWorkflow(manifest?.environment) || ["gld_model_1_dataset_workflow_wifi", "gld_model_2_dataset_workflow_wifi",
    "gld_model_3_dataset_workflow_wifi", "gld_model_1_h2_dataset_workflow_wifi"].includes(manifest?.environment))
    && manifest?.capabilities?.nativeSerial === true;
}

function requireUploadSlot(slot) {
  if (state.activeSlot !== slot) throw new Error("Slot GLD berubah saat upload; pilih kembali slot perangkat dan periksa statusnya.");
}

async function readNativeWorkflowInfo(port, slot, timeoutMs, expectedStream = null, statusOnly = false) {
  requireUploadSlot(slot);
  const checkPort = async () => {
    requireUploadSlot(slot);
    const serial = await bridgeFetch(`/api/serial/status?slot=${slot}`, { timeoutMs: 3_000 });
    if (!serial.connected || String(serial.port || "").toUpperCase() !== port.toUpperCase()) {
      throw new Error(`Koneksi COM ${port} belum terkonfirmasi pada slot ${slot}.`);
    }
    if (expectedStream !== null && serial.telemetryStream !== expectedStream) {
      throw new Error("Koneksi serial ATEX berubah saat verifikasi identitas.");
    }
    if (expectedStream !== null) requireUploadSlot(slot);
  };
  await checkPort();
  // The backend cursor excludes snapshots and serial lines retained from a
  // previous device/connection. Read the selected physical port, not the
  // browser's cached target field or an old SSE state.info notification.
  const before = await bridgeFetch(`/api/serial/recent?slot=${slot}`, { timeoutMs: 3_000 });
  if (!Number.isSafeInteger(before.sequence) || before.sequence < 0) throw new Error("Urutan log COM tidak valid; baca ulang identitas GLD.");
  let cursor = before.sequence;
  await bridgeFetch("/api/serial/write", {
    method: "POST", timeoutMs: 3_000, body: JSON.stringify({ slot, line: statusOnly ? "GET_STATUS" : "GET_INFO" })
  });
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    await checkPort();
    const recent = await bridgeFetch(`/api/serial/recent?slot=${slot}&after=${cursor}`, { timeoutMs: 3_000 });
    for (const item of recent.lines || []) {
      if (!Number.isSafeInteger(item.sequence) || item.sequence <= cursor) continue;
      cursor = item.sequence;
      const pattern = statusOnly ? /^GLD_STATUS_JSON\s+(\{.*\})\s*$/ : /^GLD_INFO_JSON\s+(\{.*\})\s*$/;
      const match = pattern.exec(String(item.line || "").trim());
      if (!match) continue;
      let info;
      try { info = JSON.parse(match[1]); } catch { throw new Error("GET_INFO GLD tidak valid; upload ditahan."); }
      if (statusOnly) {
        await checkPort();
        return info;
      }
      const deviceId = String(info?.deviceId || "").toUpperCase();
      if (!isGldId(deviceId)) throw new Error("ID dari GET_INFO GLD tidak valid; upload ditahan.");
      await checkPort();
      return { ...info, deviceId };
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  return null;
}

async function readAtexFreshIdentity(port, slot, timeoutMs, expectedStream, expectedDeviceId) {
  requireUploadSlot(slot);
  if (expectedDeviceId && !isGldId(expectedDeviceId)) throw new Error("ID ATEX tidak valid.");
  const result = await bridgeFetch("/api/serial/atex-identity", { method: "POST", timeoutMs,
    body: JSON.stringify({ slot, port, targetDeviceId: expectedDeviceId }) });
  requireUploadSlot(slot);
  if (result?.ok !== true || result.telemetryStream !== expectedStream || !result.identity ||
      typeof result.identity.nonce !== "string" || !/^[0-9a-f]{32}$/.test(result.identity.nonce)) {
    throw new Error("Koneksi serial ATEX berubah atau identitas nonce tidak valid.");
  }
  return result.identity;
}

async function verifyNativeWorkflowReadback(manifest, expectedDeviceId, port, slot) {
  const bench = GLD4_BENCH_ENVIRONMENTS.has(manifest.environment);
  if (isAtexWorkflow(manifest.environment) || bench) {
    requireUploadSlot(slot);
    let serial = await bridgeFetch(`/api/serial/status?slot=${slot}`, { timeoutMs: 3_000 });
    requireUploadSlot(slot);
    if (!serial.connected || String(serial.port || "").toUpperCase() !== port.toUpperCase() ||
        typeof serial.telemetryStream !== "string" || !serial.telemetryStream) {
      throw new Error("Identitas koneksi serial ATEX tidak tersedia atau port berubah.");
    }
    // A blank target means no pre-flash identity was available.  Read it
    // only after flash on the newly connected stream, then bind the nonce
    // challenge to that actual ID rather than sending an empty placeholder.
    let challengeDeviceId = expectedDeviceId;
    if (bench && !challengeDeviceId) {
      const info = await readNativeWorkflowInfo(port, slot, 35_000, serial.telemetryStream);
      if (!info) throw new Error(`Flash selesai, tetapi GET_INFO dari ${port} belum diterima.`);
      challengeDeviceId = info.deviceId;
    }
    let identity;
    const attempts = bench ? 4 : 1;
    for (let attempt = 1; attempt <= attempts; attempt++) {
      try {
        identity = await readAtexFreshIdentity(port, slot, 12_000, serial.telemetryStream, challengeDeviceId);
        break;
      } catch (error) {
        // GLD4 may still be scanning the sensor board at the first challenge.
        if (attempt === attempts || error.message !== "ATEX upload held: nonce identity response timed out") throw error;
        const current = await bridgeFetch(`/api/serial/status?slot=${slot}`, { timeoutMs: 3_000 });
        requireUploadSlot(slot);
        if (!current.connected || String(current.port || "").toUpperCase() !== port.toUpperCase() ||
            current.telemetryStream !== serial.telemetryStream) {
          throw new Error("Koneksi GLD4 berubah saat menunggu verifikasi setelah reboot.");
        }
        // The backend quarantines a sent nonce after timeout. Reopen the same
        // port to create a fresh stream before issuing another read-only nonce;
        // never retry on the ambiguous stream or repeat the flash.
        requireUploadSlot(slot);
        elements.portSelect.value = port;
        if (!(await connectBridgeSerialOnly({ resetSnapshot: true }))) {
          throw new Error(`Tidak dapat membuka kembali ${port} untuk verifikasi.`);
        }
        requireUploadSlot(slot);
        const fresh = await bridgeFetch(`/api/serial/status?slot=${slot}`, { timeoutMs: 3_000 });
        requireUploadSlot(slot);
        if (!fresh.connected || String(fresh.port || "").toUpperCase() !== port.toUpperCase() ||
            typeof fresh.telemetryStream !== "string" || !fresh.telemetryStream ||
            fresh.telemetryStream === serial.telemetryStream) {
          throw new Error("Sambungan baru untuk verifikasi GLD4 belum terkonfirmasi.");
        }
        serial = fresh;
      }
    }
    if (typeof manifest.firmwareVersion !== "string" || !manifest.firmwareVersion ||
        identity.firmwareVersion !== manifest.firmwareVersion) {
      throw new Error("Flash selesai, tetapi versi firmware nonce ATEX tidak cocok.");
    }
    const deviceId = String(identity.deviceId || "").toUpperCase();
    if (identity.boardProfile !== "GLD ATEX MotherBoardGLDVer2" || !isGldId(deviceId) ||
        (challengeDeviceId && deviceId !== challengeDeviceId)) {
      throw new Error("Flash selesai, tetapi identitas board atau ID ATEX tidak cocok.");
    }
    if (!verifiedAtexPackage || verifiedAtexPackage.environment !== manifest.environment ||
        identity.modelProfileId !== verifiedAtexPackage.profileId) {
      throw new Error("Flash selesai, tetapi profil model ATEX tidak cocok atau belum terbaca.");
    }
    return { ...identity, deviceId, model: { profileId: identity.modelProfileId } };
  }
  const info = await readNativeWorkflowInfo(port, slot, 35_000);
  if (!info) throw new Error(`Flash selesai, tetapi readback GET_INFO dari ${port} belum diterima.`);
  if (info.firmwareVersion !== manifest.firmwareVersion) {
    throw new Error(`Flash selesai, tetapi versi readback berbeda: expected ${manifest.firmwareVersion}, got ${info.firmwareVersion || "unknown"}.`);
  }
  if (expectedDeviceId && info.deviceId !== expectedDeviceId) {
    throw new Error(`Flash selesai, tetapi ID readback berbeda: expected ${expectedDeviceId}, got ${info.deviceId}.`);
  }
  return info;
}

function requiresGld1DowngradeReset(manifest) {
  return ["gld", "gld_model_1", "gld_model_2", "gld_model_3"].includes(manifest?.environment) &&
    manifest?.firmwareVersion === "0.8.38" &&
    manifest?.source?.gitCommit === "69a493c32d2500134a21e029820cd4addea1794a";
}

function updateFirmwareResetGuard() {
  const required = requiresGld1DowngradeReset(state.manifest);
  const bench = $("firmwareUploadEnv").value === "gld4";
  const reset = $("firmwareResetNvs");
  $("firmwareGld4ResetNvsHelp").hidden = !bench;
  if (bench) reset.checked = false;
  reset.disabled = bench;
  const warning = $("firmwareResetNvsWarning");
  const help = $("firmwareResetNvsHelp");
  if (warning) warning.hidden = !required;
  if (help) help.hidden = required || bench;
  const ready = Boolean(!gld4BenchUploadInProgress && state.manifest && /^COM\d+$/i.test($("firmwareUploadPort")?.value) &&
    (!bench || selectedGld4Firmware()?.environment === state.manifest.environment) &&
    (!(bench || isAtexWorkflow(state.manifest.environment)) || verifiedAtexPackage?.environment === state.manifest.environment));
  const consented = !required || reset.checked;
  // GLD4 keeps Upload clickable so the operator can see the exact blocker.
  // The click handler still enforces every admission check before flash.
  $("firmwareUploadConfirmBtn").disabled = bench ? false : (!ready || !consented);
  return ready && consented;
}

export async function loadManifestFile(fileList) {
  verifiedAtexPackage = null;
  const files = Array.from(fileList || []);
  if (!files.length) return;
  const manifestFile = files.find((file) => file.name === "manifest.json");
  if (!manifestFile) {
    state.manifest = null;
    state.manifestPackageFiles = new Map();
    $("manifestPreview").textContent = "Invalid package: manifest.json is missing.";
    return;
  }
  const text = await manifestFile.text();
  try {
    const manifest = JSON.parse(text);
    const binaries = new Map();
    for (const file of files) {
      if (file === manifestFile || file.name === "manifest.sha256") continue;
      if (binaries.has(file.name)) throw new Error(`duplicate package filename ${file.name}`);
      binaries.set(file.name, file);
    }
    state.manifest = manifest;
    state.manifestPackageFiles = binaries;
    $("packageDeviceId").value = manifest.deviceId || "";
    if (manifest.environment) $("firmwareEnv").value = manifest.environment;
    $("manifestPreview").textContent = JSON.stringify(manifest, null, 2);
  } catch (error) {
    state.manifest = null;
    state.manifestPackageFiles = new Map();
    $("manifestPreview").textContent = `Invalid manifest: ${error.message}`;
  }
}

function validateManifestForUpload(manifest, env, targetDeviceId) {
  if (!manifest) return "Select a complete schema-v2 firmware package directory first";
  if (!isGldId(targetDeviceId) && !(!targetDeviceId && String(manifest.deviceId || "").toUpperCase() === "ANY")) return "target GLD ID must be in 1001-FEFF";
  if (manifest.schemaVersion !== 2 || manifest.packageType !== "pertamina-gld-prebuilt-firmware") return "firmware package must use the trusted schema-v2 format";
  const manifestEnv = manifest.environment;
  if (manifestEnv !== env) return `manifest environment ${manifestEnv} does not match selected env ${env}`;
  const packageDeviceId = String(manifest.deviceId || "").toUpperCase();
  if (packageDeviceId !== "ANY" && packageDeviceId !== targetDeviceId) {
    return `manifest deviceId ${packageDeviceId} does not match target ID ${targetDeviceId}`;
  }
  if (String(manifest.chip || "").toLowerCase() !== "esp32s3") return `manifest chip ${manifest.chip} is not ESP32-S3`;
  if (!Array.isArray(manifest.flashFiles) || !manifest.flashFiles.length) return "manifest flashFiles is missing";
  for (const item of manifest.flashFiles) {
    if (!item || typeof item.path !== "string" || !state.manifestPackageFiles.has(item.path)) {
      return `package binary ${item?.path || "(unknown)"} is missing`;
    }
  }
  return "";
}

function arrayBufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunkSize = 0x8000;
  for (let offset = 0; offset < bytes.length; offset += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + chunkSize));
  }
  return btoa(binary);
}

async function readPackageFiles(manifest) {
  const encoded = {};
  for (const item of manifest.flashFiles) {
    const file = state.manifestPackageFiles.get(item.path);
    if (!file) throw new Error(`package binary ${item.path} is missing`);
    encoded[item.path] = typeof file === "string" ? file : arrayBufferToBase64(await file.arrayBuffer());
  }
  return encoded;
}

export async function checkPortLock() {
  const port = elements.portSelect.value || getField("manualPortInput");
  if (!port) {
    elements.firmwarePortStatus.textContent = "Select a COM port first.";
    return;
  }
  try {
    const result = await bridgeFetch(`/api/serial/port-status?port=${encodeURIComponent(port)}`);
    elements.firmwarePortStatus.textContent = result.free
      ? `${port}: free - ${result.message}`
      : `${port}: BUSY - ${result.message}`;
    return result;
  } catch (error) {
    elements.firmwarePortStatus.textContent = `Port check failed: ${error.message}`;
    return { free: false, message: error.message };
  }
}

function setUploadDialog(open) {
  const dialog = $("firmwareUploadDialog");
  dialog?.classList.toggle("open", open);
  dialog?.setAttribute("aria-hidden", String(!open));
}

function setUploadDialogStatus(message, state = "") {
  const status = $("firmwareUploadStatus");
  if (!status) return;
  status.textContent = message;
  status.dataset.state = state;
  status.setAttribute("aria-busy", String(state === "loading"));
}

function setUploadProgress(percent, label = "") {
  const wrap = $("firmwareUploadProgress");
  const bar = $("firmwareUploadProgressBar");
  const value = $("firmwareUploadProgressValue");
  const text = $("firmwareUploadProgressLabel");
  if (!wrap || !bar || !value || !text) return;
  const normalized = Math.max(0, Math.min(100, Number(percent) || 0));
  wrap.hidden = false;
  bar.value = normalized;
  value.textContent = `${normalized}%`;
  if (label) text.textContent = label;
}

export function handleFirmwareUploadProgress(payload) {
  const percent = Number(payload?.packagePercent);
  if (!Number.isFinite(percent)) return;
  // A 100% "Writing at" line only means the last byte reached the transport.
  // Keep the UI at 99% until esptool exits after its hash verification; this
  // prevents a dead serial link from looking like a completed firmware flash.
  const writingComplete = percent >= 100;
  setUploadProgress(
    writingComplete ? 99 : percent,
    writingComplete
      ? "Menunggu verifikasi flash…"
      : `Memprogram ${payload.filePath || "firmware"}…`,
  );
}

function selectedGld4Firmware() {
  return GLD4_MODELS.get($("firmwareGld4Model").value);
}

function selectedModelSlot(environment = "gld") {
  const slots = environment === "gld_atex" ? ATEX_MODEL_SLOTS : GLD_MODEL_SLOTS;
  return slots[$("firmwareUploadModel")?.value] || {
    label: "Pilih model", available: false,
    detail: "Pilih model yang sesuai board."
  };
}

function updateModelSelection() {
  const environment = $("firmwareUploadEnv")?.value;
  const gld4 = environment === "gld4";
  $("firmwareGld4ModelWrap").hidden = !gld4;
  $("firmwareUploadModelWrap").hidden = gld4;
  const selector = $("firmwareUploadModel");
  const status = $("firmwareUploadModelStatus");
  const supportsModel = environment === "gld" || environment === "gld_atex";
  const model = selectedModelSlot(environment);
  if (selector) selector.disabled = !supportsModel;
  if (status) {
    status.textContent = supportsModel
      ? `${environment === "gld_atex" ? "GLD ATEX" : "GLD1"} · ${model.label} — ${model.detail} Paket firmware: ${model.environment}.`
      : "Pilihan model tidak diterapkan untuk package release ini.";
  }
  return supportsModel ? model : null;
}

async function refreshFirmwareUploadPorts() {
  const portSelect = $("firmwareUploadPort");
  if (!portSelect) return "";
  const previouslySelected = String(portSelect.value || elements.portSelect.value || getField("manualPortInput") || "");
  try {
    const result = await bridgeFetch("/api/ports");
    const ports = Array.isArray(result.ports) ? result.ports : [];
    portSelect.replaceChildren(...ports.map((port) => {
      const path = String(port.path || "").toUpperCase();
      const detail = port.description ? ` — ${port.description}` : "";
      return new Option(`${path}${detail}`, path, false, path === previouslySelected.toUpperCase());
    }));
    if (!ports.length) portSelect.append(new Option("No serial ports detected", ""));
    return portSelect.value;
  } catch (error) {
    // Fall back to the Port Setup list when the bridge scan itself is unavailable.
    portSelect.replaceChildren(...Array.from(elements.portSelect.options).map((option) =>
      new Option(option.text, option.value, false, option.value === previouslySelected)
    ));
    return portSelect.value;
  }
}

export async function uploadFirmware() {
  switchTab("expert");
  if (state.bridgeAvailable) await refreshPorts(true);
  const portSelect = $("firmwareUploadPort");
  await refreshFirmwareUploadPorts();
  updateModelSelection();
  await loadBuiltinPackage($("firmwareUploadEnv").value);
  setUploadProgress(0, "Menunggu upload dimulai…");
  const ready = updateFirmwareResetGuard();
  setUploadDialogStatus(ready ? "Siap upload." : requiresGld1DowngradeReset(state.manifest)
    ? "Paket ini wajib Reset NVS. Baca peringatan dan centang Reset NVS untuk melanjutkan."
    : "Choose a valid package and COM port first.");
  setUploadDialog(true);
}

async function loadBuiltinPackage(environment) {
  const requestId = ++builtinPackageRequestId;
  verifiedAtexPackage = null;
  if (requiresGld1DowngradeReset(state.manifest)) $("firmwareResetNvs").checked = false;
  state.manifest = null;
  state.manifestPackageFiles = new Map();
  updateFirmwareResetGuard();
  const model = updateModelSelection();
  if (model && !model.available) {
    state.manifest = null;
    state.manifestPackageFiles = new Map();
    $("firmwareUploadPackage").textContent = environment === "gld_atex"
      ? `Upload Dataset Wi-Fi ATEX ditahan. ${model.detail}`
      : `${model.label} belum memiliki package firmware yang dapat diverifikasi.`;
    return;
  }
  try {
    const gld4Firmware = environment === "gld4" ? selectedGld4Firmware() : null;
    if (environment === "gld4" && !gld4Firmware) throw new Error("Pilih firmware GLD4.");
    const packageEnvironment = gld4Firmware?.environment || model?.environment || environment;
    const result = await bridgeFetch(`/api/firmware/package?env=${encodeURIComponent(packageEnvironment)}`);
    if (requestId !== builtinPackageRequestId) return;
    if (GLD4_BENCH_ENVIRONMENTS.has(packageEnvironment)) {
      const evidence = result.gld4BenchEvidence;
      const files = result.manifest?.flashFiles;
      const image = files?.[files.length - 1];
      if (result.manifest?.environment !== packageEnvironment || ![1, 4].includes(files?.length) ||
          image?.path !== "firmware.bin" || image?.offset !== "0x00010000" ||
          !evidence?.profileId || !/^[a-f0-9]{64}$/.test(evidence.sha256 || "") || evidence.sha256 !== image.sha256) {
        throw new Error("Paket kandidat GLD4 tidak lolos verifikasi.");
      }
      verifiedAtexPackage = { environment: packageEnvironment, profileId: evidence.profileId };
    }
    if (isAtexWorkflow(packageEnvironment)) {
      const evidence = result.atexEvidence;
      const modelNumber = Number(/^gld_atex_model_([123])_dataset_workflow_wifi$/.exec(packageEnvironment)?.[1]);
      if (result.manifest?.environment !== packageEnvironment || evidence?.environment !== packageEnvironment ||
          evidence.model !== modelNumber || evidence.boardProfile !== "GLD ATEX MotherBoardGLDVer2 / GPIO7 fan" ||
          result.manifest?.boardProfile !== evidence.boardProfile ||
          typeof evidence.profileId !== "string" || !evidence.profileId ||
          evidence.firmwareSha256 !== result.manifest?.flashFiles?.find((entry) => entry.path === "firmware.bin")?.sha256) {
        throw new Error("Validasi package ATEX belum tersedia atau tidak cocok.");
      }
      verifiedAtexPackage = evidence;
    }
    state.manifest = result.manifest;
    state.manifestPackageFiles = new Map(Object.entries(result.packageFiles || {}));
    if (requiresGld1DowngradeReset(state.manifest)) $("firmwareResetNvs").checked = false;
    const selectionText = gld4Firmware ? `GLD4 · ${gld4Firmware.label} (kandidat uji)` : model
      ? `${environment === "gld_atex" ? "GLD ATEX" : "GLD1"} · ${model.label} — ${model.detail} · package ${state.manifest.environment}`
      : `Environment ${state.manifest.environment}`;
    $("firmwareUploadPackage").textContent = `Firmware terpilih: ${selectionText} · v${state.manifest.firmwareVersion}${gld4Firmware ? " · Paket lengkap (bootloader, partisi, aplikasi); board yang sudah berfirmware hanya diperbarui aplikasinya." : ""}`;
  } catch (error) {
    if (requestId !== builtinPackageRequestId) return;
    state.manifest = null;
    state.manifestPackageFiles = new Map();
    $("firmwareUploadPackage").textContent = `Package belum tersedia: ${error.message}`;
  }
  const ready = updateFirmwareResetGuard();
  if (environment === "gld4") setUploadDialogStatus(ready ? "Siap upload." : "Pilih paket GLD4 yang tersedia dan port COM.");
}

async function performGld4BenchUpload(manifest, port) {
  if ($("firmwareUploadEnv").value !== "gld4" ||
      manifest.environment !== selectedGld4Firmware()?.environment || !updateFirmwareResetGuard()) return;
  gld4BenchUploadInProgress = true;
  const slot = state.activeSlot;
  const locked = ["firmwareUploadCancelBtn", "firmwareUploadEnv",
    "firmwareUploadModel", "firmwareGld4Model", "firmwareUploadPort"];
  locked.forEach((id) => { $(id).disabled = true; });
  let flashCompleted = false;
  let releaseSerial;
  try {
    setUploadProgress(0, "Memeriksa perangkat…");
    setUploadDialogStatus(`Memeriksa GLD4 pada ${port}…`, "loading");
    releaseSerial = await holdGld4UploadSerial();
    const readSerialStatus = async () => {
      requireUploadSlot(slot);
      const status = await bridgeFetch(`/api/serial/status?slot=${slot}`, { timeoutMs: 3_000 });
      requireUploadSlot(slot);
      return status;
    };
    const onPort = (status) => status.connected && String(status.port || "").toUpperCase() === port.toUpperCase();
    elements.portSelect.value = port;
    let serial = await readSerialStatus();
    if (!onPort(serial)) {
      if (!(await connectBridgeSerialOnly({ resetSnapshot: true }))) throw new Error(`Tidak dapat membuka ${port}.`);
      serial = await readSerialStatus();
    }
    if (!onPort(serial) || !serial.telemetryStream) throw new Error("Koneksi target belum terkonfirmasi.");
    // A board without application firmware cannot provide an identity.
    // Verify its actual ID only after flashing; the package does not write it.
    const targetDeviceId = "";
    const warning = validateManifestForUpload(manifest, manifest.environment, targetDeviceId);
    if (warning) throw new Error(warning);
    const packageFiles = await readPackageFiles(manifest);
    // A board that does not answer GET_INFO has no firmware yet: write the full
    // boot set. A board that answers keeps its bootloader and partition table.
    let freshBoard = false;
    if (manifest.flashFiles?.length === 4) {
      try { await readNativeWorkflowInfo(port, slot, 2_500, serial.telemetryStream); } catch { freshBoard = true; }
    }
    const currentSerial = await readSerialStatus();
    if (!onPort(currentSerial) || currentSerial.telemetryStream !== serial.telemetryStream) {
      throw new Error("Koneksi GLD4 berubah sebelum upload. Pilih kembali port dan ulangi.");
    }
    setUploadDialogStatus(`Mengunggah kandidat GLD4 ke ${port} dengan Reset NVS mati…`, "loading");
    const result = await bridgeFetch("/api/firmware/upload", {
      method: "POST", timeoutMs: 750_000,
      body: JSON.stringify({ env: manifest.environment, port, targetDeviceId, resetNvs: false, benchConfirmed: true, freshBoard,
        expectedTelemetryStream: serial.telemetryStream, manifest, packageFiles, slot })
    });
    if (result.ok !== true || result.nvsReset !== false) throw new Error("Hasil flash tidak dapat diverifikasi.");
    flashCompleted = true;
    setUploadProgress(99, "Memverifikasi perangkat setelah reboot…");
    await new Promise((resolve) => setTimeout(resolve, 1_000));
    requireUploadSlot(slot);
    elements.portSelect.value = port;
    if (!(await connectBridgeSerialOnly({ resetSnapshot: true }))) throw new Error(`Tidak dapat membuka kembali ${port}.`);
    const verified = await verifyNativeWorkflowReadback(manifest, targetDeviceId, port, slot);
    setUploadProgress(100, "Firmware kandidat terverifikasi.");
    setUploadDialogStatus(`Firmware kandidat terverifikasi pada ${port} untuk GLD ${verified.deviceId}. NVS dipertahankan.`, "success");
    setUploadDialog(false);
  } catch (error) {
    const message = `${flashCompleted ? "Flash selesai, verifikasi gagal" : "Upload ditahan atau gagal"}. ${error.message}`;
    appendLog(`UPLOAD_ERROR ${message}`, "in");
    setUploadDialogStatus(message, "error");
  } finally {
    releaseSerial?.();
    gld4BenchUploadInProgress = false;
    locked.forEach((id) => { $(id).disabled = false; });
    updateModelSelection();
    updateFirmwareResetGuard();
  }
}

async function performFirmwareUpload() {
  const isGld4Selection = $("firmwareUploadEnv").value === "gld4";
  if (isGld4Selection && gld4BenchUploadInProgress) {
    setUploadDialogStatus("Upload GLD4 sedang berlangsung. Tunggu sampai selesai.", "loading");
    return;
  }
  if (!(await requireUnlock())) return;
  if (isGld4Selection && $("firmwareUploadEnv").value !== "gld4") {
    setUploadDialogStatus("Pilihan board berubah. Periksa kembali paket dan port sebelum upload.", "warn");
    return;
  }
  // Check again after the asynchronous unlock to prevent a double submission.
  if (isGld4Selection && gld4BenchUploadInProgress) {
    setUploadDialogStatus("Upload GLD4 sedang berlangsung. Tunggu sampai selesai.", "loading");
    return;
  }
  if (!state.bridgeAvailable) {
    appendLog("UPLOAD_SKIPPED local bridge is required for firmware upload", "in");
    if (isGld4Selection) setUploadDialogStatus("Upload GLD4 belum dapat dimulai: bridge lokal belum terhubung.", "warn");
    else showBanner("Firmware upload requires the local bridge to be running.", "warn");
    return;
  }
  const port = $("firmwareUploadPort").value;
  const env = state.manifest?.environment || "gld";
  const manifest = state.manifest;
  if (isGld4Selection) {
    if (!manifest) {
      setUploadDialogStatus("Paket firmware GLD4 belum tersedia atau gagal diverifikasi. Periksa keterangan paket di atas.", "warn");
      return;
    }
    if (!/^COM\d+$/i.test(port)) {
      setUploadDialogStatus("Pilih port COM GLD4 terlebih dahulu. Jika belum ada, periksa kabel USB dan driver.", "warn");
      return;
    }
    if (selectedGld4Firmware()?.environment !== manifest.environment ||
        verifiedAtexPackage?.environment !== manifest.environment || !GLD4_BENCH_ENVIRONMENTS.has(env)) {
      setUploadDialogStatus("Paket GLD4 belum terverifikasi atau tidak sesuai model yang dipilih.", "warn");
      return;
    }
    const warning = validateManifestForUpload(manifest, env, "");
    if (warning) {
      setUploadDialogStatus(`Paket GLD4 tidak valid: ${warning}`, "warn");
      return;
    }
    await performGld4BenchUpload(manifest, port);
    return;
  }
  if (GLD4_BENCH_ENVIRONMENTS.has(env)) {
    await performGld4BenchUpload(manifest, port);
    return;
  }
  const nativeWorkflow = hasNativeWorkflowSerial(manifest);
  if (isAtexWorkflow(env) && (!verifiedAtexPackage || verifiedAtexPackage.environment !== env)) {
    setUploadDialogStatus("Upload ditahan: package ATEX belum diverifikasi.", "warn");
    return;
  }
  // For identity-preserving Hotspot uploads, the manual Inject ID input is
  // intentionally independent. It must never decide the identity readback.
  let targetDeviceId = nativeWorkflow
    ? (String(manifest.deviceId || "").toUpperCase() === "ANY" ? (isAtexWorkflow(env) ? "1001" : "") : String(manifest.deviceId || "").toUpperCase())
    : getField("targetDeviceId").toUpperCase();
  if (!/^COM\d+$/i.test(port)) {
    appendLog("UPLOAD_SKIPPED select a COM port first", "in");
    return;
  }
  const manifestWarning = validateManifestForUpload(state.manifest, env, targetDeviceId);
  if (manifestWarning) {
    appendLog(`UPLOAD_SKIPPED ${manifestWarning}`, "in");
    switchTab("expert");
    return;
  }
  const resetRequired = requiresGld1DowngradeReset(manifest);
  const resetNvs = $("firmwareResetNvs").checked === true;
  if (isDatasetWifiEnvironment(env) && resetNvs) {
    setUploadDialogStatus("Hotspot Dataset memerlukan profil nulling tersimpan valid. Matikan Reset NVS; gunakan firmware normal untuk setup/nulling terlebih dahulu jika profil belum tersedia.", "warn");
    $("firmwareResetNvs").focus();
    return;
  }
  if (resetRequired && !resetNvs) {
    updateFirmwareResetGuard();
    setUploadDialogStatus("Upload ditahan: paket downgrade ini wajib Reset NVS. Centang secara eksplisit setelah membaca peringatan.", "warn");
    $("firmwareResetNvs").focus();
    return;
  }
  elements.portSelect.value = port;
  updateSelectedPortDetail();
  $("firmwareUploadConfirmBtn").disabled = true;
  $("firmwareUploadCancelBtn").disabled = true;
  $("firmwareResetNvs").disabled = true;
  ["firmwareUploadEnv", "firmwareUploadModel", "firmwareUploadPort"].forEach((id) => { $(id).disabled = true; });
  setUploadDialogStatus(`Disconnecting serial, then uploading to ${port}…`, "loading");
  const uploadSlot = state.activeSlot;
  let preservedDeviceId = "";
  let verifiedInfo = null;
  let flashCompleted = false;
  try {
    setUploadProgress(0, "Menyiapkan upload…");
    if (nativeWorkflow && isAtexWorkflow(env)) {
      setUploadDialogStatus(`Membaca ID GLD dari ${port}; ID tersimpan pada perangkat akan dipertahankan…`, "loading");
      requireUploadSlot(uploadSlot);
      await connectSerial();
      const before = await readNativeWorkflowInfo(port, uploadSlot, 8_000);
      if (isAtexWorkflow(env) && before?.boardProfile !== "GLD ATEX MotherBoardGLDVer2") {
        throw new Error("Upload ditahan: identitas board ATEX belum terbukti dari GET_INFO. Firmware ATEX lama yang melapor GLD2 memerlukan jalur migrasi terverifikasi.");
      }
      if (before) {
        preservedDeviceId = targetDeviceId = before.deviceId;
        const identityWarning = validateManifestForUpload(manifest, env, targetDeviceId);
        if (identityWarning) throw new Error(`Upload ditahan: ${identityWarning}`);
        appendLog(`UPLOAD_ID_DETECTED ${port} GLD ${targetDeviceId}; ID perangkat dipertahankan, tanpa Inject ID`, "in");
        setUploadDialogStatus(`GLD ${targetDeviceId} terdeteksi di ${port}. Upload mempertahankan ID dan NVS.`, "loading");
      } else {
        if (String(manifest.deviceId || "").toUpperCase() !== "ANY") {
          throw new Error("Upload ditahan: paket ber-ID khusus memerlukan GET_INFO sebelum flash.");
        }
        // ANY packages never write targetDeviceId into NVS. The bridge still
        // requires a syntactically valid admission ID; 1001 is only that
        // placeholder. We validate the actual identity after recovery flash.
        appendLog(`UPLOAD_ID_UNAVAILABLE ${port}; upload pemulihan paket ANY, identitas sebelum flash belum terverifikasi`, "in");
        setUploadDialogStatus(`ID sebelum flash belum terbaca dari ${port}. Melanjutkan upload pemulihan; ID akan dibaca sesudah flash dan tidak diubah otomatis.`, "warn");
      }
      requireUploadSlot(uploadSlot);
    }
    // ATEX identity is independently re-read by the bridge on this still
    // connected stream before the bridge disconnects it for flashing.
    if (!isAtexWorkflow(env)) await disconnectSerial();
    const packageFiles = await readPackageFiles(manifest);
    const result = await bridgeFetch("/api/firmware/upload", {
      method: "POST",
      // Guarded downgrade: allow 45 s for pre-erase, 120 s for flashing,
      // plus a bounded preflight/delivery margin. Other packages keep 135 s.
      timeoutMs: resetRequired ? 195_000 : 135_000,
      body: JSON.stringify({ env, port, targetDeviceId, resetNvs, ...(resetNvs ? { resetNvsConfirmation: "RESET NVS" } : {}), manifest, packageFiles, slot: uploadSlot })
    });
    flashCompleted = true;
    setUploadProgress(100, "Upload firmware selesai.");
    if (isDatasetWifiEnvironment(env) && !nativeWorkflow) {
      setUploadDialogStatus(
        "Flash tool selesai; perangkat belum diverifikasi. Gunakan catu eksternal/24 V, sambungkan Wi-Fi laptop ke GLD-DATASET-..., lalu buka Dataset Wireless dan Connect GLD untuk verifikasi hotspot. Mode khusus ini tidak memakai reconnect COM."
        + (env.endsWith("_dataset_workflow_wifi") ? " Buka tab Dataset dan gunakan Scan Nearby GLD untuk memulai wizard." : "")
        + (env.endsWith("_dataset_replay_wifi") ? " Di Expert, buka Dataset lama lalu pilih Pulih otomatis." : "")
        + (result.nvsReset ? " NVS telah direset; profil nulling valid harus dipulihkan melalui firmware normal sebelum Dataset dapat dimulai." : " Parameter dan profil nulling NVS dipertahankan."),
        "warn",
      );
      return;
    }
    setUploadDialogStatus(isAtexWorkflow(env)
      ? `Flash selesai. Memulai verifikasi pada ${port}…`
      : result.nvsReset
      ? `NVS direset. Connecting to ${port} dengan default firmware…`
      : `Upload berhasil. Parameter NVS dipertahankan. Connecting to ${port}…`, isAtexWorkflow(env) ? "loading" : "success");
    if (nativeWorkflow) {
      requireUploadSlot(uploadSlot);
      elements.portSelect.value = port;
    }
    await connectSerial();
    if (nativeWorkflow) {
      setUploadDialogStatus(`Flash selesai. Memverifikasi versi dan ID GLD melalui ${port}…`, "loading");
      verifiedInfo = await verifyNativeWorkflowReadback(manifest, preservedDeviceId, port, uploadSlot);
      appendLog(`UPLOAD_ID_VERIFIED ${port} GLD ${verifiedInfo.deviceId}`, "in");
    }
    setUploadDialogStatus(state.connected
      ? `Upload berhasil. Connected to ${port}.${verifiedInfo ? ` GLD ${verifiedInfo.deviceId}.` : ""}${nativeWorkflow && !preservedDeviceId ? " ID awal tidak diperiksa; pelestarian ID belum dapat dibandingkan." : ""}`
      : `Upload berhasil, tetapi reconnect ke ${port} gagal. Periksa Port Setup.`, state.connected && !(nativeWorkflow && !preservedDeviceId) ? "success" : "warn");
    if (state.connected && result.nvsReset) {
      setUploadDialogStatus(`Upload berhasil. NVS direset - reapplying AES key…`, "loading");
      const restoreAck = await restoreGldConfigAfterReset();
      setUploadDialogStatus(restoreAck?.status === "ok"
        ? `Upload berhasil. Connected to ${port}, AES key restored - SERVER_PULL should work again. WiFi/MQTT is at firmware defaults; use Dataset Settings > Apply GLD Settings if you need dataset capture.`
        : `Upload berhasil dan connected to ${port}, tapi AES key belum ter-restore otomatis - buka Dataset Settings dan Apply GLD Settings manual.`,
        restoreAck?.status === "ok" ? "success" : "warn");
    }
    if (resetRequired && result.nvsReset) {
      setUploadDialogStatus(`${$("firmwareUploadStatus").textContent} Belum siap inferensi: lakukan setup ulang konfigurasi, nulling 8/8, lalu bind model kembali.`, "warn");
    }
    if (state.connected && !resetRequired && !(nativeWorkflow && !preservedDeviceId)) setUploadDialog(false);
  } catch (error) {
    appendLog(`UPLOAD_ERROR ${error.message}`, "in");
    if (nativeWorkflow) {
      const prefix = flashCompleted ? "Flash selesai, verifikasi belum berhasil" : "Upload ditahan atau gagal";
      showBanner(`${prefix}: ${error.message}`, "error");
      setUploadDialogStatus(`${prefix}: ${error.message}`, "error");
    } else {
      showBanner(`Firmware upload failed: ${error.message}`, "error");
      setUploadDialogStatus(`Upload gagal: ${error.message}`, "error");
    }
  } finally {
    $("firmwareUploadCancelBtn").disabled = false;
    $("firmwareResetNvs").disabled = false;
    $("firmwareUploadEnv").disabled = false;
    $("firmwareUploadPort").disabled = false;
    updateModelSelection();
    $("firmwareUploadCancelBtn").textContent = "Close";
  }
}

export function initFirmwareUploadDialog() {
  for (const option of $("firmwareGld4Model")?.options || []) {
    const model = GLD4_MODELS.get(option.value);
    if (model) option.textContent = model.label;
  }
  window.addEventListener("gld-upload-progress", (event) => handleFirmwareUploadProgress(event.detail));
  $("firmwareUploadCancelBtn")?.addEventListener("click", () => setUploadDialog(false));
  document.querySelectorAll("[data-upload-dialog-close]").forEach((node) => node.addEventListener("click", () => setUploadDialog(false)));
  $("firmwareUploadConfirmBtn")?.addEventListener("click", performFirmwareUpload);
  $("firmwareUploadEnv")?.addEventListener("change", async (event) => {
    updateModelSelection();
    await loadBuiltinPackage(event.target.value);
    updateFirmwareResetGuard();
  });
  $("firmwareUploadModel")?.addEventListener("change", async () => {
    await loadBuiltinPackage($("firmwareUploadEnv").value);
    updateFirmwareResetGuard();
  });
  $("firmwareGld4Model")?.addEventListener("change", async () => {
    await loadBuiltinPackage($("firmwareUploadEnv").value);
  });
  $("firmwareUploadPort")?.addEventListener("change", () => {
    const ready = updateFirmwareResetGuard();
    if ($("firmwareUploadEnv").value === "gld4") {
      setUploadDialogStatus(ready ? "Siap upload." : "Pilih paket GLD4 yang tersedia dan port COM.");
    }
  });
  $("firmwareResetNvs")?.addEventListener("change", updateFirmwareResetGuard);
}

export async function injectDeviceId() {
  if (!(await requireUnlock())) return;
  const deviceId = getField("targetDeviceId").toUpperCase();
  if (!isGldId(deviceId)) {
    appendLog("ID_REJECTED target GLD ID must be in 1001-FEFF", "in");
    return;
  }
  if (!(await showConfirm(`Inject GLD ID ${deviceId} and reboot?`, "warn", "Inject GLD ID"))) return;
  await applyAndAlert(`SET_DEVICE_ID_JSON ${JSON.stringify({ deviceId, reboot: true })}`, "SET_DEVICE_ID", "Inject GLD ID");
}

function isGldId(value) {
  return /^[0-9A-F]{4}$/.test(value) && Number.parseInt(value, 16) >= 0x1001 && Number.parseInt(value, 16) <= 0xFEFF;
}

export function validateChAddress(chId, targetDeviceId) {
  if (!/^[0-9A-F]{4}$/.test(chId) || Number.parseInt(chId, 16) < 0x0010 || Number.parseInt(chId, 16) > 0x0FFF) return "CH address must be in 0010-0FFF";
  if (targetDeviceId && chId === targetDeviceId) return "CH address cannot equal the GLD's own ID";
  return "";
}

export async function injectChAddress() {
  if (!(await requireUnlock())) return;
  const chId = getField("targetChAddress").toUpperCase();
  const targetDeviceId = getField("targetDeviceId").toUpperCase();
  const error = validateChAddress(chId, targetDeviceId);
  if (error) {
    appendLog(`CH_ADDRESS_REJECTED ${error}`, "in");
    return;
  }
  if (!(await showConfirm(`Apply CH address ${chId} and reboot?`, "warn", "Apply CH Address"))) return;
  await applyAndAlert(`SET_CH_ADDRESS_JSON ${JSON.stringify({ chId, reboot: true })}`, "SET_CH_ADDRESS", "Apply CH Address");
}

function parseSyncWord(raw) {
  const text = String(raw || "").trim();
  if (!text) return NaN;
  const base = /^0x/i.test(text) || /[a-f]/i.test(text) ? 16 : 10;
  return Number.parseInt(text.replace(/^0x/i, ""), base);
}

function validateLoraPayload(payload) {
  if (!(payload.freqMHz >= 920 && payload.freqMHz <= 923)) return "Frequency must be 920.0..923.0 MHz";
  if (![7.8, 10.4, 15.6, 20.8, 31.25, 41.7, 62.5, 125, 250, 500].includes(payload.bwKHz)) return "Bandwidth is not supported by SX1262";
  if (!(payload.sf >= 5 && payload.sf <= 12)) return "Spreading Factor must be 5..12";
  if (!(payload.cr >= 5 && payload.cr <= 8)) return "Coding Rate must be 5..8";
  if (!(payload.syncWord >= 0 && payload.syncWord <= 255)) return "Sync Word must be 0..255 or 0x00..0xFF";
  if (!(payload.txPowerDbm >= -9 && payload.txPowerDbm <= 22)) return "TX power must be -9..22 dBm";
  if (!(payload.preamble >= 6 && payload.preamble <= 65535)) return "Preamble must be 6..65535";
  const allowedTcxo = [0, 1.6, 1.7, 1.8, 2.2, 2.4, 2.7, 3.0, 3.3];
  if (!allowedTcxo.includes(payload.tcxoVoltage)) return "TCXO voltage is not supported";
  if (!allowedTcxo.includes(payload.xtalVoltage)) return "XTAL fallback voltage is not supported";
  return "";
}

export async function applyLoraConfig() {
  const payload = {
    freqMHz: Number($("loraFreqMHz").value),
    bwKHz: Number($("loraBwKHz").value),
    sf: Number($("loraSf").value),
    cr: Number($("loraCr").value),
    syncWord: parseSyncWord($("loraSyncWord").value),
    txPowerDbm: Number($("loraTxPowerDbm").value),
    preamble: Number($("loraPreamble").value),
    tcxoVoltage: Number($("loraTcxoVoltage").value),
    xtalVoltage: Number($("loraXtalVoltage").value),
    reboot: false
  };
  const error = validateLoraPayload(payload);
  if (error) {
    appendLog(`LORA_CONFIG_REJECTED ${error}`, "in");
    return;
  }
  if (!(await showConfirm(
    "Apply LoRa STAR settings now? The CH STAR radio must use the same values or the link will stop passing data.",
    "warn",
    "Apply LoRa"
  ))) return;
  const ack = await applyAndAlert(`SET_LORA_CONFIG_JSON ${JSON.stringify(payload)}`, "SET_LORA_CONFIG", "Apply LoRa");
  if (ack?.status === "ok") {
    await sendCommand("GET_INFO");
    await sendCommand("GET_STATUS");
  }
}
