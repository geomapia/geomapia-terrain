# Geomapia Terrain

### Version 1.2.1 — 19 décembre 2026

- Correction de la symbologie des MNT, MNS et nDSM. Les palettes sources correspondent aux rendus. Les huit classes nDSM, leurs couleurs et leurs étiquettes sont préservées dans la légende, les propriétés et les styles QML.
- Fixed DTM, DSM and nDSM symbology. Source ramps match the rendered colours. The legend, layer properties and QML styles retain the eight nDSM classes, colours and labels.

### Version 1.2.0 — Internationalisation

- Les noms des fichiers exportés suivent la langue active. Les références entre fichiers sont conservées.
- Export filenames follow the active language. Existing outputs are unchanged.
- Interface française et anglaise.
- Détection automatique de la langue de QGIS.
- Sélection manuelle de la langue.
- Rapports HTML bilingues.
- Traduction des messages, statistiques et légendes.
- Préservation des fonctionnalités de la version précédente.

**English.** French and English interface with automatic detection of the QGIS user interface language, a persistent manual override and localized reports, messages, statistics and legends. All 1.1.0 processing retained.

#### Correctifs 1.1.1 intégrés dans la version 1.2.0

- Le catalogue STAC utilise le réseau QGIS. Les réponses sont limitées et GDAL reprend les proxys HTTP simples.
- Les contrôles automatiques GitHub sont désactivés par défaut sur profil neuf. Les préférences enregistrées sont conservées.
- L’ouverture facultative de Global Mapper exige un exécutable Windows local et une confirmation. Les scripts restent utilisables séparément.
- Les échecs de conversion WGS84 sont consignés en débogage. Les méthodes scientifiques sont inchangées.

**English.** Includes the 1.1.1 fixes for QGIS networking, response size limits, simple HTTP proxies, optional GitHub checks, explicit confirmation before launching Global Mapper and WGS84 diagnostics. No scientific changes.

## 1.1.0 — 16 décembre 2026

- Accès direct au catalogue STAC et aux COG de Google GEM-15 v1.1, sans extension tierce. Le mode local reste utilisable hors ligne.
- Nouvelle tentative ciblée en cas de lecture incomplète d’un bloc TIFF distant.
- Grille UTM commune, contrôle de couverture par produit et nettoyage des fichiers d’acquisition en cas d’échec.
- Rapports Statistiques_Geomapia.csv et Statistiques_Geomapia.html pour les trois modèles, avec classes, histogrammes, courbe hypsométrique du MNT et commentaires calculés localement.
- Points extrêmes, dénivellation et candidats topographiques locaux du MNT sur huit voisins. Export GeoJSON et QML avec étiquettes en mètres. Marge de cadrage pour les points proches des bords.
- Aides dans les quatre onglets, guides français et anglais et liens vers les auteurs.
- Contrôle des unités verticales déclarées à l’import, distinction des sources locales et rétablissement du mode d’erreur GDAL en fin de traitement.

## 1.0.0 — 15 décembre 2026

Première version publique : acquisition GEM-15, dessin interactif, Geomapia Shader, vectorisation nDSM avec statistiques et superficies, export Global Mapper facultatif et notifications de mise à jour.

Correctif avant diffusion : normalisation CRLF des scripts et espaces de travail Global Mapper, y compris les définitions multilignes de Geomapia Shader.

Issue de la version interne 1.3.1. Les numéros ci-dessous concernent uniquement le développement avant diffusion.

# Historique interne (avant publication)

## 1.3.1 — 15 décembre 2026
- Vérification GitHub Releases automatique au plus une fois par 24 h, et manuelle dans À propos.
- Notification non bloquante, notes de version, lien ZIP officiel, report et exclusion de la version.
- Désactivation des vérifications automatiques, erreurs réseau sans interruption des traitements.
- Aucun téléchargement automatique de code ni installation silencieuse. Moteur scientifique inchangé.

## 1.3.0 — 15 décembre 2026
- Statistiques des pixels nDSM originaux par polygone : extrema, moyenne, écart-type de population, effectif et superficies.
- Vérification raster/vecteur cellule par cellule ; conservation des classes, couleurs et NoData.
- Dessin interactif, moteur d’acquisition et export inchangés.

## 1.2.0 — 15 décembre 2026
- Dessin interactif sur la carte : polygone ou rectangle à deux coins.
- Aperçu temporaire, annulation, correction des sommets et retour automatique au dialogue.
- Superficie et estimation du volume ; contour exact par défaut.
- Moteur d’acquisition, vectorisation nDSM, styles et export conservés.

## 1.1.0 interne — 15 décembre 2026
- Vectorisation facultative du nDSM en GeoPackage, style QML catégorisé et palette commune raster/vecteur.
- Exclusion des NoData ; connexité 4 ; conservation du raster ; limite de 12 millions de pixels.

## 1.0.1 — 15 décembre 2026
- Export Global Mapper : Geomapia Shader (palette absolue Standard) défini dans chaque script ; ancien réglage personnel ignoré.
- Guides et kit de publication actualisés ; traitement et rendu QGIS inchangés.

## 1.0.0 interne — 15 décembre 2026 (ancien prototype)
- Logo circulaire Geomapia Terrain, icône recadrée et logo horizontal.
- Bibliothèque Geomapia Shader : Standard, Contrast, Absolute, Adaptive, Height.
- Guides français et anglais accessibles depuis À propos.
- Moteur d’acquisition, contrôle des grilles, NoData et rendu V3 conservés.
- Export Global Mapper facultatif ; lancement .gmw expérimental.

## 0.3.0
- Hypsométrie adaptative, onglets et visibilité exclusive.

## 0.2.0
- Hypsométrie et ombrage natif, légende arrondie, export facultatif.

## 0.1.1
- Correction de l’annulation intempestive et journal.
