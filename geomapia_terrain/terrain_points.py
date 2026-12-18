# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Localisation des extrema de cellules, sans interprétation des formes du relief."""
from .language import tr as _t
import logging
import math
import numpy as np

GLOBAL_LIMIT = 5
LOCAL_LIMIT = 10


def locate(ds, summary, progress=None):
    """Exact global extrema and strict 8-neighbour DTM extrema, blockwise with halo."""
    w,h=ds.RasterXSize,ds.RasterYSize
    role=summary['produit']; local=role=='DTM'
    groups=['maximum','minimum']+(['sommet_local','point_bas_local'] if local else [])
    counts={k:0 for k in groups}; picks={k:[] for k in groups}
    if not summary['nb_pixels']: return [],counts
    b=ds.GetRasterBand(1); mask=b.GetMaskBand(); nd=b.GetNoDataValue()
    def retain(kind,sel,values,x,y):
        iy,ix=np.nonzero(sel); n=len(ix); counts[kind]+=n
        if not n: return
        ids=(iy.astype(np.int64)+y)*w+ix+x; z=values[iy,ix].astype(np.float64)
        sign=-1 if kind in ('maximum','sommet_local') else 1
        limit=GLOBAL_LIMIT if kind in ('maximum','minimum') else LOCAL_LIMIT
        order=np.lexsort((ids,sign*z))[:limit]
        picks[kind]=sorted(picks[kind]+[(float(z[i]),int(ids[i])) for i in order],key=lambda t:(sign*t[0],t[1]))[:limit]
    for y in range(0,h,512):
        bh=min(512,h-y)
        for x in range(0,w,512):
            bw=min(512,w-x); x0=max(0,x-1); y0=max(0,y-1); x1=min(w,x+bw+1); y1=min(h,y+bh+1)
            a=b.ReadAsArray(x0,y0,x1-x0,y1-y0); m=mask.ReadAsArray(x0,y0,x1-x0,y1-y0)
            if a is None or m is None: raise RuntimeError(_t('gt729'))
            ok=(m!=0)&np.isfinite(a)
            if nd is not None and math.isfinite(nd): ok &= a!=nd
            # Padding outside the raster is invalid, including at the true border.
            pad=((int(y==0),int(y+bh==h)),(int(x==0),int(x+bw==w)))
            a=np.pad(a,pad,mode='constant'); ok=np.pad(ok,pad,mode='constant',constant_values=False)
            c=a[1:bh+1,1:bw+1]; v=ok[1:bh+1,1:bw+1]
            retain('maximum',v&(c==summary['max_m']),c,x,y)
            retain('minimum',v&(c==summary['min_m']),c,x,y)
            if local:
                hi=v.copy(); lo=v.copy()
                for dy in (-1,0,1):
                    for dx in (-1,0,1):
                        if not (dx or dy): continue
                        neigh=a[1+dy:bh+1+dy,1+dx:bw+1+dx]; valid=ok[1+dy:bh+1+dy,1+dx:bw+1+dx]
                        hi &= valid & (c>neigh); lo &= valid & (c<neigh)
                retain('sommet_local',hi,c,x,y); retain('point_bas_local',lo,c,x,y)
            if progress: progress(min(1.,(y*w+(x+bw)*bh)/(w*h)))
    srs=ds.GetSpatialRef(); gt=ds.GetGeoTransform(); transform=None; crs=None
    if srs is not None:
        try:
            auth=srs.GetAuthorityName(None); code=srs.GetAuthorityCode(None)
            crs=f'{auth}:{code}' if auth and code else srs.GetName()
            from osgeo import osr
            src=srs.Clone(); dst=osr.SpatialReference(); dst.ImportFromEPSG(4326)
            src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
            transform=osr.CoordinateTransformation(src,dst)
        except Exception:
            logging.getLogger(__name__).debug('WGS84 transformation unavailable', exc_info=True)
    rows=[]
    for kind in groups:
        for rank,(z,idx) in enumerate(picks[kind],1):
            row,col=divmod(idx,w); xx=gt[0]+(col+.5)*gt[1]+(row+.5)*gt[2]; yy=gt[3]+(col+.5)*gt[4]+(row+.5)*gt[5]
            lon=lat=None
            if transform is not None:
                try:
                    ll=transform.TransformPoint(xx,yy)
                    if all(math.isfinite(t) for t in ll[:2]) and -180<=ll[0]<=180 and -90<=ll[1]<=90: lon,lat=ll[:2]
                except Exception:
                    logging.getLogger(__name__).debug('Point transformation unavailable', exc_info=True)
            rows.append(dict(produit=role,type='point',categorie_point=kind,rang_point=rank,valeur_point_m=z,nb_candidats=counts[kind],ligne=row,colonne=col,x=xx if srs is not None else None,y=yy if srs is not None else None,scr_point=crs,longitude=lon,latitude=lat,source=ds.GetDescription()))
    return rows,counts
