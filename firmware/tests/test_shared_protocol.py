from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import copy
import json
import pathlib
import re


APPFRAME_MAGIC = 0xAA
APPFRAME_OVERHEAD = 10
STAR_MAX_PAYLOAD = 64
MESH_MAX_PAYLOAD = 80

MSG_SENSOR_DATA = 0x10
MSG_SERVER_PULL_REQUEST = 0x30
MSG_CLUSTER_DATA_RESPONSE = 0x31
MSG_CH_HELLO = 0x33
MSG_CH_CONFIG_RESPONSE = 0x35
MSG_CH_HELLO_ACK = 0x36
FLAG_ALARM_ACK = 0x40
FLAG_GLD_EXT_POWER = 0x80

CH_CONFIG_FLAG_ROUTE_TO_ROOT = 0x01
CH_CONFIG_CAP_HELLO_ACK_V1 = 0x02
CH_CONFIG_CAP_ALARM_ACK_NODE_ID_V1 = 0x04
CH_HELLO_FLAG_ACK_REQUEST_V1 = 0x01
CH_HELLO_FLAG_PARENT_LINK_V1 = 0x02

TYPE_GLD_NORMAL_BATTERY = 0x10
TYPE_GLD_NORMAL_EXTERNAL = 0x90
TYPE_GLD_ALARM_BATTERY = 0x50
TYPE_GLD_ALARM_EXTERNAL = 0xD0

GLD_GAS_CLEAR = 0
GLD_GAS_LPG = 1
GLD_GAS_METHANE = 2
GLD_GAS_PROPANE = 3
GLD_GAS_BUTANE = 4
GLD_LEL_THRESHOLD_PERCENT = 30
GLD_PLAINTEXT_PAYLOAD_SIZE = 4
GLD_ENCRYPTED_PAYLOAD_SIZE = 29
GLD_RECORD_HEADER_SIZE = 5
CLUSTER_DATA_RESPONSE_HEADER_SIZE = 6

NC_FLAG_ALARM = 0x01
NC_FLAG_EXT_POWER = 0x10

DATA_OK = 0x00
DATA_EMPTY = 0x01
DATA_NOT_AVAIL = 0x02
DATA_STALE = 0x03


class AlarmQueue:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self.items = []

    def enqueue_if_absent(self, entry):
        if not entry.alarm:
            return "NotAlarm"
        for item in self.items:
            if item["node_id"] == entry.node_id and item["seq"] == entry.current_seq:
                same = (
                    item["flags"] == entry.flags
                    and item["payload"] == entry.payload
                )
                return "AlreadyQueued" if same else "Conflict"
        if len(self.items) >= self.capacity:
            return "Full"
        self.items.append(
            {
                "node_id": entry.node_id,
                "seq": entry.current_seq,
                "flags": entry.flags,
                "payload": entry.payload,
            }
        )
        return "Queued"

    def remove(self, node_id: int, seq: int):
        self.items = [item for item in self.items if not (item["node_id"] == node_id and item["seq"] == seq)]


class TxQueue:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self.items = []

    def enqueue(self, kind: str, frame: bytes, node_id: int = 0, gld_seq: int = 0, selected=None):
        if len(self.items) >= self.capacity:
            return "Full"
        self.items.append(
            {
                "kind": kind,
                "frame": frame,
                "node_id": node_id,
                "gld_seq": gld_seq,
                "selected": selected or [],
            }
        )
        return "Ok"

    def pop_success(self, entries, alarm_queue):
        item = self.items.pop(0)
        if item["kind"] == "ClusterDataResponse":
            for selected in item["selected"]:
                if isinstance(selected, tuple):
                    index, expected_seq = selected
                    if entries[index].current_seq != expected_seq:
                        continue
                else:
                    index = selected
                entries[index].sent_seq = entries[index].current_seq
        else:
            for entry in entries:
                if entry.used and entry.node_id == item["node_id"] and entry.current_seq == item["gld_seq"]:
                    entry.sent_seq = entry.current_seq
        return item


