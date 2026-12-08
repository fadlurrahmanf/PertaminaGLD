import sys, json, subprocess
from pathlib import Path
from datetime import datetime, timezone

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'firmware/tools'))
import operator_package_post as provenance
import create_gld4_model_bench_packages as packaging

project = root / 'firmware/.pio/gld4-confirm-fix-build-20261208/firmware'
out = root / 'apps/operator-hub/firmware-packages/gld_atex_model_1_running_dataset_candidate/stage-confirm-fix-20261208'
if out.exists():
    raise RuntimeError('Staging package exists')
timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
source = {
    'gitCommit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
    'gitTreeState': 'build-output', 'gitTreeStateScope': 'firmware/',
    'firmwareTreeSnapshotSha256': provenance._firmware_tree_snapshot_sha256(project),
    'platformioCoreVersion': '6.1.19',
    'platformioIniSha256': provenance._sha256(project / 'platformio.ini'),
    'packagedAtUtc': timestamp,
}
env = 'gld_atex_model_1_running_dataset_candidate'
manifest, binary = packaging.make_package(env, 1, project, source, provenance._version_constants(project), timestamp)
out.mkdir()
(out/'firmware.bin').write_bytes(binary)
(out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8')
(out/'manifest.sha256').write_text(f"{provenance._sha256(out/'manifest.json')}  manifest.json\n", encoding='ascii')
print(f'STAGED {out} SHA {manifest["flashFiles"][0]["sha256"]}')
