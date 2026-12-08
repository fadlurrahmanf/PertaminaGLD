from pathlib import Path
p=Path('D:/Github/PertaminaGLD/.codex-ppt-build/weekly-meeting/visual.mjs')
s=p.read_text(encoding='utf-8-sig')
start=s.index("{\n const s=page('Stack dan integrasi frontend',9)")
end=s.index("{\n const s=page('Tindak lanjut dan kebutuhan',10)",start)
slide=r'''{
 const s=page('Contoh integrasi aplikasi frontend',9);
 text(s,'KEBUTUHAN FRONTEND',60,170,350,35,17,'#138497',true);
 text(s,'Topologi: gateway, CH dan rute\n\nSensor: ID node, hasil, waktu\n\nAlarm: status dan waktu kejadian\n\nSumber data saat ini: MQTT → Node-RED',60,225,350,300,16);
 text(s,'API / ANTARMUKA',455,170,350,35,17,'#138497',true);
 text(s,'Tersedia pada flow:',455,225,350,35,15,'#102B43',true);
 text(s,'GET /pertamina-gld/topology',455,265,350,65,14);
 text(s,'Usulan untuk dibahas:',455,345,350,35,15,'#102B43',true);
 text(s,'GET /api/nodes\nGET /api/alarms\nGET /api/history?nodeId={id}',455,385,350,110,14);
 text(s,'Endpoint usulan belum dikonfirmasi.',455,535,350,48,13,'#138497',true);
 text(s,'CONTOH JSON MOCK',850,170,355,35,17,'#138497',true);
 text(s,'{\n  "nodeId": "0x1001",\n  "gatewayId": "0x0001",\n  "status": "online",\n  "alarm": false,\n  "batteryMv": 3700,\n  "updatedAt": "2026-11-25T14:00:00+07:00"\n}',850,220,360,245,14);
 text(s,'Simulasi; field dan format masih perlu disepakati.',850,495,355,80,14,'#138497',true);
 text(s,'Integrasi frontend belum diuji dengan data nyata.',60,625,1120,35,14,'#102B43',true);
}
'''
s=s[:start]+slide+s[end:]
s=s.replace('Laporan_Weekly_Meeting_GLD_10_Slide.pptx','Laporan_Weekly_Meeting_GLD_Mock_API.pptx').replace('visual-validation-10-slide.json','visual-validation-mock-api.json')
p.write_text(s,encoding='utf-8')
