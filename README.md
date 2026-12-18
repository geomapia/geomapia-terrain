# Geomapia Terrain 1.2.0

Extension QGIS de cartographie et d’analyse du relief. Elle lit directement Google GEM-15 v1.1 et traite aussi des GeoTIFF locaux. Global Mapper est facultatif.

[Guide français](https://geomapia.tn/assets/geomapia-terrain/guide-fr.html) · [English guide](https://geomapia.tn/assets/geomapia-terrain/guide-en.html)

Projet Geomapia : https://geomapia.tn. Conception scientifique et fonctionnelle : [Brahim Jaziri](https://brahimjaziri.jimdofree.com/) / [Geomapia](https://geomapia.tn/). Extension QGIS autonome par rapport à Global Mapper. Non publiée dans le dépôt officiel.

## Installation locale / Local installation

Utilisez le dépôt Geomapia dans QGIS (https://geomapia.tn/plugins/plugins.xml) ou le ZIP officiel. La vérification GitHub est désactivée par défaut sur un nouveau profil. Un choix enregistré est conservé. Pour une utilisation hors ligne, désactivez cette option. Le catalogue STAC utilise le proxy QGIS. Les rasters passent par GDAL, qui peut nécessiter une configuration distincte pour les proxys authentifiés. L’ouverture facultative de Global Mapper sous Windows exige un fichier .exe local de confiance et une confirmation. Le refus conserve les exports. Pour remplacer la première candidate 1.2.0, réinstallez ce ZIP manuellement et redémarrez QGIS. Les deux paquets ont le même numéro.

Install from the Geomapia repository in QGIS (https://geomapia.tn/plugins/plugins.xml) or use the official ZIP. GitHub checks are off by default on new profiles. Existing preferences are retained. Disable them for offline use. STAC uses QGIS proxy settings. Raster reads use GDAL and may need separate settings for authenticated proxies. Optional Global Mapper launch on Windows requires a trusted local executable and confirmation. Declining keeps the exported files. To replace the first 1.2.0 candidate, reinstall this ZIP manually and restart QGIS. Both builds have the same version number.

[Installation FR](https://geomapia.tn/assets/geomapia-terrain/installation-installation-fr.html) · [Installation EN](https://geomapia.tn/assets/geomapia-terrain/installation-installation-en.html) · [Tests](tools/README.md)

## Exportations / Exports

En français, les exports conservent leurs noms habituels, notamment DTM_ombrage.tif, DSM_ombrage.tif, Journal_extraction.txt, LISEZ_MOI.txt, rapport_acquisition.json, Statistiques_Geomapia et Statistiques_nDSM. Les scripts Ouvrir_* et les couches Points_remarquables_* conservent leurs fichiers associés. Les sorties dépendent des options cochées. Ne déplacez pas les rasters sources. Les dossiers existants restent intacts.

English exports use DSM_hillshade.tif, DTM_hillshade.tif, Extraction_log.txt, README.txt, acquisition_report.json, Geomapia_statistics.csv and Geomapia_statistics.html. Height-class reports use nDSM_statistics. Open_DTM, Open_DSM and Open_nDSM each pair a .gms script with a .gmw workspace. Notable_features_DTM, Notable_features_DSM and Notable_features_nDSM use matching GeoJSON and QML names. Outputs depend on selected options. Keep source rasters in place. Existing folders are unchanged.

## Langue / Language

À propos → Langue de l’extension. Le réglage Automatique suit QGIS (français si fr, anglais sinon). Le choix est enregistré dans le profil. Les résultats existants ne sont pas réécrits.

About → Plugin language. Automatic uses French for French QGIS interfaces and English otherwise. Overrides persist in the QGIS profile. Existing outputs are not rewritten. For manual installation, install geomapia_terrain.1.2.0.zip via Plugins → Manage and Install Plugins → Install from ZIP.

## Installation
- Dépôt XML recommandé — https://geomapia.tn/plugins/plugins.xml
- QGIS 3.38 à 3.x, GDAL et NumPy fournis par QGIS.
- Acquisition directe via le catalogue STAC et les COG publics de Google ; aucune extension tierce, aucun compte Google Earth Engine.
- Installer le ZIP geomapia_terrain.1.2.0.zip via Extensions > Installer/Gérer les extensions > Installer depuis un ZIP. Remplacer la version précédente et redémarrer QGIS.
- Ouvrir Geomapia Terrain via l'icône Geomapia ou le menu Raster.

## Interface
Quatre onglets : Zone et données, Cartographie, Export facultatif, À propos. Les modes de sélection existants sont conservés. Le style et le mode hypsométrique sont mémorisés. Le groupe de résultats propose une visibilité exclusive des produits (si prise en charge par QGIS).

## Rendu cartographique
- Geomapia Shader — Standard : rendu v3 testé par l'utilisateur, seuils fixes, azimut 315°, altitude solaire 45°, facteur Z 1,2 et ombrage 65 %, multiplication.
- Geomapia Shader — Contrast : réglages v2 (315°, 35°, Z 1,3, 80 %), palette v2.
- Niveaux de gris : aucun ombrage calculé.
- Les bornes de la légende sont arrondies vers l'extérieur au mètre ; les altitudes sources restent inchangées. En mode absolu (seuils fixes), la palette n'est pas étirée. En mode adaptatif (par défaut V3), une palette vert à ocre/brun est étirée entre les extrema réels de chaque raster, y compris si l'amplitude est faible. Les bornes arrondies sont uniquement des bornes de légende, et les valeurs extérieures aux extrema réels gardent les couleurs d'extrémité. Un raster constant utilise une couleur unique. Les couleurs relatives ne sont pas comparables entre terrains ni entre DTM et DSM. Le nDSM conserve ses classes fixes. Le LISEZ_MOI conserve les bornes réelles.
- L'ombrage est calculé sur la grille native, masque NoData conservé et fichier dérivé Byte compressé persistant dans le dossier de résultats. Sa légende technique est masquée. Chaque DTM/DSM et son ombrage sont dans un sous-groupe ; activer le groupe souhaité et désactiver les autres pour comparer.
- nDSM : palette discrète conservée, valeurs négatives incluses. Ne pas confondre hauteur relative et type de végétation.
- Le rendu nécessite une grille monobande nord-haut, projetée en mètres, valeurs altimétriques physiques en mètres. Si le style échoue, le raster reste accessible et un avertissement est affiché. Aucun rééchantillonnage imposé.

## Acquisition et modes disponibles
Révision autonome : lecture partielle COG, recherche des tuiles via STAC, grille commune UTM 15 m, plus proche voisin sans overview. Priorité à la tuile nominale, et à une paire de valeurs issue de la même tuile pour le nDSM. Les emprises rectangulaires WGS84 sont masquées par leur contour reprojeté. Limite supplémentaire : 13 millions de pixels de grille. Le rapport_acquisition.json indique la couverture ; aucun remplissage arbitraire des NoData. Si un produit demandé est entièrement vide ou si le réseau échoue, aucun raster de cette acquisition n’est publié. Le bouton Annuler est pris en compte entre requêtes et pendant les callbacks GDAL, pas nécessairement pendant une requête bloquante.
Emprise du canevas, couche polygonale ouverte (toutes les entités ou sélection), fichier vectoriel, rectangle WGS84, GeoTIFF locaux, dessin interactif. Les polygones peuvent être découpés au contour exact ou au rectangle englobant. Limite : 2 500 km² du rectangle. Pas de gestion de l'antiméridien. Les fichiers locaux Float32 monobandes sont réutilisés sans copie ; ne pas déplacer les sources. Ce mode ne calcule pas de produit manquant et ne découpe pas les fichiers locaux. Le volume estimé tient compte des produits et des ombrages, hors temporaires, compression et transfert réseau.

## Export et interopérabilité
Global Mapper est optionnel, désactivé par défaut. Cocher la rubrique dédiée pour générer .gms et .gmw. Les scripts définissent automatiquement Geomapia Shader (palette absolue Standard) et Geomapia Shader - Height (nDSM). Le mode adaptatif QGIS n’est pas transféré dans Global Mapper. Aucun shader personnel préalable n’est nécessaire. L'ouverture automatique .gmw reste expérimentale, peut remplacer le projet ouvert ou lancer une nouvelle instance. Sauvegarder avant. En cas de difficulté : File > Run Script > Run Script in the Context of the Main View, ouvrir le .gms.

## Test sans téléchargement
Sélectionner « GeoTIFF locaux / couches raster ouvertes », renseigner les chemins des DTM, DSM, nDSM (ou seulement DTM), choisir Standard, cocher le chargement QGIS et laisser l'export Global Mapper désactivé. Exécuter. Les nouvelles représentations sont ajoutées au projet ; désactiver les anciens groupes pour comparer. Sauvegarder le projet QGIS et conserver les fichiers sources et d'ombrage.

## Limites scientifiques

GEM-15 v1.1 est un produit expérimental. Des différences locales sont possibles aux raccords de tuiles, notamment entre zones UTM. Vérifier la couverture et les masques avant de comparer deux résultats. Une concordance entre deux extractions ne mesure pas la précision altimétrique absolue. Les extrema locaux sont des candidats sur une fenêtre de 3 × 3 cellules.

## Crédits et licences
Contributions originales : Geomapia / Brahim Jaziri, sous réserve de titularité des droits. GPL-2.0-or-later (LICENSE). Aucun code du téléchargeur tiers embarqué.
Remerciements au téléchargeur de référence utilisé dans la première diffusion : Pedro Branco : https://github.com/ColdLabs/qgis-gem15-elevation
Données : This dataset is produced by Google. CC BY 4.0 : https://creativecommons.org/licenses/by/4.0/ ; https://developers.google.com/earth-engine/datasets/catalog/projects_climate-and-sustainability_assets_gem-15_v1_1
Global Mapper est un logiciel propriétaire externe de Blue Marble Geographics. Aucune affiliation ou approbation de Google, QGIS ou Blue Marble Geographics n'est revendiquée.

## Documentation et diffusion
Guides HTML FR/EN dans docs/, logos dans assets/. Le logo circulaire a été retenu par le porteur du projet ; l’icône est un extrait recadré. Les fichiers de marque ne constituent pas une déclaration de dépôt de marque.

## Vectorisation nDSM
Dans Zone et données, sélectionner le nDSM (ou fournir un nDSM local), puis cocher « Vectoriser le nDSM par classes de hauteur ». Les polygones regroupent les pixels de même classe partageant un bord (connexité 4). Le GeoPackage nDSM_classes.gpkg et son style nDSM_classes.qml sont enregistrés dans le dossier de résultats. Le style catégorisé reprend Geomapia Shader — Height, sans contour. En cas de réouverture, charger le QML si nécessaire. Les bornes inférieures sont incluses et les bornes supérieures exclues ; les valeurs négatives sont conservées et les NoData, NaN et infinis sont exclus. Aucun lissage ni suppression des petites entités. Le vecteur est ajouté à QGIS si le chargement est activé ; il est initialement masqué pour préserver le produit visible choisi. Le volume dépend de la fragmentation et peut dépasser celui du raster ; limite de 12 millions de pixels pour cette opération. Les rasters restent disponibles en cas d’annulation ou d’échec. Les classes de hauteur ne sont pas des types de végétation validés. 


## Dessiner la zone sur la carte
Choisir ce mode dans Zone et données, puis Polygone libre ou Rectangle. Cliquer sur Tracer sur la carte : la fenêtre se masque. Pour un polygone, ajouter les sommets par clic gauche, terminer par clic droit ou Entrée ; Retour arrière retire le dernier sommet. Pour un rectangle, cliquer sur deux coins opposés. Échap annule le tracé et conserve la zone précédente, si elle existe. La fenêtre revient automatiquement, avec superficie géodésique du polygone et estimation du rectangle englobant. Le contour exact est activé par défaut. Effacer le tracé permet de recommencer. Le tracé est temporaire et n’altère pas les couches existantes. Un changement de SCR pendant le dessin interrompt le tracé au prochain événement. Limite de 2 500 km² du rectangle englobant inchangée.

## Statistiques zonales nDSM
Les champs min_m et max_m sont les bornes de la classe, pas les extrema observés. h_min et h_max sont les extrema des pixels originaux du nDSM, h_moy leur moyenne arithmétique, h_std leur écart-type de population (0 pour un seul pixel) et nb_pixels leur nombre. surf_m2 et surf_ha indiquent la superficie des cellules vectorisées dans le SCR projeté (conversion des unités en mètres), ou la superficie ellipsoïdale WGS84 lorsque le SCR est géographique. Les classes et les couleurs ne changent pas. Les pixels NoData sont exclus. Le contrôle de concordance exige que chaque pixel valide corresponde à un polygone de sa classe et que les superficies de grille concordent. Les statistiques sont des estimations issues du nDSM, non des mesures directes de hauteur. La limite de 12 millions de pixels est conservée. Pour actualiser un ancien GeoPackage, relancer la vectorisation à partir du nDSM local, sans téléchargement.

## Mises à jour
À propos : bouton Rechercher les mises à jour et option de vérification automatique (désactivée par défaut sur profil neuf, au plus une tentative automatique par 24 h, même si GitHub est indisponible). Si activée, première tentative 15 secondes après chargement de l'extension, puis contrôle horaire du délai de 24 h. Le service interrogé est https://api.github.com/repos/geomapia/geomapia-terrain/releases/latest ; le dépôt et une release publique non préliminaire sont nécessaires. Aucun compte, identifiant, fichier ni emprise du projet n’est envoyé ; GitHub reçoit une requête HTTP avec son IP réseau et un User-Agent fixe. Désactiver l’option pour éviter les requêtes automatiques. La notification est non bloquante ; les détails proposent le téléchargement du ZIP dans le navigateur, le report et l’ignorance de cette version. Le bouton manuel reste utilisable et ignore le délai et le choix d’ignorer. Le ZIP doit être installé par l’utilisateur, après vérification de la compatibilité. Une release privée, absente ou une erreur de réseau ne sont pas interprétées comme une version à jour. Les versions préliminaires ne sont pas proposées par ce canal.

## Statistiques des rasters
L’option Statistiques des rasters, activée par défaut et indépendante de la vectorisation, génère `Statistiques_Geomapia.csv` (UTF-8, point-virgule) et `Statistiques_Geomapia.html` pour les produits disponibles. Synthèse, classes, histogrammes, quantiles et courbe hypsométrique DTM. Les NoData sont exclus des distributions. Quantiles exacts jusqu’à 13 millions de cellules ; au-delà, estimation par échantillonnage indiqué. La vectorisation conserve ses statistiques par polygone.

### Points remarquables et dénivellation
Les rapports statistiques indiquent la dénivellation totale (max–min des altitudes), les coordonnées des extrema des rasters et les dix maxima/minima locaux du DTM les plus élevés/bas. Les extrema locaux utilisent huit voisins valides et une comparaison stricte ; plateaux et bordures sont exclus. Les candidats ne constituent pas un inventaire vérifié de sommets. Les coordonnées sont celles des centres de cellules, avec longitude/latitude si la transformation WGS84 est disponible.

Le MNT distingue le point culminant, le point d’altitude minimale, les sommets topographiques locaux et les minima topographiques locaux. Le MNS distingue le point de surface le plus élevé et le point de surface le plus bas ; le nDSM, les points de hauteur relative maximale et minimale. Les extrema locaux restent des candidats détectés parmi huit voisins valides, sans mesure de proéminence.

### Cartographie des points remarquables

Cocher « Afficher les points remarquables dans QGIS » dans Cartographie : calcul des statistiques si nécessaire, export `Points_remarquables_DTM.geojson` (et DSM/nDSM selon les produits), styles QML et affichage du modèle visible au départ dans un groupe indépendant. Les points sont des centres de cellules, et les sommets locaux sont des candidats non vérifiés. Les points coïncidents d’un modèle sont regroupés ; les coordonnées WGS84 indisponibles sont signalées.
