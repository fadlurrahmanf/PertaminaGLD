import datetime, hashlib, importlib.util, json, shutil
from pathlib import Path

root = Path(r'D:\Github\PertaminaGLD')
stage = root / 'firmware/.pio/gld4-stability-ready-build-20261208/firmware'
binary = stage / '.pio/build-atex-private-candidates/gld_atex_model_1_running_dataset_candidate/firmware.bin'
package = root / 'apps/operator-hub/firmware-packages/gld_atex_model_1_running_dataset_candidate'
current = package / 'latest'
backup = package / 'before-stability-gate-20261208'
new = package / 'candidate-stability-gate-20261208'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(binary) == '989816aa2ce446b8de9039f0cc85aad85643412429380f624db09b9680d82074'
assert sha(current / 'firmware.bin') == '7a7e74ebb733ba7b0a5b61149a26de7e0cbc39cd97ae3e8052c62a68db0abee2'
assert sha(stage / 'gld/src/GldUnifiedMain.cpp') == '24405202859318fb93f5ef7852bc9176d9e792a5572cc0ddf8bbf42f652b336e'
assert sha(stage / 'gld/src/GldNullingService.cpp') == 'f13d86b2ede205bd28d5747cdaade70ce2a0f01470e5651f4bfaf03aac1a6b89'
assert sha(stage / 'gld/include/Gld4NullingStability.h') == 'ae73085107d41031517c96489803e2c22b373f1e99d244209c0b56eb9620997e'
assert not backup.exists() and not new.exists()
spec = importlib.util.spec_from_file_location('pack', root / 'firmware/tools/operator_package_post.py')
pack = importlib.util.module_from_spec(spec); spec.loader.exec_module(pack)
manifest = json.loads((current / 'manifest.json').read_text(encoding='utf-8'))
now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
manifest['createdAtUtc'] = now
manifest['source'].update(gitTreeState='build-output', firmwareTreeSnapshotSha256=pack._firmware_tree_snapshot_sha256(stage), platformioIniSha256=sha(stage / 'platformio.ini'), packagedAtUtc=now, buildCommand='pio run -e gld_atex_model_1_running_dataset_candidate')
entry = {'path':'firmware.bin','offset':'0x00010000','size':binary.stat().st_size,'sha256':sha(binary)}
manifest['flashFiles'] = [entry]
manifest['flashSetSha256'] = pack._flash_set_sha256([entry])
new.mkdir(); shutil.copy2(binary, new / 'firmware.bin')
(new / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
(new / 'manifest.sha256').write_text(sha(new / 'manifest.json') + '  manifest.json\n', encoding='ascii')
spec = importlib.util.spec_from_file_location('contract', root / 'firmware/tools/gld4_cycle_bench_contract.py')
contract = importlib.util.module_from_spec(spec); spec.loader.exec_module(contract)
contract.validate(manifest, [(entry, binary.read_bytes())], '', False)
shutil.copytree(current, backup)
assert sha(backup / 'firmware.bin') == '7a7e74ebb733ba7b0a5b61149a26de7e0cbc39cd97ae3e8052c62a68db0abee2'
old = package / 'switch-before-stability-gate-20261208'
assert not old.exists()
current.rename(old)
try: new.rename(current)
except BaseException:
    old.rename(current)
    raise
print('PROMOTED', sha(current / 'firmware.bin'), 'BACKUP', sha(backup / 'firmware.bin'))
