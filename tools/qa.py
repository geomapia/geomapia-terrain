from pathlib import Path
exec(compile(Path(__file__).with_name('init.py').read_text(encoding='utf8'),'init.py','exec'))
from qgis.PyQt.QtCore import QLocale,QEvent
from qgis.PyQt.QtGui import QFontDatabase
from qgis.PyQt.QtWidgets import QCheckBox,QLineEdit,QComboBox,QGroupBox,QScrollArea
QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
QgsApplication.setLocale(QLocale(sys.argv[3]))
print('LOCALE',QgsApplication.locale(),QLocale().name())
QSettings().setValue('locale/overrideFlag',True)
QSettings().setValue('locale/userLocale',sys.argv[3])
def clear(obj):
 unload(obj)
 for key in list(sys.modules):
  if key==pkg or key.startswith(pkg+'.'):del sys.modules[key]
def main():
 if mode=='migration':
  sys.path.append(str(Path(os.environ['QGIS_PREFIX_PATH'])/'python/plugins'))
  version=sys.argv[5] if len(sys.argv)>5 else '1.1.0'
  path=new.with_name('first-1.2.0.zip' if version=='1.2.0' else 'geomapia_terrain.'+version+'.zip')
  prev=install(path,version)
  from geomapia_terrain.update_logic import release_info,RELEASES
  proposal={'tag_name':'v1.2.0','draft':False,'prerelease':False,'assets':[dict(name=new.name,state='uploaded',browser_download_url=RELEASES+'/download/v1.2.0/'+new.name)]}
  info=release_info(proposal,version)
  if version=='1.2.0':
   assert info is None
   prev.dialog.language_combo.setCurrentIndex(prev.dialog.language_combo.findData('en'));app.processEvents()
   prev.updater.set_enabled(False)
  else:assert info['version']=='1.2.0'
  print('PASS release selection',version)
  prev.dialog.settings.setValue('GeomapiaTerrain/palette_mode','absolute');prev.dialog.settings.sync()
  clear(prev)
 obj=install(new,'1.2.0'); d=obj.dialog
 from geomapia_terrain import language as lang, acquisition as a, plugin as pl, raster_report as rr
 from xml.etree import ElementTree as et
 for code in ('en','fr'):
  from qgis.PyQt.QtCore import QTranslator
  q=QTranslator()
  fallback=json.loads((dest/'i18n'/('terrain_'+code+'.json')).read_bytes())
  assert q.load(str(dest/'i18n'/('terrain_'+code+'.qm')))
  for row in et.parse(dest/'i18n'/('terrain_'+code+'.ts')).findall('context/message'):
   assert q.translate(lang.CONTEXT,row.findtext('source'))==row.findtext('translation')==fallback[row.findtext('source')],row.findtext('source')
 print('PASS TS/QM/JSON')
 assert not list(plugins.glob('*gem15*'))
 assert all(d.tabs.tabToolTip(i) for i in range(4))
 assert sum(b.text()==lang.tr('gt367') for b in d.findChildren(QPushButton))==4
 assert any(l.openExternalLinks() and 'brahimjaziri.jimdofree.com' in l.text() and 'geomapia.tn' in l.text() for l in d.findChildren(QLabel))
 print('PASS tabs/links/help')
 if mode=='resume':
  assert lang.preference()==sys.argv[4] and lang.language()==sys.argv[4]
  print('PASS persistent language',lang.language());unload(obj);return
 if mode=='migration' and version=='1.2.0':
  assert lang.preference()==lang.language()=='en' and not obj.updater.enabled()
  assert d.palette_mode.currentData()=='absolute'
  d.language_combo.setCurrentIndex(d.language_combo.findData('auto'));app.processEvents()
  d=obj.dialog
  print('PASS same version replacement, language, opt-out, palette, return to automatic')
 assert lang.preference()=='auto'
 assert lang.language()==('fr' if sys.argv[3].startswith('fr') else 'en'),lang.language()
 if mode=='migration':assert d.palette_mode.currentData()=='absolute'
 if sys.argv[4]!='auto':
  d.tabs.setCurrentIndex(3)
  d.coords.setText('8,9,36,37');d.local['DTM'].setEditText('abc.tif')
  d.show_points.setChecked(True);d.mode.setCurrentIndex(4)
  d.language_combo.setCurrentIndex(d.language_combo.findData(sys.argv[4]))
  app.processEvents()
  d=obj.dialog
  assert d.coords.text()=='8,9,36,37' and d.local['DTM'].currentText()=='abc.tif'
  assert d.show_points.isChecked() and d.mode.currentIndex()==4 and d.tabs.currentIndex()==3
  assert lang.language()==sys.argv[4]
  print('PASS switch/state')
 fr=lang.language()=='fr'
 print('UI',lang.language(),[d.tabs.tabText(i) for i in range(4)],d.size())
 assert ('Zone' if fr else 'Study area') in d.tabs.tabText(0)
 texts=[];clips=set()
 for i in range(4):
  d.tabs.setCurrentIndex(i)
  texts.extend([d.tabs.tabText(i),d.tabs.tabToolTip(i)])
  for j in range(6 if i==0 else 1):
   if i==0:d.mode.setCurrentIndex(j)
   app.processEvents()
   if j==0:d.grab().save(str(root/f'tab{i}.png'))
   for widget in d.findChildren((QLabel,QPushButton,QCheckBox,QComboBox,QGroupBox,QLineEdit)):
    if not widget.isVisible():continue
    texts.extend([widget.toolTip(),widget.accessibleName()])
    if isinstance(widget,QComboBox): texts.extend([widget.itemText(k) for k in range(widget.count())])
    elif isinstance(widget,QGroupBox):texts.append(widget.title())
    elif isinstance(widget,QLineEdit):texts.append(widget.placeholderText())
    else:
     texts.append(widget.text())
     if isinstance(widget,(QCheckBox,QPushButton)) and widget.width()<widget.sizeHint().width()-2:clips.add(widget.text())
 print('CLIPS',clips)
 (root/'ui.json').write_text(json.dumps(sorted(set(texts)),ensure_ascii=False),encoding='utf8')
 assert not clips
 from qgis.PyQt.QtCore import QTimer
 from qgis.PyQt.QtWidgets import QApplication
 from geomapia_terrain import updates
 result=dict(version='1.3.0',notes='Example',page='',download='')
 dialogs=[]
 def dismiss():
  box=QApplication.activeModalWidget()
  if isinstance(box,QMessageBox):
   dialogs.append([box.windowTitle(),box.text(),*[b.text() for b in box.buttons()]])
   box.reject()
 timer=QTimer();timer.timeout.connect(dismiss);timer.start(50)
 obj.updater.offer(result)
 assert pl.ask(d,'Test','?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes
 timer.stop()
 print('DIALOGS',dialogs)
 assert ('Oui' if fr else 'Yes') in dialogs[-1] and ('Télécharger le ZIP' if fr else 'Download ZIP') in dialogs[0]
 print('PASS translated update & confirmation')
 if mode in ('guards','live','exports'):
  import importlib
  importlib.import_module("live" if mode=="exports" else mode).run(globals(),locals())
 if mode in ('clean','migration'):
  import offline
  offline.run(globals(),locals())
 unload(obj)
try:
 main();print('PASS END',sys.argv[2])
except BaseException:
 traceback.print_exc();sys.exit(1)
finally:
 project.clear();iface.canvas.stopRendering();iface.win.close();app.processEvents()


