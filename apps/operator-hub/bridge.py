#!/usr/bin/env python3
"""Operator Hub: single entry point that launches the GLD, CH, and Gateway
operator bridges as child processes and serves a tab-switcher UI that iframes
each one on its own port.

This process does not touch serial ports, MQTT, or firmware upload itself -
it only spawns the three existing bridge.py scripts (each already a complete,
independently launchable app) and reports their /api/health status to the UI
via /api/status, since the browser can't read that cross-origin (each child's
CORS allowlist is same-origin only).
"""

from __future__ import annotations

import argparse
import hmac
import ipaddress
import json
import os
import re
import secrets
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HUB_DIR = Path(__file__).resolve().parent
if str(HUB_DIR) not in sys.path:
    # Embedded Python commonly runs in isolated mode and omits the script
    # directory from sys.path, so add this local module directory explicitly.
    sys.path.insert(0, str(HUB_DIR))

from preflight import _port_available, print_report, run_preflight

APPS_DIR = HUB_DIR.parent
ARCHIVE_APPS_DIR = APPS_DIR.parent / "archive" / "apps"
# Only this directory is served over HTTP. bridge.py, preflight.py,
# firmware-packages/, and the README stay outside the web root.
PUBLIC_DIR = HUB_DIR / "public"
# Kept outside apps/operator-hub entirely so it can never be served, even by
# mistake, alongside the static UI.
RUNTIME_DIR = ARCHIVE_APPS_DIR / "runtime" / "operator-hub"
BROKER_CREDENTIALS_PATH = RUNTIME_DIR / "credentials.local.json"

# The child bridges accept unauthenticated serial, MQTT, and firmware-flash
# commands from same-origin requests. Binding any of them - and therefore the
# Hub that forwards its own --host to them - to a LAN-reachable address would
# expose all of that to the network. Loopback only, always.
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}

CHILD_APPS = {
    "gld": {
        "dir": APPS_DIR / "gld-operator",
        "port": 5174,
        "extra_args": [],
        "label": "GLD Operator",
        "appId": "gld-operator",
    },
    "ch": {
        "dir": APPS_DIR / "ch-operator",
        "port": 5273,
        "extra_args": [],
        "label": "CH Operator",
        "appId": "ch-operator",
    },
    "gw": {
        "dir": APPS_DIR / "gw-operator",
        "port": 5373,
        "extra_args": [],
        "label": "Gateway Operator",
        "appId": "gw-operator",
    },
}

CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
child_processes: dict[str, subprocess.Popen] = {}
mqtt_degraded = False
HUB_API_TOKEN = secrets.token_urlsafe(32)
simple_activity: list[dict[str, object]] = []
simple_activity_lock = threading.Lock()

BOARD_FORM_FACTORS = (
    {"value": "v1", "label": "V1 - Rectangle (kecil)"},
    {"value": "v2", "label": "V2 - Circle (besar)"},
    {"value": "v3", "label": "V3 - Rectangle (kecil, WDT)"},
    {"value": "small", "label": "Rectangle (kecil)"},
    {"value": "large", "label": "Circle (besar)"},
)
GATEWAY_MQTT_TRANSPORTS = (
    {"value": "non_tls", "label": "MQTT non-TLS"},
    {"value": "tls", "label": "MQTT over TLS"},
)
GLD4_CYCLE_BENCH_ENV = "gld_atex_model_1_24v_cycle_candidate"
GLD4_DATASET_BENCH_ENV = "gld_atex_model_1_workflow_candidate"
GLD4_THERMAL_STUDY_ENV = "gld4_dual_thermal_study"
GLD4_MODEL_BENCH_ENVIRONMENTS = {f"gld_atex_model_{model}_running_dataset_candidate": model for model in (1, 2, 3)}
GLD4_BENCH_ENVIRONMENTS = {GLD4_CYCLE_BENCH_ENV, GLD4_DATASET_BENCH_ENV, GLD4_THERMAL_STUDY_ENV, *GLD4_MODEL_BENCH_ENVIRONMENTS}
# Older choices remain valid targets for an already open client and recovery,
# but the new picker should only present the three current model choices.
HIDDEN_GLD_PICKER_ENVIRONMENTS = {GLD4_CYCLE_BENCH_ENV, GLD4_DATASET_BENCH_ENV, GLD4_THERMAL_STUDY_ENV, "gld_atex"}
GLD_FIRMWARE_MODELS = (
    {
        "value": "gld",
        "label": "GasleakDetector - GLD1 (GPIO41 Lamp & Buzzer)",
        "environment": "gld",
    },
    {"value": "model_1", "label": "Model 1 - Board 1", "environment": "gld_model_1"},
    {"value": "model_2", "label": "Model 2 - Board 2", "environment": "gld_model_2"},
    {"value": "model_3", "label": "Model 3 - Board 3", "environment": "gld_model_3"},
    {"value": "model_1_dataset_wifi", "label": "GLD1 Model 1 - Hotspot Dataset 500 ms (mode khusus)", "environment": "gld_model_1_dataset_wifi"},
    {"value": "model_2_dataset_wifi", "label": "GLD1 Model 2 - Hotspot Dataset 500 ms (mode khusus)", "environment": "gld_model_2_dataset_wifi"},
    {"value": "model_3_dataset_wifi", "label": "GLD1 Model 3 - Hotspot Dataset 500 ms (mode khusus)", "environment": "gld_model_3_dataset_wifi"},
    {"value": "model_1_dataset_replay_wifi", "label": "GLD1 Model 1 - Hotspot buffer 5 menit (tahap 2)", "environment": "gld_model_1_dataset_replay_wifi"},
    {"value": "model_2_dataset_replay_wifi", "label": "GLD1 Model 2 - Hotspot buffer 5 menit (tahap 2)", "environment": "gld_model_2_dataset_replay_wifi"},
    {"value": "model_3_dataset_replay_wifi", "label": "GLD1 Model 3 - Hotspot buffer 5 menit (tahap 2)", "environment": "gld_model_3_dataset_replay_wifi"},
    {"value": "gld_v2", "label": "GasleakDetector - Board V2", "environment": "gld_v2"},
    {"value": "model_1_h2_dataset_workflow_wifi", "label": "Model 1 (H2, LPG, Clean Air)", "environment": "gld_model_1_h2_dataset_workflow_wifi"},
    {"value": "model_1_dataset_workflow_wifi", "label": "GLD1 Model 1 - Hotspot Wizard Dataset", "environment": "gld_model_1_dataset_workflow_wifi"},
    {"value": "model_2_dataset_workflow_wifi", "label": "GLD1 Model 2 - Hotspot Wizard Dataset", "environment": "gld_model_2_dataset_workflow_wifi"},
    {"value": "model_3_dataset_workflow_wifi", "label": "GLD1 Model 3 - Hotspot Wizard Dataset", "environment": "gld_model_3_dataset_workflow_wifi"},
    {"value": "gld_atex", "label": "GasleakDetector - GLD ATEX (GPIO7 fan)", "environment": "gld_atex"},
    {"value": "gld4_cycle_bench", "label": "GLD4 Model 1 - Siklus 24V (kandidat uji)",
     "environment": "gld_atex_model_1_24v_cycle_candidate"},
    {"value": "gld4_dataset_bench", "label": "GLD4 Model 1 - Dataset Wi-Fi (kandidat uji)",
     "environment": "gld_atex_model_1_workflow_candidate"},
    {"value": "gld4_thermal_study", "label": "GLD4 - Uji dua board", "environment": GLD4_THERMAL_STUDY_ENV},
    *({"value": f"gld4_model_{model}_bench", "label": f"GLD4 Model {model}", "environment": environment}
      for environment, model in GLD4_MODEL_BENCH_ENVIRONMENTS.items()),
    *({"value": f"atex_model_{model}_dataset_workflow_wifi", "label": f"GLD ATEX Model {model} - Board {model}",
       "environment": f"gld_atex_model_{model}_dataset_workflow_wifi"} for model in (1, 2, 3)),
)
GLD_DATASET_WIFI_ENVIRONMENTS = frozenset({
    "gld_model_1_dataset_wifi", "gld_model_2_dataset_wifi", "gld_model_3_dataset_wifi",
})
GLD_DATASET_REPLAY_ENVIRONMENTS = frozenset({
    "gld_model_1_dataset_replay_wifi", "gld_model_2_dataset_replay_wifi", "gld_model_3_dataset_replay_wifi",
})
ATEX_WORKFLOW_MODELS = {f"gld_atex_model_{model}_dataset_workflow_wifi": model for model in (1, 2, 3)}
GLD_DATASET_WORKFLOW_ENVIRONMENTS = (frozenset(f"gld_model_{model}_dataset_workflow_wifi" for model in (1, 2, 3))
                                     | frozenset(ATEX_WORKFLOW_MODELS) | {"gld_model_1_h2_dataset_workflow_wifi"})
FIRMWARE_ENVIRONMENTS = {
    "ch": {
        "v1": "ch_v1", "v2": "ch_v2", "v3": "ch_v3",
        "small": "ch_small",
        "large": "ch_large",
    },
    "gw": {
        "v1": {"non_tls": "gw_v1"},
        "v2": {"non_tls": "gw_v2"},
        "v3": {"non_tls": "gw_v3"},
        "small": {"non_tls": "gw_small", "tls": "gw_small_tls"},
        "large": {"non_tls": "gw_large", "tls": "gw_large_tls"},
    },
}
TLS_CA_PEM_MIN_BYTES = 256
TLS_CA_PEM_MAX_BYTES = 3900
TLS_NTP_HOST_MAX_CHARS = 64
GATEWAY_SERIAL_LINE_MAX_BYTES = 6143
GATEWAY_TEXT_FIELD_MAX_BYTES = {
    "Wi-Fi SSID": 32,
    "Wi-Fi password": 64,
    "MQTT host": 64,
    "MQTT username": 32,
    "MQTT password": 64,
    "NTP host": 64,
}
PACKAGE_METADATA_BY_ENVIRONMENT = {
    "ch_v1": {"boardShape": "rectangle"},
    "ch_v2": {"boardShape": "circle"},
    "ch_v3": {"boardShape": "rectangle"},
    "gw_v1": {"boardShape": "rectangle", "mqttTransport": "non_tls"},
    "gw_v2": {"boardShape": "circle", "mqttTransport": "non_tls"},
    "gw_v3": {"boardShape": "rectangle", "mqttTransport": "non_tls"},
    "ch_small": {"boardShape": "rectangle"},
    "ch_large": {"boardShape": "circle"},
    "gw_small": {"boardShape": "rectangle", "mqttTransport": "non_tls"},
    "gw_large": {"boardShape": "circle", "mqttTransport": "non_tls"},
    "gw_small_tls": {"boardShape": "rectangle", "mqttTransport": "tls"},
    "gw_large_tls": {"boardShape": "circle", "mqttTransport": "tls"},
}
VERSIONED_PACKAGE_NAMES = {
    **{f"ch_v{version}": "candidate-hello-ack-20261116" for version in (1, 2, 3)},
    **{f"gw_v{version}": "candidate-board-20261116" for version in (1, 2, 3)},
}


def firmware_package_api_path(environment: str) -> str:
    """Use the same pinned candidate package as the matching Expert selector."""
    name = VERSIONED_PACKAGE_NAMES.get(environment)
    return f"/api/firmware/package?env={environment}" + (f"&package={name}" if name else "")
DEFAULT_DEVICE_IDENTITIES = {
    "gld": "1001",
    "ch": "0010",
    "gw": "0001",
}


def json_response(handler: SimpleHTTPRequestHandler, payload: object, status: HTTPStatus = HTTPStatus.OK) -> None:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def validate_hub_request_headers(headers: object, bound_port: int) -> tuple[HTTPStatus, str] | None:
    """Validate the browser authority before exposing Hub API data.

    Binding to loopback is not sufficient on its own: without an exact Host
    check, a hostile DNS name that resolves to loopback can reach the Hub.  The
    accepted authorities deliberately include only the three supported
    loopback spellings and the port that this server actually bound.

    Browsers do not consistently send Origin on same-origin GET requests, so a
    missing Origin is allowed.  When Origin is present, however, it must be the
    exact HTTP origin represented by Host; accepting a different loopback alias
    would not be same-origin in browser terms.
    """
    get_all = getattr(headers, "get_all", None)
    if not callable(get_all):
        return HTTPStatus.MISDIRECTED_REQUEST, "invalid Host header"

    host_values = get_all("Host") or []
    if len(host_values) != 1:
        return HTTPStatus.MISDIRECTED_REQUEST, "exactly one Host header is required"

    authority = str(host_values[0]).strip().lower()
    allowed_authorities = {
        f"127.0.0.1:{bound_port}",
        f"localhost:{bound_port}",
        f"[::1]:{bound_port}",
    }
    if authority not in allowed_authorities:
        return HTTPStatus.MISDIRECTED_REQUEST, "Host must be an approved loopback authority on the bound port"

    origin_values = get_all("Origin") or []
    if len(origin_values) > 1:
        return HTTPStatus.FORBIDDEN, "multiple Origin headers are not allowed"
    if origin_values:
        origin = str(origin_values[0]).strip().lower()
        if origin != f"http://{authority}":
            return HTTPStatus.FORBIDDEN, "Origin must exactly match the Operator Hub origin"

    return None


