from datetime import datetime, timezone
from pathlib import Path
import hashlib, json, shutil, subprocess, sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'firmware/tools'))
import operator_package_post as p
from create_gld4_model_bench_packages import make_package
import gld4_cycle_bench_contract as contract
project=root/'firmware/.pio/gld4-direction-build-20261208/firmware'
env='gld_atex_model_1_running_dataset_candidate'
target=root/'apps/operator-hub/firmware-packages'/env
latest=target/'latest'; backup=target/'before-direction-gate-20261208'; staged=target/'stage-direction-20261208'; previous=target/'switch-before-direction-gate-20261208'
assert all(not x.exists() for x in (backup,staged,previous))
old=(latest/'firmware.bin').read_bytes(); assert hashlib.sha256(old).hexdigest()==contract.MODEL_1_STABILITY_GATE_BACKUP_SHA256
old_manifest=json.loads((latest/'manifest.json').read_text()); contract.validate(old_manifest,[(old_manifest['flashFiles'][0],old)],'1001',False)
timestamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
source={'gitCommit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'gitTreeState':'build-output','gitTreeStateScope':'firmware/','firmwareTreeSnapshotSha256':p._firmware_tree_snapshot_sha256(project),'platformioCoreVersion':'6.1.19','platformioIniSha256':p._sha256(project/'platformio.ini'),'packagedAtUtc':timestamp}
manifest,binary=make_package(env,1,project,source,p._version_constants(project),timestamp)
staged.mkdir(); (staged/'firmware.bin').write_bytes(binary); (staged/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8'); (staged/'manifest.sha256').write_text(f"{p._sha256(staged/'manifest.json')}  manifest.json\n",encoding='ascii')
shutil.copytree(latest,backup); assert hashlib.sha256((backup/'firmware.bin').read_bytes()).hexdigest()==contract.MODEL_1_STABILITY_GATE_BACKUP_SHA256
latest.rename(previous)
try: staged.rename(latest)
except BaseException: previous.rename(latest); raise
print('promoted',manifest['flashFiles'][0]['sha256'],'backup',contract.MODEL_1_STABILITY_GATE_BACKUP_SHA256)
