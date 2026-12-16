# SPDX-License-Identifier: GPL-2.0-or-later
# -*- coding: utf-8 -*-
"""Passerelle QGIS / Global Mapper 22.
Exécuter depuis l'éditeur de la console Python de QGIS.
"""
from pathlib import Path
from datetime import datetime
import os
import math
from qgis.PyQt.QtWidgets import QFileDialog, QInputDialog, QMessageBox
from osgeo import gdal
from .relief import PALETTE, LUMINOSITE

SHADER_RELIEF = 'Geomapia Shader'
SHADER_HEIGHT = 'Geomapia Shader - Height'
ROLES = ('DTM', 'DSM', 'nDSM')
HEIGHT_DEF = '''DEFINE_SHADER SHADER_NAME="Geomapia Shader - Height" BLEND_COLORS=NO STRETCH_TO_RANGE=NO SHADE_SLOPES=NO
-1000,RGB(188,188,188)
0,RGB(245,245,220)
1,RGB(231,206,119)
3,RGB(179,206,101)
5,RGB(101,168,73)
10,RGB(38,115,58)
20,RGB(16,64,37)
30,RGB(118,44,137)
END_DEFINE_SHADER'''



def relief_definition():
    # Palette absolue Standard de QGIS, mêmes seuils et éclaircissement.
    lines = [f'DEFINE_SHADER SHADER_NAME="{SHADER_RELIEF}" BLEND_COLORS=YES STRETCH_TO_RANGE=NO SHADE_SLOPES=NO']
    for z, color in PALETTE:
        rgb = [round((1-LUMINOSITE)*int(color[i:i+2],16)+255*LUMINOSITE) for i in (1,3,5)]
        lines.append(f'{z},RGB({rgb[0]},{rgb[1]},{rgb[2]})')
    lines.append('END_DEFINE_SHADER')
    return '\n'.join(lines)


def quote(path):
    # Chemins absolus Windows; les guillemets ne sont pas valides dans un nom Windows.
    return '"' + str(path).replace('\\', '/') + '"'


def check_vertical_unit(band):
    unit = (band.GetUnitType() or '').strip().lower()
    if unit and unit not in ('m','metre','meter','metres','meters','mètre','mètres'):
        raise RuntimeError('Unité verticale non métrique : convertir les valeurs en mètres avant import (' + unit + ').')


def examine(path):
    ds = gdal.Open(str(path), gdal.GA_ReadOnly)
    if ds is None:
        raise RuntimeError(f'Impossible de lire {path}')
    b = ds.GetRasterBand(1)
    if b.DataType == gdal.GDT_Byte:
        raise RuntimeError(f'{path}: bande Byte, vérifier la source altimétrique.')
    if not ds.GetProjection():
        raise RuntimeError(f'{path}: projection absente.')
    info = dict(bands=ds.RasterCount, dtype=b.DataType,
                version=ds.GetMetadataItem('GEM15_VERSION'),
                datum=ds.GetMetadataItem('VERTICAL_DATUM'),
                size=(ds.RasterXSize, ds.RasterYSize),
                gt=ds.GetGeoTransform(), srs=ds.GetSpatialRef(),
                nodata=b.GetNoDataValue(),
                scale=b.GetScale(), offset=b.GetOffset())
    check_vertical_unit(b)
    if b.GetScale() not in (None, 1.0) or b.GetOffset() not in (None, 0.0):
        raise RuntimeError(f'{path}: échelle/offset non triviaux; conversion manuelle nécessaire.')
    print(f'{path}: {info["bands"]} bande(s), {gdal.GetDataTypeName(b.DataType)}, '
          f'version={info["version"]}, datum={info["datum"]}, NoData={info["nodata"]}')
    ds = None
    return info


