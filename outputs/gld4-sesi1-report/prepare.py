import csv, json, re, pathlib
from collections import deque

root = pathlib.Path(r'D:\Github\PertaminaGLD')
backup = root / 'apps/gld-operator/output/datasets/backup-uji-gld4-20261126-sesi1'
with (backup/'dataset-GLD-1001-20261126-001552-3059261b.csv').open(encoding='utf-8-sig', newline='') as f:
    reader = csv.DictReader(f)
    headers = reader.fieldnames
    rows = list(reader)
log = (backup/'20261125T181657_serial.log').read_text(encoding='utf-8',errors='replace')
begin = re.search(r'GLD_COLD_ARCHIVE_BEGIN count=(\d+) overflow=(\d+) offStartedMs=(\d+) onStartedMs=(\d+)', log)
end = re.search(r'GLD_COLD_ARCHIVE_END count=(\d+) overflow=(\d+)',log)
if not begin or not end or begin[2] != '0' or end[2] != '0': raise RuntimeError('Arsip pendinginan tidak lengkap')
off, on = int(begin[3]), int(begin[4])
matches = re.findall(r'GLD_COLD_ARCHIVE uptimeMs=(\d+) valid=(\d+) ageMs=(\d+) tempC=([\d.-]+) rh=([\d.-]+)',log)
if len(matches)!=int(begin[1]) or len(matches)!=int(end[1]): raise RuntimeError('Jumlah data pendinginan tidak cocok')
data=[]
for ms,valid,age,temp,rh in matches:
    data.append([int(ms), (int(ms)-off)/60000, 'Pendinginan', None, *([None]*8), None, None, float(temp) if valid=='1' else None, float(rh) if valid=='1' else None, *([None]*16)])
for item in rows:
    values=[]
    for k in headers:
        val=item[k]
        if k=='Label pengujian': values.append(val)
        elif val=='': values.append(None)
        else: values.append(float(val))
    data.append([int(item[headers[0]]),(int(item[headers[0]])-off)/60000,'Sensor menyala',values[1],*values[2:]])
if any(data[i][0] >= data[i+1][0] for i in range(len(data)-1)): raise RuntimeError('Waktu tidak berurutan')
window=deque()
totals=[0.0]*8
for row in data:
    if row[2] == 'Pendinginan':
        row.extend([None]*8)
        continue
    values=row[4:12]
    while window and window[0][0] <= row[0]-60000:
        _, old=window.popleft()
        totals=[a-b for a,b in zip(totals,old)]
    window.append((row[0],values))
    totals=[a+b for a,b in zip(totals,values)]
    row.extend([x/len(window) for x in totals])
out={'headers':['Uptime GLD (ms)','Menit sejak pendinginan','Fase','Label pengujian',*headers[2:],*[f'{x} MA 1 menit (V)' for x in ('MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2')]],'rows':data,'off':off,'on':on,'cold_count':len(matches),'on_count':len(rows)}
(root/'outputs/gld4-sesi1-report/data.json').write_text(json.dumps(out,ensure_ascii=False),encoding='utf-8')
print('cool',len(matches),'sensor',len(rows),'seconds off',(on-off)/1000,'duration on',(data[-1][0]-on)/1000)
