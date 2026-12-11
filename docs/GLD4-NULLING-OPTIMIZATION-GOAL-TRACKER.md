# Optimasi Nulling GLD4

Last updated: 2026-12-07 09:44:14 WIB
Last tracker heartbeat: 2026-12-08 12:15:51 WIB
Last evidence update: 2026-12-08 12:09:38 WIB

## Progress dashboard

| Scope | Progress | Status | Note |
|---|---:|---|---|
| **Overall goal** | **47.5%** | Paused | Kandidat terisolasi dan bukti hardware diperlukan. |
| 1. Rancangan dan baseline | 50% | Paused | Audit nulling aktif dan kontrak GLD1. |
| 2. Kandidat dan pengujian host | 100% | Done | Jalur GLD4 terpisah dan regression GLD1. |
| 3. Pengujian fisik | 0% | Paused | Perbandingan bertahap dan validasi akurasi. |

## Progress calculation

25% × 0 + 35% × 0 + 40% × 0 = 0%

| Phase | Weight | Progress | Status | Closure evidence |
|---|---:|---:|---|---|
| 1. Rancangan dan baseline | 25% | 50% | Paused | Baseline serta kriteria uji tercatat. |
| 2. Kandidat dan pengujian host | 35% | 100% | Done | Build dan regression terisolasi lulus. |
| 3. Pengujian fisik | 40% | 0% | Paused | Nulling terukur dan hasil diverifikasi di GLD4. |

### Phase 1 work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 1.1 | Audit baseline dan status board | 100% | Done | Bukti log dan protected GLD1 | Jalur baseline dan nulling aktif diperiksa. |
| 1.2 | Tetapkan kriteria akurasi dan eksperimen | 0% | Active | Kriteria terukur dan limit pengujian | Dalam pemeriksaan |

### Phase 2 work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 2.1 | Implementasi kandidat terisolasi | 100% | Done | Build batch lulus | Build privat berhasil. |
| 2.2 | Tes host serta regression GLD1 | 100% | Done | Test dan build lulus | Tes batch dan regression host lulus. |

### Phase 3 work items

| ID | Work item | Progress | Status | Next gate | Last update |
|---|---|---:|---|---|---|
| 3.1 | Uji bertahap pada GLD4 | 0% | Paused | Lanjut batch 5 ms hanya atas permintaan pengguna | Pengujian dihentikan. |
| 3.2 | Validasi hasil dan simpulkan batas | 0% | Not started | Bukti akurasi dan durasi | Menunggu uji |

## Issue register

| ID | Status | Bukti | Gate penutupan |
|---|---|---|---|
| I1 | Solved | Baseline melaporkan 8/8 dan menyimpan profil 1; log dicatat. | Baseline selesai; akurasi dinilai terpisah. |
| I2 | Open | Jalur GLD4 dapat menerima sampel valid walau belum stabil. | Validasi independen fisik dan fail-closed untuk kandidat. |
| I3 | Solved | Runner ATEX kini memasang flag fast hanya pada GLD1; tes native lulus. | Pertahankan tes profil GLD4 pada kandidat. |

## Current work / agent state

Tidak ada agent aktif saat ini. Pekerjaan dijeda atas permintaan pengguna.

## Evidence log

- 2026-12-07 09:44:14 WIB: Pengguna menyetujui upload kandidat dan nulling berulang pada GLD4 COM3. Paket baseline dan jalur GLD1 dilindungi.


- 2026-12-07 09:45:13 WIB: Baseline host GLD1/GLD2/ATEX lulus setelah koreksi flag runner; nulling COM3 masih aktif dan belum diganggu.








- 2026-12-07 09:48:12 WIB: Uji native GLD1, GLD2, ATEX normal dan kandidat lulus 4/4; kasus transien dan noise menguji penolakan 5 ms serta fallback 10 ms. Build privat masih berlangsung; belum ada bukti board.














