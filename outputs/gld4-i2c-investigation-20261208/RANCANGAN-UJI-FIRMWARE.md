# Rancangan uji firmware GLD4: kegagalan TCA9548A saat nulling all-on

Status: RANCANGAN. Belum ada kode, build, flash, atau uji fisik. GLD1 read-only.

## Dasar bukti (log 2026-12-08, controller-diag.log)
- Bus I2C akar hidup saat gagal: SDA=SCL=1, SHT40 0x44 dan PCF 0x20 ACK.
- Hanya TCA 0x71 berhenti ACK, putus-putus (1 probe ACK dengan ctl=0x40, 1 deselect ACK, sisanya NACK).
- Preflight all-on (tulis+baca DAC 0, 8 channel, tanpa ADC) lulus; kegagalan muncul setelah
  aktivitas ADS1256 + penulisan DAC berulang.
- Run lama: gagal di tengah CH1 tanpa pindah channel. Run baru: gagal di awal CH2 (pindah ke mux 6).

## Hipotesis yang dibedakan (semuanya BELUM terbukti)
| Kode | Hipotesis | Prediksi bila benar |
|---|---|---|
| H1 | Suplai 3V3/reset TCA terganggu oleh beban all-on | Gagal hanya saat 8 rail ON; hilang bila rail dikurangi |
| H2 | Kopling noise dari SPI ADS1256 / pengambilan sampel | Gagal hanya bila ADC aktif; I2C murni tahan lama |
| H3 | Cabang tertentu (mux 6 / MQ135) mengganggu TCA | Gagal terkait pemilihan cabang itu, apa pun urutannya |
| H4 | Margin timing I2C (kecepatan/pull-up) | Gagal berkurang saat clock diturunkan |
| H5 | Jumlah transaksi/akumulasi (bukan beban) | Gagal setelah N transaksi, tak peduli kondisi |

## Perintah baru (diusulkan, hanya build diagnostik, tidak menyimpan NVS)
`RUN_I2C_STRESS_JSON {"mode":..,"channels":mask,"iterations":N,"adc":0|1,"clockHz":100000|50000,"powerMask":0xFF|..}`
- Loop: select cabang -> tulis DAC (nilai pola tetap, mis. 0 dan 1010) -> baca balik -> deselect.
- Opsi `adc=1`: sisipkan pembacaan ADS1256 gain 64 seperti nulling (tanpa menulis profil).
- Setiap iterasi gagal mencatat `GLD4_DAC_I2C_DIAG/PROBE` (sudah ada) + nomor iterasi.
- Berhenti di kegagalan pertama atau N iterasi; ringkasan: iterasi sampai gagal, tahap, channel.
- Setelah selesai: pulihkan DAC ke 0, daya sesuai status awal. Tidak ada tulis profil/NVS.

## Matriks uji (urut, hentikan bila TCA mati; power-cycle penuh antar-run)
| # | powerMask | ADC | Channel | clock | Tujuan |
|---|---|---|---|---|---|
| 1 | 0xFF | 0 | semua, berurutan | 100k | I2C murni all-on; uji H2/H5 |
| 2 | 0xFF | 1 | semua, berurutan | 100k | tiru nulling; harus mereproduksi gagal |
| 3 | 0xFF | 1 | hanya mux 7 (CH MQ8) | 100k | tanpa pindah cabang; uji H3 |
| 4 | 0xFF | 1 | hanya mux 6 (MQ135) | 100k | uji H3 |
| 5 | 0x01 (1 rail) | 1 | semua | 100k | uji H1 (beban rendah) |
| 6 | 0xFF | 1 | semua | 50k | uji H4 |
Run 2 harus lebih dulu gagal; bila tidak mereproduksi, hentikan dan ulang sebelum lanjut.
Tiap run diulang 3x (ada indikasi putus-putus), dilaporkan bersama jumlah iterasi sampai gagal.

## Interpretasi
- Gagal hanya di #2 (bukan #1): ADC/SPI terlibat (H2).
- Gagal di #1 juga: murni I2C/suplai/cabang.
- Hilang di #5: beban rail (H1). Hilang di #6: timing (H4).
- Terikat satu cabang di #3/#4: H3. Tidak ada pola: H5 atau perlu pengukuran fisik 3V3/RESET.
- Tak satu pun uji membuktikan kerusakan hardware; hasil hanya mempersempit.

## Batasan keselamatan
- Tanpa tulis NVS, tanpa Confirm/profil; fail-safe nulling tak diubah.
- Sensor tetap ON selama uji all-on; run #5 sengaja mematikan rail HANYA di build diagnostik ini
  dan hanya dengan persetujuan eksplisit pengguna.
- Upload dilakukan pengguna/dengan persetujuan; pakai paket Hub terpisah + backup, pin hash kontrak diperbarui.
- Udara bersih harus dikonfirmasi pengguna sebelum uji ber-ADC.
- Paralel (opsional, tanpa firmware): ukur 3V3 di VCC TCA dan RESET TCA dengan osiloskop saat run #2.

## Estimasi pekerjaan
Implementasi perintah + tes host (simulasi I2C seperti test_gld4_dac_i2c_diagnostics) -> build -> paket Hub
-> upload oleh pengguna. Tidak dikerjakan sebelum rancangan ini disetujui.

## Addendum implementasi (firmware 6AED3FDF...)
Perintah serial: `RUN_I2C_STRESS_JSON {"channels":<mask>,"iterations":<1..500>,"adc":0|1,"clockHz":100000|50000,"powerMask":<opsional>}`
Hanya mode Running idle; batas waktu 150 s; tanpa NVS; DAC & PCF dipulihkan; hasil: `GLD4_I2C_STRESS_RESULT=PASS|FAIL ...`.
Koreksi matriks: run #5 memakai `channels=1` (mux 7) dan `powerMask=1` (hanya rail CH MQ8) lalu dibandingkan dengan run #3;
mask channel 8 sensor dengan 1 rail akan NACK di MCP yang tak berdaya sehingga membingungkan hasil.
Catatan: recovery I2C (i2c.end/begin) mengembalikan clock ke 100k; run 50k hanya valid sampai kegagalan pertama.

Perintah per run (kirim satu per satu, setelah 8/8 stabil, udara bersih, power-cycle antar-run):
1. {"channels":255,"iterations":100,"adc":0,"clockHz":100000}
2. {"channels":255,"iterations":100,"adc":1,"clockHz":100000}
3. {"channels":1,"iterations":100,"adc":1,"clockHz":100000}      (mux 7 / MQ8)
4. {"channels":2,"iterations":100,"adc":1,"clockHz":100000}      (mux 6 / MQ135)
5. {"channels":1,"iterations":100,"adc":1,"clockHz":100000,"powerMask":1}
6. {"channels":255,"iterations":100,"adc":1,"clockHz":50000}
