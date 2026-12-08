"""Stage the three pinned GLD4 Model app images for Operator Hub bench upload."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gld4_cycle_bench_contract as contract
import operator_package_post as provenance
from validate_atex_package import _load_model_contract


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "apps" / "operator-hub" / "firmware-packages"


def make_package(environment, model, project, source, versions, timestamp):
    binary_path = project / ".pio" / "build-atex-private-candidates" / environment / "firmware.bin"
    binary = binary_path.read_bytes()
    entry = {
        "path": "firmware.bin",
        "offset": "0x00010000",
        "size": len(binary),
        "sha256": hashlib.sha256(binary).hexdigest(),
    }
    manifest = {
        "schemaVersion": 2,
        "packageType": "pertamina-gld-prebuilt-firmware",
        "deviceId": "ANY",
        "boardProfile": contract.BOARD_PROFILE,
        "environment": environment,
        "firmwareVersion": contract.MODEL_CANDIDATE_VERSION,
        "protocolVersion": versions["PROTOCOL_VERSION"],
        "configSchemaVersion": versions["CONFIG_SCHEMA_VERSION"],
        "chip": "esp32s3",
        "baud": 57600,
        "createdAtUtc": timestamp,
        "source": {**source, "buildCommand": f"pio run -e {environment}"},
        "flashSetSha256": provenance._flash_set_sha256([entry]),
        "flashFiles": [entry],
    }
    contract.validate(manifest, [(entry, binary)], "1001", False)
    model_data, _, profile = _load_model_contract(model, project / "gld" / "models")
    if profile != contract.MODEL_CANDIDATES[environment] or model_data not in binary:
        raise RuntimeError(f"Expected Model {model} tensor data differs from the candidate image")
    return manifest, binary


def existing_package_matches(output, manifest, binary):
    manifest_path = output / "manifest.json"
    existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = existing["flashFiles"][0]
    contract.validate(existing, [(entry, binary)], "1001", False)
    manifest_checksum = (output / "manifest.sha256").read_text(encoding="ascii").strip()
    return (
        existing["environment"] == manifest["environment"]
        and existing["flashFiles"] == manifest["flashFiles"]
        and existing["flashSetSha256"] == manifest["flashSetSha256"]
        and manifest_checksum == f"{provenance._sha256(manifest_path)}  manifest.json"
        and (output / "firmware.bin").read_bytes() == binary
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, required=True, help="Private PlatformIO build project")
    parser.add_argument("--output-root", type=Path, default=OUTPUT, help="Directory to stage validated packages")
    parser.add_argument("--platformio-version", default="6.1.19")
    args = parser.parse_args()
    project = args.project_dir.resolve()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    source = {
        "gitCommit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "gitTreeState": "build-output",
        "gitTreeStateScope": "firmware/",
        "firmwareTreeSnapshotSha256": provenance._firmware_tree_snapshot_sha256(project),
        "platformioCoreVersion": args.platformio_version,
        "platformioIniSha256": provenance._sha256(project / "platformio.ini"),
        "packagedAtUtc": timestamp,
    }
    versions = provenance._version_constants(project)
    packages = {}
    for model in (1, 2, 3):
        environment = f"gld_atex_model_{model}_running_dataset_candidate"
        output = args.output_root.resolve() / environment / "latest"
        manifest, binary = make_package(environment, model, project, source, versions, timestamp)
        if output.exists():
            if not existing_package_matches(output, manifest, binary):
                raise RuntimeError(f"Existing candidate package differs: {environment}")
            print(f"Verified existing {environment} app-only package")
        else:
            packages[output] = (manifest, binary)

    # All three builds must validate before any package is offered in the Hub.
    for output, (manifest, binary) in packages.items():
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="stage-", dir=output.parent) as temp:
            stage = Path(temp) / "latest"
            stage.mkdir()
            (stage / "firmware.bin").write_bytes(binary)
            manifest_path = stage / "manifest.json"
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            (stage / "manifest.sha256").write_text(
                f"{provenance._sha256(manifest_path)}  manifest.json\n", encoding="ascii"
            )
            stage.rename(output)
        print(f"Staged {manifest['environment']} app-only package")


if __name__ == "__main__":
    main()
