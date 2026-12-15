# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Geomapia Terrain: styles relief, issus du test v3 validé."""
import os
import math
import numpy as np
from osgeo import gdal, osr
from qgis.core import (QgsRasterLayer, QgsRasterShader,
    QgsColorRampShader, QgsSingleBandPseudoColorRenderer,
    QgsSingleBandGrayRenderer, QgsContrastEnhancement,
    QgsColorRampLegendNodeSettings)
from qgis.PyQt.QtGui import QColor, QPainter
from .palette import adaptive_stops

AZIMUT = 315
HAUTEUR_SOLAIRE = 45
FACTEUR_Z = 1.2
OPACITE = 0.65
LUMINOSITE = 0.06  # mélange de 6 % de blanc, seuils inchangés

PALETTE = [(-500,'#1768ab'), (0,'#009ad9'), (5,'#22c9bf'),
           (20,'#38aa43'), (70,'#88c63c'), (125,'#d9de75'),
           (200,'#f3df96'), (300,'#edb240'), (400,'#d98125'),
           (500,'#b84d2a'), (750,'#893348'), (1000,'#682d50'),
           (1500,'#9c7986'), (2500,'#ddd3cf'), (9000,'#ffffff')]


def blocks(ds, band):
    """Lecture bornée en mémoire, avec masque GDAL et valeurs finies."""
    mask = band.GetMaskBand()
    nodata = band.GetNoDataValue()
    for y in range(0, ds.RasterYSize, 512):
        h = min(512, ds.RasterYSize-y)
        for x in range(0, ds.RasterXSize, 512):
            w = min(512, ds.RasterXSize-x)
            a = band.ReadAsArray(x,y,w,h)
            m = mask.ReadAsArray(x,y,w,h)
            if a is None or m is None:
                raise RuntimeError('Échec de lecture du raster.')
            valid = (m != 0) & np.isfinite(a)
            if nodata is not None and math.isfinite(nodata):
                valid &= (a != nodata)
            yield x,y,w,h,a,valid


def rgb_at(z, light=LUMINOSITE):
    vals = [p[0] for p in PALETTE]
    colors = [QColor(p[1]) for p in PALETTE]
    channels = [[c.red() for c in colors], [c.green() for c in colors],
                [c.blue() for c in colors]]
    return QColor(*[int(round((1-light)*np.interp(z,vals,ch)
                              +255*light)) for ch in channels])


def local_stops(lo, hi, light=LUMINOSITE):
    # Pas d'étirement de la palette : à altitude égale, même couleur.
    return [(z,rgb_at(z,light)) for z in sorted(set([lo,hi]+[
        float(z) for z,c in PALETTE if lo < z < hi]))]


