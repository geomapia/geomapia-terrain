def run(env,ctx):
 globals().update(env);globals().update(ctx)
 from geomapia_terrain import bridge,updates,update_logic
 from qgis.PyQt.QtNetwork import QNetworkProxy,QNetworkRequest
 from qgis.PyQt.QtCore import QUrl
 def rejects(fn):
  try: fn()
  except (RuntimeError,ValueError):return
  raise AssertionError('Unexpected acceptance')
 u=obj.updater
 assert not u.enabled()
 u.check();assert not u.reply
 u.set_enabled(True)
 assert u.enabled()
 u.settings.setValue(updates.SET+'last_attempt',time.time())
 u.check();assert not u.reply
 u.set_enabled(False)
 assert update_logic.release_info(json.loads((w/'latest.json').read_bytes()),'1.2.1') is None
 fake_reply=Mock()
 fake_reply.bytesAvailable.return_value=2000001
 u.reply=fake_reply
 u.guard_size()
 fake_reply.abort.assert_called_once()
 u.reply=None
 print('PASS GitHub size limit')
 from qgis.PyQt.QtCore import QTranslator
 from geomapia_terrain import language as lang
 code=lang.language()
 lang._current=None
 with patch.object(QTranslator,'load',return_value=False):
  assert lang.activate()==code and lang.tr('yes')==('Oui' if fr else 'Yes')
  assert lang._translator is None
 lang._current=None
 assert lang.activate()==code and lang._translator is not None
 print('PASS translation fallback and reload')
 print('PASS opt-in, 24 h, no downgrade')
 endpoint=a.BASE+'sample.tif'
 manager=QgsNetworkAccessManager.instance()
 print('QGIS proxy API',type(manager.proxyFactory()).__name__)
 proxy=QNetworkProxy(QNetworkProxy.HttpProxy,'127.0.0.1',3145)
 manager.setFallbackProxyAndExcludes(proxy,[],[])
 assert a._proxy_options(endpoint)=={'GDAL_HTTP_PROXY':'127.0.0.1:3145'},a._proxy_options(endpoint)
 manager.setFallbackProxyAndExcludes(proxy,[a.BASE],[])
 assert not a._proxy_options(endpoint)
 proxy.setUser('test')
 manager.setFallbackProxyAndExcludes(proxy,[],[])
 rejects(lambda:a._proxy_options(endpoint))
 with gdal.config_options({'GDAL_HTTP_PROXY':'127.0.0.1:9998'},thread_local=True):
  assert not a._proxy_options(endpoint)
 print('PASS explicit GDAL proxy priority')
 manager.setFallbackProxyAndExcludes(QNetworkProxy(QNetworkProxy.NoProxy),[],[])
 assert not a._proxy_options(endpoint)
 print('PASS real QGIS proxy selection, exclusion, username refusal, direct')
 rejects(lambda:a.get_json('https://example.org',lambda:True))
 def response(status=200,size=2,body=b'{}',url=a.COLLECTION):
  r=Mock();r.errorString.return_value="";r.url.return_value=QUrl(url);r.attribute.return_value=status;r.error.return_value=0
  r.isFinished.return_value=True;r.bytesAvailable.return_value=size;r.read.return_value=body
  with patch.object(manager,'get',return_value=r):
   try:return a._read_catalog(a.COLLECTION,lambda:None)
   finally:
    assert r.deleteLater.called
    if size>8388608:assert not r.read.called
 assert response()=={}
 rejects(lambda:response(302));rejects(lambda:response(url='https://example.org'))
 rejects(lambda:response(size=8388609));rejects(lambda:response(body=b'['))
 assert response(body=b'{}')=={}
 for status,body in [(503,b'{}'),(200,b'['),(302,b'{}')]:
  try:response(status=status,body=body)
  except (RuntimeError,ValueError) as exc:
   assert ('catalogue' if status==503 else ('document' if status==200 else ('réponse' if fr else 'response'))) in str(exc).lower()
  else:raise AssertionError(status)
 print('PASS STAC source, redirects, JSON, size')
 for bad in ('"','\n','\r','\u2028'): rejects(lambda:bridge.quote('a'+bad+'b'))
 gm=Path('C:/Program Files/GlobalMapper22.0_64bit/global_mapper22.0.exe')
 assert gm.is_file()
 project_file=root/'Épreuve terrain.gmw';project_file.write_text('TEST')
 for value in ['',str(sys.executable),'mapper.exe',str(project_file)]:rejects(lambda:pl.checked_mapper(value))
 with patch.object(pl.sys,'platform','linux'):rejects(lambda:pl.checked_mapper(str(gm)))
 def reject_dialog(box):
  assert box.defaultButton()==box.button(QMessageBox.No)
  assert box.button(QMessageBox.Yes).text()==('Oui' if fr else 'Yes')
  assert box.button(QMessageBox.No).text()==('Non' if fr else 'No')
  assert ('Confirmer' if fr else 'Confirm') in box.windowTitle()
  assert str(gm.resolve()) in box.text() and str(project_file.resolve()) in box.text()
  return QMessageBox.No
 with patch.object(pl.QProcess,'startDetached',return_value=(True,123)) as start:
  with patch.object(QMessageBox,'exec_',reject_dialog):
   assert not pl.confirm_mapper(d,str(gm),project_file);start.assert_not_called()
  with patch.object(QMessageBox,'exec_',return_value=QMessageBox.Yes):
   assert pl.confirm_mapper(d,str(gm),project_file)
   start.assert_called_once_with(str(gm.resolve()),[str(project_file.resolve())])
 print('PASS Global Mapper target, invalid paths, non-Windows guard, decline & accept (launch mocked)')



