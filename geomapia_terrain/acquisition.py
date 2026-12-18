# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Direct GEM-15 v1.1 acquisition; Google COG/STAC, no external QGIS plugin.
Native nearest-neighbour grid, nominal tile priority.
"""
from .export_names import filename as export_name
from .language import tr as _t
import json
import math
import re
import time
import uuid
import shutil
from pathlib import Path
from urllib.parse import urljoin
import numpy as np
from osgeo import gdal, ogr, osr

BASE = 'https://storage.googleapis.com/climate-and-sustainability/gem-15_v1.1.0/'
COLLECTION = BASE + 'stac/gem-15/collection.json'
RES, ND, MAX_PIXELS = 15.0, -9999.0, 13_000_000
REVISION = '1.2.0'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def signed(token):
    return -int(token[1:]) if token.startswith('m') else int(token.lstrip('p'))


def intersects(a,b):
    return a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]


def group_bbox(name):
    m=re.fullmatch(r'([pm]\d+)_([pm]\d+)',name)
    if not m: return None
    y,x=map(signed,m.groups())
    return x,y,x+10,y+10


def tile_bbox(name):
    m=re.fullmatch(r'w(m?\d+)s(m?\d+)',name)
    if not m: return None
    x,y=map(signed,m.groups())
    return x,y,x+1,y+1


def srs(epsg):
    s=osr.SpatialReference(); require(s.ImportFromEPSG(int(epsg))==0,_t('gt006'))
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


def native_srs(ds):
    s=osr.SpatialReference(wkt=ds.GetProjection()); s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


class TemporaryNetworkError(RuntimeError):
    """Only transient failures may be retried."""


def _read_catalog(url, tick):
    from qgis.core import QgsNetworkAccessManager
    from qgis.PyQt.QtCore import QEventLoop, QUrl
    from qgis.PyQt.QtNetwork import QNetworkRequest

    target = QUrl(url)
    require(url.startswith(BASE) and target.isValid() and
            target.adjusted(QUrl.NormalizePathSegments).toString().startswith(BASE),
            _t('gt007'))
    request = QNetworkRequest(target)
    request.setRawHeader(b'User-Agent', ('Geomapia-Terrain/' + REVISION).encode('ascii'))
    request.setAttribute(QNetworkRequest.RedirectPolicyAttribute,
                         QNetworkRequest.ManualRedirectPolicy)
    reply = QgsNetworkAccessManager.instance().get(request)
    limit = 8 * 1024 * 1024
    reply.setReadBufferSize(limit + 1)
    deadline = time.monotonic() + 25
    loop = QEventLoop()
    try:
        while not reply.isFinished():
            tick()
            require(reply.bytesAvailable() <= limit, _t('stac_limit'))
            if time.monotonic() > deadline:
                raise TemporaryNetworkError(_t('stac_timeout'))
            loop.processEvents(QEventLoop.AllEvents, 25)
            if not reply.isFinished():
                time.sleep(.01)
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        if status in (408, 429, 500, 502, 503, 504):
            raise TemporaryNetworkError(_t('gt011', status, url))
        if status is None:
            raise TemporaryNetworkError(_t('gt012', reply.errorString()))
        require(status == 200 and reply.url() == target,
                _t('stac_refused', status))
        require(not reply.error(), _t('stac_read', reply.errorString()))
        require(reply.bytesAvailable() <= limit, _t('stac_limit'))
        try:
            value = json.loads(bytes(reply.read(limit + 1)))
        except (ValueError, UnicodeError) as exc:
            raise ValueError(_t('stac_invalid')) from exc
        require(isinstance(value, dict), _t('stac_invalid'))
        return value
    finally:
        if not reply.isFinished():
            reply.abort()
        reply.deleteLater()


def get_json(url, tick):
    for attempt in range(3):
        tick()
        try:
            return _read_catalog(url, tick)
        except TemporaryNetworkError:
            if attempt == 2:
                raise
        for _ in range(5 * (attempt + 1)):
            tick()
            time.sleep(.2)


def _proxy_options(url):
    """Resolve a QGIS proxy for this COG without copying account credentials."""
    from qgis.core import QgsNetworkAccessManager
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtNetwork import QNetworkProxy, QNetworkProxyQuery
    manager = QgsNetworkAccessManager.instance()
    factory = manager.proxyFactory()
    proxies = factory.queryProxy(QNetworkProxyQuery(QUrl(url))) if factory else [manager.proxy()]
    if not proxies:
        return {}
    proxy = proxies[0]
    if proxy.type() in (QNetworkProxy.DefaultProxy, QNetworkProxy.NoProxy):
        return {}
    if gdal.GetConfigOption('GDAL_HTTP_PROXY'):
        return {}
    host = proxy.hostName()
    require(proxy.type() == QNetworkProxy.HttpProxy and host and proxy.port()
            and not proxy.user() and not proxy.password(),
            _t('proxy_config'))
    if ':' in host and not host.startswith('['):
        host = '[' + host + ']'
    return {'GDAL_HTTP_PROXY': '{}:{}'.format(host, proxy.port())}





def discover(bbox,tick):
    items=[]; seen=set(); collection=get_json(COLLECTION,tick)
    require(collection.get('id')=='gem-15',_t('gt015'))
    for link in collection['links']:
        if link.get('rel')!='child': continue
        name=link.get('title') or link['href'].rstrip('/').split('/')[-2]
        bounds=group_bbox(name)
        require(bounds is not None,_t('gt021')+name)
        if not intersects(bbox,bounds): continue
        url=urljoin(COLLECTION,link['href']); cat=get_json(url,tick)
        for l in cat['links']:
            if l.get('rel')!='item': continue
            name=l.get('title') or l['href'].rsplit('/',1)[-1].split('.')[0]
            bounds=tile_bbox(name)
            require(bounds is not None,_t('gt023')+name)
            if not intersects(bbox,bounds): continue
            item=get_json(urljoin(url,l['href']),tick)
            require(item.get('id')=='gem-15_'+name,_t('gt025'))
            if intersects(bbox,item['bbox']) and item['id'] not in seen:
                seen.add(item['id']); items.append(item)
    return sorted(items,key=lambda a:a['id'])


def rectangle(bounds):
    x0,y0,x1,y1=bounds; r=ogr.Geometry(ogr.wkbLinearRing)
    for x,y in [(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)]: r.AddPoint_2D(x,y)
    g=ogr.Geometry(ogr.wkbPolygon); g.AddGeometry(r); return g


def project_geom(g,source,target,segment=None):
    g=g.Clone(); g.FlattenTo2D()
    if segment: g.Segmentize(segment)
    require(g.Transform(osr.CoordinateTransformation(source,target))==0,_t('gt027'))
    require(not g.IsEmpty(),_t('gt028'))
    return g


def mask(geoms,gt,shape,target):
    h,w=shape; v=(ogr.GetDriverByName('MEM') or ogr.GetDriverByName('Memory')).CreateDataSource('mask')
    layer=v.CreateLayer('zone',target,ogr.wkbUnknown)
    for geom in geoms:
        f=ogr.Feature(layer.GetLayerDefn()); f.SetGeometry(geom); require(layer.CreateFeature(f)==0,_t('gt033')); f=None
    ds=gdal.GetDriverByName('MEM').Create('',w,h,1,gdal.GDT_Byte)
    ds.SetGeoTransform(gt); ds.SetProjection(target.ExportToWkt()); ds.GetRasterBand(1).Fill(0)
    require(gdal.RasterizeLayer(ds,[1],layer,burn_values=[1])==0,_t('gt034'))
    return ds.ReadAsArray().astype(bool)


def fetch(item,role,gt,shape,target,tick):
    # A partial HTTP range may surface as a TIFF read error after GDAL retries.
    # Retry once with a new handle and discard only this file's cached ranges.
    try:
        return _read_cog(item,role,gt,shape,target,tick)
    except RuntimeError as exc:
        if not any(t in str(exc) for t in ('IReadBlock failed','TIFFReadEncodedTile','TIFFFillTile')):
            raise
    tick()
    href = item['assets'][role]['href']
    if hasattr(gdal, 'VSICurlPartialClearCache'):
        gdal.VSICurlPartialClearCache('/vsicurl/' + href)
    return _read_cog(item,role,gt,shape,target,tick)


def _read_cog(item,role,gt,shape,target,tick):
    asset=item['assets'][role]; href=asset['href']
    require(href.startswith(BASE),_t('gt041'))
    require(asset['raster:bands'][0]['name']==role,_t('gt044'))
    ds=single=warped=None; name='/vsimem/geomapia_'+uuid.uuid4().hex+'.vrt'
    try:
        tick(); ds=gdal.Open('/vsicurl/'+href,gdal.GA_ReadOnly)
        require(ds is not None,_t('gt047'))
        t=asset['proj:transform']; native_gt=(t[2],t[0],t[1],t[5],t[3],t[4])
        require(np.allclose(ds.GetGeoTransform(),native_gt,rtol=0,atol=1e-7),_t('gt049'))
        require(np.allclose([t[0],t[1],t[3],t[4]],[RES,0,0,-RES],rtol=0,atol=1e-8),_t('gt050'))
        require(native_srs(ds).IsSame(srs(asset['proj:epsg'])),_t('gt052'))
        require([ds.RasterYSize,ds.RasterXSize]==list(asset['proj:shape']),_t('gt054'))
        b=ds.GetRasterBand(1); require(b.GetScale() in (None,1.0) and b.GetOffset() in (None,0.0),_t('gt055')); b=None
        single=gdal.Translate(name,ds,format='VRT',bandList=[1]); require(single is not None,_t('gt057'))
        nd=single.GetRasterBand(1).GetNoDataValue(); nd=float('nan') if nd is None else nd
        h,w=shape; x,y=gt[0],gt[3]
        def cb(*_):
            try: tick(); return 1
            except RuntimeError: return 0
        warped=gdal.Warp('',single,format='MEM',dstSRS=target.ExportToWkt(),outputBounds=(x,y-h*RES,x+w*RES,y),width=w,height=h,
            outputType=gdal.GDT_Float32,resampleAlg=gdal.GRA_NearestNeighbour,srcNodata=nd,dstNodata=ND,errorThreshold=0.0,overviewLevel='NONE',
            warpOptions=['INIT_DEST=NO_DATA','UNIFIED_SRC_NODATA=YES'],multithread=False,callback=cb)
        tick(); require(warped is not None,_t('gt062'))
        require((warped.RasterYSize,warped.RasterXSize)==shape and native_srs(warped).IsSame(target),_t('gt063'))
        require(np.allclose(warped.GetGeoTransform(),gt,rtol=0,atol=1e-7),_t('gt064'))
        a=warped.ReadAsArray().astype(np.float32,copy=False); a[~np.isfinite(a)|(a==ND)]=np.nan
        return a
    except Exception as e:
        raise RuntimeError(_t('gt065', item['id'], role, e)) from e
    finally:
        warped=single=ds=None; gdal.Unlink(name)


def select_pixels(a,b,inside,nominal,out_a,out_b,rank_a,rank_b,pair_rank,pair_a,pair_b):
    """Independently preserve available DTM/DSM; pair from one tile preferred for nDSM."""
    r=np.where(nominal,2,1).astype(np.uint8)
    if a is not None:
        use=inside & np.isfinite(a) & (r>rank_a); out_a[use]=a[use]; rank_a[use]=r[use]
    if b is not None:
        use=inside & np.isfinite(b) & (r>rank_b); out_b[use]=b[use]; rank_b[use]=r[use]
    if a is not None and b is not None:
        use=inside & np.isfinite(a) & np.isfinite(b) & (r>pair_rank)
        pair_a[use]=a[use]; pair_b[use]=b[use]; pair_rank[use]=r[use]


def write_raster(path,a,gt,target,role,sources):
    h,w=a.shape; ds=gdal.GetDriverByName('GTiff').Create(str(path),w,h,1,gdal.GDT_Float32,options=['COMPRESS=DEFLATE','PREDICTOR=3','TILED=YES','BIGTIFF=IF_SAFER'])
    require(ds is not None,_t('gt071'))
    ds.SetGeoTransform(gt); ds.SetProjection(target.ExportToWkt())
    ds.SetMetadata({'SOURCE':'Google GEM-15 v1.1.0','GEM15_VERSION':'1.1','VERTICAL_DATUM':'EGM2008 (EPSG:3855)',
        'ATTRIBUTION':'This dataset is produced by Google.','LICENSE':'CC BY 4.0','PRODUCT':role,'SOURCE_URLS':json.dumps(sources),
        'RESAMPLING':'Nearest neighbour; common 15 m grid; nominal geographic tile priority; no overviews', 'GEOMAPIA_REVISION':REVISION})
    band=ds.GetRasterBand(1); band.SetNoDataValue(ND); band.SetDescription(role); band.SetUnitType('m')
    band.WriteArray(np.where(np.isfinite(a),a,ND).astype(np.float32)); band.FlushCache(); band=None; ds.FlushCache(); ds=None
    ds=gdal.Open(str(path)); require(ds is not None and ds.RasterCount==1 and (ds.RasterYSize,ds.RasterXSize)==a.shape,_t('gt086'))
    require(native_srs(ds).IsSame(target) and np.allclose(ds.GetGeoTransform(),gt,rtol=0,atol=1e-7),_t('gt087'))
    require(ds.GetRasterBand(1).GetNoDataValue()==ND,_t('gt088'))
    for row in range(0,h,256):
        n=min(256,h-row); expect=np.where(np.isfinite(a[row:row+n]),a[row:row+n],ND).astype(np.float32)
        require(np.array_equal(ds.ReadAsArray(0,row,w,n),expect),_t('gt089'))
    ds=None


def acquire(rect,poly,roles,folder,progress):
    """rect WGS84 QgsRectangle, poly optional QGIS layer, folder already created.
    progress(percent, message) must return False to cancel. Outputs staged on same disk.
    """
    folder=Path(folder); stage=folder/('.gem15_'+uuid.uuid4().hex); stage.mkdir(); published=[]
    pct=0; message=_t('gt091')
    def tick():
        require(progress(pct,message) is not False,_t('gt092'))
    def step(p,m):
        nonlocal pct,message
        pct,message=p,m; tick()
    # GDAL options scoped to current thread; no persistent settings change.
    settings={'GDAL_DISABLE_READDIR_ON_OPEN':'EMPTY_DIR','CPL_VSIL_CURL_ALLOWED_EXTENSIONS':'.tif',
              'GDAL_HTTP_CONNECTTIMEOUT':'15','GDAL_HTTP_TIMEOUT':'90','VSI_CACHE':'FALSE','GDAL_HTTP_MAX_RETRY':'2','GDAL_HTTP_RETRY_DELAY':'1'}
    previous={}
    try:
        previous={k:gdal.GetThreadLocalConfigOption(k) for k in settings}
        for k,v in settings.items(): gdal.SetThreadLocalConfigOption(k,v)
        bbox=(rect.xMinimum(),rect.yMinimum(),rect.xMaximum(),rect.yMaximum())
        require(-180<=bbox[0]<bbox[2]<=180 and -60<=bbox[1]<bbox[3]<=84,_t('gt103'))
        require(bbox[2]-bbox[0]<=180,_t('gt104'))
        step(3,_t('gt105')); items=discover(bbox,tick)
        require(items,_t('gt106'))
        cx=(bbox[0]+bbox[2])/2; cy=(bbox[1]+bbox[3])/2
        # Centre de zone UTM, en privilégiant la tuile native du centre si disponible.
        central=min(items,key=lambda i:((i['bbox'][0]+i['bbox'][2])/2-cx)**2+((i['bbox'][1]+i['bbox'][3])/2-cy)**2)
        epsg=int(central['assets']['dtm']['proj:epsg']); target=srs(epsg); wgs=srs(4326)
        geom=project_geom(rectangle(bbox),wgs,target,.005)
        geoms=[geom]
        if poly is not None:
            from qgis.core import QgsCoordinateReferenceSystem,QgsCoordinateTransform,QgsProject,QgsGeometry
            transform=QgsCoordinateTransform(poly.crs(),QgsCoordinateReferenceSystem('EPSG:'+str(epsg)),QgsProject.instance())
            geoms=[]
            for f in poly.getFeatures():
                qg=QgsGeometry(f.geometry()); require(qg.transform(transform)==0,_t('gt109'))
                g=ogr.CreateGeometryFromWkb(bytes(qg.asWkb())); require(g is not None,_t('gt110')); g.FlattenTo2D(); geoms.append(g)
            require(geoms,_t('gt111'))
        bounds=[g.GetEnvelope() for g in geoms]
        anchor=central['assets']['dtm']['proj:transform']; ax,ay=anchor[2],anchor[5]
        x0=ax+math.floor((min(b[0] for b in bounds)-ax)/RES)*RES; y0=ay+math.ceil((max(b[3] for b in bounds)-ay)/RES)*RES
        w=math.ceil((max(b[1] for b in bounds)-x0)/RES); h=math.ceil((y0-min(b[2] for b in bounds))/RES)
        require(w>0 and h>0 and w*h<=MAX_PIXELS,_t('gt112'))
        gt=(x0,RES,0.,y0,0.,-RES); shape=(h,w)
        inside=mask(geoms,gt,shape,target); n=int(inside.sum()); require(n>0,_t('gt113'))
        need_a='DTM' in roles or 'nDSM' in roles; need_b='DSM' in roles or 'nDSM' in roles
        both=need_a and need_b
        arr=lambda: np.full(shape,np.nan,np.float32)
        rank=lambda: np.zeros(shape,np.uint8)
        out_a=arr() if need_a else None; out_b=arr() if need_b else None
        ra=rank() if need_a else None; rb=rank() if need_b else None
        pa,pb,pr=(arr(),arr(),rank()) if both else (None,None,None)
        sources={}; total=len(items)*(int(need_a)+int(need_b)); done=0
        proxy_set = False
        for item in items:
            nominal=mask([project_geom(rectangle(item['bbox']),wgs,target,.005)],gt,shape,target)
            a=b=None; sources[item['id']]={}
            for role,needed in [('dtm',need_a),('dsm',need_b)]:
                if not needed: continue
                step(10+int(65*done/total),_t('gt118', item['id'], role.upper()))
                if not proxy_set:
                    url = item['assets'][role]['href']
                    require(url.startswith(BASE), _t('gt041'))
                    for key, value in _proxy_options(url).items():
                        previous[key] = gdal.GetThreadLocalConfigOption(key)
                        gdal.SetThreadLocalConfigOption(key, value)
                    proxy_set = True
                values=fetch(item,role,gt,shape,target,tick)
                if role=='dtm': a=values
                else: b=values
                sources[item['id']][role]=item['assets'][role]['href']; done+=1
            select_pixels(a,b,inside,nominal,out_a,out_b,ra,rb,pr,pa,pb)
            a=b=values=None
        products={}
        if both:
            valid=pr>0; out_a[valid]=pa[valid]; out_b[valid]=pb[valid]
            if 'nDSM' in roles:
                height=np.full(shape,np.nan,np.float32); np.subtract(pb,pa,out=height,where=valid); products['nDSM']=height
            pa=pb=pr=valid=None
        if 'DTM' in roles: products['DTM']=out_a
        if 'DSM' in roles: products['DSM']=out_b
        report={'revision':REVISION,'source':'Google GEM-15 v1.1.0','epsg':epsg,'resolution_m':RES,'dimensions':[w,h],
                'pixels_zone':n,'tuiles':sources,'produits':{},'precaution':_t('gt128')}
        warnings=[]
        for i,(role,a) in enumerate(products.items()):
            step(78+int(17*i/len(products)),_t('gt129', role))
            valid=np.isfinite(a); count=int(valid.sum()); cov=100*count/n
            require(count>0,_t('gt130', role))
            report['produits'][role]={'pixels_valides':count,'couverture_pct':cov,'min_m':float(a[valid].min()),'max_m':float(a[valid].max()),'ndsm_negatifs':int((valid&(a<0)).sum()) if role=='nDSM' else None}
            if count<n: warnings.append(_t('gt136', role, format(cov, '.2f'), format(n - count, ',')))
            write_raster(stage/(role+'.tif'),a,gt,target,role,sources)
        (stage/export_name('acquisition', '.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        step(98,_t('gt139'))
        for f in stage.iterdir():
            dest=folder/f.name; require(not dest.exists(),_t('gt140')); f.replace(dest); published.append(dest)
        return {r:folder/(r+'.tif') for r in roles},warnings
    except Exception:
        for f in published: f.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(stage,ignore_errors=True)
        for k,v in previous.items(): gdal.SetThreadLocalConfigOption(k,v)
