"""Independent, loopback-only two-board telemetry recorder; no Dataset commands."""
from __future__ import annotations

import concurrent.futures
import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import secrets
import sys
import threading
import time
import weakref
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import serial
from serial.tools import list_ports

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stability import RunningStability
from study import Study
OUTPUT = HERE / "output"
ORDER = ("MQ8", "MQ135", "MQ3", "MQ5", "MQ4", "MQ7", "MQ6", "MQ2")
PREFIX = "GLD_TELEMETRY_JSON "
MAX_SERIAL_LINE_BYTES = 65536
_line_buffers = weakref.WeakKeyDictionary()
_line_buffers_lock = threading.Lock()
HEADERS = ["waktu_utc", "detik_sejak_mulai", "dalam_waktu_utc", "dalam_device_id",
           "dalam_uptime_ms", "dalam_status", "dalam_sht_usia_ms", "dalam_suhu_C", "dalam_RH_pct"] + [x + "_V" for x in ORDER] + [
           "dalam_mq_valid", "dalam_mq_sample_ms", "luar_waktu_utc", "luar_device_id", "luar_uptime_ms",
           "luar_status", "luar_sht_usia_ms", "luar_suhu_C", "luar_RH_pct", "selisih_waktu_ms",
           "fase", "power_mq", "kipas_dalam", "scan_baru", "mq_jeda_scan_ms", "status_mq", "kejadian"] + [
           prefix + name for prefix in ("gain_", "status_adc_", "valid_") for name in ORDER] + [
           'catu_24v_dalam', 'catu_24v_luar', 'pcf_readback_valid',
           'pcf_readback_mask', 'pcf_readback_age_ms', 'catu_24v_luar_sumber',
           'catu_24v_luar_usia_ms', 'luar_firmware_mode']


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def parse_telemetry(line):
    if not line.startswith(PREFIX):
        return None
    try:
        obj = json.loads(line[len(PREFIX):])
        env = obj.get("environment", {})
        if not isinstance(obj, dict) or not isinstance(env, dict):
            return None
        return obj
    except (ValueError, TypeError, AttributeError):
        return None


def read_serial_line(port, deadline):
    """Preserve partial and extra lines across reads, bounded per port.

    pyserial.readline() may return a non-newline-terminated fragment on its
    own 0.2 second timeout. Bounded-size read() keeps a continuous stream
    without newlines from blocking forever. A deadline never triggers a retry.
    Each port has exactly one owner, so simultaneous reads on one port are not
    supported; different ports maintain independent buffers.
    """
    with _line_buffers_lock:
        buf = _line_buffers.setdefault(port, bytearray())
    while True:
        if time.monotonic() >= deadline:
            raise TimeoutError('Batas waktu membaca baris serial habis')
        newline = buf.find(b'\n')
        if newline >= 0:
            if newline > MAX_SERIAL_LINE_BYTES:
                raise RuntimeError('Baris serial melebihi batas ukuran')
            line = bytes(buf[:newline + 1])
            del buf[:newline + 1]
            return line
        if len(buf) > MAX_SERIAL_LINE_BYTES:
            raise RuntimeError('Baris serial melebihi batas ukuran')
        fragment = port.read(4096)
        if not isinstance(fragment, bytes):
            raise RuntimeError('Data serial bukan bytes')
        if fragment:
            buf.extend(fragment)


def poll(port, timeout=4.0):
    # A single request is outstanding per port; a timeout ends the session.
    command = b"GET_TELEMETRY\n"
    if port.write(command) != len(command):
        raise RuntimeError('Penulisan permintaan telemetri tidak lengkap')
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            line = read_serial_line(port, deadline).decode("utf-8", "replace").strip()
        except TimeoutError:
            break
        obj = parse_telemetry(line)
        if obj is not None:
            # The wall clock can be adjusted while a session is running;
            # inter-board skew must use a monotonic clock instead.
            return obj, utc(), time.monotonic_ns()
    raise TimeoutError("telemetri tidak menjawab; rekaman dihentikan")


def read_json_request(port, command, prefix, timeout=8.0):
    """One read-only serial request with a bounded, non-retried response."""
    encoded = (command + '\n').encode('ascii')
    if port.write(encoded) != len(encoded):
        raise RuntimeError('Permintaan ' + command + ' tidak terkirim lengkap')
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            line = read_serial_line(port, deadline).decode('utf-8', 'replace').strip()
        except TimeoutError:
            break
        if line.startswith(prefix):
            try:
                obj = json.loads(line[len(prefix):])
            except ValueError:
                continue
            if isinstance(obj, dict):
                return obj
    raise TimeoutError('Jawaban ' + command + ' tidak diterima')


