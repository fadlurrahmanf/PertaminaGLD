"""The first-update bench path must preserve the general ATEX release gate."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("gld4_cycle_hub_test", ROOT / "apps/operator-hub/bridge.py")
hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hub)


class GLD4CycleBench(TestCase):
    def setUp(self):
        self.handler = object.__new__(hub.Handler)
        self.handler.server = SimpleNamespace(server_address=("127.0.0.1", 5173))
        self.payload = dict(device="gld", model="gld4_cycle_bench", port="COM7", resetNvs=False, benchConfirmed=True)
        self.state = dict(connected=True, port="COM7", telemetryStream="same-board", info={
            "deviceId": "1001", "boardProfile": "GLD3 WROOM-1U-N16R8",
            "power": {"mode": "24v", "externalPower": True}, "model": {"activeNullingProfileId": 1},
        })
        self.package = {
            "manifest": {"environment": hub.GLD4_CYCLE_BENCH_ENV, "firmwareVersion": "0.8.30",
                         "flashFiles": [{"path": "firmware.bin", "offset": "0x00010000", "sha256": "a" * 64}]},
            "packageFiles": {},
            "gld4BenchEvidence": {"profileId": "cnn-dualbranch-board-1-2class-v2", "sha256": "a" * 64},
        }
        self.verified = {"connected": True, "port": "COM7", "info": {
            "deviceId": "1001", "boardProfile": "GLD ATEX MotherBoardGLDVer2",
            "modelProfileId": "cnn-dualbranch-board-1-2class-v2", "firmwareVersion": "0.8.30"}}
        self.preflash_identity = {
            "ok": True, "telemetryStream": "same-board",
            "identity": {**self.verified["info"], "nonce": "a" * 32},
        }

    def execute(self, payload=None, state=None, verified=None):
        calls = []
        def request(_host, _device, method, path, data=None, **kwargs):
            if method == "GET": return self.package
            calls.append((path, data))
            if path == "/api/serial/atex-identity": return self.preflash_identity
            return {"ok": True}
        with (mock.patch.object(hub, "package_manifest_summary", return_value={"available": True}),
              mock.patch.object(hub, "simple_device_state", return_value=state or self.state),
              mock.patch.object(hub, "child_request", side_effect=request),
              mock.patch.object(hub, "wait_for_atex_readback", return_value=verified or self.verified),
              mock.patch.object(hub, "add_activity"), mock.patch.object(hub, "json_response")):
            self.handler._simple_firmware_upload(payload or self.payload)
        return calls

    def test_explicit_candidate_preserves_nvs_and_uses_nonce_readback(self):
        calls = self.execute()
        self.assertEqual(len(calls), 1)
        self.assertFalse(calls[0][1]["resetNvs"])
        self.assertTrue(calls[0][1]["benchConfirmed"])

    def test_confirmation_nvs_and_power_gates(self):
        for changes in ({"benchConfirmed": False}, {"resetNvs": True}, {"initialFirmware": True}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.execute({**self.payload, **changes})
        bad = {**self.state, "info": {**self.state["info"], "power": {"mode": "battery", "externalPower": False}}}
        with self.assertRaises(RuntimeError): self.execute(state=bad)
        # A never-nulled board may be re-uploaded: NVS is preserved, nothing to lose.
        fresh = {**self.state, "info": {**self.state["info"], "model": {"activeNullingProfileId": 0}}}
        self.execute(state=fresh)

    def test_unidentified_board_uploads_as_blank_without_waiting_for_identity(self):
        env = "gld_atex_model_1_running_dataset_candidate"
        self.package["manifest"] = {**self.package["manifest"], "environment": env}
        payload = {**self.payload, "model": "gld4_model_1_bench"}
        blank = {**self.state, "info": None}
        with mock.patch.object(hub, "validate_selected_package", return_value=self.package["manifest"]), \
             mock.patch.object(hub, "validated_gld4_bench_profile", return_value=self.verified["info"]["modelProfileId"]):
            calls = self.execute(payload, state=blank)
        upload = [data for path, data in calls if path == "/api/firmware/upload"][0]
        self.assertTrue(upload["freshBoard"])
        self.assertFalse(upload["resetNvs"])

    def test_wrong_post_flash_board_or_model_is_not_success(self):
        for changes in ({"boardProfile": "GLD2"}, {"modelProfileId": "wrong"}):
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                self.execute(verified={**self.verified, "info": {**self.verified["info"], **changes}})

    def test_general_atex_release_stays_closed(self):
        with self.assertRaises(RuntimeError): hub.require_atex_release("gld_atex")
        with self.assertRaises(RuntimeError): hub.require_atex_release("gld_atex_model_1_dataset_workflow_wifi")

    def test_dataset_candidate_is_explicit_and_preserves_nvs(self):
        self.package["manifest"]["environment"] = hub.GLD4_DATASET_BENCH_ENV
        calls = self.execute(payload={**self.payload, "model": "gld4_dataset_bench"})
        self.assertEqual(calls[0][1]["env"], hub.GLD4_DATASET_BENCH_ENV)
        self.assertTrue(calls[0][1]["benchConfirmed"])
        self.assertFalse(calls[0][1]["resetNvs"])

    def test_unidentified_candidate_on_any_com_preserves_nvs(self):
        recovery = {**self.payload, "port": "COM8", "gld4Recovery": True}
        state = {"connected": True, "port": "COM8", "info": None}
        calls = self.execute(payload=recovery, state=state)
        self.assertEqual(calls[0][1]["targetDeviceId"], "")
        self.assertFalse(calls[0][1]["resetNvs"])
        for change in ({"port": "COM9"}, {"resetNvs": True}, {"benchConfirmed": False}):
            with self.subTest(change=change), self.assertRaises((ValueError, RuntimeError)):
                self.execute(payload={**recovery, **change}, state=state)

    def test_current_models_are_the_only_gld4_choices(self):
        with mock.patch.object(hub, "package_manifest_summary", return_value={"available": True}):
            entries = hub.firmware_package_options()["gld"]["models"]
        gld4 = [entry for entry in entries if entry["environment"].startswith("gld_atex")]
        self.assertEqual([entry["label"] for entry in gld4], ["GLD4 Model 1", "GLD4 Model 2", "GLD4 Model 3"])
        self.assertEqual([entry["environment"] for entry in gld4], list(hub.GLD4_MODEL_BENCH_ENVIRONMENTS))

    def test_selected_model_and_stream_match_nonce_readback(self):
        self.package["manifest"].update(environment="gld_atex_model_3_running_dataset_candidate", firmwareVersion="0.8.30-gld4.1")
        self.package["gld4BenchEvidence"]["profileId"] = "cnn-dualbranch-board-3-2class-v1"
        self.verified["info"]["firmwareVersion"] = "0.8.30-gld4.1"
        payload = {**self.payload, "model": "gld4_model_3_bench"}
        with self.assertRaisesRegex(RuntimeError, "board/model readback"):
            self.execute(payload=payload)
        self.verified["info"]["modelProfileId"] = self.package["gld4BenchEvidence"]["profileId"]
        calls = self.execute(payload=payload)
        self.assertEqual(calls[0][1]["env"], self.package["manifest"]["environment"])
        self.assertEqual(calls[0][1]["expectedTelemetryStream"], "same-board")
        self.assertFalse(calls[0][1]["resetNvs"])
        with self.assertRaisesRegex(RuntimeError, "serial stream"):
            self.execute(payload=payload, state={**self.state, "telemetryStream": None})
        self.package["gld4BenchEvidence"]["sha256"] = "b" * 64
        with self.assertRaisesRegex(RuntimeError, "evidence mismatch"):
            self.execute(payload=payload)

    def test_change_models_on_existing_gld4_checks_current_device_before_flash(self):
        environment = "gld_atex_model_2_running_dataset_candidate"
        profile = "cnn-dualbranch-board-2-2class-v2"
        self.package["manifest"].update(environment=environment, firmwareVersion="0.8.30-gld4.1")
        self.package["gld4BenchEvidence"]["profileId"] = profile
        self.verified["info"].update(modelProfileId=profile, firmwareVersion="0.8.30-gld4.1")
        self.state["info"]["boardProfile"] = "GLD ATEX MotherBoardGLDVer2"
        payload = {**self.payload, "model": "gld4_model_2_bench"}
        calls = self.execute(payload=payload)
        self.assertEqual([path for path, _ in calls], ["/api/serial/atex-identity", "/api/firmware/upload"])
        self.assertEqual(calls[0][1]["targetDeviceId"], calls[1][1]["targetDeviceId"])
        self.preflash_identity["telemetryStream"] = "device-changed"
        with self.assertRaisesRegex(RuntimeError, "serial stream changed"):
            self.execute(payload=payload)


if __name__ == "__main__": main()
