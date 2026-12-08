"""Stage the pinned Model 1 Dataset app for explicitly confirmed bench upload."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gld4_cycle_bench_contract as contract
import operator_package_post as provenance

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / 'firmware/.pio/atex-model1-private-stage3/firmware'
BUILD = STAGE / '.pio/build-atex-private-candidates' / contract.DATASET_ENVIRONMENT
OUTPUT = ROOT / 'apps/operator-hub/firmware-packages' / contract.DATASET_ENVIRONMENT / 'latest'

def main():
    if OUTPUT.exists():
        raise RuntimeError('Preserve existing candidate package; output already exists')
    image = (BUILD / 'firmware.bin').read_bytes()
    entry = dict(path='firmware.bin', offset='0x00010000', size=len(image), sha256=provenance._sha256(BUILD / 'firmware.bin'))
    versions = provenance._version_constants(STAGE)
    now = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    manifest = dict(schemaVersion=2, packageType='pertamina-gld-prebuilt-firmware', deviceId='ANY',
        boardProfile=contract.BOARD_PROFILE, environment=contract.DATASET_ENVIRONMENT,
        firmwareVersion=versions['GLD_FIRMWARE_VERSION'], protocolVersion=versions['PROTOCOL_VERSION'],
        configSchemaVersion=versions['CONFIG_SCHEMA_VERSION'], chip='esp32s3', baud=57600, createdAtUtc=now,
        source=dict(gitCommit=subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip(),
            gitTreeState='build-output', gitTreeStateScope='firmware/',
            firmwareTreeSnapshotSha256=provenance._firmware_tree_snapshot_sha256(STAGE),
            platformioCoreVersion='6.1.19', platformioIniSha256=provenance._sha256(STAGE/'platformio.ini'),
            buildCommand=f'pio run -e {contract.DATASET_ENVIRONMENT}', packagedAtUtc=now),
        flashSetSha256=provenance._flash_set_sha256([entry]), flashFiles=[entry])
    contract.validate(manifest, [(entry,image)], '1001', False)
    OUTPUT.mkdir(parents=True)
    (OUTPUT/'firmware.bin').write_bytes(image)
    (OUTPUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8')
    print('Pinned Dataset bench package staged; app only, NVS reset prohibited')

if __name__ == '__main__': main()
