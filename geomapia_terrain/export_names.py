# SPDX-License-Identifier: GPL-2.0-or-later
"""Output basenames only. Technical fields, model codes and extensions stay stable."""
from .language import language

_STEMS = {
    'fr': {
        'shade': '{role}_ombrage', 'log': 'Journal_extraction', 'notes': 'LISEZ_MOI',
        'mapper': 'Ouvrir_{role}', 'points': 'Points_remarquables_{role}',
        'acquisition': 'rapport_acquisition', 'stats': 'Statistiques_Geomapia',
        'heights': 'Statistiques_nDSM', 'partial': 'nDSM_classes_incomplet',
    },
    'en': {
        'shade': '{role}_hillshade', 'log': 'Extraction_log', 'notes': 'README',
        'mapper': 'Open_{role}', 'points': 'Notable_features_{role}',
        'acquisition': 'acquisition_report', 'stats': 'Geomapia_statistics',
        'heights': 'nDSM_statistics', 'partial': 'nDSM_classes_incomplete',
    },
}


def filename(kind, extension, role=None):
    template = _STEMS.get(language(), _STEMS['en'])[kind]
    return template.format(role=role) + extension



def acquisition_files():
    return tuple(names['acquisition'] + '.json' for names in _STEMS.values())
