# Geomapia Terrain — v1.0.0 (première version publique préparée)

Projet Geomapia : https://geomapia.tn. Conception scientifique et fonctionnelle : Brahim Jaziri / Geomapia. Extension QGIS autonome par rapport à Global Mapper. Non publiée dans le dépôt officiel.

## Installation
- QGIS 3.38 à 3.x, GDAL et NumPy fournis par QGIS.
- GEM-15 Elevation Downloader 0.2.0 activé pour télécharger ; inutile pour traiter les GeoTIFF locaux.
- Installer le ZIP Geomapia_Terrain_1.0.0_Public.zip via Extensions > Installer/Gérer les extensions > Installer depuis un ZIP. Remplacer la version précédente et redémarrer QGIS.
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
Emprise du canevas, couche polygonale ouverte (toutes les entités ou sélection), fichier vectoriel, rectangle WGS84, GeoTIFF locaux, dessin interactif. Les polygones peuvent être découpés au contour exact ou au rectangle englobant. Limite : 2 500 km² du rectangle. Pas de gestion de l'antiméridien. Les fichiers locaux Float32 monobandes sont réutilisés sans copie ; ne pas déplacer les sources. Ce mode ne calcule pas de produit manquant et ne découpe pas les fichiers locaux. Le volume estimé tient compte des produits et des ombrages, hors temporaires, compression et transfert réseau.

## Export et interopérabilité
Global Mapper est optionnel, désactivé par défaut. Cocher la rubrique dédiée pour générer .gms et .gmw. Les scripts définissent automatiquement Geomapia Shader (palette absolue Standard) et Geomapia Shader - Height (nDSM). Le mode adaptatif QGIS n’est pas transféré dans Global Mapper. Aucun shader personnel préalable n’est nécessaire. L'ouverture automatique .gmw reste expérimentale, peut remplacer le projet ouvert ou lancer une nouvelle instance. Sauvegarder avant. En cas de difficulté : File > Run Script > Run Script in the Context of the Main View, ouvrir le .gms.

## Test sans téléchargement
Sélectionner « GeoTIFF locaux / couches raster ouvertes », renseigner les chemins des DTM, DSM, nDSM déjà produits par la v0.1.1 (ou seulement DTM), choisir Standard, cocher le chargement QGIS et laisser l'export Global Mapper désactivé. Exécuter. Les nouvelles représentations sont ajoutées au projet ; désactiver les anciens groupes pour comparer. Sauvegarder le projet QGIS et conserver les fichiers sources et d'ombrage.

## Validation et limites
Le téléchargement polygonal, le chargement QGIS et le rendu v3 ont été validés par l'utilisateur en V2 sur plusieurs terrains. V3 a été testée visuellement sur le Chaâmbi pour le mode adaptatif ; le moteur est conservé. Le paquet public 1.0.0, issu de la version interne 1.3.1, doit encore être testé après installation. Les calculs de seuils adaptatifs sont testés hors QGIS. Contrôles de syntaxe et d'intégrité ZIP hors QGIS. Le journal d'extraction de 0.1.1 est conservé. Les NoData et éventuels paliers ne sont pas corrigés arbitrairement. Les zones tampons et les traductions de l’interface sont reportées. Pas de validation scientifique locale des hauteurs.

## Crédits et licences
Contributions originales : Geomapia / Brahim Jaziri, sous réserve de titularité des droits. GPL-2.0-or-later (LICENSE). Aucun code du téléchargeur tiers embarqué.
Acquisition : GEM-15 Elevation Downloader, Pedro Branco : https://github.com/ColdLabs/qgis-gem15-elevation
Données : This dataset is produced by Google. CC BY 4.0 : https://creativecommons.org/licenses/by/4.0/ ; https://developers.google.com/earth-engine/datasets/catalog/projects_climate-and-sustainability_assets_gem-15_v1_1
Global Mapper est un logiciel propriétaire externe de Blue Marble Geographics. Aucune affiliation ou approbation de Google, QGIS ou Blue Marble Geographics n'est revendiquée.

## Documentation et diffusion
Guides HTML FR/EN dans docs/, logos dans assets/. Le logo circulaire a été retenu par le porteur du projet ; l’icône est un extrait recadré. Les fichiers de marque ne constituent pas une déclaration de dépôt de marque. Le paquet est préparé avec les métadonnées de diffusion non expérimentale ; sa publication reste conditionnée au test d’installation et de régression. Avant soumission QGIS : renseigner l’adresse de maintenance, les URL de dépôt public et de suivi des anomalies et une page dédiée. Aucun de ces liens n’est inventé.

