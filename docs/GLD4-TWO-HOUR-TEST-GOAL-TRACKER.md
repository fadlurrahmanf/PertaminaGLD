# Pengujian GLD4: dingin hingga 2 jam

Last tracker heartbeat: 2026-11-26 01:40:58 WIB — firmware .4 kembali, 8 sensor valid, inferensi dan transmit berhasil; uji 2 jam belum selesai
Last evidence update: permintaan pengguna, firmware .4 sebelumnya

## Progress dashboard
| Scope | Progress | Status | Catatan |
|---|---:|---|---|
| **Overall goal** | **25%** | Active | Bobot sama 25% × (100% + 1% + 0% + 0%). |
| 1. Persiapan dan pemeriksaan | 100% | Done | Firmware coldtest2 diverifikasi, SHT40 valid. |
| 2. Pendinginan 10 menit | 100% | Done | OFF sekitar 00:05:12, SHT40 tiap 1 detik. |
| 3. Pencatatan 2 jam | 49% | Incomplete | Data delapan sensor dan SHT40. |
| 4. Analisis dan pemulihan | 0% | Not started | Evaluasi tren dan data hilang. |

## Work items
| ID | Pekerjaan | Progress | Status | Gate berikutnya | Catatan |
|---|---|---:|---|---|---|
| 1.1 | Audit kendali dan penyimpanan | 100% | Done | Selesai | Coldtest2 siap, SHT40 valid saat power OFF. |
| 2.1 | Pendinginan | 67% | Active | 10 menit OFF dan data SHT40 | Mulai sekitar 00:05:12 WIB, valid 64,4 C / 12,2% RH. |
| 3.1 | Pencatatan | 0% | Not started | Rekaman 2 jam utuh | Belum dimulai. |
| 4.1 | Analisis | 0% | Not started | Laporan, file dan status perangkat | Belum dimulai. |

## Issue register
| ID | Status | Evidence | Next gate |
|---|---|---|---|
| T1 | Open | Firmware .4 menolak perintah power sensor dalam inference 24 V. | Temukan jalur yang terbukti untuk pendinginan tanpa merusak profil. |
| T2 | Open | SHT40 dan penyimpanan kontinu selama OFF/perekaman belum diverifikasi. | Readback fisik dan CSV. |

Protected: NVS, profil nulling, model, firmware dan data terdahulu.

## Current work
Tidak ada sub-agent aktif. Audit perangkat dan Operator Hub sedang berjalan; gate berikutnya ialah jalur pendinginan yang terbukti.















- Operator Hub mewajibkan COM diputus sebelum Dataset Wireless. Firmware uji direvisi untuk menyimpan data pendinginan di RAM sampai dapat diambil ulang; reset perangkat dapat menyebabkan bagian RAM hilang dan harus dinyatakan. 10 menit OFF + 2 jam ON, kipas 5/180 detik.

## Bukti sesi pertama
Pendinginan 650,673 detik; 649 pembacaan SHT40. Sensor ON 3506,503 detik; 7009 sampel terverifikasi. Putus Wi-Fi; sesi berakhir device_terminal. Firmware coldtest3 kemudian dua kali fault siklus; firmware .4 dipulihkan dan menghasilkan allValid=1, inferensi valid dan TX OK pada 01:40:34-36 WIB. Uji dua jam belum lengkap.
Excel: outputs/gld4-sesi1-report/GLD4_Sesi1_Pendinginan_Pemanasan.xlsx.

