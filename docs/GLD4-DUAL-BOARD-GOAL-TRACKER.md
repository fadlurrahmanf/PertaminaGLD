# Persiapan pengujian dua GLD4

Last tracker heartbeat: 2026-12-02 22:19:34 WIB
Last evidence update: 2026-12-02 22:19:34 WIB

## Progress dashboard

| Scope | Progress | Status | Note |
|---|---:|---|---|
| **Overall goal** | **100% (6/6 milestone persiapan)** | Done | Rata-rata tertimbang di bawah. |
| Firmware studi | 100% (2/2) | Done | Build dan uji source lulus; perangkat fisik ditunda. |
| Perekam studi | 100% (2/2) | Done | Uji serial dan durasi simulasi lulus; bukan bukti fisik. |
| Integrasi dan kesiapan upload | 100% (2/2) | Done | Paket app-only dan layanan terverifikasi. |

## Progress calculation

Persentase adalah jumlah milestone yang lulus dibagi enam milestone, bukan perkiraan waktu.

| Phase | Weight | Progress | Status | Closure evidence |
|---|---:|---:|---|---|
| Firmware studi | 33,33% | 100% (2/2) | Done | Build kandidat dan pengujian sumber selesai. |
| Perekam studi | 33,33% | 100% (2/2) | Done | Uji lengkap fase dan pemulihan lulus. |
| Integrasi dan kesiapan upload | 33,33% | 100% (2/2) | Done | Paket siap di Operator Hub, tanpa reset NVS. |

## Issue register

| ID | Status | Evidence | Next gate |
|---|---|---|---|
| I1 | Solved | Kandidat kontrol power terisolasi dibangun dan diuji source/simulasi. | Bukti fisik I4. |
| I2 | Solved | Kandidat membuat scan MQ kontinu dan jadwal kipas diuji C++. | Polling USB dapat melewatkan scan; lihat I6. |
| I3 | Solved | Fase dan timer terintegrasi; 3/3 simulasi durasi penuh lulus. | Bukti fisik masih ditracking dalam I4. |
| I4 | Deferred | Perangkat mati; pengujian fisik belum dilakukan. | Setelah perangkat dinyalakan, verifikasi upload, suhu, MQ, kipas, dan DONE. |
| I5 | Solved | Buffer per port dirangkai ulang dan diuji fragmentasi/timeout. | Bukti fisik I4. |
| I6 | Accepted risk | Polling USB snapshot tidak menjamin setiap scan firmware terekam; gap dan duplikasi dicatat. | Periksa kualitas selama uji fisik. |

### Firmware studi work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 1.1 | Analisis mode dan power | 100% (1/1) | Done | Audit source selesai | Risiko hotspot, power, boot dan ADC dicatat. |
| 1.2 | Kandidat terisolasi | 100% (1/1) | Done | Build final dan uji | Build final lulus; 33/33 tes source/scheduler/preflight. |

### Perekam studi work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 2.1 | Perekaman dua port | 100% (1/1) | Done | Uji fragmentasi dan regresi | 30/30 tes perekam lulus. |
| 2.2 | Fase dan stabil | 100% (1/1) | Done | Uji durasi penuh disimulasikan | 3/3 uji dipercepat lulus. |

### Integrasi work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 3.1 | Paket dan Operator Hub | 100% (1/1) | Done | Paket final diverifikasi | Paket app-only tervalidasi di bridge; NVS reset OFF. |
| 3.2 | Uji regresi dan readiness | 100% (1/1) | Done | Uji readiness akhir | 154/154 tes Hub; browser dan layanan siap. |

## Protected flows

Firmware yang ada, paket yang sudah dikenal baik, Dataset utama, konfigurasi NVS, dan data sesi lama tetap dipertahankan. Tidak menyalakan atau mengakses perangkat sebelum diminta.

## Current work / agent state

| Sub-agent / worker | Active work item | Started at | Elapsed | Progress | Activity / state |
|---|---|---|---|---|---|
Tidak ada agent aktif saat ini. Bukti fisik menunggu kedua GLD dinyalakan.

## Evidence log

- 2026-12-02 21:23:28 WIB: Mesin fase murni diuji bersama kalkulator stabil dan perekam; 11 tes lulus. Ini belum membuktikan integrasi atau perangkat fisik.
- Heartbeat SLA breach: selang sekitar 73 detik sejak awal kerja teramati; tracker awal belum memakai waktu rinci dan heartbeat belum diperbarui saat implementasi.

- Heartbeat SLA breach: sekitar 72 detik terlewati saat integrasi; pembaruan dilakukan setelah temuan. Integrasi sumber telah dimulai, uji terpadu belum ada.


- Heartbeat SLA breach: selang lebih dari satu menit saat implementasi source; tidak ada klaim build. Source kandidat berflag telah ditulis dan perlu uji.


- 2026-12-02 21:28:32 WIB: Kandidat memakai flag build terisolasi dan preflight credential private; build sedang berjalan. Integrasi perekam ditulis, belum diverifikasi end-to-end.


- 2026-12-02 21:30:28 WIB: Uji 14 kasus lulus, termasuk fase terintegrasi menggunakan dua port palsu dan durasi singkat; build firmware masih berjalan. Belum ada uji perangkat fisik.


