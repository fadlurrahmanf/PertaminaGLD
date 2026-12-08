"""Analyze private GLD4 control/step captures without asserting device accuracy.

All times are taken from actual ADC conversion end timestamps.  A 3-MAD band
is a descriptive noise criterion, not an engineering acceptance tolerance.
"""
import argparse
import math
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

PAIR = re.compile(r"([A-Za-z][A-Za-z0-9_]*)=([^\s]+)")
NAMES = ("MQ8", "MQ135", "MQ3", "MQ5", "MQ4", "MQ7", "MQ6", "MQ2")


def fields(line):
    return dict(PAIR.findall(line))


def parse(path):
    phases, samples, restores = {}, defaultdict(list), {}
    start = done = None
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        text = line[line.find("GLD_COMPARE_"):] if "GLD_COMPARE_" in line else ""
        if not text:
            continue
        item = fields(text)
        if text.startswith("GLD_COMPARE_START "):
            if start is not None:
                raise ValueError("duplicate START")
            start = item
        elif text.startswith("GLD_COMPARE_PHASE "):
            key = (int(item["ch"]), item["phase"])
            if key in phases:
                raise ValueError("duplicate phase")
            phases[key] = item
        elif text.startswith("GLD_COMPARE_SAMPLE "):
            key = (int(item["ch"]), item["phase"])
            samples[key].append({"i": int(item["i"]), "start": int(item["startUs"]),
                                 "end": int(item["endUs"]), "raw": int(item["raw"]),
                                 "voltage": float(item["voltage"]), "gain": int(item["gain"]),
                                 "status": int(item["status"]), "saturated": int(item["saturated"])})
        elif text.startswith("GLD_COMPARE_RESTORE "):
            ch = int(item["ch"])
            if ch in restores:
                raise ValueError("duplicate restore")
            restores[ch] = item
        elif text.startswith("GLD_COMPARE_DONE "):
            if done is not None:
                raise ValueError("duplicate DONE")
            done = item
    if start is None:
        raise ValueError("missing START")
    complete = bool(start.get("device") == "1001" and start.get("power") == "255" and
                    start.get("sensors") == "8" and done and
                    done.get("attempted") == "8" and
                    done.get("verifiedMask") == "255" and
                    all(done.get(k) == "1" for k in ("restoreOk", "profileUnchanged", "powerUnchanged", "complete")))
    if complete:
        keys = {(ch, phase) for ch in range(8) for phase in ("control", "step")}
        complete = (set(phases) == keys and set(samples) == keys and
            set(restores) == set(range(8)) and all(
            v.get("ok") == "1" and v.get("readOk") == "1" and v.get("before") == v.get("after")
            for v in restores.values()))
    return start, phases, samples, restores, done, complete


