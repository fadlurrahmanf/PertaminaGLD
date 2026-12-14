#!/usr/bin/env python3
"""Recover a single GLD4 app image through the bundled ESP32-S3 ROM loader.

The upstream block writer retries FatalError, but a generator that raised is
closed. Recreate it before propagating the original error to that retry loop.
Check the exact flash range after loss of communication before retrying it.
"""
import hashlib
import io
import struct
import sys
import time
import zlib
from pathlib import Path

LIB = Path(__file__).resolve().parent
# The bundled vendor/ wheels are Windows builds. Keep them first on Windows (unchanged
# behaviour) but only as a fallback elsewhere, so host tests/CI use system packages.
if sys.platform == "win32":
    sys.path.insert(0, str(LIB / "esptool" / "vendor"))
else:
    sys.path.append(str(LIB / "esptool" / "vendor"))
sys.path.insert(0, str(LIB / "esptool"))

import esptool
from esptool import loader
from esptool.bin_image import LoadFirmwareImage
from esptool.util import FatalError
from serial import SerialException

FLASH_SIZE = 16 * 1024 * 1024
PARTITION_TABLE = 0x8000
APP_ADDRESS = 0x10000
APP_PARTITION_SIZE = 0x640000
CHUNK_SIZE = 64 * 1024


def install_reader_fix():
    original = loader.ESPLoader.read

    def recoverable_read(self):
        try:
            return original(self)
        except FatalError as error:
            self._slip_reader = loader.slip_reader(self._port, self.trace)
            print(f"Serial response error (esptool may retry): {error}", flush=True)
            raise

    loader.ESPLoader.read = recoverable_read


BOOT_SET_ADDRESSES = (0x0, PARTITION_TABLE, 0xE000, APP_ADDRESS)


def verify_application_partition(esp, table=None):
    if table is None:
        table = esp.read_flash(PARTITION_TABLE, 0x1000)
    app_found = False
    nvs_found = False
    for offset in range(0, len(table) - 31, 32):
        magic, kind, subtype, address, size = struct.unpack_from("<HBBII", table, offset)
        if magic != 0x50AA:
            break
        if (kind, subtype, address, size) == (0, 0x10, APP_ADDRESS, APP_PARTITION_SIZE):
            app_found = True
        if (kind, subtype) == (1, 2):
            if address < APP_ADDRESS + APP_PARTITION_SIZE and APP_ADDRESS < address + size:
                raise FatalError("GLD4 recovery found an NVS partition overlapping app0")
            nvs_found = True
    if not (app_found and nvs_found):
        raise FatalError("GLD4 recovery requires an installed app0 at 0x10000 and a separate NVS partition")


def reconnect_same_chip(esp, expected_mac):
    esp._port.close()
    for attempt in range(2):
        try:
            time.sleep(1)
            esp._port.open()
            esp.connect(attempts=3)
            break
        except (FatalError, SerialException):
            esp._port.close()
            if attempt == 1:
                raise
    if tuple(esp.read_mac()) != expected_mac:
        raise FatalError("GLD4 recovery stopped because the ESP32-S3 on this port changed")
    esp.flash_spi_attach(0)
    esp.flash_set_parameters(FLASH_SIZE)


def write_verified_chunk(esp, address, data, expected_mac):
    expected_hash = hashlib.md5(data).hexdigest()
    for attempt in range(3):
        try:
            if esp.flash_md5sum(address, len(data)).lower() == expected_hash:
                return
            compressed = zlib.compress(data, 9)
            esp.flash_defl_begin(len(data), len(compressed), address)
            for sequence, start in enumerate(range(0, len(compressed), esp.FLASH_WRITE_SIZE)):
                esp.flash_defl_block(compressed[start:start + esp.FLASH_WRITE_SIZE], sequence)
            if esp.flash_md5sum(address, len(data)).lower() != expected_hash:
                raise FatalError("GLD4 chunk flash hash differs")
            return
        except (FatalError, SerialException) as error:
            if attempt == 2:
                raise
            print(f"Checking flash at 0x{address:08x} after serial interruption: {error}", flush=True)
        reconnect_same_chip(esp, expected_mac)


def verify_complete_app(esp, data, expected_mac):
    """Retry interrupted final reads, without rewriting or accepting a mismatch."""
    expected_hash = hashlib.md5(data).hexdigest()
    for attempt in range(3):
        try:
            actual_hash = esp.flash_md5sum(APP_ADDRESS, len(data)).lower()
        except (FatalError, SerialException) as error:
            if attempt == 2:
                raise
            print(f"Retrying complete app verification after serial interruption: {error}", flush=True)
            reconnect_same_chip(esp, expected_mac)
            continue
        if actual_hash != expected_hash:
            raise FatalError("GLD4 complete app flash hash differs")
        return


