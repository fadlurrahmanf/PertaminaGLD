# Studi waktu GLD4

Last tracker heartbeat: 2026-11-25 22:09:05 Asia/Jakarta
Last evidence update: 2026-11-25 21:32:24 Asia/Jakarta

## Progress dashboard

| Scope | Progress | Status | Note |
|---|---:|---|---|
| **Overall goal** | **92%** | Waiting for external evidence | Sembilan siklus dibandingkan; kurva pemanasan dan uji gas belum tersedia. |
| 1. Perangkat dan pemanasan | 80% | Waiting for evidence | Sembilan siklus valid; kurva pemanasan belum direkam. |
| 2. Kontrak tiga model | 100% | Done | Delapan ADC dan tujuh fitur, moving average 10. |
| 3. Rekomendasi siklus | 100% | Done | Kandidat uji dan batasnya ditulis. |

## Progress calculation

`40%×80 + 35%×100 + 25%×100 = 92%`

| Phase | Weight | Progress | Status | Closure evidence |
|---|---:|---:|---|---|
| 1. Perangkat dan pemanasan | 40% | 80% | Waiting for evidence | Kurva warmup dan uji gas |
| 2. Kontrak tiga model | 35% | 100% | Done | Input dan preprocessing ditelusuri |
| 3. Rekomendasi siklus | 25% | 100% | Done | Kandidat dan batas bukti terdokumentasi |

### Phase 1 work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 1.1 | Rekam kondisi dan tren perangkat | 80% | Waiting for evidence | Kurva warmup dan uji gas | 9 siklus, 3 per durasi valid |

### Phase 2 work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 2.1 | Telusuri tiga model dan jumlah sampel | 100% | Done | Bentuk input dan jalur data | 8 ADC, 7 fitur, rata-rata 10 |

### Phase 3 work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 3.1 | Rumuskan rekomendasi dan batas bukti | 100% | Done | Temuan dikonsolidasikan | Kandidat dan batas tercatat |

## Issue register

| ID | Status | Evidence | Next gate |
|---|---|---|---|
| T1 | Open | Siklus awal pernah fault setelah warmup 30 detik. | Catat pengulangan atau batas diagnostik. |
| T2 | Open | LPG 99% dilaporkan pada pengujian sebelumnya. | Jangan klaim kondisi gas atau akurasi model. |

## Protected flows

NVS, profil nulling, rekaman dataset yang ada, dan koneksi Operator Hub dipertahankan.

## Current work / agent state

Tidak ada agent aktif saat ini. Sembilan siklus tercatat; firmware 0.8.30-gld4.3 dipulihkan, binding #1 cocok, scan dan TX PASS.











## Evidence log
- Build eksperimental berhasil. Heartbeat SLA breach: build 115 detik, pembaruan tracker terlewat selama proses; waktu tepat gap perlu dilihat dari timestamp di riwayat.



















- Siklus 1/2/3: 30/60/90 dtk, SHT40 40.053/42.192/44.467 °C, RH 34.248/32.067/29.683%; 8 kanal valid dan TX PASS. Kondisi berubah; belum menetapkan kausalitas.






















- Sembilan siklus 30/60/90 detik x3 selesai, sampel valid dan TX lokal PASS. Firmware 0.8.30-gld4.3 dan paket semula dipulihkan; binding #1, scan dan TX terbaca baik. Kurva warmup dan validasi deteksi gas masih terbuka.


## Studi lanjutan 60/90/120 detik

| ID | Pekerjaan | Progress | Status | Gate berikutnya |
|---|---|---:|---|---|
| F1 | Firmware uji dan jeda OFF sama | 100% | Done | Build, simulasi dan upload tervalidasi |
| F2 | Uji siklus di COM7 | 100% | Done | Sembilan siklus selesai, TX lokal sukses |
| F3 | Pulihkan dan laporkan | 100% | Done | Firmware dan paket semula pulih, scan/TX tervalidasi |

Kondisi terlindungi: NVS, profil nulling, paket Model 1/2/3 dan Operator Hub. Nilai SHT40 bukan temperatur heater. 



Heartbeat 2026-11-25 22:12:13: simulasi scheduler 9 siklus lulus; build kandidat berjalan. Tidak ada NVS reset atau upload.

Heartbeat 2026-11-25 22:12:43: firmware kandidat masih dikompilasi; jadwal sembilan siklus lolos simulasi.