def crc16_ccitt_false(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def encode_plain(gas_class: int, confidence: int, battery_mv: int) -> bytes:
    assert 0 <= gas_class <= 7
    assert 0 <= confidence <= 100
    return bytes([gas_class, confidence]) + battery_mv.to_bytes(2, "big")


def build_aad(node_id: int, seq: int, flags: int, key_id: int) -> bytes:
    return node_id.to_bytes(2, "big") + bytes([seq, flags, key_id])


def make_record_flags(alarm: bool, external_power: bool) -> int:
    return (NC_FLAG_ALARM if alarm else 0) | (NC_FLAG_EXT_POWER if external_power else 0)


def gld_record_size(payload_len: int) -> int:
    return GLD_RECORD_HEADER_SIZE + payload_len


def max_records(mesh_payload_max: int, payload_len: int) -> int:
    return (mesh_payload_max - CLUSTER_DATA_RESPONSE_HEADER_SIZE) // gld_record_size(payload_len)


def encode_app_frame(type_flags: int, src_id: int, dst_id: int, seq: int, payload: bytes, max_payload: int = STAR_MAX_PAYLOAD) -> bytes:
    assert len(payload) <= max_payload
    header = bytes([APPFRAME_MAGIC, type_flags])
    header += src_id.to_bytes(2, "big")
    header += dst_id.to_bytes(2, "big")
    header += bytes([seq, len(payload)])
    crc = crc16_ccitt_false(header + payload)
    return header + payload + crc.to_bytes(2, "big")


def decode_app_frame(frame: bytes):
    assert len(frame) >= APPFRAME_OVERHEAD
    assert frame[0] == APPFRAME_MAGIC
    payload_len = frame[7]
    assert len(frame) == APPFRAME_OVERHEAD + payload_len
    assert payload_len <= STAR_MAX_PAYLOAD
    assert crc16_ccitt_false(frame[:-2]) == int.from_bytes(frame[-2:], "big")
    return {
        "type_flags": frame[1],
        "src_id": int.from_bytes(frame[2:4], "big"),
        "dst_id": int.from_bytes(frame[4:6], "big"),
        "seq": frame[6],
        "payload_len": payload_len,
        "payload": frame[8 : 8 + payload_len],
    }


def encrypted_payload_for(
    gas_class: int,
    confidence: int,
    battery_mv: int,
    node_id: int,
    seq: int,
    record_flags: int,
    key_id: int = 1,
    nonce: bytes = bytes.fromhex("101112131415161718191A1B"),
) -> bytes:
    key = bytes.fromhex("000102030405060708090A0B0C0D0E0F")
    aad = build_aad(node_id, seq, record_flags, key_id)
    plaintext = encode_plain(gas_class, confidence, battery_mv)
    encrypted = AESGCM(key).encrypt(nonce, plaintext, aad)
    return bytes([key_id]) + nonce + encrypted[:16]


def build_gld_frame(gas_class: int, confidence: int, battery_mv: int, seq: int, external_power: bool):
    alarm = gas_class != GLD_GAS_CLEAR and confidence >= GLD_LEL_THRESHOLD_PERCENT
    record_flags = make_record_flags(alarm, external_power)
    type_flags = MSG_SENSOR_DATA
    if alarm:
        type_flags |= FLAG_ALARM_ACK
    if external_power:
        type_flags |= FLAG_GLD_EXT_POWER
    payload = encrypted_payload_for(gas_class, confidence, battery_mv, 0xF001, seq, record_flags)
    return alarm, record_flags, encode_app_frame(type_flags, 0xF001, 0x0001, seq, payload)


def parse_ch_gld_uplink(frame: bytes):
    decoded = decode_app_frame(frame)
    type_flags = decoded["type_flags"]
    allowed = {
        TYPE_GLD_NORMAL_BATTERY,
        TYPE_GLD_ALARM_BATTERY,
        TYPE_GLD_NORMAL_EXTERNAL,
        TYPE_GLD_ALARM_EXTERNAL,
    }
    assert type_flags & 0x3F == MSG_SENSOR_DATA
    assert type_flags in allowed
    assert decoded["payload_len"] == GLD_ENCRYPTED_PAYLOAD_SIZE
    return {
        "node_id": decoded["src_id"],
        "ch_id": decoded["dst_id"],
        "seq": decoded["seq"],
        "type_flags": type_flags,
        "alarm": bool(type_flags & FLAG_ALARM_ACK),
        "external_power": bool(type_flags & FLAG_GLD_EXT_POWER),
        "payload": decoded["payload"],
    }


def build_compact_alarm_ack(
    ch_id: int, node_id: int, seq: int, acknowledged_node_id: int | None = None
) -> bytes:
    payload = b"" if acknowledged_node_id is None else acknowledged_node_id.to_bytes(2, "big")
    return encode_app_frame(TYPE_GLD_ALARM_BATTERY, ch_id, node_id, seq, payload)


def encode_gld_record(node_id: int, seq: int, flags: int, payload: bytes) -> bytes:
    assert len(payload) <= STAR_MAX_PAYLOAD
    return node_id.to_bytes(2, "big") + bytes([seq, flags, len(payload)]) + payload


def decode_gld_record(record: bytes):
    assert len(record) >= GLD_RECORD_HEADER_SIZE
    payload_len = record[4]
    assert len(record) == GLD_RECORD_HEADER_SIZE + payload_len
    return {
        "node_id": int.from_bytes(record[0:2], "big"),
        "seq": record[2],
        "flags": record[3],
        "payload_len": payload_len,
        "payload": record[5:],
    }


class CacheEntry:
    def __init__(self):
        self.used = False
        self.node_id = 0
        self.current_seq = 0
        self.sent_seq = 0
        self.flags = 0
        self.last_seen_ms = 0
        self.last_sent_ms = 0
        self.payload = b""

    @property
    def unsent(self):
        return self.used and self.current_seq != self.sent_seq

    @property
    def alarm(self):
        return self.used and bool(self.flags & NC_FLAG_ALARM)


def update_cache(entries, uplink, now_ms: int):
    flags = make_record_flags(uplink["alarm"], uplink["external_power"])
    assert flags & ~(NC_FLAG_ALARM | NC_FLAG_EXT_POWER) == 0
    assert len(uplink["payload"]) == GLD_ENCRYPTED_PAYLOAD_SIZE

    for index, entry in enumerate(entries):
        if entry.used and entry.node_id == uplink["node_id"]:
            if entry.current_seq == uplink["seq"]:
                entry.last_seen_ms = now_ms
                if entry.flags == flags and entry.payload == uplink["payload"]:
                    return "Duplicate", index, uplink["alarm"], False
                return "Conflict", index, False, False

            was_alarm = entry.alarm
            entry.current_seq = uplink["seq"]
            entry.flags = flags
            entry.last_seen_ms = now_ms
            entry.payload = uplink["payload"]
            return "Updated", index, uplink["alarm"], was_alarm and not uplink["alarm"]

    for index, entry in enumerate(entries):
        if not entry.used:
            entry.used = True
            entry.node_id = uplink["node_id"]
            entry.current_seq = uplink["seq"]
            entry.sent_seq = (uplink["seq"] - 1) & 0xFF
            entry.flags = flags
            entry.last_seen_ms = now_ms
            entry.payload = uplink["payload"]
            return "Inserted", index, uplink["alarm"], False

    return "CacheFull", None, False, False


def build_cluster_payload(request_id: int, ch_battery_mv: int, entries, now_ms=0, stale_after_ms=0):
    selected = []
    used = CLUSTER_DATA_RESPONSE_HEADER_SIZE
    payload = bytearray(b"\x00" * CLUSTER_DATA_RESPONSE_HEADER_SIZE)
    payload[0:2] = request_id.to_bytes(2, "big")
    payload[3:5] = ch_battery_mv.to_bytes(2, "big")

    while True:
        candidates = [
            (index, entry)
            for index, entry in enumerate(entries)
            if index not in selected
            and entry.used
            and entry.payload
            and entry.unsent
            and not entry.alarm
            and not (stale_after_ms and now_ms >= entry.last_seen_ms and now_ms - entry.last_seen_ms > stale_after_ms)
        ]
        if not candidates:
            break

        index, entry = sorted(candidates, key=lambda item: item[1].last_seen_ms)[0]
        record = encode_gld_record(entry.node_id, entry.current_seq, entry.flags, entry.payload)
        selected.append(index)
        if used + len(record) > MESH_MAX_PAYLOAD:
            continue
        payload += record
        used += len(record)

    record_count = 0
    offset = CLUSTER_DATA_RESPONSE_HEADER_SIZE
    while offset < len(payload):
        record_len = GLD_RECORD_HEADER_SIZE + payload[offset + 4]
        record_count += 1
        offset += record_len

    if record_count:
        data_status = DATA_OK
    else:
        valid = [entry for entry in entries if entry.used and entry.payload]
        non_stale = [
            entry
            for entry in valid
            if not (stale_after_ms and now_ms >= entry.last_seen_ms and now_ms - entry.last_seen_ms > stale_after_ms)
        ]
        data_status = DATA_NOT_AVAIL if not valid else DATA_STALE if not non_stale else DATA_EMPTY

    payload[2] = data_status
    payload[5] = record_count
    return bytes(payload), selected[:record_count]


def build_single_record_push_frame(ch_id: int, dst_id: int, mesh_seq: int, entry: CacheEntry):
    record = encode_gld_record(entry.node_id, entry.current_seq, entry.flags, entry.payload)
    type_flags = MSG_SENSOR_DATA | (FLAG_ALARM_ACK if entry.alarm else 0)
    return encode_app_frame(type_flags, ch_id, dst_id, mesh_seq, record)


def process_gld_frame(entries, alarm_queue, tx_queue, frame: bytes, now_ms: int, mesh_seq: int):
    uplink = parse_ch_gld_uplink(frame)
    cache_snapshot = copy.deepcopy(entries)
    alarm_snapshot = copy.deepcopy(alarm_queue.items)
    status, index, should_ack, recovery = update_cache(entries, uplink, now_ms)
    if status not in {"Inserted", "Updated", "Duplicate"}:
        return {"status": status, "ack": None, "queued": False}

    entry = entries[index]
    ack = None
    queued = False
    if uplink["alarm"] and should_ack:
        alarm_status = alarm_queue.enqueue_if_absent(entry)
        if alarm_status == "Full":
            entries[:] = cache_snapshot
            alarm_queue.items = alarm_snapshot
            return {"status": "AlarmQueueFull", "ack": None, "queued": False}
        if alarm_status == "Conflict":
            entries[:] = cache_snapshot
            alarm_queue.items = alarm_snapshot
            return {"status": "AlarmQueueConflict", "ack": None, "queued": False}
        if alarm_status == "Queued":
            push = build_single_record_push_frame(0x0001, 0x0064, mesh_seq, entry)
            if tx_queue.enqueue("AlarmPush", push, entry.node_id, entry.current_seq) != "Ok":
                entries[:] = cache_snapshot
                alarm_queue.items = alarm_snapshot
                return {"status": "TxQueueFull", "ack": None, "queued": False}
            queued = True
        ack = build_compact_alarm_ack(0x0001, entry.node_id, entry.current_seq)

    if recovery:
        push = build_single_record_push_frame(0x0001, 0x0064, mesh_seq, entry)
        if tx_queue.enqueue("RecoveryClear", push, entry.node_id, entry.current_seq) != "Ok":
            entries[:] = cache_snapshot
            alarm_queue.items = alarm_snapshot
            return {"status": "TxQueueFull", "ack": ack, "queued": queued}
        queued = True

    return {"status": "Ok", "ack": ack, "queued": queued}


def test_type_flags():
    assert TYPE_GLD_NORMAL_BATTERY == 0x10
    assert TYPE_GLD_NORMAL_EXTERNAL == 0x90
    assert TYPE_GLD_ALARM_BATTERY == 0x50
    assert TYPE_GLD_ALARM_EXTERNAL == 0xD0
    assert TYPE_GLD_ALARM_EXTERNAL & 0x3F == MSG_SENSOR_DATA


def test_plain_payload_vector():
    assert encode_plain(GLD_GAS_LPG, 80, 3700).hex().upper() == "01500E74"


def test_alarm_boundary():
    assert not (GLD_GAS_CLEAR != GLD_GAS_CLEAR and 100 >= GLD_LEL_THRESHOLD_PERCENT)
    assert not (GLD_GAS_LPG != GLD_GAS_CLEAR and 29 >= GLD_LEL_THRESHOLD_PERCENT)
    assert GLD_GAS_LPG != GLD_GAS_CLEAR and 30 >= GLD_LEL_THRESHOLD_PERCENT


def test_aad_vector():
    aad = build_aad(0xF001, 0x2A, 0x11, 0x01)
    assert aad.hex().upper() == "F0012A1101"


def test_aes_gcm_vector():
    key = bytes.fromhex("000102030405060708090A0B0C0D0E0F")
    nonce = bytes.fromhex("101112131415161718191A1B")
    aad = bytes.fromhex("F0012A1101")
    plaintext = bytes.fromhex("01500E74")

    encrypted = AESGCM(key).encrypt(nonce, plaintext, aad)
    ciphertext = encrypted[:4]
    tag = encrypted[4:16]
    payload = bytes([0x01]) + nonce + ciphertext + tag

    assert ciphertext.hex().upper() == "C57E0DDB"
    assert tag.hex().upper() == "F88ABEC591E9F5BFAD982A6C"
    assert payload.hex().upper() == "01101112131415161718191A1BC57E0DDBF88ABEC591E9F5BFAD982A6C"
    assert len(payload) == GLD_ENCRYPTED_PAYLOAD_SIZE


def test_record_capacity():
    assert gld_record_size(GLD_ENCRYPTED_PAYLOAD_SIZE) == 34
    assert max_records(MESH_MAX_PAYLOAD, GLD_ENCRYPTED_PAYLOAD_SIZE) == 2


def test_app_frame_crc_and_length():
    payload = bytes.fromhex("01101112131415161718191A1BC57E0DDBF88ABEC591E9F5BFAD982A6C")
    frame = encode_app_frame(TYPE_GLD_ALARM_BATTERY, 0xF001, 0x0064, 0x2A, payload)

    assert len(frame) == APPFRAME_OVERHEAD + GLD_ENCRYPTED_PAYLOAD_SIZE
    assert frame[0] == APPFRAME_MAGIC
    assert frame[1] == TYPE_GLD_ALARM_BATTERY
    assert frame[7] == GLD_ENCRYPTED_PAYLOAD_SIZE
    assert crc16_ccitt_false(frame[:-2]) == int.from_bytes(frame[-2:], "big")


def test_gld_frame_builder_semantics():
    normal_alarm, normal_record_flags, normal_frame = build_gld_frame(
        GLD_GAS_CLEAR, 100, 3700, 0x31, external_power=False
    )
    assert not normal_alarm
    assert normal_record_flags == 0
    normal = decode_app_frame(normal_frame)
    assert normal["type_flags"] == TYPE_GLD_NORMAL_BATTERY
    assert normal["payload_len"] == GLD_ENCRYPTED_PAYLOAD_SIZE

    low_alarm, low_record_flags, low_frame = build_gld_frame(
        GLD_GAS_METHANE, 29, 3700, 0x32, external_power=False
    )
    assert not low_alarm
    assert low_record_flags == 0
    assert decode_app_frame(low_frame)["type_flags"] == TYPE_GLD_NORMAL_BATTERY

    alarm, alarm_record_flags, alarm_frame = build_gld_frame(
        GLD_GAS_LPG, 30, 3700, 0x33, external_power=False
    )
    assert alarm
    assert alarm_record_flags == NC_FLAG_ALARM
    assert decode_app_frame(alarm_frame)["type_flags"] == TYPE_GLD_ALARM_BATTERY

    ext_alarm, ext_record_flags, ext_alarm_frame = build_gld_frame(
        GLD_GAS_LPG, 80, 3700, 0x34, external_power=True
    )
    assert ext_alarm
    assert ext_record_flags == NC_FLAG_ALARM | NC_FLAG_EXT_POWER
    assert decode_app_frame(ext_alarm_frame)["type_flags"] == TYPE_GLD_ALARM_EXTERNAL

    retry_frame = bytes(alarm_frame)
    assert retry_frame == alarm_frame


def test_ch_uplink_parser_and_ack_contract():
    alarm, _, alarm_frame = build_gld_frame(GLD_GAS_LPG, 30, 3700, 0x44, external_power=True)
    assert alarm

    parsed = parse_ch_gld_uplink(alarm_frame)
    assert parsed["node_id"] == 0xF001
    assert parsed["ch_id"] == 0x0001
    assert parsed["seq"] == 0x44
    assert parsed["type_flags"] == TYPE_GLD_ALARM_EXTERNAL
    assert parsed["alarm"]
    assert parsed["external_power"]
    assert len(parsed["payload"]) == GLD_ENCRYPTED_PAYLOAD_SIZE

    ack = build_compact_alarm_ack(0x0001, parsed["node_id"], parsed["seq"])
    decoded_ack = decode_app_frame(ack)
    assert decoded_ack["type_flags"] == TYPE_GLD_ALARM_BATTERY
    assert decoded_ack["src_id"] == 0x0001
    assert decoded_ack["dst_id"] == 0xF001
    assert decoded_ack["seq"] == 0x44
    assert decoded_ack["payload_len"] == 0


def test_ch_node_cache_update_duplicate_conflict_and_recovery():
    entries = [CacheEntry() for _ in range(3)]
    alarm, _, alarm_frame = build_gld_frame(GLD_GAS_LPG, 30, 3700, 0x60, external_power=True)
    assert alarm
    parsed_alarm = parse_ch_gld_uplink(alarm_frame)

    status, index, should_ack, recovery = update_cache(entries, parsed_alarm, now_ms=100)
    assert status == "Inserted"
    assert index == 0
    assert should_ack
    assert not recovery
    assert entries[0].node_id == 0xF001
    assert entries[0].current_seq == 0x60
    assert entries[0].sent_seq == 0x5F
    assert entries[0].flags == NC_FLAG_ALARM | NC_FLAG_EXT_POWER
    assert entries[0].payload == parsed_alarm["payload"]
    assert entries[0].unsent

    duplicate_status, duplicate_index, duplicate_ack, _ = update_cache(entries, parsed_alarm, now_ms=110)
    assert duplicate_status == "Duplicate"
    assert duplicate_index == 0
    assert duplicate_ack
    assert entries[0].current_seq == 0x60

    tampered = dict(parsed_alarm)
    tampered["payload"] = parsed_alarm["payload"][:-1] + bytes([parsed_alarm["payload"][-1] ^ 0x01])
    conflict_status, conflict_index, conflict_ack, _ = update_cache(entries, tampered, now_ms=120)
    assert conflict_status == "Conflict"
    assert conflict_index == 0
    assert not conflict_ack
    assert entries[0].payload == parsed_alarm["payload"]

    clear_alarm, _, clear_frame = build_gld_frame(GLD_GAS_CLEAR, 100, 3700, 0x61, external_power=True)
    assert not clear_alarm
    clear_status, _, clear_ack, clear_recovery = update_cache(entries, parse_ch_gld_uplink(clear_frame), now_ms=130)
    assert clear_status == "Updated"
    assert not clear_ack
    assert clear_recovery
    assert entries[0].flags == NC_FLAG_EXT_POWER
    assert entries[0].unsent


def test_cluster_data_response_packs_two_normal_records_max_and_marks_sent_later():
    entries = [CacheEntry() for _ in range(4)]
    for i, node_id in enumerate([0xF001, 0xF002, 0xF003]):
        payload = encrypted_payload_for(GLD_GAS_CLEAR, 100 - i, 3700 + i, node_id, 0x10 + i, 0)
        frame = encode_app_frame(TYPE_GLD_NORMAL_BATTERY, node_id, 0x0001, 0x10 + i, payload)
        parsed = parse_ch_gld_uplink(frame)
        status, _, _, _ = update_cache(entries, parsed, now_ms=300 + i)
        assert status == "Inserted"

    response, selected = build_cluster_payload(0x1234, 4100, entries)
    assert len(response) == CLUSTER_DATA_RESPONSE_HEADER_SIZE + 2 * gld_record_size(GLD_ENCRYPTED_PAYLOAD_SIZE)
    assert response[0:2].hex().upper() == "1234"
    assert response[2] == DATA_OK
    assert int.from_bytes(response[3:5], "big") == 4100
    assert response[5] == 2
    assert selected == [0, 1]

    first = decode_gld_record(response[6 : 6 + gld_record_size(GLD_ENCRYPTED_PAYLOAD_SIZE)])
    second_offset = 6 + gld_record_size(GLD_ENCRYPTED_PAYLOAD_SIZE)
    second = decode_gld_record(response[second_offset : second_offset + gld_record_size(GLD_ENCRYPTED_PAYLOAD_SIZE)])
    assert first["node_id"] == 0xF001
    assert second["node_id"] == 0xF002
    assert first["payload_len"] == GLD_ENCRYPTED_PAYLOAD_SIZE
    assert second["payload_len"] == GLD_ENCRYPTED_PAYLOAD_SIZE

    for selected_index in selected:
        entries[selected_index].sent_seq = entries[selected_index].current_seq
        entries[selected_index].last_sent_ms = 400

    response2, selected2 = build_cluster_payload(0x1235, 4100, entries)
    assert response2[5] == 1
    assert selected2 == [2]


def test_cluster_response_empty_and_stale_statuses():
    entries = [CacheEntry() for _ in range(2)]
    empty_payload, _ = build_cluster_payload(0x0001, 0xFFFF, entries)
    assert empty_payload[2] == DATA_NOT_AVAIL
    assert empty_payload[5] == 0

    payload = encrypted_payload_for(GLD_GAS_CLEAR, 100, 3700, 0xF001, 0x22, 0)
    frame = encode_app_frame(TYPE_GLD_NORMAL_BATTERY, 0xF001, 0x0001, 0x22, payload)
    update_cache(entries, parse_ch_gld_uplink(frame), now_ms=100)
    entries[0].sent_seq = entries[0].current_seq
    sent_payload, _ = build_cluster_payload(0x0002, 0xFFFF, entries, now_ms=120, stale_after_ms=100)
    assert sent_payload[2] == DATA_EMPTY

    stale_payload, _ = build_cluster_payload(0x0003, 0xFFFF, entries, now_ms=250, stale_after_ms=100)
    assert stale_payload[2] == DATA_STALE


def test_single_record_alarm_and_recovery_push_frames():
    alarm_entry = CacheEntry()
    alarm_payload = encrypted_payload_for(
        GLD_GAS_LPG,
        80,
        3700,
        0xF010,
        0x70,
        NC_FLAG_ALARM | NC_FLAG_EXT_POWER,
    )
    alarm_entry.used = True
    alarm_entry.node_id = 0xF010
    alarm_entry.current_seq = 0x70
    alarm_entry.sent_seq = 0x6F
    alarm_entry.flags = NC_FLAG_ALARM | NC_FLAG_EXT_POWER
    alarm_entry.payload = alarm_payload

    alarm_push = build_single_record_push_frame(0x0001, 0x0064, 0x01, alarm_entry)
    decoded_alarm_push = decode_app_frame(alarm_push)
    assert decoded_alarm_push["type_flags"] == TYPE_GLD_ALARM_BATTERY
    assert decoded_alarm_push["payload_len"] == gld_record_size(GLD_ENCRYPTED_PAYLOAD_SIZE)
    alarm_record = decode_gld_record(decoded_alarm_push["payload"])
    assert alarm_record["node_id"] == 0xF010
    assert alarm_record["flags"] == NC_FLAG_ALARM | NC_FLAG_EXT_POWER

    recovery_entry = CacheEntry()
    recovery_entry.used = True
    recovery_entry.node_id = 0xF010
    recovery_entry.current_seq = 0x71
    recovery_entry.sent_seq = 0x70
    recovery_entry.flags = NC_FLAG_EXT_POWER
    recovery_entry.payload = encrypted_payload_for(
        GLD_GAS_CLEAR, 100, 3700, 0xF010, 0x71, NC_FLAG_EXT_POWER
    )

    recovery_push = build_single_record_push_frame(0x0001, 0x0064, 0x02, recovery_entry)
    decoded_recovery_push = decode_app_frame(recovery_push)
    assert decoded_recovery_push["type_flags"] == MSG_SENSOR_DATA
    recovery_record = decode_gld_record(decoded_recovery_push["payload"])
    assert recovery_record["flags"] == NC_FLAG_EXT_POWER


def test_ch_runtime_alarm_queue_ack_and_tx_success_semantics():
    entries = [CacheEntry() for _ in range(2)]
    alarm_queue = AlarmQueue(capacity=2)
    tx_queue = TxQueue(capacity=2)

    alarm, _, alarm_frame = build_gld_frame(GLD_GAS_LPG, 80, 3700, 0x80, external_power=False)
    assert alarm
    result = process_gld_frame(entries, alarm_queue, tx_queue, alarm_frame, now_ms=1000, mesh_seq=0x01)
    assert result["status"] == "Ok"
    assert result["ack"] is not None
    assert result["queued"]
    assert len(alarm_queue.items) == 1
    assert len(tx_queue.items) == 1
    assert entries[0].unsent

    duplicate = process_gld_frame(entries, alarm_queue, tx_queue, alarm_frame, now_ms=1010, mesh_seq=0x02)
    assert duplicate["status"] == "Ok"
    assert duplicate["ack"] is not None
    assert not duplicate["queued"]
    assert len(alarm_queue.items) == 1
    assert len(tx_queue.items) == 1

    sent_item = tx_queue.pop_success(entries, alarm_queue)
    assert sent_item["kind"] == "AlarmPush"
    assert not entries[0].unsent
    assert len(alarm_queue.items) == 1
    assert alarm_queue.items[0]["node_id"] == 0xF001
    assert alarm_queue.items[0]["seq"] == 0x80

    alarm_queue.remove(sent_item["node_id"], sent_item["gld_seq"])
    assert alarm_queue.items == []


def test_ch_identity_is_runtime_persisted_and_app_provisioned():
    runtime_src = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    operator_src = pathlib.Path("apps/ch-operator/js/ch-main.js").read_text(encoding="utf-8")

    assert "static uint16_t CH_ID" in runtime_src
    assert 'getUShort("chId", CH_ID)' in runtime_src
    assert 'putUShort("chId", newId)' in runtime_src
    assert 'prefs.remove("parentId")' in runtime_src
    assert 'prefs.remove("parentAlt")' in runtime_src
    assert "loadChIdentity();" in runtime_src
    assert 'SET_CH_ADDRESS_JSON {"chId":"${check.id}","reboot":true}' in operator_src


def test_ch_runtime_alarm_queue_full_blocks_ack():
    entries = [CacheEntry() for _ in range(2)]
    alarm_queue = AlarmQueue(capacity=1)
    tx_queue = TxQueue(capacity=2)

    first_payload = encrypted_payload_for(GLD_GAS_LPG, 80, 3700, 0xF001, 0x01, NC_FLAG_ALARM)
    first_frame = encode_app_frame(TYPE_GLD_ALARM_BATTERY, 0xF001, 0x0001, 0x01, first_payload)
    assert process_gld_frame(entries, alarm_queue, tx_queue, first_frame, 100, 0x01)["ack"] is not None

    second_payload = encrypted_payload_for(GLD_GAS_LPG, 80, 3700, 0xF002, 0x02, NC_FLAG_ALARM)
    second_frame = encode_app_frame(TYPE_GLD_ALARM_BATTERY, 0xF002, 0x0001, 0x02, second_payload)
    blocked = process_gld_frame(entries, alarm_queue, tx_queue, second_frame, 110, 0x02)
    assert blocked["status"] == "AlarmQueueFull"
    assert blocked["ack"] is None
    assert len(alarm_queue.items) == 1


def test_ch_runtime_cluster_response_tx_success_marks_only_selected_sent():
    entries = [CacheEntry() for _ in range(3)]
    tx_queue = TxQueue(capacity=2)
    alarm_queue = AlarmQueue(capacity=2)
    for i, node_id in enumerate([0xF001, 0xF002, 0xF003]):
        payload = encrypted_payload_for(GLD_GAS_CLEAR, 100, 3700, node_id, 0x20 + i, 0)
        frame = encode_app_frame(TYPE_GLD_NORMAL_BATTERY, node_id, 0x0001, 0x20 + i, payload)
        update_cache(entries, parse_ch_gld_uplink(frame), now_ms=200 + i)

    response, selected = build_cluster_payload(0x7788, 0xFFFF, entries)
    selected_with_seq = [(index, entries[index].current_seq) for index in selected]
    assert tx_queue.enqueue(
        "ClusterDataResponse",
        encode_app_frame(MSG_CLUSTER_DATA_RESPONSE, 1, 100, 9, response, max_payload=MESH_MAX_PAYLOAD),
        selected=selected_with_seq,
    ) == "Ok"
    assert selected == [0, 1]
    assert all(entry.unsent for entry in entries)

    tx_queue.pop_success(entries, alarm_queue)
    assert not entries[0].unsent
    assert not entries[1].unsent
    assert entries[2].unsent


def test_ch_response_tx_success_does_not_mark_changed_cache_seq():
    entries = [CacheEntry() for _ in range(2)]
    tx_queue = TxQueue(capacity=2)
    alarm_queue = AlarmQueue(capacity=2)

    payload = encrypted_payload_for(GLD_GAS_CLEAR, 100, 3700, 0xF001, 0x30, 0)
    frame = encode_app_frame(TYPE_GLD_NORMAL_BATTERY, 0xF001, 0x0001, 0x30, payload)
    update_cache(entries, parse_ch_gld_uplink(frame), now_ms=1)
    response, selected = build_cluster_payload(0x9999, 0xFFFF, entries)
    selected_with_seq = [(index, entries[index].current_seq) for index in selected]
    assert tx_queue.enqueue(
        "ClusterDataResponse",
        encode_app_frame(MSG_CLUSTER_DATA_RESPONSE, 1, 100, 9, response, max_payload=MESH_MAX_PAYLOAD),
        selected=selected_with_seq,
    ) == "Ok"

    newer_payload = encrypted_payload_for(GLD_GAS_CLEAR, 100, 3700, 0xF001, 0x31, 0)
    newer_frame = encode_app_frame(TYPE_GLD_NORMAL_BATTERY, 0xF001, 0x0001, 0x31, newer_payload)
    update_cache(entries, parse_ch_gld_uplink(newer_frame), now_ms=2)
    tx_queue.pop_success(entries, alarm_queue)
    assert entries[0].current_seq == 0x31
    assert entries[0].sent_seq != entries[0].current_seq


def test_server_pull_request_contract_and_parser_scaffold_present():
    request_payload = (0x4455).to_bytes(2, "big") + (0x0064).to_bytes(2, "big")
    frame = encode_app_frame(MSG_SERVER_PULL_REQUEST, 0x006F, 0x0064, 0x77, request_payload)
    decoded = decode_app_frame(frame)
    assert decoded["type_flags"] == MSG_SERVER_PULL_REQUEST
    assert decoded["src_id"] == 0x006F
    assert decoded["dst_id"] == 0x0064
    assert decoded["seq"] == 0x77
    assert decoded["payload_len"] == 4
    assert int.from_bytes(decoded["payload"][0:2], "big") == 0x4455
    assert int.from_bytes(decoded["payload"][2:4], "big") == 0x0064
    assert (decoded["payload_len"] - 2) % 2 == 0

    pull_header = pathlib.Path("firmware/ch/include/ChPullRequest.h").read_text(encoding="utf-8")
    pull_src = pathlib.Path("firmware/ch/src/ChPullRequest.cpp").read_text(encoding="utf-8")
    runtime_header = pathlib.Path("firmware/ch/include/ChRuntime.h").read_text(encoding="utf-8")
    assert "parseServerPullRequestFrame" in pull_header
    assert "WrongHop" in pull_src
    assert "UnsupportedHopCount" in pull_header
    assert "decoded.dstId != localChId" in pull_src
    assert "localIsFinalHop" in pull_src
    assert "handleServerPullRequestFrame" in runtime_header
    runtime_src = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    tx_header = pathlib.Path("firmware/ch/include/ChTxQueue.h").read_text(encoding="utf-8")
    tx_src = pathlib.Path("firmware/ch/src/ChTxQueue.cpp").read_text(encoding="utf-8")
    assert "CH_PULL_RELAY" in runtime_src
    assert "CH_UPLINK_RELAY" in runtime_src
    assert "RelayFrame" in tx_header
    assert "item.kind == ChTxKind::RelayFrame" in tx_src


def test_gateway_and_nodered_pull_use_hoplist_contract():
    gateway_src = pathlib.Path("firmware/gateway/src/GatewayMqttMeshMain.cpp").read_text(encoding="utf-8")
    flow_src = pathlib.Path("server/nodered/apply-pertamina-gld-flow.js").read_text(encoding="utf-8")
    flow_json = pathlib.Path("server/nodered/pertamina-gld-server.flow.json").read_text(encoding="utf-8")
    ch_gw_doc = pathlib.Path("docs/design/ch-gw/design.md").read_text(encoding="utf-8")
    gw_doc = pathlib.Path("docs/design/gw/design.md").read_text(encoding="utf-8")

    assert "parseHopList" in gateway_src
    assert 'doc["hopList"]' in gateway_src
    assert "payloadLen = 2 + (hopCount * 2)" in gateway_src
    assert "writeU16Be(&payload[2 + (i * 2)], hopList[i]);" in gateway_src

    build_pull_block = flow_src.split('nodeBase("function", "build_pull"', 1)[1].split('nodeBase("mqtt in", "mqtt_cmd_node"', 1)[0]
    assert "const hopList = Array.isArray(p.hopList)" in flow_src
    assert "nodeIdParam" not in build_pull_block
    assert "Inject SERVER_PULL_REQUEST hopList" in flow_json
    assert '"payload": "{\\"requestId\\":1,\\"hopList\\":[\\"0x0064\\",\\"0x0065\\",\\"0x0066\\"]}"' in flow_json
    assert "normalize pull hopList" in flow_json
    assert "Inject request CH 0x0064 GLD 0xF001" not in flow_json

    assert "| payload | `requestId:uint16BE + hopList:uint16BE[]` |" in ch_gw_doc
    assert "requestId:uint16BE + hopList:uint16BE[]" in gw_doc


def test_server_site_and_dataset_flows_follow_current_firmware_contract():
    decode_src = pathlib.Path("server/nodered/functions/pertamina-gld-decode.js").read_text(encoding="utf-8")
    server_flow = pathlib.Path("server/nodered/pertamina-gld-server.flow.json").read_text(encoding="utf-8-sig")
    server_wrapper = pathlib.Path("server/nodered/apply-pertamina-gld-flow.ps1").read_text(encoding="utf-8-sig")
    dataset_flow = pathlib.Path("server/nodered/pertamina-gld-dataset.flow.json").read_text(encoding="utf-8-sig")
    dataset_generator = pathlib.Path("server/nodered/apply-pertamina-gld-dataset-flow.ps1").read_text(encoding="utf-8-sig")
    dataset_wrapper = pathlib.Path("server/nodered/deploy-dataset-flow.py").read_text(encoding="utf-8")
    dataset_recorder = pathlib.Path("server/nodered/gld_dataset_recorder.py").read_text(encoding="utf-8")
    gateway_src = pathlib.Path("firmware/gateway/src/GatewayMqttMeshMain.cpp").read_text(encoding="utf-8")
    ch_runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    server_doc = pathlib.Path("docs/design/server/design.md").read_text(encoding="utf-8")
    gw_server_doc = pathlib.Path("docs/design/gw-server/design.md").read_text(encoding="utf-8")

    server_nodes = json.loads(server_flow)
    dataset_nodes = json.loads(dataset_flow)
    server_decode_func = next(
        node["func"] for node in server_nodes
        if node.get("type") == "function" and node.get("name") == "decode Gateway/GLD contract"
    )

    for gas_line in ('2: "methane"', '3: "propane"', '4: "butane"'):
        assert gas_line in decode_src
        assert gas_line in server_decode_func
    for stale_name in ("propana", "butana", "metana"):
        assert stale_name not in decode_src
        assert stale_name not in server_decode_func
        assert stale_name not in server_doc

    assert "Inject GLD SET_MODE dataset" in server_flow
    assert "build authenticated node command" in server_flow
    assert "gld/server/cmd/node" in server_flow
    assert "aes-cmac-32" in server_flow
    assert "GLD_AES128_KEY_HEX must be set" in server_flow
    assert '\\"hex\\":\\"0101\\"' not in server_flow
    assert "Inject GLD command placeholder" not in server_flow
    assert '\\"hex\\":\\"0102\\"' not in server_flow
    assert "GLD_AES128_KEY_HEX is required" in decode_src
    assert "default_test_key" not in decode_src
    assert "apply-pertamina-gld-flow.js" in server_wrapper
    assert "ConvertTo-Json -Depth 30" not in server_wrapper

    for text in (dataset_flow, dataset_generator, dataset_recorder):
        for required in ("sensor_voltage", "sensor_gain", "device_id", "node_id", "timestamp_ms", "nulling_profile_id"):
            assert required in text
        for stale_schema in ("p.ch", "p.nodeId", "p.ts_ms", "p.profileId", "ok0", "ok1", "ts_ms"):
            assert stale_schema not in text
    dataset_names = {node.get("name") for node in dataset_nodes}
    dataset_topics = {node.get("topic") for node in dataset_nodes if node.get("topic")}
    start_node = next(node for node in dataset_nodes if node.get("name") == "START_DATASET clear_air_test")
    stop_node = next(node for node in dataset_nodes if node.get("name") == "STOP_DATASET")
    assert "dataset command" in dataset_names
    assert "cmd/ack" in dataset_names
    assert "gas-leak-detector/F001/dataset" in dataset_topics
    assert "gas-leak-detector/+/cmd/ack" in dataset_topics
    assert start_node["payloadType"] == "json"
    assert '"cmd":"START_DATASET"' in start_node["payload"]
    assert '"use_fan_intake":false' in start_node["payload"]
    assert start_node["wires"] == [["pgld_ds_mqtt_dataset_cmd_out"]]
    assert stop_node["payloadType"] == "json"
    assert stop_node["payload"] == '{"cmd":"STOP_DATASET"}'
    assert stop_node["wires"] == [["pgld_ds_mqtt_dataset_cmd_out"]]
    for node in dataset_nodes:
        if "wires" in node and node["wires"]:
            assert all(isinstance(output_wires, list) for output_wires in node["wires"]), node.get("name")
    assert "gas-leak-detector/+/dataset/summary" in dataset_flow
    assert "apply-pertamina-gld-dataset-flow.ps1" in dataset_wrapper
    assert "PARSE_FN" not in dataset_wrapper
    assert "START_DATASET clear_air_test" in server_doc
    assert "gas-leak-detector/+/cmd/ack" in server_doc
    assert "The dataset flow expects the current GLD unified JSON field names" in server_doc

    # Gateway and CH delegate the wire layout to one shared codec.  Check the
    # runtime integration here; the host route test exercises that codec and
    # AppFrame round trips with production sources and mutation controls.
    gateway_command = gateway_src[gateway_src.index("void handleNodeCommand("):]
    gateway_command = gateway_command[:gateway_command.index("\n}")]
    assert "encodeLegacyServerNodeCommandPayload(" in gateway_command
    assert "encodeRoutedServerNodeCommandPayloadV1(" in gateway_command
    assert "payloadStatus != pgl::protocol::ServerNodeCommandStatus::Ok" in gateway_command
    assert gateway_command.index("payloadStatus != pgl::protocol::ServerNodeCommandStatus::Ok") < gateway_command.index("transmitMeshFrame(")
    ch_command = ch_runtime[ch_runtime.index("if (msgType == pgl::protocol::MSG_SERVER_NODE_COMMAND)"):]
    ch_command = ch_command[:ch_command.index("CH_DOWNLINK_STORED") ]
    assert "decodeServerNodeCommandPayload(" in ch_command
    assert "commandStatus != pgl::protocol::ServerNodeCommandStatus::Ok" in ch_command
    assert "findServerNodeCommandHopIndex(command, CH_ID)" in ch_command
    assert "dl->ttlMs        = command.ttlSec > 0" in ch_command
    assert "static_cast<uint32_t>(command.ttlSec) * 1000UL" in ch_command
    assert "dl->payloadLen   = command.commandLen" in ch_command
    assert "memcpy(dl->payload, command.commandBytes, command.commandLen)" in ch_command
    assert "Gateway encodes and CH parses the same wire payload" in gw_server_doc
    assert "CH current parser does not consume TTL" not in gw_server_doc


def test_gld_unified_runtime_scaffolds_present():
    platformio = pathlib.Path("firmware/platformio.ini").read_text(encoding="utf-8")
    command_header = pathlib.Path("firmware/gld/include/GldCommandParser.h").read_text(encoding="utf-8")
    command_src = pathlib.Path("firmware/gld/src/GldCommandParser.cpp").read_text(encoding="utf-8")
    mode_header = pathlib.Path("firmware/gld/include/GldModeManager.h").read_text(encoding="utf-8")
    mode_src = pathlib.Path("firmware/gld/src/GldModeManager.cpp").read_text(encoding="utf-8")
    nulling_header = pathlib.Path("firmware/gld/include/GldNullingService.h").read_text(encoding="utf-8")
    nulling_src = pathlib.Path("firmware/gld/src/GldNullingService.cpp").read_text(encoding="utf-8")
    model_binding_header = pathlib.Path("firmware/gld/include/GldModelBinding.h").read_text(encoding="utf-8")
    model_binding_src = pathlib.Path("firmware/gld/src/GldModelBinding.cpp").read_text(encoding="utf-8")
    power_src = pathlib.Path("firmware/gld/src/GldPower.cpp").read_text(encoding="utf-8")
    unified_src = pathlib.Path("firmware/gld/src/GldUnifiedMain.cpp").read_text(encoding="utf-8")
    dataset_src = pathlib.Path("firmware/gld/src/GldDatasetMain.cpp").read_text(encoding="utf-8")
    radio_header = pathlib.Path("firmware/shared/include/RadioTransport.h").read_text(encoding="utf-8")
    config_header = pathlib.Path("firmware/shared/include/FirmwareConfig.h").read_text(encoding="utf-8")
    operator_index = pathlib.Path("apps/gld-operator/index.html").read_text(encoding="utf-8")
    # The operator frontend was rebuilt as native ES modules under js/ (see
    # apps/gld-operator/design.md); concatenate them so the assertions below
    # still verify the same literal contracts regardless of which module now
    # owns a given piece of logic.
    operator_app = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(pathlib.Path("apps/gld-operator/js").glob("*.js"))
    )
    operator_bridge = pathlib.Path("apps/gld-operator/bridge.py").read_text(encoding="utf-8")
    power_header = pathlib.Path("firmware/gld/include/GldPower.h").read_text(encoding="utf-8")
    board_pins = pathlib.Path("firmware/gld/include/BoardPins.h").read_text(encoding="utf-8")

    assert "[env:gld]" in platformio
    assert "[env:gldw]" not in platformio
    assert "board = esp32-s3-devkitc-1" in platformio
    assert "-DPGL_GLD_BOARD_PROFILE_WROOM_U1_N16R8=1" in platformio
    assert "+<gld/src/GldQcService.cpp>" in platformio
    assert "gld_unified_esp32s3" not in platformio
    assert "gld_unified_wroom_u1_n16r8_esp32s3" not in platformio
    assert "gld_unified_to_ch2_1_esp32s3" not in platformio
    assert "gld_inference_esp32s3" not in platformio
    assert "gld_dataset_esp32s3" not in platformio
    assert "gld_nulling_runtime_esp32s3" not in platformio
    assert "[env:ch]" in platformio
    assert "[env:chFieldtest]" in platformio
    assert "[env:gldRealField]" in platformio
    assert "[env:chRealField]" in platformio
    assert "[env:gwRealField]" in platformio
    assert "[env:gldRealTest]" in platformio
    assert "[env:chRealTest]" in platformio
    assert "[env:gwRealTest]" in platformio
    assert "[env:ch1]" not in platformio
    assert "[env:gw]" in platformio
    assert "ch_star_mesh_runtime_esp32s3" not in platformio
    assert "ch_layer1_1_esp32s3" not in platformio
    assert "ch_layer1_2_esp32s3" not in platformio
    assert "ch_layer2_1_esp32s3" not in platformio
    assert "gateway_mqtt_mesh_esp32s3" not in platformio
    assert "parseSerialCommand" in command_header
    assert "DEBUG_ON" in command_src
    assert "DEBUG_OFF" in command_src
    assert "APP_PING" in command_src
    assert "GET_INFO" in command_src
    assert "GET_STATUS" in command_src
    assert "GET_TELEMETRY" in command_src
    assert "RESTART" in command_src
    assert "RUN_BOOT_CHECK" in command_src
    assert "RUN_ADS_MCP_SWEEP" in command_src
    assert "SLEEP_NOW" in command_src
    assert "SET_CH_ADDRESS_JSON" in command_src
    assert "SET_SESSION_MCP_JSON" in command_src
    assert "CANCEL_FULLSCALE_SWEEP" in command_src
    assert "BIND_MODEL_TO_ACTIVE_NULLING_PROFILE" in command_src
    assert "GldSerialCommandType::Unknown" in command_src
    # Input is intentionally not echoed: JSON may contain provisioning secrets.
    # Host parser profiles exercise editing and require a read-only Stream API.
    assert "stream.read()" in command_src
    assert "stream.write(" not in command_src
    assert "stream.print(" not in command_src
    assert "--pos;" in command_src
    assert "GldSerialCommandType::AppPing" in command_src
    assert "GldSerialCommandType::GetInfo" in command_src
    assert "GldSerialCommandType::GetStatus" in command_src
    assert "GldSerialCommandType::GetTelemetry" in command_src
    assert "Unknown" in command_header
    assert "Restart" in command_header
    assert "RunBootCheck" in command_header
    assert "GetTelemetry" in command_header
    assert "RunAdsMcpSweep" in command_header
    assert "SleepNow" in command_header
    assert "ServiceHoldOff" in command_header
    assert "SetChAddressJson" in command_header
    assert "SetSessionMcpJson" in command_header
    assert "CancelFullScaleSweep" in command_header
    assert "BindModelToActiveNullingProfile" in command_header
    assert "GldSerialCommandType::Restart" in command_src
    assert "GldSerialCommandType::RunBootCheck" in command_src
    assert "GldSerialCommandType::RunAdsMcpSweep" in command_src
    assert "GldSerialCommandType::SleepNow" in command_src
    assert "SERVICE_HOLD_OFF" in command_src
    assert "parseCompactAlarmAck" in command_header
    assert "decoded.typeFlags == pgl::protocol::TYPE_ALARM_ACK_COMPACT" in command_src
    assert "decoded.srcId == expectedChId" in command_src
    assert "decoded.dstId == myNodeId" in command_src
    assert "decoded.seq == expectedSeq" in command_src
    assert "GLD_INFO_JSON" in unified_src
    assert "GLD_STATUS_JSON" in unified_src
    assert "onBindModelToActiveNullingProfile" in unified_src
    assert "MODEL_NULLING_BIND=OK" in unified_src
    assert "modelBindingLoaded" in unified_src
    assert "GldModelBinding" in model_binding_header
    assert "modelBindingFingerprint" in model_binding_header
    assert "saveModelBinding" in model_binding_src
    assert "loadModelBinding" in model_binding_src
    assert "GLD_CMD_ACK_JSON" in unified_src
    assert "restartFromSerialCommand" in unified_src
    assert 'emitCommandAck("RESTART", "ok", "restarting", true)' in unified_src
    assert "runBootCheckFromSerialCommand" in unified_src
    assert 'emitCommandAck("RUN_BOOT_CHECK", "ok", "running boot diagnostics", false)' in unified_src
    assert re.search(r"runBootHardwareDiagnostics\(power\.externalPower,\s*batteryPowerMode\)", unified_src)
    assert "RUN_BOOT_CHECK_DONE" in unified_src
    assert "void enableNonBatteryRuntimeSensorPower" in unified_src
    assert "bool recoverGld2RootI2cForPcf" in unified_src
    assert "Wire.end();" in unified_src
    assert "OUTPUT_OPEN_DRAIN" in unified_src
    assert "clearPulses < 9" in unified_src
    assert "GLD2_ROOT_I2C_RECOVERY source=%s sda=%d/%d scl=%d/%d pulses=%u tcaDisable=%u" in unified_src
    assert 'recoverGld2RootI2cForPcf("boot_i2c_probe")' in unified_src
    assert "rootI2cNotIdle=1 skipProbe=1" in unified_src
    assert "rootDevicesNoAck=1 skipFullScan=1" in unified_src
    assert "rootI2cReadyForMcpControl" in unified_src
    assert "BOOT_PROBE_MCP_CONTROL=skip reason=root_i2c_unavailable" in unified_src
    assert 'recoverGld2RootI2cForPcf("current_state_i2c_probe")' in unified_src
    assert "GLD2_CURRENT_I2C rootDevicesNoAck=1 skipRest=1" in unified_src
    assert 'strcmp(reason, "tca_boot_fail") == 0' in unified_src
    assert "BOOT_RECOVERY_DISABLED reason=%s action=keep_running" in unified_src
    assert "pcfRootAck=0 skipDriver=1" in unified_src
    assert "pcfReady = pcf8574.begin(Wire);" in unified_src
    assert "liveOutputs == pgl::gld::board::PCF8574_ALL_LOAD_SWITCHES_ON" in unified_src
    assert "GLD2_RUNTIME_SENSOR_POWER source=%s outputs=0x%02X write=%u read=%u enabled=%u attempts=%u" in unified_src
    assert 'caps["runBootCheck"] = true' in unified_src
    assert "runAdsMcpSweepFromSerialCommand" in unified_src
    assert 'emitCommandAck("RUN_ADS_MCP_SWEEP", "ok", "running ADS/MCP sweep", false)' in unified_src
    assert 'caps["adsMcpSweep"] = "RUN_ADS_MCP_SWEEP"' in unified_src
    assert "sleepNowFromSerialCommand" in unified_src
    assert 'emitCommandAck("SLEEP_NOW", "ok", "clearing power latch via CLR", false)' in unified_src
    assert 'caps["sleepNow"] = "SLEEP_NOW"' in unified_src
    assert "GLD_SERIAL_SLEEP_NOW power_off" in unified_src
    assert "pgl::gld::pulseGldPowerLatchClear();" in unified_src
    assert "pgl::gld::pulseGldTpl5010DoneThenPowerLatchClear();" in unified_src
    assert "GLD_BATTERY_SESSION_DONE power_off" in unified_src
    assert "GLD_BATTERY_SESSION_WAIT reason=%s delayMs=%lu" in unified_src
    assert "GLD_BATTERY_ALARM_TX_RETRY reason=%s" in unified_src
    assert "GLD_BATTERY_ALARM_PENDING_SAVE" in unified_src
    assert "GLD_BATTERY_ALARM_ACK_SUCCESS" in unified_src
    assert "GLD_BATTERY_CYCLE_ALARM_ACTIVE staying_awake" not in unified_src
    assert "if (batteryPowerMode && !TFBG_CONTINUOUS_BATTERY && !serviceHoldRequested) return;" in unified_src
    assert "const bool cfgLowNow = digitalRead(pgl::gld::board::PIN_USER_BUTTON) == LOW;" in unified_src
    assert re.search(r"serviceHoldActive \|\| batteryPersistenceFaultHold \|\|\s*cfgLowNow \|\| !cfgButtonRawHigh \|\| cfgButtonPressArmed", unified_src)
    assert "GLD_BATTERY_SESSION_POWER_OFF_ABORT" in unified_src
    assert "GLD_BATTERY_SENSOR_WARMUP_MS" in unified_src
    assert "runScan(true)" in unified_src
    assert "batteryValidSampleBatches < BATTERY_VALID_SAMPLE_BATCHES" in unified_src
    assert "BatterySessionState::CompleteHeld" in unified_src
    assert "GLD_SERVICE_HOLD_BLOCK_CLR" in unified_src
    assert "maintainServiceHoldButton();" in unified_src
    assert "pulseWdtKeepaliveNow();" in unified_src
    assert "readGldServiceHold" in mode_header
    assert "writeGldServiceHold" in mode_header
    assert "readGldPendingAlarm" in mode_header
    assert "writeGldPendingAlarm" in mode_header
    assert 'NVS_SERVICE_HOLD_KEY = "svc_hold"' in mode_src
    assert 'NVS_PENDING_ALARM_KEY = "pending_alarm"' in mode_src
    assert power_src.index("digitalWrite(pgl::gld::board::PIN_POWER_LATCH_CLR, HIGH);") < power_src.index("pinMode(pgl::gld::board::PIN_POWER_LATCH_CLR, OUTPUT);")
    assert "GLD_TPL5010_DONE_PULSE_US = 1000" in power_header
    assert "GLD_DONE_TO_CLR_DELAY_US = 500" in power_header
    assert "void pulseGldTpl5010DoneThenPowerLatchClear();" in power_header
    assert "delayMicroseconds(GLD_DONE_TO_CLR_DELAY_US)" in power_src
    assert "ADS_MCP_SWEEP_RESULT ch=%u sensor=%s ads=%u mux=%u " in unified_src
    assert "ADS_MCP_SWEEP_DETAIL ch=%u code0=%u code4000=%u" in unified_src
    assert "DIAG_SWEEP_DAC_CODE_HIGH = 4000" in unified_src
    assert "onUnknownSerialCommand" in unified_src
    assert '" command is unknown"' in unified_src
    assert "disableNetworkForOfflineMode(\"inference_mode\")" in unified_src
    assert "disableNetworkForOfflineMode(\"nulling_mode\")" in unified_src
    assert "MODE_BATTERY_ALLOWED_TEMP" in unified_src
    assert "MODE_BLOCKED reason=battery_mode_not_allowed" not in unified_src
    assert "maintainWdtKeepalive();" in unified_src
    assert "firmwareServiceTick();" in unified_src
    assert "BOOT_I2C_TIMEOUT_MS = 50" in unified_src
    assert "Wire.setTimeOut(BOOT_I2C_TIMEOUT_MS)" in unified_src
    assert "BOOT_MCP_TEST_EDGE_COUNT = 10" in unified_src
    assert "BOOT_MCP_TEST_LOW_START = pgl::gld::board::GLD_DAC_CODE_MIN" in unified_src
    assert "BOOT_MCP_TEST_HIGH_END = pgl::gld::board::GLD_DAC_CODE_MAX" in unified_src
    assert '"mux=%u addr=0x%02X addrMask=0x%02X write=%u-%u,%u-%u"' in unified_src
    assert '"write=1,10"' not in unified_src
    assert "BOOT_PROBE_ADS=start" in unified_src
    assert '"reason=%s DRDY=%d ST=0x%02X"' in unified_src
    assert "reason=%s drdy=%d pd=%d pu=%d misoPD=%d misoPU=%d cs=%d sync=%d status=0x%02X" in unified_src
    assert "BOOT_PROBE_I2C=done fullScan=%u allAddresses=%s allCount=%u tcaOk=%u pcfOk=%u mcpOkCount=%u/%u" in unified_src
    assert "mcpMask=0x%02X" in unified_src
    assert "void probeSelectedMcp4725" in unified_src
    assert "probeSelectedMcp4725(addresses, sizeof(addresses), count)" in unified_src
    assert "scanSelectedI2cBus" not in unified_src
    assert "BOOT_PROBE_MCP_CONTROL=done tested=%u dacReady=%u writeOkCount=%u/%u" in unified_src
    assert "writeMask=0x%02X" in unified_src
    assert "BootDiagnosticsResult runBootHardwareDiagnostics" in unified_src
    assert 'boot["adsReason"] = lastBootAdsReason' in unified_src
    assert 'boot.createNestedArray("mcpOk")' in unified_src
    assert 'boot.createNestedArray("mcpAddrMask")' in unified_src
    assert 'boot.createNestedArray("mcpControlOk")' in unified_src
    assert "scanMcpAddressMaskOnSelectedMux" in unified_src
    assert "probeInputPullLevels" in unified_src
    assert "runNullingService(ads, dac, nullingLogLine, firmwareServiceTick, nullingConfig, channelMask)" in unified_src
    assert "runNullingServiceWithMcpIsolation();" in unified_src
    assert "runNullingServiceWithMcpIsolation(retryMask);" in unified_src
    isolation = unified_src[unified_src.index("pgl::gld::GldNullingServiceResult runNullingServiceWithMcpIsolation("):]
    isolation = isolation[:isolation.index("\n}")]
    assert isolation.index("armNullingMcpIsolation()") < isolation.index("runNullingService(ads") < isolation.index("restoreNullingMcpIsolation()")
    assert "result.status = pgl::gld::GldNullingStatus::DacNotReady" in isolation
    assert 'caps["nullingConfig"] = "SET_NULLING_CONFIG_JSON thresholdV,minFinalV"' in unified_src
    assert "onSetNullingConfigJson" in unified_src
    assert "GldSerialCommandType::SetNullingConfigJson" in unified_src
    assert "onSetSessionMcpJson" in unified_src
    assert "GldSerialCommandType::SetSessionMcpJson" in unified_src
    assert 'caps["sessionMcp"] = "SET_SESSION_MCP_JSON channel,code (volatile inference-only)"' in unified_src
    assert 'doc.createNestedArray("runtimeMcpCode")' in unified_src
    assert "GLD_SESSION_MCP_APPLY=OK" in unified_src
    assert "session MCP applied; not saved" in unified_src
    assert "onCancelFullScaleSweep" in unified_src
    assert "fullScaleSweepCancelRequested" in unified_src
    assert "FULLSCALE_CANCELLED" in nulling_src
    assert "GldFullScaleSweepCancelFn" in nulling_header
    assert "SET_QC_RESULT_JSON" in command_src
    assert "GET_QC_STATUS" in command_src
    assert "GldSerialCommandType::SetQcResultJson" in command_src
    assert "GldSerialCommandType::GetQcStatus" in command_src
    assert "onSetQcResultJson" in unified_src
    assert "emitQcStatusJson" in unified_src
    assert "GLD_QC_STATUS_JSON" in unified_src
    assert 'caps["qcTracking"] = "SET_QC_RESULT_JSON channel,pass,timestamp / GET_QC_STATUS"' in unified_src
    assert "pgl::gld::saveQcProfile" in unified_src
    assert "pgl::gld::loadQcProfile" in unified_src
    assert "RUN_NULLING_SINGLE_JSON" in command_src
    assert "GldSerialCommandType::RunNullingSingleJson" in command_src
    assert "onRunNullingSingleJson" in unified_src
    assert "pgl::gld::runNullingServiceSingleChannel" in unified_src
    assert 'caps["nullingSingleChannel"] = "RUN_NULLING_SINGLE_JSON channel"' in unified_src
    assert "runNullingServiceSingleChannel" in nulling_header
    assert "SingleChannelFailed" in nulling_header
    assert "RESET_QC_RESULT_JSON" in command_src
    assert "RESET_QC_ALL" in command_src
    assert "GldSerialCommandType::ResetQcResultJson" in command_src
    assert "GldSerialCommandType::ResetQcAll" in command_src
    assert "onResetQcResultJson" in unified_src
    assert "onResetQcAll" in unified_src
    assert 'caps["qcReset"] = "RESET_QC_RESULT_JSON channel / RESET_QC_ALL"' in unified_src
    assert "lastWdtKeepaliveMs" in unified_src
    assert "maintainBatteryWakeLatch" not in unified_src
    assert "pulseBatteryWakeLatchNow" not in unified_src
    assert "batteryModeTick" not in unified_src
    assert "GLD_WDT_KEEPALIVE_INTERVAL_MS = 10000" in power_header
    assert "PGL_GLD_PIN_TPL5110_DONE 14" in board_pins
    assert "WiFi.mode(WIFI_OFF)" in unified_src
    assert "emitCommandAck(\"SET_MODE\", \"ok\", \"mode switch accepted\", true)" in unified_src
    assert "one-shot boot intent" in mode_header
    assert "prefs.begin(NVS_NS, false)" in mode_src
    assert "mode != GldMode::INFERENCE || val > static_cast<uint8_t>(GldMode::NULLING)" in mode_src
    assert re.search(r"putUCharChecked\(\s*prefs, NVS_MODE_KEY, static_cast<uint8_t>\(GldMode::INFERENCE\)\)", mode_src)
    assert "return consumed ? mode : GldMode::INFERENCE" in mode_src
    gld_config = pathlib.Path("firmware/config/GldConfig.h").read_text(encoding="utf-8")
    assert "#define GLD_SCAN_INTERVAL_MS      500" in gld_config
    assert "#define GLD_DATASET_MIN_SAMPLE_INTERVAL_MS 500" in gld_config
    assert "#define GLD_BATTERY_SENSOR_WARMUP_MS       30000" in gld_config
    assert "#define GLD_BATTERY_VALID_SAMPLE_BATCHES      10" in gld_config
    assert "#define GLD_BATTERY_ALARM_TX_ATTEMPTS          3" in gld_config
    assert "#define GLD_BATTERY_SESSION_DEADLINE_MS   120000" in gld_config
    assert "#define GLD_CFG_BUTTON_DEBOUNCE_MS            50" in gld_config
    node_match = re.search(r"#ifndef GLD_NODE_HEX\s+#define GLD_NODE_HEX\s+([0-9A-Fa-f]{4})", gld_config)
    ch_match = re.search(r"#ifndef GLD_CH_ID\s+#define GLD_CH_ID\s+(0x[0-9A-Fa-f]+)", gld_config)
    assert node_match and ch_match
    node_id, ch_id = int(node_match.group(1), 16), int(ch_match.group(1), 16)
    assert 0x1001 <= node_id <= 0xFEFF and 0x0010 <= ch_id <= 0x0FFF and node_id != ch_id
    assert "uint16_t chId = static_cast<uint16_t>(GLD_CH_ID)" in unified_src
    assert 'caps["serialChAddress"] = "SET_CH_ADDRESS_JSON chId"' in unified_src
    assert 'doc["targetChId"] = chIdHex' in unified_src
    assert "static StaticJsonDocument<1536> doc;" in unified_src
    assert "static StaticJsonDocument<4096> doc;" in unified_src
    assert "float loraFreqMHz = DEFAULT_STAR_FREQ_MHZ" in unified_src
    assert "uint8_t loraSf = DEFAULT_STAR_SF" in unified_src
    assert 'starLora["freqMHz"] = runtimeConfig.loraFreqMHz' in unified_src
    assert 'starLora["bwKHz"] = runtimeConfig.loraBwKHz' in unified_src
    assert 'starLora["sf"] = runtimeConfig.loraSf' in unified_src
    assert 'lora["txPowerDbm"] = runtimeConfig.loraTxPowerDbm' in unified_src
    assert 'caps["serialLoraConfig"] = "SET_LORA_CONFIG_JSON freqMHz,bwKHz,sf,cr,syncWord,txPowerDbm,preamble,tcxoVoltage,xtalVoltage"' in unified_src
    assert "SET_LORA_CONFIG_JSON " in command_src
    assert "GldSerialCommandType::SetLoraConfigJson" in unified_src
    assert "prefs.putFloat(\"loraFreq\", runtimeConfig.loraFreqMHz)" in unified_src
    assert "prefs.getFloat(\"loraFreq\", runtimeConfig.loraFreqMHz)" in unified_src
    assert "freqMHz must be 920.0..923.0 for STAR" in unified_src
    assert "GLD_LORA_CONFIG_SAVE=OK" in unified_src
    assert "GLD_STAR_CONFIG freqMHz=%.3f bwKHz=%.2f sf=%u" in unified_src
    assert "runtimeConfig.nodeId, runtimeConfig.chId" in unified_src
    assert "sampleIntervalMs = DATASET_MIN_SAMPLE_INTERVAL_MS" in unified_src
    assert "sampleIntervalMs = requestedSampleIntervalMs < DATASET_MIN_SAMPLE_INTERVAL_MS" in unified_src
    assert "bootHealth" in unified_src
    assert "sensorVoltage" in unified_src
    assert "sensorGain" in unified_src
    assert "featureOrder" in unified_src
    assert "const bool allValid = okChannels == pgl::gld::board::SENSOR_COUNT" in unified_src
    assert "latestTelemetryValid = allValid" in unified_src
    assert "latestTelemetryValid = validation.accepted" in unified_src
    assert "if (!validation.accepted)" in unified_src
    assert "allValid ? 1 : 0" in unified_src
    assert "const bool inferencePreconditions = allValid && primed && mlReady &&" in unified_src
    assert "nullingProfileApplied && modelProfileReady && runtimeDacVerificationReady()" in unified_src
    assert "if (inferencePreconditions)" in unified_src
    assert "lastGld1InferenceReadiness.executionSucceeded = runInference(mavVoltage)" in unified_src
    assert "lastLoraTxState = txState" in unified_src
    assert "DATASET_QUEUE_CAPACITY = 16" in unified_src
    assert "DATASET_QUEUE_CAPACITY = 16" in dataset_src
    assert "DATASET_QUEUE_ENQUEUE" in unified_src
    assert "DATASET_QUEUE_RETRY" in unified_src
    assert "queuePending" in unified_src
    assert "queue_pending" in dataset_src
    assert "publishDatasetPayload(payload, datasetSeq, false)" in unified_src
    assert "publishDatasetPayload(payload, datasetSeq, false)" in dataset_src
    assert 'doc.createNestedArray("sensor_status")' in unified_src
    assert 'doc.createNestedArray("sensor_status")' in dataset_src
    assert "statusArr.add(static_cast<uint8_t>(readings[ch].status))" in unified_src
    assert "statusArr.add(static_cast<uint8_t>(readings[ch].status))" in dataset_src
    assert "for (size_t ch = 0; ch < pgl::gld::GLD_DATASET_FEATURE_COUNT; ++ch)" in unified_src
    assert "flushDatasetQueue();" in unified_src
    assert "flushDatasetQueue();" in dataset_src
    assert "ADS_RECOVERY_ATTEMPT" in unified_src
    assert "ADS_RECOVERY_ATTEMPT" in dataset_src
    assert "mqttReconnectCount" in unified_src
    assert "mqttReconnectCount" in dataset_src
    assert 'recovery["adsRecoveryCount"] = adsRecoveryCount' in unified_src
    assert "BOOT_RECOVERY_DELAY_MS = 60000" in unified_src
    assert "BOOT_RECOVERY_MAX_RESTARTS = 1" in unified_src
    assert "BOOT_RECOVERY_ARM reason=%s delayMs=%lu" in unified_src
    assert "BOOT_RECOVERY_RETRY target=ADS1256" in unified_src
    assert "BOOT_RECOVERY_RESTART_SUPPRESSED" in unified_src
    assert "maintainBootReportRecovery();" in unified_src
    assert "if (bootRecoveryDelayActive()) return;" in unified_src
    assert "runtimeConfig.nodeId = nodeIdFromDeviceId(runtimeConfig.deviceId, DEFAULT_NODE_ID)" in unified_src
    assert "nodeId must match deviceId; omit nodeId unless it is identical" in unified_src
    assert 'data-command="RUN_BOOT_CHECK"' in operator_index
    assert 'id="sampleIntervalMs" type="number" min="500" step="50" value="500"' in operator_index
    assert 'id="loraFreqMHz" type="number" min="920" max="923"' in operator_index
    assert 'id="applyLoraConfigBtn"' in operator_index
    assert re.search(r'js/main\.js\?v=[^"]+', operator_index)
    assert "js/main.js?v=20260715-1900" not in operator_index
    assert "js/main.js?v=20260715-manifold-1" not in operator_index
    # The exact cache-buster changes between releases; require the versioned
    # module entry above and verify that its source remains present.
    assert pathlib.Path("apps/gld-operator/js/main.js").is_file()
    assert 'command === "GET_STATUS" || command === "RUN_BOOT_CHECK"' in operator_app
    assert 'command === "GET_TELEMETRY"' in operator_app
    assert "SET_LORA_CONFIG_JSON" in operator_app
    assert "export async function applyLoraConfig()" in operator_app
    assert "syncLoraConfigFields" in operator_app
    assert "SENSOR_MUX_CHANNELS = [7, 6, 5, 0, 1, 2, 3, 4]" in operator_app
    assert "function setBootProbe(key, patch)" in operator_app
    assert "state.bootDiagnostics.probes[key] = {\n    key," in operator_app
    assert "DATASET_RUNTIME_READY_TIMEOUT_MS = 40000" in operator_app
    assert "waitForDatasetRuntimeReady" in operator_app
    assert "MQTT_CONNECT_RESULT=OK" in operator_app
    assert "function publishMqttModeFallback(command, reason)" in operator_app
    assert 'command: "SET_MODE",' in operator_app
    assert 'knownMode === "dataset" || (mode === "inference"' in operator_app
    assert "MQTT_SET_MODE_SENT mode=" in operator_app
    assert "GLD acknowledged MQTT SET_MODE" in operator_app
    assert "DATASET_QUEUE_" in operator_app
    assert "Queue full, dropped seq" in operator_app
    assert 'if command == "START_DATASET":\n        dataset_monitor.start(payload)\n        topic = f"{topic_root}/{device_id}/dataset"' in operator_bridge
    assert 'topic = f"{topic_root}/{device_id}/cmd"' in operator_bridge
    assert 'dataset_payload = {"cmd": "SET_MODE", "mode": mode}' in operator_bridge
    assert 'self.send_header("Cache-Control", "no-store")' in operator_bridge
    assert "SET_NULLING_CONFIG_JSON" in operator_app
    assert 'id="applyNullingConfigBtn"' in operator_index
    assert 'id="nullingThresholdV"' in operator_index
    assert 'id="nullingMinFinalV"' in operator_index
    assert "MSG_NODE_DOWNLINK" in command_src
    assert "GLD_SECURITY_NOT_PROVISIONED" in unified_src
    assert "aesKeyHex" in unified_src
    assert "#define GLD_ALLOW_SELFTEST_AES_FALLBACK 0" in gld_config
    assert "#if GLD_ALLOW_SELFTEST_AES_FALLBACK && !defined(PGL_GLD_FIELDTEST_SELFTEST_BUILD)" in gld_config
    assert '#error "GLD public-vector AES fallback requires an explicit nonproduction field-test build"' in gld_config
    assert "CMD_SET_MODE_AUTHENTICATED = 0x81" in command_src
    crypto_header = pathlib.Path("firmware/shared/include/GldCrypto.h").read_text(encoding="utf-8")
    crypto_src = pathlib.Path("firmware/shared/src/GldCrypto.cpp").read_text(encoding="utf-8")
    assert "computeAesCmac128" in crypto_header
    assert "mbedtls_aes_crypt_ecb" in crypto_src
    assert "computeAesCmac128(aesKey, macInput" in command_src
    assert "commandIdIsNewer" in command_src
    assert "runtimeConfig.lastDownlinkCommandId" in unified_src
    assert "gldModeFromString" in mode_header
    assert 'strcmp(str, "running")' in mode_src
    assert "runNullingService" in nulling_header
    assert "saveCompleteNullingProfile" in unified_src
    assert "NULLING_RUNTIME_RESULT=PARTIAL_RETRY" in unified_src
    assert "NULLING_AUTO_MODE_SWITCH target=running mode=inference" in unified_src
    assert "RadioTransport" in radio_header
    assert "RadioTxPacket" in radio_header
    assert "AesKeyConfig" in config_header

    alarm, _, alarm_frame = build_gld_frame(GLD_GAS_LPG, 30, 3700, 0x90, external_power=False)
    assert alarm
    retry_snapshot = bytes(alarm_frame)
    assert retry_snapshot == alarm_frame
    assert decode_app_frame(retry_snapshot)["seq"] == 0x90