def write_verified_app(esp, args):
    if (esp.CHIP_NAME != "ESP32-S3" or esp.IS_STUB or esp.secure_download_mode or
            esp.get_secure_boot_enabled() or esp.get_flash_encryption_enabled()):
        raise FatalError("GLD4 recovery requires a plain ESP32-S3 ROM connection")
    if esp.flash_id() >> 16 != 0x18:
        raise FatalError("GLD4 recovery requires a detected 16 MB flash")
    addresses = tuple(address for address, _ in args.addr_filename)
    complete_set = addresses == BOOT_SET_ADDRESSES
    if not complete_set and addresses != (APP_ADDRESS,):
        raise FatalError("GLD4 recovery accepts one app image at 0x10000 or the complete boot set")
    contents = {address: handle.read() for address, handle in args.addr_filename}
    data = contents[APP_ADDRESS]
    if not 0 < len(data) <= APP_PARTITION_SIZE:
        raise FatalError("GLD4 app image does not fit its partition")
    image = LoadFirmwareImage(esp.CHIP_NAME, io.BytesIO(data))
    if image.chip_id != esp.IMAGE_CHIP_ID:
        raise FatalError("GLD4 app image is not for ESP32-S3")
    expected_mac = tuple(esp.read_mac())
    if expected_mac in ((0,) * 6, (255,) * 6):
        raise FatalError("GLD4 recovery could not read the ESP32-S3 identity")
    if complete_set:
        # Blank board: the shipped partition table is validated before any write.
        verify_application_partition(esp, contents[PARTITION_TABLE].ljust(0x1000, b"\xff"))
        # A board that already has a table must keep its NVS location, or its
        # calibration would be orphaned. A blank board reads as 0xFF.
        def nvs_of(table):
            for offset in range(0, len(table) - 31, 32):
                magic, kind, subtype, address, size = struct.unpack_from("<HBBII", table, offset)
                if magic != 0x50AA:
                    break
                if (kind, subtype) == (1, 2):
                    return address, size
            return None
        existing = nvs_of(esp.read_flash(PARTITION_TABLE, 0x1000))
        if existing is not None and existing != nvs_of(contents[PARTITION_TABLE]):
            raise FatalError("GLD4 board already has a different NVS layout; use the app-only upload")
        if LoadFirmwareImage(esp.CHIP_NAME, io.BytesIO(contents[0x0])).chip_id != esp.IMAGE_CHIP_ID:
            raise FatalError("GLD4 bootloader is not for ESP32-S3")
        # Application first, bootloader last: an interrupted write never leaves
        # a bootloader that points at a missing application.
        for address in (APP_ADDRESS, 0xE000, PARTITION_TABLE, 0x0):
            blob = contents[address]
            for start in range(0, len(blob), CHUNK_SIZE):
                write_verified_chunk(esp, address + start, blob[start:start + CHUNK_SIZE], expected_mac)
                done = min(99, 100 * (start + CHUNK_SIZE) // len(blob))
                print(f"Writing at 0x{address + start:08x}... ({done} %)", flush=True)
            if esp.flash_md5sum(address, len(blob)).lower() != hashlib.md5(blob).hexdigest():
                raise FatalError(f"GLD4 flash hash differs at 0x{address:08x}")
            print(f"Wrote and verified {len(blob)} bytes at 0x{address:08x}", flush=True)
        print("Hash of data verified.", flush=True)
        return
    verify_application_partition(esp)

    for start in range(0, len(data), CHUNK_SIZE):
        chunk = data[start:start + CHUNK_SIZE]
        write_verified_chunk(esp, APP_ADDRESS + start, chunk, expected_mac)
        percent = 100 * (start + len(chunk)) // len(data)
        print(f"Writing at 0x{APP_ADDRESS + start:08x}... ({min(percent, 99)} %)", flush=True)

    verify_complete_app(esp, data, expected_mac)
    print(f"Wrote and verified {len(data)} bytes at 0x{APP_ADDRESS:08x}", flush=True)
    print("Hash of data verified.", flush=True)


if __name__ == "__main__":
    install_reader_fix()
    if "write_flash" in sys.argv[1:]:
        start = sys.argv.index("write_flash", 1) + 1
        sys.argv[start:start] = ["--flash_size", "16MB"]
        esptool.write_flash = write_verified_app
    esptool._main()