- 2026-12-07 09:53:57 WIB: Build Model 1 kandidat privat lulus, RAM 60.4%, flash 17.8%; paket standar dan GLD1 tidak diganti. Tidak ada hasil uji fisik kandidat.
































- 2026-12-07 10:11:24 WIB: Baseline selesai 8/8 dan tersimpan profileId=1; MQ2 final stable=0 spread=143.9 mV, PASS bukan bukti stabil/akurat. Log baseline disimpan di outputs/gld4-nulling-experiment-20261207/baseline-visible-log.txt.


- 2026-12-07 10:12:15 WIB: Upload kandidat privat dimulai pada GLD4 COM3 setelah baseline selesai dan identitas Model 1 dilihat; NVS tidak dihapus. Tunggu hasil dan hash pemeriksaan.









- 2026-12-07 10:16:14 WIB: Flash kandidat COM3 exit sukses setelah verifikasi hash uploader; gangguan serial berulang tercatat. Perlu readback dan uji nulling fisik.



- 2026-12-07 10:17:07 WIB: Kandidat ter-flash dengan hash terverifikasi; COM3 kembali tersambung dan profil 1 terbaca. Menunggu konfirmasi udara bersih sebelum memulai nulling kandidat.



- 2026-12-07 10:18:08 WIB: Pengguna mengonfirmasi udara bersih; ACK firmware diterima; SET_MODE nulling kandidat dikirim di COM3. Menunggu readback boot dan log eksperimen.








- 2026-12-07 10:22:23 WIB: Uji fisik MQ8 5 ms ditolak: referensi tidak stabil, spread 121.607 µV, beda fast-referensi 15.239 µV, toleransi eksperimen 10 µV; trial 10 ms dimulai. Belum dapat menetapkan titik aman.








- 2026-12-07 10:26:14 WIB: MQ8 10 ms ditolak: referensi tidak stabil, spread 54.465 µV, beda 85.387 µV, batas 10 µV; trial 20 ms dimulai. Belum ada titik aman.







- 2026-12-07 10:29:30 WIB: MQ8 20 ms ditolak: referensi tidak stabil, spread 162.732 µV, beda 78.442 µV, toleransi 10 µV; trial 40 ms dimulai.






- 2026-12-07 10:32:08 WIB: MQ8 40 ms ditolak: referensi stable=0, spread 167.563 µV, beda 31.653 µV; 80 ms dimulai.






- 2026-12-07 10:35:59 WIB: Pengguna mengoreksi metode: setiap dwell diuji pada kedelapan sensor sebagai satu batch; naik hanya jika batch gagal, berhenti saat 8/8 lulus. Percobaan per sensor dihentikan via SET_MODE inference; profil sebelumnya dipertahankan dan menunggu readback.


- 2026-12-07 10:36:15 WIB: ACK mode inference diterima dan readback setelah reboot menunjukkan profil awal ID 1 tetap aktif. Mengubah eksperimen menjadi batch 8 sensor per jeda.


- 2026-12-07 10:36:39 WIB: Source kandidat diubah menjadi batch penuh 8 sensor tiap dwell; profil parsial dari batch berbeda tidak digabung. Menunggu tes dan build baru.



- 2026-12-07 10:37:20 WIB: Koreksi scope batch menurunkan progres kandidat karena build ulang dibutuhkan. Tes host memverifikasi semua 8 sensor diuji pada 5ms dan diulang semua pada 10ms bila satu gagal; profil parsial tidak disimpan.











- 2026-12-07 10:42:07 WIB: Build batch lulus; flash COM3 dimulai dengan hash kandidat diverifikasi dan tanpa reset NVS.









- 2026-12-07 10:45:55 WIB: Firmware batch ter-flash dengan hash terverifikasi; tidak reset NVS. Menunggu reconnect dan mulai batch 5 ms.






