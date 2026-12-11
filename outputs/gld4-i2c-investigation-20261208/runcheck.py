import json,re,time,urllib.request
H='http://127.0.0.1:5174'
def req(path,data=None,tok=None):
    r=urllib.request.Request(H+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json',**({'X-GLD-Bridge-Token':tok} if tok else {})})
    return json.load(urllib.request.urlopen(r,timeout=20))
tok=req('/api/health')['csrfToken']
# reference from nulling log run 7
ref={}
for l in open('controller-knee7.log',encoding='utf8',errors='ignore'):
    m=re.search(r'NULLING_CH_OK ch=(\d) sensor=(\w+) dac=(\d+) baseline=([\d.]+) after=([\d.]+) target=([\d.]+)',l)
    if m: ref[int(m.group(1))]=(m.group(2),int(m.group(3)),float(m.group(4)),float(m.group(5)),float(m.group(6)))
print('REF',json.dumps(ref))
t0=time.time(); out=[]
while time.time()-t0<780:
    seq=req('/api/serial/recent?slot=1&after=0',tok=tok)['sequence']
    req('/api/serial/write',{'slot':1,'line':'GET_STATUS'},tok)
    time.sleep(6)
    for r in req('/api/serial/recent?slot=1&after=%d'%seq,tok=tok)['lines']:
        l=r['line']
        if l.startswith('GLD_STATUS_JSON '):
            j=json.loads(l[16:]); t=j['telemetry']
            row=(round(time.time()-t0),j['uptimeMs'],j['mode'],t['sensorVoltage'],t['sensorGain'],j['sensorPower']['outputMask'])
            out.append(row); print(json.dumps(row),flush=True); break
    time.sleep(24)
print('DONE')
