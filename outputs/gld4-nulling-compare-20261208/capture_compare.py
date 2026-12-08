import json, time, urllib.request, sys
from pathlib import Path

BASE = 'http://127.0.0.1:5174'
OUT = Path(__file__).with_name('capture.log')
def request(path, token=None, body=None):
    headers = {'X-GLD-Bridge-Token': token} if token else {}
    data = None
    if body is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(BASE + path, data=data, headers=headers), timeout=10) as r:
        return json.load(r)

h = request('/api/health')
token = h['csrfToken']
status = request('/api/serial/status?slot=1', token)
if not status.get('connected') or status.get('port','').upper() != 'COM3':
    raise RuntimeError('COM3 no longer connected')
cursor = request('/api/serial/recent?slot=1&after=0', token)['sequence']
with OUT.open('x', encoding='utf-8', buffering=1) as f:
    request('/api/serial/write', token, {'slot':1,'line':'RUN_GLD4_EIGHT_COMPARE'})
    print('COMMAND_SENT', flush=True)
    deadline = time.monotonic() + 2400
    while time.monotonic() < deadline:
        state = request('/api/serial/recent?slot=1&after='+str(cursor), token)
        for row in state.get('lines', []):
            line = row['line']
            if line.startswith('GLD_COMPARE_') or ('GLD_CMD_ACK_JSON' in line and 'GLD4_EIGHT_COMPARE' in line):
                f.write(line + '\n')
                if line.startswith(('GLD_COMPARE_START','GLD_COMPARE_PHASE','GLD_COMPARE_RESTORE','GLD_COMPARE_DONE','GLD_COMPARE_ABORT')) or ('GLD_CMD_ACK_JSON' in line and 'GLD4_EIGHT_COMPARE' in line):
                    print(line, flush=True)
                if line.startswith('GLD_COMPARE_DONE '):
                    sys.exit(0)
                if 'GLD_CMD_ACK_JSON' in line and 'GLD4_EIGHT_COMPARE' in line and ('"status":"rejected"' in line or '"status":"error"' in line):
                    sys.exit(2)
        cursor = state['sequence']
        time.sleep(0.5)
    raise TimeoutError('No completion observed; do not restart test automatically')
