# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Export and display the exact points already calculated for the reports."""
import json
import math
from pathlib import Path

KINDS = {
    'maximum': ('Point culminant', '#bd272d', 'triangle', '4.2'),
    'minimum': ('Point d’altitude minimale', '#175dba', 'diamond', '4.2'),
    'sommet_local': ('Sommet topographique local', '#e88b23', 'triangle', '3.0'),
    'point_bas_local': ('Minimum topographique local', '#21a9bb', 'circle', '3.0'),
}


MODEL_NAMES = {
    'DTM': 'Points remarquables du relief',
    'DSM': 'Points remarquables de la surface',
    'nDSM': 'Points remarquables des hauteurs relatives',
}
POINT_NAMES = {
    'DTM': {key: spec[0] for key, spec in KINDS.items()},
    'DSM': {'maximum': 'Point de surface le plus élevé', 'minimum': 'Point de surface le plus bas'},
    'nDSM': {'maximum': 'Point de hauteur relative maximale', 'minimum': 'Point de hauteur relative minimale'},
}


def point_name(role, kind):
    return POINT_NAMES[role][kind]


def export_points(rows, folder):
    """One persistent WGS84 GeoJSON per model; no fabricated coordinates.

    Merge coincident local/global classifications in the same raster cell, keeping
    the global classification as the primary symbol and all categories in attributes.
    """
    grouped = {}; skipped = 0
    for p in rows:
        lon, lat = p.get('longitude'), p.get('latitude')
        if (lon is None or lat is None or not math.isfinite(lon) or not math.isfinite(lat)
                or not -180 <= lon <= 180 or not -90 <= lat <= 90):
            skipped += 1; continue
        role, kind = p['produit'], p['categorie_point']
        if role not in ('DTM', 'DSM', 'nDSM') or kind not in KINDS:
            raise ValueError('Type de point non reconnu.')
        key = (int(p['ligne']), int(p['colonne']))
        cells = grouped.setdefault(role, {})
        cells.setdefault(key, []).append(p)
    outputs = {}
    for role, cells in grouped.items():
        features = []
        for pts in cells.values():
            pts.sort(key=lambda p: list(KINDS).index(p['categorie_point']))
            p = pts[0]; kind = p['categorie_point']; z = float(p['valeur_point_m'])
            props = dict(modele=role, categorie=kind, type_point=point_name(role, kind),
                         autres_types=' ; '.join(point_name(role, t['categorie_point']) for t in pts[1:]),
                         rang=int(p['rang_point']), valeur_m=z,
                         etiquette=f'{z:.1f} m'.replace('.', ','),
                         longitude=float(p['longitude']), latitude=float(p['latitude']),
                         ligne=int(p['ligne']), colonne=int(p['colonne']))
            features.append(dict(type='Feature', geometry=dict(type='Point', coordinates=[props['longitude'], props['latitude']]), properties=props))
        # Global extrema drawn after local points where the renderer preserves feature order.
        features.sort(key=lambda f: f['properties']['categorie'] in ('maximum','minimum'))
        target = Path(folder) / f'Points_remarquables_{role}.geojson'
        temp = target.with_suffix('.geojson.tmp')
        try:
            temp.write_text(json.dumps(dict(type='FeatureCollection', features=features), ensure_ascii=False, allow_nan=False), encoding='utf-8')
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
        outputs[role] = target
    return outputs, skipped


def load_points(paths, folder, visible):
    """Load an independent layer group, above the mutually exclusive raster group."""
    from qgis.core import (QgsProject, QgsVectorLayer, QgsMarkerSymbol,
                           QgsRendererCategory, QgsCategorizedSymbolRenderer,
                           QgsPalLayerSettings, QgsVectorLayerSimpleLabeling,
                           QgsTextFormat, QgsTextBufferSettings)
    from qgis.PyQt.QtGui import QColor, QFont
    project = QgsProject.instance(); layers = []; warnings = []
    for role in ('DTM','DSM','nDSM'):
        if role not in paths: continue
        path = paths[role]
        try:
            layer = QgsVectorLayer(str(path), MODEL_NAMES[role], 'ogr')
            if not layer.isValid(): raise RuntimeError('Couche GeoJSON illisible.')
            values = {f['categorie'] for f in layer.getFeatures()}
            categories = []
            for key,(label,color,shape,size) in KINDS.items():
                if key not in values: continue
                symbol = QgsMarkerSymbol.createSimple(dict(name=shape,color=color,size=size,outline_color='#ffffff',outline_width='0.35'))
                categories.append(QgsRendererCategory(key,symbol,point_name(role,key)))
            layer.setRenderer(QgsCategorizedSymbolRenderer('categorie',categories))
            settings = QgsPalLayerSettings(); settings.fieldName='etiquette'
            fmt = QgsTextFormat(); fmt.setFont(QFont('Arial',10)); fmt.setSize(10); fmt.setColor(QColor('#202020'))
            buffer = QgsTextBufferSettings(); buffer.setEnabled(True); buffer.setSize(0.9); buffer.setColor(QColor('white')); fmt.setBuffer(buffer)
            settings.setFormat(fmt); layer.setLabeling(QgsVectorLayerSimpleLabeling(settings)); layer.setLabelsEnabled(True)
            layer.triggerRepaint()
            try:
                message,ok=layer.saveNamedStyle(str(path.with_suffix('.qml')))
                if not ok: warnings.append(role+' : style QML non enregistré ('+str(message)+').')
            except Exception as exc: warnings.append(role+' : style QML non enregistré ('+str(exc)+').')
            layers.append((role,layer))
        except Exception as exc: warnings.append(role+' : affichage des points impossible ('+str(exc)+'). GeoJSON conservé.')
    if layers:
        group=project.layerTreeRoot().insertGroup(0,'Points remarquables — '+folder.name)
        shown=visible if any(role==visible for role,_ in layers) else layers[0][0]
        for role,layer in layers:
            project.addMapLayer(layer,False); node=group.addLayer(layer)
            node.setItemVisibilityChecked(role==shown); node.setExpanded(role==shown)
        group.setExpanded(True)
    return warnings
