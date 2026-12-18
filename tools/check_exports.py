import re
from pathlib import Path
from xml.etree import ElementTree

def verify(out,fr,project,online):
    roles=('DTM','DSM','nDSM')
    notes=(out/('LISEZ_MOI.txt' if fr else 'README.txt')).read_text('utf8')
    loaded={Path(layer.source().split('|')[0]).resolve() for layer in project.mapLayers().values()}
    assert all(p.is_file() for p in loaded),loaded
    if online:
        assert (out/('Journal_extraction.txt' if fr else 'Extraction_log.txt')).is_file()
    for role in roles:
        script=out/(('Ouvrir_' if fr else 'Open_')+role+'.gms')
        assert script.read_bytes()==script.with_suffix('.gmw').read_bytes()
        refs=re.findall('FILENAME="([^"]+)"',script.read_text('utf8'))
        assert len(refs)==6 and all(Path(n).resolve() in loaded for n in refs),refs
        points=out/(('Points_remarquables_' if fr else 'Notable_features_')+role+'.geojson')
        assert points.name in notes and points.resolve() in loaded
        ElementTree.parse(points.with_suffix('.qml'))
        if role!='nDSM':
            assert (out/(role+('_ombrage.tif' if fr else '_hillshade.tif'))).resolve() in loaded
    for suffix in ('.csv','.html'):
        p=out/(('Statistiques_Geomapia' if fr else 'Geomapia_statistics')+suffix)
        assert p.is_file() and p.name in notes
    for p in out.glob('*.qml'):
        assert any(p.with_suffix(ext).resolve() in loaded for ext in ('.gpkg','.geojson'))
    print('PASS export names, notes, QGIS sources, QML, GMS/GMW references',fr,online)

