"""Exercise esptool's actual block retry after a SLIP generator failure."""
import importlib.util
import hashlib
import io
import struct
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, main, mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gld4_esptool_recovery", ROOT / "apps/lib/run_esptool_gld4_recovery.py")
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class ReaderRetry(TestCase):
    def test_failed_generator_is_replaced_before_esptool_block_retry(self):
        loader = recovery.loader
        original = loader.ESPLoader.read
        device = object.__new__(loader.ESPLoader)
        device._port = object()
        device.trace = lambda *args: None

        def failed_reader():
            raise recovery.FatalError("test serial interruption")
            yield None

        device._slip_reader = failed_reader()
        commands = []
        device.check_command = lambda *a, **kw: (commands.append(a[0]), device.read())[1]
        try:
            recovery.install_reader_fix()
            with mock.patch.object(loader, "slip_reader", return_value=iter([b"ack"])):
                with redirect_stdout(io.StringIO()) as output:
                    device.flash_block(b"sample", 0)
            self.assertEqual(len(commands), 2)
            self.assertIn("test serial interruption", output.getvalue())
        finally:
            loader.ESPLoader.read = original

    def test_permanent_error_is_not_reported_as_success(self):
        loader = recovery.loader
        original = loader.ESPLoader.read
        device = object.__new__(loader.ESPLoader)
        device._port = object()
        device.trace = lambda *args: None

        def failed_reader():
            raise recovery.FatalError("persistent serial interruption")
            yield None

        device._slip_reader = failed_reader()
        device.check_command = lambda *a, **kw: device.read()
        try:
            recovery.install_reader_fix()
            with mock.patch.object(loader, "slip_reader", side_effect=lambda *a: failed_reader()):
                with redirect_stdout(io.StringIO()), self.assertRaises(recovery.FatalError):
                    device.flash_block(b"sample", 0)
        finally:
            loader.ESPLoader.read = original


class VerifiedAppRecovery(TestCase):
    def test_final_hash_reconnects_and_reads_again_after_interruption(self):
        data = b"complete verified firmware"
        esp = mock.Mock()
        esp.flash_md5sum.side_effect = [recovery.FatalError("invalid packet"), hashlib.md5(data).hexdigest()]
        mac = (1,) * 6
        with mock.patch.object(recovery, "reconnect_same_chip") as reconnect, redirect_stdout(io.StringIO()):
            recovery.verify_complete_app(esp, data, mac)
        reconnect.assert_called_once_with(esp, mac)
        self.assertEqual(esp.flash_md5sum.call_count, 2)
        esp.flash_defl_begin.assert_not_called()

    def test_final_hash_permanent_serial_failure_stops_after_three_reads(self):
        esp = mock.Mock()
        esp.flash_md5sum.side_effect = recovery.SerialException("port failed")
        with mock.patch.object(recovery, "reconnect_same_chip") as reconnect, redirect_stdout(io.StringIO()):
            with self.assertRaises(recovery.SerialException):
                recovery.verify_complete_app(esp, b"firmware", (1,) * 6)
        self.assertEqual(esp.flash_md5sum.call_count, 3)
        self.assertEqual(reconnect.call_count, 2)
        esp.flash_defl_begin.assert_not_called()

    def test_final_hash_mismatch_is_never_reported_as_success(self):
        esp = mock.Mock()
        esp.flash_md5sum.return_value = "0" * 32
        with mock.patch.object(recovery, "reconnect_same_chip") as reconnect:
            with self.assertRaisesRegex(recovery.FatalError, "hash differs"):
                recovery.verify_complete_app(esp, b"firmware", (1,) * 6)
        reconnect.assert_not_called()
        esp.flash_defl_begin.assert_not_called()

    def test_final_hash_changed_chip_stops_before_second_read(self):
        esp = mock.Mock()
        esp.flash_md5sum.side_effect = recovery.FatalError("interrupted")
        esp.read_mac.return_value = (2,) * 6
        with mock.patch.object(recovery.time, "sleep"), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(recovery.FatalError, "port changed"):
                recovery.verify_complete_app(esp, b"firmware", (1,) * 6)
        esp.flash_md5sum.assert_called_once()
        esp.flash_spi_attach.assert_not_called()
        esp.flash_defl_begin.assert_not_called()

    def test_identical_chunk_is_skipped(self):
        esp = mock.Mock()
        data = b"verified firmware"
        esp.flash_md5sum.return_value = hashlib.md5(data).hexdigest()
        recovery.write_verified_chunk(esp, recovery.APP_ADDRESS, data, (1,) * 6)
        esp.flash_defl_begin.assert_not_called()

    def test_lost_ack_is_reconciled_before_rewriting(self):
        esp = mock.Mock(FLASH_WRITE_SIZE=1024)
        data = b"chunk persisted before ACK was lost"
        mac = (1,) * 6
        esp.flash_md5sum.side_effect = ["0" * 32, hashlib.md5(data).hexdigest()]
        esp.flash_defl_block.side_effect = recovery.FatalError("lost ACK")
        with mock.patch.object(recovery, "reconnect_same_chip") as reconnect, redirect_stdout(io.StringIO()):
            recovery.write_verified_chunk(esp, recovery.APP_ADDRESS, data, mac)
        reconnect.assert_called_once_with(esp, mac)
        esp.flash_defl_begin.assert_called_once()

    def test_changed_rom_identity_stops_before_accessing_flash(self):
        esp = mock.Mock()
        esp.read_mac.return_value = (2,) * 6
        with mock.patch.object(recovery.time, "sleep"), self.assertRaisesRegex(recovery.FatalError, "port changed"):
            recovery.reconnect_same_chip(esp, (1,) * 6)
        esp.flash_spi_attach.assert_not_called()

    def test_overlapping_nvs_stops_before_accessing_app(self):
        esp = mock.Mock()
        table = bytearray(0x1000)
        struct.pack_into("<HBBII", table, 0, 0x50AA, 0, 0x10, recovery.APP_ADDRESS, recovery.APP_PARTITION_SIZE)
        struct.pack_into("<HBBII", table, 32, 0x50AA, 1, 2, recovery.APP_ADDRESS, 0x5000)
        esp.read_flash.return_value = table
        with self.assertRaisesRegex(recovery.FatalError, "NVS partition overlapping"):
            recovery.verify_application_partition(esp)
        esp.flash_defl_begin.assert_not_called()


if __name__ == "__main__":
    main()
