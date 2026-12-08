import json
from collections import deque
from pathlib import Path
p=Path(__file__).parent
d=json.loads((p/'data_gabungan.json').read_text(encoding='utf-8'))
names=['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2']
def stats(v):
    a=[x for x in v if isinstance(x,(int,float))]
    return [a[0],a[-1],min(a),max(a),a[-1]-a[0]] if a else [None]*5
def build(s):
    rows=s['rows']; active=[r for r in rows if r[2]=='Sensor menyala']
    mq=[[n,*stats([r[4+i] for r in active])] for i,n in enumerate(names)]
    env=[]
    for label,ix in [('Suhu (°C)',14),('RH (%)',15)]:
        allv=[r[ix] for r in rows if isinstance(r[ix],(float,int))]
        onv=[r[ix] for r in active if isinstance(r[ix],(float,int))]
        env.append([label,allv[0],onv[0],allv[-1],min(allv),max(allv),allv[-1]-allv[0]])
    window=deque(); sums=[0.0]*8; ma=[[] for _ in names];prev=None
    for r in active:
        t=r[0]; vals=r[4:12]
        if prev is not None and t-prev>1500:window.clear();sums=[0.0]*8
        if any(not isinstance(v,(float,int)) for v in vals):continue
        while window and window[0][0]<=t-60000:
            _,old=window.popleft();sums=[a-b for a,b in zip(sums,old)]
        window.append((t,vals));sums=[a+b for a,b in zip(sums,vals)]
        for i,v in enumerate(sums):ma[i].append(v/len(window))
        prev=t
    return {'mq':mq,'env':env,'ma':[[n,*stats(ma[i])] for i,n in enumerate(names)]}
output={str(i):build(d[key]) for i,key in [(1,'a'),(2,'b')]}
(p/'analisis_angka.json').write_text(json.dumps(output,ensure_ascii=False),encoding='utf-8')
print('perhitungan lengkap untuk dua sesi; sumber seluruh sampel')
