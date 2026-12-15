const STALE_AFTER_MS = 5_000;

const phases = new Map([
  ["waiting", {
    title: "Menunggu siklus berikutnya",
    detail: "Daya sensor dan kipas dijeda di antara siklus dan dinyalakan otomatis sesuai jadwal. Angka yang tampil bisa berasal dari sampel terakhir.",
    countdown: "Mulai dalam",
  }],
  ["waiting_powered", {
    title: "Menunggu siklus berikutnya",
    detail: "Daya sensor tetap menyala dan kipas mati. Angka yang tampil bisa berasal dari sampel terakhir.",
    countdown: "Mulai dalam",
  }],
  ["checking_powered", { title: "Memeriksa kesiapan sensor dan DAC" }],
  ["cold_cooling", {
    title: "Pendinginan sensor untuk pengujian",
    detail: "Sensor MQ dan kipas mati. Suhu dan kelembapan SHT40 tetap dicatat.",
    countdown: "Sisa pendinginan",
  }],
  ["power_on", { title: "Menyalakan daya sensor" }],
  ["warming", {
    title: "Pemanasan sensor",
    detail: "Kipas akan menyala saat sampling dimulai.",
    countdown: "Sampling dalam",
  }],
  ["fan_on", { title: "Menyalakan kipas untuk sampling" }],
  ["sampling", { title: "Merekam sampel gas" }],
  ["power_off", { title: "Mematikan daya sensor dan kipas", detail: "Perekaman sampel selesai." }],
  ["fan_off", { title: "Mematikan kipas", detail: "Perekaman selesai; daya sensor tetap menyala." }],
  ["inference", { title: "Menjalankan inferensi", detail: "Model mengidentifikasi gas dari sampel yang direkam." }],
  ["transmit", { title: "Mengirim hasil inferensi" }],
  ["waiting_binding", {
    title: "Menunggu model terikat",
    detail: "Ikat model ke profil nulling aktif agar siklus bisa dimulai.",
    warning: true,
  }],
  ["fault", { title: "Siklus mengalami gangguan", detail: "Periksa log diagnostik GLD.", warning: true }],
  ["dataset", { title: "Mode Dataset", detail: "Siklus Running dijeda selama pengambilan dataset." }],
  ["dataset_warming", {
    title: "Pemanasan sensor untuk Dataset",
    detail: "Siklus Running dijeda selama mode Dataset.",
    countdown: "Sisa pemanasan",
  }],
  ["inactive", { title: "Siklus Running 24 V tidak aktif" }],
]);

function countdownText(remainingMs) {
  const seconds = Math.ceil(Math.max(0, remainingMs) / 1_000);
  const minutes = String(Math.floor(seconds / 60)).padStart(2, "0");
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}

function setReadout(element, text) {
  if (element.textContent !== text) element.textContent = text;
  element.hidden = !text;
}

export function createGld4CycleStatus(element) {
  const title = element?.querySelector("[data-cycle-phase]");
  const detail = element?.querySelector("[data-cycle-detail]");
  const countdown = element?.querySelector("[data-cycle-timer]");
  const samples = element?.querySelector("[data-cycle-samples]");
  const skip = element?.querySelector("[data-cycle-skip]");
  const power = element?.querySelector("[data-cycle-power]");
  let latest = null;
  let acceptedAt = 0;
  let timer = null;

  function refresh() {
    timer = null;
    const age = performance.now() - acceptedAt;
    const stale = age >= STALE_AFTER_MS;
    const phase = phases.get(latest.phase);
    element.dataset.warning = String(stale || phase.warning === true);
    setReadout(title, stale ? "Status siklus belum diperbarui" : phase.title);
    setReadout(detail, stale ? "Menunggu status terbaru dari GLD4." : phase.detail || "");

    const hasCountdown = !stale && phase.countdown && Number.isFinite(latest.remainingMs) && latest.remainingMs >= 0;
    setReadout(countdown, hasCountdown ? `${phase.countdown} ${countdownText(latest.remainingMs - age)}` : "");

    if (skip) skip.hidden = stale || latest.phase !== "warming";

    const hasBatches = !stale && latest.phase === "sampling" && Number.isInteger(latest.batches) &&
      Number.isInteger(latest.batchesTotal) && latest.batchesTotal > 0 && latest.batches >= 0 && latest.batches <= latest.batchesTotal;
    setReadout(samples, hasBatches ? `Batch ${latest.batches}/${latest.batchesTotal}` : "");

    const outputs = [];
    if (!stale && typeof latest.sensorPower === "boolean") outputs.push(`Daya sensor ${latest.sensorPower ? "ON" : "OFF"}`);
    if (!stale && typeof latest.fan === "boolean") outputs.push(`Kipas ${latest.fan ? "ON" : "OFF"}`);
    setReadout(power, outputs.join(" · "));

    if (!stale) {
      const untilStale = STALE_AFTER_MS - age;
      timer = setTimeout(refresh, hasCountdown ? Math.min(250, untilStale) : untilStale);
    }
  }

  function render(status) {
    if (!element || !phases.has(status?.phase)) return false;
    clearTimeout(timer);
    latest = status;
    acceptedAt = performance.now();
    refresh();
    element.hidden = false;
    return true;
  }

  function reset() {
    clearTimeout(timer);
    timer = null;
    latest = null;
    if (!element) return;
    element.hidden = true;
    delete element.dataset.warning;
  }

  return { render, reset, isVisible: () => Boolean(element && !element.hidden) };
}
