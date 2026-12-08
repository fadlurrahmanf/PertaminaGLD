import csv,json
from pathlib import Path
from collections import deque
p=Path(__file__).parent
with (p/'GLD4_sesi2_pendinginan_dan_pemanasan.csv').open(encoding='utf-8-sig',newline='') as f:
    reader=csv.DictReader(f); source=list(reader)
mq=['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2']
headers=['Uptime GLD (ms)','Menit sejak pendinginan','Fase','Label pengujian']+[f'{x} (V)' for x in mq]+['Predicted Class','Confidence','Temp (°C)','Humidity (%)']+[f'Gain {x}' for x in mq]+[f'Status {x}' for x in mq]
def number(x):
    return float(x) if x not in ('',None) else None
rows=[]; chart=[]; win=deque(); sums=[0.0]*8; last_chart=-1e30; prev=None
for row in source:
    t=int(row['Waktu (ms)']); minute=float(row['Waktu sejak pendinginan mulai (detik)'])/60
    vals=[number(row[f'{x} (V)']) for x in mq]
    rowout=[t,minute,row['Fase'],row['Label pengujian'],*vals,number(row['Predicted Class']),number(row['Confidence']),number(row['Temp (°C)']),number(row['Humidity (%)']),*[number(row[f'Gain {x}']) for x in mq],*[number(row[f'Status {x}']) for x in mq]]
    rows.append(rowout)
    if prev is not None and t-prev>1500:
        chart.append([(t+prev)/120000-163243/60000]+[None]*18)
        win.clear(); sums=[0.0]*8
    if all(v is not None for v in vals):
        while win and win[0][0]<=t-60000:
            _,old=win.popleft(); sums=[a-b for a,b in zip(sums,old)]
        win.append((t,vals)); sums=[a+b for a,b in zip(sums,vals)]
        avg=[x/len(win) for x in sums]
    else: avg=[None]*8
    if t-last_chart>=5000 or prev is None:
        chart.append([minute,*vals,number(row['Temp (°C)']),number(row['Humidity (%)']),*avg]); last_chart=t
    prev=t
out={'headers':headers,'rows':rows,'chart':chart,'off':163243,'on':1402973,'cold_count':1237,'on_count':26765}
(p/'data_excel.json').write_text(json.dumps(out,ensure_ascii=False),encoding='utf-8')
print('raw',len(rows),'graph',len(chart))
