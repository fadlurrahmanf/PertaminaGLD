"""Make the GLD4 Model packages complete: add bootloader, partitions and boot_app0.

Operator Hub must be able to program a blank GLD4 board, so each package needs
the full flash set (0x0 bootloader, 0x8000 partitions, 0xE000 boot_app0 and
the 0x10000 application).  The three boot files are taken from the verified
gld_atex package (same board profile, byte-identical in every s3 package) and
re-verified against its manifest hashes.  The application image is untouched.
"""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import operator_package_post as provenance

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "apps" / "operator-hub" / "firmware-packages"
BOOT_FILES = (("bootloader.bin", "0x00000000"), ("partitions.bin", "0x00008000"), ("boot_app0.bin", "0x0000E000"))
TARGETS = [f"gld_atex_model_{n}_running_dataset_candidate" for n in (1, 2, 3)]


def load_boot_files(packages=PACKAGES):
    source = packages / "gld_atex" / "latest"
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8-sig"))
    entries = {item["path"]: item for item in manifest["flashFiles"]}
    result = []
    for name, offset in BOOT_FILES:
        data = (source / name).read_bytes()
        item = entries[name]
        if item["offset"] != offset or item["sha256"] != hashlib.sha256(data).hexdigest() or item["size"] != len(data):
            raise RuntimeError(f"{name} in gld_atex package does not match its manifest")
        result.append(({"path": name, "offset": offset, "size": len(data), "sha256": item["sha256"]}, data))
    return result


def upgrade(environment, boot_files, packages=PACKAGES):
    latest = packages / environment / "latest"
    manifest_path = latest / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    app = [f for f in manifest["flashFiles"] if f["path"] == "firmware.bin"]
    if len(app) != 1 or hashlib.sha256((latest / "firmware.bin").read_bytes()).hexdigest() != app[0]["sha256"]:
        raise RuntimeError(f"{environment}: application image does not match manifest")
    if len(manifest["flashFiles"]) == 4:
        return False
    for item, data in boot_files:
        (latest / item["path"]).write_bytes(data)
    manifest["flashFiles"] = [item for item, _ in boot_files] + app
    manifest["flashSetSha256"] = provenance._flash_set_sha256(manifest["flashFiles"])
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (latest / "manifest.sha256").write_text(f"{provenance._sha256(manifest_path)}  manifest.json\n", encoding="ascii")
    return True


if __name__ == "__main__":
    boot = load_boot_files()
    for env in TARGETS:
        print(env, "upgraded" if upgrade(env, boot) else "already complete")