- 2026-12-07 10:49:20 WIB: Pengguna meminta pause. Pengujian batch dihentikan dengan SET_MODE inference dan ACK ok; hasil 8 sensor belum lengkap. Firmware eksperimen batch masih terpasang. Jangan lanjut tanpa perintah pengguna.


- 2026-12-07 10:49:35 WIB: Readback boot menunjukkan activeNullingProfileId=1; mode inference kembali. Firmware kandidat batch masih terpasang.


- 2026-12-08 10:02:09 WIB: Pengguna melanjutkan dan meminta mulai setelah 10 menit; tidak menjalankan kalibrasi selama menunggu. Memeriksa status terkini dan menunggu konfirmasi udara bersih.


- 2026-12-08 10:03:16 WIB: Pengguna mengonfirmasi udara bersih dan meminta mulai setelah 10 menit; jadwal mulai tidak sebelum 10:12 WIB. COM3 ID1001 inference profil1, model1 v0.8.30-gld4.4; versi tidak membuktikan hash kandidat terpasang. Verifikasi log batch sebelum klaim uji.









- 2026-12-08 10:09:14 WIB: Pengguna membatalkan waktu tunggu dan meminta mulai sekarang; ACK udara bersih diterima, perintah nulling dikirim. Menunggu log batch 5ms sebagai identifikasi kandidat.








- 2026-12-08 10:13:02 WIB: Batch 5 ms berjalan; MQ8 tidak lolos referensi stabil (spread 178.932 µV, beda 153.059 µV), lanjut MQ135. 1/8 selesai, 0/8 lulus; jangan gabungkan dengan data kemarin.






- 2026-12-08 10:16:19 WIB: Pengguna mengganti metode: algoritma GLD1 ditiru 100% di GLD4; GLD1 read-only, tidak mengubah board atau file GLD1. Batch 5ms dihentikan dan ACK mode inference diterima.





- 2026-12-08 10:18:17 WIB: Kandidat staging GLD4 menggunakan algoritma GLD1 dengan profil pin/mux GLD4. GLD1 read-only; build dan tes menunggu. Pemeriksaan stabilitas independen berbeda dari algoritma GLD1 sehingga tetap diperlukan pembacaan terpisah.



- 2026-12-08 10:19:24 WIB: Tes host kandidat GLD4 meniru jejak GLD1 359 baris, profil GLD4/mux/PCF fixture lulus dan profil parsial tidak disimpan; build privat berjalan. Tidak ada perubahan file GLD1.









- 2026-12-08 10:23:41 WIB: Build kandidat privat GLD4 algoritma GLD1 lulus; flash COM3 dimulai tanpa reset NVS setelah hash input diverifikasi. GLD1 read-only.









- 2026-12-08 10:28:33 WIB: Kandidat algoritma GLD1 ter-flash hash diverifikasi, NVS tidak dihapus; nulling GLD4 dimulai atas persetujuan udara bersih. Menunggu hasil fisik.



- 2026-12-08 10:30:40 WIB: Pengujian fisik GLD4 dengan algoritma GLD1 berakhir PartialSuccess 7/8; MQ135 ADC invalid saat konfirmasi, profil 1 tetap aktif dan inferenceValid=false. Log disimpan; belum membuktikan akurasi dan belum mengubah file atau board GLD1.


- 2026-12-08 10:30:59 WIB: Analisis log: MQ135 pembacaan ADC saturated=1 saat konfirmasi DAC 829; MQ2/MQ5/MQ4 menunjukkan nilai scan jauh dari target. Penyebab fisik belum diketahui; no NVS save untuk partial, profil1 tetap. Menunggu arahan lanjutan; jangan klaim 5ms aman.


- 2026-12-08 10:39:28 WIB: User meminta pengukuran satu kode DAC MQ135 terhadap waktu pada GLD4, GLD1 read-only. Mengkaji cara dan observabilitas sebelum menyentuh hardware.


