"""Summarize one captured GLD_MQ135_STEP_SAMPLE stream; no hardware access.

The optional observed-settling figure uses a descriptive, noise-derived
criterion, not an engineering accuracy limit or proof of permanent stability.
"""
import argparse
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

PAIR = re.compile(r"([A-Za-z][A-Za-z0-9_]*)=([^\s]+)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    lines = args.input.read_text(encoding="utf-8", errors="replace").splitlines()
    rows, meta, restores, done = [], [], [], []
    for line in lines:
        if "GLD_MQ135_STEP_META" in line:
            meta.append(line[line.index("GLD_MQ135_STEP_META"):])
        if "GLD_MQ135_STEP_RESTORE" in line:
            restores.append(line[line.index("GLD_MQ135_STEP_RESTORE"):])
        if "GLD_MQ135_STEP_DAC_RESTORE" in line:
            restores.append(line[line.index("GLD_MQ135_STEP_DAC_RESTORE"):])
        if "GLD_MQ135_STEP_DONE" in line:
            done.append(line[line.index("GLD_MQ135_STEP_DONE"):])
        if "GLD_MQ135_STEP_SAMPLE" not in line:
            continue
        d = dict(PAIR.findall(line[line.index("GLD_MQ135_STEP_SAMPLE"):]))
        try:
            row = dict(i=int(d["i"]), start=int(d["startUs"]), end=int(d["endUs"]),
                       raw=int(d["raw"]), voltage=float(d["voltage"]),
                       gain=int(d["gain"]), status=int(d["status"]), saturated=int(d["saturated"]))
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Malformed sample line: {line[:180]}") from exc
        if row["end"] < row["start"]:
            raise ValueError("Sample end precedes start")
        row["valid"] = row["status"] == 0 and row["saturated"] == 0 and math.isfinite(row["voltage"])
        rows.append(row)
    if not rows:
        raise ValueError("No samples in capture")
    if [r["i"] for r in rows] != list(range(len(rows))):
        raise ValueError("Sample indices missing, duplicated, reordered, or not starting at zero")
    if any(a["end"] > b["end"] for a, b in zip(rows, rows[1:])):
        raise ValueError("Non-monotonic sample timestamps")
    groups = defaultdict(list)
    for r in rows:
        groups[r["end"] // 1_000_000].append(r)
    stats = {}
    for sec, items in sorted(groups.items()):
        valid = [r["voltage"] * 1000 for r in items if r["valid"]]
        if valid:
            stats[sec] = dict(median=statistics.median(valid), low=min(valid), high=max(valid),
                              valid=len(valid), total=len(items), gains=sorted({r["gain"] for r in items if r["valid"]}), values=valid)
        else:
            stats[sec] = dict(median=None, low=None, high=None, valid=0, total=len(items), gains=[], values=[])
    out = ["# GLD4 MQ135: satu perubahan DAC", "", "## Kualitas rekaman", "",
           f"- Sampel: {len(rows)}; valid: {sum(r['valid'] for r in rows)}; invalid/tersaturasi: {sum(not r['valid'] for r in rows)}.",
           f"- Rentang waktu penyelesaian sampel: {rows[0]['end']/1e6:.6f}–{rows[-1]['end']/1e6:.6f} detik setelah DAC write selesai.",
           f"- Metadata: {'; '.join(meta) if meta else 'tidak tersedia'}",
           f"- Pemeriksaan pemulihan: {'; '.join(restores) if restores else 'tidak tersedia'}",
           f"- Terminator: {'; '.join(done) if done else 'TIDAK TERSEDIA: rekaman belum terbukti lengkap'}", "",
           "## Ringkasan per detik", "", "| Detik | Valid/total | Minimum (mV) | Median (mV) | Maksimum (mV) | Gain |", "|---:|---:|---:|---:|---:|---|"]
    for sec, x in stats.items():
        fmt = lambda v: '—' if v is None else f'{v:.6f}'
        out.append(f"| {sec}–{sec+1} | {x['valid']}/{x['total']} | {fmt(x['low'])} | {fmt(x['median'])} | {fmt(x['high'])} | {','.join(map(str,x['gains'])) or '—'} |")
    full = [sec for sec, x in stats.items() if x['valid'] >= 3 and x['valid'] == x['total']]
    last = int(rows[-1]['end'] // 1_000_000)
    tail = list(range(last-10, last))  # exclude partial first/last bins
    out += ["", "## Pemeriksaan kestabilan deskriptif", "",
            "Definisi eksplorasi: median per 1 detik dibandingkan median 10 detik terakhir yang lengkap. "
            "Lebar band = 3 × 1,4826 × median deviasi absolut sampel terhadap median detiknya sendiri; "
            "ini bukan toleransi akurasi yang disetujui. Pengujian memerlukan sampel valid dan berurutan pada setiap detik ekor."]
    done_ok = False
    if done:
        d = dict(PAIR.findall(done[-1]))
        try:
            done_ok = (int(d['count']) == len(rows) and int(d['truncated']) == 0 and
                       int(d['stimulusOk']) == 1 and int(d['restoreOk']) == 1)
        except (KeyError, ValueError):
            pass
    restore_main = [line for line in restores if line.startswith('GLD_MQ135_STEP_RESTORE ')]
    dac_lines = [line for line in restores if line.startswith('GLD_MQ135_STEP_DAC_RESTORE ')]
    try:
        rm = dict(PAIR.findall(restore_main[-1]))
        dm = [dict(PAIR.findall(line)) for line in dac_lines]
        done_ok = (done_ok and len(meta) == 1 and len(restore_main) == 1 and
                   int(rm['profileUnchanged']) == 1 and int(rm['restoredMask']) == 255 and
                   len(dm) == 8 and {int(x['ch']) for x in dm} == set(range(8)) and
                   all(int(x['ok']) == 1 and int(x['before']) == int(x['after']) for x in dm))
    except (IndexError, KeyError, ValueError):
        done_ok = False
    if not done_ok or not tail or any(sec not in full for sec in tail):
        out += ["", "Tidak dapat menentukan waktu stabil: rekaman tidak lengkap atau kurang data valid pada 10 detik terakhir."]
    else:
        reference = statistics.median(stats[s]['median'] for s in tail)
        residuals = [abs(v - stats[s]['median']) for s in tail for v in stats[s]['values']]
        noise = 1.4826 * statistics.median(residuals)
        band = 3 * noise
        tail_shift = max(abs(stats[s]['median']-reference) for s in tail)
        out += ["", f"- Median referensi ekor: {reference:.6f} mV.",
                f"- Estimasi noise robust per sampel: {noise:.6f} mV; band deskriptif ±{band:.6f} mV.",
                f"- Pergeseran maksimum median 1 detik pada ekor: {tail_shift:.6f} mV."]
        if band <= 0 or tail_shift > band:
            out += ["- Ekor belum memenuhi kriteria ini; waktu stabil tidak dapat ditentukan."]
        else:
            candidate = None
            for sec in sorted(stats):
                seq = range(sec, last)
                if sec < tail[0] and all(s in full and abs(stats[s]['median']-reference) <= band for s in seq):
                    candidate = sec
                    break
            out += [f"- Waktu paling awal menurut kriteria ini: {candidate} detik setelah write DAC selesai." if candidate is not None else
                    f"- Semua 10 detik terakhir konsisten dengan band; waktu stabil sebelum {tail[0]} detik belum terbukti."]
        out += ["- Ini hanya deskripsi rekaman satu transisi DAC, bukan batas aman universal atau pembuktian akurasi."]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(out)+"\n", encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == '__main__':
    main()
