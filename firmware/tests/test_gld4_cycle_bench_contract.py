from pathlib import Path
import base64
import hashlib
import importlib.util
import json
import unittest

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "firmware/tools/gld4_cycle_bench_contract.py"
spec = importlib.util.spec_from_file_location("gld4_cycle_bench_contract", PATH)
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)


class BenchContract(unittest.TestCase):
    def setUp(self):
        root = ROOT / "apps/operator-hub/firmware-packages" / contract.ENVIRONMENT / "latest"
        self.manifest = json.loads((root / "manifest.json").read_text(encoding="utf8"))
        self.image = (root / "firmware.bin").read_bytes()
        self.item = self.manifest["flashFiles"][0]

    def test_exact_candidate_and_preserved_nvs(self):
        result = contract.validate(self.manifest, [(self.item, self.image)], "1001", False)
        self.assertEqual(result["sha256"], hashlib.sha256(self.image).hexdigest())
        self.assertEqual(len(self.manifest["flashFiles"]), 1)
        self.assertEqual(self.item["offset"], "0x00010000")

    def test_refuses_modified_image_or_nvs_reset(self):
        for image, reset in ((self.image + b"x", False), (self.image, True)):
            with self.subTest(reset=reset), self.assertRaises(RuntimeError):
                contract.validate(self.manifest, [(self.item, image)], "1001", reset)
        for offset in ("0x00009000", "0x0000E000"):
            with self.subTest(offset=offset), self.assertRaises(RuntimeError):
                contract.validate(self.manifest, [({**self.item, "offset": offset}, self.image)], "1001", False)

    def test_dataset_candidate_and_cross_environment_image_rejected(self):
        root = ROOT / "apps/operator-hub/firmware-packages" / contract.DATASET_ENVIRONMENT / "latest"
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf8"))
        image = (root / "firmware.bin").read_bytes()
        entry = manifest["flashFiles"][0]
        self.assertEqual(contract.validate(manifest, [(entry,image)], "1001", False)["sha256"], contract.DATASET_SHA256)
        with self.assertRaises(RuntimeError):
            contract.validate(manifest, [(entry,self.image)], "1001", False)
        with self.assertRaises(RuntimeError):
            contract.validate(manifest, [(entry,image)], "1001", True)

    def test_three_current_packages_validate_against_actual_bridge(self):
        spec = importlib.util.spec_from_file_location("bench_child", ROOT / "apps/gld-operator/bridge.py")
        child = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(child)
        profiles = {}
        for environment, profile in contract.MODEL_CANDIDATES.items():
            with self.subTest(environment=environment):
                folder = ROOT / "apps/operator-hub/firmware-packages" / environment / "latest"
                manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
                encoded = {item["path"]: base64.b64encode((folder / item["path"]).read_bytes()).decode("ascii")
                           for item in manifest["flashFiles"]}
                self.assertEqual([item["path"] for item in manifest["flashFiles"]],
                                 ["bootloader.bin", "partitions.bin", "boot_app0.bin", "firmware.bin"])
                _, files = child.validate_firmware_package(manifest, encoded, environment, "1001")
                evidence = child.validate_gld4_bench_image(manifest, files, "1001", False)
                self.assertEqual(evidence["profileId"], profile)
                self.assertEqual(manifest["firmwareVersion"], contract.MODEL_CANDIDATE_VERSION)
                self.assertEqual(manifest["flashFiles"][-1]["offset"], "0x00010000")
                self.assertIn(environment, child.GLD4_MODEL_BENCH_ENVIRONMENTS)
                profiles[environment] = (manifest, files)
                with self.assertRaisesRegex(RuntimeError, "preserve NVS"):
                    child.validate_gld4_bench_image(manifest, files, "1001", True)
        self.assertEqual(len({item[0]["flashFiles"][-1]["sha256"] for item in profiles.values()}), 3)
        for environment, (manifest, _) in profiles.items():
            for other, (_, other_files) in profiles.items():
                if other != environment:
                    with self.subTest(environment=environment, other=other), self.assertRaisesRegex(RuntimeError, "image hash"):
                        child.validate_gld4_bench_image(manifest, other_files, "1001", False)

    def test_complete_boot_set_is_accepted_but_partial_or_reordered_sets_are_not(self):
        folder = ROOT / "apps/operator-hub/firmware-packages/gld_atex_model_2_running_dataset_candidate" / "latest"
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        files = [(item, (folder / item["path"]).read_bytes()) for item in manifest["flashFiles"]]
        self.assertEqual(contract.validate(manifest, files, "1001", False)["sha256"], files[-1][0]["sha256"])
        for broken in (files[1:], files[::-1], files[:2] + files[-1:]):
            with self.assertRaises(RuntimeError):
                contract.validate(manifest, broken, "1001", False)

    def test_model_1_current_and_preserved_backup_are_explicitly_pinned(self):
        root = ROOT / "apps/operator-hub/firmware-packages/gld_atex_model_1_running_dataset_candidate"
        expected = {
            "latest": "0d68eb8bb2178362a608a9c970544eded2def76dbd7e78ffc385328b6722d922",
            "before-all-on-20261208": "cd4e6d6e2507c7b8a02dbc9c36cae6920dea50a3688199170114ec6f7723401c",
            "before-stability-gate-20261208": "7a7e74ebb733ba7b0a5b61149a26de7e0cbc39cd97ae3e8052c62a68db0abee2",
            "before-confirm-fix-20261208": "ccdf73843b3f84757505eeb8d3c97175fe370d78a94bfd428cf269a0948281bc",
            "before-fixed64-readback-20261208": "aea46290b7bd28ce83174cac3ca882492eda550d0b2aba606856bdf057e6b907",
            "before-settle-10ms-20261208": "2e548e0179160c03dede1557b1d025856f22a0866008a2b6936b151b0642f34b",
            "before-noise-retry-20261208": "c559159d73e524920d0d3b9f1bca82df1ee8ccfbbbd44934497f4d7fda9290f0",
            "before-noise-filter-20261208": "d41df0c02c37e547319cb7838e98b8dc2c36370a3fc45a76970add699f4eb5da",
            "before-min51-20261208": "195612066c44501beb8793b5c80d2c96175f09f7b88776ca1d2dd3dd3e8a775e",
            "before-gld1-nulling-20261208": "cfa27f1eb4032a8b21bf115db4e25e1e0a8d102600a44b7344ccca67731cd46a",
        }
        for directory, digest in expected.items():
            with self.subTest(directory=directory):
                folder = root / directory
                manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
                image = (folder / "firmware.bin").read_bytes()
                entry = manifest["flashFiles"][0]
                self.assertEqual(hashlib.sha256(image).hexdigest(), digest)
                self.assertEqual(entry["sha256"], digest)
                self.assertEqual(contract.validate(manifest, [(entry, image)], "", False)["sha256"], digest)
                with self.assertRaisesRegex(RuntimeError, "image hash"):
                    contract.validate(manifest, [(entry, image + b"unexpected")], "", False)


if __name__ == "__main__":
    unittest.main()
