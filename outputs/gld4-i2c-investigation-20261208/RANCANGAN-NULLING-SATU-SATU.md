# Rancangan: nulling GLD4 satu sensor per giliran

Status: RANCANGAN. Belum ada kode, build, atau upload. GLD1 read-only.
Keputusan pengguna (2026-12-09): aturan "8 sensor tetap ON selama nulling" diganti menjadi
nulling satu-satu (nyalakan sensor, tunggu stabil, nulling, matikan, lanjut ke sensor berikutnya).

## Dasar (bukti vs dugaan)
- Bukti: dengan 8 rail ON, TCA9548A berhenti ACK saat berpindah channel (uji stres run 1, 2, 6).
  Satu channel saja, 100 penulisan, aman (run 3, 4).
- Dugaan, BELUM terbukti: skema satu-satu menghilangkan gangguan. Penyebab bisa jumlah rail ON
  atau jumlah perpindahan channel. Rancangan ini aman diuji karena fail-safe tetap berlaku.
- Kode yang ada: build non-trial GLD2 sudah punya mode `one_active_rail_after_warmup`
  (`GldDacMux::setAutomaticSensorPowerControl`, `selectSensorPower` menulis PCF hanya untuk 1 rail).
  Build trial GLD4 menggantinya dengan kebijakan `all_on` (GldUnifiedMain.cpp:5627-5766).

## Urutan per sensor (ch = 0..7, urutan tetap seperti SENSOR_TO_POWER_EN)
0. Prasyarat awal (tetap): Running, 8 sensor stabil sesuai tabel Running, udara bersih terverifikasi.
1. PCF diset hanya rail ch ON, lainnya OFF. Baca balik PCF; mismatch = gagal channel.
2. Tunggu sensor ch stabil: pergantian arah +/- sebelum 10 detik (kriteria yang sama dengan
   `Gld4NullingStability`, bukan ambang mV tetap). Batas waktu per sensor (usulan 10 menit, lihat Keputusan).
   Observasi pra-nulling boleh auto-gain; semua pembacaan nulling memakai gain 64.
3. Preflight MCP ch: tulis DAC 0 + baca balik (TCA hanya memilih 1 channel, tanpa perpindahan).
4. `nullOneChannel` yang ada (gain 64, Confirm awal memenuhi syarat langsung diterima tanpa
   pembacaan ulang, gagal diulang sekali). Tidak ada perubahan algoritma nulling.
5. Simpan hasil ch di memori (dacCode, baselineV, afterV, channelOk). TIDAK menulis NVS dulu.
6. Matikan rail ch, lanjut ke sensor berikutnya.

## Akhir siklus
1. Semua rail dinyalakan kembali (PCF 0xFF), baca balik.
2. Terapkan 8 kode DAC (MCP kemungkinan kehilangan nilainya saat rail mati; catatan uji lama
   menyebut MCP tak berdaya bila rail mati, wiring belum diverifikasi ke schematic).
   Tulis + baca balik tiap channel. Ini satu sapuan 8 perpindahan TCA dengan 8 rail ON;
   di uji stres sapuan pertama selalu lolos, tapi tidak dijamin.
3. Hanya bila 8/8 channelOk dan DAC terverifikasi: simpan profil ke NVS, tandai `nullingProfileApplied`.
4. Kembali ke Running; sensor perlu pemanasan ulang sampai 8/8 stabil (sensor yang dimatikan dingin).

## Fail-safe (tidak boleh melemah)
- Profil tidak disimpan sebagai berhasil bila ada channel gagal atau DAC tidak terverifikasi.
- Gagal di tengah: semua rail dikembalikan ON, profil lama di NVS tetap, status retry diarmed
  (alur retry yang ada: ulang hanya channel gagal).
- TCA tidak ACK pada langkah 3/akhir siklus: log DIAG/PROBE yang sudah ada, tidak lanjut diam-diam.
- Tidak ada mode yang mematikan rail di luar siklus nulling ini; build non-trial tidak berubah.

## Perubahan kode (kandidat terisolasi, flag baru `PGL_GLD4_SEQUENTIAL_NULLING`)
| File | Perubahan |
|---|---|
| GldNullingService.cpp | loop channel: panggil hook "siapkan rail ch + tunggu stabil" sebelum `nullOneChannel`, hook "matikan rail" sesudahnya; hapus `warmupAllSensorsWithCountdown` pada mode ini |
| GldUnifiedMain.cpp | hook power/stabil, `ensureNullingSensorPowerReady` untuk mode satu-satu (kebijakan `sequential`), restore + apply DAC akhir, simpan NVS bersyarat |
| Gld4NullingStability.h | varian `observe` satu channel (kelas sekarang mereset bila ada channel non-finite; channel lain OFF) |
| gld4_cycle_bench_contract.py | pin hash baru + daftar backup (seperti sebelumnya) |
| tests | uji statis: urutan rail, gain 64, tanpa NVS sebelum 8/8, fail-safe; host test stabilitas satu channel |
Workspace Anda tidak ditimpa; build lewat stage terisolasi seperti sebelumnya.

