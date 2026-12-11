# Laporan: Nulling GLD4 (ID 1001, COM3) — 9 Desember 2026

Status akhir: **nulling berjalan 8/8 dan profil tersimpan (2 run berturut-turut)**. Keluaran sensor
di mode Running **belum sesuai target** untuk 6 dari 8 sensor (lihat bagian 5).
GLD1 hanya dibaca, tidak diubah. Semua perubahan firmware ada di stage terisolasi
`firmware/.pio/gld4-seq-null-build-20261209/`; source di workspace utama belum memuatnya.

Legenda: **[Bukti]** = terukur dari log/pengukuran. **[Dugaan]** = belum terbukti.

## 1. Masalah awal
- TCA9548A (0x71) berhenti ACK saat nulling dengan 8 rail sensor ON. **[Bukti]** (uji stres, run 1, 2, 6).
- Satu channel saja, 100 penulisan, aman. **[Bukti]** (run 3, 4).

## 2. Keputusan dan rancangan
Aturan "8 sensor ON selama nulling" diganti **nulling satu-satu**: nyalakan satu rail, tunggu stabil
(maks 10 menit), nulling, matikan, lanjut. Urutan ch 0–7. Profil semua-atau-tidak.
Dokumen: `RANCANGAN-NULLING-SATU-SATU.md`, `RANCANGAN-NULLING-LACAK-TEBING.md`.

## 3. Hasil per tahap
### 3.1 Nulling satu-satu (tanpa pelacak kurva)
| Run (log) | Berhasil | Catatan |
|---|---|---|
| 1 (`controller-seq.log`) | 7/8 | MQ2 gagal (`no_valid_candidate`) |
| 2 (`controller-seq2.log`) | 5/8 | MQ2 gagal (`ambiguous_crossing`) |
| 3 (`controller-seq3.log`) | 5/8 | MQ2 gagal; run ini dengan pemanasan 60 s (dicabut, tidak membantu) |
| 4 (`controller-seq4.log`) | 5/8 | MQ2 gagal (`no_valid_candidate`) |

Sensor lain yang gagal di tiap run: lihat log masing-masing (tidak saya rangkum ulang di sini).

**[Bukti]** 0 gangguan TCA di 4 run. Kegagalan nulling bersifat algoritma/pengukuran.

### 3.2 Penyebab kegagalan nulling **[Bukti dari sapuan penuh nilai MCP MQ5 dan log]**
- Kurva nilai MCP → tegangan datar lalu naik ±1 mV per langkah mulai ±nilai MCP 660; jendela target hanya 0,6–1,8 mV.
- Titik naik bergeser antar percobaan (MQ5: 661 → 673 → 677 dalam 27 menit).
- 13 dari 13 kegagalan konfirmasi: semua kandidat di bawah target.
- Penyebab pergeseran (termal setelah rail dinyalakan) masih **[Dugaan]**.

### 3.3 Pelacak kurva (disetujui: 60 langkah nilai MCP, bracket 8)
- Konfirmasi melacak ke atas/bawah sampai 60 langkah, terima nilai MCP pertama yang ≥ target.
- `ambiguous_crossing` dengan bracket ≤ 8 diserahkan ke konfirmasi.
- Hanya aktif di build sequential. Gain 64, satu retry, aturan terima tidak berubah.

### 3.4 Hasil dengan pelacak kurva
| Run | Firmware | Sensor | Waktu | Simpan profil |
|---|---|---|---|---|
| 1 | `5ce8e656…` | 8/8 | 234 s | GAGAL (bug commit EEPROM, diperbaiki) |
| 2 | `6df466f3…` | 8/8 | 226 s | GAGAL (verifikasi akhir ch7 terbaca 767) |
| 3 | `6df466f3…` | 8/8 | 196 s | OK (profil 3) |
| 4 | `6df466f3…` | 8/8 | 229 s | GAGAL (ch7 terbaca 1043) |
| 5 | `e384fe98…` | 8/8 | 236 s | GAGAL (ch7 terbaca 767, lalu read gagal) |
| 6 | `d8369bbd…` | 8/8 | 220 s | OK (profil 4) |
| 7 | `d8369bbd…` | 8/8 | 212 s | OK (profil 5) |

*Diverifikasi ke log `controller-knee1b..7.log`: hasil 8/8, alasan gagal simpan, ID profil, dan durasi (234/226/196/229/236/220/212 s) cocok. Kolom firmware diambil dari catatan sesi, tidak tertulis di log.*

MQ5 dan MQ2 sering lulus di percobaan ke-2 (retry yang memang disediakan).
Boot setelah run 6 menerapkan profil 4 dengan 8 nilai MCP terbaca-balik cocok
(909, 576, 858, 721, 919, 1050, 1043, 707). Setelah run 7 belum RESTART untuk cek profil 5.

### 3.5 Perbaikan di sepanjang jalan
1. **Bug commit EEPROM:** nilai MCP tidak ditulis ke EEPROM MCP bila nilai volatil sudah sama. Kini selalu `writeDacPersistent`. **[Bukti]**
2. **Verifikasi akhir 8 channel dihapus** (hanya build sequential). Sapuan baca dengan 8 rail ON selalu gagal di ch7 (767/1043/read=0); pembacaan ulang tidak menolong.
   Penggantinya: simpan hanya bila 8 verifikasi baca-balik per channel saat commit (rail ON) semuanya cocok.
   **Catatan:** ini sedikit lebih longgar dari sebelumnya. Boot tetap membaca balik 8 nilai MCP.