def test_gld_protocol_reference_matches_active_firmware():
    protocol_header = pathlib.Path("firmware/shared/include/ProtocolConstants.h").read_text(encoding="utf-8")
    unified_src = pathlib.Path("firmware/gld/src/GldUnifiedMain.cpp").read_text(encoding="utf-8")
    protocol_ref = pathlib.Path("Pertamina_GLD_Protocol_Reference.md").read_text(encoding="utf-8")
    final_design = pathlib.Path("docs/design/gld/final_design.md").read_text(encoding="utf-8")
    payload_contract = pathlib.Path("docs/design/gld-ch/payload-contract.draft.md").read_text(encoding="utf-8")

    assert "GLD_GAS_METHANE = 2" in protocol_header
    assert "GLD_GAS_PROPANE = 3" in protocol_header
    assert "GLD_GAS_BUTANE = 4" in protocol_header
    assert "| 2 | 2 | methane |" in final_design
    assert "| 3 | 3 | propane |" in final_design
    assert "| 4 | 4 | butane |" in final_design
    assert "| 2 | methane |" in payload_contract
    assert "| 3 | propane |" in payload_contract
    assert "| 4 | butane |" in payload_contract

    assert "GLD_LEL_THRESHOLD_PERCENT = 30" in protocol_header
    assert "confidence klasifikasi tidak dibandingkan" in protocol_ref
    assert "ATEX Dataset Workflow memakai threshold 0" in protocol_ref
    assert "builder unified GLD1 dan GLD2 memakai threshold 1" in protocol_ref
    assert "GLD2/GLD3/GLD ATEX" not in protocol_ref
    assert "kondisi ini terpisah" in protocol_ref.lower()
    assert "ATEX Dataset Workflow build it uses threshold 0" in final_design
    assert "confidence >= 40" not in protocol_ref
    assert "confidence ≥ 40" not in protocol_ref

    # GLD1 drives GPIO48 HIGH during alarm. GLD2/3/ATEX use the separate
    # boost-first path; legacy fallback outputs are active-low.
    assert "ACTIVE_LOW_OUTPUT_ON = LOW" in unified_src
    assert "ACTIVE_LOW_OUTPUT_OFF = HIGH" in unified_src
    assert "#if PGL_GLD_BOARD_PROFILE_GLD2" in unified_src
    alarm_driver_start = unified_src.rindex("void drivePhysicalAlarmOutputs(bool enabled) {")
    alarm_driver = unified_src[
        alarm_driver_start:
        unified_src.index("void driveAlarmOutputs(bool inferenceAlarm) {", alarm_driver_start)
    ]
    assert alarm_driver.index("PIN_ALARM_ENABLE_BOOST, HIGH") < alarm_driver.index("PIN_ALARM_LAMP, HIGH")
    assert alarm_driver.index("PIN_ALARM_LAMP, LOW") < alarm_driver.index("PIN_ALARM_ENABLE_BOOST, LOW")
    assert "setGld1AlarmOutput(enabled)" in alarm_driver
    assert "serviceAlarmOutputPattern()" not in unified_src
    assert "enabled ? ACTIVE_LOW_OUTPUT_ON : ACTIVE_LOW_OUTPUT_OFF" in alarm_driver
    board_pins = pathlib.Path("firmware/gld/include/BoardPins.h").read_text(encoding="utf-8")
    assert "#define PGL_GLD_PIN_ALARM_LAMP 48" in board_pins
    gld1_start = unified_src.index("void setGld1AlarmOutput(bool alarmActive) {")
    gld1_end = unified_src.index("void beginGld1AlarmOutput()", gld1_start)
    gld1_alarm = unified_src[gld1_start:gld1_end]
    assert "PIN_ALARM_LAMP, alarmActive ? HIGH : LOW" in gld1_alarm
    assert "GPIO48 LOW in" in final_design and "HIGH continuously during alarm" in final_design
    assert "previous GPIO41/ULN2003 pull-up description" in final_design
    assert "not a measured output" in final_design
    assert "GPIO48 HIGH selama alarm dan LOW saat normal" in protocol_ref
    assert "profil fallback lama, bukan GLD1 atau ATEX" in protocol_ref
    # The executable GLD1/GLD2 truth table uses production function bodies and
    # fake GPIO: firmware/gld/tests/test_pullup_output.py (run separately).


