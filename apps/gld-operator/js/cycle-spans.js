// Rentang waktu sampling ML di grafik Running. Sumber: fase siklus firmware
// (GLD_24V_CYCLE_STATUS_JSON / status.cycle24v). ML hanya memakai pembacaan
// selama fase "sampling" (kipas ON); fase lain hanya pengamatan.
//
// Firmware mengakhiri sampling tepat setelah GLD_SENSOR_MOVING_AVERAGE_WINDOW
// (10) batch valid dan me-reset buffer rata-rata saat kipas ON, jadi jendela
// 10 batch = seluruh fase sampling. UI hanya tahu hitungan batch (batches /
// batchesTotal) per status, bukan titik telemetri mana yang batch ke-n, jadi
// penanda dibuat per fase, bukan per titik.

export const SAMPLING_PHASE = "sampling";
export const CYCLE_STALE_MS = 5000;
const INFERENCE_AFTER_SAMPLING_MS = 60 * 1000;
const KEEP_MS = 60 * 60 * 1000;

// spans: [{start, last, end|null, batches, total, inferAt|null}]. Dipanggil
// tiap status siklus diterima (batches/total opsional).
export function recordCyclePhase(spans, phase, ts, batches = null, total = null) {
  const lastSpan = spans.length ? spans[spans.length - 1] : null;
  const open = lastSpan && lastSpan.end === null ? lastSpan : null;
  if (phase === SAMPLING_PHASE) {
    if (open && ts - open.last > CYCLE_STALE_MS) open.end = open.last;
    const current = open && open.end === null ? open : null;
    const target = current || { start: ts, last: ts, end: null, batches: 0, total: null, inferAt: null };
    if (!current) spans.push(target);
    target.last = ts;
    if (Number.isInteger(batches) && batches >= 0) target.batches = Math.max(target.batches, batches);
    if (Number.isInteger(total) && total > 0) target.total = total;
  } else {
    if (open) open.end = ts;
    // Inferensi dimulai segera setelah sampling; tandai kali pertama terlihat.
    const done = spans.length ? spans[spans.length - 1] : null;
    if (phase === "inference" && done && done.end !== null && done.inferAt === null &&
        ts - done.end <= INFERENCE_AFTER_SAMPLING_MS) done.inferAt = ts;
  }
  while (spans.length && (spans[0].end ?? spans[0].last) < ts - KEEP_MS) spans.shift();
  return spans;
}

// Span siap gambar: span terbuka berakhir di `now`, kecuali status berhenti
// datang (lalu berakhir di pembaruan terakhir).
export function cycleSpansForDraw(spans, now) {
  return spans.map((span) => {
    const live = span.end === null && now - span.last <= CYCLE_STALE_MS;
    return {
      start: span.start,
      end: span.end ?? (live ? now : span.last),
      open: live,
      batches: span.batches,
      total: span.total,
      complete: span.total !== null && span.batches >= span.total,
      inferAt: span.inferAt,
    };
  });
}

export function cycleSpanLabel(band) {
  const count = band.total ? ` · batch ${band.batches}/${band.total}` : "";
  if (band.open) return `Sampling ML ▶${count}`;
  if (band.complete) return `Jendela ML ${band.total} batch${count.replace(/ · batch.*/, "")} ✓`;
  return `Sampling ML${count} (belum lengkap)`;
}
