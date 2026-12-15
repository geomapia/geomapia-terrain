# SPDX-License-Identifier: GPL-2.0-or-later
"""Prépare les fichiers de distribution depuis un ZIP installable. Aucun envoi réseau.
Usage : python preparer_release.py Geomapia_Terrain_1.0.0_Public.zip
Option --stable uniquement après validation de la version.
"""
import argparse, configparser, hashlib, pathlib, re, shutil, zipfile
import xml.etree.ElementTree as ET

BASE = 'https://github.com/geomapia/geomapia-terrain'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=pathlib.Path)
    parser.add_argument('--stable', action='store_true')
    parser.add_argument('--out', type=pathlib.Path, default=pathlib.Path('release_qgis'))
    args = parser.parse_args()
    with zipfile.ZipFile(args.zip) as z:
        assert z.testzip() is None, 'ZIP corrompu'
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(z.read('geomapia_terrain/metadata.txt').decode('utf-8'))
        meta = cfg['general']
        assert all(n.startswith('geomapia_terrain/') for n in z.namelist()), 'Racine inattendue'
        assert 'geomapia_terrain/__init__.py' in z.namelist(), 'Extension incomplète'
    v = meta['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+',v):
        raise ValueError('Version x.y.z attendue')
    if args.stable and meta.getboolean('experimental', fallback=True):
        raise ValueError('Pour une version stable, valider les tests puis mettre experimental=False dans metadata.txt et reconditionner le ZIP.')
    name = f'geomapia_terrain.{v}.zip'
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out/name
    if args.zip.resolve() != out.resolve(): shutil.copyfile(args.zip,out)
    root = ET.Element('plugins')
    item = ET.SubElement(root,'pyqgis_plugin',name=meta['name'],version=v)
    fields = {'description':meta['description'], 'about':meta['about'], 'version':v,
              'qgis_minimum_version':meta['qgisMinimumVersion'], 'qgis_maximum_version':meta['qgisMaximumVersion'],
              'file_name':name,'download_url':f'{BASE}/releases/download/v{v}/{name}',
              'author_name':meta['author'],'homepage':meta['homepage'], 'repository':BASE,'tracker':BASE+'/issues',
              'experimental':str(not args.stable),'deprecated':'False','server':'False','trusted':'False',
              'tags':meta['tags'],'category':meta['category'],'changelog':meta.get('changelog','')}
    for k,val in fields.items(): ET.SubElement(item,k).text=val
    ET.indent(root, space='  ')
    ET.ElementTree(root).write(args.out/'plugins.xml', encoding='utf-8',xml_declaration=True)
    (args.out/'SHA256SUMS.txt').write_text(hashlib.sha256(out.read_bytes()).hexdigest()+'  '+name+'\n',encoding='utf-8')
    print('Fichiers préparés localement :',args.out)

if __name__=='__main__': main()