- 2026-12-02 21:31:42 WIB: Preflight credential dan integrasi siklus lulus 22 tes. Upload GLD4 bawaan mensyaratkan profil nulling, termasuk board pembanding tanpa sensor; paket studi perlu jalur khusus yang mempertahankan batas tanpa reset NVS.


- 2026-12-02 21:32:35 WIB: Heartbeat SLA breach: jeda sekitar beberapa menit sejak catatan terakhir; tidak ada klaim verifikasi baru. Pengujian terintegrasi perekam 14/14 dan tes preflight/cycle 22/22 lulus. Build kandidat masih diperiksa.


- 2026-12-02 21:34:24 WIB: Build kandidat terisolasi lulus (RAM 60,4%, Flash 17,8%); belum dikemas atau diuji fisik. Jalur upload bawaan memerlukan adaptasi spesifik kandidat.


- 2026-12-02 21:39:25 WIB: Kandidat pertama berhasil build dan diverifikasi hash. Kandidat dirapikan agar menyimpan MQ mentah; build ulang sedang berjalan, paket lama diarsipkan, paket baru belum disetujui uji.


- 2026-12-02 21:39:33 WIB: Koreksi tracker: waktu mulai baris pekerja sebelumnya merupakan perkiraan; pencatatan pemantauan dimulai ulang dengan waktu aktual.


- 2026-12-02 21:45:50 WIB: Scheduler kipas untuk studi memakai Gld24vCycle yang sama tanpa ketergantungan binding model; pengujian C++ jadwal lulus. Simulasi perekam 15 tes lulus; build firmware revisi aktif.


- 2026-12-02 21:47:35 WIB: Audit paralel dimulai setelah pengguna mengizinkan; lingkup file terpisah dan tidak ada akses perangkat. Waktu pemantauan dicatat mulai saat tracker ini diperbarui.


- 2026-12-02 21:48:45 WIB: Heartbeat SLA breach: sekitar 55 detik sejak pembaruan sebelumnya; pekerja paralel masih aktif dan build teramati berjalan.


- 2026-12-02 21:52:00 WIB: Audit menemukan risiko hotspot mengubah power, restart pada board pembanding tanpa ADC, dan invalid satu MQ menutupi channel lain; guard terisolasi diterapkan. Build revisi dimulai. Heartbeat SLA sempat terlewat selama integrasi; nilai perkiraan tidak dipakai sebagai bukti uji.


- 2026-12-02 21:55:54 WIB: Audit upload selesai (152 uji Hub dan uji UI lulus); audit firmware menemukan mode NVS NULLING dapat memicu kalibrasi serta power cache bukan readback. Kandidat kini memaksa mode RAM dan membaca PCF berkala; build revisi berjalan. Tidak mengakses COM.


- 2026-12-02 21:56:55 WIB: Uji kipas C++ lulus, 20 uji perekam dan 152 uji Hub dilaporkan lulus. Audit menemukan perlunya mode RAM INFERENCE dan readback pin PCF berkala; kode guard ditambahkan dan build final berjalan. Bukti fisik masih belum tersedia.


- 2026-12-02 22:01:54 WIB: 22 tes perekam lulus termasuk PCF aktual, SHT usang, validitas per sensor dan data parsial. Audit source mendapati readGldMode menulis NVS dan boot COM7 dapat lambat; guard per kandidat studi ditambah; 10 tes source contract lulus sebelum final guard. Heartbeat SLA terlewat selama integrasi; no physical proof.


- 2026-12-02 22:06:05 WIB: Koreksi presentasi: persentase sekarang dihitung dari milestone selesai, bukan perkiraan aktivitas; 2 dari 6 milestone lulus.


- 2026-12-02 22:06:45 WIB: Audit akhir source: SHT tetap dilayani pada board tanpa MQ, serial+DONE berjalan pada 24V, JSON study 4608 dialokasikan; ukuran dan kontinuitas fisik belum diuji. Build final masih berjalan. Heartbeat mungkin terlambat karena durasi eksekusi host; status tidak diartikan sebagai bukti fisik.


- 2026-12-02 22:07:40 WIB: Simulasi durasi lengkap 600+3600 detik lulus 3/3, memakai loop dan CSV aktual dengan jam/port disimulasikan. Harness JSON 32-bit memakai 2133 dari 4608 byte, tidak overflow; performa nyata tetap perlu uji perangkat.


- 2026-12-02 22:08:59 WIB: Koreksi kemajuan 2/6 milestone karena audit menemukan risiko frame serial terpecah; perekam sedang diperbaiki. Uji durasi penuh 3/3 diverifikasi ulang oleh Codex; build final teramati masih berjalan.


- 2026-12-02 22:09:42 WIB: Build kandidat masih hidup (PID tool session 36850); source contract plus scheduler/regresi lulus 33/33. Audit serial parsial dan pemeriksaan upload paralel sedang aktif.


- 2026-12-02 22:19:34 WIB: Build final berhasil; hash image dipin dan divalidasi, paket app-only terdaftar, Hub/bridge/recorder hidup. Uji perekam 30/30, tes source/scheduler/preflight 33/33, uji Hub 154/154, serta UI lulus. Status 6/6 merujuk persiapan offline, bukan bukti perangkat fisik. Polling snapshot dapat melewatkan scan.