- 2026-12-08 10:40:07 WIB: Telemetry existing moving average dan scan terhalang binding; tidak sesuai mengukur settling ms. Disiapkan diagnostik privat: DAC 832, timestamp dan ADC mentah/gain, tanpa NVS, restore; kriteria stabilitas belum terdefinisi absolut.




- 2026-12-08 10:41:42 WIB: Uji memerlukan isolasi daya MQ135 dengan tujuh sensor lain mati sementara; izin khusus diminta, belum dilakukan. Build dan analisis dapat dipersiapkan independen.




- 2026-12-08 10:44:03 WIB: Review diagnostik menemukan cadence 50ms tidak memadai untuk awal 5–20ms; kandidat direvisi cadence awal 5ms (dibatasi ADC), lalu 75ms. Audit ulang restore DAC setelah power cycling. Izin perubahan daya sensor lain masih menunggu.


- 2026-12-08 10:44:45 WIB: Pengguna mengizinkan tujuh sensor lain mati sementara. Diagnostik disiapkan dengan backup/readback semua 8 DAC dan restore diverifikasi; uji belum dijalankan.





- 2026-12-08 10:47:45 WIB: Source diagnostik terisolasi selesai, backup/restore 8 DAC dan power, cadence awal 5ms, uji guard dan validasi log; build privat dimulai. Belum ada tindakan board.






























- 2026-12-08 11:05:06 WIB: Build diagnostik GLD4 berhasil; status COM3 ID1001 profile2 inference, dataset tidak aktif; flash kandidat diagnostik dimulai tanpa NVS reset.









- 2026-12-08 11:10:31 WIB: Diagnostik ter-flash dan diverifikasi; status COM3 ID1001 inference profile2/24V/debug; perintah RUN_MQ135_STEP_832 dikirim. Menunggu ACK dan metadata restore.



- 2026-12-08 11:13:16 WIB: MQ135 transisi 828 ke 832 direkam 848 pembacaan/60s, 0 invalid/saturasi; belum stabil kriteria deskriptif ekor, semua 8 DAC, power dan NVS profil2 pulih terverifikasi. Restore firmware pra-tes sedang berjalan.








- 2026-12-08 11:17:21 WIB: Uji MQ135 ADC selama 60s: 848/848 sampel valid, 828 ke 832, gain16, ekor belum memenuhi kriteria deskriptif, settling time tidak dapat ditentukan. DAC 8/8, power dan NVS profil2 pulih; firmware pra-tes dipulihkan hash OK, status ID1001 profile2 dacReady true, binding false.


## Uji pembanding delapan sensor — 2026-12-08 11:22:02 WIB

Permintaan: uji pembanding delapan sensor GLD4 untuk waktu tunggu dan toleransi; user akan menjalankan nulling sendiri. Lindungi GLD1 read-only dan profil tersimpan.

| Item | Progress | Status | Gate berikutnya |
|---|---:|---|---|
| Audit & rancangan | 0% | Active | Ukur konfunder daya dan protokol pengujian. |
| Build dan host checks | 0% | Not started | Kandidat privat terverifikasi. |
| Uji fisik 8 sensor | 0% | Not started | Data mentah, validitas dan restore. |
| Rekomendasi & kesiapan | 0% | Not started | Waktu/toleransi berbasis bukti atau batas jelas. |

Overall belum dapat dihitung; belum ada bobot/gate lengkap.




- 2026-12-08 11:24:19 WIB: User memilih rekomendasi dan meminta cepat; dipilih uji awal sekali kontrol+step 60s per sensor (minimal 16 menit), all rails ON, GLD1 read-only dan nulling penuh dikerjakan user sendiri.









- 2026-12-08 11:28:35 WIB: User konfirmasi udara bersih dan mengizinkan uji diagnostik GLD4 COM3 tanpa reset NVS. Menunggu kandidat, tes, build.