def read_json(handler: SimpleHTTPRequestHandler, limit: int = 16 * 1024) -> dict[str, object]:
    raw_length = handler.headers.get("Content-Length", "0")
    try:
        length = int(raw_length)
    except ValueError as exc:
        raise ValueError("invalid Content-Length") from exc
    if length < 2 or length > limit:
        raise ValueError("invalid request size")
    parsed = json.loads(handler.rfile.read(length).decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("JSON object required")
    return parsed


def add_activity(device: str, action: str, detail: str) -> None:
    item = {"time": time.strftime("%H:%M:%S"), "device": device, "action": action, "detail": detail}
    with simple_activity_lock:
        simple_activity.insert(0, item)
        del simple_activity[12:]


def firmware_package_options() -> dict[str, object]:
    """Return the server-authoritative choices rendered by Simple Hub.

    Package environment names are derived from these choices; the browser
    never submits an arbitrary environment string.
    """
    selectable_environments = [
        *(str(model["environment"]) for model in GLD_FIRMWARE_MODELS),
        *FIRMWARE_ENVIRONMENTS["ch"].values(),
        *(
            environment
            for transports in FIRMWARE_ENVIRONMENTS["gw"].values()
            for environment in transports.values()
        ),
    ]
    packages = {
        environment: package_manifest_summary(environment)
        for environment in selectable_environments
    }
    return {
        "gld": {
            "models": [dict(model) for model in GLD_FIRMWARE_MODELS
                       if model["environment"] not in HIDDEN_GLD_PICKER_ENVIRONMENTS
                       and model["environment"] not in ATEX_WORKFLOW_MODELS],
            "environments": {
                str(model["value"]): str(model["environment"])
                for model in GLD_FIRMWARE_MODELS
            },
            "packages": {
                str(model["environment"]): packages[str(model["environment"])]
                for model in GLD_FIRMWARE_MODELS
            },
        },
        "ch": {
            "boards": [dict(option) for option in BOARD_FORM_FACTORS],
            "environments": dict(FIRMWARE_ENVIRONMENTS["ch"]),
            "packages": {
                environment: packages[environment]
                for environment in FIRMWARE_ENVIRONMENTS["ch"].values()
            },
        },
        "gw": {
            "boards": [dict(option) for option in BOARD_FORM_FACTORS],
            "transports": [dict(option) for option in GATEWAY_MQTT_TRANSPORTS],
            "environments": {
                board: dict(transports)
                for board, transports in FIRMWARE_ENVIRONMENTS["gw"].items()
            },
            "packages": {
                environment: packages[environment]
                for transports in FIRMWARE_ENVIRONMENTS["gw"].values()
                for environment in transports.values()
            },
        },
    }


def resolve_firmware_environment(device: str, payload: dict[str, object]) -> dict[str, object]:
    """Resolve board/transport choices through a strict allow-list.

    Board shape is mandatory for CH and Gateway. Gateway transport is also
    mandatory. No legacy fallback may silently choose physical hardware.
    """
    if device not in {"ch", "gw"}:
        raise ValueError("board-specific firmware selection is only valid for CH or Gateway")

    raw_board = str(payload.get("boardFormFactor") or "").strip().lower()
    raw_transport = str(payload.get("mqttTransport") or "").strip().lower()
    if raw_board not in FIRMWARE_ENVIRONMENTS[device]:
        raise ValueError("boardFormFactor must identify V1, V2, V3, small or large")

    if device == "ch":
        if raw_transport:
            raise ValueError("mqttTransport is not valid for CH firmware")
        environment = FIRMWARE_ENVIRONMENTS["ch"][raw_board]
        return {
            "environment": environment,
            "boardFormFactor": raw_board,
            "mqttTransport": None,
            "legacy": False,
        }

    if raw_transport not in {"non_tls", "tls"}:
        raise ValueError("Gateway mqttTransport must be selected as non_tls or tls")
    environment = FIRMWARE_ENVIRONMENTS["gw"][raw_board].get(raw_transport)
    if not environment:
        raise ValueError("selected board and MQTT transport combination is not available")
    return {
        "environment": environment,
        "boardFormFactor": raw_board,
        "mqttTransport": raw_transport,
        "legacy": False,
    }


def expected_identity_after_upload(device: str, current_identifier: object, reset_nvs: bool) -> str:
    """Return the identity that must be observed after the selected upload.

    Identity is stored in NVS by all three product firmwares. A requested NVS
    erase therefore intentionally restores the compile-time default instead of
    preserving the currently configured identity.
    """
    if device not in DEFAULT_DEVICE_IDENTITIES:
        raise ValueError("device must be gld, ch, or gw")
    if reset_nvs:
        return DEFAULT_DEVICE_IDENTITIES[device]
    if not isinstance(current_identifier, str) or not current_identifier.strip():
        raise RuntimeError("identified device ID is required before upload")
    return current_identifier.strip().upper().removeprefix("0X")


def validate_selected_package(package: object, expected_environment: str) -> dict[str, object]:
    """Fail before flashing if the child returned a different package env."""
    if not isinstance(package, dict):
        raise RuntimeError("firmware package response is invalid")
    manifest = package.get("manifest")
    if not isinstance(manifest, dict):
        raise RuntimeError("firmware package manifest is missing")
    actual_environment = str(manifest.get("environment") or "").strip()
    if actual_environment != expected_environment:
        raise RuntimeError(
            f"firmware package environment mismatch: expected {expected_environment}, got {actual_environment or '-'}"
        )
    if not isinstance(package.get("packageFiles"), dict):
        raise RuntimeError("firmware package files are missing")
    for field, expected_value in PACKAGE_METADATA_BY_ENVIRONMENT.get(expected_environment, {}).items():
        if manifest.get(field) != expected_value:
            raise RuntimeError(
                f"firmware package {field} mismatch: expected {expected_value}, got {manifest.get(field) or '-'}"
            )
    return manifest


def validate_ntp_host(value: object) -> str:
    host = str(value or "").strip().rstrip(".")
    validate_gateway_text_field("NTP host", host, required=True)
    if len(host) > TLS_NTP_HOST_MAX_CHARS or "://" in host or "/" in host:
        raise ValueError("NTP host is required for TLS and must be at most 64 ASCII bytes")
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        labels = host.split(".")
        if any(
            not label
            or len(label) > 63
            or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?", label)
            for label in labels
        ):
            raise ValueError("NTP host is not a valid hostname or IP address")
    return host


def validate_tls_ca_pem(value: object) -> str:
    pem = str(value or "").strip()
    pem_size = len(pem.encode("utf-8"))
    if pem_size < TLS_CA_PEM_MIN_BYTES or pem_size > TLS_CA_PEM_MAX_BYTES:
        raise ValueError("Root CA PEM is required for TLS and must be 256 to 3900 bytes")
    if "PRIVATE KEY" in pem:
        raise ValueError("Root CA field must not contain a private key")
    pattern = re.compile(
        r"-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----",
        re.MULTILINE,
    )
    matches = list(pattern.finditer(pem))
    if not matches:
        raise ValueError("Root CA PEM must contain one CERTIFICATE block")
    if len(matches) != 1:
        raise ValueError("Root CA PEM must contain exactly one CERTIFICATE block")
    remainder = pattern.sub("", pem)
    if remainder.strip():
        raise ValueError("Root CA PEM contains unsupported data outside CERTIFICATE blocks")
    certificates: list[str] = []
    for match in matches:
        certificate = match.group(0).strip()
        try:
            der = ssl.PEM_cert_to_DER_cert(certificate)
        except Exception as exc:
            raise ValueError("Root CA PEM contains an invalid certificate") from exc
        # Re-emit one canonical PEM block. This removes legal but potentially
        # enormous whitespace and makes the exact serial payload predictable.
        canonical = ssl.DER_cert_to_PEM_cert(der).strip()
        canonical_size = len(canonical.encode("utf-8"))
        if canonical_size < TLS_CA_PEM_MIN_BYTES or canonical_size > TLS_CA_PEM_MAX_BYTES:
            raise ValueError(
                "Canonical Root CA PEM must be 256 to 3900 bytes for Gateway firmware"
            )
        certificates.append(canonical)
    return "\n".join(certificates)


def validate_gateway_text_field(name: str, value: str, *, required: bool = False) -> str:
    if "\x00" in value:
        raise ValueError(f"{name} must not contain NUL characters")
    maximum = GATEWAY_TEXT_FIELD_MAX_BYTES[name]
    size = len(value.encode("utf-8"))
    if required and size == 0:
        raise ValueError(f"{name} is required")
    if size > maximum:
        raise ValueError(f"{name} must be at most {maximum} UTF-8 bytes")
    return value


def build_gateway_json_command(command: str, config: dict[str, object]) -> str:
    line = f"{command} {json.dumps(config, separators=(',', ':'))}"
    size = len(line.encode("utf-8"))
    if size > GATEWAY_SERIAL_LINE_MAX_BYTES:
        raise ValueError(
            f"Gateway serial command is {size} bytes; firmware accepts at most "
            f"{GATEWAY_SERIAL_LINE_MAX_BYTES} bytes"
        )
    return line


def mqtt_configuration_from_payload(
    payload: dict[str, object],
    device_info: dict[str, object],
) -> tuple[dict[str, object], str]:
    """Build a safe firmware payload and enforce TLS capability markers."""
    requested = str(payload.get("mqttTransport") or "").strip().lower()
    actual = str(device_info.get("mqttTransport") or "").strip().lower()
    if not requested:
        if actual == "tls":
            raise ValueError("MQTT transport must be selected explicitly for TLS firmware")
        requested = "non_tls"  # backward-compatible request from the legacy UI
    if requested not in {"non_tls", "tls"}:
        raise ValueError("MQTT transport must be non_tls or tls")

    host_name = str(payload.get("host") or "").strip()
    username = str(payload.get("username") or "")
    password = str(payload.get("password") or "")
    try:
        port = int(payload.get("port"))
    except (TypeError, ValueError) as exc:
        raise ValueError("MQTT port is required") from exc
    validate_gateway_text_field("MQTT host", host_name, required=True)
    validate_gateway_text_field("MQTT username", username)
    validate_gateway_text_field("MQTT password", password)
    if not 1 <= port <= 65535:
        raise ValueError("MQTT host and port are required")

    config: dict[str, object] = {
        "host": host_name,
        "port": port,
        "username": username,
        "password": password,
    }
    raw_ca = str(payload.get("tlsCaPem") or "").strip()
    raw_ntp = str(payload.get("ntpHost") or "").strip()
    if requested == "tls":
        if actual != "tls" or device_info.get("tlsCapable") is not True:
            raise RuntimeError("connected Gateway does not explicitly identify as TLS-capable TLS firmware")
        config["tlsCaPem"] = validate_tls_ca_pem(raw_ca)
        config["ntpHost"] = validate_ntp_host(raw_ntp)
    else:
        if actual == "tls":
            raise RuntimeError("connected Gateway identifies as TLS firmware; select MQTT over TLS")
        if raw_ca or raw_ntp:
            raise ValueError("Root CA PEM and NTP host are only valid when MQTT over TLS is selected")
    # Validate the exact JSON representation now, including escaping overhead,
    # before any secret-bearing line is handed to the child serial bridge.
    build_gateway_json_command("SET_MQTT_CONFIG_JSON", config)
    return config, requested


def requires_gld1_nvs_reset_before_boot(manifest: dict[str, object]) -> bool:
    source = manifest.get("source")
    return (
        manifest.get("environment") in {"gld", "gld_model_1", "gld_model_2", "gld_model_3"}
        and manifest.get("firmwareVersion") == "0.8.38"
        and isinstance(source, dict)
        and source.get("gitCommit") == "69a493c32d2500134a21e029820cd4addea1794a"
    )


def require_atex_release(environment: str) -> None:
    """Hard-coded release gate; opening it requires a reviewed source change."""
    if environment == "gld_atex" or environment in ATEX_WORKFLOW_MODELS:
        raise RuntimeError("ATEX upload held: integration and device release gates are not complete")


def validated_atex_evidence(package: object, environment: str) -> dict[str, object]:
    """Accept only exact model/hash evidence returned by the GLD child verifier."""
    if environment not in ATEX_WORKFLOW_MODELS or not isinstance(package, dict):
        raise RuntimeError("invalid ATEX package response")
    manifest, evidence = package.get("manifest"), package.get("atexEvidence")
    if not isinstance(manifest, dict) or not isinstance(evidence, dict):
        raise RuntimeError("ATEX package validation evidence unavailable")
    files = manifest.get("flashFiles")
    firmware = [item for item in files if isinstance(item, dict) and item.get("path") == "firmware.bin"] if isinstance(files, list) else []
    if (manifest.get("environment") != environment or evidence.get("environment") != environment or
            manifest.get("boardProfile") != "GLD ATEX MotherBoardGLDVer2 / GPIO7 fan" or
            evidence.get("boardProfile") != manifest.get("boardProfile") or
            manifest.get("capabilities") != {"nativeSerial": True, "datasetWifi": True} or
            type(evidence.get("model")) is not int or evidence["model"] != ATEX_WORKFLOW_MODELS[environment] or
            len(firmware) != 1 or evidence.get("firmwareSha256") != firmware[0].get("sha256") or
            not isinstance(evidence.get("profileId"), str) or not evidence["profileId"]):
        raise RuntimeError("ATEX package validation evidence mismatch")
    return evidence


def validated_gld4_bench_profile(package: dict[str, object], manifest: dict[str, object]) -> str:
    """Tie device readback to the child-verified application image."""
    evidence = package.get("gld4BenchEvidence")
    files = manifest.get("flashFiles")
    if not isinstance(evidence, dict) or not isinstance(files, list) or len(files) not in (1, 4):
        raise RuntimeError("GLD4 candidate validation evidence unavailable")
    file = files[-1]
    profile = evidence.get("profileId")
    digest = evidence.get("sha256")
    if (not isinstance(file, dict) or file.get("path") != "firmware.bin" or
            file.get("offset") != "0x00010000" or
            not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None or
            digest != file.get("sha256") or not isinstance(profile, str) or not profile):
        raise RuntimeError("GLD4 candidate validation evidence mismatch")
    return profile


def package_manifest_summary(environment: str) -> dict[str, object]:
    """Read one exact selectable package manifest without breaking overview.

    The legacy ``gld``, ``ch``, and ``gw`` aliases are deliberately not
    resolved here. Callers must pass the exact environment selected by the
    operator-facing catalog.
    """
    package_name = VERSIONED_PACKAGE_NAMES.get(environment, "latest")
    manifest_path = HUB_DIR / "firmware-packages" / environment / package_name / "manifest.json"
    summary: dict[str, object] = {
        "environment": environment,
        "available": False,
        "firmwareVersion": None,
        "protocolVersion": None,
    }
    if environment == "gld_atex" or environment in ATEX_WORKFLOW_MODELS:
        try:
            require_atex_release(environment)
        except RuntimeError:
            summary["error"] = "ATEX release gate is not complete"
            return summary
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        summary["error"] = "manifest missing"
        return summary
    except (OSError, UnicodeError, json.JSONDecodeError):
        summary["error"] = "manifest unreadable or invalid"
        return summary
    if not isinstance(manifest, dict):
        summary["error"] = "manifest root is not an object"
        return summary
    if str(manifest.get("environment") or "") != environment:
        summary["error"] = "manifest environment mismatch"
        return summary
    version = str(manifest.get("firmwareVersion") or "").strip()
    if not version:
        summary["error"] = "firmwareVersion missing"
        return summary
    if environment in ATEX_WORKFLOW_MODELS:
        try:
            package = child_request("127.0.0.1", "gld", "GET", f"/api/firmware/package?env={environment}")
            if package.get("manifest") != manifest:
                raise RuntimeError("ATEX manifest changed during validation")
            validated_atex_evidence(package, environment)
        except Exception:
            summary["error"] = "ATEX package validation unavailable or failed"
            return summary
    summary.update(
        {
            "available": True,
            "firmwareVersion": version,
            "protocolVersion": manifest.get("protocolVersion"),
            "requiresNvsResetBeforeBoot": requires_gld1_nvs_reset_before_boot(manifest),
            "completeFlashSet": isinstance(manifest.get("flashFiles"), list) and len(manifest["flashFiles"]) == 4,
        }
    )
    return summary


def child_request(
    host: str,
    device: str,
    method: str,
    path: str,
    payload: dict[str, object] | None = None,
    timeout: float = 12.0,
) -> dict[str, object]:
    """Server-side allow-listed proxy. Child CSRF tokens never reach the UI."""
    cfg = CHILD_APPS[device]
    base = f"http://{host}:{cfg['port']}"
    try:
        with urllib.request.urlopen(f"{base}/api/health", timeout=2) as health:
            token = json.loads(health.read().decode("utf-8")).get("csrfToken")
        if not isinstance(token, str) or len(token) < 16:
            raise RuntimeError("child bridge did not provide an API token")
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(f"{base}{path}", data=body, method=method)
        req.add_header("X-GLD-Bridge-Token" if device == "gld" else "X-CH-Bridge-Token" if device == "ch" else "X-GW-Bridge-Token", token)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as response:
            parsed = json.loads(response.read().decode("utf-8"))
            return parsed if isinstance(parsed, dict) else {"result": parsed}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(detail or f"child request failed ({exc.code})") from exc


def child_event_request(host: str, device: str):
    """Open a child SSE stream without exposing its CSRF token to the UI."""
    cfg = CHILD_APPS[device]
    base = f"http://{host}:{cfg['port']}"
    with urllib.request.urlopen(f"{base}/api/health", timeout=2) as health:
        token = json.loads(health.read().decode("utf-8")).get("csrfToken")
    if not isinstance(token, str) or len(token) < 16:
        raise RuntimeError("child bridge did not provide an API token")
    req = urllib.request.Request(f"{base}/api/events", method="GET")
    req.add_header("X-GLD-Bridge-Token" if device == "gld" else "X-CH-Bridge-Token" if device == "ch" else "X-GW-Bridge-Token", token)
    return urllib.request.urlopen(req, timeout=30)


def recent_matching(host: str, device: str, prefix: str, after: int, timeout: float = 5.0) -> dict[str, object] | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        recent = child_request(host, device, "GET", f"/api/serial/recent?slot=1&after={after}")
        for item in recent.get("lines", []):
            line = str(item.get("line", ""))
            if line.startswith(prefix):
                raw = line[len(prefix):].strip()
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    continue
        time.sleep(0.15)
    return None


def recent_line_sequence(host: str, device: str, prefixes: str | tuple[str, ...], after: int, timeout: float = 5.0) -> int | None:
    """Wait for a non-JSON serial milestone and return its sequence number."""
    expected = (prefixes,) if isinstance(prefixes, str) else prefixes
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        recent = child_request(host, device, "GET", f"/api/serial/recent?slot=1&after={after}")
        for item in recent.get("lines", []):
            if str(item.get("line", "")).startswith(expected):
                return int(item.get("sequence") or after)
        time.sleep(0.15)
    return None


def simple_device_state(host: str, device: str, query: bool = False, *, info_timeout: float = 2.5) -> dict[str, object]:
    status = child_request(host, device, "GET", "/api/serial/status?slot=1")
    state: dict[str, object] = {"device": device, "connected": bool(status.get("connected")), "port": status.get("port"), "info": None}
    if device == "gld":
        state["telemetryStream"] = status.get("telemetryStream")
    if not state["connected"]:
        return state
    recent = child_request(host, device, "GET", "/api/serial/recent?slot=1&after=0")
    after = int(recent.get("sequence") or 0)
    if query:
        command = "GET_GATEWAY_ADDRESS" if device == "gw" else "GET_INFO"
        child_request(host, device, "POST", "/api/serial/write", {"slot": 1, "line": command})
    prefix = "GW_GATEWAY_ADDRESS_JSON" if device == "gw" else "GLD_INFO_JSON" if device == "gld" else "CH_INFO_JSON"
    info = recent_matching(host, device, prefix, after if query else 0, info_timeout if query else 0.1)
    if device == "gw" and query and info:
        current = child_request(host, device, "GET", "/api/serial/recent?slot=1&after=0")
        child_request(host, device, "POST", "/api/serial/write", {"slot": 1, "line": "GET_STATUS"})
        runtime = recent_matching(host, device, "GW_STATUS_JSON", int(current.get("sequence") or 0), 2.5)
        if runtime:
            info.update(runtime)
    elif device == "gld" and query and info:
        current = child_request(host, device, "GET", "/api/serial/recent?slot=1&after=0")
        child_request(host, device, "POST", "/api/serial/write", {"slot": 1, "line": "GET_STATUS"})
        runtime = recent_matching(host, device, "GLD_STATUS_JSON", int(current.get("sequence") or 0), 2.5)
        if runtime:
            # Keep the identity/configuration fields from GLD_INFO_JSON and add
            # the fresh runtime contract from GLD_STATUS_JSON. Alarm controls
            # must never be enabled from an old cached status line.
            info.update(runtime)
            if "radioReady" not in info:
                lora = runtime.get("lora")
                if isinstance(lora, dict) and isinstance(lora.get("beginState"), (int, float)):
                    info["radioReady"] = lora["beginState"] == 0
    state["info"] = info
    return state


def wait_for_readback(host: str, device: str, port: str, timeout: float = 20.0) -> dict[str, object]:
    """After a deliberate reboot/flash, wait for the serial device then read its identity again."""
    deadline = time.monotonic() + timeout
    last_error = "device did not reappear"
    while time.monotonic() < deadline:
        time.sleep(1.0)
        try:
            state = simple_device_state(host, device, query=True)
            if state.get("connected") and state.get("info"):
                return state
        except Exception as exc:
            last_error = str(exc)
        try:
            child_request(host, device, "POST", "/api/serial/disconnect", {"slot": 1})
            child_request(host, device, "POST", "/api/serial/connect", {"slot": 1, "port": port, "baud": 115200})
        except Exception as exc:
            last_error = str(exc)
    raise RuntimeError(f"device did not return for verified read-back: {last_error}")


def read_atex_identity(host: str, state: dict[str, object], port: str, target_id: str) -> dict[str, object]:
    stream = state.get("telemetryStream")
    if (str(state.get("port") or "").upper() != port.upper() or
            not isinstance(stream, str) or not stream):
        raise RuntimeError("ATEX serial stream or port changed during verification")
    challenge = {"slot": 1, "port": port, "targetDeviceId": target_id}
    try:
        result = child_request(host, "gld", "POST", "/api/serial/atex-identity", challenge, timeout=15.0)
    except RuntimeError as exc:
        message = str(exc)
        unresolved = "serial command response is unresolved" in message
        silent = "nonce identity response timed out" in message
        if not (unresolved or silent):
            raise
        # A board busy nulling answers late or not at all and must not block
        # the upload: reopen the port once, return it to Running, verify again.
        child_request(host, "gld", "POST", "/api/serial/connect", {"slot": 1, "port": port, "baud": 115200})
        time.sleep(0.3)
        status = child_request(host, "gld", "GET", "/api/serial/status?slot=1")
        stream = status.get("telemetryStream")
        if not status.get("connected") or not isinstance(stream, str) or not stream:
            raise
        state["telemetryStream"] = stream  # caller keeps using the verified stream
        child_request(host, "gld", "POST", "/api/serial/write", {"slot": 1, "line": "SET_MODE inference"})
        time.sleep(3.0)
        result = child_request(host, "gld", "POST", "/api/serial/atex-identity", challenge, timeout=15.0)
    identity = result.get("identity")
    if (result.get("ok") is not True or result.get("telemetryStream") != stream or
            not isinstance(identity, dict) or
            re.fullmatch(r"[0-9A-F]{4}", str(identity.get("deviceId") or "")) is None or
            (target_id and identity.get("deviceId") != target_id) or
            not isinstance(identity.get("nonce"), str) or
            re.fullmatch(r"[0-9a-f]{32}", identity["nonce"]) is None):
        raise RuntimeError("ATEX serial stream changed or nonce identity invalid")
    return identity


def wait_for_atex_readback(host: str, port: str, target_id: str, timeout: float = 35.0) -> dict[str, object]:
    """Connect before, never retry after, one backend-leased nonce challenge."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = child_request(host, "gld", "GET", "/api/serial/status?slot=1")
        if state.get("connected"):
            identity = read_atex_identity(host, state, port, target_id)
            return {"device": "gld", "connected": True, "port": port,
                    "info": {**identity, "model": {"profileId": identity.get("modelProfileId")}}}
        try:
            child_request(host, "gld", "POST", "/api/serial/connect", {"slot": 1, "port": port, "baud": 115200})
        except Exception:
            pass
        time.sleep(1.0)
    raise RuntimeError("ATEX device did not return for verified read-back")


def send_and_confirm(host: str, device: str, line: str, ack_marker: str) -> dict[str, object]:
    before = child_request(host, device, "GET", "/api/serial/recent?slot=1&after=0")
    sequence = int(before.get("sequence") or 0)
    sent = child_request(host, device, "POST", "/api/serial/write", {"slot": 1, "line": line})
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        recent = child_request(host, device, "GET", f"/api/serial/recent?slot=1&after={sequence}")
        for item in recent.get("lines", []):
            text = str(item.get("line", ""))
            if "status=error" in text or "status=rejected" in text or '"status":"error"' in text or '"status":"rejected"' in text:
                raise RuntimeError(f"device rejected configuration: {text}")
            if ack_marker not in text:
                continue
            return {"sent": sent, "ack": text}
        time.sleep(0.15)
    raise RuntimeError("command sent but no firmware ACK was received; do not assume configuration was saved")


def require_gld_alarm_control(state: dict[str, object]) -> dict[str, object]:
    """Return a complete, current GLD alarm-control contract or fail closed."""
    if not state.get("connected") or not isinstance(state.get("info"), dict):
        raise RuntimeError("connect and identify the GLD first")
    info = state["info"]
    alarm = info.get("alarmControl")
    if not isinstance(alarm, dict) or alarm.get("available") is not True:
        raise RuntimeError("connected GLD firmware does not expose physical alarm control")
    if alarm.get("mode") not in {"auto", "manual"}:
        raise RuntimeError("GLD alarm status does not contain a valid AUTO/MANUAL mode")
    for field in (
        "modePersisted",
        "sessionOnly",
        "resetsToAutoOnBoot",
        "manualCommanded",
        "inferenceAlarm",
        "physicalCommanded",
    ):
        if type(alarm.get(field)) is not bool:
            raise RuntimeError(f"GLD alarm status is incomplete: {field} is not boolean")
    if alarm.get("modePersisted") is not False or alarm.get("sessionOnly") is not True:
        raise RuntimeError("GLD alarm-mode contract must be volatile and session-only")
    if alarm.get("resetsToAutoOnBoot") is not True:
        raise RuntimeError("GLD alarm-mode contract does not guarantee AUTO after reboot")
    output_drive = alarm.get("outputDrive")
    external_pattern = alarm.get("externalDevicePattern")
    if output_drive == "steady_24v":
        if external_pattern != "self_pulsed_1s_on_1s_off":
            raise RuntimeError("GLD external alarm pattern contract is missing or incompatible")
    elif output_drive == "active_high_gpio48_steady":
        if (external_pattern != "steady_high_while_alarm" or alarm.get("singleTrigger") is not True or
                alarm.get("requiresExternalPullup") is not False or
                type(alarm.get("outputPin")) is not int or alarm["outputPin"] != 48 or
                alarm.get("gpio48CommandLevel") != ("HIGH" if alarm["physicalCommanded"] else "LOW")):
            raise RuntimeError("GLD1 GPIO48 alarm contract is missing or incompatible")
    elif output_drive == "active_high_gpio41_steady":
        if (
            external_pattern != "steady_high_while_alarm"
            or alarm.get("singleTrigger") is not True
        ):
            raise RuntimeError("GLD1 steady GPIO41 alarm contract is missing or incompatible")
    elif output_drive == "active_low_gpio41_uln2003_pullup":
        if (
            external_pattern != "steady_high_while_alarm"
            or alarm.get("singleTrigger") is not True
            or alarm.get("requiresExternalPullup") is not True
        ):
            raise RuntimeError("GLD1 J2 external pull-up alarm contract is missing or incompatible")
        commanded = alarm["physicalCommanded"]
        if (
            alarm.get("gpio41CommandLevel") != ("LOW" if commanded else "HIGH")
            or alarm.get("j2LampExpectedLevel") != ("HIGH" if commanded else "LOW")
        ):
            raise RuntimeError("GLD1 J2 pull-up commanded/expected levels are inconsistent")
    else:
        raise RuntimeError("GLD alarm output-drive contract is missing or incompatible")
    return alarm


def wait_for_gateway_mqtt_ready(
    host: str,
    expected_transport: str,
    timeout: float = 60.0,
) -> dict[str, object]:
    """Wait for asynchronous Wi-Fi/NTP/TLS/MQTT startup with a firm bound."""
    deadline = time.monotonic() + timeout
    last_info: dict[str, object] = {}
    while time.monotonic() < deadline:
        state = simple_device_state(host, "gw", query=True)
        info = state.get("info") if isinstance(state.get("info"), dict) else {}
        if info:
            last_info = info
            actual_transport = str(info.get("mqttTransport") or "")
            if actual_transport and actual_transport != expected_transport:
                raise RuntimeError(
                    f"Gateway reports MQTT transport {actual_transport}, expected {expected_transport}"
                )
            if expected_transport == "tls" and info.get("tlsCapable") is not True:
                raise RuntimeError("Gateway no longer identifies as TLS-capable TLS firmware")
            if bool(info.get("mqtt")):
                mqtt_test = send_and_confirm(host, "gw", "TEST_MQTT", "TEST_MQTT")
                ack = str(mqtt_test.get("ack") or "")
                if "connected=1" in ack and "subscriptions=1" in ack:
                    return {"status": info, "test": mqtt_test}
        time.sleep(1.0)

    if expected_transport == "tls":
        detail = (
            f"tlsConfigured={last_info.get('tlsConfigured')}, "
            f"timeSynchronized={last_info.get('timeSynchronized')}, "
            f"mqtt={last_info.get('mqtt')}"
        )
    else:
        detail = f"mqtt={last_info.get('mqtt')}"
    raise RuntimeError(f"Gateway MQTT did not become ready within {int(timeout)} seconds ({detail})")


def gld_boot_report(status: dict[str, object]) -> dict[str, object]:
    """Convert the firmware's GLD_STATUS_JSON boot fields into an operator report."""
    boot = status.get("bootHealth") if isinstance(status.get("bootHealth"), dict) else {}
    telemetry = status.get("telemetry") if isinstance(status.get("telemetry"), dict) else {}
    lora = status.get("lora") if isinstance(status.get("lora"), dict) else {}

    def check(label: str, ok: bool | None, detail: str) -> dict[str, object]:
        return {"label": label, "ok": ok, "detail": detail}

    ads_ready = boot.get("adsReady")
    ads_ok = ads_ready if isinstance(ads_ready, bool) else None
    ads_reason = str(boot.get("adsReason") or "")
    ads_detail = "ADS1256 siap" if ads_ok else (
        f"ADS1256 tidak siap{'; ' + ads_reason if ads_reason else ''}" if ads_ok is False else "Belum ada bukti boot ADS1256"
    )

    mcp_values = boot.get("mcpOk")
    mcp_count = sum(value is True for value in mcp_values) if isinstance(mcp_values, list) else boot.get("mcpOkCount")
    mcp_known = isinstance(mcp_count, (int, float))
    mcp_ok = int(mcp_count) >= 8 if mcp_known else None
    mcp_detail = "MCP4725 terdeteksi pada semua 8 kanal" if mcp_ok else (
        f"MCP4725 terdeteksi {int(mcp_count) if mcp_known else '?'}/8; periksa kanal TCA, alamat MCP, dan catu daya" if mcp_ok is False else "Belum ada bukti boot MCP4725"
    )

    control_values = boot.get("mcpControlOk")
    control_count = sum(value is True for value in control_values) if isinstance(control_values, list) else boot.get("mcpControlOkCount")
    control_tested = boot.get("mcpControlTested") is True
    dac_ready = boot.get("dacReady")
    dac_known = control_tested or isinstance(dac_ready, bool)
    dac_ok = (int(control_count) >= 8 if control_tested and isinstance(control_count, (int, float)) else dac_ready) if dac_known else None
    dac_detail = "Uji tulis DAC lulus pada semua kanal" if dac_ok else (
        f"Uji tulis DAC lulus {int(control_count) if isinstance(control_count, (int, float)) else 0}/8" if control_tested else "DAC tidak siap; periksa MCP4725/TCA dan catu daya"
    ) if dac_ok is False else "Belum ada bukti uji DAC"

    begin_state = lora.get("beginState")
    radio_ready = boot.get("radioReady")
    lora_known = isinstance(radio_ready, bool) or isinstance(begin_state, (int, float))
    lora_ok = (radio_ready is True or begin_state == 0) if lora_known else None
    lora_detail = "Radio LoRa siap" if lora_ok else (
        f"Radio LoRa tidak siap; begin state {begin_state}" if lora_ok is False else "Belum ada bukti boot LoRa"
    )

    ml_ready = boot.get("mlReady")
    ml_ok = ml_ready if isinstance(ml_ready, bool) else None
    ml_detail = "Model ML siap" if ml_ok else ("Model ML tidak siap; periksa artefak model dan PSRAM" if ml_ok is False else "Belum ada bukti boot model ML")

    sensor_status = telemetry.get("sensorStatus")
    sensor_valid = telemetry.get("valid")
    sensor_ok = sensor_valid is True and isinstance(sensor_status, list) and len(sensor_status) >= 8 and all(int(value) == 0 for value in sensor_status)
    sensor_known = sensor_valid is True or ads_ok is False or mcp_ok is False
    sensor_detail = "Semua 8 pembacaan sensor valid" if sensor_ok else (
        "Pembacaan sensor belum valid; selesaikan masalah ADS/MCP atau tunggu telemetri" if sensor_known else "Belum ada telemetri sensor setelah boot check"
    )

    checks = [
        check("ADS1256", ads_ok, ads_detail),
        check("MCP4725", mcp_ok, mcp_detail),
        check("DAC Control", dac_ok, dac_detail),
        check("LoRa", lora_ok, lora_detail),
        check("ML Model", ml_ok, ml_detail),
        check("Sensor Read", sensor_ok if sensor_known else None, sensor_detail),
    ]
    passed = sum(item["ok"] is True for item in checks)
    failed = sum(item["ok"] is False for item in checks)
    return {"total": len(checks), "passed": passed, "failed": failed, "unknown": len(checks) - passed - failed, "checks": checks}


def readiness_report(checks: list[dict[str, object]]) -> dict[str, object]:
    passed = sum(item["ok"] is True for item in checks)
    failed = sum(item["ok"] is False for item in checks)
    return {"total": len(checks), "passed": passed, "failed": failed, "unknown": len(checks) - passed - failed, "checks": checks}


def ch_readiness_report(info: object) -> dict[str, object]:
    data = info if isinstance(info, dict) else {}
    radio = data.get("radio") if isinstance(data.get("radio"), dict) else {}
    ch_id = str(data.get("chId") or "")
    root_id = str(data.get("rootGatewayId") or "")
    star_ready = radio.get("starReady") in (1, True)
    mesh_ready = radio.get("meshReady") in (1, True)
    checks = [
        {"label": "CH identity", "ok": bool(ch_id), "detail": ch_id or "CH ID tidak terbaca"},
        {"label": "Root Gateway", "ok": bool(root_id), "detail": root_id or "Root Gateway ID tidak terbaca"},
        {"label": "Radio STAR", "ok": star_ready, "detail": "STAR siap" if star_ready else "Radio STAR tidak siap"},
        {"label": "Radio Mesh", "ok": mesh_ready, "detail": "Mesh siap" if mesh_ready else "Radio Mesh tidak siap"},
    ]
    return readiness_report(checks)


def gateway_readiness_report(info: object) -> dict[str, object]:
    data = info if isinstance(info, dict) else {}
    gateway_id = str(data.get("gatewayId") or "")
    checks = [
        {"label": "Gateway identity", "ok": bool(gateway_id), "detail": gateway_id or "Gateway ID tidak terbaca"},
        {"label": "Radio Mesh", "ok": data.get("meshReady") in (1, True), "detail": "Mesh siap" if data.get("meshReady") in (1, True) else "Mesh tidak siap"},
        {"label": "Wi-Fi", "ok": data.get("wifi") in (1, True), "detail": "Wi-Fi tersambung" if data.get("wifi") in (1, True) else "Wi-Fi belum tersambung"},
        {"label": "MQTT", "ok": data.get("mqtt") in (1, True), "detail": "MQTT tersambung" if data.get("mqtt") in (1, True) else "MQTT belum tersambung"},
    ]
    return readiness_report(checks)


def validate_host(host: str) -> str:
    if host not in LOOPBACK_HOSTS:
        print(
            f"HUB_REFUSED_HOST {host}: Operator Hub only binds to loopback "
            "(127.0.0.1/localhost/::1). The child bridges accept unauthenticated "
            "serial, MQTT, and firmware-flash requests same-origin, so binding to "
            "a LAN address or 0.0.0.0 would expose that to the network. A LAN mode "
            "would need its own authentication and HTTPS, which does not exist yet."
        )
        sys.exit(2)
    return host


def _python_for(app_dir: Path) -> str:
    candidates = [
        app_dir / "python-embed" / "python.exe",
        APPS_DIR / "gld-operator" / "python-embed" / "python.exe",
        APPS_DIR / "ch-operator" / "python-embed" / "python.exe",
    ]
    for embedded in candidates:
        if embedded.exists():
            return str(embedded)
    return "python"


def local_ipv4() -> str | None:
    """Best-effort LAN IPv4 address, or None if no LAN is reachable.

    This used to raise, which took the whole Hub down whenever a laptop had
    Wi-Fi off - even though GLD/CH serial consoles don't need MQTT at all.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        value = sock.getsockname()[0]
        if value and not value.startswith("127."):
            return value
    except OSError:
        pass
    finally:
        sock.close()
    return None


def validate_local_broker_ipv4(host: str) -> str:
    """Require an explicit IPv4 address that is currently bindable on this PC."""
    value = host.strip()
    try:
        socket.inet_pton(socket.AF_INET, value)
    except OSError as exc:
        raise ValueError(f"invalid broker IPv4 address: {value}") from exc
    if value.startswith("127.") or value == "0.0.0.0":
        raise ValueError("broker IPv4 must be a specific non-loopback LAN address")
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind((value, 0))
    except OSError as exc:
        raise RuntimeError(f"broker IPv4 {value} is not configured locally: {exc}") from exc
    finally:
        probe.close()
    return value


def load_or_create_broker_config(host_override: str = "") -> dict[str, object] | None:
    """Return broker config, or None if no LAN IPv4 is available (degraded mode)."""
    host = validate_local_broker_ipv4(host_override) if host_override else local_ipv4()
    if host is None:
        return None

    config: dict[str, object] = {}
    if BROKER_CREDENTIALS_PATH.exists():
        try:
            loaded = json.loads(BROKER_CREDENTIALS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                config = loaded
        except (OSError, json.JSONDecodeError):
            config = {}

    username = str(config.get("username") or "pgl_operator")
    password = str(config.get("password") or "")
    if len(password) < 16:
        password = secrets.token_urlsafe(24)
    result: dict[str, object] = {
        "host": host,
        "port": int(config.get("port") or 1884),
        "username": username,
        "password": password,
        "topicRoot": str(config.get("topicRoot") or "gld/gateway"),
    }
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    BROKER_CREDENTIALS_PATH.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def launch_children(host: str, broker: dict[str, object] | None) -> list[str]:
    unavailable: list[str] = []
    for name, cfg in CHILD_APPS.items():
        app_dir: Path = cfg["dir"]
        if not (app_dir / "bridge.py").exists():
            print(f"HUB_SKIP {name}: {app_dir} has no bridge.py")
            unavailable.append(name)
            continue
        existing = check_health(host, cfg["port"], cfg["appId"])
        if existing.get("identityOk"):
            # Reused bridges are deliberately not owned/stopped by this Hub.
            print(f"HUB_REUSED {cfg['label']} pid={existing.get('processId') or 'unknown'} port={cfg['port']}")
            if name == "gld" and not existing.get("features", {}).get("firmwarePackageCapabilities"):
                print("HUB_REUSED_GLD_UPDATE_REQUIRED existing bridge lacks final-package capability validation; close it gracefully and restart before uploading a final Hotspot package")
            continue
        if existing.get("up") or not _port_available(host, cfg["port"]):
            print(f"HUB_CHILD_PORT_CONFLICT {name} {host}:{cfg['port']}: occupied by an unverified service; no second bridge was launched")
            unavailable.append(name)
            continue
        python_exe = _python_for(app_dir)
        extra_args = list(cfg["extra_args"])
        child_env = os.environ.copy()
        child_env.setdefault("PYTHONUNBUFFERED", "1")
        if broker is None:
            # No LAN IPv4 available: GLD/CH serial consoles still work fine
            # without MQTT, so they still launch - just without broker args/env.
            if name == "gw":
                print(f"HUB_DEGRADED {name}: no LAN IPv4 detected, MQTT is unavailable")
        elif name == "gld":
            extra_args.extend([
                "--mqtt-broker-host", str(broker["host"]),
                "--mqtt-broker-port", str(broker["port"]),
            ])
            child_env.update({
                "GLD_BENCH_MQTT_USER": str(broker["username"]),
                "GLD_BENCH_MQTT_PASSWORD": str(broker["password"]),
            })
        elif name == "gw":
            child_env.update({
                "PGL_OPERATOR_MQTT_HOST": str(broker["host"]),
                "PGL_OPERATOR_MQTT_PORT": str(broker["port"]),
                "PGL_OPERATOR_MQTT_USER": str(broker["username"]),
                "PGL_OPERATOR_MQTT_PASSWORD": str(broker["password"]),
                "PGL_OPERATOR_MQTT_TOPIC_ROOT": str(broker["topicRoot"]),
            })
        cmd = [python_exe, "bridge.py", "--host", host, "--port", str(cfg["port"]), *extra_args]
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(app_dir),
                env=child_env,
                creationflags=CREATE_NEW_PROCESS_GROUP,
            )
            child_processes[name] = proc
            print(f"HUB_LAUNCHED {cfg['label']} pid={proc.pid} port={cfg['port']}")
        except Exception as exc:
            print(f"HUB_LAUNCH_FAILED {name}: {exc}")
            unavailable.append(name)
    return unavailable


def shutdown_children() -> None:
    for name, proc in child_processes.items():
        if proc.poll() is not None:
            continue
        try:
            if CREATE_NEW_PROCESS_GROUP and hasattr(signal, "CTRL_BREAK_EVENT"):
                proc.send_signal(signal.CTRL_BREAK_EVENT)
                proc.wait(timeout=5)
            else:
                proc.terminate()
                proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        print(f"HUB_STOPPED {name}")


def check_health(host: str, port: int, expected_app_id: str) -> dict[str, object]:
    """Probe a child bridge and verify it's actually ours, not some other
    service that happens to be listening on the port."""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=1.5) as resp:
            if resp.status != 200:
                return {"up": False, "identityOk": False}
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return {"up": False, "identityOk": False}
    if not isinstance(payload, dict):
        return {"up": True, "identityOk": False}
    app_id = payload.get("appId")
    return {
        "up": True,
        "identityOk": app_id == expected_app_id,
        "appId": app_id,
        "version": payload.get("version"),
        "processId": payload.get("processId"),
        "features": payload.get("features") if isinstance(payload.get("features"), dict) else {},
    }


class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    """Refuse a second Hub listener instead of sharing its Windows address."""
    allow_reuse_address = False

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".css": "text/css",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def log_message(self, fmt: str, *args) -> None:
        pass

    def _authorize_api_origin(self) -> bool:
        failure = validate_hub_request_headers(self.headers, int(self.server.server_address[1]))
        if failure is None:
            return True
        status, message = failure
        self.close_connection = True
        json_response(self, {"error": message}, status)
        return False

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/") and not self._authorize_api_origin():
            return
        if path == "/api/status":
            self._handle_status()
            return
        if path == "/api/preflight":
            self._handle_preflight()
            return
        if path == "/api/simple/bootstrap":
            return json_response(self, {"apiToken": HUB_API_TOKEN, "activity": simple_activity})
        if path == "/api/simple/overview":
            return self._handle_simple_overview()
        if path == "/api/simple/ports":
            return self._handle_simple_ports()
        if path == "/api/simple/upload-events":
            return self._serve_simple_upload_events()
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        try:
            if not self._authorize_api_origin():
                return
            if self.headers.get("X-Operator-Hub-Token") != HUB_API_TOKEN:
                return json_response(self, {"error": "invalid API token"}, HTTPStatus.FORBIDDEN)
            path = self.path.split("?", 1)[0]
            # A public Root CA chain can be larger than ordinary configuration
            # requests. Keep the larger body allowance scoped to MQTT only.
            payload = read_json(self, limit=48 * 1024 if path == "/api/simple/config/mqtt" else 16 * 1024)
            if path == "/api/simple/connect":
                return self._simple_connect(payload)
            if path == "/api/simple/disconnect":
                return self._simple_disconnect(payload)
            if path == "/api/simple/refresh":
                return self._simple_refresh(payload)
            if path == "/api/simple/test-device":
                return self._simple_test_device(payload)
            if path == "/api/simple/restart":
                return self._simple_command(payload, "RESTART", "restart")
            if path == "/api/simple/config/id":
                return self._simple_config_id(payload)
            if path == "/api/simple/config/star-frequency":
                return self._simple_config_frequency(payload)
            if path == "/api/simple/config/target-ch":
                return self._simple_config_target_ch(payload)
            if path == "/api/simple/config/alarm-mode":
                return self._simple_config_alarm_mode(payload)
            if path == "/api/simple/config/manual-alarm":
                return self._simple_config_manual_alarm(payload)
            if path == "/api/simple/config/alarm-enable":
                return self._simple_config_alarm_enable(payload)
            if path == "/api/simple/config/root-gateway":
                return self._simple_config_root_gateway(payload)
            if path == "/api/simple/config/wifi":
                return self._simple_config_wifi(payload)
            if path == "/api/simple/config/mqtt":
                return self._simple_config_mqtt(payload)
            if path == "/api/simple/firmware/upload":
                return self._simple_firmware_upload(payload)
            return json_response(self, {"error": "not found"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            device = str(locals().get("payload", {}).get("device") or "hub")
            port = str(locals().get("payload", {}).get("port") or "")
            add_activity(device, "Failed request", f"{port + '; ' if port else ''}{path if 'path' in locals() else 'unknown'}: {exc}")
            return json_response(self, {"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def _simple_device(self, payload: dict[str, object]) -> str:
        device = str(payload.get("device") or "")
        if device not in CHILD_APPS:
            raise ValueError("device must be gld, ch, or gw")
        return device

    def _simple_connect(self, payload: dict[str, object]) -> None:
        device = self._simple_device(payload)
        port = str(payload.get("port") or "").upper()
        if not port.startswith("COM") or not port[3:].isdigit():
            raise ValueError("valid COM port required")
        host = self.server.server_address[0] or "127.0.0.1"
        child_request(host, device, "POST", "/api/serial/connect", {"slot": 1, "port": port, "baud": 115200})
        # Thermal study can connect immediately after power-on, while GLD is
        # still completing boot diagnostics. Send GET_INFO only once and wait
        # boundedly for its fresh response; no identity or flash gate is skipped.
        if device == "gld" and payload.get("thermalStudy") is True:
            state = simple_device_state(host, device, query=True, info_timeout=30.0)
        else:
            state = simple_device_state(host, device, query=True)
        state["needsInitialFirmware"] = bool(state.get("connected") and not state.get("info"))
        detail = f"{port}; connected and identified" if state.get("info") else f"{port}; connected but firmware identity was not detected"
        add_activity(device, "Connect", detail)
        json_response(self, state)

    def _simple_disconnect(self, payload: dict[str, object]) -> None:
        device = self._simple_device(payload)
        host = self.server.server_address[0] or "127.0.0.1"
        result = child_request(host, device, "POST", "/api/serial/disconnect", {"slot": 1})
        add_activity(device, "Disconnect", f"{result.get('port') or 'COM'}; serial disconnected")
        json_response(self, result)

    def _simple_refresh(self, payload: dict[str, object]) -> None:
        device = self._simple_device(payload)
        host = self.server.server_address[0] or "127.0.0.1"
        json_response(self, simple_device_state(host, device, query=True))

    def _simple_test_device(self, payload: dict[str, object]) -> None:
        device = self._simple_device(payload)
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, device, query=True)
        if not state.get("connected") or not state.get("info"):
            raise RuntimeError("connect and identify the device first")
        if device != "gld":
            report = ch_readiness_report(state["info"]) if device == "ch" else gateway_readiness_report(state["info"])
            result = "all checks OK" if report["failed"] == 0 and report["unknown"] == 0 else f"{report['failed']} error, {report['unknown']} pending"
            add_activity(device, "Test Device", f"{state.get('port') or 'COM'}; {report['passed']}/{report['total']} OK; {result}")
            return json_response(self, {"report": report, "status": state["info"]})
        before = child_request(host, device, "GET", "/api/serial/recent?slot=1&after=0")
        sequence = int(before.get("sequence") or 0)
        child_request(host, device, "POST", "/api/serial/write", {"slot": 1, "line": "RUN_BOOT_CHECK"})
        completed_sequence = recent_line_sequence(
            host,
            device,
            # Some already-deployed GLD v0.8.18 images do not yet emit the
            # explicit final marker. Their final MCP-control probe is the
            # equivalent diagnostic milestone; query GET_STATUS only after it.
            ("RUN_BOOT_CHECK_DONE", "BOOT_PROBE_MCP_CONTROL=done"),
            sequence,
            timeout=35.0,
        )
        if completed_sequence is None:
            raise RuntimeError("Boot Check did not finish; keep the device connected and try again")
        # RUN_BOOT_CHECK can emit interim telemetry while the diagnostics run.
        # Read explicit, freshly requested snapshots only after its completion.
        # The first one can precede the next sensor scan, so wait briefly for a
        # known Sensor Read result rather than scoring that transient as 1/6.
        status: dict[str, object] | None = None
        report: dict[str, object] | None = None
        sensor_known = False
        sensor_deadline = time.monotonic() + 10.0
        while time.monotonic() < sensor_deadline:
            recent = child_request(host, device, "GET", "/api/serial/recent?slot=1&after=0")
            status_sequence = int(recent.get("sequence") or completed_sequence)
            child_request(host, device, "POST", "/api/serial/write", {"slot": 1, "line": "GET_STATUS"})
            candidate = recent_matching(host, device, "GLD_STATUS_JSON", status_sequence, timeout=2.0)
            if candidate:
                status = candidate
                report = gld_boot_report(status)
                sensor_known = report["checks"][-1]["ok"] is not None
                if sensor_known:
                    break
            time.sleep(0.35)
        if not status:
            raise RuntimeError("Boot Check finished but final status did not return; keep the device connected and try again")
        if report is None:
            report = gld_boot_report(status)
        result = "all checks OK" if report["failed"] == 0 and report["unknown"] == 0 else f"{report['failed']} error, {report['unknown']} pending"
        add_activity(device, "Test Device", f"{state.get('port') or 'COM'}; {report['passed']}/{report['total']} OK; {result}")
        json_response(self, {"report": report, "status": status})

    def _simple_command(self, payload: dict[str, object], command: str, action: str) -> None:
        device = self._simple_device(payload)
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, device)
        if not state["connected"]:
            raise RuntimeError("connect and identify the device first")
        result = child_request(host, device, "POST", "/api/serial/write", {"slot": 1, "line": command})
        add_activity(device, action, f"{state.get('port') or 'COM'}; command sent")
        json_response(self, result)

    def _simple_config_id(self, payload: dict[str, object]) -> None:
        device = self._simple_device(payload)
        value = str(payload.get("value") or "").upper()
        if not __import__("re").fullmatch(r"[0-9A-F]{4}", value):
            raise ValueError("ID must be 4 hexadecimal digits")
        number = int(value, 16)
        if device == "gld" and not 0x1001 <= number <= 0xFEFF:
            raise ValueError("GLD ID must be 1001-FEFF")
        if device == "ch" and not 0x0010 <= number <= 0x0FFF:
            raise ValueError("CH ID must be 0010-0FFF")
        if device == "gw" and not 0x0001 <= number <= 0x000F:
            raise ValueError("Gateway ID must be 0001-000F")
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, device)
        if not state["connected"] or not state.get("info"):
            raise RuntimeError("connect and identify the device first")
        command = (f"SET_DEVICE_ID_JSON {{\"deviceId\":\"{value}\",\"reboot\":true}}" if device == "gld" else
                   f"SET_CH_ADDRESS_JSON {{\"chId\":\"{value}\",\"reboot\":true}}" if device == "ch" else
                   f"SET_GATEWAY_ADDRESS_JSON {{\"gatewayId\":\"0x{value}\"}}")
        ack_marker = "SET_DEVICE_ID" if device == "gld" else "SET_CH_ADDRESS_JSON" if device == "ch" else "SET_GATEWAY_ADDRESS_JSON"
        result = send_and_confirm(host, device, command, ack_marker)
        readback = wait_for_readback(host, device, str(state["port"]))
        persisted = (readback.get("info") or {}).get("deviceId" if device == "gld" else "chId" if device == "ch" else "gatewayId")
        if str(persisted).upper().removeprefix("0X") != value:
            raise RuntimeError(f"firmware ACK was received but read-back differs: {persisted}")
        add_activity(device, "Set ID", f"{state.get('port')}; {value} saved and read back")
        json_response(self, {"ok": True, "confirmation": result, "readback": readback})

    def _simple_config_frequency(self, payload: dict[str, object]) -> None:
        device = self._simple_device(payload)
        if device not in {"gld", "ch"}:
            raise ValueError("Gateway Mesh radio is fixed and cannot be edited here")
        try:
            frequency = float(payload.get("freqMHz"))
        except (TypeError, ValueError) as exc:
            raise ValueError("frequency required") from exc
        if not 920.0 <= frequency <= 923.0:
            raise ValueError("STAR frequency must be 920.0-923.0 MHz")
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, device, query=True)
        info = state.get("info")
        if not state["connected"] or not isinstance(info, dict):
            raise RuntimeError("connect and identify the device first")
        radio = info.get("starLora")
        if not isinstance(radio, dict):
            raise RuntimeError("current STAR radio configuration was not returned by the device")
        required = ("bwKHz", "sf", "cr", "syncWord", "txPowerDbm") if device == "ch" else ("bwKHz", "sf", "cr", "syncWord", "txPowerDbm", "preamble", "tcxoVoltage", "xtalVoltage")
        if any(key not in radio for key in required):
            raise RuntimeError("incomplete current radio configuration; switch to Expert to inspect firmware compatibility")
        updated = {key: radio[key] for key in required}
        updated["freqMHz"] = frequency
        updated["reboot"] = True
        command = f"SET_STAR_LORA_JSON {json.dumps(updated, separators=(',', ':'))}" if device == "ch" else f"SET_LORA_CONFIG_JSON {json.dumps(updated, separators=(',', ':'))}"
        result = send_and_confirm(host, device, command, "SET_STAR_LORA_JSON" if device == "ch" else "SET_LORA_CONFIG")
        readback = wait_for_readback(host, device, str(state["port"]))
        stored_radio = (readback.get("info") or {}).get("starLora")
        if not isinstance(stored_radio, dict) or abs(float(stored_radio.get("freqMHz")) - frequency) > 0.001:
            raise RuntimeError("firmware ACK was received but STAR frequency read-back differs")
        add_activity(device, "Set STAR frequency", f"{state.get('port')}; {frequency:.3f} MHz saved and read back")
        json_response(self, {"ok": True, "confirmation": result, "readback": readback})

    def _simple_config_target_ch(self, payload: dict[str, object]) -> None:
        if self._simple_device(payload) != "gld":
            raise ValueError("Target CH is a GLD setting")
        value = str(payload.get("value") or "").upper().removeprefix("0X")
        if not __import__("re").fullmatch(r"[0-9A-F]{4}", value) or not 0x0010 <= int(value, 16) <= 0x0FFF:
            raise ValueError("Target CH ID must be 0010-0FFF")
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, "gld")
        if not state.get("connected") or not state.get("info"):
            raise RuntimeError("connect and identify the GLD first")
        result = send_and_confirm(host, "gld", f'SET_CH_ADDRESS_JSON {{"chId":"{value}","reboot":true}}', "SET_CH_ADDRESS")
        readback = wait_for_readback(host, "gld", str(state["port"]))
        stored = str((readback.get("info") or {}).get("targetChId") or "").upper().removeprefix("0X")
        if stored != value:
            raise RuntimeError(f"firmware ACK was received but Target CH read-back differs: {stored or '-'}")
        add_activity("gld", "Set Target CH", f"{state.get('port')}; {value} saved and read back")
        json_response(self, {"ok": True, "confirmation": result, "readback": readback})

    def _simple_config_alarm_mode(self, payload: dict[str, object]) -> None:
        if self._simple_device(payload) != "gld":
            raise ValueError("Alarm mode is a GLD setting")
        mode = str(payload.get("mode") or "").strip().lower()
        if mode not in {"auto", "manual"}:
            raise ValueError("alarm mode must be auto or manual")
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, "gld", query=True)
        require_gld_alarm_control(state)
        command = f"SET_ALARM_MODE_JSON {json.dumps({'mode': mode}, separators=(',', ':'))}"
        result = send_and_confirm(host, "gld", command, "SET_ALARM_MODE")
        readback = simple_device_state(host, "gld", query=True)
        stored = require_gld_alarm_control(readback)
        if stored.get("mode") != mode or stored.get("manualCommanded") is not False:
            raise RuntimeError("firmware ACK was received but session alarm-mode read-back differs")
        if mode == "manual" and stored.get("physicalCommanded") is not False:
            raise RuntimeError("firmware ACK was received but MANUAL mode did not reset test output OFF")
        add_activity(
            "gld",
            "Set Alarm Mode",
            f"{state.get('port')}; {mode.upper()} applied for this session and read back; reboot restores AUTO",
        )
        json_response(self, {"ok": True, "confirmation": result, "readback": readback})

    def _simple_config_alarm_enable(self, payload: dict[str, object]) -> None:
        # Inference alarm enable (volatile; every boot starts ON). OFF makes the
        # firmware report clean air whatever the model says. Independent of the
        # AUTO/MANUAL physical-output mode above.
        if self._simple_device(payload) != "gld":
            raise ValueError("Alarm enable is a GLD setting")
        enabled = payload.get("enabled")
        if type(enabled) is not bool:
            raise ValueError("alarm enabled must be boolean")
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, "gld", query=True)
        current = require_gld_alarm_control(state)
        if type(current.get("alarmEnabled")) is not bool:
            raise RuntimeError("GLD firmware does not report alarmEnabled; upgrade firmware first")
        command = f"SET_ALARM_ENABLE_JSON {json.dumps({'enabled': enabled}, separators=(',', ':'))}"
        result = send_and_confirm(host, "gld", command, "SET_ALARM_ENABLE")
        readback = simple_device_state(host, "gld", query=True)
        stored = require_gld_alarm_control(readback)
        if stored.get("alarmEnabled") is not enabled:
            raise RuntimeError("firmware ACK was received but alarmEnabled read-back differs")
        add_activity(
            "gld",
            "Set Alarm Enable",
            f"{state.get('port')}; alarm {'ON' if enabled else 'OFF (always clean air)'} for this session and read back; reboot restores ON",
        )
        json_response(self, {"ok": True, "confirmation": result, "readback": readback})

    def _simple_config_manual_alarm(self, payload: dict[str, object]) -> None:
        if self._simple_device(payload) != "gld":
            raise ValueError("Manual alarm output is a GLD setting")
        enabled = payload.get("enabled")
        if type(enabled) is not bool:
            raise ValueError("manual alarm enabled must be boolean")
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, "gld", query=True)
        current = require_gld_alarm_control(state)
        if current.get("mode") != "manual":
            raise RuntimeError("select and verify session-only MANUAL mode before testing the alarm output")
        command = f"SET_MANUAL_ALARM_JSON {json.dumps({'enabled': enabled}, separators=(',', ':'))}"
        result = send_and_confirm(host, "gld", command, "SET_MANUAL_ALARM")
        readback = simple_device_state(host, "gld", query=True)
        stored = require_gld_alarm_control(readback)
        if stored.get("mode") != "manual":
            raise RuntimeError("firmware ACK was received but GLD is no longer in session-only MANUAL mode")
        if stored.get("manualCommanded") is not enabled or stored.get("physicalCommanded") is not enabled:
            raise RuntimeError("firmware ACK was received but manual alarm output read-back differs")
        label = "ON" if enabled else "OFF"
        add_activity(
            "gld",
            "Test Alarm Output",
            f"{state.get('port')}; volatile manual output {label} acknowledged and read back",
        )
        json_response(self, {"ok": True, "confirmation": result, "readback": readback})

    def _simple_config_root_gateway(self, payload: dict[str, object]) -> None:
        if self._simple_device(payload) != "ch":
            raise ValueError("Root Gateway is a CH setting")
        value = str(payload.get("value") or "").upper().removeprefix("0X")
        if not __import__("re").fullmatch(r"[0-9A-F]{4}", value) or not 0x0001 <= int(value, 16) <= 0x000F:
            raise ValueError("Root Gateway ID must be 0001-000F")
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, "ch")
        if not state.get("connected") or not state.get("info"):
            raise RuntimeError("connect and identify the CH first")
        result = send_and_confirm(host, "ch", f'SET_ROOT_GATEWAY_JSON {{"gatewayId":"{value}"}}', "SET_ROOT_GATEWAY_JSON")
        readback = wait_for_readback(host, "ch", str(state["port"]))
        stored = str((readback.get("info") or {}).get("rootGatewayId") or "").upper().removeprefix("0X")
        if stored != value:
            raise RuntimeError(f"firmware ACK was received but Root Gateway read-back differs: {stored or '-'}")
        add_activity("ch", "Set Root Gateway", f"{state.get('port')}; {value} saved and read back")
        json_response(self, {"ok": True, "confirmation": result, "readback": readback})

    def _simple_config_wifi(self, payload: dict[str, object]) -> None:
        if self._simple_device(payload) != "gw":
            raise ValueError("Wi-Fi is a Gateway setting")
        ssid, password = str(payload.get("ssid") or ""), str(payload.get("password") or "")
        validate_gateway_text_field("Wi-Fi SSID", ssid, required=True)
        validate_gateway_text_field("Wi-Fi password", password)
        host = self.server.server_address[0] or "127.0.0.1"
        # Query GET_STATUS as part of identification. TLS provisioning is
        # fail-closed and must see the firmware's canonical transport markers.
        state = simple_device_state(host, "gw", query=True)
        if not state.get("connected") or not state.get("info"):
            raise RuntimeError("connect and identify the Gateway first")
        wifi_command = build_gateway_json_command(
            "SET_WIFI_CONFIG_JSON",
            {"ssid": ssid, "password": password, "reboot": True},
        )
        result = send_and_confirm(host, "gw", wifi_command, "SET_WIFI_CONFIG")
        readback = wait_for_readback(host, "gw", str(state["port"]))
        wifi_test = send_and_confirm(host, "gw", "TEST_WIFI", "TEST_WIFI")
        if "connected=1" not in str(wifi_test.get("ack") or ""):
            raise RuntimeError("Wi-Fi settings were saved but the Gateway did not connect")
        add_activity("gw", "Set Wi-Fi", f"{state.get('port')}; saved, restarted, and Wi-Fi verified")
        json_response(self, {"ok": True, "confirmation": result, "readback": readback, "wifiTest": wifi_test})

    def _simple_config_mqtt(self, payload: dict[str, object]) -> None:
        if self._simple_device(payload) != "gw":
            raise ValueError("MQTT is a Gateway setting")
        host = self.server.server_address[0] or "127.0.0.1"
        state = simple_device_state(host, "gw", query=True)
        if not state.get("connected") or not state.get("info"):
            raise RuntimeError("connect and identify the Gateway first")
        info = state["info"] if isinstance(state.get("info"), dict) else {}
        config, mqtt_transport = mqtt_configuration_from_payload(payload, info)
        wifi_test = send_and_confirm(host, "gw", "TEST_WIFI", "TEST_WIFI")
        if "connected=1" not in str(wifi_test.get("ack") or ""):
            raise RuntimeError("Wi-Fi must pass its test before MQTT can be configured")
        try:
            # Do not retain, log, or return the serialized command: it contains
            # the password and, for TLS, the public Root CA PEM.
            send_and_confirm(host, "gw", build_gateway_json_command("SET_MQTT_CONFIG_JSON", config), "SET_MQTT_CONFIG")
        except Exception as exc:
            raise RuntimeError("Gateway rejected MQTT configuration; credential and CA values were not logged") from exc
        mqtt_ready = wait_for_gateway_mqtt_ready(host, mqtt_transport)
        add_activity("gw", "Set MQTT", f"{state.get('port')}; {mqtt_transport} saved and MQTT verified")
        json_response(
            self,
            {
                "ok": True,
                "mqttTransport": mqtt_transport,
                "wifiVerified": True,
                "mqttVerified": True,
                "mqttStatus": mqtt_ready["status"],
            },
        )

    def _simple_firmware_upload(self, payload: dict[str, object]) -> None:
        """Flash only the exact selected package with explicit NVS-reset consent."""
        device = self._simple_device(payload)
        port = str(payload.get("port") or "").upper()
        if not __import__("re").fullmatch(r"COM\d+", port):
            raise ValueError("valid COM port required")
        model = str(payload.get("model") or "")
        if device == "gld":
            env = next(
                (
                    str(option["environment"])
                    for option in GLD_FIRMWARE_MODELS
                    if option["value"] == model
                ),
                None,
            )
            if not env:
                raise ValueError("selected GLD model package is not available")
            selection: dict[str, object] = {
                "environment": env,
                "boardFormFactor": None,
                "mqttTransport": None,
                "legacy": False,
            }
        else:
            selection = resolve_firmware_environment(device, payload)
            env = str(selection["environment"])
        require_atex_release(env)
        initial_firmware = bool(payload.get("initialFirmware"))
        recovery = payload.get("gld4Recovery") is True
        fresh_board = payload.get("freshBoard") is True
        if fresh_board and (device != "gld" or env not in GLD4_MODEL_BENCH_ENVIRONMENTS or initial_firmware or
                            payload.get("resetNvs") or recovery):
            raise ValueError("Upload board GLD4 baru hanya untuk paket Model GLD4 tanpa Reset NVS")
        if recovery and (device != "gld" or env not in GLD4_BENCH_ENVIRONMENTS):
            raise ValueError("Pilihan ini hanya untuk firmware kandidat GLD4")
        reset_nvs = True if initial_firmware else bool(payload.get("resetNvs"))
        if env in GLD4_BENCH_ENVIRONMENTS and (initial_firmware or reset_nvs or payload.get("benchConfirmed") is not True):
            raise ValueError("Kandidat GLD4 memerlukan konfirmasi board fisik dan Reset NVS OFF")
        if device == "gld" and env in GLD_DATASET_WIFI_ENVIRONMENTS | GLD_DATASET_REPLAY_ENVIRONMENTS | GLD_DATASET_WORKFLOW_ENVIRONMENTS and (initial_firmware or reset_nvs) and not (initial_firmware and env in GLD_DATASET_WORKFLOW_ENVIRONMENTS):
            raise ValueError(
                "Hotspot Dataset memerlukan GLD yang sudah memiliki profil nulling valid. "
                "Gunakan firmware normal untuk setup/nulling terlebih dahulu; pilih upload biasa "
                "dengan Reset NVS OFF agar profil dipertahankan."
            )
        if reset_nvs and payload.get("resetNvsConfirmation") != "RESET NVS":
            raise ValueError("Reset NVS requires the explicit confirmation RESET NVS")
        local_package = package_manifest_summary(env)
        if local_package.get("available") is not True:
            raise RuntimeError(
                f"selected package {env} is unavailable: {local_package.get('error') or 'unknown package error'}"
            )
        if local_package.get("requiresNvsResetBeforeBoot") and not reset_nvs:
            raise ValueError("GLD1 v0.8.38 rollback wajib Reset NVS; konfigurasi, nulling dan binding model akan dihapus")
        host = self.server.server_address[0] or "127.0.0.1"
        # A previous board may have used the same COM port. Only a new reply
        # can disqualify the selected GLD4 from the initial upload path.
        state = simple_device_state(host, device, query=not initial_firmware and not recovery)
        if not state.get("connected"):
            raise RuntimeError("connect the device first")
        if state.get("port") != port:
            raise RuntimeError("selected port must match the connected device")
        if (not fresh_board and not initial_firmware and not recovery and not reset_nvs and
                env in GLD4_MODEL_BENCH_ENVIRONMENTS and not state.get("info")):
            # Upload must not wait for or depend on board identity: a board that
            # does not answer is treated as blank and gets the complete flash set.
            fresh_board = True
        if not initial_firmware and not recovery and not fresh_board and not state.get("info"):
            raise RuntimeError("connect and identify the device first")
        if fresh_board and state.get("info"):
            raise RuntimeError("Board ini sudah berisi firmware; gunakan upload kandidat GLD4 biasa")
        if env in GLD4_BENCH_ENVIRONMENTS and not recovery and not fresh_board:
            info = state.get("info") if isinstance(state.get("info"), dict) else {}
            power = info.get("power") if isinstance(info.get("power"), dict) else {}
            model_status = info.get("model") if isinstance(info.get("model"), dict) else {}
            board_profile = info.get("boardProfile")
            nulling_missing = (type(model_status.get("activeNullingProfileId")) is not int or
                               model_status.get("activeNullingProfileId") < 1)
            # The physical COM7 board was identified by its owner as GLD4;
            # its old GLD2-labelled image lacks the newer ATEX identity marker.
            # Keep the migration limited to this exact study image, old version,
            # 24 V and still-owned stream; never infer it for any other upload.
            stream = state.get("telemetryStream")
            legacy_com7_study = (
                os.environ.get("GLD4_STUDY_COM7_LEGACY_CONFIRMED") == "1" and
                env == GLD4_THERMAL_STUDY_ENV and device == "gld" and port == "COM7" and
                board_profile == "GLD2 WROOM-1U-N16R8" and info.get("firmwareVersion") == "0.8.30" and
                power.get("mode") == "24v" and power.get("externalPower") is True and
                isinstance(stream, str) and bool(stream)
            )
            if ((board_profile not in {"GLD3 WROOM-1U-N16R8", "GLD ATEX MotherBoardGLDVer2"} and not legacy_com7_study) or
                    power.get("mode") != "24v" or not power.get("externalPower")):
                # A missing nulling profile does not block re-uploading the app:
                # NVS is preserved and a never-nulled board has nothing to lose.
                raise RuntimeError("Kandidat GLD4 memerlukan board fisik terkonfirmasi, firmware yang dikenali, dan catu 24 V")
            if board_profile == "GLD ATEX MotherBoardGLDVer2":
                target_id = expected_identity_after_upload(device, info.get("deviceId"), False)
                identity = read_atex_identity(host, state, port, target_id)
                if identity.get("boardProfile") != board_profile:
                    raise RuntimeError("GLD4 board identity differs before flashing")
        if env in ATEX_WORKFLOW_MODELS:
            detected = state.get("info") if isinstance(state.get("info"), dict) else {}
            if detected.get("boardProfile") != "GLD ATEX MotherBoardGLDVer2":
                raise RuntimeError("ATEX upload held: board identity not verified; legacy GLD2-labelled firmware requires a verified migration path")
        package = child_request(host, device, "GET", firmware_package_api_path(env))
        manifest = validate_selected_package(package, env)
        atex_evidence = validated_atex_evidence(package, env) if env in ATEX_WORKFLOW_MODELS else None
        bench_profile = validated_gld4_bench_profile(package, manifest) if env in GLD4_BENCH_ENVIRONMENTS else None
        if initial_firmware and env in GLD_DATASET_WORKFLOW_ENVIRONMENTS and manifest.get("capabilities") != {"nativeSerial": True, "datasetWifi": True}:
            raise ValueError("Firmware awal Workflow memerlukan package native serial yang tervalidasi")
        request: dict[str, object] = {"env": env, "port": port, "manifest": package.get("manifest"), "packageFiles": package.get("packageFiles"), "resetNvs": reset_nvs, "slot": 1}
        if env in GLD4_BENCH_ENVIRONMENTS:
            request["benchConfirmed"] = True
            stream = state.get("telemetryStream")
            if fresh_board:
                request["freshBoard"] = True
            if isinstance(stream, str) and stream:
                request["expectedTelemetryStream"] = stream
            elif env in GLD4_MODEL_BENCH_ENVIRONMENTS or env == GLD4_THERMAL_STUDY_ENV:
                raise RuntimeError("GLD4 selected serial stream is unavailable")
        if initial_firmware:
            request["initialFirmware"] = True
        if reset_nvs:
            request["resetNvsConfirmation"] = "RESET NVS"
        info = state.get("info") if isinstance(state.get("info"), dict) else {}
        current_identifier = info.get("deviceId" if device == "gld" else "chId" if device == "ch" else "gatewayId")
        expected_identifier = "" if recovery else expected_identity_after_upload(device, current_identifier, reset_nvs or fresh_board)
        request["targetDeviceId"] = expected_identifier
        # A packaged ESP flash normally takes far longer than the short API timeout
        # used for status/configuration calls. Keep this bounded, but do not mark a
        # legitimate flash as failed after only 12 seconds.
        result = child_request(host, device, "POST", "/api/firmware/upload", request,
                               timeout=750.0 if env in GLD4_BENCH_ENVIRONMENTS else 240.0)
        capabilities = manifest.get("capabilities")
        native_workflow = (
            env in GLD_DATASET_WORKFLOW_ENVIRONMENTS
            and isinstance(capabilities, dict)
            and capabilities.get("nativeSerial") is True
        )
        if device == "gld" and env in GLD_DATASET_WIFI_ENVIRONMENTS | GLD_DATASET_REPLAY_ENVIRONMENTS | GLD_DATASET_WORKFLOW_ENVIRONMENTS and not native_workflow:
            # This dedicated image intentionally has no serial command loop.
            # The child only proves the flash tool returned successfully, not
            # device identity, RF connectivity, or Dataset readiness after boot.
            package_version = str(manifest.get("firmwareVersion") or "unknown")
            next_step = (
                "Flash tool selesai; perangkat belum diverifikasi. Gunakan catu eksternal/24 V, "
                "sambungkan Wi-Fi laptop ke GLD-DATASET-..., lalu buka GLD Operator > "
                "Dataset Wireless dan Connect GLD untuk verifikasi hotspot. "
                "Firmware ini memakai mode Dataset khusus dan tidak memakai reconnect COM."
            )
            if env in GLD_DATASET_REPLAY_ENVIRONMENTS:
                next_step += " Di Expert, buka Dataset lama lalu pilih Pulih otomatis."
            if env in GLD_DATASET_WORKFLOW_ENVIRONMENTS:
                next_step += " Buka tab Dataset, klik Scan Nearby GLD, lalu ikuti wizard."
            add_activity(device, "Hotspot firmware flash tool completed",
                         f"{port}; {env} v{package_version}; device verification pending hotspot; NVS {'reset' if reset_nvs else 'preserved'}")
            json_response(self, {
                "upload": result, "readback": None, "initialFirmware": initial_firmware,
                "flashToolCompleted": True, "deviceVerified": False,
                "verificationPending": "hotspot", "nextStep": next_step,
                "aesKeyRestored": False, "identityResetToDefault": reset_nvs,
                "expectedIdentity": expected_identifier, "selectedEnvironment": env,
                "selectedFirmwareVersion": package_version,
                "boardFormFactor": None, "mqttTransport": None,
            })
            return
        readback = (wait_for_atex_readback(host, port, expected_identifier, timeout=35.0) if atex_evidence is not None or env in GLD4_BENCH_ENVIRONMENTS
                    else wait_for_readback(host, device, port, timeout=35.0))
        expected_version = manifest.get("firmwareVersion")
        actual_version = (readback.get("info") or {}).get("firmwareVersion")
        if expected_version and actual_version != expected_version:
            raise RuntimeError(f"flash completed but firmware read-back differs: expected {expected_version}, got {actual_version}")
        readback_id = (readback.get("info") or {}).get("deviceId" if device == "gld" else "chId" if device == "ch" else "gatewayId")
        actual_id = str(readback_id or "").upper().removeprefix("0X")
        expected_id = expected_identifier
        if expected_id and actual_id != expected_id:
            raise RuntimeError(f"flash completed but identity read-back differs: expected {expected_id}, got {readback_id}")
        if not expected_id:
            expected_id = actual_id
        if env in GLD4_BENCH_ENVIRONMENTS:
            info = readback.get("info") or {}
            if (info.get("boardProfile") != "GLD ATEX MotherBoardGLDVer2" or
                    info.get("modelProfileId") != bench_profile):
                raise RuntimeError("flash completed but GLD4 candidate board/model readback differs")
        if device == "gld" and atex_evidence is not None:
            readback_info = readback.get("info") if isinstance(readback.get("info"), dict) else {}
            if readback_info.get("boardProfile") != "GLD ATEX MotherBoardGLDVer2":
                raise RuntimeError("flash completed but ATEX board profile readback differs")
            model_info = readback_info.get("model")
            if not isinstance(model_info, dict) or model_info.get("profileId") != atex_evidence["profileId"]:
                raise RuntimeError("flash completed but ATEX model profile readback differs or is unavailable")
            fresh = readback_info
            if (not isinstance(expected_version, str) or not expected_version or
                    fresh.get("firmwareVersion") != expected_version or
                    fresh.get("boardProfile") != "GLD ATEX MotherBoardGLDVer2" or
                    str(fresh.get("deviceId") or "").upper() != expected_id or
                    fresh.get("modelProfileId") != atex_evidence["profileId"]):
                raise RuntimeError("flash completed but nonce-correlated ATEX board, device or model differs")
        if device in {"ch", "gw"}:
            readback_info = readback.get("info") if isinstance(readback.get("info"), dict) else {}
            expected_board = PACKAGE_METADATA_BY_ENVIRONMENT[env]["boardShape"]
            if readback_info.get("boardProfile") != expected_board:
                raise RuntimeError(
                    f"{device.upper()} package flashed but board profile read-back differs: "
                    f"expected {expected_board}, got {readback_info.get('boardProfile') or '-'}"
                )
            if device == "gw":
                expected_transport = selection.get("mqttTransport")
                if readback_info.get("mqttTransport") != expected_transport:
                    raise RuntimeError(
                        "Gateway package flashed but MQTT transport read-back differs: "
                        f"expected {expected_transport}, got {readback_info.get('mqttTransport') or '-'}"
                    )
                expected_tls_capable = expected_transport == "tls"
                if readback_info.get("tlsCapable") is not expected_tls_capable:
                    raise RuntimeError("Gateway TLS capability marker does not match the selected package")
        aes_key_restored = False
        # Reset NVS also erases the GLD AES provisioning. When the child GLD
        # bridge has a canonical Node-RED key, its serial-write path injects
        # that key into this otherwise-empty config command. Wait for the
        # second reboot/read-back so a successful Simple-Hub upload does not
        # silently leave LoRa TX blocked.
        if device == "gld" and reset_nvs:
            key_status = child_request(host, "gld", "GET", "/api/gld-key-status")
            if bool(key_status.get("configured")):
                send_and_confirm(host, "gld", 'SET_APP_CONFIG_JSON {"reboot":true}', "SET_APP_CONFIG")
                readback = wait_for_readback(host, device, port, timeout=35.0)
                aes_key_restored = True
        action = "Initial firmware upload" if initial_firmware else "Firmware upload"
        package_version = str(manifest.get("firmwareVersion") or "unknown")
        identity_detail = (f"identity read after flash: {expected_id}" if recovery else
                           f"identity reset to default {expected_id}" if reset_nvs else f"identity preserved as {expected_id}")
        add_activity(device, action, f"{port}; exact package {env} v{package_version} verified; NVS {'reset' if reset_nvs else 'preserved'}; {identity_detail}; AES {'restored' if aes_key_restored else 'unchanged'}")
        json_response(
            self,
            {
                "upload": result,
                "readback": readback,
                "initialFirmware": initial_firmware,
                "aesKeyRestored": aes_key_restored,
                "identityResetToDefault": reset_nvs,
                "expectedIdentity": expected_id,
                "selectedEnvironment": env,
                "selectedFirmwareVersion": package_version,
                "boardFormFactor": selection.get("boardFormFactor"),
                "mqttTransport": selection.get("mqttTransport"),
            },
        )

    def _handle_simple_ports(self) -> None:
        device = (parse_qs(urlparse(self.path).query).get("device") or [""])[0]
        if device not in CHILD_APPS:
            return json_response(self, {"error": "device must be gld, ch, or gw"}, HTTPStatus.BAD_REQUEST)
        host = self.server.server_address[0] or "127.0.0.1"
        json_response(self, child_request(host, device, "GET", "/api/ports"))

    def _serve_simple_upload_events(self) -> None:
        """Forward only verified-flash events for the selected device to Simple Hub."""
        query = parse_qs(urlparse(self.path).query)
        device = (query.get("device") or [""])[0]
        supplied = (query.get("token") or [""])[0]
        if device not in CHILD_APPS or not hmac.compare_digest(supplied, HUB_API_TOKEN):
            return json_response(self, {"error": "invalid event stream request"}, HTTPStatus.FORBIDDEN)
        host = self.server.server_address[0] or "127.0.0.1"
        try:
            child_stream = child_event_request(host, device)
        except Exception as exc:
            return json_response(self, {"error": str(exc)}, HTTPStatus.BAD_GATEWAY)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        allowed = {"upload_start", "upload_progress", "upload_line", "upload_done", "upload_error"}
        event_name = ""
        try:
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            for raw in child_stream:
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line.startswith("event: "):
                    event_name = line[7:].strip()
                elif line.startswith("data: ") and event_name in allowed:
                    self.wfile.write(f"event: {event_name}\n".encode("utf-8"))
                    self.wfile.write(f"{line}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    event_name = ""
                elif not line:
                    event_name = ""
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            pass
        finally:
            child_stream.close()

    def _handle_simple_overview(self) -> None:
        host = self.server.server_address[0] or "127.0.0.1"
        devices: dict[str, object] = {}
        for device in CHILD_APPS:
            try:
                devices[device] = simple_device_state(host, device, query=True)
            except Exception as exc:
                devices[device] = {"device": device, "connected": False, "error": str(exc)}
        json_response(
            self,
            {
                "devices": devices,
                "firmwarePackageOptions": firmware_package_options(),
                "activity": simple_activity,
                "mesh": "Fixed by design; use Expert only to inspect.",
            },
        )

    def _handle_preflight(self) -> None:
        # Recomputed on every request rather than cached from startup, so a
        # package that goes bad (or gets fixed) after launch is reflected here.
        host = self.server.server_address[0] or "127.0.0.1"
        port = self.server.server_address[1]
        report = run_preflight(host, port)
        body = json.dumps(report).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _handle_status(self) -> None:
        host = self.server.server_address[0] or "127.0.0.1"
        results: dict[str, dict[str, object]] = {}
        lock = threading.Lock()

        def probe(name: str, port: int, expected_app_id: str) -> None:
            result = check_health(host, port, expected_app_id)
            with lock:
                results[name] = result

        threads = [
            threading.Thread(target=probe, args=(name, cfg["port"], cfg["appId"]))
            for name, cfg in CHILD_APPS.items()
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=2.5)

        body = json.dumps({"apps": results, "mqttDegraded": mqtt_degraded}).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def _wait_for_children_health(host: str, timeout: float = 10.0) -> list[str]:
    """Give freshly-launched children a moment to answer /api/health before
    opening the browser, instead of a fixed blind sleep.  A port is ready only
    when it identifies as the expected child bridge, not merely when a process
    answers HTTP on that port."""
    deadline = time.monotonic() + timeout
    pending = set(child_processes.keys())
    while pending and time.monotonic() < deadline:
        for name in list(pending):
            if child_processes[name].poll() is not None:
                continue
            cfg = CHILD_APPS[name]
            health = check_health(host, cfg["port"], cfg["appId"])
            # GLD advertises its PID so an old responder cannot certify a
            # different newly-launched validator as ready.
            owned_gld = name != "gld" or health.get("processId") == child_processes[name].pid
            if health.get("identityOk") and owned_gld:
                pending.discard(name)
        if pending:
            time.sleep(0.25)
    return sorted(pending)


def _install_signal_handlers() -> None:
    def _handle(signum, frame):
        raise KeyboardInterrupt

    for sig_name in ("SIGTERM", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _handle)
            except (ValueError, OSError):
                pass


def main() -> int:
    global mqtt_degraded
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="loopback address to bind: 127.0.0.1, localhost, or ::1 (no LAN/0.0.0.0)")
    parser.add_argument("--port", default=5173, type=int)
    parser.add_argument("--mqtt-broker-host", default="", help="specific local LAN IPv4 for the embedded MQTT broker")
    parser.add_argument("--no-children", action="store_true", help="don't spawn gld/ch/gw bridges (assume already running)")
    parser.add_argument("--open-browser", action="store_true", help="open the ready GLD Expert console in the default browser")
    parser.add_argument("--open-hub", action="store_true", help="open the Operator Hub page in the default browser")
    args = parser.parse_args()

    # 1. Validate configuration.
    host = validate_host(args.host)
    preflight = run_preflight(host, args.port)
    print_report(preflight)
    if any(check["id"] == "hub-port" and check["state"] == "error" for check in preflight["checks"]):
        return 2

    # 2. Bind the Hub itself before touching anything else, so a failure here
    #    never leaves an orphaned child process behind.
    try:
        httpd = ExclusiveThreadingHTTPServer((host, args.port), Handler)
    except OSError as exc:
        print(f"HUB_BIND_FAILED {host}:{args.port}: {exc}")
        return 2

    _install_signal_handlers()
    unavailable: list[str] = []
    try:
        if not args.no_children:
            # 3. Launch children. Broker setup is isolated in its own
            #    try/except: a broker failure must not block GLD/CH serial,
            #    which don't need MQTT at all.
            try:
                broker = load_or_create_broker_config(args.mqtt_broker_host)
            except Exception as exc:
                print(f"HUB_MQTT_BROKER_ERROR {exc}")
                broker = None
            mqtt_degraded = broker is None
            if broker is not None:
                print(f"HUB_MQTT_BROKER host={broker['host']} port={broker['port']} user={broker['username']} auth=1")
            else:
                print("HUB_MQTT_DEGRADED no LAN IPv4 detected; Gateway/MQTT is unavailable, GLD/CH serial still work")
            launch_failures = launch_children(host, broker)
            # 4. Wait for health before opening the browser.
            unavailable = sorted(set(launch_failures) | set(_wait_for_children_health(host)))
            if unavailable:
                labels = ", ".join(CHILD_APPS[name]["label"] for name in unavailable)
                print(f"HUB_CHILDREN_NOT_READY {labels}")
            else:
                print("HUB_CHILDREN_READY GLD/CH/Gateway bridges passed health identity checks")

        hub_url = f"http://{host}:{args.port}/"
        gld_url = f"http://{host}:{CHILD_APPS['gld']['port']}/"
        print(f"Operator Hub parent: {hub_url}")
        print(f"GLD Expert console: {gld_url}")
        gld_ready = args.no_children or "gld" not in unavailable
        if args.open_hub and not webbrowser.open(hub_url):
            print(f"HUB_BROWSER_OPEN_FAILED Open this URL manually: {hub_url}")
        if args.open_browser and gld_ready and not webbrowser.open(gld_url):
            print(f"HUB_BROWSER_OPEN_FAILED Open this URL manually: {gld_url}")
        elif args.open_browser and not gld_ready:
            print("HUB_BROWSER_NOT_OPENED GLD Expert bridge is not ready")
        print("Press Ctrl+C to stop (this also stops the GLD/CH/Gateway bridges it launched).")
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        if not args.no_children:
            shutdown_children()
    return 0


if __name__ == "__main__":
    sys.exit(main())