def ensure_float(path, role, folder, parent, force_copy=False):
    info = examine(path)
    if info['bands'] == 1 and info['dtype'] == gdal.GDT_Float32 and not force_copy:
        return Path(path).resolve()
    idx = 1
    if info['bands'] > 1:
        ds = gdal.Open(str(path))
        desc = [f'{i} : {ds.GetRasterBand(i).GetDescription() or "sans description"}'
                for i in range(1, ds.RasterCount + 1)]
        ds = None
        choice, ok = QInputDialog.getItem(parent, 'Bande altimétrique',
            f'{role} : choisir la bande contenant les altitudes réelles (en mètres).', desc, 0, False)
        if not ok:
            raise RuntimeError('Conversion annulée.')
        idx = int(choice.split(':', 1)[0])
        src = gdal.Open(str(path))
        b = src.GetRasterBand(idx)
        check_vertical_unit(b)
        if b.DataType == gdal.GDT_Byte or b.GetScale() not in (None, 1.0) or b.GetOffset() not in (None, 0.0):
            raise RuntimeError('La bande choisie nécessite une vérification supplémentaire.')
        src = None
    dest = folder / f'{role}_GM.tif'
    out = gdal.Translate(str(dest), str(path), options=gdal.TranslateOptions(
        format='GTiff', bandList=[idx], outputType=gdal.GDT_Float32,
        creationOptions=['COMPRESS=LZW', 'PREDICTOR=3', 'TILED=YES', 'BIGTIFF=IF_SAFER', 'PHOTOMETRIC=MINISBLACK']))
    if out is None:
        raise RuntimeError(f'Conversion échouée : {role}')
    out.GetRasterBand(1).SetDescription(role)
    out.GetRasterBand(1).SetUnitType('m')
    out.FlushCache()
    out = None
    examine(dest)
    return dest.resolve()


def check_grids(paths):
    infos = [examine(p) for p in paths.values()]
    base = infos[0]
    for i in infos[1:]:
        if i['size'] != base['size'] or not all(math.isclose(a,b,rel_tol=0,abs_tol=1e-6)
            for a,b in zip(i['gt'],base['gt'])) or not base['srs'].IsSame(i['srs']):
            raise RuntimeError('Les grilles ne coïncident pas. Télécharger les produits ensemble sur la même emprise.')
    for key in ('version', 'datum'):
        values = {str(i[key]).strip().lower() for i in infos if i[key]}
        if len(values) > 1:
            raise RuntimeError(f'Métadonnées incompatibles ({key}): {values}')
    return any(not i['version'] or not i['datum'] for i in infos)


def write_gms(folder, paths, visible):
    relief = SHADER_RELIEF
    shader = SHADER_HEIGHT if visible == 'nDSM' else relief
    shade = 'NO' if visible == 'nDSM' else 'YES'
    lines = ['GLOBAL_MAPPER_SCRIPT VERSION=1.00', '', relief_definition(), '', HEIGHT_DEF, '',
             f'SET_VERT_DISP_OPTS SHADER_NAME="{shader}" ENABLE_HILL_SHADING={shade} ENABLE_WATER=NO']
    # Couche visible en dernier, sans décharger les couches existantes.
    ordered = [r for r in ROLES if r in paths and r != visible] + [visible]
    for role in ordered:
        s = SHADER_HEIGHT if role == 'nDSM' else relief
        p = quote(paths[role])
        hidden = 'NO' if role == visible else 'YES'
        lines.append(f'IMPORT FILENAME={p} TYPE=GEOTIFF SHADER_NAME="{s}"')
        lines.append(f'SET_LAYER_OPTIONS FILENAME={p} SHADER_NAME="{s}" HIDDEN={hidden}')
    dest = folder / f'Ouvrir_{visible}.gms'
    # Global Mapper 22 sous Windows : UTF-8 sans BOM et fins de ligne CRLF.
    # Les definitions multilignes contiennent des LF : normaliser TOUTES les lignes.
    physical_lines = '\n'.join(lines).splitlines()
    dest.write_bytes(('\r\n'.join(physical_lines) + '\r\n').encode('utf-8'))
    # Un espace de travail est ouvert dans la vue graphique, contrairement au script batch.
    dest.with_suffix(".gmw").write_bytes(dest.read_bytes())
    return dest