class LegacyOutside:
    """Explicit GLD2 0.8.30 outside source; no mutating serial commands.

    24 V is the firmware-reported live power status, refreshed every 5 s;
    it is not a direct analog voltage measurement and can change between polls.
    """
    def __init__(self, port, period=5.0):
        self.port, self.period = port, period
        self.device_id = None
        self.status_at = None
        self.status_uptime = None

    def prepare(self):
        # Discard data buffered by a previous serial owner before issuing our
        # own read-only requests. Telemetry uptime below also bounds status age
        # on the device, not only on the host.
        reset_input = getattr(self.port, 'reset_input_buffer', None)
        if callable(reset_input):
            reset_input()
        info = read_json_request(self.port, 'GET_INFO', 'GLD_INFO_JSON ')
        if (info.get('boardProfile') != 'GLD2 WROOM-1U-N16R8' or
                info.get('firmwareVersion') != '0.8.30' or
                info.get('firmwareName') != 'PertaminaGLD-GLD' or
                type(info.get('deviceId')) not in (int, str)):
            raise RuntimeError('GLD luar bukan firmware GLD2 0.8.30 yang didukung')
        self.device_id = info['deviceId']
        self._refresh_status()

    def _refresh_status(self):
        status = read_json_request(self.port, 'GET_STATUS', 'GLD_STATUS_JSON ')
        power = status.get('power')
        uptime = status.get('uptimeMs')
        if (status.get('deviceId') != self.device_id or type(uptime) is not int or
                (self.status_uptime is not None and uptime < self.status_uptime)):
            raise RuntimeError('Identitas atau uptime GLD luar berubah')
        if not isinstance(power, dict) or power.get('mode') != '24v' or power.get('externalPower') is not True:
            raise RuntimeError('Catu 24 V GLD luar tidak dilaporkan aktif')
        self.status_uptime = uptime
        self.status_at = time.monotonic()

    def poll(self):
        if self.status_at is None:
            raise RuntimeError('GLD luar belum disiapkan')
        if time.monotonic() - self.status_at >= self.period:
            self._refresh_status()
        obj, stamp, received_ns = poll(self.port)
        uptime = obj.get('uptimeMs')
        if (obj.get('deviceId') != self.device_id or type(uptime) is not int or
                uptime < self.status_uptime):
            raise RuntimeError('Identitas atau uptime telemetri GLD luar berubah')
        if uptime - self.status_uptime > (self.period + 5.0) * 1000:
            raise RuntimeError('Status catu GLD luar terlalu lama menurut uptime perangkat')
        if not isinstance(obj.get('environment'), dict) or obj['environment'].get('sensor') != 'SHT40':
            raise RuntimeError('Telemetri GLD luar tidak menyatakan sensor SHT40')
        age_ms = round((time.monotonic() - self.status_at) * 1000)
        if age_ms < 0 or age_ms > (self.period + 5.0) * 1000:
            raise RuntimeError('Status catu GLD luar sudah usang')
        obj['_legacy24v'] = True
        obj['_legacyPowerAgeMs'] = age_ms
        return obj, stamp, received_ns


def set_power(port, enabled, timeout=8.0):
    command = 'SET_SENSOR_POWER_JSON ' + json.dumps({'all': True, 'enabled': enabled}, separators=(',', ':')) + '\n'
    encoded = command.encode('ascii')
    if port.write(encoded) != len(encoded):
        raise RuntimeError('Penulisan perintah power tidak lengkap; status tidak diketahui')
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            text = read_serial_line(port, deadline).decode('utf-8', 'replace').strip()
        except TimeoutError:
            break
        if not text.startswith('GLD_CMD_ACK_JSON '):
            continue
        try:
            obj = json.loads(text[len('GLD_CMD_ACK_JSON '):])
        except ValueError:
            continue
        if obj.get('cmd') == 'SET_SENSOR_POWER':
            if obj.get('status') != 'ok':
                raise RuntimeError('Perintah power ditolak: ' + str(obj.get('message', obj.get('status'))))
            return
    raise TimeoutError('Konfirmasi perintah power tidak diterima; status tidak diketahui')


