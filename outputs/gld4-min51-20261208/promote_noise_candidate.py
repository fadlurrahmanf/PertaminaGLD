import datetime, hashlib, importlib.util, json, shutil
from pathlib import Path

root = Path(r'D:\Github\PertaminaGLD')
stage = root / 'firmware/.pio/gld4-fixed64-readback-build-20261208/firmware'
binary = stage / '.pio/build-atex-private-candidates/gld_atex_model_1_running_dataset_candidate/firmware.bin'
package = root / 'apps/operator-hub/firmware-packages/gld_atex_model_1_running_dataset_candidate'
current = package / 'latest'
backup = package / 'before-fixed64-readback-20261208'
new = package / 'candidate-fixed64-readback-20261208'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(binary) == 'ccdf73843b3f84757505eeb8d3c97175fe370d78a94bfd428cf269a0948281bc'
assert sha(current / 'firmware.bin') == 'aea46290b7bd28ce83174cac3ca882492eda550d0b2aba606856bdf057e6b907'
assert sha(stage / 'gld/src/GldNullingService.cpp') == 'b3d05d5a34498c8b02e003deef445f0d4dbb86eb2c5719d046f878c5b216337c'
assert sha(stage / 'gld/src/GldAds1256Reader.cpp') == 'b90d10dac5fca3e1574848f9449823adfbae3d4451887f8165b93652c2d9ffee'
assert sha(stage / 'gld/include/GldAds1256Reader.h') == '15d5b5320e14871f1fb33f4cdd8a3c19cc3eee8e4437a8eb8322a0cf12db97a3'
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
assert sha(backup / 'firmware.bin') == 'aea46290b7bd28ce83174cac3ca882492eda550d0b2aba606856bdf057e6b907'
old = package / 'switch-before-fixed64-readback-20261208'
assert not old.exists()
current.rename(old)
try: new.rename(current)
except BaseException:
    old.rename(current)
    raise
print('PROMOTED', sha(current / 'firmware.bin'), 'BACKUP', sha(backup / 'firmware.bin'))