def test_current_design_docs_mirror_live_source_contracts():
    current_mirror_docs = [
        pathlib.Path("docs/design/README.md"),
        pathlib.Path("docs/design/gld/final_design.md"),
        pathlib.Path("docs/design/gld/design.current-firmware.draft.md"),
        pathlib.Path("docs/design/ch/final_design.md"),
        pathlib.Path("docs/design/gld-ch/payload-contract.draft.md"),
        pathlib.Path("docs/design/ch-ch/design.md"),
        pathlib.Path("docs/design/ch-ch/final_design.md"),
        pathlib.Path("docs/design/ch-gw/design.md"),
        pathlib.Path("docs/design/ch-gw/final_design.md"),
        pathlib.Path("docs/design/gw/design.md"),
        pathlib.Path("docs/design/gw/final_design.md"),
        pathlib.Path("docs/design/gw-server/design.md"),
        pathlib.Path("docs/design/gw-server/final_design.md"),
        pathlib.Path("docs/design/server/design.md"),
        pathlib.Path("docs/design/server/final_design.md"),
    ]
    for path in current_mirror_docs:
        text = path.read_text(encoding="utf-8")
        assert "Status: current source mirror, 2026-06-29." in text, path
        assert "2026-06-26" not in text, path

    firmware_readme = pathlib.Path("firmware/README.md").read_text(encoding="utf-8")
    assert "Status: current source map, 2026-06-29." in firmware_readme

    for name in ("ch-ch", "ch-gw", "gw", "gw-server", "server"):
        design = pathlib.Path(f"docs/design/{name}/design.md").read_text(encoding="utf-8")
        final = pathlib.Path(f"docs/design/{name}/final_design.md").read_text(encoding="utf-8")
        assert design == final, name

    gld_doc = pathlib.Path("docs/design/gld/final_design.md").read_text(encoding="utf-8")
    gld_current_draft = pathlib.Path("docs/design/gld/design.current-firmware.draft.md").read_text(encoding="utf-8")
    ch_doc = pathlib.Path("docs/design/ch/final_design.md").read_text(encoding="utf-8")
    payload_doc = pathlib.Path("docs/design/gld-ch/payload-contract.draft.md").read_text(encoding="utf-8")
    ch_ch_doc = pathlib.Path("docs/design/ch-ch/design.md").read_text(encoding="utf-8")
    ch_gw_doc = pathlib.Path("docs/design/ch-gw/design.md").read_text(encoding="utf-8")
    gw_doc = pathlib.Path("docs/design/gw/design.md").read_text(encoding="utf-8")
    gw_server_doc = pathlib.Path("docs/design/gw-server/design.md").read_text(encoding="utf-8")
    server_doc = pathlib.Path("docs/design/server/design.md").read_text(encoding="utf-8")
    command_header = pathlib.Path("firmware/gld/include/GldCommandParser.h").read_text(encoding="utf-8")

    # Design docs record a firmware version snapshot. The source header is the
    # source of truth, so each doc row must be well-formed and must never claim a
    # version newer than the live source (a lagging doc is stale, a leading one is wrong).
    def _version_tuple(text):
        return tuple(int(part) for part in text.split("."))

    version_header = pathlib.Path("firmware/shared/include/FirmwareVersion.h").read_text(encoding="utf-8")
    for doc_text, constant in ((gld_doc, "GLD_FIRMWARE_VERSION"),
                               (ch_doc, "CH_FIRMWARE_VERSION"),
                               (gw_doc, "GATEWAY_FIRMWARE_VERSION")):
        source_version = re.search(r'\b' + constant + r'\s*=\s*"(\d+\.\d+\.\d+)"', version_header)
        assert source_version is not None, constant
        doc_version = re.search(r"\| firmware version \| `(\d+\.\d+\.\d+)` \|", doc_text)
        assert doc_version is not None, constant
        assert _version_tuple(doc_version.group(1)) <= _version_tuple(source_version.group(1)), (
            constant, doc_version.group(1), source_version.group(1))

    assert "`gld`" in gld_doc
    assert "`gldw`" not in gld_doc
    assert "GLDW / ESP32-S3-WROOM-1U-N16R8" in gld_doc
    assert "`ch`" in ch_doc
    assert "`chFieldtest`" in ch_doc
    assert "`gw`" in gw_doc
    old_env_names = (
        "gld_unified_esp32s3",
        "gld_unified_wroom_u1_n16r8_esp32s3",
        "ch_star_mesh_runtime_esp32s3",
        "ch_layer1_1_esp32s3",
        "ch_layer1_2_esp32s3",
        "ch_layer2_1_esp32s3",
        "gateway_mqtt_mesh_esp32s3",
    )
    for text in (firmware_readme, gld_doc, gld_current_draft, ch_doc, gw_doc):
        for old_env_name in old_env_names:
            assert old_env_name not in text
    assert "final_design.md" not in gld_current_draft
    assert "`docs/design/gld/design.md` dan firmware GLD saat ini" in gld_current_draft

    assert "MSG_GLD_DOWNLINK_CMD" not in command_header
    for text in (gld_doc, payload_doc):
        assert "MSG_NODE_DOWNLINK" in text
        assert "MSG_GLD_DOWNLINK_CMD" not in text

    assert "| Frequency | 920.0 MHz |" in gld_doc
    assert "| MESH | 921.0 MHz | 125 kHz | 9 | 4/5 | `0x34` | 17 dBm | 8 | 2 MHz |" in ch_doc
    assert "| Frequency | 921.0 MHz |" in gw_doc

    assert "confirm count | 10" in gld_doc
    assert "minimum delta threshold (default, configurable) | `0.00001 V`" in gld_doc
    assert "baseline threshold ratio | `0.5`" in gld_doc
    assert "minimum final voltage (legacy config/status field) | `0.0 V`" in gld_doc
    assert "SET_NULLING_CONFIG_JSON" in gld_doc
    assert "inference`/`running` and `nulling` call the offline-mode guard" in gld_doc
    assert "| 3 | MQ5 | 3 | 0 | 3 |" in gld_doc
    assert "| 7 | MQ2 | 7 | 4 | 7 |" in gld_doc
    assert "`{0, 1, 2, 3, 4, 5, 6, 7}`" in gld_doc
    assert "`{7, 6, 5, 0, 1, 2, 3, 4}`" in gld_doc
    assert "`gas-leak-detector/F001/dataset/data`" in gld_doc
    assert "`sensor_voltage`" in gld_doc
    assert "`sensor_gain`" in gld_doc
    assert "`feature_order`" in gld_doc

    assert "requestId:uint16BE + hopList:uint16BE[]" in ch_ch_doc
    assert "| payload | `requestId:uint16BE + hopList:uint16BE[]` |" in ch_gw_doc
    assert "nodeId(2) + commandId(2) + ttlSec(2) + commandLen(1) + commandBytes" in ch_gw_doc
    assert "nodeId(2) + commandId(2) + commandLen(1) + commandBytes" not in ch_gw_doc
    assert "Gateway encodes and CH parses the same wire payload" in gw_server_doc
    assert "Gateway wire payload includes TTL. CH current parser does not consume TTL." not in gw_server_doc

    assert "`gld/gateway/cmd/pull`" in gw_doc
    assert "`gld/gateway/cmd/node`" in gw_doc
    assert "`gld/server/cmd/node`" in gw_server_doc
    assert "`gld/gateway/topology`" in server_doc
    assert "`PGL_TOPOLOGY_PARENT_TTL_MS` | 900000" in server_doc
    assert "The dataset flow expects the current GLD unified JSON field names `sensor_voltage`, `sensor_gain`, `feature_order`, `device_id`, `node_id`, `timestamp_ms`, `label`, and `nulling_profile_id`." in server_doc