def sensor_power(obj, *, study=False):
    power = obj.get('sensorPower')
    if not isinstance(power, dict) or power.get('available') is not True or power.get('ready') is not True:
        return None
    channels = power.get('channels')
    if not isinstance(channels, list) or len(channels) != 8 or any(type(x) is not bool for x in channels):
        return None
    reported = True if all(channels) else False if not any(channels) else None
    if not study or reported is None:
        return reported
    # PCF readback confirms control-pin levels; it is not a measurement of
    # the physical 5 V sensor supply. A stale or inconsistent mask proves
    # neither OFF nor ON.
    valid = obj.get('studyPowerReadbackValid')
    mask = obj.get('studyPowerReadbackMask')
    age = obj.get('studyPowerReadbackAgeMs')
    expected = 255 if reported else 0
    if valid is not True or type(mask) is not int or mask != expected or type(age) is not int or not 0 <= age <= 3000:
        return None
    return reported


def project(obj, role):
    env = obj.get("environment", {})
    valid = env.get("valid") is True and all(isinstance(env.get(k), (int, float)) and not isinstance(env.get(k), bool) and math.isfinite(env[k]) for k in ("temperatureC", "relativeHumidityPct"))
    result = {f"{role}_device_id": obj.get("deviceId"), f"{role}_uptime_ms": obj.get("uptimeMs"),
              f"{role}_status": "ok" if valid else "SHT40 tidak valid",
              f"{role}_sht_usia_ms": env.get("sampleAgeMs", ""),
              f"{role}_suhu_C": env.get("temperatureC") if valid else "",
              f"{role}_RH_pct": env.get("relativeHumidityPct") if valid else ""}
    if role == "dalam":
        telemetry = obj.get("telemetry") or {}
        valid_mq = telemetry.get("valid") is True
        names, values = telemetry.get("featureOrder"), telemetry.get("sensorVoltage")
        mapped = dict(zip(names, values)) if isinstance(names, list) and isinstance(values, list) else {}
        gains, statuses = telemetry.get('sensorGain'), telemetry.get('sensorStatus')
        mapped_gain = dict(zip(names, gains)) if isinstance(names, list) and isinstance(gains, list) else {}
        mapped_status = dict(zip(names, statuses)) if isinstance(names, list) and isinstance(statuses, list) else {}
        # The study candidate exposes independent ADC validity. The ordinary
        # firmware has only an aggregate flag, for which the legacy fail-closed
        # behavior remains unchanged.
        per_channel = obj.get('studyValid')
        mapped_valid = (dict(zip(names, per_channel)) if isinstance(names, list)
                        and isinstance(per_channel, list) and len(names) == 8
                        and len(per_channel) == 8 and all(type(x) is bool for x in per_channel)
                        else None)
        result["dalam_mq_valid"] = valid_mq
        result["dalam_mq_sample_ms"] = telemetry.get("sampleMs", "")
        for name in ORDER:
            val = mapped.get(name)
            channel_valid = mapped_valid.get(name) is True if mapped_valid is not None else valid_mq
            result[name + "_V"] = val if channel_valid and isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val) else ""
            result['gain_' + name] = mapped_gain.get(name, '')
            result['status_adc_' + name] = mapped_status.get(name, '')
            result['valid_' + name] = channel_valid
    return result


def fresh_environment(obj, max_age_ms=5000):
    """Never accept an old cached environment value as a live reading."""
    env = obj.get('environment')
    if not isinstance(env, dict):
        return False
    age = env.get('sampleAgeMs')
    return (env.get('valid') is True and type(age) is int and 0 <= age <= max_age_ms and
            all(type(env.get(k)) in (int, float) and math.isfinite(env[k])
                for k in ('temperatureC', 'relativeHumidityPct')))


def open_port(name):
    p = serial.Serial()
    p.port, p.baudrate, p.timeout, p.write_timeout = name, 115200, 0.2, 2
    p.dtr = False
    p.rts = False
    p.open()
    return p