3. Penyebab ch7 terbaca salah pada sapuan 8 rail: **belum diketahui** (kemungkinan masalah bus I2C/TCA yang sama dengan awal).

## 4. Perubahan Running dan Hub
- **Pembacaan saat pemanasan:** `case State::Warmup: break;` membuat sensor tidak dibaca (sampleMs beku), Hub menolak sampel ber-sampleMs sama, grafik kosong **[Bukti]**.
  Kini sensor dibaca (observasi saja, tanpa klasifikasi/alarm/kirim) saat pemanasan dan menunggu siklus. Buffer ML di-reset lagi saat kipas ON.
  Terverifikasi: sampleMs maju terus; Hub menampilkan garis kontinu.
- **Kartu Gas:** menahan hasil siklus terakhir ("LPG · hasil siklus terakhir") di fase menunggu. Perlu Ctrl+F5 di Hub. Uji `test_running_replay.cjs` diperbarui (perilaku lama sengaja diubah).
- Uji `test_gld4_cycle_status.cjs` gagal sebelum perubahan ini (`parseLegacyLine` tidak terdefinisi); tidak terkait.

## 5. Temuan terbuka (penting)
**Keluaran Running tidak mendekati target nulling.** **[Bukti]** (cek 12,6 menit setelah profil 5, dan pemantauan 7 menit dengan kipas ON)

| Sensor | Menunggu (mV) | Sampling kipas ON (mV) | Target (mV) |
|---|---|---|---|
| MQ8 | 66,8 | 66,9 | 2,3 |
| MQ135 | 1,1 | 1,2 | 1,9 |
| MQ3 | 7,2 | 6,1 | 0,5 |
| MQ5 | 60,6 | 60,5 | 1,9 |
| MQ4 | 32,4 | 33,1 | 3,1 |
| MQ7 | 60,0 | 60,6 | 5,2 |
| MQ6 | 73,4 | 74,8 | 1,3 |
| MQ2 | 46,3 | 46,1 | 3,2 |

- Kipas tidak mengubah tegangan (selisih ±1 mV). Nilai mapan, tidak turun seiring waktu.
- Model memberi **LPG 99%, alarm=1** di tiga siklus berturut-turut (log `GLD_ML_RESULT`) di udara bersih.
  Kemungkinan salah deteksi akibat offset. **[Dugaan]** (belum diuji dengan nulling yang benar).
- Penyebab offset: **[Dugaan]** nilai MCP dihitung saat sensor baru menyala ±30 s, sedangkan Running sensor hangat penuh sehingga titik naik bergeser.
  Arah pergeseran dari sapuan sebelumnya (naik saat hangat) tidak cocok dengan arah masalah ini, jadi bisa ada penjelasan lain.

### Masalah lain (belum dikerjakan)
- `CANCEL_FULLSCALE_SWEEP` saat sapuan berjalan membuat board panic (stack canary di `loopTask`).
- Bus I2C (TCA, SHT40, PCF) tidak ACK bersamaan pada beberapa kejadian; setelah nulling (lulus atau gagal) TCA kadang "tidak terdeteksi" sampai RESTART.
- Saat board di mode nulling (retry), RESTART ditolak "busy"; gunakan `SET_MODE inference` dulu.
- Sapuan penuh meninggalkan MCP di nilai 4095.
- Baseline nulling (+1,26 mV) berbeda dari sapuan penuh (±1 mV); belum ditelusuri.

## 6. Langkah berikutnya (usulan)
1. Sapuan penuh nilai MCP pada satu sensor yang sudah hangat (mis. MQ5, ±13 menit) untuk melihat nilai MCP yang benar-benar menghasilkan tegangan = target. Bila jauh dari nilai MCP hasil nulling (746), nulling dihitung pada kondisi termal yang salah.
2. Tentukan perlu tidaknya pemanasan lebih panjang sebelum nulling (pemanasan 60 s sebelumnya tidak membantu pada algoritma lama).
3. Selidiki penyebab pembacaan ch7 salah pada sapuan 8 rail (akar masalah bus).

## 7. Versi firmware (Hub: `apps/operator-hub/firmware-packages/gld_atex_model_1_running_dataset_candidate/`)
| Hash (SHA-256 awal) | Isi |
|---|---|
| `7c54a2ab…` | sequential, tanpa pemanasan dan tanpa syarat 8 stabil |
| `5ce8e656…` | + pelacak kurva |
| `6df466f3…` | + commit EEPROM selalu ditulis |
| `e384fe98…` | + baca ulang verifikasi akhir (tidak menolong) |
| `d8369bbd…` | + verifikasi akhir 8 rail diganti verifikasi commit (nulling 8/8 + simpan OK) |
| `565a3d62…` | + pembacaan sensor saat pemanasan (**versi sekarang, di Hub dan di board**) |

Versi sebelumnya tersimpan sebagai backup (`before-seq-*`) dan dipin di `firmware/tools/gld4_cycle_bench_contract.py`.

## 8. Berkas pendukung (`outputs/gld4-i2c-investigation-20261208/`)
Log run: `controller-seq*.log`, `controller-knee*.log`; sapuan: `controller-sweep*.out`;
pemantau: `passive.jsonl`, `check7.out`; skrip: `package-seq*.py`, `upload-seq*.mjs`, `controller-*.mjs`, `runnull.sh`.
