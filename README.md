# Geomapia Terrain 1.0.0

<p align="center"><img src="geomapia_terrain/assets/logo_circulaire.png" width="160" alt="Geomapia Terrain"></p>

Extension QGIS libre pour l’acquisition des données altimétriques GEM-15, la cartographie du relief et l’analyse des hauteurs relatives.

Free and open-source QGIS plugin for GEM-15 elevation data acquisition, terrain visualization and relative-height analysis.

## Installation

- QGIS 3.38 à 3.x (GDAL et NumPy fournis avec QGIS).
- Télécharger le ZIP installable `geomapia_terrain.1.0.0.zip` dans [Releases](https://github.com/geomapia/geomapia-terrain/releases), une fois publié. Ne pas utiliser l’archive automatique « Source code ».
- Dans QGIS : Extensions → Installer/Gérer les extensions → Installer depuis un ZIP.
- Installer et activer [GEM-15 Elevation Downloader](https://github.com/ColdLabs/qgis-gem15-elevation) pour l’acquisition en ligne. Le traitement des GeoTIFF locaux ne nécessite pas cette dépendance.

## Fonctionnalités / Features

- DTM, DSM, nDSM ; sélection et dessin interactif de la zone d’étude.
- Geomapia Shader : hypsométrie absolue ou adaptative, ombrage, classes de hauteur.
- Vectorisation du nDSM, statistiques zonales et superficies.
- Export facultatif Global Mapper ; vérification des mises à jour via GitHub Releases.

Les hauteurs relatives sont des estimations, non des mesures directes. Les lacunes NoData sont conservées. Voir les guides pour les limites et précautions.

## Documentation

- [Guide français](geomapia_terrain/docs/Guide_FR.html)
- [English guide](geomapia_terrain/docs/Guide_EN.html)
- [Documentation technique et limites](geomapia_terrain/README.md)
- [Historique](CHANGELOG.md)

Les guides HTML peuvent être téléchargés et ouverts localement, ou consultés depuis l’extension.

## Crédits / Credits

Conception scientifique et fonctionnelle : Brahim Jaziri / Geomapia.

Code : GPL-2.0-or-later — [LICENSE](LICENSE). Voir [NOTICE](NOTICE.txt) pour les crédits, les conditions relatives aux contributions et aux logos.

Acquisition : GEM-15 Elevation Downloader, Pedro Branco. Données GEM-15 produites par Google, sous CC BY 4.0. Global Mapper est un logiciel externe facultatif de Blue Marble Geographics.

Site : [geomapia.tn](https://geomapia.tn) · [Signalement des anomalies](https://github.com/geomapia/geomapia-terrain/issues).
