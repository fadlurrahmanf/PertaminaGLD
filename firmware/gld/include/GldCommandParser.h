#pragma once
#include "GldModeManager.h"
#include <cstddef>
#include <cstdint>

namespace pgl::gld {

enum class GldSerialCommandType : uint8_t {
    None,
    Unknown,
    SetMode,
    DebugOn,
    DebugOff,
    AppPing,
    GetInfo,
    GetStatus,
    GetTelemetry,
    Restart,
    RunBootCheck,
    RunCurrentStateCheck,
    RunI2cScan,
    RunTcaChannelScan,
    RunAdsMcpSweep,
    SleepNow,
    ServiceHoldOff,
    SetAppConfigJson,
    SetDeviceIdJson,
    SetChAddressJson,
    SetLoraConfigJson,
    BeginLora,
    SetLoraAutoTransmitJson,
    ManualLoraTx,
    SetNullingConfigJson,
    SetSessionMcpJson,
    SetSensorPowerJson,
    SetAlarmModeJson,
    SetAlarmEnableJson,
    SetManualAlarmJson,
    VerifyCleanAirForNulling,
    FanTest,
    SkipWarmup,
    RetryNulling,
    RetryFailedNulling,
    BindModelToActiveNullingProfile,
    SetQcResultJson,
    GetQcStatus,
    RunNullingSingleJson,
    ResetQcResultJson,
    ResetQcAll,
    RunFullScaleSweepJson,
    CancelFullScaleSweep,
    RunI2cStressJson,
    InjectTplDone,
    InjectTplClr,
#if defined(PGL_GLD_BOARD_PROFILE_GLD_ATEX) && PGL_GLD_BOARD_PROFILE_GLD_ATEX && ((defined(PGL_GLD_DATASET_WORKFLOW) && PGL_GLD_DATASET_WORKFLOW) || (defined(PGL_GLD_24V_CYCLE_CANDIDATE) && PGL_GLD_24V_CYCLE_CANDIDATE))
    GetAtexIdentityJson,
#endif
};

struct GldSerialCommand {
    GldSerialCommandType type = GldSerialCommandType::None;
    GldMode mode = GldMode::INFERENCE;
    char payload[512]{};
};

// Read USB CDC Serial and UART0 Serial0 for supported GLD runtime commands:
// - SET_MODE inference|running|dataset|nulling
// - DEBUG_ON
// - DEBUG_OFF
// - APP_PING
// - GET_INFO
// - GET_STATUS
// - GET_TELEMETRY
// - RESTART
// - RUN_BOOT_CHECK
// - RUN_CURRENT_STATE_CHECK
// - RUN_I2C_SCAN
// - RUN_TCA_CHANNEL_SCAN
// - RUN_ADS_MCP_SWEEP
// - SLEEP_NOW
// - SERVICE_HOLD_OFF
// - SET_APP_CONFIG_JSON {...}
// - SET_DEVICE_ID_JSON {...}
// - SET_CH_ADDRESS_JSON {"chId":"0010","reboot":true}
// - SET_LORA_CONFIG_JSON {"freqMHz":920.0,"bwKHz":125,"sf":7,"cr":5,"syncWord":18}
// - BEGIN_LORA  (apply the currently configured LoRa parameters to the radio)
// - SET_LORA_AUTO_TRANSMIT_JSON {"enabled":true|false}  (GLD1 session-only)
// - MANUAL_LORA_TX  (GLD1 only; one TX when Auto Transmit is OFF)
// - SET_NULLING_CONFIG_JSON {"thresholdV":0.00001,"minFinalV":0.0}
// - SET_SESSION_MCP_JSON {"channel":0,"code":123}  (volatile Running DAC adjustment; never saved)
// - SET_SENSOR_POWER_JSON {"channel":0,"enabled":true} or {"all":true,"enabled":false}
//   (GLD2 PCF8574/TPS22919 only; volatile)
// - SET_ALARM_MODE_JSON {"mode":"auto"|"manual"}  (GLD2; volatile; boot default auto)
// - SET_MANUAL_ALARM_JSON {"enabled":true}  (GLD2 manual-mode alarm test; volatile)
// - VERIFY_CLEAN_AIR_FOR_NULLING  (operator-confirmed clear of an alarm latch before full nulling)
// - RETRY_NULLING  (operator-authorized retry after an incomplete full nulling run)
// - RETRY_FAILED_NULLING  (retry only channels that failed the last full/retry attempt)
// - BIND_MODEL_TO_ACTIVE_NULLING_PROFILE  (explicitly approve latest complete Nulling profile for this compiled model)
// - SET_QC_RESULT_JSON {"channel":0,"pass":true,"timestamp":"2026-07-16T09:30:00"}
// - GET_QC_STATUS
// - RUN_NULLING_SINGLE_JSON {"channel":0}
// - RESET_QC_RESULT_JSON {"channel":0}
// - RESET_QC_ALL
// - RUN_FULLSCALE_SWEEP_JSON {"channel":0}
// - CANCEL_FULLSCALE_SWEEP
// - RUN_I2C_STRESS_JSON {"channels":255,"iterations":100,"adc":1,"clockHz":100000}
//   (GLD4 diagnostic build only; never writes NVS or a nulling profile)
// - INJECT_TPL_DONE  (QC bench: pulse the TPL5010 DONE pin once, same pulse
//   as the automatic keepalive)
// - INJECT_TPL_CLR   (QC bench: pulse the power-latch CLR pin once, same
//   HIGH-LOW-HIGH pulse as SLEEP_NOW - this cuts board power)
// Unknown non-empty lines are returned with type Unknown and the raw text in payload.
bool parseSerialCommand(GldSerialCommand& outCommand);

// Read Serial for "SET_MODE inference|running|dataset|nulling\n".
// Returns true + sets outMode when a valid SET_MODE line arrives.
// "GET_MODE\n" prints nothing here - caller should print current mode.
bool parseSerialModeCommand(GldMode& outMode);

// Parse a raw LoRa AppFrame for MSG_NODE_DOWNLINK.
// Validates magic, CRC, message type, targetNodeId, AES-CMAC auth tag, and
// replay commandId before accepting a mode-switch command.
bool parseLoRaDownlinkCmd(const uint8_t* frame, size_t frameLen,
                          uint16_t myNodeId,
                          const uint8_t aesKey[16],
                          bool aesKeyPresent,
                          uint16_t& lastCommandId,
                          GldMode& outMode);

// Validate the compact, payload-less alarm ACK emitted by the configured CH.
// A match requires CRC-valid AppFrame fields plus exact CH, GLD, and uplink
// sequence IDs. The current STAR protocol does not authenticate compact ACKs.
bool parseCompactAlarmAck(const uint8_t* frame, size_t frameLen,
                          uint16_t expectedChId,
                          uint16_t myNodeId,
                          uint8_t expectedSeq);

}  // namespace pgl::gld
