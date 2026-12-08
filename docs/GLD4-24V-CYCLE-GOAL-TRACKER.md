# GLD4 24 V cyclic acquisition

Last updated: 2026-11-25 16:04:57 Asia/Jakarta
Last tracker heartbeat: 2026-11-25 16:04:57 Asia/Jakarta
Last evidence update: 2026-11-25 16:04:57 Asia/Jakarta. Expert Running countdown live on GLD4 Model 1 .2.

## Progress dashboard

| Scope | Progress | Status | Note |
|---|---:|---|---|
| **Overall goal** | **65%** | Waiting for physical evidence | Host integration and three candidate builds pass; device tests remain. |
| 1. Design and implementation | 90% | Waiting for physical evidence | Candidate source and power transitions simulated. |
| 2. Verification | 40% | Waiting for physical evidence | Host checks pass; gas response and real hardware untested. |

## Progress calculation

`50% × 90% + 50% × 40% = 65%`. Items have equal weight within each phase.

| Phase | Weight | Progress | Status | Closure evidence |
|---|---:|---:|---|---|
| 1. Design and implementation | 50% | 90% | Waiting for physical evidence | Verify runtime, DAC and power behavior on GLD4. |
| 2. Verification | 50% | 40% | Waiting for physical evidence | Measured gas detection and real LoRa. |

## Issue register

| ID | Status | Evidence | Next evidence gate |
|---|---|---|---|
| I1 | Open | 30 s warmup and ten batches are provisional, untested physically. | Measure sensor readiness and response on actual GLD4. |
| I2 | Open | Model 1 COM7 logged 8/8 DAC match and .2 completed one physical cycle, including confirmed PCF sensor power and fan GPIO status. | Verify repeat cycles and additional boards. |
| I3 | Open | Three-minute sampling creates blind periods; model output on cycling is not qualified. | Measure detection latency and validate all models with representative gas tests. |
| I4 | Open | LoRa, mode transitions and injected faults passed only in host simulation. | Test radio and transitions on actual device. |

### Phase 1 work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 1.1 | Audit control and model contracts | 90% | Waiting for physical evidence | Verify DAC and power behavior. | Real device not available. |
| 1.2 | Implement isolated candidate | 90% | Waiting for physical evidence | Verify behavior on board. | Three candidate builds pass. |

### Phase 2 work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 2.1 | Build and regression checks | 80% | Waiting for physical evidence | Exercise real power and radio paths. | Integration fake-HAL and alarm checks pass. |
| 2.2 | Physical qualification | 0% | Waiting for physical evidence | Board, upload authorization, controlled test setup. | User confirmed board unavailable. |

## Current work / agent state

Tidak ada agent aktif saat ini. Next gate: availability and authorization of GLD4 for physical tests.

## Evidence log

- 2026-11-19 12:55 +07:00: Heartbeat SLA breach: approximately 80 s; source review and scheduler test exceeded the heartbeat interval. No hardware was accessed.


- 2026-11-19 12:56 +07:00: Isolated scheduler compiled and passed order, interval, error, reset and clock-wrap checks; it is not integrated into firmware.




- 2026-11-19 13:00 +07:00: Heartbeat SLA breach: approximately 160 s while writing and inspecting the firmware candidate. Candidate is not built or device-tested.


- 2026-11-19 13:02 +07:00: Heartbeat SLA breach: approximately 115 s during candidate review and build; concurrent PlatformIO processes collided. All were stopped; no build success claimed.


- 2026-11-19 13:04 +07:00: Heartbeat SLA breach: approximately 90 s during power-transition review and build restart. Candidate now attempts sensor rail restoration on mode change; build and physical verification remain pending.


- 2026-11-19 13:04:47 +07:00: Scheduler and GLD alarm source contract tests passed. Candidate integration remains unverified, including transition from 24 V to battery.


- 2026-11-19 13:05:49 +07:00: Heartbeat SLA breach: 62 s during diff review and host testing. All three model interfaces accept eight ADC features; this does not prove suitability for fan-cycled data.



- 2026-11-19 13:06:50 +07:00: Existing ATEX alarm/frame/cache host regression passed four build-profile combinations; no physical alarm or RF proof.



- 2026-11-24 13:52 +07:00: Work resumed after interruption; previous build session unavailable and no completed candidate binaries found. Rebuilding sequentially; no device action.




- 2026-11-24 13:54:58 Asia/Jakarta: Model 1 candidate build PASS (RAM 41.5%, flash 16.0%); model 2 in progress. No physical validation.




