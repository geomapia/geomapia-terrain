# Geomapia Terrain 1.2.0 · Development

The installable directory is geomapia_terrain. Use a clean source tree. Run python tools/build.py from the root to verify the manifest and reconstruct the installable ZIP with Python 3.12. Output uses a fixed timestamp. A different zlib may change the compressed bytes. No upload is performed. The root must not already contain a ZIP of the same name.

## Translation

The TS source field is a stable plugin key. The translation field contains the complete message for each language. Keep @0, @1 and the other numbered substitution tokens, including in HTML and SVG. Do not translate CSS, field identifiers, filenames or expressions. The QM files are private to this plugin. Qt QTranslator reads them at runtime. The TS fallback supports tests without Qt. Use Qt Linguist and lrelease for standard compilation or python tools/compile_qm.py at the source root for this project's single-context catalogues. Check every compiled string with the PyQGIS tests before refreshing the manifest. For another language add the locale to LANGUAGES in language.py, translate a copy of the TS file, supply the corresponding QM and test real QGIS locales. An Arabic version also needs a right-to-left layout review.

## Recette

Exécuter python -B tools/test_versions.py depuis la racine. Pour les essais suivants se placer dans tools et utiliser le lanceur Python de QGIS avec QGIS_PREFIX_PATH, sur une copie locale de travail. Les tests créent des profils sous runs. Utiliser un répertoire vierge sauf pour resume. Le script offline.py fabrique des données synthétiques. Les deux tests de migration et de dépôt XML nécessitent le ZIP validé geomapia_terrain.1.1.0.zip à la racine, à côté du ZIP 1.2.0. Le dépôt de test écoute uniquement en local.

    python -B qa.py clean english en_US auto
    python -B qa.py clean french fr_FR auto
    python -B qa.py ui spanish es_ES auto
    python -B qa.py ui manual_en fr_FR en
    python -B qa.py ui manual_fr en_US fr
    python -B qa.py resume manual_en fr_FR en
    python -B qa.py resume manual_fr en_US fr
    python -B qa.py migration migrate fr_FR auto
    python -B test_xml.py test xml
    python -B compare.py

La comparaison requiert lxml dans l’interpréteur de test uniquement. Le ZIP n’a pas cette dépendance. Les captures et les rapports générés sont des résultats de test locaux, exclus de la distribution. Le XML est un candidat de publication. Son URL cible ne sera valide qu’après création autorisée de la release.