def test_ch_rejects_invalid_gld_uplink_semantics():
    payload = bytes(GLD_ENCRYPTED_PAYLOAD_SIZE)
    not_sensor = encode_app_frame(MSG_CLUSTER_DATA_RESPONSE, 0xF001, 0x0001, 0x01, payload)
    assert decode_app_frame(not_sensor)["type_flags"] & 0x3F != MSG_SENSOR_DATA

    invalid_flags = encode_app_frame(MSG_SENSOR_DATA | 0x20, 0xF001, 0x0001, 0x01, payload)
    assert decode_app_frame(invalid_flags)["type_flags"] not in {
        TYPE_GLD_NORMAL_BATTERY,
        TYPE_GLD_ALARM_BATTERY,
        TYPE_GLD_NORMAL_EXTERNAL,
        TYPE_GLD_ALARM_EXTERNAL,
    }


def test_cpp_guard_scaffolds_are_present():
    builder_header = pathlib.Path("firmware/gld/include/GldFrameBuilder.h").read_text(encoding="utf-8")
    builder_src = pathlib.Path("firmware/gld/src/GldFrameBuilder.cpp").read_text(encoding="utf-8")
    ch_header = pathlib.Path("firmware/ch/include/ChUplink.h").read_text(encoding="utf-8")
    ch_src = pathlib.Path("firmware/ch/src/ChUplink.cpp").read_text(encoding="utf-8")
    cache_header = pathlib.Path("firmware/ch/include/NodeCache.h").read_text(encoding="utf-8")
    response_src = pathlib.Path("firmware/ch/src/ClusterResponse.cpp").read_text(encoding="utf-8")
    alarm_queue_header = pathlib.Path("firmware/ch/include/AlarmQueue.h").read_text(encoding="utf-8")
    tx_queue_header = pathlib.Path("firmware/ch/include/ChTxQueue.h").read_text(encoding="utf-8")
    runtime_src = pathlib.Path("firmware/ch/src/ChRuntime.cpp").read_text(encoding="utf-8")
    ch_runtime_main = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    gw_runtime_main = pathlib.Path("firmware/gateway/src/GatewayMqttMeshMain.cpp").read_text(encoding="utf-8")
    gw_config = pathlib.Path("firmware/config/GwConfig.h").read_text(encoding="utf-8")

    assert "InvalidInput" in builder_header
    assert "clearBuiltFrame(out)" in builder_src
    assert "isValidInput(input)" in builder_src
    assert "buildCompactAlarmAck" in ch_header
    assert "TYPE_ALARM_ACK_COMPACT" in ch_src
    assert "currentSeq" in cache_header
    assert "sentSeq" in cache_header
    assert "buildClusterDataResponsePayload" in response_src
    assert "buildSingleRecordSensorPushFrame" in response_src
    assert "enqueueAlarmIfAbsent" in alarm_queue_header
    assert "markChTxItemSentInCache" in tx_queue_header
    assert "processGldStarFrame" in runtime_src
    assert "handleServerPullRequestFrame" in runtime_src
    assert "AlarmQueueFull" in runtime_src
    assert "CH_ALARM_ACK_RETRY" in ch_runtime_main
    assert "CH_ALARM_ACK_GIVEUP" in ch_runtime_main
    assert "ALARM_RETRY_MAX" in ch_runtime_main
    assert "GW_MQTT_QUEUE_ENQUEUE" in gw_runtime_main
    assert "GW_MQTT_QUEUE_DRAIN" in gw_runtime_main
    assert "MQTT_UPLINK_QUEUE_CAPACITY" in gw_config


