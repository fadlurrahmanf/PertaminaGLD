"""Stage the pinned app-only GLD4 cycle image; never touch a release package."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

import gld4_cycle_bench_contract as contract
import operator_package_post as provenance

ROOT = Path(__file__).resolve().parents[2]
FIRMWARE = ROOT / "firmware"
BUILD = FIRMWARE / ".pio/build-24v-cycle-candidate" / contract.ENVIRONMENT / "firmware.bin"
OUTPUT = ROOT / "apps/operator-hub/firmware-packages" / contract.ENVIRONMENT / "latest"


def main():
    image = BUILD.read_bytes()
    digest = hashlib.sha256(image).hexdigest()
    entry = {"path": "firmware.bin", "offset": "0x00010000", "size": len(image), "sha256": digest}
    provisional = {"environment": contract.ENVIRONMENT, "boardProfile": contract.BOARD_PROFILE, "deviceId": "ANY", "baud": 57600}
    contract.validate(provisional, [(entry, image)], "1001", False)
    if OUTPUT.exists():
        raise RuntimeError("candidate package already exists; preserve it and use a new reviewed destination")
    versions = provenance._version_constants(FIRMWARE)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    manifest = {
        "schemaVersion": 2, "packageType": "pertamina-gld-prebuilt-firmware",
        "deviceId": "ANY", "boardProfile": contract.BOARD_PROFILE,
        "environment": contract.ENVIRONMENT, "firmwareVersion": versions["GLD_FIRMWARE_VERSION"],
        "protocolVersion": versions["PROTOCOL_VERSION"], "configSchemaVersion": versions["CONFIG_SCHEMA_VERSION"],
        "chip": "esp32s3", "baud": 57600, "createdAtUtc": timestamp,
        "source": {"gitCommit": commit, "gitTreeState": "build-output", "gitTreeStateScope": "firmware/",
                   "firmwareTreeSnapshotSha256": provenance._firmware_tree_snapshot_sha256(FIRMWARE),
                   "platformioCoreVersion": "6.1.19", "platformioIniSha256": provenance._sha256(FIRMWARE / "platformio.ini"),
                   "buildCommand": f"pio run -e {contract.ENVIRONMENT}", "packagedAtUtc": timestamp},
        "flashSetSha256": provenance._flash_set_sha256([entry]), "flashFiles": [entry],
    }
    OUTPUT.mkdir(parents=True)
    (OUTPUT / "firmware.bin").write_bytes(image)
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    print(f"Staged review-only candidate: {OUTPUT}")


if __name__ == "__main__":
    main()
