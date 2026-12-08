from pathlib import Path
p=Path('D:/Github/PertaminaGLD/.codex-ppt-build/weekly-meeting/visual.mjs')
s=p.read_text(encoding='utf-8-sig')
s=s.replace('`${n} / 12`','`${n} / 10`')
start=s.index("{\n const s=page('Stack dan integrasi frontend',9)")
end=s.index("{\n const s=page('Tindak lanjut dan kebutuhan',12)",start)
slide=r'''{
 const s=page('Stack dan integrasi frontend',9);
 await pic(s,`${root}/outputs/weekly-meeting-gld/ilustrasi-integrasi.png`,100,130,1080,185);
 text(s,'Gateway',438,305,125,28,13,'#102B43',true);text(s,'MQTT',540,305,90,28,13,'#102B43',true);text(s,'Node-RED',630,305,145,28,13,'#102B43',true);text(s,'Frontend',755,305,190,28,13,'#102B43',true);
 text(s,'GATEWAY → MQTT',55,345,365,30,15,'#138497',true);
 text(s,'gld/gateway/uplink\ngld/gateway/topology\n\nJSON: gatewayId, frameHex, frameLen, rssi, snr, parseStatus.\n\nFrame valid: srcId, dstId, seq, msgType dan payloadLen.',55,385,365,220,14);
 text(s,'NODE-RED',455,345,350,30,15,'#138497',true);
 text(s,'Validasi AppFrame / CRC16; dekripsi AES-128-GCM dengan key server.\n\nOutput MQTT:\ngld/server/decoded\ngld/server/alarm\n\nDataset: MySQL dan CSV.',455,385,350,220,14);
 text(s,'APLIKASI FRONTEND',850,345,365,30,15,'#138497',true);
 text(s,'Sudah ada di flow:\nGET /pertamina-gld/topology\n(JSON node, rute, discovery)\n\nSensor dan alarm: sepakati API / MQTT, format data, autentikasi dan pembaruan.',850,385,365,220,14);
 text(s,'Integrasi frontend belum diuji dengan data nyata.',55,630,1100,32,14,'#102B43',true);
}
'''
s=s[:start]+slide+s[end:]
s=s.replace("page('Tindak lanjut dan kebutuhan',12)","page('Tindak lanjut dan kebutuhan',10)")
s=s.replace('Laporan_Weekly_Meeting_GLD_Kontrak_Integrasi.pptx','Laporan_Weekly_Meeting_GLD_10_Slide.pptx').replace('visual-validation-kontrak.json','visual-validation-10-slide.json')
p.write_text(s,encoding='utf-8')
