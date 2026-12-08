import csv, re, json
from pathlib import Path

p = Path(__file__).parent
log = (p / 'pendinginan-serial.log').read_text(encoding='utf-8', errors='replace')
begin = re.search(r'GLD_COLD_ARCHIVE_BEGIN count=(\d+) overflow=(\d+) offStartedMs=(\d+) onStartedMs=(\d+)', log)
assert begin and begin.group(2) == '0'
count, _, off, on = map(int, begin.groups())
segment = log[begin.end():log.index('GLD_COLD_ARCHIVE_END', begin.end())]
matches = re.findall(r'GLD_COLD_ARCHIVE uptimeMs=(\d+) valid=(\d+) ageMs=(\d+) tempC=([\d.\-]+) rh=([\d.\-]+)', segment)
assert len(matches) == count
with (p / 'dataset-sesi2.csv').open(encoding='utf-8-sig', newline='') as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)
assert len(rows) == 26765
extra = ['Fase', 'Waktu sejak pendinginan mulai (detik)', 'Jeda sejak sampel sebelumnya (detik)']
combined = []
for ts, valid, age, temp, rh in matches:
    row = dict.fromkeys(fields, '')
    row.update({'Waktu (ms)':ts,'Label pengujian':'pendinginan_sesi2','Temp (°C)':temp if valid=='1' else '', 'Humidity (%)':rh if valid=='1' else '', 'Fase':'Pendinginan'})
    combined.append(row)
for row in rows:
    row['Fase'] = 'Sensor menyala'
    combined.append(row)
previous = None
gaps=[]
for row in combined:
    t=int(row['Waktu (ms)'])
    row[extra[1]] = f'{(t-off)/1000:.3f}'
    if previous is not None:
        delta=t-previous
        row[extra[2]]=f'{delta/1000:.3f}'
        if delta > 1500: gaps.append({'awal_ms':previous, 'akhir_ms':t,'durasi_detik':delta/1000})
    previous=t
with (p / 'GLD4_sesi2_pendinginan_dan_pemanasan.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f, fieldnames=extra+fields)
    writer.writeheader(); writer.writerows(combined)
print(json.dumps({'cool_count':count,'mq_count':len(rows),'off_ms':off,'on_ms':on,'end_ms':previous,'gaps':gaps},ensure_ascii=False))
