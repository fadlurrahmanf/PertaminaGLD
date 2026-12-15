import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bridge  # noqa: E402

NONCE = "a" * 32


class IdentityStalePollTest(unittest.TestCase):
    def test_unresolved_reconnects_once_and_adopts_new_stream(self):
        calls = []

        def child(host, device, method, path, payload=None, timeout=0):
            calls.append(path)
            if path == "/api/serial/atex-identity" and calls.count(path) == 1:
                raise RuntimeError("ATEX upload held: serial command response is unresolved")
            if path.startswith("/api/serial/status"):
                return {"connected": True, "telemetryStream": "new"}
            if path == "/api/serial/atex-identity":
                return {"ok": True, "telemetryStream": "new",
                        "identity": {"deviceId": "1002", "nonce": NONCE}}
            return {"ok": True}

        state = {"port": "COM3", "telemetryStream": "old"}
        with mock.patch.object(bridge, "child_request", child), mock.patch.object(bridge.time, "sleep"):
            identity = bridge.read_atex_identity("h", state, "COM3", "1002")
        self.assertEqual(identity["deviceId"], "1002")
        self.assertEqual(state["telemetryStream"], "new")
        self.assertEqual(calls.count("/api/serial/connect"), 1)
        self.assertLess(calls.index("/api/serial/connect"), calls.index("/api/serial/write"))

    def test_other_errors_are_not_retried(self):
        child = mock.Mock(side_effect=RuntimeError("board profile or device identity mismatch"))
        with mock.patch.object(bridge, "child_request", child):
            with self.assertRaisesRegex(RuntimeError, "mismatch"):
                bridge.read_atex_identity("h", {"port": "COM3", "telemetryStream": "s"}, "COM3", "1002")
        self.assertEqual(child.call_count, 1)


if __name__ == "__main__":
    unittest.main()
