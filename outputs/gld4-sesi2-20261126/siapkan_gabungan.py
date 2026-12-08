import json
from pathlib import Path
p=Path(__file__).parent
a=json.loads((p.parent/'gld4-sesi1-report/data.json').read_text(encoding='utf-8'))
b=json.loads((p/'data_excel.json').read_text(encoding='utf-8'))
helper=[]
for data,kind in [(a,1),(b,2)]:
    if kind==1:
        points=[]; last=-1e30
        for r in data['rows']:
            if r[0]-last>=5000:
                points.append([r[1],*r[4:12],r[14],r[15],*r[32:40]]);last=r[0]
    else: points=data['chart']
    helper.append(points)
(p/'data_gabungan.json').write_text(json.dumps({'a':a,'b':b,'ha':helper[0],'hb':helper[1]},ensure_ascii=False),encoding='utf-8')
print('sesi1',len(a['rows']),'sesi2',len(b['rows']),'grafik',len(helper[0]),len(helper[1]))
