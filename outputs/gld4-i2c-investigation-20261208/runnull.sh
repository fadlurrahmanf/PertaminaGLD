#!/bin/bash
# usage: runnull.sh N  -> controller-kneeN
N=$1
T=$(curl -s http://127.0.0.1:5174/api/health | python -c "import sys,json;print(json.load(sys.stdin)['csrfToken'])")
curl -s -X POST http://127.0.0.1:5174/api/serial/connect -H "X-GLD-Bridge-Token: $T" -H "Content-Type: application/json" -d '{"slot":1,"port":"COM3","baud":115200}' >/dev/null
for i in $(seq 1 20); do
 A=$(curl -s "http://127.0.0.1:5174/api/serial/recent?slot=1&after=0" -H "X-GLD-Bridge-Token: $T" | python -c "import sys,json;print(json.load(sys.stdin)['sequence'])")
 curl -s -X POST http://127.0.0.1:5174/api/serial/write -H "X-GLD-Bridge-Token: $T" -H "Content-Type: application/json" -d '{"slot":1,"line":"GET_STATUS"}' >/dev/null; sleep 5
 R=$(curl -s "http://127.0.0.1:5174/api/serial/recent?slot=1&after=$A" -H "X-GLD-Bridge-Token: $T" | python -c "
import sys,json
for r in json.load(sys.stdin)['lines']:
    l=r['line']
    if l.startswith('GLD_STATUS_JSON '):
        j=json.loads(l[16:]); print(j['sensorPower']['outputMask'],j['environment']['tca9548a']['detected'],j['mode'])")
 echo "$R"|tail -1
 echo "$R" | grep -q "^255 True inference" && break
done
rm -f controller-knee$N.log; sed "s#controller-knee4.log#controller-knee$N.log#" controller-knee4.mjs > controller-knee$N.mjs
(nohup node controller-knee$N.mjs > controller-knee$N.out 2>&1 &); sleep 5
until grep -qE "^RUN_COMPLETE|^Error" controller-knee$N.out; do sleep 10; done
python - <<PY
import re,datetime as dt
L=open('controller-knee$N.log',encoding='utf8',errors='ignore').read().splitlines()
def ts(l): return dt.datetime.fromisoformat(l[:24].replace('Z','+00:00'))
start=[ts(l) for l in L if 'NULLING_SEQUENTIAL mode' in l][0]
for l in L:
    if re.search(r'ATTEMPT_DONE|SERVICE_DONE|RUNTIME_RESULT|NVS_SAVE|COMMIT_VERIFY|AUTO_MODE',l): print(l[25:180].replace('SERIAL ',''))
d=[ts(l) for l in L if 'NULLING_SERVICE_DONE' in l]
print('TOTAL %.1f s'%(d[0]-start).total_seconds() if d else 'no SERVICE_DONE')
PY
