import sys,os,time,zipfile,hashlib,json,traceback,importlib,shutil,tempfile,csv,math
from pathlib import Path
w=Path(__file__).resolve().parent
mode=sys.argv[1]
root=w/'runs'/sys.argv[2];root.mkdir(parents=True,exist_ok=True)
os.environ.update(QT_QPA_PLATFORM='offscreen',QGIS_CUSTOM_CONFIG_PATH=str(root),APPDATA=str(root),LOCALAPPDATA=str(root),HOME=str(root))
from qgis.core import *
from qgis.gui import QgsMapCanvas,QgsMessageBar,QgsLayerTreeView
from qgis.PyQt.QtCore import QSettings,Qt,QPoint,QSize,QCoreApplication,QT_VERSION_STR
from qgis.PyQt.QtWidgets import QMainWindow,QMessageBox,QPushButton,QLabel
from qgis.PyQt.QtGui import QDesktopServices
from osgeo import gdal,ogr,osr
import numpy as np
from unittest.mock import patch,Mock
QgsApplication.setPrefixPath(os.environ['QGIS_PREFIX_PATH'],True)
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,str(root))
app=QgsApplication([],True,str(root));app.initQgis()
app.setOrganizationName('TerrainQA');app.setApplicationName('TerrainQA')
print('RUN',root.name,Qgis.QGIS_VERSION,gdal.VersionInfo('RELEASE_NAME'),np.__version__,QT_VERSION_STR,sys.version.split()[0])
print('PROFILE',app.qgisSettingsDirPath(),QSettings().fileName())
assert Path(app.qgisSettingsDirPath()).resolve().is_relative_to(root.resolve()) and str(root).lower() in str(Path(QSettings().fileName())).lower()
from pyplugin_installer.unzip import unzip
plugins=Path(app.qgisSettingsDirPath())/'python/plugins'; plugins.mkdir(exist_ok=True,parents=True);sys.path.insert(0,str(plugins))
pkg='geomapia_terrain';dest=plugins/pkg
new=w.parent/'geomapia_terrain.1.2.1.zip'
old=new.with_name('geomapia_terrain.1.1.0.zip')
project=QgsProject.instance()
class Interface:
 def __init__(self):
  self.win=QMainWindow();self.canvas=QgsMapCanvas(self.win);self.bar=QgsMessageBar(self.win);self.tree=QgsLayerTreeView(self.win)
  self.tree.setModel(QgsLayerTreeModel(project.layerTreeRoot(),self.tree))
  self.canvas.setDestinationCrs(QgsCoordinateReferenceSystem('EPSG:4326'))
  self.menu=[];self.icons=[]
 def mainWindow(self):return self.win
 def mapCanvas(self):return self.canvas
 def messageBar(self):return self.bar
 def layerTreeView(self):return self.tree
 def addPluginToRasterMenu(self,n,a):self.menu.append(a)
 def addToolBarIcon(self,a):self.icons.append(a)
 def removePluginRasterMenu(self,n,a):self.menu.remove(a)
 def removeToolBarIcon(self,a):self.icons.remove(a)
 def setActiveLayer(self,l):self.active=l
 def activeLayer(self):return None
iface=Interface()
def install(path,version):
 with zipfile.ZipFile(path) as z:
  assert z.testzip() is None and all(n.startswith(pkg+'/') and '..' not in n and '\\' not in n for n in z.namelist())
  unzip(str(path),str(plugins))
  assert {p.relative_to(plugins).as_posix() for p in dest.rglob('*') if p.is_file()}==set(z.namelist())
  assert all((plugins/n).read_bytes()==z.read(n) for n in z.namelist())
 importlib.invalidate_caches()
 m=importlib.import_module(pkg)
 assert Path(m.__file__).parent==dest
 for f in dest.glob('*.py'):importlib.import_module(pkg+'.'+f.stem)
 obj=m.classFactory(iface);obj.initGui();obj.run()
 assert len(iface.menu)==len(iface.icons)==1
 assert version in obj.dialog.windowTitle() and obj.dialog.tabs.count()==4
 print('PASS install/import/load',version,hashlib.sha256(path.read_bytes()).hexdigest())
 return obj
def unload(obj):
 obj.unload();app.processEvents()
 assert not iface.menu and not iface.icons
 print('PASS unload')