## Durasi (perkiraan bentuk, bukan angka)
Sensor 1 sudah hangat dari Running; sensor 2..8 dingin saat gilirannya, masing-masing menunggu
sampai stabil. Total kira-kira 7 x (waktu pemanasan sampai stabil) + 8 x waktu nulling
+ pemanasan ulang semua sensor di akhir. Angka waktu pemanasan belum saya ketahui; akan diukur di uji pertama.

## Risiko / belum diketahui
1. Gangguan TCA mungkin tetap muncul pada sapuan DAC akhir (8 rail ON). Mitigasi: verifikasi + retry sekali;
   bila tetap gagal, profil tidak diterapkan dan RESTART memulihkan (NVS lama tetap).
2. MCP4725 kehilangan nilai saat rail mati: perlu dipastikan di schematic/uji.
3. Baseline MQ setelah siklus heater mati-hidup bisa berbeda dari baseline Running; nulling memakai
   pembacaan sensor yang sudah stabil, jadi dampaknya seharusnya kecil, tapi perlu diperiksa di hasil.
4. Alternatif bila risiko 1 terjadi: rail kumulatif (sensor yang selesai tetap ON). Belum diuji; tergantung
   hasil uji `channels=3/4` dan rail dikurangi.

## Keputusan yang saya butuhkan dari Anda
1. Batas waktu menunggu stabil per sensor (usulan 10 menit; lewat batas = channel gagal, ulang sekali).
2. Urutan sensor: ikut urutan channel 0..7, atau ada sensor yang harus lebih dulu?
3. Apakah profil NVS boleh dipakai sebagian (channel sukses disimpan, gagal diulang) atau tetap
   semua-atau-tidak (usulan: semua-atau-tidak, sama seperti sekarang).
4. Setelah rancangan disetujui: implementasi + build + upload lewat Hub, lalu satu kali nulling terpantau.

## Verifikasi sebelum klaim berhasil
- Uji statis + build lulus.
- Satu nulling penuh dengan log serial: tiap sensor rail-ON-stabil-nulling-OFF, TCA tanpa kegagalan,
  profil tersimpan hanya bila 8/8, kembali ke Running 8/8 stabil, dan 8 DAC terbaca balik.

## Keputusan pengguna (2026-12-09)
1. Batas waktu stabil per sensor: 10 menit (lewat batas = channel gagal, diulang sekali).
2. Urutan sensor: channel 0..7.
3. Semua-atau-tidak: DEFAULT usulan, belum dijawab pengguna.

## Implementasi (2026-12-09) — dibangun di stage terisolasi, workspace TIDAK diubah
Stage: `firmware/.pio/gld4-seq-null-build-20261209/` (diff terhadap workspace: `sequential-nulling.patch`,
dibuat dengan `--strip-trailing-cr` karena file stage berakhir baris LF). Build SUCCESS, firmware.bin 1.172.928 byte,
SHA-256 `2d3a062fc274772cd77a8b5801808af2e6edd2e91ef7eb83ab51fc57462b490a`. 9 uji statis lulus
(`gld/tests/test_gld4_sequential_nulling.py` di stage). Belum dipaketkan ke Hub, belum diupload, belum diuji di board.

Penyimpangan/penemuan dibanding rancangan:
1. Boot-apply profil memakai `writeDacPersistent` (EEPROM MCP4725) supaya kode bertahan melewati pergantian rail
   (komentar di `applySavedNullingProfileOnly`). Jadi tiap channel yang sukses di-commit ke EEPROM MCP saat rail-nya ON,
   dibaca balik, lalu rail dimatikan. Tidak perlu sapuan tulis 8 DAC di akhir; hanya pembacaan 8 channel
   (`verifyAllOnNullingProfile`, sudah ada) sebelum profil disimpan ke NVS.
2. Karena EEPROM MCP terisi saat run berjalan, kegagalan di tengah → `applySavedNullingProfileOnly()` mengembalikan
   profil NVS lama ke MCP (satu rail per giliran) atau kode 0 bila belum ada profil. Bila listrik putus di tengah run,
   EEPROM bisa campuran; boot berikutnya menerapkan ulang profil NVS (perilaku boot yang ada).
3. Retry selalu 8 channel (tidak ada retry hanya-yang-gagal) agar profil semua-atau-tidak konsisten dengan EEPROM.
4. Sapuan preflight 8-channel dengan 8 rail ON di awal dilewati; preflight MCP dilakukan per channel setelah stabil.
5. Stabilitas satu channel memakai kelas `Gld4NullingStability` apa adanya (channel lain diberi nilai konstan 0 dan tidak dievaluasi).
6. Batas 10 menit per percobaan; gagal diulang sekali (total maks 20 menit per sensor).
