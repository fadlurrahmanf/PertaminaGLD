# GLD4: power sensor terus menyala

Last tracker heartbeat: 2026-11-25 23:28:34 WIB — pemeriksaan COM7 selesai
Last evidence update: firmware .4 Model 1, dua siklus COM7 dan SHT40 tervalidasi

## Progress dashboard
| Scope | Progress | Status | Note |
|---|---:|---|---|
| **Overall goal** | **77%** | Active | Bobot sama: 33,3% Ã— (100% + 100% + 30%). |
| 1. Audit dan implementasi | 100% | Done | Simulasi scheduler, transisi Dataset dan tampilan lulus. |
| 2. Build dan regresi | 100% | Done | Tiga build, validasi bridge dan regresi lulus. |
| 3. Verifikasi perangkat | 100% | Done | Model 1 COM7: dua siklus, ON/OFF perintah, TX dan SHT40. |

## Work items
| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 1.1 | Audit dan implementasi siklus | 100% | Done | Selesai | Simulasi scheduler dan Dataset lulus |
| 2.1 | Build dan regresi tiga model | 100% | Done | Selesai | Tiga build, paket dan regresi lulus |
| 3.1 | Pengujian COM7 | 100% | Done | Selesai untuk Model 1 | 120 dtk pertama; siklus kedua tanpa warmup; scan dan TX valid |

## Issue register
| ID | Status | Evidence | Next gate |
|---|---|---|---|
| I1 | Deferred | Pengguna memilih 120 detik sementara; durasi belum terbukti cukup. | Validasi fisik kesiapan sensor. |
| I2 | Open | Gangguan serial sempat muncul pada unggahan sebelumnya. | Pantau unggahan dan verifikasi identitas. |

Protected: mode Dataset, binding model dan profil nulling, NVS, ketiga model, firmware/paket baseline.

## Current work / agent state
Tidak ada agent aktif saat ini. Pengujian fisik Model 1 selesai; Model 2/3 dan perpindahan Dataset fisik masih perlu diuji.

| I3 | Solved | Verifikasi DAC 8/8 saat awal; siklus berikutnya tanpa pembacaan fisik ulang dan sensor tetap ON menurut status. | Tegangan fisik tidak diukur. |



























Bukti COM7: firmware 0.8.30-gld4.4 tervalidasi tanpa reset NVS; binding profile #1; scan pertama 23:26:26 dan TX 23:26:29; siklus kedua mulai 23:27:18 tanpa warmup, scan 23:27:22 dan TX 23:27:25. Awal siklus pertama sekitar 23:24:18 (180 dtk). SHT40 valid 44,85 °C / 28,68% RH; perintah PCF semua ON dan kipas OFF saat menunggu. Status PCF bukan pengukuran tegangan fisik. Model melaporkan LPG dan alarm, bukan verifikasi gas. Dataset dan Model 2/3 telah dibangun/simulasi, belum diuji pada perangkat.
