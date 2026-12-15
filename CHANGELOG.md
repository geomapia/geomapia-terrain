# Historique public

## 1.0.0 — première version publique préparée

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

## 1.1.0 — 15 décembre 2026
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