Heartbeat 2026-11-25 22:13:48: build selesai; paket diverifikasi, perubahan biner dan reset NVS ditolak. Menyiapkan pengujian melalui Operator Hub.

Heartbeat 2026-11-25 22:14:15: upload kandidat dimulai melalui Chrome Operator Hub COM7, NVS reset tidak tersedia.

Heartbeat 2026-11-25 22:14:58: unggahan 28%, sempat ada gangguan serial dan mekanisme upload melanjutkan ulang blok. Menunggu verifikasi.

Heartbeat 2026-11-25 22:15:38: unggahan mencapai 39%, pemulihan gangguan serial masih berlangsung.

Heartbeat 2026-11-25 22:16:21: upload 50%, berlanjut dengan pemulihan per blok setelah gangguan serial berulang.

Heartbeat 2026-11-25 22:17:01: upload mencapai 61%.

Heartbeat 2026-11-25 22:17:44: upload mencapai 73%.

Heartbeat 2026-11-25 22:18:28: upload mencapai 95%.


Heartbeat 2026-11-25 22:19:17: upload tervalidasi 100%, NVS dan profil #1 terbaca; siklus awal 60 detik berjalan.

Heartbeat 2026-11-25 22:20:01: pemanasan awal sedang berlangsung; belum ada sampel uji selesai.

Heartbeat 2026-11-25 22:20:45: siklus 1/9 60 detik selesai, SHT40 valid 41.238 C / 32.729% RH; dikecualikan dari perbandingan OFF terkendali.

Heartbeat 2026-11-25 22:21:26: menunggu jeda OFF 150 detik sebelum siklus 90 detik.

Heartbeat 2026-11-25 22:22:07: jeda OFF untuk siklus terkontrol kedua.

Heartbeat 2026-11-25 22:22:47: siklus 2 pemanasan 90 detik dimulai pada 22:22:30.

Heartbeat 2026-11-25 22:23:28: pemanasan 90 detik berlangsung.

Heartbeat 2026-11-25 22:24:10: menunggu rekaman 90 detik pertama.

Heartbeat 2026-11-25 22:24:50: siklus 2/9 90 detik selesai, SHT40 valid 44.133 C / 29.464% RH, TX lokal berhasil. Berikutnya 120 detik.

Heartbeat 2026-11-25 22:25:33: jeda OFF sebelum siklus 120 detik.

Heartbeat 2026-11-25 22:26:13: jeda sensor OFF terkontrol untuk siklus 3.

Heartbeat 2026-11-25 22:26:54: siklus 3 pemanasan 120 detik dimulai 22:26:38.

Heartbeat 2026-11-25 22:27:35: pemanasan 120 detik pertama berlangsung.

Heartbeat 2026-11-25 22:28:15: siklus 120 detik masih berlangsung.

Heartbeat 2026-11-25 22:28:56: siklus 3/9 120 detik selesai, SHT40 valid 46.574 C / 26.765% RH, TX lokal berhasil. Pengulangan 60 detik berikutnya.

Heartbeat 2026-11-25 22:29:35: jeda OFF sebelum pengulangan 60 detik.

Heartbeat 2026-11-25 22:30:15: menunggu OFF 150 detik siklus 4.

Heartbeat 2026-11-25 22:30:55: menunggu jadwal siklus 4.

Heartbeat 2026-11-25 22:31:35: siklus 4 pemanasan 60 detik dimulai pada 22:31:17.

Heartbeat 2026-11-25 22:32:18: siklus 4 sedang memanaskan sensor.

Heartbeat 2026-11-25 22:33:00: siklus 4/9 60 detik selesai, SHT40 47.292 C / 25.147% RH valid, TX lokal berhasil.

Heartbeat 2026-11-25 22:33:22: hasil awal per kanal disampaikan; menunggu siklus 5 untuk pengulangan 90 detik.

Heartbeat 2026-11-25 22:33:54: pengguna mengklarifikasi rincian yang dimaksud; pemantauan siklus tetap berlangsung.

Heartbeat 2026-11-25 22:34:23: klarifikasi urutan proses 1–7 disampaikan; pengujian 5/9 menunggu jadwal.

Heartbeat 2026-11-25 22:35:02: siklus 5/9 pemanasan 90 detik dimulai 22:34:56.

Heartbeat 2026-11-25 22:35:45: siklus 5 sedang pemanasan 90 detik.

Heartbeat 2026-11-25 22:36:26: menunggu hasil 90 detik kedua.

