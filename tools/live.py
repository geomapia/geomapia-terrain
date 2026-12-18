def run(env,ctx):
 globals().update(env);globals().update(ctx)
 cases=[('Bargou',9.57,36.10,.019,32632,1),('multi',9.,36.1,.003,32632,2),('inter',6.,36.1,.003,None,2),('Sud',29.134,-28.923,.004,32735,1),('Cap',9.837,37.338,.014,32632,1),('mer',9.85,37.65,.003,32632,1)]
 import faulthandler

 real=a._read_catalog
 def logged(url,tick):
  print('STAC',url.rsplit('/',1)[-1])
  return real(url,tick)
 a._read_catalog=logged
 issues=[]
 obj.updater.info=lambda msg: print('GITHUB',msg)
 obj.updater.offer=lambda result:print('GITHUB stable',result['version'])
 if mode!='exports':obj.updater.check(True)
 end=time.time()+20
 while obj.updater.reply and time.time()<end:app.processEvents();time.sleep(.02)
 if mode=='exports':cases=cases[:1]
 for key,x,y,h,epsg,nt in cases:
  print('BEGIN',key);out=root/key;out.mkdir()
  try:
   roles=['DTM','DSM','nDSM'];poly=None
   if key=='Bargou':
    d.mode.setCurrentIndex(3);d.coords.setText(f'{x-h},{x+h},{y-h},{y+h}');d.folder.setText(str(out))
    for r in roles:d.products[r].setChecked(True)
    d.load_qgis.setChecked(True);d.show_points.setChecked(True);d.vectorize.setChecked(True);d.export.setChecked(True);d.launch.setChecked(False)
    with patch.object(pl,'ask',return_value=QMessageBox.Yes),patch.object(QMessageBox,'information',return_value=QMessageBox.Ok),patch.object(QDesktopServices,'openUrl',return_value=True):
     d.run_job()
    out=d.job_folder
    print('UI',d.status.text())
    paths={r:out/(r+'.tif') for r in roles}
   else:
    rect=QgsRectangle(x-h,y-h,x+h,y+h)
    if key=='Sud':
     vect=root/'aoi.geojson'
     vect.write_text(json.dumps({'type':'FeatureCollection','features':[{'type':'Feature','properties':{},'geometry':{'type':'Polygon','coordinates':[[[x-h,y-h],[x+h,y-h],[x,y+h],[x-h,y-h]]]}}]}))
     d.mode.setCurrentIndex(2);d.vector_path.setText(str(vect));d.file_exact.setChecked(True)
     rect,_,poly,_=d.zone()
     assert poly is not None
    with gdal.ExceptionMgr():
     paths,warns=a.acquire(rect,poly,roles,out,lambda *_:True)
    assert key!='mer'
    assert not rr.write_reports(paths,out)[2]
   report=json.loads((out/('rapport_acquisition.json' if fr else 'acquisition_report.json')).read_text('utf8'));n=report['pixels_zone']
   print('DATA',key,report['epsg'],list(report['tuiles']),n,{r:m['pixels_valides'] for r,m in report['produits'].items()})
   assert len(report['tuiles'])==nt and (not epsg or epsg==report['epsg'])
   arrays={}
   for r,f in paths.items():
    ds=gdal.Open(str(f));z=ds.ReadAsArray();arrays[r]=z
    assert ds.GetMetadataItem('ATTRIBUTION')=='This dataset is produced by Google.'
    valid=z!=-9999;num=int(valid.sum());assert num==report['produits'][r]['pixels_valides']
    if key in ['multi','inter']:assert num==n
    if key=='Sud':
     ref=gdal.Open(str(w/'ref'/({'DTM':'MNT','DSM':'MNS','nDSM':'nDSM'}[r]+'.tif')))
     ox,px,_,oy,_,py=ds.GetGeoTransform();rx,_,_,ry,_,_=ref.GetGeoTransform()
     j=round((ox-rx)/px);i=round((oy-ry)/py)
     comp=ref.ReadAsArray(j,i,z.shape[1],z.shape[0])
     inside=a.mask([a.project_geom(ogr.CreateGeometryFromWkb(bytes(next(poly.getFeatures()).geometry().asWkb())),a.srs(4326),a.srs(32735))],ds.GetGeoTransform(),z.shape,a.srs(32735))
     assert np.array_equal(valid,(comp!=ref.GetRasterBand(1).GetNoDataValue()) & inside) and np.array_equal(z[valid],comp[valid])
     print('PASS Sud reference',r,num)
    if key=='Cap':assert 0<num<n
    if key=='Sud':assert .43<n/z.size<.55
    if key=='Bargou':
     ref=gdal.Open(str(w/'ref'/({'DTM':'MNT','DSM':'MNS','nDSM':'nDSM'}[r]+'_GEM15_v11.tif')))
     ox,px,_,oy,_,py=ds.GetGeoTransform();rx,_,_,ry,_,_=ref.GetGeoTransform()
     i=round((ry-oy)/py);j=round((rx-ox)/px);u=z[i:i+200,j:j+200]
     b=ref.ReadAsArray();ok=ref.GetRasterBand(1).GetMaskBand().ReadAsArray()!=0
     assert np.array_equal(ok,u!=-9999) and np.array_equal(u[ok],b[ok])
     print('PASS reference',r,int(ok.sum()),'RMSE',np.sqrt(np.mean((u[ok]-b[ok])**2)))
   mask=arrays['nDSM']!=-9999;assert np.array_equal(arrays['nDSM'][mask],arrays['DSM'][mask]-arrays['DTM'][mask])
   if key=='Bargou':
    print('EXPORTS',sorted(p.name for p in out.iterdir()),len(project.mapLayers()))
    assert (out/'nDSM_classes.gpkg').exists() and len(list(out.glob('*.qml')))==4 and len(list(out.glob('*.gms')))==3 and ('Avertissements' if fr else 'Warnings') in (out/('LISEZ_MOI.txt' if fr else 'README.txt')).read_text('utf8')
    assert len(project.mapLayers())==9
    from check_exports import verify
    verify(out,fr,project,True)
   print('PASS',key)
  except Exception as ex:
   if key=='mer' and ('aucune donnée valide' if fr else 'no valid data') in str(ex) and not list(out.iterdir()):
    print('PASS mer vide, propre');continue
   issues.append(key);traceback.print_exc()
 assert not issues,issues



