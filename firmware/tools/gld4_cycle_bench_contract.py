"""Validate pinned app-only GLD4 candidates for confirmed bench upload."""

import hashlib
import hmac

ENVIRONMENT = "gld_atex_model_1_24v_cycle_candidate"
BOARD_PROFILE = "GLD ATEX MotherBoardGLDVer2 / GPIO7 fan"
MODEL_PROFILE = "cnn-dualbranch-board-1-2class-v2"
# Pins the separately built candidate; updating it needs review and retesting.
FIRMWARE_SHA256 = "9cd244f037b7e70ec53519703d0e575ddbb9c8795d273586f015ef00521bcbe1"
DATASET_ENVIRONMENT = "gld_atex_model_1_workflow_candidate"
DATASET_SHA256 = "627096b6618c0c3e8a31932d3a69987b3fcd65f18aa725b2a8cc98725c5c2945"
THERMAL_STUDY_ENVIRONMENT = "gld4_dual_thermal_study"
THERMAL_STUDY_SHA256 = "70ccd8f0afdbd4c782531eb363a395a57473d382ed85fecef4d9af3632f512fc"
MODEL_CANDIDATE_VERSION = "0.8.30-gld4.4"
THIRD_PREVIOUS_MODEL_CANDIDATE_VERSION = "0.8.30-gld4.3"
SECOND_PREVIOUS_MODEL_CANDIDATE_VERSION = "0.8.30-gld4.2"
PREVIOUS_MODEL_CANDIDATE_VERSION = "0.8.30-gld4.1"
MODEL_CANDIDATES = {
    "gld_atex_model_1_running_dataset_candidate": MODEL_PROFILE,
    "gld_atex_model_2_running_dataset_candidate": "cnn-dualbranch-board-2-2class-v2",
    "gld_atex_model_3_running_dataset_candidate": "cnn-dualbranch-board-3-2class-v1",
}
# Deliberately separate from manifest digests, which may arrive via an upload request.
MODEL_CANDIDATE_SHA256 = {
    "gld_atex_model_1_running_dataset_candidate": "fb2d00f350245e7b40edb303f29010a2489b93059112ebd955b6ad8af9d8e292",
    "gld_atex_model_2_running_dataset_candidate": "03875384a4c54fe2a5ff1323edcbeda744c237e3f7ea86cd9c3897039c069085",
    "gld_atex_model_3_running_dataset_candidate": "f8af8fe69f5c8f87c6df1918451b19470963eecc575014378e857c56880f8f15",
}
# Earlier Model 1 candidate is retained for the preserved backup package.
MODEL_1_PREVIOUS_SAME_VERSION_SHA256 = "cfa27f1eb4032a8b21bf115db4e25e1e0a8d102600a44b7344ccca67731cd46a"
MODEL_1_GLD1_NULLING_BACKUP_SHA256 = "195612066c44501beb8793b5c80d2c96175f09f7b88776ca1d2dd3dd3e8a775e"
MODEL_1_MIN51_BACKUP_SHA256 = "d41df0c02c37e547319cb7838e98b8dc2c36370a3fc45a76970add699f4eb5da"
MODEL_1_NOISE_FILTER_BACKUP_SHA256 = "c559159d73e524920d0d3b9f1bca82df1ee8ccfbbbd44934497f4d7fda9290f0"
MODEL_1_NOISE_RETRY_BACKUP_SHA256 = "2e548e0179160c03dede1557b1d025856f22a0866008a2b6936b151b0642f34b"
MODEL_1_SETTLE_10MS_BACKUP_SHA256 = "aea46290b7bd28ce83174cac3ca882492eda550d0b2aba606856bdf057e6b907"
MODEL_1_FIXED64_BACKUP_SHA256 = "ccdf73843b3f84757505eeb8d3c97175fe370d78a94bfd428cf269a0948281bc"
MODEL_1_CONFIRM_FIX_BACKUP_SHA256 = "7a7e74ebb733ba7b0a5b61149a26de7e0cbc39cd97ae3e8052c62a68db0abee2"
MODEL_1_STABILITY_GATE_BACKUP_SHA256 = "989816aa2ce446b8de9039f0cc85aad85643412429380f624db09b9680d82074"
MODEL_1_DIRECTION_GATE_BACKUP_SHA256 = "cd4e6d6e2507c7b8a02dbc9c36cae6920dea50a3688199170114ec6f7723401c"
MODEL_1_ALL_ON_BACKUP_SHA256 = "0d68eb8bb2178362a608a9c970544eded2def76dbd7e78ffc385328b6722d922"
MODEL_1_I2C_DIAG_BACKUP_SHA256 = "7d31463ed54a3b76d32b2b574aa71b6237948921dc8bda86cd1968ec04e7cac6"
MODEL_1_I2C_STRESS_BACKUP_SHA256 = "6aed3fdfdab6f72764d6046160a8b2483d2b15d70cf43e0185727fc1ff2c56fa"
MODEL_1_SEQ_JUMP_BACKUP_SHA256 = "2c492c8c091cc58ce23c460cc95c3bc0bd904ebed2e461f35cb5f40c6a02ff5f"
MODEL_1_SEQ_NULL_BACKUP_SHA256 = "2d3a062fc274772cd77a8b5801808af2e6edd2e91ef7eb83ab51fc57462b490a"
MODEL_1_SEQ_WARMUP_BACKUP_SHA256 = "8e4a418fdb8ac30d5f32fbf6a247d551e8d944c72644ec10ee760f508ac64298"
MODEL_1_SEQ_NOWARM_BACKUP_SHA256 = "7c54a2abe02354f882e0bcab9b18f53dc8d087907199e4f29c4c63732c80be88"
MODEL_1_SEQ_KNEE_BACKUP_SHA256 = "5ce8e656c043b0f43350ab99b6a980b7a41ca85063badc29bc973f82efe7ecc0"
MODEL_1_SEQ_COMMIT_BACKUP_SHA256 = "6df466f3914a59fdabf7ec9779ca1a9414e1debba38acae53d1a0eeecabcaea8"
MODEL_1_SEQ_REREAD_BACKUP_SHA256 = "e384fe9815974628d3788da8deb328f0ae7e66a299ab0de513d9f5c05ef528e3"
MODEL_1_SEQ_SKIPSWEEP_BACKUP_SHA256 = "d8369bbd49c845b55aa59ab5e4814a129e444c1a85b0d9198193f20e8b942ca6"
MODEL_1_SEQ_RUNOBSERVE_BACKUP_SHA256 = "565a3d62eaab67a40a4ef3580e7379b7dd3993f513e452fb71cfe3e7b1ef441d"
MODEL_1_SEQ_RAISE_BACKUP_SHA256 = "56806122be9d59dde9f1b33719d4cf8729b70cf9e2bd41e65bd120c6bf3cc0b3"
THIRD_PREVIOUS_MODEL_CANDIDATE_SHA256 = {
    "gld_atex_model_1_running_dataset_candidate": "33f2203d6a37cd57a89477074e565e730cf371224f51c802b849f8d67082e95d",
    "gld_atex_model_2_running_dataset_candidate": "44fe78d54189d5d802b9c0810603a6209d15083d9d279fda4950821e5e8d88bb",
    "gld_atex_model_3_running_dataset_candidate": "ffb954bc3479a2dba09da20684ca6852982232528c5ef87060588f55a0d31bbb",
}
SECOND_PREVIOUS_MODEL_CANDIDATE_SHA256 = {
    "gld_atex_model_1_running_dataset_candidate": "1950222b4e2f9e85a069c726ac50316ebf53bf6340cbc0ccf3624e6a15d8907a",
    "gld_atex_model_2_running_dataset_candidate": "7775b05be18c0686ea84f4181c8f05773a78ee9d0f5a94b2c35f1c55e37e4bbd",
    "gld_atex_model_3_running_dataset_candidate": "3081d35615a9a97fdd88053822fbece5b1975f08e07089b277c2dcd0ecb300ec",
}
PREVIOUS_MODEL_CANDIDATE_SHA256 = {
    "gld_atex_model_1_running_dataset_candidate": "33aa2b4a80e2b498eff4c992cf4c8649fd78e7f3920c992212e5992b22e39f7a",
    "gld_atex_model_2_running_dataset_candidate": "de307813caef62baadeab5121f7ba4e830aab09fbfaccc0f941744727df9b90b",
    "gld_atex_model_3_running_dataset_candidate": "2f15551473233010c3d7d90bbf036cad64b8f0a2d0f29c024de87b9a2e0bba7b",
}
IMAGES = {ENVIRONMENT: FIRMWARE_SHA256, DATASET_ENVIRONMENT: DATASET_SHA256,
          THERMAL_STUDY_ENVIRONMENT: THERMAL_STUDY_SHA256, **MODEL_CANDIDATE_SHA256}