def test_ch_runtime_rejects_foreign_star_destination_before_cache_or_actions():
    runtime_header = pathlib.Path("firmware/ch/include/ChRuntime.h").read_text(encoding="utf-8")
    runtime_src = pathlib.Path("firmware/ch/src/ChRuntime.cpp").read_text(encoding="utf-8")
    runtime_main = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    simulation = pathlib.Path("firmware/tests/simulation/host_protocol_sim.cpp").read_text(encoding="utf-8")

    assert "DestinationMismatch" in runtime_header
    destination_guard = "if (uplink.chId != config.chId)"
    assert destination_guard in runtime_src
    assert runtime_src.index(destination_guard) < runtime_src.index("snapshotNodeCacheEntry(", runtime_src.index("processGldStarFrame("))
    assert 'startStarReceive("after-star-reject")' in runtime_main
    assert "status != pgl::ch::ChRuntimeStatus::Ok" in runtime_main
    assert "CH_STAR_REJECT status=%s src=0x%04X dst=0x%04X local=0x%04X" in runtime_main
    assert "CH-B rejects a valid GLD frame addressed to CH-A" in simulation
    assert "Foreign-destination frame produces no ACK or relay action" in simulation


def test_nodered_replay_policy_uses_authenticated_record_identity_not_sequence_order():
    decoder = pathlib.Path("server/nodered/functions/pertamina-gld-decode.js").read_text(encoding="utf-8")

    assert "REPLAY_STATE_VERSION = 2" in decoder
    assert 'createHash("sha256")' in decoder
    assert "event.keyId}:${event.nonceHex}" in decoder
    assert "exact-encrypted-record-replay" in decoder
    assert "aes-gcm-nonce-reuse" in decoder
    assert "new-record-same-sequence" in decoder
    assert "new-record-lower-sequence-or-restart" in decoder
    assert "stale-sequence" not in decoder
    assert "duplicate-sequence" not in decoder


def test_invalid_payload_len_rejected_by_contract():
    assert GLD_ENCRYPTED_PAYLOAD_SIZE <= STAR_MAX_PAYLOAD
    assert 65 > STAR_MAX_PAYLOAD


def test_version_constants_format():
    # Validate the current contract, not a historical release number.
    sources = {
        pathlib.Path("firmware/shared/include/FirmwareVersion.h"): (
            "GLD_FIRMWARE_VERSION", "CH_FIRMWARE_VERSION", "GATEWAY_FIRMWARE_VERSION",
            "PROTOCOL_VERSION", "CONFIG_SCHEMA_VERSION",
        ),
        pathlib.Path("firmware/gld/include/Gld1FirmwareVersion.h"): ("GLD1_FIRMWARE_VERSION",),
    }
    for path, names in sources.items():
        header = path.read_text(encoding="utf-8")
        for name in names:
            values = re.findall(r'\b' + re.escape(name) + r'\s*=\s*"([^"]+)"', header)
            assert len(values) == 1, (path, name, values)
            assert re.fullmatch(r"\d+\.\d+\.\d+", values[0]), (name, values[0])


def test_gld_operator_firmware_package_generator_present():
    # Exercise the production package entry point with a fake PlatformIO build;
    # all inputs, binaries and outputs stay in a temporary directory.
    import argparse
    import hashlib
    import importlib.util
    import json
    import tempfile
    from unittest import mock

    path = pathlib.Path("firmware/tools/package_firmware_release.py")
    spec = importlib.util.spec_from_file_location("package_release_contract", path)
    assert spec is not None and spec.loader is not None
    package = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    with tempfile.TemporaryDirectory() as temp:
        root = pathlib.Path(temp)
        project = root / "project"
        header = project / "shared/include/FirmwareVersion.h"
        header.parent.mkdir(parents=True)
        header.write_text('constexpr const char* GLD_FIRMWARE_VERSION = "1.2.3";\n'
                          'constexpr const char* PROTOCOL_VERSION = "2.3.4";\n'
                          'constexpr const char* CONFIG_SCHEMA_VERSION = "3.4.5";\n', encoding="utf-8")
        (project / "platformio.ini").write_text("[platformio]\n", encoding="utf-8")
        output = root / "out"
        build = project / ".pio/build/gld"
        args = argparse.Namespace(project_dir=str(project), env="gld", device_id="f011",
            board_profile="Board 1", chip="esp32s3", baud=460800, version=None,
            platformio_exe=None, output_dir=str(output), package_name="release")
        binaries = {name: ("fake-" + name).encode() for name, _ in package.DEFAULT_FLASH_FILES}
        commands = []
        missing = set()
        def fake_run(command, cwd):
            commands.append((command, cwd))
            if command[-1] != "clean":
                build.mkdir(parents=True, exist_ok=True)
                for name, data in binaries.items():
                    if name not in missing:
                        (build / name).write_bytes(data)
            return "OK"
        with mock.patch.object(package, "parse_args", return_value=args), \
             mock.patch.object(package, "git_source_identity", return_value=("a" * 40, "clean")), \
             mock.patch.object(package, "find_platformio_executable", return_value=pathlib.Path("fake-pio")), \
             mock.patch.object(package, "platformio_core_version", return_value="6.1.0"), \
             mock.patch.object(package, "run_checked", side_effect=fake_run):
            assert package.main() == 0
            assert commands == [(["fake-pio", "run", "-e", "gld", "-t", "clean"], project),
                                (["fake-pio", "run", "-e", "gld"], project)]
            manifest_path = output / "release/manifest.json"
            manifest_bytes = manifest_path.read_bytes()
            manifest = json.loads(manifest_bytes)
            assert manifest["packageType"] == "pertamina-gld-prebuilt-firmware"
            assert manifest["schemaVersion"] == 2
            assert manifest["deviceId"] == "F011"
            assert manifest["boardProfile"] == "Board 1"
            assert manifest["environment"] == "gld"
            assert (manifest["firmwareVersion"], manifest["protocolVersion"], manifest["configSchemaVersion"]) == ("1.2.3", "2.3.4", "3.4.5")
            assert manifest["source"]["gitCommit"] == "a" * 40
            assert manifest["source"]["gitTreeState"] == "clean"
            assert manifest["source"]["buildCommand"] == "pio run -e gld -t clean && pio run -e gld"
            assert manifest["source"]["platformioIniSha256"] == hashlib.sha256((project / "platformio.ini").read_bytes()).hexdigest()
            assert (output / "release/manifest.sha256").read_text().split()[0] == hashlib.sha256(manifest_bytes).hexdigest()
            expected_offsets = {"bootloader.bin": "0x00000000", "partitions.bin": "0x00008000", "boot_app0.bin": "0x0000E000", "firmware.bin": "0x00010000"}
            assert {item["path"] for item in manifest["flashFiles"]} == set(binaries)
            for item in manifest["flashFiles"]:
                data = binaries[item["path"]]
                assert (output / "release" / item["path"]).read_bytes() == data
                assert item["offset"] == expected_offsets[item["path"]]
                assert item["size"] == len(data)
                assert item["sha256"] == hashlib.sha256(data).hexdigest()
            assert manifest["flashSetSha256"] == package.flash_set_sha256(manifest["flashFiles"])
            # A missing build output fails closed and removes the partial package.
            args.package_name = "missing"
            missing.add("firmware.bin")
            (build / "firmware.bin").unlink()
            try:
                package.main()
                assert False, "missing firmware was accepted"
            except FileNotFoundError:
                pass
            assert not (output / "missing").exists()
            # A pre-existing release is never overwritten.
            args.package_name = "release"
            try:
                package.main()
                assert False, "existing package was overwritten"
            except FileExistsError:
                pass
            assert manifest_path.read_bytes() == manifest_bytes


def test_gld_sensor_selftest_scaffold_present():
    platformio = pathlib.Path("firmware/bench/platformio.ini").read_text(encoding="utf-8")
    board_pins = pathlib.Path("firmware/gld/include/BoardPins.h").read_text(encoding="utf-8")
    sensor_main = pathlib.Path("firmware/gld/src/GldSensorSelfTestMain.cpp").read_text(encoding="utf-8")
    ads_reader = pathlib.Path("firmware/gld/src/GldAds1256Reader.cpp").read_text(encoding="utf-8")
    moving_average = pathlib.Path("firmware/gld/src/GldMovingAverage.cpp").read_text(encoding="utf-8")
    power = pathlib.Path("firmware/gld/src/GldPower.cpp").read_text(encoding="utf-8")

    assert "[env:gld_sensor_selftest_esp32s3]" in platformio
    assert "#define PGL_GLD_PIN_SPI_SCK 12" in board_pins
    assert "constexpr int PIN_SPI_SCK = PGL_GLD_PIN_SPI_SCK" in board_pins
    assert "#define PGL_GLD_PIN_ADS1256_CS 47" in board_pins
    assert "constexpr int PIN_ADS1256_CS = PGL_GLD_PIN_ADS1256_CS" in board_pins
    assert "#define PGL_GLD_PIN_BATTERY_VOLTAGE 4" in board_pins
    assert "constexpr int PIN_BATTERY_VOLTAGE = PGL_GLD_PIN_BATTERY_VOLTAGE" in board_pins
    assert '"MQ8", "MQ135", "MQ3", "MQ5", "MQ4", "MQ7", "MQ6", "MQ2"' in board_pins
    assert "SENSOR_SELFTEST_RESULT=" in sensor_main
    assert "SENSOR_SELFTEST_MIN_SCANS = 5" in sensor_main
    assert "SENSOR_SELFTEST_MAX_SCANS = 12" in sensor_main
    assert "SENSOR_SELFTEST_PASS_SCAN" in sensor_main
    assert "SENSOR_SELFTEST_FAIL_SCAN" in sensor_main
    assert "scanCount == 1" not in sensor_main
    assert "POWER_SELFTEST_RESULT=PASS" in sensor_main
    assert "externalPower=%u" in sensor_main
    assert "pg24=%u" in sensor_main
    assert "powerMode=%s" in sensor_main
    assert "LORA_SELFTEST_RESULT=PASS" in sensor_main
    assert "LORA_SELFTEST_RESULT=FAIL" in sensor_main
    assert "LORA_BEGIN_TCXO16_STATE" in sensor_main
    assert "LORA_BEGIN_XTAL_STATE" in sensor_main
    assert "LORA_BEGIN_STATE" in sensor_main
    assert "LORA_STANDBY_STATE" in sensor_main
    assert "#include <RadioLib.h>" in sensor_main
    assert "new Module" in sensor_main
    assert "new SX1262" in sensor_main
    assert "loraRadio->begin" in sensor_main
    assert "loraRadio->standby" in sensor_main
    assert "transmit(" not in sensor_main
    assert "SENSOR_DATA" not in sensor_main
    assert "MSG_SENSOR_DATA" not in sensor_main
    assert "PIN_LORA_TXEN" in sensor_main
    assert "PIN_ALARM_LAMP" in sensor_main
    assert "PIN_BUZZER" in sensor_main
    assert "ADS_BEGIN_RESULT=" in sensor_main
    assert "ADS_DRDY_BEFORE_BEGIN" in sensor_main
    assert "ADS_DRDY_AFTER_BEGIN" in sensor_main
    assert "ADS_MUX_REG" in sensor_main
    assert "ADS_DRATE_REG" in sensor_main
    assert "status=%s" in sensor_main
    assert "gldAds1256StatusName" in sensor_main
    assert "SENSOR_TO_ADS_CH" in board_pins
    assert re.search(
        r"SENSOR_TO_ADS_CH\[SENSOR_COUNT\]\s*=\s*\{0, 1, 2, 3, 4, 5, 6, 7\}",
        board_pins,
    )
    assert not pathlib.Path("firmware/gld/src/Ads1256Probe.cpp").exists()
    assert not pathlib.Path("firmware/gld/include/Ads1256Probe.h").exists()
    assert "muxSingleEnded" in ads_reader
    assert "adsInputForSensor" in ads_reader
    assert "SENSOR_TO_ADS_CH[sensorChannel]" in ads_reader
    # The reader now drives ADS1256 registers over SPI directly.  Its
    # production begin/read/gain paths are exercised separately by
    # test_gld_ads1256_real_driver.py with SPI/DRDY fakes.
    assert "ADS1256_CMD_RESET = 0xFE" in ads_reader
    assert "ADS1256_CMD_RDATA = 0x01" in ads_reader
    assert "ADS1256_CMD_WREG = 0x50" in ads_reader
    assert "sendDirectCommand(*spi_, ADS1256_CMD_RESET)" in ads_reader
    assert "sendDirectCommand(*spi_, ADS1256_CMD_SELFCAL)" in ads_reader
    assert "ADS1256_STARTUP_DRDY_TIMEOUT_MS = 1500" in ads_reader
    assert "ADS1256_READ_DRDY_TIMEOUT_MS = 5" in ads_reader
    assert "waitDrdyHigh(ADS1256_STARTUP_DRDY_TIMEOUT_MS)" in ads_reader
    assert "waitDrdyLow(ADS1256_STARTUP_DRDY_TIMEOUT_MS)" in ads_reader
    assert "readRawBounded(*spi_, raw, ADS1256_READ_DRDY_TIMEOUT_MS)" in ads_reader
    assert "!gainCalibrate(channel)" in ads_reader
    assert "GldAds1256Status::DrdyTimeout" in ads_reader
    assert "bool GldAds1256Reader::readSingleInternal(uint8_t channel, long& raw)" in ads_reader
    assert "PGA_VALUE_TABLE" in ads_reader
    assert "PGA_REGISTER_TABLE" in ads_reader
    assert "reading.gain" in sensor_main
    assert "movingAverageVoltage" in sensor_main
    assert "GLD_SENSOR_MOVING_AVERAGE_WINDOW" in moving_average
    assert "GLD_BATTERY_MV_INVALID" in power
    assert "analogSetPinAttenuation" in power
    assert "GldPowerMode::External5V" in power
    assert "GldPowerMode::External24V" in power
    assert "GldPowerMode::Battery" in power
    assert "mode != GldPowerMode::Battery" in power
    assert "pg24PowerGood" in pathlib.Path("firmware/gld/include/GldPower.h").read_text(encoding="utf-8")
    assert 'return "5v"' in power


