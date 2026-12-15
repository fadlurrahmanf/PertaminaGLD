// Rentang waktu sampling ML di grafik Running. Sumber: fase siklus firmware
// (GLD_24V_CYCLE_STATUS_JSON / status.cycle24v). ML hanya memakai pembacaan
// selama fase "sampling" (kipas ON); fase lain hanya pengamatan.

export const SAMPLING_PHASE = "sampling";
export const CYCLE_STALE_MS = 5000;
const KEEP_MS = 60 * 60 * 1000;

// spans: [{start, last, end|null}]. Dipanggil tiap status siklus diterima.
export function recordCyclePhase(spans, phase, ts) {
  const open = spans.length && spans[spans.length - 1].end === null ? spans[spans.length - 1] : null;
  if (phase === SAMPLING_PHASE) {
    if (open && ts - open.last > CYCLE_STALE_MS) { open.end = open.last; }
    if (open && open.end === null) open.last = ts;
    else spans.push({ start: ts, last: ts, end: null });
  } else if (open) {
    open.end = ts;
  }
  while (spans.length && (spans[0].end ?? spans[0].last) < ts - KEEP_MS) spans.shift();
  return spans;
}

// Span siap gambar: span terbuka berakhir di `now`, kecuali status berhenti
// datang (lalu berakhir di pembaruan terakhir).
export function cycleSpansForDraw(spans, now) {
  return spans.map((span) => ({
    start: span.start,
    end: span.end ?? (now - span.last > CYCLE_STALE_MS ? span.last : now),
    open: span.end === null && now - span.last <= CYCLE_STALE_MS,
  }));
}