- 2026-12-08 11:32:19 WIB: Kandidat 8-channel staging source dibekukan F63237A1, all rails ON, 1x kontrol+step/channel, cancel dan cross-DAC fail-closed; build privat dimulai. Pengujian fisik menunggu build + validasi host.



- 2026-12-08 11:33:32 WIB: Uji host source F63237: sukses 8 kanal, cancel saat step, gagal write, gagal restore semuanya lulus; parser serial aktual/hardware belum teruji. Build privat berjalan.








- 2026-12-08 11:37:41 WIB: Build privat delapan sensor lulus; host tests 4/4. Status COM3 ID1001 inference profil2 dan dataset idle; flash diagnostik dimulai, NVS tidak dihapus.









- 2026-12-08 11:43:41 WIB: Flash sempat error pada verifikasi terakhir, reconcile verify_flash digest cocok, boot dan profil2 siap. User-authorized uji 8 sensor dimulai; ACK dan START diterima, semua rail ON; capture kontinu aktif.



- 2026-12-08 11:45:55 WIB: Uji all-on berhenti sesudah kontrol MQ8; readback MQ3/MQ2 gagal (read=0), verifikasi akhir seluruh kanal read=0, DAC readiness false; NVS profil2 dan power mask tidak berubah. Meminta izin konkret untuk memulihkan firmware & boot profile; log tersimpan.


- 2026-12-08 11:46:40 WIB: Pengguna menyetujui flash pemulihan firmware GLD4 sebelumnya dan boot apply profil 2, dengan kemungkinan cycling rail/write MCP. Proses restore dimulai. GLD1 read-only.




- 2026-12-08 11:54:34 WIB: Setelah interupsi, flash restore parsial direkonsiliasi mismatch lalu dilanjutkan atas izin pemulihan; final hash verified. Status fresh COM3 ID1001 inference profile2, DAC verified 8/8, dacReady=true, powerMask255, binding=false. Uji 8 sensor belum dilanjutkan.


- 2026-12-08 11:57:16 WIB: Pengguna ingin melakukan upload dan nulling sendiri dari Operator Hub; memilih firmware GLD4 di board dengan algoritma GLD1. Menyiapkan paket backup dan validasi; GLD1 read-only.





- 2026-12-08 12:00:10 WIB: Operator Hub Model1 kini SHA195612 sama image terakhir board, board profile GLD4/algoritma nulling GLD1. Package lama disimpan; endpoint backend aktif menerima hash; tes host lulus. User menguji sendiri, GLD1 read-only.


- 2026-12-08 12:09:09 WIB: User menyetujui GLD4 DAC 0–50 gagal dan meminta perbaikan detail serta kegagalan MQ135; GLD1 read-only dan user akan uji sendiri. Toleransi overshoot perlu arahan.


- 2026-12-08 12:09:38 WIB: User meminta seluruh masalah detail, DAC rendah dan ADC MQ135 diperbaiki untuk uji mandiri; GLD4 DAC 0–50 gagal, GLD1 read-only; toleransi overshoot harus diukur, tidak ditentukan sembarang. Kandidat dan UI dalam pengembangan tanpa upload hardware.











- 2026-12-08 12:20 WIB: User memilih sweep CH3 MQ3 GLD4 COM3 DAC 0–4095 tanpa nulling; baseline diukur DAC 0–10. Sweep berjalan memakai firmware board SHA195612, settle 5 ms, 6 sampel/titik; profil NVS tidak ditulis. Paket Hub Model 1 sudah dipromosikan ke kandidat SHA D41DF0C0 dengan guard DAC 0–50 dan retry ADC; belum diunggah ke board. GLD1 read-only.

- Sweep CH3 MQ3 selesai 100% (4096/4096) titik unik, ADC-valid dan write ACK pada 4096 titik; log restoreCode=7 restoreOk=1, status melaporkan profile 2 dan DAC cache 7, belum ada readback fisik baru. Baseline dan target sweep adalah estimasi, bukan hasil nulling. GLD1 tidak disentuh.

