# Geomapia Terrain 1.2.0 · Development

The installable directory is geomapia_terrain. Use a clean source tree. Run python tools/build.py from the root to verify the manifest and reconstruct the installable ZIP with Python 3.12. Output uses a fixed timestamp. A different zlib may change the compressed bytes. No upload is performed. The root must not already contain a ZIP of the same name.

## Translation

The TS source field is a stable plugin key. The translation field contains the complete message for each language. Keep @0, @1 and the other numbered substitution tokens, including in HTML and SVG. Do not translate CSS, field identifiers, filenames or expressions. The QM files are private to this plugin. Qt QTranslator reads them at runtime. The local JSON fallback supports tests without Qt or a missing QM. No XML is parsed by the running plugin. Use Qt Linguist to edit TS files and run python tools/compile_qm.py to rebuild both QM and JSON at the source root for this project's single-context catalogues. Check every compiled string with the PyQGIS tests before refreshing the manifest. For another language add the locale to LANGUAGES in language.py, translate a copy of the TS file, supply the corresponding QM and JSON and test real QGIS locales. An Arabic version also needs a right-to-left layout review.

## Recette

Exécuter python -B tools/test_versions.py depuis la racine. Pour les essais suivants se placer dans tools et utiliser le lanceur Python de QGIS avec QGIS_PREFIX_PATH, sur une copie locale de travail. Les tests créent des profils sous runs. Utiliser un répertoire vierge sauf pour resume. Le script offline.py fabrique des données synthétiques. Placer à la racine les anciens ZIP geomapia_terrain.1.0.0.zip, geomapia_terrain.1.1.0.zip et geomapia_terrain.1.1.1.zip pour les migrations et le XML. Le test de remplacement à version égale utilise first-1.2.0.zip, copie de la première candidate. Ces archives ne sont pas redistribuées ici. Le dépôt de test écoute uniquement en local.

    python -B qa.py clean english en_US auto
    python -B qa.py clean french fr_FR auto
    python -B qa.py ui spanish es_ES auto
    python -B qa.py ui manual_en fr_FR en
    python -B qa.py ui manual_fr en_US fr
    python -B qa.py resume manual_en fr_FR en
    python -B qa.py resume manual_fr en_US fr
    python -B qa.py migration migrate fr_FR auto
    python -B qa.py migration m100 en_US auto 1.0.0
    python -B qa.py migration m111 fr_FR auto 1.1.1
    python -B qa.py migration same fr_FR auto 1.2.0
    python -B qa.py guards guards_en en_US auto
    python -B qa.py guards guards_fr fr_FR auto
    python -B portability.py test portability
    python -B proxy.py test proxy
    python -B test_xml.py test xml
    python -B compare.py

La comparaison requiert lxml dans l’interpréteur de test uniquement. Le ZIP n’a pas cette dépendance. Les captures et les rapports générés sont des résultats de test locaux, exclus de la distribution. Le XML est un candidat de publication. Son URL cible ne sera valide qu’après création autorisée de la release.

Les tests guards utilisent le chemin local de Global Mapper 22 sous Windows. Le démarrage est simulé. Le test de proxy local refuse tous les transferts et suppose une configuration sans proxy explicite GDAL. Les plateformes linux et darwin sont simulées.

Pour rejouer les six essais en ligne, prévoir l’accès à Google GEM-15 et GitHub et placer dans tools/ref les couples de fichiers MNT, MNS et nDSM avec les suffixes .tif pour le Sud et _GEM15_v11.tif pour Bargou. Ces données de référence sont externes. Exécuter python -B qa.py live online fr_FR auto depuis tools. Pour limiter le contrôle aux exports de Bargou, lancer python -B qa.py exports online_fr fr_FR auto et python -B qa.py exports online_en en_US auto. Les tests ne publient aucun fichier.
