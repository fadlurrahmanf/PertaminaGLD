// Grafik tegangan Nulling: satu grafik per sensor yang sedang dinulling.
// Data diambil dari baris log yang sudah diterima UI (tanpa ubah firmware).
// Parser + reducer murni (mudah dites); menggambar memakai ulang
// drawOneChart() milik grafik Running dengan sumbu Y/X otomatis.

import { elements } from "./state.js";
import { drawOneChart } from "./chart.js";

const MAX_POINTS = 4000;
const VOLTAGE_LINE = /^NULLING_(?:SEQ_OBS|SEQ_RAISE|READ\w*|BASELINE_STEP|EXP_STEP|BIN_STEP|CONFIRM_STEP|CONFIRM_READ)\b/;

function token(line, key) {
  return new RegExp("(?:^|\\s)" + key + "=([^\\s]+)").exec(line)?.[1];
}

// Kembalikan {type:"start", ch, sensor} | {type:"sample", ch, sensor, voltage} | null.
export function parseNullingChartLine(line) {
  if (typeof line !== "string") return null;
  const ch = Number(token(line, "ch"));
  if (!Number.isInteger(ch) || ch < 0 || ch > 7) return null;
  const sensor = token(line, "sensor") || "";
  if (line.startsWith("NULLING_CH_START")) return { type: "start", ch, sensor };
  if (!VOLTAGE_LINE.test(line)) return null;
  if (token(line, "valid") === "0") return null;
  const raw = token(line, "voltage");
  const voltage = raw === undefined ? NaN : Number(raw);
  if (!Number.isFinite(voltage)) return null;
  return { type: "sample", ch, sensor, voltage };
}

export function newNullingChartState() {
  return { ch: null, sensor: "", startedAt: null, points: [] };
}

// Terapkan satu baris log. CH_START (sensor berikutnya / nulling baru) mereset.
// Mengembalikan true bila state berubah.
export function applyNullingChartLine(chart, line, ts = Date.now()) {
  if (typeof line === "string" && line.startsWith("NULLING_SERVICE_START")) {
    Object.assign(chart, newNullingChartState());
    return true;
  }
  const event = parseNullingChartLine(line);
  if (!event) return false;
  if (event.type === "start") {
    chart.ch = event.ch;
    chart.sensor = event.sensor;
    chart.startedAt = ts;
    chart.points = [];
    return true;
  }
  if (chart.ch === null) {
    chart.ch = event.ch;
    chart.sensor = event.sensor;
    chart.startedAt = ts;
  }
  if (event.ch !== chart.ch) return false;
  if (event.sensor) chart.sensor = event.sensor;
  chart.points.push({ ts, voltage: event.voltage });
  if (chart.points.length > MAX_POINTS) chart.points.splice(0, chart.points.length - MAX_POINTS);
  return true;
}

export function nullingChartTitle(chart) {
  if (chart.ch === null) return "Grafik Nulling — menunggu data";
  return `Grafik Nulling — ${chart.sensor || `CH${chart.ch + 1}`} (CH${chart.ch + 1})`;
}

// Ubah state ke format drawOneChart: X = rentang data (auto), Y = auto-fit.
export function nullingChartDrawArgs(chart) {
  const points = chart.points;
  const first = points.length ? points[0].ts : 0;
  const last = points.length ? points[points.length - 1].ts : 0;
  const spanSec = Math.max(1, Math.ceil((last - first) / 1000));
  const ch = chart.ch ?? 0;
  const featureOrder = Array.from({ length: 8 }, (_, i) => (i === ch ? (chart.sensor || `CH${i + 1}`) : `CH${i + 1}`));
  const history = points.map((p) => ({
    ts: p.ts,
    featureOrder,
    sensorVoltage: Array.from({ length: 8 }, (_, i) => (i === ch ? p.voltage : NaN)),
  }));
  return { channel: ch, rangeSelect: { value: spanSec }, dataSource: { history, now: last || Date.now(), autoY: true, skipLegend: true, height: 280 } };
}

const chartState = newNullingChartState();

export function feedNullingChart(line, ts = Date.now()) {
  if (!applyNullingChartLine(chartState, line, ts)) return;
  renderNullingChart();
}

export function renderNullingChart() {
  const canvas = elements.nullingChart;
  if (!canvas) return;
  if (elements.nullingChartTitle) elements.nullingChartTitle.textContent = nullingChartTitle(chartState);
  const { channel, rangeSelect, dataSource } = nullingChartDrawArgs(chartState);
  drawOneChart(canvas, rangeSelect, null, [], [channel], dataSource);
}

export function resetNullingChart() {
  Object.assign(chartState, newNullingChartState());
  renderNullingChart();
}