Heartbeat 2026-11-25 22:37:07: siklus 5/9, 90 detik, SHT40 47.292 C / 25.123% RH valid, TX lokal berhasil.

Heartbeat 2026-11-25 22:37:47: jeda sensor OFF sebelum siklus 6/9.

Heartbeat 2026-11-25 22:38:27: menunggu OFF 150 detik sebelum siklus keenam.

Heartbeat 2026-11-25 22:39:10: jeda OFF siklus 6 berjalan normal.

Heartbeat 2026-11-25 22:39:50: siklus 6/9 pemanasan 120 detik dimulai 22:39:05.

Heartbeat 2026-11-25 22:40:32: siklus 6/9 pemanasan 120 detik berjalan.

Heartbeat 2026-11-25 22:41:12: pemanasan 120 detik berlangsung, belum ada hasil siklus keenam.

Heartbeat 2026-11-25 22:41:55: siklus 6/9, 120 detik, SHT40 48.341 C / 24.255% RH valid, TX lokal berhasil.

Heartbeat 2026-11-25 22:42:34: jeda OFF sebelum putaran akhir 60/90/120 detik.

Heartbeat 2026-11-25 22:43:16: jeda OFF siklus 7 berlangsung.

Heartbeat 2026-11-25 22:43:55: siklus 7/9 pemanasan 60 detik dimulai 22:43:44.

Heartbeat 2026-11-25 22:44:39: siklus 7 pemanasan berlangsung.

Heartbeat 2026-11-25 22:45:18: siklus 7/9 60 detik selesai, SHT40 48.499 C / 23.498% RH valid, TX lokal berhasil.

Heartbeat 2026-11-25 22:45:58: jeda OFF siklus 8/9.

Heartbeat 2026-11-25 22:46:37: menunggu jadwal pemanasan 90 detik terakhir.

Heartbeat 2026-11-25 22:47:20: menunggu akhir jeda OFF siklus 8.

Heartbeat 2026-11-25 22:48:00: siklus 8/9 pemanasan 90 detik dimulai 22:47:23.

Heartbeat 2026-11-25 22:48:40: siklus 8 pemanasan 90 detik berjalan.

Heartbeat 2026-11-25 22:49:20: siklus 8/9 90 detik selesai, SHT40 48.168 C / 23.881% RH valid; TX perlu direkap dari log.

Heartbeat 2026-11-25 22:50:02: siklus 8 TX lokal sukses; menunggu jeda OFF sebelum 120 detik terakhir.

Heartbeat 2026-11-25 22:50:40: jeda OFF siklus 9/9.

Heartbeat 2026-11-25 22:51:20: jeda OFF terakhir masih berlangsung.

Heartbeat 2026-11-25 22:51:59: siklus 9/9 pemanasan 120 detik dimulai 22:51:32.

Heartbeat 2026-11-25 22:52:40: pemanasan terakhir 120 detik sedang berjalan.

Heartbeat 2026-11-25 22:53:19: menunggu akhir pemanasan 120 detik terakhir.

Heartbeat 2026-11-25 22:54:00: siklus 9/9 120 detik selesai, SHT40 49.033 C / 23.290% RH valid, TX lokal sukses; pulihkan firmware normal.

Heartbeat 2026-11-25 22:54:13: sembilan siklus valid dan TX lokal sukses; paket firmware normal telah dipulihkan, unggah kembali berikutnya.

Heartbeat 2026-11-25 22:54:24: upload firmware asli 0.8.30-gld4.3 dimulai via Operator Hub, reset NVS tetap mati.

Heartbeat 2026-11-25 22:55:12: pemulihan firmware normal mencapai 28%.

Heartbeat 2026-11-25 22:55:56: pemulihan firmware normal mencapai 39%.

Heartbeat 2026-11-25 22:56:34: pemulihan firmware normal mencapai 50%.

Heartbeat 2026-11-25 22:57:14: pemulihan firmware normal mencapai 61%.

Heartbeat 2026-11-25 22:57:53: pemulihan firmware normal mencapai 73%.

Heartbeat 2026-11-25 22:58:32: pemulihan firmware normal mencapai 90%.

Heartbeat 2026-11-25 22:59:38: firmware normal terverifikasi dan profil #1 siap; pin uji sementara dilepas dan pengujian validator lulus.


Heartbeat 2026-11-25 23:00:30: firmware .3 terverifikasi, profil #1 siap, scan normal valid dan TX lokal ok; laporan disimpan di docs/GLD4-TIMING-STUDY.md.