def summarize(phase, samples):
    issues = []
    if not phase:
        return {"issues": ["fase tidak ada"]}
    expected = phase.get("before") if phase.get("phase") == "control" else phase.get("stimulus")
    if phase.get("writeOk") != "1" or phase.get("readOk") != "1" or expected != phase.get("readback"):
        issues.append("penulisan/readback DAC belum terbukti")
    if phase.get("powerOk") != "1":
        issues.append("status daya saat fase tidak terverifikasi")
    if phase.get("truncated") != "0":
        issues.append("rekaman terpotong")
    try:
        if int(phase["count"]) != len(samples):
            issues.append("jumlah sampel tidak cocok")
    except (KeyError, ValueError):
        issues.append("jumlah sampel hilang")
    if [x["i"] for x in samples] != list(range(len(samples))):
        issues.append("indeks sampel hilang/duplikat")
    if any(x["end"] < x["start"] for x in samples) or any(a["end"] > b["start"] for a,b in zip(samples, samples[1:])):
        issues.append("timestamp tidak berurutan")
    if any(b["end"] - a["end"] > 1_000_000 for a,b in zip(samples, samples[1:])):
        issues.append("jeda antarsampel melebihi 1 detik")
    invalid = [x for x in samples if x["status"] != 0 or x["saturated"] != 0 or not math.isfinite(x["voltage"])]
    if invalid:
        issues.append(f"{len(invalid)} sampel tidak valid/tersaturasi")
    if not samples:
        return {"issues": issues + ["sampel kosong"]}
    if len({x["gain"] for x in samples}) != 1:
        issues.append("gain ADC berubah selama fase")
    intervals = [(b["end"]-a["end"])/1000 for a,b in zip(samples, samples[1:])]
    durations = [(x["end"]-x["start"])/1000 for x in samples]
    result = {"issues": issues, "count": len(samples), "invalid": len(invalid),
              "first_ms": samples[0]["end"]/1000, "end_s": samples[-1]["end"]/1e6,
              "conversion_ms": st.median(durations), "interval_ms": st.median(intervals) if intervals else None,
              "gains": sorted({x["gain"] for x in samples}), "bins": {}}
    bins = defaultdict(list)
    for x in samples:
        if x not in invalid:
            bins[x["end"]//1_000_000].append(x["voltage"]*1000)
    result["bins"] = {k: {"median": st.median(v), "min": min(v), "max": max(v), "n": len(v)} for k,v in bins.items()}
    # Require each of ten complete 1-second tail bins, at least 3 readings per
    # second, no rejected data, 60s observation and unbroken sample indices.
    if issues or result["end_s"] < 59 or any(k not in bins or len(bins[k]) < 3 for k in range(50, 60)):
        result["reason"] = "rekaman tidak lengkap atau ekor kurang data valid"
        return result
    tail_medians = [result["bins"][k]["median"] for k in range(50,60)]
    noise_residuals = [abs(v - result["bins"][k]["median"]) for k in range(50,60) for v in bins[k]]
    noise = 1.4826 * st.median(noise_residuals)
    ref = st.median(tail_medians)
    band = 3 * noise
    result.update(tail_reference=ref, tail_noise=noise, descriptive_band=band,
                  tail_median_drift=tail_medians[-1]-tail_medians[0])
    if max(abs(x-ref) for x in tail_medians) > band:
        result["reason"] = "median ekor berubah melebihi band noise deskriptif"
        return result
    # 1-second resolution by construction; no claim about <= 5 ms behavior.
    candidates = [k for k in range(60) if all(j in bins and len(bins[j]) >= 3 and
                  abs(result["bins"][j]["median"]-ref) <= band for j in range(k,60))]
    result["descriptive_seconds"] = min(candidates) if candidates else None
    result["reason"] = "kriteria statistik deskriptif, bukan toleransi akurasi" if candidates else "tidak ada waktu yang memenuhi kriteria"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs="+", type=Path, help="One complete control/step capture per repeat")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--min-repeats", type=int, default=3)
    args = parser.parse_args()
    if args.min_repeats < 1:
        parser.error("--min-repeats must be positive")
    out = ["# Analisis GLD4: kontrol dan langkah DAC", "",
           "Band statistik 3 × noise robust bukan toleransi akurasi. Waktu dalam tabel bersifat eksplorasi, resolusi 1 detik, dan hanya untuk kondisi yang diukur.", ""]
    results = defaultdict(list)
    for attempt, path in enumerate(args.captures, 1):
        start, phases, samples, restores, done, complete = parse(path)
        out += [f"## Rekaman {attempt}: {path.name}", "", f"- Metadata: `{start}`", f"- Pemulihan daya, profil dan delapan DAC: {'terverifikasi' if complete else 'belum terverifikasi'}.", "",
                "| Sensor | Fase | Valid / total | Interval median (ms) | Gain | Median ekor (mV) | Noise robust (mV) | Drift ekor (mV) | Waktu deskriptif (s) / batasan |",
                "|---|---|---:|---:|---|---:|---:|---:|---|"]
        for ch,name in enumerate(NAMES):
            pair = {kind: summarize(phases.get((ch,kind)), samples.get((ch,kind), []))
                    for kind in ("control", "step")}
            control_ready = pair['control'].get('descriptive_seconds') is not None
            same_gain = pair['control'].get('gains') == pair['step'].get('gains')
            for kind in ("control", "step"):
                r = pair[kind]
                if not complete:
                    r["reason"] = "pemulihan keseluruhan belum terverifikasi"
                    r.pop("descriptive_seconds", None)
                elif kind == 'step' and (not control_ready or not same_gain):
                    r["reason"] = "kontrol belum stabil atau gain kontrol dan step berbeda"
                    r.pop("descriptive_seconds", None)
                results[(ch,kind)].append(r)
                fmt = lambda k: f"{r[k]:.3f}" if r.get(k) is not None else "—"
                valid = f"{r['count']-r['invalid']}/{r['count']}" if 'count' in r else '—'
                value = (f"interval {r['descriptive_seconds']}–{r['descriptive_seconds']+1}"
                         if r.get('descriptive_seconds') is not None
                         else r.get('reason', '; '.join(r['issues'])))
                out.append(f"| {name} | {kind} | {valid} | {fmt('interval_ms')} | {','.join(map(str,r.get('gains',[]))) or '—'} | {fmt('tail_reference')} | {fmt('tail_noise')} | {fmt('tail_median_drift')} | {value} |")
        out += ["", "### Data per detik", "", "| Sensor | Fase | Detik | Minimum (mV) | Median (mV) | Maksimum (mV) |", "|---|---|---:|---:|---:|---:|"]
        for ch,name in enumerate(NAMES):
            for kind in ("control","step"):
                r=results[(ch,kind)][-1]
                for second, b in sorted(r.get('bins',{}).items()):
                    out.append(f"| {name} | {kind} | {second} | {b['min']:.3f} | {b['median']:.3f} | {b['max']:.3f} |")
        out.append("")
    out += ["## Batas kesimpulan", "", f"- Pengulangan yang disyaratkan untuk penilaian repeatability: **{args.min_repeats} kali** per sensor dan fase.",
            "- Kestabilan kontrol diperlukan untuk menafsirkan step; drift lingkungan dan perubahan gain tetap dapat merancukan hasil.",
            "- Ambang toleransi final perlu kebutuhan akurasi aplikasi dan verifikasi independen. Noise dari pengujian ini hanya batas empiris, bukan angka aman otomatis."]
    for ch,name in enumerate(NAMES):
        clean = min(sum('descriptive_seconds' in r for r in results[(ch,k)]) for k in ('control','step'))
        if clean < args.min_repeats:
            out.append(f"- {name}: bukti berulang belum cukup ({100*clean/args.min_repeats:.1f}% ({clean}/{args.min_repeats})); jangan tetapkan waktu atau toleransi final.")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text('\n'.join(out)+'\n', encoding='utf-8')
    print(f"Wrote {args.output}")


if __name__ == '__main__':
    main()
