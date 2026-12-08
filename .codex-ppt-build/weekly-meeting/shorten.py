from pathlib import Path
p = Path('D:/Github/PertaminaGLD/.codex-ppt-build/weekly-meeting/visual.mjs')
s = p.read_text(encoding='utf-8-sig')
replacements = {
 'Jaringan lokal sudah digunakan. Uji keamanan masih perlu dilakukan.':'Terhubung.\\nUji keamanan menyusul.',
 'Bahas penghubung data sistem ke frontend yang disediakan Kak Farhan.':'Frontend Kak Farhan\\nMenunggu integrasi data',
 'Tampilan terbaru menunjukkan gateway serta CH pada dua lapisan.':'CH pada dua lapisan',
 'Terdapat satu CH pending dari empat CH.':'1 dari 4 CH pending',
 'Biru: konektor antena Wi-Fi 2,4 GHz pada ESP32.':'Biru: antena Wi-Fi 2,4 GHz',
 'Merah: konektor LoRa STAR tidak digunakan.':'Merah: LoRa STAR tidak digunakan',
 'Kabel antena Wi-Fi direncanakan keluar melalui posisi port LoRa STAR pada casing.':'Kabel Wi-Fi melalui lubang port LoRa STAR',
 'Node Besar V2 · adaptor 5 V via micro-USB\\n12 hari berjalan tanpa masalah yang dilaporkan':'Node Besar V2 · adaptor 5 V\\n12 hari tanpa masalah',
 'Tanda merah: port LoRa STAR pada casing.':'Merah: port LoRa STAR',
 'Direncanakan untuk jalur keluar antena Wi-Fi gateway.':'Jalur antena Wi-Fi gateway',
 'Panel 10 W masih defisit baterai. Perhitungan kebutuhan daya dan evaluasi opsi 12 W akan dilakukan.':'10 W: baterai defisit\\n12 W: hitung kebutuhan daya',
 'Lubang tengah untuk kabel. Celah di sekitar kabel perlu ditutup: gland atau sealant?':'Lubang tengah untuk kabel\\nCelah: gland atau sealant?',
 "65,620,1100,50,16,'#138497'":"65,610,1100,70,16,'#138497'",
 'Stack yang tersedia di proyek':'Stack sistem saat ini',
 'Gateway → MQTT melalui jaringan lokal → Node-RED untuk pengolahan data':'Gateway   →   MQTT   →   Node-RED',
 'MySQL / CSV tersedia pada alur pencatatan dataset.':'Dataset: MySQL / CSV',
 'Secara teknis memungkinkan melalui antarmuka data. Konfirmasi stack frontend, format data, akses API atau mekanisme pembaruan, lalu uji bersama.':'Integrasi memungkinkan.\\nKonfirmasi: API, format data, dan pembaruan.',
 'Uji keamanan router dan bahas antarmuka data untuk frontend Kak Farhan.':'Uji keamanan router. Bahas API dengan Kak Farhan.',
 'Siapkan antena 2,4 GHz untuk 1 gateway dan uji jangkauan pada lokasi pemasangan.':'Siapkan antena 2,4 GHz untuk 1 gateway.',
 'Hitung kebutuhan panel. Ukur lubang dan kabel CH kecil serta CH besar; tentukan gland atau sealant.':'Hitung panel. Ukur kabel dan lubang CH. Pilih gland atau sealant.',
 'Laporan_Weekly_Meeting_GLD_Visual_v8.pptx':'Laporan_Weekly_Meeting_GLD_Ringkas.pptx',
 'visual-validation-v8.json':'visual-validation-ringkas.json',
}
for old, new in replacements.items():
    if old not in s: raise ValueError(f'Not found: {old}')
    s=s.replace(old,new)
p.write_text(s,encoding='utf-8')
