"""Package the isolated, verified GLD4 app build without contacting hardware."""
import datetime as dt
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

root = Path(r'D:\Github\PertaminaGLD').resolve()
stage = root / 'firmware/.pio/gld4-seq-null-build-20261209/firmware'
binary = stage / '.pio/build-atex-private-candidates/gld_atex_model_1_running_dataset_candidate/firmware.bin'
package_root = (root / 'apps/operator-hub/firmware-packages/gld_atex_model_1_running_dataset_candidate').resolve()
current = package_root / 'latest'
backup = package_root / 'before-seq-knee-fix-20261209'
switch = package_root / 'switch-before-seq-knee-fix-20261209'
candidate = package_root / 'staged-seq-knee-fix-20261209'
for path in (current, backup, switch, candidate):
    if path.parent.resolve() != package_root:
        raise RuntimeError('Package path outside target root')
if any(path.exists() for path in (backup, switch, candidate)):
    raise RuntimeError('Package promotion output already exists; inspect before retry')
old = json.loads((current / 'manifest.json').read_text(encoding='utf-8'))
old_hash = hashlib.sha256((current / 'firmware.bin').read_bytes()).hexdigest()
if old_hash != '5ce8e656c043b0f43350ab99b6a980b7a41ca85063badc29bc973f82efe7ecc0':
    raise RuntimeError('Unexpected current package; will not replace it')
new_hash = hashlib.sha256(binary.read_bytes()).hexdigest()
if new_hash != '6df466f3914a59fdabf7ec9779ca1a9414e1debba38acae53d1a0eeecabcaea8':
    raise RuntimeError('Build hash mismatch')
spec = importlib.util.spec_from_file_location('operator_package_post', root/'firmware/tools/operator_package_post.py')
post = importlib.util.module_from_spec(spec)
spec.loader.exec_module(post)
shutil.copytree(current, backup)
if hashlib.sha256((backup/'firmware.bin').read_bytes()).hexdigest() != old_hash:
    raise RuntimeError('Backup verification failed')
candidate.mkdir()
shutil.copy2(binary, candidate/'firmware.bin')
now = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
old['createdAtUtc'] = now
old['source']['packagedAtUtc'] = now
old['source']['firmwareTreeSnapshotSha256'] = post._firmware_tree_snapshot_sha256(stage)
old['source']['platformioIniSha256'] = hashlib.sha256((stage/'platformio.ini').read_bytes()).hexdigest()
old['source']['gitTreeState'] = 'build-output'
old['flashFiles'] = [{'path':'firmware.bin','offset':'0x00010000','size':binary.stat().st_size,'sha256':new_hash}]
old['flashSetSha256'] = post._flash_set_sha256(old['flashFiles'])
manifest = (json.dumps(old, indent=2)+'\n').encode('utf-8')
(candidate/'manifest.json').write_bytes(manifest)
(candidate/'manifest.sha256').write_text(hashlib.sha256(manifest).hexdigest()+'  manifest.json\n', encoding='ascii')
current.rename(switch)
candidate.rename(current)
print('PROMOTED',new_hash,'backup',old_hash)
