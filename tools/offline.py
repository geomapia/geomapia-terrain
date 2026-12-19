def run(env,ctx):
 globals().update(env);globals().update(ctx)
 import xml.etree.ElementTree as et
 from geomapia_terrain import bridge,update_logic
 from geomapia_terrain.height_classes import classify
 from geomapia_terrain.point_layers import export_points
 def fails(fn,txt):
  try:fn()
  except Exception as e:
   assert txt in str(e),str(e);return
  raise AssertionError(txt)
 def raster(path,arr,unit='m',epsg=32632):
  z=gdal.GetDriverByName('GTiff').Create(str(path),arr.shape[1],arr.shape[0],1,gdal.GDT_Float32)
  z.SetSpatialRef(a.srs(epsg));z.SetGeoTransform((500000.,15,0,4000000.,0,-15))
  b=z.GetRasterBand(1);b.SetNoDataValue(-9999);b.SetUnitType(unit);b.WriteArray(arr);b=None;z=None
 d.mode.setCurrentIndex(4)
 z=np.full((18,20),100,dtype=np.float32);z[0,0]=-9999;z[4,5]=109;z[6,9]=75;z[8,8:10]=108;z[1,1]=106;z[0,10]=110
 heights=np.resize(np.array([-2,0,1,3,5,10,20,30,31],dtype=np.float32),z.shape);heights[0,0]=-9999
 values={'DTM':z,'DSM':np.where(z==-9999,-9999,z+heights),'nDSM':heights}
 paths={r:root/(r+'.tif') for r in values}
 for r,path in paths.items():raster(path,values[r]);d.local[r].setEditText(str(path))
 d.folder.setText(str(root));d.show_points.setChecked(True);d.vectorize.setChecked(mode=='clean');d.raster_stats.setChecked(True)
 d.export.setChecked(True);d.launch.setChecked(False);d.load_qgis.setChecked(True)
 if mode=='migration':d.style.setCurrentIndex(1)
 before=gdal.GetUseExceptions()
 with patch.object(pl,'ask',return_value=QMessageBox.Yes),patch.object(QMessageBox,'information',return_value=QMessageBox.Ok),patch.object(QDesktopServices,'openUrl',return_value=True):
  d.run_job()
 assert before==gdal.GetUseExceptions()
 out=d.job_folder;print(d.status.text())
 notes=(out/('LISEZ_MOI.txt' if fr else 'README.txt')).read_text('utf8')
 assert 'Avertissements' not in notes and 'Google' not in notes,notes[-650:]
 assert (out/'nDSM_classes.gpkg').exists()==(mode=='clean')
 with (out/('Statistiques_Geomapia.csv' if fr else 'Geomapia_statistics.csv')).open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f,delimiter=';'))
 html=(out/('Statistiques_Geomapia.html' if fr else 'Geomapia_statistics.html')).read_text('utf8')
 assert all(s in html for s in (['1.2.1','Courbe hypsométrique','<details>','Histogramme','3 × 3','candidats'] if fr else ['1.2.1','Hypsometric curve','<details>','Histogram','3 × 3','candidates']))
 for r,val in values.items():
  rr0=[t for t in rows if t['produit']==r]
  s=next(t for t in rr0 if t['type']=='synthese');v=val[val!=-9999].astype(float)
  for col,x in [('min_m',v.min()),('max_m',v.max()),('moyenne_m',v.mean()),('mediane_m',np.median(v)),('ecart_type_m',v.std()),('p95_m',np.percentile(v,95)),('surface_ha',359*225/1e4),('nodata_zone',1)]:
   assert math.isclose(float(s[col]),x),(col,s[col],x)
  for typ in ['classe','histogramme']:
   ss=[t for t in rr0 if t['type']==typ]
   assert sum(int(t['nb_pixels']) for t in ss)==359 and math.isclose(sum(float(t['surface_ha']) for t in ss),8.0775)
  pts=json.loads((out/(f'Points_remarquables_{r}.geojson' if fr else f'Notable_features_{r}.geojson')).read_text('utf8'))['features']
  if r=='DTM':
   assert float(s['denivellation_m'])==35
   assert {(t['categorie_point'],int(t['ligne']),int(t['colonne'])) for t in rr0 if t['type']=='point'}=={('maximum',0,10),('minimum',6,9),('sommet_local',4,5),('point_bas_local',6,9)}
   assert len(pts)==3
  for pt in pts:
   p=pt['properties'];c=QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'),QgsCoordinateReferenceSystem('EPSG:32632'),project).transform(*pt['geometry']['coordinates'])
   assert abs(c.x()-500000-(p['colonne']+.5)*15)<1e-4 and abs(c.y()-4000000+(p['ligne']+.5)*15)<1e-4
  data=(out/(f'Ouvrir_{r}.gms' if fr else f'Open_{r}.gms')).read_bytes()
  assert b'\n' not in data.replace(b'\r\n',b'') and data==(out/(f'Ouvrir_{r}.gmw' if fr else f'Open_{r}.gmw')).read_bytes() and data.count(b'IMPORT FILENAME=')==3
  if r!='nDSM':
   shade=gdal.Open(str(out/(r+('_ombrage.tif' if fr else '_hillshade.tif'))));assert np.array_equal(shade.ReadAsArray()==0,val==-9999)
 from check_exports import verify
 verify(out,fr,project,False)
 print('PASS statistics, extrema, labels, WGS84, masks, GMS/GMW, HTML, csv, local mode',d.palette_mode.currentData())
 layers=list(project.mapLayers().values())
 assert all(l.isValid() for l in layers)
 pts=[l for l in layers if l.name().startswith(('Points remarquables','Notable '))]
 assert len(pts)==3 and all(l.labelsEnabled() and l.labeling().settings().fieldName=='etiquette' for l in pts)
 for qml in out.glob('*.qml'):et.parse(qml)
 if mode=='clean':
  vec=next(l for l in layers if 'polyg' in l.name())
  feats=list(vec.getFeatures());assert sum(f['nb_pixels'] for f in feats)==359 and sum(f['surf_m2'] for f in feats)==80775
  from geomapia_terrain import height_report
  height_report.write_reports(feats,out)
  assert all((out/(('Statistiques_nDSM' if fr else 'nDSM_statistics')+ext)).exists() for ext in ('.csv','.html'))
  for k in range(1,9):
   assert sum(f['nb_pixels'] for f in feats if f['classe_id']==k)==(classify(heights,None,-9999)==k).sum()
  print('PASS GPKG, 8 classes, areas 80775 m²',len(feats))
 ms=QgsMapSettings();ms.setLayers([pts[0],iface.active]);ms.setDestinationCrs(iface.active.crs());ms.setExtent(iface.active.extent());ms.setOutputSize(QSize(640,560));ms.setOutputDpi(96)
 job=QgsMapRendererSequentialJob(ms);job.start();job.waitForFinished();img=job.renderedImage()
 assert not img.isNull() and not job.errors() and img.save(str(root/'render.png'))
 (root/'layers.json').write_text(json.dumps([(l.name(),l.mapTipTemplate(),[c.label() for c in l.renderer().categories()] if hasattr(l.renderer(),'categories') else []) for l in layers]),encoding='utf8')
 print('PASS render',root.name)
 temp=root/'other';temp.mkdir()
 b=np.zeros((515,515),np.float32);b[511,511]=7;b[513,513]=-5;b[0,0]=np.nan;b[0,1]=np.inf
 raster(temp/'block.tif',b);ds=gdal.Open(str(temp/'block.tif'));su=rr.describe(ds,'DTM')[0]
 assert su['nb_pixels']==b.size-2 and su['_point_counts']['sommet_local']==su['_point_counts']['point_bas_local']==1
 empty=np.full((4,5),-9999,dtype=np.float32);raster(temp/'empty.tif',empty)
 es=rr.describe(gdal.Open(str(temp/'empty.tif')),'DTM');assert es[0]['nb_pixels']==0 and ('Aucune valeur' if fr else 'No usable') in rr.html_report([es],True)
 raster(temp/'flat.tif',np.ones((3,5)));fs=rr.describe(gdal.Open(str(temp/'flat.tif')),'DTM');assert fs[0]['_point_counts']['sommet_local']==0 and rr.html_report([fs],True)
 ar,_=rr.pixel_area_rows(a.srs(4326),(9,.001,0,36,0,-.001),0,1)
 dist=QgsDistanceArea();dist.setSourceCrs(QgsCoordinateReferenceSystem('EPSG:4326'),project.transformContext());dist.setEllipsoid('WGS84')
 expected=dist.measureArea(QgsGeometry.fromRect(QgsRectangle(9,35.999,9.001,36)))
 assert abs(ar[0]-expected)<.001
 print('PASS blocks, NaN, Inf, NoData, flat, geodesic',ar[0],expected)
 raster(temp/'feet.tif',z,'ft')
 fails(lambda:bridge.examine(temp/'feet.tif'),('non métrique' if fr else 'Non-metric'))
 fails(lambda:bridge.check_grids({'DTM':paths['DTM'],'DSM':temp/'flat.tif'}),('grilles' if fr else 'Grids'))
 d.folder.clear();fails(d.run_job,('dossier' if fr else 'folder'));assert before==gdal.GetUseExceptions()
 print('PASS units, mismatched grids, empty path, GDAL restore')
 bad=root/'bad';bad.mkdir();rect=QgsRectangle(9.56,36.1,9.57,36.11)
 def test_acq(progress):return a.acquire(rect,None,['DTM'],bad,progress)
 with patch.object(a,'_read_catalog',side_effect=a.TemporaryNetworkError('HTTP 503')) as net,patch.object(a.time,'sleep'):
  fails(lambda:test_acq(lambda *_:True),'HTTP 503');assert net.call_count==3 and not list(bad.iterdir())
 fails(lambda:test_acq(lambda *_:False),('annulée' if fr else 'cancelled'));assert not list(bad.iterdir())
 fake={'id':'gem-15_w9s36','bbox':[9,36,10,37],'assets':{'dtm':{'proj:epsg':32632,'proj:transform':[15,0,500000,0,-15,4000000],'href':a.BASE+'sample.tif'}}}
 with patch.object(a,'_read_cog',side_effect=[RuntimeError('IReadBlock failed'),42]) as retry:
  assert a.fetch(fake,'dtm',None,None,None,lambda:None)==42 and retry.call_count==2
 key='GDAL_HTTP_PROXY'
 previous=gdal.GetThreadLocalConfigOption(key)
 def fetch(i,r,t,s,*_):
  assert gdal.GetThreadLocalConfigOption(key)=='localhost:3198'
  return np.ones(s,dtype=np.float32)
 with patch.object(a,'discover',return_value=[fake]),patch.object(a,'fetch',side_effect=fetch),patch.object(a,'_proxy_options',return_value={key:'localhost:3198'}):
  fails(lambda:test_acq(lambda n,m:n<98),('annulée' if fr else 'cancelled'));assert not list(bad.iterdir())
  assert gdal.GetThreadLocalConfigOption(key)==previous
  test_acq(lambda *_:True);assert (bad/'DTM.tif').is_file()
  assert gdal.GetThreadLocalConfigOption(key)==previous
  print('PASS GDAL proxy restoration on success and cancellation')
 assert (bad/('rapport_acquisition.json' if fr else 'acquisition_report.json')).is_file()
 from geomapia_terrain import language as lang
 lang.choose('en' if fr else 'fr')
 try:
  csv_out,html_out,errors=rr.write_reports({'DTM':bad/'DTM.tif'},bad,False)
  assert not errors and html_out.name==('Geomapia_statistics.html' if fr else 'Statistiques_Geomapia.html')
 finally:lang.choose('auto')
 print('PASS acquisition report after language change')
 print('PASS 503 x3, cancellation before/after write, cleanup, synthetic recovery')
 d.mode.setCurrentIndex(5);iface.canvas.setExtent(rect)
 with patch.object(QMessageBox,'information'),patch.object(QMessageBox,'warning'):
  for shape in [0,1]:
   d.draw_shape.setCurrentIndex(shape);d.start_draw()
   for x,y in ([(20,20),(120,20),(120,120)] if not shape else [(20,20),(120,120)]):
    event=Mock();event.button.return_value=Qt.LeftButton;event.pos.return_value=QPoint(x,y);d.draw_tool.canvasReleaseEvent(event)
   if not shape:d.draw_tool.finish()
   assert d.draw_tool is None and d.draw_geometry.area()>0 and d.zone()[2].featureCount()==1
  prev=d.draw_geometry.asWkt();d.start_draw();d.draw_tool.cancel();assert prev==d.draw_geometry.asWkt()
 print('PASS draw rectangle+polygon+cancel')