- 2026-12-08 12:43:36 WIB: User meminta algoritma GLD4 tahan noise baseline, firmware di Hub, upload dan nulling lagi; udara bersih dikonfirmasi. Tahap: perubahan/tes host, build dan paket, upload GLD4 COM3, nulling 8 channel serta pemeriksaan target/hasil. GLD1 read-only; overshoot belum memiliki toleransi tervalidasi.

- 2026-12-08 13:03:53 WIB: Kandidat C559159D di-upload ke GLD4 COM3 via Hub; hash flash terverifikasi, NVS dipertahankan. Uji nulling: 0% (0/8) sukses; 7 gagal saturasi ADC pada loncatan, MQ3 gagal recheck biner DAC944 tidak konsisten. Profil aktif 0, mode inference. Perbaikan dan uji ulang diperlukan; GLD1 read-only.

- 2026-12-08 13:04:22 WIB: User meminta bila suatu channel gagal, ulangi channel yang sama sekali; bila kedua percobaan gagal lanjut channel berikut. Berlaku GLD4, GLD1 read-only.

- 2026-12-08 13:20:41 WIB: Kandidat 2E548E01 upload terverifikasi ke GLD4 COM3, NVS dipertahankan. Uji 5 ms: retry satu kali per channel terbukti, 0% (0/8) sukses; MQ3 kandidat 932/939 gagal verifikasi/ambigu. 5 ms belum terbukti aman; lanjut kandidat GLD4-only 10 ms sesuai urutan user, GLD1 read-only.

- 2026-12-08 13:30:39 WIB: Uji 10ms 0% (0/8) berhasil menggunakan auto-gain, sehingga tidak membuktikan performa gain tetap. User mengoreksi: nulling GLD4 harus selalu gain 64, tidak boleh auto-gain. Koreksi implementasi kandidat GLD4; GLD1 read-only.

- 2026-12-08 13:42:41 WIB: Kandidat fixed64 CCDF7384 telah disiapkan di Hub, build dan host lulus; upload fisik gagal pada 50 persen karena COM3 hilang. NVS tidak direset. User mengambil alih upload melalui Operator Hub; jangan jalankan nulling otomatis.

- 2026-12-08 13:50:38 WIB: User melaporkan upload GLD4 Model1 COM3 berhasil; screenshot 13:49:09 mencatat Wrote and verified 1165360 bytes at 0x00010000 dan Hash of data verified, Reset NVS mati. Endpoint Hub saat diperiksa menyajikan SHA256 CCDF73843B3F84757505EEB8D3C97175FE370D78A94BFD428CF269A0948281BC. Screenshot masih menunjukkan 99 persen verifikasi pasca reboot, jadi tidak membuktikan hasil verifikasi identitas akhir. Progress cepat konsisten dengan algoritma yang memeriksa MD5 setiap blok dan melewatkan blok identik dari upaya sebelumnya, bukan bukti pasti semua blok dilewati. Retry hash keseluruhan maksimal 3 kali sudah diterapkan/test host 10/10, namun screenshot tidak menunjukkan retry ini digunakan. Gangguan serial 0x77/0xFC dan hilangnya COM sebelumnya belum diketahui penyebab fisiknya; jangan klaim sudah hilang. Fixed gain64 nulling belum dibuktikan sukses secara fisik. GLD1 read-only.

- 2026-12-08 14:07:50 WIB: User menyetujui hasil kandidat stabil dan di atas target walaupun selisih besar. Firmware GLD4 fixed gain64, retry channel sekali, endpoint binary ikut confirm, kandidat lain diperiksa bila calon sebelumnya tidak stabil, penanda tiap attempt; UI GLD4 memisahkan attempt dan recheck. Kandidat Hub SHA256 7A7E74EBB733BA7B0A5B61149A26DE7E0CBC39CD97AE3E8052C62A68DB0ABEE2, paket CCDF dicadangkan. Host tests dan build lulus, user upload dan uji sendiri; belum ada bukti fisik. GLD1 read-only.

