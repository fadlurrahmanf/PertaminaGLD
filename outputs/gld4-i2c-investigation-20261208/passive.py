import json,time,urllib.request
H='http://127.0.0.1:5174'
def get(path,tok=None):
    r=urllib.request.Request(H+path,headers={'X-GLD-Bridge-Token':tok} if tok else {})
    return json.load(urllib.request.urlopen(r,timeout=20))
tok=get('/api/health')['csrfToken']
cur=get('/api/serial/recent?slot=1&after=0',tok)['sequence']
phase='?';t0=time.time();out=open('passive.jsonl','w')
while time.time()-t0<420:
    d=get('/api/serial/recent?slot=1&after=%d'%cur,tok); cur=d['sequence']
    for r in d['lines']:
        l=r['line']
        if l.startswith('GLD_24V_CYCLE_STATUS_JSON '):
            j=json.loads(l[26:]); phase=j.get('phase','?'); out.write(json.dumps({'k':'cyc','t':round(time.time()-t0,1),'phase':phase,'batches':j.get('batches'),'fan':j.get('fan')})+'\n')
        elif l.startswith('GLD_TELEMETRY_JSON '):
            j=json.loads(l[19:]); t=j['telemetry']
            out.write(json.dumps({'k':'tel','t':round(time.time()-t0,1),'phase':phase,'sampleMs':t['sampleMs'],'v':[round(x*1000,2) for x in t['sensorVoltage']],'g':t['sensorGain'],'obs':t.get('observationOnly')})+'\n')
        elif l.startswith(('GLD_ML_RESULT','GLD_SENSOR_SCAN')):
            out.write(json.dumps({'k':'ml','t':round(time.time()-t0,1),'line':l[:160]})+'\n')
    out.flush(); time.sleep(1.5)
out.write('{"k":"end"}\n'); out.close()