def test_gld_nulling_selftest_scaffold_present():
    platformio = pathlib.Path("firmware/bench/platformio.ini").read_text(encoding="utf-8")
    board_pins = pathlib.Path("firmware/gld/include/BoardPins.h").read_text(encoding="utf-8")
    dac_header = pathlib.Path("firmware/gld/include/GldDacMux.h").read_text(encoding="utf-8")
    dac_src = pathlib.Path("firmware/gld/src/GldDacMux.cpp").read_text(encoding="utf-8")
    nulling_main = pathlib.Path("firmware/gld/src/GldNullingSelfTestMain.cpp").read_text(encoding="utf-8")

    assert "[env:gld_nulling_selftest_esp32s3]" in platformio
    assert "#define PGL_GLD_PIN_I2C_SDA 8" in board_pins
    assert "constexpr int PIN_I2C_SDA = PGL_GLD_PIN_I2C_SDA" in board_pins
    assert "#define PGL_GLD_PIN_I2C_SCL 9" in board_pins
    assert "constexpr int PIN_I2C_SCL = PGL_GLD_PIN_I2C_SCL" in board_pins
    assert "TCA9548A_ADDR = 0x71" in board_pins
    assert "MCP4725_ADDR = 0x60" in board_pins
    assert "SENSOR_TO_MUX_CH" in board_pins
    assert re.search(
        r"SENSOR_TO_MUX_CH\[SENSOR_COUNT\]\s*=\s*\{7, 6, 5, 0, 1, 2, 3, 4\}",
        board_pins,
    )
    assert "#include <TCA9548.h>" in dac_src
    assert "#include <MCP4725.h>" not in dac_src
    assert "writeDAC(value, false)" not in dac_src
    assert "MCP4725_DAC_REGISTER = 0x40" in dac_src
    assert "DAC_I2C_TIMEOUT_MS = 50" in dac_src
    assert "return true;" in dac_src
    assert "selectChannel" in dac_src
    assert "GldDacMux" in dac_header
    assert "NULLING_STAGE=BEFORE" in nulling_main
    assert "NULLING_THRESHOLD_V = 0.00001f" in nulling_main
    assert "NULLING_MIN_FINAL_V = 0.0f" in nulling_main
    assert "crossed=%u" in nulling_main
    assert "NULLING_STAGE=AFTER" in nulling_main
    assert "NULLING_RESULT ch=%u" in nulling_main
    assert "NULLING_SELFTEST_RESULT=PASS" in nulling_main
    assert "requires_external_power" in nulling_main
    assert "adsReady && dacReady && externalPower" in nulling_main
    assert "EEPROM" not in nulling_main
    assert "saveNullingProfile" not in nulling_main
    assert "transmit(" not in nulling_main
    assert "SENSOR_DATA" not in nulling_main
    assert "MSG_SENSOR_DATA" not in nulling_main


def test_lora_link_selftest_scaffold_present():
    platformio = pathlib.Path("firmware/bench/platformio.ini").read_text(encoding="utf-8")
    ch_pins = pathlib.Path("firmware/ch/include/ChBoardPins.h").read_text(encoding="utf-8")
    ch_rx = pathlib.Path("firmware/ch/src/ChStarRxSelfTestMain.cpp").read_text(encoding="utf-8")
    gld_tx = pathlib.Path("firmware/gld/src/GldLoRaTxSelfTestMain.cpp").read_text(encoding="utf-8")
    gld_config = pathlib.Path("firmware/gld/include/GldSelfTestConfig.h").read_text(encoding="utf-8")

    assert "[env:gld_lora_tx_selftest_esp32s3]" in platformio
    assert "[env:gld_lora_alarm_selftest_esp32s3]" in platformio
    assert "[env:ch_star_rx_selftest_esp32s3]" in platformio
    assert "PIN_RADIO_A_CS = 17" in ch_pins
    assert "PIN_RADIO_A_RST = 7" in ch_pins
    assert "PIN_RADIO_A_BUSY = 15" in ch_pins
    assert "PIN_RADIO_A_DIO1 = 16" in ch_pins
    assert "PIN_RADIO_A_TXEN = 5" in ch_pins
    assert "PIN_RADIO_A_RXEN = 6" in ch_pins
    assert "PIN_RADIO_B_CS = 14" in ch_pins
    assert "PIN_RADIO_B_BUSY = 38" in ch_pins
    assert "PIN_RADIO_B_RXEN = 39" in ch_pins
    assert "PIN_RADIO_B_TXEN = 40" in ch_pins
    assert "PIN_RADIO_B_RST = 41" in ch_pins
    assert "PIN_RADIO_B_DIO1 = 42" in ch_pins
    assert "PIN_WDT_KEEPALIVE = 47" in ch_pins
    assert "STAR_SF = 7" in ch_rx
    assert "STAR_CR = 5" in ch_rx
    assert "SPISettings(STAR_SPI_HZ, MSBFIRST, SPI_MODE0)" in ch_rx
    assert "STAR_SPI_HZ = 2000000" in ch_rx
    assert "releaseRadioReset" in ch_rx
    assert "STAR_TCXO_VOLTAGE,\n        false" in ch_rx
    assert "CH_STAR_PROBE radio=%s beginState=%d" in ch_rx
    assert "CH_STAR_ACTIVE_RADIO=%s" in ch_rx
    assert "CH_STAR_RADIO_B_DIAGNOSTIC_FALLBACK=1" in ch_rx
    assert "CH_STAR_RX_READY=1" in ch_rx
    assert "CH_STAR_RX_IDLE_NO_RADIO" in ch_rx
    assert "parseGldUplinkFrame" in ch_rx
    assert "CH_LORA_RX_RESULT=PASS" in ch_rx
    assert "GLD_STAR_TX_SF = 7" in gld_tx
    assert "GLD_STAR_TX_CR = 5" in gld_tx
    assert "buildGldUplinkFrame" in gld_tx
    assert "TX_INTERVAL_MS = 10000" in gld_tx
    assert "GLD_TX_HEADER" in gld_tx
    assert "GLD_STAR_TX_WAIT" in gld_tx
    assert "GLD_STAR_TX_HEX" not in gld_tx
    assert "GLD_LORA_TX_RESULT=PASS" in gld_tx
    assert "GLD_GAS_CLEAR" in gld_tx
    assert "GLD_BATTERY_MV_INVALID" in gld_tx
    assert "CH_ID = 0x0064" in gld_config

    ch_runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    assert "CH_CACHE_SUMMARY" in ch_runtime
    assert "CH_CACHE_ENTRY" in ch_runtime
    assert "setPacketReceivedAction(onStarPacketReceived)" in ch_runtime
    assert "setPacketReceivedAction(onMeshPacketReceived)" in ch_runtime
    assert "startStarReceive(\"boot\")" in ch_runtime
    assert "startMeshReceive(\"boot\")" in ch_runtime
    assert "#define PGL_CH_EXTERNAL_WDT_KEEPALIVE_INTERVAL_MS 10000" in ch_runtime
    assert "CH_EXTERNAL_WDT_KEEPALIVE_INTERVAL_MS = PGL_CH_EXTERNAL_WDT_KEEPALIVE_INTERVAL_MS" in ch_runtime
    assert "setupExternalWdtKeepalivePin()" in ch_runtime
    assert "pulseExternalWdtKeepaliveNow()" in ch_runtime
    assert "maintainExternalWdtKeepalive()" in ch_runtime
    assert "serviceDelay(responseDelayMs)" in ch_runtime
    assert "serviceTick();" in ch_runtime
    assert "receiveStarOnce" not in ch_runtime
    assert "receiveMeshOnce" not in ch_runtime
    assert "CH_STAR_RX_HEX" not in ch_runtime
    assert "LoRaNormalPayload" not in gld_tx
    assert "LoRaAlarmPayload" not in gld_tx
    assert "LoRaHealthPayload" not in gld_tx


def test_active_model_normalization_stays_in_physical_channel_order():
    # Model slots use min-max normalization, not the removed legacy
    # scaler_params.cpp StandardScaler arrays.  Keep the deployment contract
    # guarded for every currently selectable production slot.
    board_pins = pathlib.Path("firmware/gld/include/BoardPins.h").read_text(encoding="utf-8")

    sensor_names_match = re.search(r'SENSOR_NAMES\[SENSOR_COUNT\]\s*=\s*\{([^}]*)\}', board_pins)
    assert sensor_names_match, "could not find SENSOR_NAMES array in BoardPins.h"
    physical_order = re.findall(r'"(\w+)"', sensor_names_match.group(1))
    assert physical_order == ["MQ8", "MQ135", "MQ3", "MQ5", "MQ4", "MQ7", "MQ6", "MQ2"]

    for slot in ("model_1", "model_2"):
        normalize_src = pathlib.Path(
            f"firmware/gld/models/{slot}/cnn_gas_datasheet_normalize_params.h"
        ).read_text(encoding="utf-8")
        names_match = re.search(r'CNN_GAS_ADC_NAMES\[CNN_GAS_N_ADC\]\s*=\s*\{([^}]*)\}', normalize_src)
        assert names_match, f"{slot} must declare CNN_GAS_ADC_NAMES"
        assert re.findall(r'"(\w+)"', names_match.group(1)) == physical_order, (
            f"{slot} ADC feature order must match BoardPins.h SENSOR_NAMES"
        )
        for array_name in ("CNN_GAS_ADC_MIN", "CNN_GAS_ADC_MAX"):
            block_match = re.search(array_name + r'\[CNN_GAS_N_ADC\]\s*=\s*\{(.*?)\}', normalize_src, re.S)
            assert block_match, f"{slot} must declare {array_name}"
            values = re.findall(r'-?[\d.]+f', block_match.group(1))
            assert len(values) == 8, f"{slot} {array_name} must contain 8 values"


def test_ch_mesh_relay_sends_hop_by_hop_alarm_ack_to_child():
    # Regression test for audit finding H1: when an intermediate CH relays a
    # child CH's alarm push toward its own parent, it must ACK the child
    # immediately (hop-by-hop), not rely on an ACK from the far-end gateway.
    # Without this, any CH at mesh depth >= 2 times out waiting for an ACK
    # that never reaches it, retries repeatedly, and eventually fails over/
    # restarts while a real gas alarm is active.
    child_ch_id = 0x0064   # CH-B: depth-2 CH relaying its GLD's alarm
    parent_ch_id = 0x0001  # CH-A: depth-1 CH, child's immediate parent
    grandparent_id = 0x006F  # Gateway: parent_ch_id's own parent

    alarm, _, gld_alarm_frame = build_gld_frame(GLD_GAS_METHANE, 90, 3600, 0x33, external_power=False)
    assert alarm

    # CH-B receives the GLD's STAR uplink and queues it as an AlarmPush push
    # toward its own parent, CH-A - this is the exact wire frame CH-A
    # receives over MESH (srcId is CH-B's own CH_ID, per
    # buildSingleRecordSensorPushFrame, not the GLD's node id).
    entries = [CacheEntry() for _ in range(2)]
    uplink = parse_ch_gld_uplink(gld_alarm_frame)
    status, index, should_ack, _ = update_cache(entries, uplink, now_ms=1000)
    assert status == "Inserted"
    assert should_ack
    entry = entries[index]
    child_mesh_seq = 0x07
    mesh_frame_at_parent = build_single_record_push_frame(child_ch_id, parent_ch_id, child_mesh_seq, entry)

    decoded = decode_app_frame(mesh_frame_at_parent)
    assert decoded["dst_id"] == parent_ch_id
    assert decoded["src_id"] == child_ch_id
    assert decoded["type_flags"] & 0x3F == MSG_SENSOR_DATA
    assert decoded["type_flags"] & FLAG_ALARM_ACK

    # CH-A's uplink-relay handling (ChStarMeshRuntimeMain.cpp): re-encode
    # toward its own parent with its own CH_ID as srcId, and - the H1 fix -
    # also send a compact alarm ACK straight back to the child.
    relay_frame = encode_app_frame(
        decoded["type_flags"], parent_ch_id, grandparent_id, decoded["seq"], decoded["payload"],
        max_payload=MESH_MAX_PAYLOAD,
    )
    decoded_relay = decode_app_frame(relay_frame)
    assert decoded_relay["src_id"] == parent_ch_id
    assert decoded_relay["dst_id"] == grandparent_id
    assert decoded_relay["payload"] == decoded["payload"]

    is_alarm_sensor_data = decoded["type_flags"] & 0x3F == MSG_SENSOR_DATA and decoded["type_flags"] & FLAG_ALARM_ACK
    assert is_alarm_sensor_data
    acknowledged_node_id = int.from_bytes(decoded["payload"][0:2], "big")
    child_ack = build_compact_alarm_ack(
        parent_ch_id, decoded["src_id"], decoded["seq"], acknowledged_node_id
    )

    decoded_ack = decode_app_frame(child_ack)
    assert decoded_ack["src_id"] == parent_ch_id
    assert decoded_ack["dst_id"] == child_ch_id
    assert decoded_ack["seq"] == child_mesh_seq
    assert decoded_ack["payload_len"] == 2
    assert int.from_bytes(decoded_ack["payload"], "big") == acknowledged_node_id
    assert decoded_ack["type_flags"] == TYPE_GLD_ALARM_BATTERY

    # CH-B's own ACK-acceptance check (handleMeshPacketReceived): the ACK
    # must look like it came from CH-B's configured parent, addressed to
    # CH-B itself, with the alarm flag set - exactly what this ACK provides.
    assert decoded_ack["src_id"] == parent_ch_id  # == CH-B's parentId
    assert decoded_ack["dst_id"] == child_ch_id   # == CH-B's own CH_ID
    assert bool(decoded_ack["type_flags"] & FLAG_ALARM_ACK)


def test_ch_mesh_relay_does_not_ack_non_alarm_uplink():
    # The H1 fix must be gated on the alarm flag - a normal (non-alarm)
    # relayed sensor push should not trigger a downstream ACK at all.
    child_ch_id = 0x0064
    parent_ch_id = 0x0001

    _, _, gld_normal_frame = build_gld_frame(GLD_GAS_CLEAR, 100, 3700, 0x10, external_power=False)
    entries = [CacheEntry() for _ in range(2)]
    uplink = parse_ch_gld_uplink(gld_normal_frame)
    status, index, should_ack, _ = update_cache(entries, uplink, now_ms=2000)
    assert status == "Inserted"
    assert not should_ack
    entry = entries[index]
    assert not entry.alarm

    mesh_frame_at_parent = build_single_record_push_frame(child_ch_id, parent_ch_id, 0x01, entry)
    decoded = decode_app_frame(mesh_frame_at_parent)
    assert decoded["type_flags"] & 0x3F == MSG_SENSOR_DATA
    assert not (decoded["type_flags"] & FLAG_ALARM_ACK)

    would_ack = decoded["type_flags"] & 0x3F == MSG_SENSOR_DATA and decoded["type_flags"] & FLAG_ALARM_ACK
    assert not would_ack


