from pathlib import Path
import sys,threading,http.server
w=Path(__file__).resolve().parent
exec(compile((w/'init.py').read_text('utf8').split('\ndef run():')[0],'verify.py','exec'))
from qgis.PyQt.QtGui import QFontDatabase
QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
from pyplugin_installer import installer_data as inst
sys.path.append(str(Path(os.environ['QGIS_PREFIX_PATH'])/'python/plugins'))
content=(w/'plugins.xml').read_bytes()
class Local(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  assert self.path.startswith('/plugins.xml')
  self.send_response(200);self.send_header('Content-Type','text/xml')
  self.send_header('Content-Length',str(len(content)));self.end_headers()
  self.wfile.write(content)
server=http.server.HTTPServer(('127.0.0.1',0),Local)
threading.Thread(target=server.serve_forever,daemon=True).start()
def clear(obj):
 unload(obj)
 for k in list(sys.modules):
  if k==pkg or k.startswith(pkg+'.'):del sys.modules[k]
try:
 key='Local'
 r=inst.repositories
 r.mRepositories={key:dict(url='http://127.0.0.1:%s/plugins.xml'%server.server_port,authcfg='',enabled=True,valid=True,state=0,Relay=inst.Relay(key),error='')}
 r.requestFetching(key,force_reload=True)
 end=time.time()+10
 while r.fetchingInProgress() and time.time()<end:app.processEvents();time.sleep(.01)
 assert r.mRepositories[key]['state']==inst.Repositories.STATE_LOADED,r.mRepositories[key]['error']
 inst.plugins.markNews=Mock()
 inst.QgsSettingsTree=Mock()
 inst.QgsSettingsTree.node.return_value.childSetting.return_value.value.return_value=False
 for version in ('1.1.0','1.2.0'):
  obj=install(old if version=='1.0.0' else new.with_name('geomapia_terrain.'+version+'.zip'),version)
  inst.plugins.localCache[pkg]=inst.plugins.getInstalledPlugin(pkg,str(dest),False)
  inst.plugins.rebuild()
  row=inst.plugins.all()[pkg]
  print('QGIS',row['version_installed'],row['version_available_stable'],row['status'])
  assert row['status']==('installed' if version=='1.2.0' else 'upgradeable') and row['version_available_stable']=='1.2.0'
  assert row['download_url_stable'].endswith('/v1.2.0/'+new.name)
  if version=='1.1.0':obj.updater.set_enabled(True)
  if version=='1.2.0':
   assert obj.updater.enabled()
   obj.updater.set_enabled(False)
   print('PASS preserved explicit GitHub preference')
  clear(obj)
 print('PASS END local XML')
finally:
 server.shutdown();server.server_close()
 project.clear();iface.canvas.stopRendering();iface.win.close();app.processEvents()