def build_relief(source, folder, role, style='standard', palette_mode='absolute'):
    """Returns (styled source layer, persistent hillshade layer, real range)."""
    azimuth, solar, zfactor, opacity, light = (
        (315, 35, 1.3, 0.80, 0.0) if style == 'contrast' else
        (315, 45, 1.2, 0.65, 0.06))
    ds = gdal.Open(source.source(), gdal.GA_ReadOnly)
    if ds is None or ds.RasterCount != 1:
        raise RuntimeError('Un GeoTIFF altimétrique monobande est requis.')
    b = ds.GetRasterBand(1)
    if b.DataType in (gdal.GDT_Byte, gdal.GDT_CInt16, gdal.GDT_CInt32,
                      gdal.GDT_CFloat32, gdal.GDT_CFloat64):
        raise RuntimeError('Sélectionnez le modèle altimétrique original, pas un ombrage ni une image.')
    desc = (b.GetDescription()+' '+source.name()).lower()
    if 'ndsm' in desc or 'ombrage' in desc or 'hillshade' in desc:
        raise RuntimeError('Ce style est réservé au DTM/DSM, pas au nDSM ni à l’ombrage.')
    if b.GetScale() not in (None,1) or b.GetOffset() not in (None,0):
        raise RuntimeError('Convertissez d’abord les valeurs en altitudes physiques (m).')
    unit = b.GetUnitType().strip().lower()
    if unit and unit not in ('m','metre','meter','metres','meters','mètre','mètres'):
        raise RuntimeError('Les altitudes doivent être en mètres : '+unit)
    srs = osr.SpatialReference()
    wkt = ds.GetProjection()
    if not wkt or srs.ImportFromWkt(wkt)!=0 or not srs.IsProjected() or abs(srs.GetLinearUnits()-1)>1e-8:
        raise RuntimeError('Le raster doit être dans un SCR projeté en mètres.')
    gt = ds.GetGeoTransform()
    if abs(gt[2])>1e-8 or abs(gt[4])>1e-8 or gt[1]<=0 or gt[5]>=0:
        raise RuntimeError('Grille non nord-haut : reprojection nécessaire.')
    lo,hi = float('inf'),float('-inf')
    count = 0
    for _,_,_,_,a,valid in blocks(ds,b):
        if valid.any():
            v = a[valid]
            lo=min(lo,float(v.min())); hi=max(hi,float(v.max()))
            count+=int(valid.sum())
    if not count:
        raise RuntimeError('Aucune altitude valide.')
    # Cas d'une grille constante : petite plage uniquement pour la légende.
    low,high=math.floor(lo),math.ceil(hi)
    if low == high: high = low + 1
    print(f'Altitude réelle : {lo:.2f} à {hi:.2f} m | {count:,} pixels valides')
    print(f'Pixel natif : {gt[1]:.3f} × {abs(gt[5]):.3f} m')
    # Persistent, in this job's folder; no duplicate elevation grid.
    path=os.path.join(str(folder),role+'_ombrage.tif')
    opts=gdal.DEMProcessingOptions(format='GTiff',azimuth=azimuth,
        altitude=solar,zFactor=zfactor,scale=1.0,
        computeEdges=True,creationOptions=['COMPRESS=LZW','TILED=YES','BIGTIFF=IF_SAFER'])
    out=gdal.DEMProcessing(path,ds,'hillshade',options=opts)
    if out is None:
        raise RuntimeError('Échec du calcul GDAL de l’ombrage.')
    # Respecter strictement le masque du MNT, y compris après computeEdges.
    ob=out.GetRasterBand(1)
    ob.SetNoDataValue(0)
    for x,y,w,h,_,valid in blocks(ds,b):
        if not valid.all():
            a=ob.ReadAsArray(x,y,w,h)
            a[~valid]=0
            ob.WriteArray(a,x,y)
    ob.FlushCache(); ob=None; out.FlushCache(); out=None; b=None; ds=None
    color=source
    color.setName('GEM-15 '+role+' — Hypsométrie '+('locale' if palette_mode=='adaptive' else 'absolue')+' (m)')
    shade=QgsRasterLayer(path,'Ombrage — '+role,'gdal')
    if not color.isValid() or not shade.isValid():
        raise RuntimeError('Impossible de charger les représentations.')
    ramp=QgsColorRampShader(low,high)
    ramp.setColorRampType(QgsColorRampShader.Interpolated)
    if palette_mode == 'adaptive':
        stops = [(z,QColor(c)) for z,c in adaptive_stops(lo,hi,low,high)]
    elif palette_mode == 'absolute':
        stops = local_stops(low,high,light)
    else:
        raise ValueError('Mode hypsométrique inconnu.')
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(z,c,f'{z:.2f} m')
                               for z,c in stops])
    ramp.setClip(False)
    legend=QgsColorRampLegendNodeSettings()
    legend.setUseContinuousLegend(True)
    legend.setMinimumLabel(f'{low:d} m')
    legend.setMaximumLabel(f'{high:d} m')
    ramp.setLegendSettings(legend)
    shader=QgsRasterShader(low,high)
    shader.setRasterShaderFunction(ramp)
    renderer=QgsSingleBandPseudoColorRenderer(color.dataProvider(),1,shader)
    renderer.setClassificationMin(low); renderer.setClassificationMax(high)
    color.setRenderer(renderer)
    gray=QgsSingleBandGrayRenderer(shade.dataProvider(),1)
    ce=QgsContrastEnhancement(shade.dataProvider().dataType(1))
    ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
    ce.setMinimumValue(1); ce.setMaximumValue(255)
    gray.setContrastEnhancement(ce); gray.setOpacity(opacity)
    shade.setRenderer(gray); shade.setBlendMode(QPainter.CompositionMode_Multiply)
    return color, shade, (lo,hi)
