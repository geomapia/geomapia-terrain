# SPDX-License-Identifier: GPL-2.0-or-later
"""Pure release validation, independent of QGIS and Qt."""
from .language import tr as _t
import re
from urllib.parse import urlsplit

REPO = 'geomapia/geomapia-terrain'
RELEASES = 'https://github.com/' + REPO + '/releases'
API = 'https://api.github.com/repos/' + REPO + '/releases/latest'
REPOSITORY_XML = 'https://geomapia.tn/plugins/plugins.xml'


def version_tuple(value):
    m = re.fullmatch(r'v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})', str(value))
    if not m:
        raise ValueError(_t('gt739'))
    return tuple(map(int, m.groups()))


def release_info(data, installed):
    if not isinstance(data, dict) or data.get('draft') is not False or data.get('prerelease') is not False:
        raise ValueError(_t('gt742'))
    version = '.'.join(map(str, version_tuple(data.get('tag_name'))))
    if version_tuple(version) <= version_tuple(installed):
        return None
    tag = data['tag_name']
    # Accept only the installable ZIP, not GitHub's auto-generated source archives.
    names = ('geomapia_terrain.' + version + '.zip', 'Geomapia_Terrain_' + version + '.zip')
    assets = data.get('assets', [])
    if not isinstance(assets, list):
        raise ValueError(_t('gt746'))
    for name in names:
        expected = RELEASES + '/download/' + tag + '/' + name
        for asset in assets:
            if (isinstance(asset, dict) and asset.get('name') == name and
                    asset.get('state') == 'uploaded' and asset.get('browser_download_url') == expected):
                return {'version': version, 'download': expected,
                        'page': RELEASES + '/tag/' + tag,
                        'notes': str(data.get('body') or _t('gt756'))[:6000]}
    raise ValueError(_t('gt757'))