def test_ch_parent_health_timing_invariants():
    config = pathlib.Path("firmware/config/ChConfig.h").read_text(encoding="utf-8")
    runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")

    def macro(name):
        match = re.search(rf"#define\s+{name}\s+(\d+)", config)
        assert match, name
        return int(match.group(1))

    def constant(name):
        match = re.search(rf"constexpr uint32_t\s+{name}\s*=\s*(\d+)", config)
        if not match:
            match = re.search(rf"constexpr uint32_t\s+{name}\s*=\s*PGL_CH_{name}", config)
            if match:
                return macro(f"PGL_CH_{name}")
        assert match, name
        return int(match.group(1))

    health = macro("PGL_CH_PARENT_HEALTH_TIMEOUT_MS")
    hello = macro("PGL_CH_FIELD_HELLO_INTERVAL_MS")
    jitter = macro("PGL_CH_FIELD_HELLO_JITTER_MS")
    ack_timeout = macro("PGL_CH_HELLO_ACK_TMO_MS")
    retries = macro("PGL_CH_HELLO_RETRY_MAX")
    assert health > hello + jitter + (retries + 1) * ack_timeout
    assert health > (
        constant("ROUTE_VERIFY_INTERVAL_MS")
        + constant("ROUTE_VERIFY_JITTER_MS")
        + constant("ROUTE_VERIFY_WINDOW_MS")
    )
    joined = runtime[runtime.index("void handleJoined()") : runtime.index("void handleParentFailover()")]
    assert joined.index("nextHelloDueMs") < joined.index("CH_PARENT_HEALTH_FAIL")
    assert "meshAck.kind != MeshAckKind::Hello" in joined


def test_ch_hello_ack_rolling_upgrade_matrix_and_direct_origin_rule():
    def child_waits_for_ack(child_is_new, parent_route_flags):
        return child_is_new and bool(parent_route_flags & CH_CONFIG_CAP_HELLO_ACK_V1)

    def parent_sends_ack(parent_is_new, src_id, receiver_id, payload):
        return (
            parent_is_new
            and len(payload) >= 12
            and int.from_bytes(payload[0:2], "big") == src_id
            and int.from_bytes(payload[2:4], "big") == receiver_id
            and bool(payload[11] & CH_HELLO_FLAG_ACK_REQUEST_V1)
        )

    legacy_flags = CH_CONFIG_FLAG_ROUTE_TO_ROOT
    new_flags = legacy_flags | CH_CONFIG_CAP_HELLO_ACK_V1
    matrix = [
        (False, False, legacy_flags, False, False),
        (False, True, new_flags, False, False),
        (True, False, legacy_flags, False, False),
        (True, True, new_flags, True, True),
    ]
    for child_new, parent_new, flags, waits, sends in matrix:
        payload = bytearray(12 if child_new and flags & CH_CONFIG_CAP_HELLO_ACK_V1 else 11)
        payload[0:2] = (0x0064).to_bytes(2, "big")
        payload[2:4] = (0x006F).to_bytes(2, "big")
        if len(payload) == 12:
            payload[11] = CH_HELLO_FLAG_ACK_REQUEST_V1
        assert child_waits_for_ack(child_new, flags) is waits
        assert parent_sends_ack(parent_new, 0x0064, 0x006F, payload) is sends

    direct = bytearray(12)
    direct[0:2] = (0x0064).to_bytes(2, "big")
    direct[2:4] = (0x006F).to_bytes(2, "big")
    direct[11] = CH_HELLO_FLAG_ACK_REQUEST_V1
    assert parent_sends_ack(True, 0x0064, 0x006F, direct)
    assert not parent_sends_ack(True, 0x0065, 0x006F, direct)  # relayed src rewrite
    assert not parent_sends_ack(True, 0x0064, 0x0065, direct)  # wrong intended parent
    assert not parent_sends_ack(True, 0x0064, 0x006F, direct[:11])

    extended = bytearray(18)
    extended[0:2] = (0x0064).to_bytes(2, "big")
    extended[2:4] = (0x006F).to_bytes(2, "big")
    extended[11] = CH_HELLO_FLAG_ACK_REQUEST_V1 | CH_HELLO_FLAG_PARENT_LINK_V1
    extended[12] = 0x03
    extended[13:15] = (-81).to_bytes(2, "big", signed=True)
    extended[15] = 9
    extended[16:18] = (3).to_bytes(2, "big")
    assert parent_sends_ack(True, 0x0064, 0x006F, extended)
    assert int.from_bytes(extended[13:15], "big", signed=True) == -81

    ch_runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    gw_runtime = pathlib.Path("firmware/gateway/src/GatewayMqttMeshMain.cpp").read_text(encoding="utf-8")
    assert "readU16Be(&decoded.payload[0]) == decoded.srcId" in ch_runtime
    assert "readU16Be(&decoded.payload[0]) != decoded.srcId" in gw_runtime
    for source in (ch_runtime, gw_runtime):
        assert "CH_HELLO_FLAG_ACK_REQUEST_V1" in source
        assert "CH_HELLO_ACK_V1_PAYLOAD_SIZE" in source
    protocol = pathlib.Path("firmware/shared/include/ProtocolConstants.h").read_text(encoding="utf-8")
    assert "CH_HELLO_FLAG_PARENT_LINK_V1 = 0x02" in protocol
    assert "CH_HELLO_PARENT_LINK_V1_PAYLOAD_SIZE = 18" in protocol
    assert "CH_PARENT_LINK_FLAG_SOURCE_CONFIG_RESPONSE" in ch_runtime
    assert "CH_PARENT_LINK_FLAG_SOURCE_HELLO_ACK" in ch_runtime
    assert "parentRxRssiDbm" in gw_runtime
    assert "gatewayIngressRssiDbm" in gw_runtime


def test_ch_mesh_ack_transaction_is_single_and_alarm_preempts_hello():
    runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    assert "struct MeshAckPending" in runtime
    assert "MeshAckKind::LocalAlarm" in runtime
    assert "MeshAckKind::RelayAlarm" in runtime
    assert "MeshAckKind::Hello" in runtime
    assert "struct AlarmAckPending" not in runtime
    assert "struct HelloAckPending" not in runtime
    assert "if (meshAckBusy()) return;" in runtime
    assert "alarm-preempts-hello" in runtime


def test_ch_alarm_ack_requires_exact_pending_correlation():
    pending = {
        "parent": 0x006F,
        "dst": 0x0064,
        "frame_seq": 0x21,
        "node": 0xF001,
        "flags": CH_CONFIG_CAP_ALARM_ACK_NODE_ID_V1,
    }

    def valid_ack(type_flags, src, dst, seq, payload):
        tuple_ok = (
            type_flags == TYPE_GLD_ALARM_BATTERY
            and src == pending["parent"]
            and dst == pending["dst"]
            and seq == pending["frame_seq"]
        )
        if pending["flags"] & CH_CONFIG_CAP_ALARM_ACK_NODE_ID_V1:
            return tuple_ok and payload == pending["node"].to_bytes(2, "big")
        return tuple_ok and payload == b""

    valid_payload = pending["node"].to_bytes(2, "big")
    assert valid_ack(TYPE_GLD_ALARM_BATTERY, 0x006F, 0x0064, 0x21, valid_payload)
    assert not valid_ack(TYPE_GLD_ALARM_EXTERNAL, 0x006F, 0x0064, 0x21, valid_payload)
    assert not valid_ack(TYPE_GLD_ALARM_BATTERY, 0x006E, 0x0064, 0x21, valid_payload)
    assert not valid_ack(TYPE_GLD_ALARM_BATTERY, 0x006F, 0x0065, 0x21, valid_payload)
    assert not valid_ack(TYPE_GLD_ALARM_BATTERY, 0x006F, 0x0064, 0x22, valid_payload)
    assert not valid_ack(TYPE_GLD_ALARM_BATTERY, 0x006F, 0x0064, 0x21, b"")
    assert not valid_ack(TYPE_GLD_ALARM_BATTERY, 0x006F, 0x0064, 0x21, b"\xF0\x02")

    pending["flags"] = CH_CONFIG_FLAG_ROUTE_TO_ROOT
    assert valid_ack(TYPE_GLD_ALARM_BATTERY, 0x006F, 0x0064, 0x21, b"")
    assert not valid_ack(TYPE_GLD_ALARM_BATTERY, 0x006F, 0x0064, 0x21, valid_payload)

    runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    handler = runtime[runtime.index("bool onAlarmAckFromParent") : runtime.index("void checkFailover")]
    assert "decoded.typeFlags == pgl::protocol::TYPE_ALARM_ACK_COMPACT" in handler
    assert "decoded.seq == meshAck.frameSeq" in handler
    assert "decoded.payloadLen == pgl::protocol::MESH_ALARM_ACK_V1_PAYLOAD_SIZE" in handler
    assert "markAlarmAcked(completedNodeId, completedGldSeq" in handler


def test_ch_alarm_timeout_and_parent_change_retain_unacked_alarm():
    runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    timeout = runtime[runtime.index("void checkAlarmAckTimeout()") : runtime.index("void drainTxQueue()")]
    parent_change = runtime[
        runtime.index("void handleMeshAckParentChange") : runtime.index("void startMeshAckTransaction")
    ]
    assert "markAlarmAcked" not in timeout
    assert "retained=1" in timeout
    assert "meshAck.retryCount = 0" in timeout
    assert "noAckBurst >= NO_ACK_RECOVERY_TH && !retainedAlarm" in runtime
    assert "parentFailCnt = 0;" in runtime[runtime.index("void updateRuntimeParent") : runtime.index("void clearParentCandidates")]
    assert "retargetPendingAlarm(newParent)" in parent_change
    assert "clearMeshAckTransaction(\"parent-changed\")" in parent_change
    assert "meshAck.kind == MeshAckKind::Hello" in parent_change


def test_ch_radio_retry_reuses_allocations_and_rf_switch_writes_are_gated():
    runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    begin = runtime[runtime.index("bool beginRadio") : runtime.index("void onStarPacketReceived")]
    transmit = runtime[runtime.index("bool transmitRadio") : runtime.index("bool enqueueRelayFrame")]
    assert re.search(r"if \(module == nullptr\).*?new Module", begin, re.S)
    assert re.search(r"if \(radio == nullptr\).*?new SX1262", begin, re.S)
    assert begin.count("new Module") == 1
    assert begin.count("new SX1262") == 1
    assert re.search(
        r"if \(USE_RF_SWITCH\)\s*\{\s*digitalWrite\(pins\.rxen, LOW\);\s*"
        r"digitalWrite\(pins\.txen, LOW\);",
        transmit,
        re.S,
    )


def test_ch_gateway_ack_guards_prevent_ack_ping_pong_and_hello_republish():
    gateway = pathlib.Path("firmware/gateway/src/GatewayMqttMeshMain.cpp").read_text(encoding="utf-8")
    alarm_ack = gateway[
        gateway.index("void sendGatewayAckIfNeeded") : gateway.index("bool suppressDuplicateHello")
    ]
    assert "decoded.payloadLen < pgl::protocol::GLD_RECORD_HEADER_SIZE" in alarm_ack
    assert "MESH_ALARM_ACK_V1_PAYLOAD_SIZE" in alarm_ack
    assert "ackPayload[0] = decoded.payload[0]" in alarm_ack
    assert "PublishDisposition disposition" in alarm_ack
    assert "disposition != PublishDisposition::PublishedImmediately" in alarm_ack
    assert "GW_ALARM_ACK_WITHHELD" in alarm_ack
    assert "suppressDuplicateHello(frame, packetLen)" in gateway
    assert "publishSkipped=1" in gateway


def test_ch_route_capabilities_follow_selected_parent_and_reset_on_change():
    runtime = pathlib.Path("firmware/ch/src/ChStarMeshRuntimeMain.cpp").read_text(encoding="utf-8")
    protocol = pathlib.Path("firmware/shared/include/ProtocolConstants.h").read_text(encoding="utf-8")
    assert "uint8_t  routeFlags;" in runtime
    assert "updateRuntimeParent(best->id, best->routeFlags);" in runtime
    assert "parentRouteFlags = newRouteFlags;" in runtime
    assert "meshAck.expectedParentFlags = newRouteFlags;" in runtime
    assert "parent-capability-downgrade" in runtime
    assert "CH_CONFIG_CAP_HELLO_ACK_V1 = 0x02" in protocol
    assert "CH_CONFIG_CAP_ALARM_ACK_NODE_ID_V1 = 0x04" in protocol


def test_ch_alarm_enqueue_failure_rolls_back_and_exact_retry_requeues():
    entries = [CacheEntry()]
    alarms = AlarmQueue(capacity=1)
    tx_queue = TxQueue(capacity=1)
    assert tx_queue.enqueue("RelayFrame", b"occupied") == "Ok"
    alarm, _, frame = build_gld_frame(
        GLD_GAS_METHANE, 90, 3600, 0x61, external_power=False
    )
    assert alarm

    blocked = process_gld_frame(entries, alarms, tx_queue, frame, 1000, 0x10)
    assert blocked == {"status": "TxQueueFull", "ack": None, "queued": False}
    assert not entries[0].used
    assert alarms.items == []

    tx_queue.items.pop(0)
    retried = process_gld_frame(entries, alarms, tx_queue, frame, 1010, 0x11)
    assert retried["status"] == "Ok"
    assert retried["ack"] is not None
    assert retried["queued"]
    assert len(alarms.items) == 1
    assert len(tx_queue.items) == 1
    assert tx_queue.items[0]["kind"] == "AlarmPush"

    runtime = pathlib.Path("firmware/ch/src/ChRuntime.cpp").read_text(encoding="utf-8")
    assert "snapshotNodeCacheEntry" in runtime
    assert "removeAlarmQueueItem" in runtime
    assert "restoreNodeCacheEntry" in runtime


def test_ch_successful_old_alarm_tx_retires_head_without_marking_new_cache_seq_sent():
    entries = [CacheEntry()]
    alarms = AlarmQueue(capacity=2)
    tx_queue = TxQueue(capacity=2)
    _, _, frame_n = build_gld_frame(GLD_GAS_LPG, 80, 3700, 0x70, external_power=False)
    _, _, frame_n1 = build_gld_frame(GLD_GAS_LPG, 80, 3700, 0x71, external_power=False)
    assert process_gld_frame(entries, alarms, tx_queue, frame_n, 2000, 0x20)["queued"]
    assert process_gld_frame(entries, alarms, tx_queue, frame_n1, 2010, 0x21)["queued"]
    assert entries[0].current_seq == 0x71
    assert entries[0].unsent

    retired = tx_queue.pop_success(entries, alarms)
    assert retired["gld_seq"] == 0x70
    assert len(tx_queue.items) == 1
    assert tx_queue.items[0]["gld_seq"] == 0x71
    assert entries[0].current_seq == 0x71
    assert entries[0].unsent

    runtime = pathlib.Path("firmware/ch/src/ChRuntime.cpp").read_text(encoding="utf-8")
    pop_pos = runtime.index("popChTxFrame(txQueue, txQueueCapacity)", runtime.index("markChTxSuccess"))
    mark_pos = runtime.index("markChTxItemSentInCache", runtime.index("markChTxSuccess"))
    assert pop_pos < mark_pos
    assert "cacheStatus == NodeCacheStatus::NotFound" in runtime


def test_committed_config_contains_no_default_deployment_mqtt_hosts():
    server_config = pathlib.Path("firmware/config/ServerConfig.h").read_text(encoding="utf-8")
    gateway = pathlib.Path("firmware/gateway/src/GatewayMqttMeshMain.cpp").read_text(encoding="utf-8")
    ipv4_literals = re.findall(r'"(?:\d{1,3}\.){3}\d{1,3}"', server_config)
    assert ipv4_literals == []
    assert server_config.count('"CHANGE_ME_MQTT_HOST"') == 2
    assert "mqttHostConfigured()" in gateway
    assert "GW_CONFIG_ERROR mqttHost=unconfigured" in gateway
    assert "inject-PGL_SERVER_SITE_MQTT_HOST" in gateway


def test_gateway_alarm_ack_requires_immediate_mqtt_publish_acceptance():
    def disposition(connected, publish_succeeds, queue_has_space):
        if connected and publish_succeeds:
            return "PublishedImmediately"
        return "QueuedVolatile" if queue_has_space else "Rejected"

    def should_ack_alarm(is_alarm, accepted):
        return is_alarm and accepted == "PublishedImmediately"

    immediate = disposition(True, True, True)
    offline_queued = disposition(False, False, True)
    publish_failed_queued = disposition(True, False, True)
    queue_full = disposition(False, False, False)
    assert should_ack_alarm(True, immediate)
    assert not should_ack_alarm(True, offline_queued)
    assert not should_ack_alarm(True, publish_failed_queued)
    assert not should_ack_alarm(True, queue_full)
    assert not should_ack_alarm(False, immediate)
    assert offline_queued == "QueuedVolatile"  # non-alarm queue behavior remains available

    gateway = pathlib.Path("firmware/gateway/src/GatewayMqttMeshMain.cpp").read_text(encoding="utf-8")
    assert "enum class PublishDisposition" in gateway
    assert "PublishDisposition publishMeshFrame" in gateway
    assert "PublishDisposition::PublishedImmediately" in gateway
    receive = gateway[gateway.index("void receiveMeshOnce") : gateway.index("void printBootHeader")]
    assert "uplinkDisposition = publishMeshFrame" in receive
    assert "sendGatewayAckIfNeeded(frame, packetLen, uplinkDisposition)" in receive
