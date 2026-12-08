import csv,json,statistics,math,collections
p=r'D:\Github\PertaminaGLD\apps\gld-operator\dual-board-recorder\output\dua_board_20261202_224746_65a847.csv'
with open(p,encoding='utf-8-sig',newline='') as f:
 r=list(csv.DictReader(f)); cols=list(r[0])
nums={'detik_sejak_mulai','dalam_suhu_C','dalam_RH_pct','luar_suhu_C','luar_RH_pct','selisih_waktu_ms','mq_jeda_scan_ms'}|{f'MQ{i}_V' for i in ['8','135','3','5','4','7','6','2']}
def convert(k,v):
 if not v:return None
 if k in nums:
  try:return float(v)
  except:return None
 if v in ('True','False'):return v=='True'
 return v
raw=[[convert(k,row[k]) for k in cols] for row in r]
fields=['dalam_suhu_C','luar_suhu_C','dalam_RH_pct','luar_RH_pct']+[f'MQ{i}_V' for i in ['8','135','3','5','4','7','6','2']]
groups=collections.OrderedDict()
for x in r:
 t=float(x['detik_sejak_mulai']); k=int(t//10); groups.setdefault(k,[]).append(x)
rows=[]
for k,rs in groups.items():
 values=[]
 for f in fields:
  v=[float(x[f]) for x in rs if x[f]]
  values.append(statistics.mean(v) if v else None)
 rows.append([round(statistics.mean(float(x['detik_sejak_mulai']) for x in rs)/60,3)]+values)
ma=[]
for i,row in enumerate(rows):
 z=[row[0]]
 for j in range(1,len(row)):
  vals=[q[j] for q in rows[max(0,i-5):i+1] if q[j] is not None]
  z.append(statistics.mean(vals) if row[j] is not None and vals else None)
 ma.append(z)
summary=[]
for f in fields:
 v=[float(x[f]) for x in r if x[f]]
 summary.append([f,len(v),v[0] if v else None,v[-1] if v else None,min(v) if v else None,max(v) if v else None,(v[-1]-v[0]) if v else None])
out={'cols':cols,'raw':raw,'fields':fields,'chart':rows,'ma':ma,'summary':summary,'phases':dict(collections.Counter(x['fase'] for x in r))}
with open(r'D:\Github\PertaminaGLD\outputs\gld4-dua-board-20261202\prepared.json','w',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False)
print(len(r),len(rows),cols.__len__())
