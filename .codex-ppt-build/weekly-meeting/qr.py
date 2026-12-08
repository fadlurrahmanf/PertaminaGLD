import sys
sys.path.insert(0, 'D:/Github/PertaminaGLD/.codex-ppt-build/weekly-meeting/qrdeps')
import qrcode
url = 'https://www.tokopedia.com/archive-technostore12-1692403690/terlaris-harga-sale-solar-panel-12w-29-35cm-papan-solar-solar-cell-panel-surya-6v-1731696346905937067?extParam=ivf%3Dfalse%26keyword%3Dpanel+surya+12+watt+6+volt+fotovoltaik%26search_id%3D202611250901376DA37DD3139AA42DB8J4%26src%3Dsearch&t_id=1795597282279&t_st=4&t_pp=search_result&t_efo=search_pure_goods_card&t_ef=goods_search&t_sm=&t_spt=search_result'
qrcode.make(url).save('D:/Github/PertaminaGLD/.codex-ppt-build/weekly-meeting/qr-panel.png')
