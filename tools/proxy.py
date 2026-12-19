from pathlib import Path
import sys,threading,http.server
w=Path(__file__).resolve().parent
exec(compile((w/'init.py').read_text('utf8').split('\ndef run():')[0],'init.py','exec'))
from qgis.PyQt.QtNetwork import QNetworkProxy
seen=[]
class Reject(http.server.BaseHTTPRequestHandler):
 def do_CONNECT(self):
  seen.append(self.path)
  self.send_error(403)
 def log_message(self,*args):pass
server=http.server.HTTPServer(('127.0.0.1',0),Reject)
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
 obj=install(new,'1.2.1')
 from geomapia_terrain import acquisition as a
 m=QgsNetworkAccessManager.instance()
 m.setFallbackProxyAndExcludes(QNetworkProxy(QNetworkProxy.HttpProxy,'127.0.0.1',server.server_port),[],[])

 try:a._read_catalog(a.COLLECTION+'?test='+str(time.time()),lambda:None)
 except RuntimeError as err: print(str(err)[:130])
 assert 'storage.googleapis.com:443' in seen,seen
 print('PASS QGIS STAC proxy CONNECT refused')
 answers=[]
 u=obj.updater;u.info=answers.append
 u.check(True)
 end=time.monotonic()+18
 while not answers and time.monotonic()<end:app.processEvents();time.sleep(.01)
 assert 'api.github.com:443' in seen and answers and not u.reply,(seen,answers)
 print('PASS QGIS GitHub proxy CONNECT refused',answers)
 seen.clear()
 # Real GDAL requests are intercepted locally, with no proxy forwarding.
 url=a.BASE+'test.tif'
 opts=a._proxy_options(url)
 assert opts['GDAL_HTTP_PROXY'].endswith(str(server.server_port))
 with gdal.config_options(opts,thread_local=True),gdal.ExceptionMgr():
  try:gdal.Open('/vsicurl/'+url)
  except RuntimeError:pass
 assert 'storage.googleapis.com:443' in seen,seen
 print('PASS GDAL COG proxy CONNECT refused')
 unload(obj)
 print('PASS END proxy')
finally:
 server.shutdown();server.server_close()
 project.clear();iface.canvas.stopRendering();iface.win.close();app.processEvents()



