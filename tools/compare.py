from pathlib import Path
from lxml import html
import csv,re,json,zipfile,hashlib,xml.etree.ElementTree as et,math
runs=Path('runs')
fr,en=[next((runs/l).glob('Geomapia_Terrain_*')) for l in ('french','english')]
def numeric(p):
 with p.open(encoding='utf-8-sig',newline='') as f:
  reader=csv.DictReader(f,delimiter=';')
  rows=[]
  for row in reader:
   vals={}
   for k,v in row.items():
    try: vals[k]=float(v)
    except ValueError:pass
   rows.append(vals)
  return reader.fieldnames,rows
for name in ['Statistiques_Geomapia','Statistiques_nDSM']:
 translated={'Statistiques_Geomapia':'Geomapia_statistics','Statistiques_nDSM':'nDSM_statistics'}[name]
 a=numeric(fr/(name+'.csv'));b=numeric(en/(translated+'.csv'))
 assert a==b and len(a[1])
 print(name,len(a[1]),sum(map(len,a[1])),'numeric fields equal')
 pages=[]
 for p,code in [(fr,'fr'),(en,'en')]:
  h=html.fromstring((p/((name if code=='fr' else translated)+'.html')).read_text(encoding='utf8'))
  assert h.get('lang')==code
  txt=h.find('body').text_content()
  if code=='en':
   print('EN sample',txt[:140])
   assert not re.search('[éèêàùçÉô]|@[0-9]|\\b(les|une|des|classe|valeurs|pour|tous|moyenne|Sommets|maximums|sur|avec|hauteurs|valide|surface projetée)\\b',txt),txt[:40]
  pages.append((h.xpath('//div[@class="bar"]/@style'),h.xpath('//polyline/@points'),[s.replace(',','.') for s in h.xpath('//td/text()') if re.fullmatch(r'[\d.,°\s\-–]+',s)]))
 assert pages[0]==pages[1] and pages[0][0]
 print('equal bars, curves, numeric cells',list(map(len,pages[0])))
for g in fr.glob('*.geojson'):
 def points(path):
  return [(f['geometry'],{k:v for k,v in f['properties'].items() if k not in ['type_point','autres_types','etiquette']}) for f in json.loads(path.read_bytes())['features']]
 assert points(g)==points(en/g.name.replace('Points_remarquables','Notable_features'))
 print('equal points',g.name,len(points(g)))
for code in ('english','manual_en','spanish'):
 txt=(runs/code/'ui.json').read_text(encoding='utf8').replace('Français','')
 assert not re.search('[éèêàùçÉô]|@[0-9]',txt),code
print('UI scan OK')
for p in ['DTM_ombrage.tif','DSM_ombrage.tif']:
 assert (fr/p).read_bytes()==(en/p.replace('_ombrage','_hillshade')).read_bytes()
 print('PASS',p)
p=Path('..')
xml=et.parse(Path('plugins.xml')).find('pyqgis_plugin')
assert xml.get('version')==xml.findtext('version')=='1.2.0' and xml.findtext('download_url').endswith('/v1.2.0/geomapia_terrain.1.2.0.zip')
with zipfile.ZipFile(p/xml.findtext('file_name')) as z:
 assert not z.testzip()
 assert all(z.read(n)==(Path('..')/n).read_bytes() for n in z.namelist())
 print('OK XML, ZIP, sources',len(z.namelist()))

