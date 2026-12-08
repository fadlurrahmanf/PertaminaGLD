"""Package exactly the separately compiled study application; never overwrite releases."""
from __future__ import annotations
import datetime as dt
import hashlib
import json
from pathlib import Path

import operator_package_post as package
from gld4_cycle_bench_contract import THERMAL_STUDY_SHA256, validate

project = Path(__file__).resolve().parents[1]
repo = project.parent
source = project / '.pio/build-atex-private-candidates/gld4_dual_thermal_study/firmware.bin'
target = repo / 'apps/operator-hub/firmware-packages/gld4_dual_thermal_study/latest'
binary = source.read_bytes()
digest = hashlib.sha256(binary).hexdigest()
if digest != THERMAL_STUDY_SHA256:
    raise RuntimeError('built firmware does not match the reviewed, pinned study image')
if target.exists():
    raise RuntimeError('study package already exists; preserve and inspect before replacement')
timestamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
files = [{'path': 'firmware.bin', 'offset': '0x00010000', 'size': len(binary), 'sha256': digest}]
manifest = {
    'schemaVersion': 2, 'packageType': 'pertamina-gld-prebuilt-firmware',
    'deviceId': 'ANY', 'boardProfile': 'GLD ATEX MotherBoardGLDVer2 / GPIO7 fan',
    'environment': 'gld4_dual_thermal_study', 'firmwareVersion': '0.8.30-gld4.4',
    'protocolVersion': '0.2.0', 'configSchemaVersion': '0.1.0', 'chip': 'esp32s3',
    'baud': 57600, 'createdAtUtc': timestamp,
    'source': {'gitCommit': package._git_commit(repo), 'gitTreeState': package._git_tree_state(repo, project),
               'gitTreeStateScope': 'firmware/', 'firmwareTreeSnapshotSha256': package._firmware_tree_snapshot_sha256(project),
               'platformioCoreVersion': 'PlatformIO post-build hook',
               'platformioIniSha256': package._sha256(project / 'platformio.ini'),
               'buildCommand': 'pio run -e gld4_dual_thermal_study', 'packagedAtUtc': timestamp},
    'flashSetSha256': package._flash_set_sha256(files), 'flashFiles': files,
}
validate(manifest, [(files[0], binary)], '1001', False)
target.mkdir(parents=True)
(target / 'firmware.bin').write_bytes(binary)
data = (json.dumps(manifest, indent=2) + '\n').encode()
(target / 'manifest.json').write_bytes(data)
(target / 'manifest.sha256').write_text(hashlib.sha256(data).hexdigest() + '  manifest.json\n', encoding='ascii')
print('Study package created; app-only, pinned digest, NVS not included.')
