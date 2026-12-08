import os
import sys
import zipfile
import tempfile
import xml.etree.ElementTree as ET
import openpyxl

file = sys.argv[1]
w = openpyxl.load_workbook(file, read_only=True, data_only=True)
s = w['Data sweep']
rows = list(s.iter_rows(min_row=11, max_row=4106, min_col=2, max_col=12, values_only=True))
w.close()
ns = {'c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}
c = '{%s}' % ns['c']
ET.register_namespace('c', ns['c'])

def cache(ref, vals, formula):
    ref.clear()
    num = ET.SubElement(ref, c+'numRef')
    ET.SubElement(num,c+'f').text = formula
    ca=ET.SubElement(num,c+'numCache')
    ET.SubElement(ca,c+'formatCode').text='General'
    ET.SubElement(ca,c+'ptCount', {'val':str(len(vals))})
    for i,v in enumerate(vals):
        if isinstance(v,(float,int)):
            p=ET.SubElement(ca,c+'pt',{'idx':str(i)})
            ET.SubElement(p,c+'v').text=repr(v)

fd,tmp=tempfile.mkstemp(suffix='.xlsx',dir=os.path.dirname(os.path.abspath(file)))
os.close(fd)
with zipfile.ZipFile(file) as old, zipfile.ZipFile(tmp,'w') as new:
    for item in old.infolist():
        data=old.read(item.filename)
        if item.filename in ('xl/drawings/charts/chart1.xml','xl/drawings/charts/chart2.xml'):
            root=ET.fromstring(data)
            limit=4096 if item.filename.endswith('chart1.xml') else 1101
            subset=rows[:limit]
            for i,series in enumerate(root.findall('.//c:scatterChart/c:ser',ns)):
                col='JKL'[i]
                cache(series.find('c:xVal',ns),[r[0] for r in subset],f"'Data sweep'!$B$11:$B${10+limit}")
                cache(series.find('c:yVal',ns),[r[8+i] for r in subset],f"'Data sweep'!${col}$11:${col}${10+limit}")
            data=ET.tostring(root,encoding='utf-8',xml_declaration=True)
        new.writestr(item,data)
os.replace(tmp,file)