- 2026-12-08 14:35:15 WIB: User meminta hasil Confirm awal valid langsung diterima tanpa recheck tegangan; sebelum nulling 8 sensor harus stabil berdasarkan tabel Running yang diperbaiki, tanpa durasi wajib 60 detik. Observasi sebelum nulling boleh auto-gain, selama nulling tetap gain64. Kandidat Hub SHA 989816AA2CE446B8DE9039F0CC85AAD85643412429380F624DB09B9680D82074, build dan uji host lulus; user upload sendiri, hardware belum diuji, GLD1 read-only.

- 2026-12-08 14:58:36 WIB: User menetapkan stabilitas GLD4 berdasarkan pergantian arah +/− sebelum 10 detik, tanpa ambang mV; arah diukur terhadap data setidaknya 5 detik lalu, data valid/fresh diperlukan. Firmware dan UI memakai sumber sama; sinyal flat dapat stabil, data belum cukup menunggu. Paket Hub SHA256 CD4E6D6E2507C7B8A02DBC9C36CAE6920DEA50A3688199170114EC6F7723401C; build/host tests lulus, firmware belum diuji hardware, user upload sendiri, GLD1 tidak diubah. Kriteria arah tidak membatasi amplitudo osilasi.

- 2026-12-08 15:24:47 WIB: User meminta semua sensor ON saat transisi Running-Nulling dan sepanjang nulling. GLD4 memakai transisi in-place, preflight/service tanpa isolasi, verifikasi DAC all-on sebelum save; jika NACK/mismatch gagal aman. Warna status Stabil hijau, Menaik oranye, Menurun biru, Menunggu abu. Build dan test host lulus, Hub SHA256 0D68EB8BB2178362A608A9C970544EDED2DEF76DBD7E78FFC385328B6722D922; backup CD4E...; user upload sendiri. Perintah ON dan readback PCF bukan bukti kontinuitas daya fisik; komunikasi DAC all-on sebelumnya pernah gagal, belum diuji ulang. GLD1 read-only.

- 2026-12-08 15:56:39 WIB: User meminta handover ke AI lain. Observasi setelah restart GLD4 COM3: 8/8 stabil; TCA detected sebelum run; preflight 8/8 write/read=1 pada mask ON 0xFF; CH1 baseline DAC0/1 berhasil, DAC2 gagal tulis pertama, lalu CH1 retry dan CH2–8 gagal. 0/8 sukses; terakhir TCA false, 0xFF, profil aktif 0. Sebab fisik belum teridentifikasi; writeDac menggabungkan error TCA select/MCP write. Instrumen diagnostik lokal GldDacMux.cpp SHA BEFA846E51F7730CF1D4697D4BE5AE7413BE142E1C317F653E2CAFAC209F197F, test host 1/1 lulus, belum review/build/package/upload; user upload sendiri dan GLD1 read-only. Log outputs/gld4-i2c-investigation-20261208/.

- 2026-12-10 14:41:28 WIB: User meminta lanjut investigasi MQ5/MQ2. Udara bersih dikonfirmasi. User setuju rentang MCP 480-730 langkah5, lintasan naik-turun-naik, jeda1 detik; minimal 5m06s untuk 306 titik. Hasil Claude run9 6/8 memakai rail sequential sehingga jangan ulangi; semua sensor harus ON selama pengukuran dan gain64. Alat existing sweep auto-gain/rail isolasi tidak sesuai. Kandidat diagnostik dibuat di firmware/.pio/gld4-curve-allon-stage-20261210 privat, command blok nulling sequential, checkpoint/restore DAC dan NVS tidak ditulis; belum build/review/flash/hardware, user upload sendiri. Upload/reboot dapat menggilir rail saat boot, perlu warmup ulang dan beritahu user. GLD1 read-only.
