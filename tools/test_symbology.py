from pathlib import Path
import sys,os
from pathlib import Path
root=Path('symtest').resolve();root.mkdir(exist_ok=True)
os.environ.update(QT_QPA_PLATFORM='offscreen',QGIS_CUSTOM_CONFIG_PATH=str(root),APPDATA=str(root),LOCALAPPDATA=str(root),HOME=str(root))
from qgis.core import *
from qgis.gui import *
from qgis.PyQt.QtCore import *
from qgis.PyQt.QtWidgets import *
from qgis.PyQt.QtGui import QColor,QFontDatabase
QgsApplication.setPrefixPath(os.environ['QGIS_PREFIX_PATH'],True)
app=QgsApplication([],True,str(root));app.initQgis()
QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
from geomapia_terrain.plugin import set_height_style
from geomapia_terrain.relief import build_relief
from geomapia_terrain.height_classes import *
from osgeo import gdal,osr
folder=root/'fixtures';folder.mkdir(exist_ok=True)
for role in ['nDSM','DTM','DSM']:
 ds=gdal.GetDriverByName('GTiff').Create(str(folder/(role+'.tif')),40,40,1,gdal.GDT_Float32)
 crs=osr.SpatialReference();crs.ImportFromEPSG(32632)
 ds.SetSpatialRef(crs);ds.SetGeoTransform((500000.,15,0,4000000.,0,-15))
 band=ds.GetRasterBand(1)
 band.WriteArray(np.linspace(0,8.128569 if role=='nDSM' else 850,1600,dtype=np.float32).reshape(40,40))
 band=None;ds=None

import math
from osgeo import gdal,osr
folder=root/'fixtures';folder.mkdir(exist_ok=True)
for role in ['nDSM','DTM','DSM']:
 ds=gdal.GetDriverByName('GTiff').Create(str(folder/(role+'.tif')),40,40,1,gdal.GDT_Float32)
 crs=osr.SpatialReference();crs.ImportFromEPSG(32632)
 ds.SetSpatialRef(crs);ds.SetGeoTransform((500000.,15,0,4000000.,0,-15))
 band=ds.GetRasterBand(1)
 band.WriteArray(np.linspace(0,8.128569 if role=='nDSM' else 850,1600,dtype=np.float32).reshape(40,40))
 band=None;ds=None
def items(r):
 f=r.shader().rasterShaderFunction()
 return [(i.value,i.color.name(),i.label) for i in f.colorRampItemList()]
def test(role,style='standard',mode='absolute'):
 p=str(folder/(role+'.tif'));l=QgsRasterLayer(p,role)
 if role=='nDSM':set_height_style(l)
 else:l,shade,_=build_relief(l,root,role,style,mode)
 expected=items(l.renderer())
 print(role,style,mode,len(expected))
 qml=root/(role+'_'+style+'_'+mode+'.qml')
 for step in ('initial','apply','reload','reapply'):
  if step=='reload':
   l=QgsRasterLayer(p,role)
   msg,ok=l.loadNamedStyle(str(qml));assert ok,msg
  if step in ('apply','reapply'):
   w=QgsSingleBandPseudoColorRendererWidget(l,l.extent());w.show();app.processEvents()
   tree=w.findChildren(QTreeWidget)[0]
   print('tree',tree.topLevelItemCount(),tree.topLevelItem(0).text(0))
   r=w.renderer();l.setRenderer(r);w.close()
  r=l.renderer();actual=items(r);f=r.shader().rasterShaderFunction();src=f.sourceColorRamp()
  assert src and len(expected)==len(actual)
  assert all(a[1:]==b[1:] and math.isclose(a[0],b[0],rel_tol=1e-13) for a,b in zip(expected,actual)),(expected,actual)
  if step in ('apply','reapply'):
   assert tree.topLevelItemCount()==len(actual)
   assert [tree.topLevelItem(i).text(2) for i in range(len(actual))]==[x[2] for x in actual]
  if role!='nDSM':
   assert not src.isDiscrete()
   assert [src.color(src.value(i)).name() for i in range(src.count())]==[x[1] for x in actual]
  else:
   assert actual==expected and src.isDiscrete()
   assert [x[1] for x in actual]==list(COLORS)
   assert [x[2] for x in actual]==list(LABELS)
   assert [(label,c.name()) for label,c in r.legendSymbologyItems()]==list(zip(LABELS,COLORS))
   for x in [-100.,-1.,100.,31.]+[float(np.nextafter(np.float32(t),np.float32(d))) for t in THRESHOLDS for d in [-np.inf,t,np.inf]]:
    color=COLORS[int(classify(np.array([x],np.float32))[0])-1]
    assert QColor(*f.shade(x)[1:4]).name()==color,(step,x,f.shade(x),color)
    if x in THRESHOLDS or x==-1.:
     assert src.color((x+1.)/32.).name()==color,(x,src.color((x+1.)/32.).name(),color)
  print('PASS',role,mode,style,step,len(actual))
  if role=='nDSM':
   assert r.classificationMin()==-1 and r.classificationMax()==31
  if step=='apply':
   msg,ok=l.saveNamedStyle(str(qml));assert ok,msg
for role in ['nDSM','DTM','DSM']:
 for mode in (['absolute'] if role=='nDSM' else ['absolute','adaptive'] ):
  for style in (['standard'] if role=='nDSM' else ['standard','contrast']):test(role,style,mode)
if len(sys.argv)>2:
 qml=Path(sys.argv[2])
 layer=QgsVectorLayer(str(qml.with_suffix('.gpkg')),'classes','ogr')
 assert layer.isValid()
 msg,ok=layer.loadNamedStyle(str(qml));assert ok,msg
 assert [(c.label(),c.symbol().color().name()) for c in layer.renderer().categories()]==list(zip(LABELS,COLORS))
 print('PASS vector QML, labels, colors')
print('PASS END')


