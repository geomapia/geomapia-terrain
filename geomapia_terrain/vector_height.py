# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Optional nDSM classification and exact grid polygonization."""
from .export_names import filename as export_name
from .language import tr as _t
from pathlib import Path
import math
import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import QgsVectorLayer, QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsFillSymbol, QgsDistanceArea, QgsCoordinateReferenceSystem, QgsProject, QgsGeometry
from .height_classes import classify, THRESHOLDS, COLORS, LABELS
from .height_stats import HeightStats, checked_block


def polygonize_height(source, folder, progress=None):
    folder = Path(folder)
    output = folder / 'nDSM_classes.gpkg'
    temp = folder / export_name('partial', '.gpkg')
    src = classified = band = mask = cb = ds = layer = feat = zones = zb = None
    transaction = False
    def report(value):
        if progress is not None and not progress(value):
            raise RuntimeError(_t('gt787'))
    try:
        src = gdal.Open(str(source), gdal.GA_ReadOnly)
        if src is None or src.RasterCount != 1:
            raise RuntimeError(_t('gt788'))
        w, h = src.RasterXSize, src.RasterYSize
        if w*h > 12000000:
            raise RuntimeError(_t('gt789'))
        srs = osr.SpatialReference()
        if not src.GetProjection() or srs.ImportFromWkt(src.GetProjection()) != 0:
            raise RuntimeError(_t('gt790'))
        gt = src.GetGeoTransform()
        cell_area = abs(gt[1]*gt[5] - gt[2]*gt[4])
        if not math.isfinite(cell_area) or cell_area <= 0:
            raise RuntimeError(_t('gt791'))
        # Projected: area in the raster CRS, converted to m². Geographic:
        # measure the actual polygon on WGS84 ellipsoid, never degrees².
        distance = None
        if srs.IsProjected():
            unit = srs.GetLinearUnits()
            if not math.isfinite(unit) or unit <= 0:
                raise RuntimeError(_t('gt792'))
            cell_m2 = cell_area * unit**2
        elif srs.IsGeographic():
            crs = QgsCoordinateReferenceSystem()
            if not crs.createFromWkt(src.GetProjection()) or not crs.isValid():
                raise RuntimeError(_t('gt793'))
            distance = QgsDistanceArea()
            distance.setSourceCrs(crs, QgsProject.instance().transformContext())
            if not distance.setEllipsoid('WGS84'):
                raise RuntimeError(_t('gt794'))
        else:
            raise RuntimeError(_t('gt795'))
        band = src.GetRasterBand(1)
        mask = band.GetMaskBand()
        nodata = band.GetNoDataValue()
        classified = gdal.GetDriverByName('MEM').Create('',w,h,1,gdal.GDT_Byte)
        classified.SetGeoTransform(src.GetGeoTransform()); classified.SetProjection(src.GetProjection())
        cb = classified.GetRasterBand(1); cb.SetNoDataValue(0)
        valid_count = 0
        rows = max(1,min(256,1000000//max(1,w)))
        for y in range(0,h,rows):
            report(12*y/max(1,h))
            n = min(rows,h-y)
            a = classify(band.ReadAsArray(0,y,w,n), mask.ReadAsArray(0,y,w,n), nodata)
            valid_count += int((a!=0).sum())
            cb.WriteArray(a,0,y)
        if not valid_count:
            raise RuntimeError(_t('gt796'))
        ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(temp))
        if ds is None: raise RuntimeError(_t('gt798'))
        layer = ds.CreateLayer('ndsm_classes',srs,ogr.wkbPolygon)
        if layer is None: raise RuntimeError(_t('gt800'))
        for name,typ in [('classe_id',ogr.OFTInteger),('hauteur',ogr.OFTString),('min_m',ogr.OFTReal),('max_m',ogr.OFTReal),('couleur',ogr.OFTString),('h_min',ogr.OFTReal),('h_max',ogr.OFTReal),('h_moy',ogr.OFTReal),('h_std',ogr.OFTReal),('nb_pixels',ogr.OFTInteger64),('surf_m2',ogr.OFTReal),('surf_ha',ogr.OFTReal),('_zoneid',ogr.OFTInteger)]:
            if layer.CreateField(ogr.FieldDefn(name,typ)) != 0: raise RuntimeError(_t('gt803')+name+_t('gt804'))
        if ds.StartTransaction() != 0: raise RuntimeError(_t('gt805'))
        transaction=True
        def callback(fraction,message,data):
            return 1 if progress is None or progress(12+38*fraction) else 0
        # Mask uses nonzero class IDs. Four-connected: shared edges only.
        code = gdal.Polygonize(cb,cb,layer,0,[],callback=callback)
        if code != gdal.CE_None: raise RuntimeError(_t('gt806'))
        report(50)
        count = layer.GetFeatureCount()
        if count <= 0 or count > valid_count:
            raise RuntimeError(_t('gt807'))
        expected_class = np.zeros(count+1, dtype=np.uint8)
        layer.ResetReading()
        for i,feat in enumerate(layer,1):
            if i%1024 == 0: report(50+8*i/count)
            k = int(feat.GetField('classe_id'))-1
            if not 0 <= k < len(COLORS):
                raise RuntimeError(_t('gt808'))
            expected_class[i] = k+1
            feat.SetField('_zoneid',i)
            feat.SetField('hauteur',LABELS[k]); feat.SetField('couleur',COLORS[k])
            if k>0: feat.SetField('min_m',float(THRESHOLDS[k-1]))
            if k<7: feat.SetField('max_m',float(THRESHOLDS[k]))
            if layer.SetFeature(feat)!=0: raise RuntimeError(_t('gt809'))
        feat=None
        report(58)
        # Burn one unique polygon ID per cell on the exact source grid.
        zones = gdal.GetDriverByName('MEM').Create('',w,h,1,gdal.GDT_Int32)
        zones.SetGeoTransform(gt); zones.SetProjection(src.GetProjection())
        zb = zones.GetRasterBand(1); zb.Fill(0)
        layer.ResetReading()
        def raster_callback(fraction,message,data):
            return 1 if progress is None or progress(58+10*fraction) else 0
        code = gdal.RasterizeLayer(zones,[1],layer,options=['ATTRIBUTE=_zoneid'],callback=raster_callback)
        if code != gdal.CE_None: raise RuntimeError(_t('gt811'))
        stats = HeightStats(count)
        for y in range(0,h,rows):
            report(68+9*y/max(1,h))
            n = min(rows,h-y)
            ids,values = checked_block(zb.ReadAsArray(0,y,w,n),band.ReadAsArray(0,y,w,n),cb.ReadAsArray(0,y,w,n),expected_class)
            stats.add(ids,values)
        stats.finish_mean()
        if int(stats.count.sum()) != valid_count:
            raise RuntimeError(_t('gt812'))
        for y in range(0,h,rows):
            report(77+8*y/max(1,h))
            n = min(rows,h-y)
            ids,values = checked_block(zb.ReadAsArray(0,y,w,n),band.ReadAsArray(0,y,w,n),cb.ReadAsArray(0,y,w,n),expected_class)
            stats.add_variance(ids,values)
        zb=None; zones=None
        layer.ResetReading()
        for i,feat in enumerate(layer):
            if i%1024 == 0: report(85+14*i/count)
            zone = feat.GetField('_zoneid')
            n,lo,hi,mean,std = stats.row(zone)
            geometry = feat.GetGeometryRef()
            # Check the polygon area against the number of cells, independently
            # of the area unit used for the output fields.
            if not math.isclose(geometry.GetArea(),n*cell_area,rel_tol=1e-6,abs_tol=cell_area*1e-4):
                raise RuntimeError(_t('gt813'))
            if distance is None:
                area = n*cell_m2
            else:
                qgeom = QgsGeometry()
                qgeom.fromWkb(bytes(geometry.ExportToWkb()))
                if qgeom.isEmpty():
                    raise RuntimeError(_t('gt814'))
                area = distance.measureArea(qgeom)
            if not math.isfinite(area) or area <= 0:
                raise RuntimeError(_t('gt815'))
            for field,value in [('h_min',lo),('h_max',hi),('h_moy',mean),('h_std',std),('nb_pixels',n),('surf_m2',area),('surf_ha',area/10000.0)]:
                feat.SetField(field,value)
            if layer.SetFeature(feat)!=0: raise RuntimeError(_t('gt816'))
        feat=None
        if layer.DeleteField(layer.GetLayerDefn().GetFieldIndex('_zoneid')) != 0:
            raise RuntimeError(_t('gt817'))
        layer.ResetReading()
        report(99)
        if ds.CommitTransaction()!=0: raise RuntimeError(_t('gt818'))
        transaction=False
        layer=None; ds=None
        temp.rename(output)
    finally:
        feat=None
        if ds is not None and transaction: ds.RollbackTransaction()
        layer=None; ds=None; zb=None; zones=None; cb=None; classified=None; mask=None; band=None; src=None
        # Do not retain incomplete vector results, but never remove source rasters.
        if temp.exists(): temp.unlink()
    result = QgsVectorLayer(str(output)+'|layername=ndsm_classes',_t('gt820'),'ogr')
    if not result.isValid(): raise RuntimeError(_t('gt821')+str(output))
    categories=[]
    for k,(color,label) in enumerate(zip(COLORS,LABELS),1):
        symbol=QgsFillSymbol.createSimple({'color':color,'outline_style':'no'})
        categories.append(QgsRendererCategory(k,symbol,label))
    result.setRenderer(QgsCategorizedSymbolRenderer('classe_id',categories))
    result.triggerRepaint()
    qml=output.with_suffix('.qml')
    message,ok=result.saveNamedStyle(str(qml))
    if not ok: raise RuntimeError(_t('gt825')+str(message))
    return result, output, qml, count