## Vectorisation nDSM
 Vectorisation facultative du nDSM  Dans Zone et données, sélectionner le nDSM (ou fournir un nDSM local), puis cocher « Vectoriser le nDSM par classes de hauteur ». Les polygones regroupent les pixels de même classe partageant un bord (connexité 4). Le GeoPackage nDSM_classes.gpkg et son style nDSM_classes.qml sont enregistrés dans le dossier de résultats. Le style catégorisé reprend Geomapia Shader — Height, sans contour. En cas de réouverture, charger le QML si nécessaire. Les bornes inférieures sont incluses et les bornes supérieures exclues ; les valeurs négatives sont conservées et les NoData, NaN et infinis sont exclus. Aucun lissage ni suppression des petites entités. Le vecteur est ajouté à QGIS si le chargement est activé ; il est initialement masqué pour préserver le produit visible choisi. Le volume dépend de la fragmentation et peut dépasser celui du raster ; limite de 12 millions de pixels pour cette opération. Les rasters restent disponibles en cas d’annulation ou d’échec. Les classes de hauteur ne sont pas des types de végétation validés. 
Tests hors QGIS : seuils, masques et aller-retour raster/vecteur sur données synthétiques via Rasterio/GDAL ; le chemin PyQGIS/GDAL Python de production reste à tester dans QGIS.

## Dessiner la zone sur la carte
Choisir ce mode dans Zone et données, puis Polygone libre ou Rectangle. Cliquer sur Tracer sur la carte : la fenêtre se masque. Pour un polygone, ajouter les sommets par clic gauche, terminer par clic droit ou Entrée ; Retour arrière retire le dernier sommet. Pour un rectangle, cliquer sur deux coins opposés. Échap annule le tracé et conserve la zone précédente, si elle existe. La fenêtre revient automatiquement, avec superficie géodésique du polygone et estimation du rectangle englobant. Le contour exact est activé par défaut. Effacer le tracé permet de recommencer. Le tracé est temporaire et n’altère pas les couches existantes. Un changement de SCR pendant le dessin interrompt le tracé au prochain événement. Limite de 2 500 km² du rectangle englobant inchangée. Le dessin et la gestion de la fenêtre doivent être testés dans QGIS avant publication.

## Statistiques zonales nDSM
Les champs min_m et max_m sont les bornes de la classe, pas les extrema observés. h_min et h_max sont les extrema des pixels originaux du nDSM, h_moy leur moyenne arithmétique, h_std leur écart-type de population (0 pour un seul pixel) et nb_pixels leur nombre. surf_m2 et surf_ha indiquent la superficie des cellules vectorisées dans le SCR projeté (conversion des unités en mètres), ou la superficie ellipsoïdale WGS84 lorsque le SCR est géographique. Les classes et les couleurs ne changent pas. Les pixels NoData sont exclus. Le contrôle de concordance exige que chaque pixel valide corresponde à un polygone de sa classe et que les superficies de grille concordent. Les statistiques sont des estimations issues du nDSM, non des mesures directes de hauteur. La limite de 12 millions de pixels est conservée. Pour actualiser un ancien GeoPackage, relancer la vectorisation à partir du nDSM local, sans téléchargement.

## Mises à jour
À propos : bouton Rechercher les mises à jour et option de vérification automatique (activée par défaut, au plus une tentative automatique par 24 h, même si GitHub est indisponible). Première tentative 15 secondes après chargement de l'extension, puis contrôle horaire du délai de 24 h. Le service interrogé est https://api.github.com/repos/geomapia/geomapia-terrain/releases/latest ; le dépôt et une release publique non préliminaire sont nécessaires. Aucun compte, identifiant, fichier ni emprise du projet n’est envoyé ; GitHub reçoit une requête HTTP avec son IP réseau et un User-Agent fixe. Désactiver l’option pour éviter les requêtes automatiques. La notification est non bloquante ; les détails proposent le téléchargement du ZIP dans le navigateur, le report et l’ignorance de cette version. Le bouton manuel reste utilisable et ignore le délai et le choix d’ignorer. Le ZIP doit être installé par l’utilisateur, après vérification de la compatibilité. Une release privée, absente ou une erreur de réseau ne sont pas interprétées comme une version à jour. Les versions préliminaires ne sont pas proposées par ce canal. Le dépôt personnalisé QGIS peut aussi être ajouté manuellement une fois publié : https://geomapia.tn/plugins/plugins.xml (adresse prévue, non active à ce stade). Voir le kit de publication. Ne pas activer ce dépôt avant sa mise en ligne.