class Recorder:
    def __init__(self):
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread = None
        self.status = {"state": "siap", "count": 0, "message": "", "path": ""}

    def snapshot(self):
        with self.lock:
            return dict(self.status)

    def start(self, inside, outside, interval, study=False, outside_mode='study'):
        available = {p.device for p in list_ports.comports()}
        if inside not in available or outside not in available or inside == outside:
            raise ValueError("Pilih dua port COM berbeda yang tersedia.")
        if not isinstance(interval, (int, float)) or isinstance(interval, bool) or not math.isfinite(interval) or not 0.5 <= interval <= 60:
            raise ValueError("Interval harus 0,5–60 detik.")
        if study and interval > 2:
            raise ValueError("Uji stabil memerlukan interval maksimal 2 detik.")
        if outside_mode not in ('study', 'gld2_legacy') or (outside_mode == 'gld2_legacy' and not study):
            raise ValueError('Pilihan firmware GLD luar tidak sesuai.')
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise ValueError("Rekaman masih berjalan.")
            ports = []
            try:
                ports.append(open_port(inside))
                ports.append(open_port(outside))
                OUTPUT.mkdir(parents=True, exist_ok=True)
                name = datetime.now().strftime("dua_board_%Y%m%d_%H%M%S_") + secrets.token_hex(3) + ".csv"
                path = OUTPUT / name
                stream = path.open("x", encoding="utf-8-sig", newline="")
                writer = csv.DictWriter(stream, fieldnames=HEADERS)
                writer.writeheader()
                stream.flush()
                os.fsync(stream.fileno())
            except Exception:
                for port in ports:
                    port.close()
                raise
            self.stop_event = threading.Event()
            self.status = {"state": "merekam", "count": 0, "message": "Menunggu data pertama", "path": str(path), "inside": inside, "outside": outside, "interval": interval, "outside_mode": outside_mode}
            self.thread = threading.Thread(target=self._run, args=(ports, stream, writer, interval, self.stop_event, study, outside_mode), daemon=True)
            self.thread.start()
            return self.snapshot()

    def stop(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                self.status["state"] = "menghentikan"
                self.stop_event.set()
            return self.snapshot()

    def _run(self, ports, stream, writer, interval, stop, study_mode=False, outside_mode='study'):
        start = time.monotonic()
        state, message = "selesai", "Rekaman dihentikan."
        study = Study() if study_mode else None
        stability = RunningStability(ORDER) if study_mode else None
        last_scan, last_scan_at, uptimes = None, None, [None, None]
        last_statuses, repeated, long_gaps = None, 0, 0
        event_stream = None
        def event(kind, detail):
            event_stream.write(json.dumps({'waktu_utc': utc(), 'kind': kind, 'detail': detail}, ensure_ascii=False) + '\n')
            event_stream.flush()
            os.fsync(event_stream.fileno())
        def fail_with_row(row, message):
            row.update(fase='error', kejadian=message)
            writer.writerow(row)
            stream.flush()
            os.fsync(stream.fileno())
            with self.lock:
                self.status.update(count=self.status['count'] + 1, latest=row)
            raise RuntimeError(message)
        try:
            event_stream = Path(stream.name).with_suffix('.events.jsonl').open('x', encoding='utf-8', newline='\n')
            event('mulai', {'study': study_mode, 'interval': interval, 'outside_mode': outside_mode})
            legacy = LegacyOutside(ports[1]) if study and outside_mode == 'gld2_legacy' else None
            if legacy:
                legacy.prepare()
                first_outside, _, _ = legacy.poll()
                if not fresh_environment(first_outside):
                    raise RuntimeError('SHT40 GLD luar tidak valid atau tidak segar sebelum pendinginan')
                event('gl_diluar', {'mode': outside_mode, 'catu': 'GET_STATUS 24v', 'period_seconds': legacy.period})
            if study:
                set_power(ports[0], False)
                event('perintah_power', {'enabled': False, 'ack': 'ok', 'readback': 'menunggu'})
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                while not stop.is_set():
                    tick = time.monotonic()
                    futures = [pool.submit(poll, ports[0]),
                               pool.submit(legacy.poll) if legacy else pool.submit(poll, ports[1])]
                    results, errors = [], []
                    for role, future in zip(('dalam', 'luar'), futures):
                        try:
                            results.append(future.result())
                        except Exception as exc:
                            results.append(None)
                            errors.append(f'{role}: {exc}')
                    a, b = results
                    if errors:
                        # Preserve an independently received board sample even
                        # when the other transport fails; never synthesize it.
                        row = {'waktu_utc': utc(), 'detik_sejak_mulai': round(time.monotonic() - start, 3),
                               'dalam_status': 'tidak_ada_data', 'luar_status': 'tidak_ada_data'}
                        for role, result in zip(('dalam', 'luar'), results):
                            if result is not None:
                                obj, stamp, _ = result
                                row[f'{role}_waktu_utc'] = stamp
                                row.update(project(obj, role))
                        fail_with_row(row, 'Koneksi telemetri gagal: ' + '; '.join(errors))
                    row = {"waktu_utc": utc(), "detik_sejak_mulai": round(time.monotonic() - start, 3),
                           "dalam_waktu_utc": a[1], "luar_waktu_utc": b[1],
                           "selisih_waktu_ms": round(abs(a[2] - b[2]) / 1e6, 1)}
                    row.update(project(a[0], "dalam"))
                    row.update(project(b[0], "luar"))
                    action = None
                    if study:
                        now = time.monotonic()
                        for index, obj in enumerate((a[0], b[0])):
                            uptime = obj.get('uptimeMs')
                            if not isinstance(uptime, int) or (uptimes[index] is not None and uptime < uptimes[index]):
                                fail_with_row(row, 'Board restart atau uptime tidak tersedia; sesi tidak lengkap')
                            uptimes[index] = uptime
                        if row['dalam_status'] != 'ok' or row['luar_status'] != 'ok':
                            fail_with_row(row, 'SHT40 tidak valid; sesi tidak lengkap')
                        if not fresh_environment(a[0]) or not fresh_environment(b[0]):
                            if not fresh_environment(a[0]): row['dalam_status'] = 'kedaluwarsa'
                            if not fresh_environment(b[0]): row['luar_status'] = 'kedaluwarsa'
                            fail_with_row(row, 'SHT40 kedaluwarsa atau umur sampel tidak tersedia; sesi tidak lengkap')
                        if type(a[0].get('studyFan')) is not bool or (not legacy and type(b[0].get('studyFan')) is not bool):
                            fail_with_row(row, 'Firmware studi dua board belum terdeteksi pada kedua GLD')
                        row['catu_24v_dalam'] = a[0].get('study24v', '')
                        row['catu_24v_luar'] = b[0].get('_legacy24v', '') if legacy else b[0].get('study24v', '')
                        row['catu_24v_luar_sumber'] = 'GET_STATUS' if legacy else 'study24v'
                        row['catu_24v_luar_usia_ms'] = b[0].get('_legacyPowerAgeMs', '') if legacy else 0
                        row['luar_firmware_mode'] = outside_mode
                        if a[0].get('study24v') is not True or row['catu_24v_luar'] is not True:
                            fail_with_row(row, 'Catu 24 V hilang atau tidak terkonfirmasi pada salah satu GLD')
                        channel_valid = a[0].get('studyValid')
                        if (not isinstance(channel_valid, list) or len(channel_valid) != 8 or
                                any(type(value) is not bool for value in channel_valid)):
                            fail_with_row(row, 'Status validitas delapan sensor tidak tersedia')
                        row['pcf_readback_valid'] = a[0].get('studyPowerReadbackValid', '')
                        row['pcf_readback_mask'] = a[0].get('studyPowerReadbackMask', '')
                        row['pcf_readback_age_ms'] = a[0].get('studyPowerReadbackAgeMs', '')
                        power = sensor_power(a[0], study=True)
                        scan = a[0].get('telemetry', {}).get('sampleMs')
                        if power is False:
                            last_scan = scan
                        scan_new = power is True and type(scan) is int and scan != last_scan
                        fresh = scan_new and all(row[n + '_V'] != '' for n in ORDER)
                        scan_gap = scan - last_scan if scan_new and type(last_scan) is int and scan >= last_scan else ''
                        if power is True and study.phase in ('pemanasan', 'satu_jam'):
                            if not scan_new:
                                repeated += 1
                            if isinstance(scan_gap, int) and scan_gap > 1500:
                                long_gaps += 1
                        statuses = None
                        if scan_new:
                            last_scan, last_scan_at = scan, now
                        if fresh:
                            statuses = stability.update(now, [row[n + '_V'] for n in ORDER])
                            if statuses is not None:
                                last_statuses = statuses
                        elif scan_new:
                            # Persist healthy channels but never reuse prior
                            # stability after even one invalid MQ reading.
                            stability.reset()
                            last_statuses = None
                        if power is True and study.phase in ('pemanasan', 'satu_jam') and last_scan_at is not None and now - last_scan_at > 10:
                            fail_with_row(row, 'Pembacaan MQ tidak diperbarui lebih dari 10 detik')
                        if power is True and study.phase == 'pemanasan' and last_scan_at is None and now - study.warm_started > 10:
                            fail_with_row(row, 'Pembacaan MQ belum tersedia setelah sensor dinyalakan')
                        action = study.tick(now, power=power, fresh=fresh, statuses=statuses)
                        row.update(fase=study.phase, power_mq=power, kipas_dalam=a[0]['studyFan'], scan_baru=scan_new, mq_jeda_scan_ms=scan_gap,
                                   status_mq=json.dumps(statuses, ensure_ascii=False) if statuses else '', kejadian=action or '')
                        if study.phase == 'error':
                            fail_with_row(row, study.reason)
                    writer.writerow(row)
                    stream.flush()
                    os.fsync(stream.fileno())
                    with self.lock:
                        remaining = None
                        if study and study.phase == 'pendinginan':
                            remaining = max(0, round(study.cooling_seconds - (now - study.cool_started)))
                        elif study and study.phase == 'satu_jam':
                            remaining = max(0, round(study.stable_seconds - (now - study.stable_started)))
                        self.status.update(count=self.status["count"] + 1, latest=row, message="Data tersimpan", phase=study.phase if study else '',
                                           remaining=remaining, mq_status=last_statuses,
                                           repeated_snapshots=repeated, long_scan_gaps=long_gaps)
                    if action == 'nyalakan_sensor':
                        event('fase', {'action': action, 'phase': study.phase})
                        set_power(ports[0], True)
                        event('perintah_power', {'enabled': True, 'ack': 'ok', 'readback': 'menunggu'})
                    if action == 'semua_stabil':
                        event('fase', {'action': action, 'phase': study.phase, 'statuses': statuses})
                    if action == 'selesai':
                        message = 'Pendinginan, pemanasan dan satu jam selesai.'
                        break
                    stop.wait(max(0, interval - (time.monotonic() - tick)))
        except Exception as exc:
            state, message = "error", str(exc)
        finally:
            if study and state == 'selesai' and study.phase != 'selesai':
                state, message = 'tidak_lengkap', 'Rekaman dihentikan sebelum seluruh fase studi selesai.'
            for port in ports:
                try:
                    port.close()
                except Exception:
                    pass
            if event_stream is not None:
                try:
                    event('akhir', {'state': state, 'message': message, 'phase': study.phase if study else ''})
                except OSError as exc:
                    state, message = 'error', 'Catatan diagnostik gagal disimpan: ' + str(exc)
                finally:
                    event_stream.close()
            stream.close()
            with self.lock:
                self.status.update(state=state, message=message)


recorder = Recorder()
token = secrets.token_urlsafe(32)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def respond(self, code, body, content_type="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        port = self.server.server_address[1]
        host = self.headers.get("Host", "")
        return host in (f"127.0.0.1:{port}", f"localhost:{port}") and self.headers.get("Origin", f"http://{host}") == f"http://{host}"

    def do_GET(self):
        if not self.allowed():
            return self.respond(403, {"error": "forbidden"})
        path = urlsplit(self.path).path
        if path == "/":
            page = (HERE / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", token)
            return self.respond(200, page.encode(), "text/html; charset=utf-8")
        if path == "/status":
            return self.respond(200, recorder.snapshot())
        if path == "/ports":
            return self.respond(200, [{"device": p.device, "description": p.description} for p in list_ports.comports()])
        self.respond(404, {"error": "not found"})

    def do_POST(self):
        if not self.allowed() or not secrets.compare_digest(self.headers.get("X-Recorder-Token", ""), token):
            return self.respond(403, {"error": "forbidden"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 4096:
                raise ValueError("Permintaan terlalu besar")
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/start":
                result = recorder.start(body.get("inside"), body.get("outside"), body.get("interval"), body.get('study') is True, body.get('outside_mode', 'study'))
            elif self.path == "/stop":
                result = recorder.stop()
            else:
                return self.respond(404, {"error": "not found"})
            self.respond(200, result)
        except (ValueError, OSError, serial.SerialException) as exc:
            self.respond(400, {"error": str(exc)})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 5186), Handler)
    print("Perekam dua board: http://127.0.0.1:5186", flush=True)
    print("Biarkan jendela ini terbuka selama rekaman.", flush=True)
    server.serve_forever()
