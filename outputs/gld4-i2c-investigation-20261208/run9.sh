#!/bin/bash
T=$(curl -s http://127.0.0.1:5174/api/health | python -c "import sys,json;print(json.load(sys.stdin)['csrfToken'])")
curl -s -X POST http://127.0.0.1:5174/api/serial/connect -H "X-GLD-Bridge-Token: $T" -H "Content-Type: application/json" -d '{"slot":1,"port":"COM3","baud":115200}' >/dev/null
for i in $(seq 1 30); do
 A=$(curl -s "http://127.0.0.1:5174/api/serial/recent?slot=1&after=0" -H "X-GLD-Bridge-Token: $T" | python -c "import sys,json;print(json.load(sys.stdin)['sequence'])")
 curl -s -X POST http://127.0.0.1:5174/api/serial/write -H "X-GLD-Bridge-Token: $T" -H "Content-Type: application/json" -d '{"slot":1,"line":"GET_STATUS"}' >/dev/null; sleep 5
 R=$(curl -s "http://127.0.0.1:5174/api/serial/recent?slot=1&after=$A" -H "X-GLD-Bridge-Token: $T" | python -c "
import sys,json
for r in json.load(sys.stdin)['lines']:
    l=r['line']
    if l.startswith('GLD_STATUS_JSON '):
        j=json.loads(l[16:]); print(j['sensorPower']['outputMask'],j['environment']['tca9548a']['detected'],j['mode'],j['uptimeMs'])")
 echo "PRE $i: $(echo "$R"|tail -1)"
 echo "$R" | grep -q "^255 True inference" && break
done
node controller-knee9.mjs > controller-knee9.out 2>&1
echo FINISHED >> controller-knee9.out