def validate(manifest, verified_files, target_id, reset_nvs):
    if reset_nvs:
        raise RuntimeError("GLD4 candidate must preserve NVS")
    if not isinstance(manifest, dict) or manifest.get("environment") not in IMAGES:
        raise RuntimeError("GLD4 candidate environment mismatch or image is not pinned")
    if manifest.get("boardProfile") != BOARD_PROFILE or manifest.get("deviceId") not in ("ANY", target_id):
        raise RuntimeError("GLD4 candidate target mismatch")
    if manifest.get("baud") != 57600:
        raise RuntimeError("GLD4 candidate requires the low-baud upload setting")
    boot_set = [("bootloader.bin", "0x00000000"), ("partitions.bin", "0x00008000"),
                ("boot_app0.bin", "0x0000E000"), ("firmware.bin", "0x00010000")]
    if len(verified_files) not in (1, 4) or (
            len(verified_files) == 4 and [(f.get("path"), f.get("offset")) for f, _ in verified_files] != boot_set):
        raise RuntimeError("GLD4 candidate must be the application image or the complete boot set plus application")
    item, binary = verified_files[-1]
    if not 0 < len(binary) <= 0x640000:
        raise RuntimeError("GLD4 candidate exceeds the application partition")
    if item.get("path") != "firmware.bin" or item.get("offset") != "0x00010000":
        raise RuntimeError("GLD4 candidate application offset mismatch")
    environment = manifest["environment"]
    expected_sha = IMAGES[environment]
    expected_version = MODEL_CANDIDATE_VERSION
    actual_sha = hashlib.sha256(binary).hexdigest()
    if (environment == "gld_atex_model_1_running_dataset_candidate" and
            manifest.get("firmwareVersion") == MODEL_CANDIDATE_VERSION and
            any(hmac.compare_digest(actual_sha, digest) for digest in (
                MODEL_1_PREVIOUS_SAME_VERSION_SHA256,
                MODEL_1_GLD1_NULLING_BACKUP_SHA256,
                MODEL_1_MIN51_BACKUP_SHA256,
                MODEL_1_NOISE_FILTER_BACKUP_SHA256,
                MODEL_1_NOISE_RETRY_BACKUP_SHA256,
                MODEL_1_SETTLE_10MS_BACKUP_SHA256,
                MODEL_1_FIXED64_BACKUP_SHA256,
                MODEL_1_CONFIRM_FIX_BACKUP_SHA256,
                MODEL_1_STABILITY_GATE_BACKUP_SHA256,
                MODEL_1_DIRECTION_GATE_BACKUP_SHA256,
                MODEL_1_ALL_ON_BACKUP_SHA256,
                MODEL_1_I2C_DIAG_BACKUP_SHA256,
                MODEL_1_I2C_STRESS_BACKUP_SHA256,
                MODEL_1_SEQ_NULL_BACKUP_SHA256,
                MODEL_1_SEQ_WARMUP_BACKUP_SHA256,
                MODEL_1_SEQ_NOWARM_BACKUP_SHA256,
                MODEL_1_SEQ_KNEE_BACKUP_SHA256,
                MODEL_1_SEQ_COMMIT_BACKUP_SHA256,
                MODEL_1_SEQ_REREAD_BACKUP_SHA256,
                MODEL_1_SEQ_SKIPSWEEP_BACKUP_SHA256,
                MODEL_1_SEQ_RUNOBSERVE_BACKUP_SHA256,
                MODEL_1_SEQ_RAISE_BACKUP_SHA256,
                MODEL_1_SEQ_JUMP_BACKUP_SHA256))):
        expected_sha = actual_sha
    if environment in MODEL_CANDIDATES and manifest.get("firmwareVersion") == THIRD_PREVIOUS_MODEL_CANDIDATE_VERSION:
        expected_sha = THIRD_PREVIOUS_MODEL_CANDIDATE_SHA256[environment]
        expected_version = THIRD_PREVIOUS_MODEL_CANDIDATE_VERSION
    elif environment in MODEL_CANDIDATES and manifest.get("firmwareVersion") == PREVIOUS_MODEL_CANDIDATE_VERSION:
        expected_sha = PREVIOUS_MODEL_CANDIDATE_SHA256[environment]
        expected_version = PREVIOUS_MODEL_CANDIDATE_VERSION
    elif environment in MODEL_CANDIDATES and manifest.get("firmwareVersion") == SECOND_PREVIOUS_MODEL_CANDIDATE_VERSION:
        expected_sha = SECOND_PREVIOUS_MODEL_CANDIDATE_SHA256[environment]
        expected_version = SECOND_PREVIOUS_MODEL_CANDIDATE_VERSION
    if not hmac.compare_digest(actual_sha, expected_sha):
        raise RuntimeError("GLD4 candidate image hash mismatch")
    profile = MODEL_CANDIDATES.get(environment, MODEL_PROFILE)
    if profile.encode("ascii") not in binary or b"GLD ATEX MotherBoardGLDVer2" not in binary:
        raise RuntimeError("GLD4 candidate model or board marker missing")
    if environment == THERMAL_STUDY_ENVIRONMENT:
        if (manifest.get('firmwareVersion') != MODEL_CANDIDATE_VERSION or
                MODEL_CANDIDATE_VERSION.encode('ascii') not in binary or
                b'study requires all sensors in 24V Running' not in binary or
                b'studyFan' not in binary or b'studyValid' not in binary or
                b'study24v' not in binary or b'studyPowerReadbackValid' not in binary):
            raise RuntimeError('GLD4 thermal study markers or version missing')
    if (environment == DATASET_ENVIRONMENT or environment in MODEL_CANDIDATES) and b"gld-dataset-wifi/3" not in binary:
        raise RuntimeError("GLD4 dataset candidate workflow marker missing")
    if environment in MODEL_CANDIDATES:
        if manifest.get("firmwareVersion") != expected_version or expected_version.encode("ascii") not in binary:
            raise RuntimeError("GLD4 candidate firmware version mismatch")
        if b"GLD_24V_CYCLE_TX" not in binary or b"GLD4_HOTSPOT_MODE" not in binary:
            raise RuntimeError("GLD4 candidate running or hotspot marker missing")
        if expected_version != PREVIOUS_MODEL_CANDIDATE_VERSION and b"GLD_24V_CYCLE_STATUS_JSON" not in binary:
            raise RuntimeError("GLD4 candidate cycle status marker missing")
        if expected_version == MODEL_CANDIDATE_VERSION and b"sht40_csv" not in binary:
            raise RuntimeError("GLD4 candidate SHT40 dataset marker missing")
    return {"profileId": profile, "sha256": expected_sha}

