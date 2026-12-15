import unittest
from unittest import mock

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bridge  # noqa: E402


class UploadStalePollTest(unittest.TestCase):
    def test_stale_poll_reconnects_once_then_verifies(self):
        fake = mock.Mock()
        fake.challenge_atex_identity.side_effect = [
            RuntimeError("ATEX upload held: serial command response is unresolved"), None]
        with mock.patch.object(bridge.time, "sleep"):
            bridge.verify_atex_upload_identity(fake, "COM3", "1002")
        fake.connect.assert_called_once_with("COM3")
        self.assertEqual(fake.challenge_atex_identity.call_count, 2)

    def test_other_failures_are_not_retried(self):
        fake = mock.Mock()
        fake.challenge_atex_identity.side_effect = RuntimeError(
            "ATEX upload held: board profile or device identity mismatch")
        with self.assertRaisesRegex(RuntimeError, "mismatch"):
            bridge.verify_atex_upload_identity(fake, "COM3", "1002")
        fake.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