- 2026-11-24 13:57:23 Asia/Jakarta: Model 2 candidate generated firmware.bin; model 3 compilation started. Full build summary pending.




- 2026-11-24 13:59:50 Asia/Jakarta: Three candidate builds PASS; binary strings identify the expected separate model 1/2/3 profiles. Scheduler and alarm host checks passed. Runtime integration, fault transitions, sensor warmup, gas response, and physical LoRa remain unverified; not production qualified.

Tidak ada agent aktif saat ini. Next: integrated fault/transition tests and physical qualification with explicit device authorization.


- 2026-11-24 16:21:57 Asia/Jakarta: Real cycle service functions passed simulated nominal cycle, scan, DAC, power-off, inference and radio failure, and mode-transition checks. Existing alarm regression and three builds pass. User reports board unavailable. No hardware access.

- 2026-11-25 Asia/Jakarta: Operator Hub candidate upload to confirmed GLD4 COM7 failed at 28% (chip stopped responding); app partition may be incomplete. Retry via dedicated recovery at 57600 failed at 7% with same error. Both attempts write only application offset 0x10000; no NVS reset requested. Firmware boot, stored profile, binding, inference and transmit are unverified. User must check USB/power connection before further recovery. Candidate-specific pinned-image bench exception exists; general ATEX release remains closed. Warmup duration remains experimental.
`n- 2026-11-25: After USB and 24V check, recovery failed at 2%; ROM-loader retry failed at 5% with chip stopped responding. App remains unverified; no NVS reset, binding, inference, or transmit verification. Physical diagnosis needed; underlying cause unknown.
`n- 2026-11-25: Identified and fixed a scoped software defect in esptool block retries: an exception closes the SLIP generator, masking the original error with StopIteration. Two fault-injection tests pass; physical upload still pending.
`n- 2026-11-25: Scoped esptool reader retry fix passed fault injection; live Hub retry still failed at 2% with invalid packet heads 0x77/0xFC. Windows identifies WCH CH340 driver 3.9.2024.9; cause of corruption remains unproven. No NVS reset. Firmware, profile, binding, inference remain unverified. Regression: serial admission 5/5; ATEX package admission 10/10; candidate contract/reader 4/4.
`n- 2026-11-25: User requested retry after restart. Hub COM7 connection failed twice with Windows device-not-functioning error 31; PnP reported device present/OK. Software restart of that CH340 was access denied. No flash or NVS action this turn; USB reconnection and fresh COM detection are next.
`n- 2026-11-25: After USB reconnection COM7 opened; Operator Hub recovery of candidate failed at 3% with invalid packet heads 0x77/0xFC. No NVS reset; application and nulling profile remain unverified.
`n- 2026-11-25: Continued diagnostics without flashing: ROM flash ID 5/5, 1,000 register reads pass, stub flash ID 4/5 with one invalid packet (0x0F). Serial failure reproduced without flash writes; underlying cause remains unproven. Application still unverified; NVS not reset.

- 2026-11-25 14:10:18 Asia/Jakarta: Models 1–3 `0.8.30-gld4.1` built and verified using the actual embedded models and fixed app hashes. Running resumes after the last hotspot station has been absent for 20 seconds. A station arriving during a Running cycle waits for the cycle boundary; Dataset keeps sensor rail and fan on and waits for 30 s warmup before recording. Existing buffered data stays available for replay after acquisition ends. SET_MODE Running rejects an active hotspot station and reports the count. Production-function simulation, 29 source checks, 28 firmware ATEX checks, frontend and bridge regressions passed. Both live catalogs serve all three packages. COM7 was not flashed; hardware validation remains open.

- 2026-11-25 15:56:52 Asia/Jakarta. GLD4 .2 Models 1–3 built and admitted by Expert. Running shows firmware phases, remaining time, batches, and known sensor/fan outputs. Legacy isolation 29/29, PCF transient retry/cycle and NVS first-save simulations pass. Live .1 had id 1001, bound profile 1, 8/8 DAC matched, then Wire I2C read error at PCF power-on. One physical .2 check is underway.

- 2026-11-25 16:04:57 Asia/Jakarta. Expert physically uploaded and reverified Model 1 .2 on COM7. The panel reflected warming, sampling and intercycle countdown. Firmware produced 10/10 accepted batches, inference and the waiting phase with both outputs off. Nulling #1 binding remains valid. GLD4 starts with configRecoveryRequired=false for an absent gld_app namespace, and AES provisioning has not been repeated. LoRa reported GLD_SECURITY_NOT_PROVISIONED. Models 2 and 3 packages are built and verified in catalog.
