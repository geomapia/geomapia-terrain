# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Geomapia Terrain 1.1.0."""
import os
import traceback
import shutil
from pathlib import Path
from datetime import datetime
from qgis.PyQt.QtCore import Qt, QSettings, QUrl, QCoreApplication, QProcess
from qgis.PyQt.QtGui import QIcon, QColor, QDesktopServices, QPixmap
from qgis.PyQt.QtWidgets import (QAction, QDialog, QVBoxLayout, QFormLayout, QHBoxLayout,
    QLabel, QComboBox, QCheckBox, QLineEdit, QPushButton, QFileDialog, QMessageBox,
    QStackedWidget, QWidget, QProgressDialog, QGroupBox, QTabWidget)
from qgis.core import (QgsProject, QgsVectorLayer, QgsRasterLayer,
    QgsWkbTypes, QgsFeature, QgsGeometry, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
    QgsRectangle, QgsDistanceArea,
    QgsProviderRegistry, QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer,
    QgsMapLayerLegendUtils, QgsFeatureRequest)
from osgeo import gdal
from .bridge import ROLES, ensure_float, check_grids, write_gms, SHADER_RELIEF
from .acquisition import acquire, REVISION
from .relief import build_relief
from .height_classes import THRESHOLDS, COLORS, LABELS
from .vector_height import polygonize_height
from .raster_report import write_reports
from .point_layers import export_points, load_points
from .draw_aoi import DrawAOI, make_band
from .updates import UpdateChecker, installed_version

SET = 'GeomapiaTerrain/'
DATA = 'https://developers.google.com/earth-engine/datasets/catalog/projects_climate-and-sustainability_assets_gem-15_v1_1'



def is_polygon(layer):
    return isinstance(layer, QgsVectorLayer) and layer.isValid() and layer.geometryType() == QgsWkbTypes.PolygonGeometry



def set_height_style(layer):
    # QGIS discrete ramp uses upper bounds. Float32 predecessor via numpy.
    import numpy as np
    thresholds = THRESHOLDS
    upper = [float(np.nextafter(np.float32(x), np.float32(-np.inf))) for x in thresholds] + [float('inf')]
    colors = COLORS
    labels = LABELS
    ramp = QgsColorRampShader()
    ramp.setColorRampType(QgsColorRampShader.Discrete)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(v,QColor(c),n) for v,c,n in zip(upper,colors,labels)])
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(ramp)
    layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(),1,shader))
    layer.triggerRepaint()


class GeomapiaTerrain:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None
        self.updater = None
    def initGui(self):
        self.action = QAction(QIcon(str(Path(__file__).with_name('icon.png'))), 'Geomapia Terrain', self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addPluginToRasterMenu('&Geomapia Terrain', self.action)
        self.iface.addToolBarIcon(self.action)
        self.updater = UpdateChecker(self.iface)
    def unload(self):
        if self.updater is not None:
            self.updater.stop()
            self.updater.deleteLater()
            self.updater = None
        if self.dialog is not None:
            self.dialog.cleanup_draw()
            self.dialog.close()
            self.dialog = None
        if self.action:
            self.iface.removePluginRasterMenu('&Geomapia Terrain', self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
    def run(self):
        if self.dialog is None:
            self.dialog = TerrainDialog(self.iface, self.updater)
            self.dialog.setAttribute(Qt.WA_DeleteOnClose)
            self.dialog.finished.connect(self._dialog_finished)
        if self.dialog.draw_tool is not None:
            return
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def _dialog_finished(self, result):
        if self.dialog is not None:
            self.dialog.cleanup_draw()
            self.dialog = None


class TerrainDialog(QDialog):
    def __init__(self, iface, updater):
        super().__init__(iface.mainWindow())
        self.iface = iface
        self.settings = QSettings()
        self.setModal(False)
        self.busy = False
        self.draw_tool = None
        self.previous_tool = None
        self.draw_geometry = None
        self.draw_crs = None
        self.draw_preview = None
        self.draw_notice = None
        self.setWindowTitle('Geomapia Terrain '+installed_version()+'')
        self.setMinimumWidth(690)
        self.setWindowIcon(QIcon(str(Path(__file__).with_name('icon.png'))))
        root = QVBoxLayout(self)
        head = QLabel('<h2>Geomapia Terrain</h2>Acquisition · relief · hauteurs relatives · <a href="https://geomapia.tn">geomapia.tn</a>')
        head.setOpenExternalLinks(True)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(str(Path(__file__).parent / 'assets' / 'logo_interface.png')).scaled(82,82,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        header.addWidget(logo)
        header.addWidget(head,1)
        root.addLayout(header)
        self.tabs = QTabWidget(); root.addWidget(self.tabs)
        zone_tab=QWidget(); form=QFormLayout(zone_tab); self.tabs.addTab(zone_tab,'1. Zone et données')
        self.mode = QComboBox()
        self.mode.addItems(['Emprise actuelle de QGIS','Polygone déjà ouvert','Importer un fichier polygonal','Coordonnées : rectangle WGS84','GeoTIFF locaux / couches raster ouvertes','Dessiner la zone sur la carte'])
        form.addRow('Zone / source',self.mode)
        self.pages = QStackedWidget()
        form.addRow(self.pages)
        self.pages.addWidget(QLabel('Utilise l’emprise visible au moment du lancement.'))
        page, f = self.page()
        self.layer = QComboBox()
        for l in QgsProject.instance().mapLayers().values():
            if is_polygon(l):
                self.layer.addItem(l.name(), l.id())
        active = iface.activeLayer()
        if active:
            idx = self.layer.findData(active.id())
            if idx >= 0: self.layer.setCurrentIndex(idx)
        self.selected = QCheckBox('Uniquement les entités sélectionnées')
        self.exact = QCheckBox('Découper au contour exact'); self.exact.setChecked(True)
        f.addRow('Couche',self.layer); f.addRow(self.selected); f.addRow(self.exact)
        page, f = self.page()
        self.vector_path = QLineEdit(); f.addRow('Fichier',self.browse_row(self.vector_path,'vector'))
        self.file_exact = QCheckBox('Découper au contour exact'); self.file_exact.setChecked(True); f.addRow(self.file_exact)
        page, f = self.page()
        self.coords = QLineEdit(); self.coords.setPlaceholderText('9.80, 9.95, 37.15, 37.25')
        f.addRow('Ouest, Est, Sud, Nord',self.coords)
        page, f = self.page()
        self.local = {}
        for r in ROLES:
            cb = QComboBox(); cb.setEditable(True); cb.addItem('')
            for l in QgsProject.instance().mapLayers().values():
                if isinstance(l,QgsRasterLayer) and Path(l.source()).is_file(): cb.addItem(l.source())
            b = QPushButton('Parcourir…')
            b.clicked.connect(lambda checked=False,c=cb: self.pick_raster(c))
            w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0,0,0,0); h.addWidget(cb,1); h.addWidget(b)
            f.addRow(r,w); self.local[r]=cb
        page, f = self.page()
        self.draw_shape = QComboBox()
        self.draw_shape.addItem('Polygone libre', 'polygon')
        self.draw_shape.addItem('Rectangle (deux coins)', 'rectangle')
        f.addRow('Forme', self.draw_shape)
        draw_buttons = QWidget(); draw_layout = QHBoxLayout(draw_buttons)
        draw_layout.setContentsMargins(0,0,0,0)
        draw_button = QPushButton('Tracer sur la carte…')
        draw_button.clicked.connect(self.start_draw)
        clear_button = QPushButton('Effacer le tracé')
        clear_button.clicked.connect(self.clear_draw)
        draw_layout.addWidget(draw_button, 1); draw_layout.addWidget(clear_button)
        f.addRow(draw_buttons)
        self.draw_summary = QLabel('Aucune zone tracée.'); self.draw_summary.setWordWrap(True)
        f.addRow(self.draw_summary)
        self.draw_exact = QCheckBox('Découper au contour exact'); self.draw_exact.setChecked(True)
        f.addRow(self.draw_exact)
        self.mode.currentIndexChanged.connect(self.pages.setCurrentIndex)
        self.mode.currentIndexChanged.connect(self.update_draw_preview)
        self.iface.mapCanvas().destinationCrsChanged.connect(self.update_draw_preview)
        self.products = {}
        w=QWidget(); h=QHBoxLayout(w); h.setContentsMargins(0,0,0,0)
        for r in ROLES:
            cb=QCheckBox({'DTM':'DTM — Terrain','DSM':'DSM — Surface','nDSM':'nDSM — Hauteurs'}[r]); cb.setChecked(True); self.products[r]=cb; h.addWidget(cb)
        form.addRow('Produits',w)
        self.vectorize=QCheckBox('Vectoriser le nDSM par classes de hauteur (GeoPackage + QML + statistiques)')
        self.vectorize.setToolTip('Conserve les classes et couleurs Geomapia Shader — Height. NoData exclus ; sans lissage. Statistiques réelles des pixels par polygone : min, max, moyenne, écart-type, nombre de pixels et superficies. Les statistiques générales CSV/HTML sont indépendantes de cette option. Le volume dépend de la fragmentation.')
        form.addRow(self.vectorize)
        self.raster_stats=QCheckBox('Statistiques des rasters (CSV + rapport HTML)'); self.raster_stats.setChecked(True)
        self.raster_stats.setToolTip('Calcule les statistiques des produits sélectionnés, sans vectorisation : couverture, distribution, classes, quantiles et courbe hypsométrique du DTM.')
        form.addRow(self.raster_stats)
        self.vector_note=QLabel('Option indépendante de Global Mapper. Le volume du vecteur est variable.')
        self.vector_note.setWordWrap(True); form.addRow(self.vector_note)
        def update_vector_option(*args):
            allowed=bool(self.local['nDSM'].currentText().strip()) if self.mode.currentIndex()==4 else self.products['nDSM'].isChecked()
            self.vectorize.setEnabled(allowed)
            if not allowed: self.vectorize.setChecked(False)
        self.mode.currentIndexChanged.connect(update_vector_option)
        self.products['nDSM'].toggled.connect(update_vector_option)
        self.local['nDSM'].editTextChanged.connect(update_vector_option)
        update_vector_option()
        self.folder=QLineEdit(self.settings.value(SET+'folder',str(Path.home()),type=str)); form.addRow('Dossier de sortie',self.browse_row(self.folder,'folder'))
        carto_tab=QWidget(); form=QFormLayout(carto_tab); self.tabs.addTab(carto_tab,'2. Cartographie')
        self.style=QComboBox(); self.style.addItem('Geomapia Shader — Standard','standard'); self.style.addItem('Geomapia Shader — Contrast','contrast'); self.style.addItem('Sans ombrage / niveaux de gris','raw')
        ix=self.style.findData(self.settings.value(SET+'qgis_style','standard',type=str)); self.style.setCurrentIndex(max(0,ix))
        form.addRow('Geomapia Shader (DTM / DSM)',self.style)
        self.palette_mode=QComboBox()
        self.palette_mode.addItem('Adaptive — contraste local','adaptive')
        self.palette_mode.addItem('Absolute — altitudes fixes','absolute')
        self.palette_mode.setCurrentIndex(max(0,self.palette_mode.findData(self.settings.value(SET+'palette_mode','adaptive',type=str))))
        form.addRow('Mode hypsométrique',self.palette_mode)
        height_note=QLabel('nDSM : Geomapia Shader — Height (classes fixes).')
        form.addRow(height_note)
        self.palette_note=QLabel(); self.palette_note.setWordWrap(True); form.addRow(self.palette_note)
        def update_palette_note():
            raw=self.style.currentData()=='raw'
            self.palette_mode.setEnabled(not raw)
            self.palette_note.setText('Sans palette ni ombrage.' if raw else
                ('Couleurs étirées entre les altitudes réelles de chaque raster. Les couleurs ne sont pas comparables entre zones ou entre DTM et DSM.'
                 if self.palette_mode.currentData()=='adaptive' else
                 'Une même altitude conserve sa couleur pour un même style, quelle que soit la zone. Recommandé pour les atlas.'))
        self.palette_mode.currentIndexChanged.connect(update_palette_note)
        self.style.currentIndexChanged.connect(update_palette_note); update_palette_note()
        self.visible=QComboBox(); self.visible.addItems(list(ROLES)); form.addRow('Produit visible au départ',self.visible)
        self.load_qgis=QCheckBox('Charger les rasters dans QGIS'); self.load_qgis.setChecked(True); form.addRow(self.load_qgis)
        self.show_points=QCheckBox('Afficher les points remarquables dans QGIS')
        self.show_points.setChecked(False)
        self.show_points.setToolTip('Localise le point culminant, le point d’altitude minimale, les sommets et minima topographiques locaux du DTM, ainsi que les points extrêmes du DSM et du nDSM. Génère des couches GeoJSON et active le calcul des statistiques si nécessaire. Le modèle visible au départ est affiché ; les autres couches restent disponibles.')
        form.addRow(self.show_points)
        export_tab=QWidget(); export_layout=QVBoxLayout(export_tab); self.tabs.addTab(export_tab,'3. Export facultatif')
        self.export=QGroupBox('Export et interopérabilité — Global Mapper (facultatif)')
        self.export.setCheckable(True); self.export.setChecked(False)
        export_form=QFormLayout(self.export); export_layout.addWidget(self.export); export_layout.addStretch()
        self.relief=QLineEdit(SHADER_RELIEF); self.relief.setReadOnly(True); export_form.addRow('Shader relief',self.relief)
        shader_note=QLabel('Palette absolue Geomapia intégrée aux scripts ; aucune installation préalable de shader.'); shader_note.setWordWrap(True); export_form.addRow(shader_note)
        self.launch=QCheckBox('Ouvrir le projet .gmw (expérimental)'); export_form.addRow(self.launch)
        known_exe=Path(r'C:\Program Files\GlobalMapper22.0_64bit\global_mapper22.0.exe')
        saved_exe=self.settings.value(SET+'exe','',type=str)
        self.exe=QLineEdit(saved_exe or (str(known_exe) if known_exe.is_file() else '')); self.exe.setPlaceholderText('Facultatif : association Windows .gmw')
        export_form.addRow('Global Mapper.exe',self.browse_row(self.exe,'exe'))
        self.status=QLabel('GEM-15 v1.1 · Limite : 2 500 km² par rectangle englobant.'); self.status.setWordWrap(True); root.addWidget(self.status)
        info_tab=QWidget(); info_layout=QVBoxLayout(info_tab); self.tabs.addTab(info_tab,'4. À propos')
        note=QLabel('Geomapia Terrain v'+installed_version()+'<br>Conception scientifique et fonctionnelle : <a href="https://brahimjaziri.jimdofree.com/">Brahim Jaziri</a> / <a href="https://geomapia.tn/">Geomapia</a>.<br>Bibliothèque de styles : Geomapia Shader.<br>Licence du code : GPL-2.0-or-later.<br>Acquisition directe GEM-15 (STAC / COG / GDAL), sans extension tierce.<br>Moteur GEM-15 : '+REVISION+'.<br>Données : <a href="'+DATA+'">Google GEM-15</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.<br>This dataset is produced by Google.<br>Les hauteurs relatives ne constituent pas une mesure validée de la végétation.<br>Global Mapper est facultatif ; sauvegarder sa session avant une ouverture automatique.')
        note.setWordWrap(True); note.setOpenExternalLinks(True); info_layout.addWidget(note)
        for label, filename in [('Guide d’utilisation (FR)', 'Guide_FR.html'), ('User guide (EN)', 'Guide_EN.html')]:
            guide = QPushButton(label)
            guide.clicked.connect(lambda checked=False, name=filename: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(__file__).parent / 'docs' / name))))
            info_layout.addWidget(guide)
        updates_box=QGroupBox('Mises à jour Geomapia Terrain')
        updates_layout=QVBoxLayout(updates_box)
        auto_update=QCheckBox('Vérifier automatiquement les mises à jour (une fois par jour)')
        auto_update.setChecked(updater.enabled())
        auto_update.toggled.connect(updater.set_enabled)
        updates_layout.addWidget(auto_update)
        check_update=QPushButton('Rechercher les mises à jour')
        check_update.clicked.connect(lambda checked=False: updater.check(manual=True))
        updates_layout.addWidget(check_update)
        update_note=QLabel('Vérification via GitHub Releases, sans compte. Aucun envoi de données de projet ; aucune installation automatique. Dépôt public requis.')
        update_note.setWordWrap(True); updates_layout.addWidget(update_note)
        info_layout.addWidget(updates_box)
        info_layout.addStretch()
        h=QHBoxLayout(); root.addLayout(h)
        self.estimate_button=QPushButton('Estimer le volume'); self.estimate_button.clicked.connect(self.estimate); h.addWidget(self.estimate_button)
        self.go=QPushButton('Exécuter'); self.go.clicked.connect(self.execute); h.addWidget(self.go)
        self.close_button=QPushButton('Fermer'); self.close_button.clicked.connect(self.reject); h.addWidget(self.close_button)
        self.mode.currentIndexChanged.connect(lambda i: [c.setEnabled(i!=4) for c in self.products.values()])


        # Aide contextuelle : survol de l’onglet ou clic sur le bouton d’aide.
        self.add_tab_help(zone_tab, 'Zone et données',
            'Utilité : acquérir les modèles GEM-15 à 15 m ou exploiter des GeoTIFF locaux.',
            '1. Choisir une emprise, une couche polygonale, un fichier, des coordonnées WGS84 ou un tracé sur la carte. En mode local, renseigner les rasters existants.\n'
            '2. En ligne, cocher les produits souhaités : DTM (terrain), DSM (surface), nDSM (différence DSM − DTM). Activer le découpage exact si disponible.\n'
            '3. Les statistiques CSV/HTML des rasters sont activées par défaut, sans vectorisation. Facultatif : vectoriser le nDSM avec statistiques zonales. Choisir le dossier de sortie.\n'
            '4. Estimer le volume, régler la cartographie si nécessaire, puis cliquer sur Exécuter. Limite en ligne : 2 500 km² par rectangle englobant. Internet requis pour GEM-15.')
        self.add_tab_help(carto_tab, 'Cartographie',
            'Utilité : définir le rendu du relief et des hauteurs relatives dans QGIS.',
            '1. Choisir Geomapia Shader Standard, Contrast ou le rendu en gris sans ombrage.\n'
            '2. Adaptive : contraste local propre à chaque raster. Absolute : couleurs fixes pour comparer les altitudes entre cartes de même style.\n'
            '3. Le nDSM utilise les classes fixes Geomapia Shader Height. Choisir le produit visible au départ et cocher le chargement dans QGIS.\n'
            '4. Facultatif : cocher Afficher les points remarquables dans QGIS pour localiser les points remarquables du relief (point culminant, point d’altitude minimale, sommets et minima topographiques locaux) et les points extrêmes du DSM/nDSM. Les statistiques sont alors calculées même si leur option est décochée.\n'
            '5. Cliquer sur Exécuter après avoir défini la zone et les données. Les styles ne modifient pas les valeurs altimétriques sources.')
        self.add_tab_help(export_tab, 'Export facultatif',
            'Utilité : préparer des scripts et espaces de travail pour Global Mapper, en complément de QGIS.',
            '1. Cocher le groupe Export et interopérabilité uniquement si nécessaire.\n'
            '2. Le shader relief est intégré aux scripts .gms ; aucune installation préalable de shader. Dans Global Mapper, utiliser File > Run Script > Main View.\n'
            '3. Facultatif : cocher l’ouverture du projet .gmw (expérimental) et indiquer le chemin de Global Mapper.exe si nécessaire. Sauvegarder sa session avant ouverture.\n'
            '4. Cliquer sur Exécuter. Laisser l’export décoché pour travailler uniquement dans QGIS.')
        self.add_tab_help(info_tab, 'À propos',
            'Utilité : consulter les auteurs, les sources, les licences, la documentation et les mises à jour.',
            '1. Cliquer sur Brahim Jaziri ou Geomapia pour ouvrir leur site.\n'
            '2. Ouvrir le guide français ou anglais pour les instructions détaillées.\n'
            '3. Rechercher les mises à jour manuellement ou activer la vérification quotidienne via GitHub. Aucune installation automatique.\n'
            '4. Consulter les limites scientifiques : le nDSM représente une différence d’altitude, pas une hauteur de végétation validée.')

    def add_tab_help(self, tab, title, purpose, instructions):
        """Aide au survol et consultable à la demande, sans traitement."""
        content = purpose + '\n\nUtilisation :\n' + instructions
        index = self.tabs.indexOf(tab)
        self.tabs.setTabToolTip(index, content)
        button = QPushButton('ⓘ  Utilité et utilisation')
        button.setToolTip(content)
        button.setAccessibleName('Aide — ' + title)
        button.clicked.connect(lambda checked=False: QMessageBox.information(
            self, 'Geomapia Terrain — ' + title, content))
        layout = tab.layout()
        if isinstance(layout, QFormLayout):
            layout.insertRow(0, button)
        else:
            layout.insertWidget(0, button)

    def update_draw_preview(self, *args):
        if self.draw_tool is not None or self.busy: return
        if self.draw_preview is not None:
            self.iface.mapCanvas().scene().removeItem(self.draw_preview)
            self.draw_preview = None
        if self.mode.currentIndex()==5 and self.draw_geometry is not None:
            self.draw_preview = make_band(self.iface.mapCanvas())
            self.draw_preview.setToGeometry(self.draw_geometry, self.draw_crs)

    def clear_draw(self):
        self.draw_geometry = None
        self.draw_crs = None
        self.draw_summary.setText('Aucune zone tracée.')
        self.update_draw_preview()

    def start_draw(self):
        if self.busy or self.draw_tool is not None:
            return
        canvas = self.iface.mapCanvas()
        if not canvas.mapSettings().destinationCrs().isValid():
            QMessageBox.warning(self, 'Geomapia Terrain', 'Choisir un SCR valide dans QGIS.')
            return
        if self.draw_preview is not None:
            canvas.scene().removeItem(self.draw_preview)
            self.draw_preview = None
        shape = self.draw_shape.currentData()
        self.previous_tool = canvas.mapTool()
        self.draw_tool = DrawAOI(canvas, shape)
        self.draw_tool.completed.connect(self.accept_draw)
        self.draw_tool.canceled.connect(self.cancel_draw)
        self.draw_tool.notice.connect(lambda message: self.iface.messageBar().pushWarning('Geomapia Terrain',message))
        instructions = ('Clic gauche : sommets ; clic droit ou Entrée : terminer. Retour arrière : retirer un sommet. Échap : annuler.'
                        if shape=='polygon' else 'Deux clics gauches : coins opposés du rectangle. Échap ou clic droit : annuler.')
        bar = self.iface.messageBar()
        self.draw_notice = bar.createMessage('Geomapia Terrain', instructions)
        bar.pushWidget(self.draw_notice)
        self.hide()
        canvas.setMapTool(self.draw_tool)
        canvas.setFocus()

    def cleanup_draw(self):
        canvas = self.iface.mapCanvas()
        tool, previous = self.draw_tool, self.previous_tool
        self.draw_tool = None; self.previous_tool = None
        if tool is not None:
            tool.done = True
            try:
                tool.completed.disconnect(self.accept_draw)
                tool.canceled.disconnect(self.cancel_draw)
            except (TypeError, RuntimeError):
                pass
            if canvas.mapTool() == tool:
                try:
                    if previous is not None: canvas.setMapTool(previous)
                    else: canvas.unsetMapTool(tool)
                except RuntimeError:
                    canvas.unsetMapTool(tool)
            tool.dispose()
            tool.deleteLater()
        if self.draw_notice is not None:
            try: self.iface.messageBar().popWidget(self.draw_notice)
            except RuntimeError: pass
            self.draw_notice = None
        if self.draw_preview is not None:
            canvas.scene().removeItem(self.draw_preview)
            self.draw_preview = None

    def return_from_draw(self):
        self.cleanup_draw()
        self.update_draw_preview()
        self.show(); self.raise_(); self.activateWindow()

    def accept_draw(self, geometry, crs):
        if self.draw_tool is None: return
        self.draw_geometry = QgsGeometry(geometry)
        self.draw_crs = QgsCoordinateReferenceSystem(crs)
        measure = QgsDistanceArea()
        measure.setSourceCrs(crs, QgsProject.instance().transformContext())
        measure.setEllipsoid('WGS84')
        try:
            area = abs(measure.measureArea(geometry))/1e6
            self.draw_summary.setText(f'Zone tracée : {area:.2f} km² · {crs.authid() or crs.description()}')
        except Exception:
            self.draw_summary.setText('Zone tracée. Vérifier l’estimation géographique.')
        self.return_from_draw()
        self.estimate()

    def cancel_draw(self):
        if self.draw_tool is None: return
        self.return_from_draw()
        self.status.setText('Tracé annulé. La zone précédente est conservée si elle existe.')

    def reject(self):
        if self.busy: return
        self.cleanup_draw()
        super().reject()

    def closeEvent(self, event):
        if self.busy:
            event.ignore(); return
        self.cleanup_draw()
        super().closeEvent(event)

    def page(self):
        w=QWidget(); f=QFormLayout(w); f.setContentsMargins(0,0,0,0); self.pages.addWidget(w); return w,f
    def browse_row(self,line,kind):
        w=QWidget(); h=QHBoxLayout(w); h.setContentsMargins(0,0,0,0); h.addWidget(line,1)
        b=QPushButton('Parcourir…'); h.addWidget(b)
        def browse():
            if kind=='folder': p=QFileDialog.getExistingDirectory(self,'Dossier',line.text())
            else:
                filt={'vector':'Vecteurs (*.shp *.geojson *.json *.gpkg *.kml *.kmz);;Tous (*)','exe':'Exécutable (*.exe)'}[kind]
                p,_=QFileDialog.getOpenFileName(self,'Sélectionner',line.text(),filt)
            if p: line.setText(p)
        b.clicked.connect(browse); return w
    def pick_raster(self,cb):
        p,_=QFileDialog.getOpenFileName(self,'GeoTIFF',self.folder.text(),'GeoTIFF (*.tif *.tiff)')
        if p: cb.setEditText(p)
    def roles(self):
        if self.mode.currentIndex()==4: return [r for r in ROLES if self.local[r].currentText().strip()]
        return [r for r in ROLES if self.products[r].isChecked()]

    def polygon_file(self):
        p=self.vector_path.text().strip()
        if not Path(p).is_file(): raise RuntimeError('Choisir un fichier vectoriel existant.')
        details=[d for d in QgsProviderRegistry.instance().querySublayers(p) if QgsWkbTypes.geometryType(d.wkbType())==QgsWkbTypes.PolygonGeometry]
        if len(details)>1:
            from qgis.PyQt.QtWidgets import QInputDialog
            names=[f'{i+1} — {d.name()}' for i,d in enumerate(details)]
            item,ok=QInputDialog.getItem(self,'Sous-couche','Choisir la couche polygonale',names,0,False)
            if not ok: raise RuntimeError('Sélection annulée.')
            d=details[names.index(item)]; l=QgsVectorLayer(d.uri(),d.name(),d.providerKey())
        elif details:
            d=details[0]; l=QgsVectorLayer(d.uri(),d.name(),d.providerKey())
        else: l=QgsVectorLayer(p,Path(p).stem,'ogr')
        if not is_polygon(l): raise RuntimeError('Le fichier ne contient pas de couche polygonale lisible.')
        return l

    def zone(self):
        mode=self.mode.currentIndex(); project=QgsProject.instance()
        wgs=QgsCoordinateReferenceSystem('EPSG:4326')
        poly=None
        if mode==0:
            canvas=self.iface.mapCanvas(); rect=canvas.extent(); crs=canvas.mapSettings().destinationCrs()
        elif mode==3:
            try: west,east,south,north=map(float,self.coords.text().split(','))
            except ValueError: raise RuntimeError('Saisir quatre nombres : Ouest, Est, Sud, Nord.')
            if not (-180<=west<east<=180 and -60<=south<north<=84): raise RuntimeError('Coordonnées invalides ou hors couverture latitudinale GEM-15.')
            rect=QgsRectangle(west,south,east,north); crs=wgs
        elif mode==5:
            if self.draw_geometry is None or self.draw_crs is None:
                raise RuntimeError('Tracer d’abord la zone sur la carte.')
            crs=self.draw_crs
            geom=QgsGeometry(self.draw_geometry)
            if geom.isEmpty() or not geom.isGeosValid():
                raise RuntimeError('Le tracé est invalide. Dessiner une nouvelle zone.')
            rect=geom.boundingBox()
            if self.draw_exact.isChecked():
                poly=QgsVectorLayer('MultiPolygon','Geomapia_AOI','memory'); poly.setCrs(crs)
                geom.convertToMultiType(); feat=QgsFeature(); feat.setGeometry(geom)
                ok,_=poly.dataProvider().addFeatures([feat])
                if not ok: raise RuntimeError('Impossible de préparer le polygone tracé.')
                poly.updateExtents()
        elif mode in (1,2):
            layer=project.mapLayer(self.layer.currentData()) if mode==1 else self.polygon_file()
            if not is_polygon(layer) or not layer.crs().isValid(): raise RuntimeError('Choisir une couche polygonale avec un SCR valide.')
            selected=mode==1 and self.selected.isChecked()
            if selected and not layer.selectedFeatureCount(): raise RuntimeError('Aucune entité sélectionnée.')
            features=layer.getSelectedFeatures() if selected else layer.getFeatures()
            crs=layer.crs(); poly=QgsVectorLayer('MultiPolygon','Geomapia_AOI','memory'); poly.setCrs(crs)
            provider=poly.dataProvider(); count=0
            for feat in features:
                g=QgsGeometry(feat.geometry())
                if g.isEmpty(): continue
                if not g.isGeosValid(): g=g.makeValid()
                if g.isEmpty() or g.type()!=QgsWkbTypes.PolygonGeometry:
                    raise RuntimeError('Une géométrie invalide ne peut pas être réparée automatiquement. Utiliser Corriger les géométries.')
                g.convertToMultiType(); new=QgsFeature(); new.setGeometry(g)
                ok,_=provider.addFeatures([new])
                if not ok: raise RuntimeError('Impossible de préparer la géométrie.')
                count+=1
            if not count: raise RuntimeError('Couche polygonale vide.')
            poly.updateExtents(); rect=poly.extent()
            if not (self.exact.isChecked() if mode==1 else self.file_exact.isChecked()): poly=None
        else: return None,None,None,0
        if not crs.isValid() or rect.isEmpty(): raise RuntimeError('Emprise ou SCR invalide.')
        # Emprise WGS84 pour la recherche des tuiles STAC.
        transform=QgsCoordinateTransform(crs,wgs,project)
        rect=transform.transformBoundingBox(rect)
        if rect.width()>180 or rect.yMinimum() < -60 or rect.yMaximum()>84: raise RuntimeError('Emprise hors limites prises en charge (antiméridien ou latitude).')
        # Estimation géodésique du rectangle, pas de la surface du polygone.
        measure=QgsDistanceArea(); measure.setSourceCrs(wgs,project.transformContext()); measure.setEllipsoid('WGS84')
        area=abs(measure.measureArea(QgsGeometry.fromRect(rect)))/1e6
        return rect,wgs,poly,area

    def estimated_volume(self, area, roles):
        # Float32 + un octet par pixel d'ombrage DTM/DSM, hors temporaires.
        shades=sum(r in ('DTM','DSM') for r in roles) if self.load_qgis.isChecked() and self.style.currentData()!='raw' else 0
        return area*(4*len(roles)+shades)/225

    def estimate(self):
        try:
            roles=self.roles()
            if self.mode.currentIndex()==4:
                self.status.setText('Mode local : aucun téléchargement. Les rasters Float32 monobandes sont réutilisés ; les ombrages sont créés si demandés.'); return
            _,_,_,area=self.zone(); volume=self.estimated_volume(area,roles)
            self.status.setText(f'Rectangle : {area:,.1f} km² | {len(roles)} produit(s) | ≈ {volume:,.1f} Mo bruts (hors temporaires et vecteur).')
        except Exception as exc: QMessageBox.warning(self,'Geomapia Terrain',str(exc))

    def execute(self):
        if self.busy: return
        self.busy=True
        self.go.setEnabled(False); self.tabs.setEnabled(False)
        self.estimate_button.setEnabled(False); self.close_button.setEnabled(False)
        if self.draw_preview is not None: self.draw_preview.hide()
        self.job_folder=None
        try:
            self.run_job()
        except Exception as exc:
            traceback.print_exc()
            details=str(exc)
            if self.job_folder is not None:
                try:
                    journal=self.job_folder/'Journal_extraction.txt'
                    with journal.open('a',encoding='utf-8') as out:
                        out.write('\nErreur :\n'+traceback.format_exc()+'\n')
                    details+='\n\nJournal : '+str(journal)
                except Exception:
                    traceback.print_exc()
            QMessageBox.critical(self,'Geomapia Terrain',details)
        finally:
            self.busy=False
            self.go.setEnabled(True); self.tabs.setEnabled(True)
            self.estimate_button.setEnabled(True); self.close_button.setEnabled(True)

    def run_job(self):
        # Restore the error policy of the surrounding QGIS session.
        previous = gdal.GetUseExceptions()
        try:
            if not previous:
                gdal.UseExceptions()
            return self._process_job()
        finally:
            if not previous:
                gdal.DontUseExceptions()

    def _process_job(self):
        roles=self.roles()
        if not roles: raise RuntimeError('Choisir au moins un produit ou raster.')
        if not self.folder.text().strip(): raise RuntimeError('Choisir un dossier de destination existant.')
        base=Path(self.folder.text().strip()).expanduser()
        if not base.is_dir(): raise RuntimeError('Choisir un dossier de destination existant.')
        relief=SHADER_RELIEF
        exe=self.exe.text().strip()
        if self.export.isChecked() and self.launch.isChecked() and exe and not Path(exe).is_file(): raise RuntimeError('Le chemin Global Mapper.exe est invalide.')
        self.settings.setValue(SET+'palette_mode',self.palette_mode.currentData()); self.settings.setValue(SET+'qgis_style',self.style.currentData()); self.settings.setValue(SET+'folder',str(base)); self.settings.setValue(SET+'shader',relief); self.settings.setValue(SET+'exe',exe)
        mode=self.mode.currentIndex()
        if mode!=4:
            rect,crs,poly,area=self.zone()
            if area>2500: raise RuntimeError(f'Le rectangle ({area:.0f} km²) dépasse la limite de 2 500 km². Réduire l’emprise.')
            volume=self.estimated_volume(area,roles)
            if shutil.disk_usage(base).free < max(volume*4,100)*1e6: raise RuntimeError('Espace libre insuffisant pour les résultats et fichiers temporaires.')
            if QMessageBox.question(self,'Confirmer l’extraction',f'{area:.1f} km² (rectangle) ; {volume:.1f} Mo bruts estimés (hors vecteur). Continuer ?',QMessageBox.Yes|QMessageBox.No,QMessageBox.Yes)!=QMessageBox.Yes: return
        folder=base/('Geomapia_Terrain_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')); folder.mkdir()
        self.job_folder=folder
        paths={}; acquisition_warnings=[]
        if mode!=4:
            progress=QProgressDialog('Acquisition directe GEM-15…','Annuler',0,100,self)
            progress.setWindowModality(Qt.WindowModal); progress.setMinimumDuration(0)
            progress.setAutoClose(False); progress.setAutoReset(False); progress.show()
            def update_progress(value,message):
                progress.setLabelText(message); progress.setValue(int(value))
                QCoreApplication.processEvents()
                return not progress.wasCanceled()
            error_text=''
            try:
                paths,acquisition_warnings=acquire(rect,poly,roles,folder,update_progress)
            except Exception:
                error_text=traceback.format_exc(); raise
            finally:
                progress.hide(); progress.deleteLater()
                (folder/'Journal_extraction.txt').write_text(
                    'Geomapia Terrain '+installed_version()+' — '+REVISION+'\n'
                    +'Acquisition directe STAC/COG/GDAL\n'+error_text+'\n'+'\n'.join(acquisition_warnings),encoding='utf-8')
        else:
            originals=[Path(self.local[r].currentText().strip()).expanduser().resolve() for r in roles]
            if len(set(originals))!=len(originals): raise RuntimeError('Un même fichier source a été attribué à plusieurs produits.')
            for r in roles:
                p=Path(self.local[r].currentText().strip()).expanduser()
                if not p.is_file(): raise RuntimeError(f'{r} : fichier introuvable.')
                paths[r]=ensure_float(p,r,folder,self)
            if len(set(paths.values()))!=len(paths): raise RuntimeError('Un même fichier a été utilisé pour plusieurs produits.')
        missing=check_grids(paths)
        if missing and QMessageBox.question(self,'Métadonnées','Version ou référentiel vertical non documenté dans un ou plusieurs fichiers. Confirmez-vous la cohérence des données et des unités ?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            raise RuntimeError('Métadonnées à vérifier. Les fichiers sont conservés dans '+str(folder))
        scripts={r:write_gms(folder,paths,r) for r in roles} if self.export.isChecked() else {}
        visible=self.visible.currentText() if self.visible.currentText() in roles else roles[0]
        notes=['Geomapia Terrain '+installed_version(),'https://geomapia.tn',*(['Rasters locaux fournis par l’utilisateur. Vérifier leurs sources et licences. Ne pas déplacer les fichiers réutilisés.'] if mode==4 else ['Acquisition directe GEM-15 via STAC/COG/GDAL', 'Révision : '+REVISION,'This dataset is produced by Google. CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/',DATA]),'nDSM : hauteur relative expérimentale, pas une mesure validée de chaque arbre.','Rendu QGIS : '+self.style.currentText(), 'Hypsométrie : '+self.palette_mode.currentText(), 'En mode adaptatif, échelle propre à chaque DTM/DSM ; ne pas comparer les couleurs entre rasters.', *(['Export Global Mapper : .gms via File > Run Script > Main View ; .gmw expérimental.', 'Shader relief : '+relief] if scripts else ['Export Global Mapper non demandé.']), *[f'{r}: {p}' for r,p in paths.items()]]
        (folder/'LISEZ_MOI.txt').write_text('\n'.join(notes),encoding='utf-8')
        warnings=list(acquisition_warnings)
        vector_layer=None
        if self.vectorize.isChecked() and 'nDSM' in paths:
            progress=QProgressDialog('Vectorisation et statistiques nDSM…','Annuler',0,100,self)
            progress.setWindowModality(Qt.WindowModal); progress.setMinimumDuration(0)
            progress.setAutoClose(False); progress.setAutoReset(False); progress.show()
            def vector_progress(value):
                progress.setValue(int(value)); QCoreApplication.processEvents()
                return not progress.wasCanceled()
            try:
                vector_layer,vector_path,qml_path,count=polygonize_height(paths['nDSM'],folder,vector_progress)
                with (folder/'LISEZ_MOI.txt').open('a',encoding='utf-8') as f:
                    f.write(f'\nVectorisation nDSM : {count} polygones, classes 1–8 ; connexité 4 ; NoData exclus ; bornes inférieures incluses et supérieures exclues. Statistiques calculées sur les pixels originaux ; h_std = écart-type de population ; surf_m2/ha = surface plane dans le SCR projeté, ou ellipsoïdale WGS84 si SCR géographique.\n{vector_path}\n{qml_path}')
            except Exception as exc:
                warnings.append('Vectorisation nDSM : '+str(exc)+' ; rasters conservés.')
                with (folder/'Journal_extraction.txt').open('a',encoding='utf-8') as f: f.write('\nVectorisation :\n'+traceback.format_exc())
            finally:
                progress.hide(); progress.deleteLater()
        point_rows=[]; point_paths={}
        if self.raster_stats.isChecked() or self.show_points.isChecked():
            progress=QProgressDialog('Statistiques des modèles altimétriques…','Annuler',0,100,self)
            progress.setWindowModality(Qt.WindowModal); progress.setMinimumDuration(0)
            progress.setAutoClose(False); progress.setAutoReset(False); progress.show()
            def stats_progress(value,role):
                progress.setLabelText('Statistiques '+role+'…'); progress.setValue(int(100*value))
                QCoreApplication.processEvents()
                if progress.wasCanceled(): raise RuntimeError('Statistiques annulées.')
            try:
                counts=None
                if vector_layer is not None:
                    counts={}
                    request=QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
                    for feature in vector_layer.getFeatures(request):
                        k=int(feature['classe_id']); counts[k]=counts.get(k,0)+1
                csv_path,html_path,errors=write_reports(paths,folder,mode==4,counts,stats_progress,points_out=point_rows)
                warnings.extend('Statistiques : '+e for e in errors)
                with (folder/'LISEZ_MOI.txt').open('a',encoding='utf-8') as f:
                    f.write(f'\nStatistiques des rasters (NoData exclus) :\n{csv_path}\n{html_path}\n')
            except Exception as exc:
                warnings.append('Statistiques : '+str(exc)+' ; rasters conservés.')
                with (folder/'Journal_extraction.txt').open('a',encoding='utf-8') as f: f.write('\nStatistiques :\n'+traceback.format_exc())
            finally:
                progress.hide(); progress.deleteLater()
        if self.show_points.isChecked():
            try:
                point_paths,skipped=export_points(point_rows,folder)
                if skipped: warnings.append(f'Points remarquables : {skipped} points non cartographiés (coordonnées WGS84 indisponibles ou invalides).')
                if not point_paths: warnings.append('Points remarquables : aucun point géoréférencé disponible.')
                else:
                    with (folder/'LISEZ_MOI.txt').open('a',encoding='utf-8') as f:
                        f.write('\nPoints remarquables : GeoJSON WGS84, sommets et minima topographiques locaux non vérifiés, catégories coïncidentes regroupées par cellule.\n'+'\n'.join(str(p) for p in point_paths.values())+'\n')
            except Exception as exc:
                warnings.append('Points remarquables : '+str(exc)+' ; rasters et rapports conservés.')
                traceback.print_exc()
        if self.load_qgis.isChecked():
            project=QgsProject.instance(); group=project.layerTreeRoot().insertGroup(0,folder.name); current=None
            for r in roles:
                prefix='Local ' if mode==4 else 'GEM-15 '
                layer=QgsRasterLayer(str(paths[r]),prefix+r)
                if not layer.isValid(): raise RuntimeError('QGIS ne peut pas charger '+str(paths[r]))
                shade=None
                if r=='nDSM':
                    try: set_height_style(layer)
                    except Exception as exc: warnings.append(r+' : '+str(exc)); traceback.print_exc()
                elif self.style.currentData()!='raw':
                    try:
                        layer,shade,limits=build_relief(layer,folder,r,self.style.currentData(),self.palette_mode.currentData())
                        with (folder/'LISEZ_MOI.txt').open('a',encoding='utf-8') as f:
                            f.write(f'\n{r} : altitude réelle {limits[0]:.3f} à {limits[1]:.3f} m ; ombrage persistant.')
                    except Exception as exc:
                        warnings.append(r+' : style relief non appliqué ('+str(exc)+'). Raster conservé.'); traceback.print_exc()
                sub=group.addGroup(prefix+r) if shade is not None else group
                if shade is not None:
                    project.addMapLayer(shade,False); shnode=sub.addLayer(shade)
                    shnode.setExpanded(False)
                    try:
                        QgsMapLayerLegendUtils.setLegendNodeOrder(shnode,[])
                        self.iface.layerTreeView().layerTreeModel().refreshLayerLegend(shnode)
                    except Exception:
                        # La légende reste repliée si la personnalisation échoue.
                        traceback.print_exc()
                project.addMapLayer(layer,False); node=sub.addLayer(layer)
                if shade is not None:
                    sub.setItemVisibilityChecked(r==visible); sub.setExpanded(r==visible)
                else:
                    node.setItemVisibilityChecked(r==visible)
                if r==visible: current=layer
            if vector_layer is not None:
                project.addMapLayer(vector_layer,False); vnode=group.addLayer(vector_layer)
                vnode.setItemVisibilityChecked(False); vnode.setExpanded(False)
            if hasattr(group,'setIsMutuallyExclusive'):
                idx=next((i for i,n in enumerate(group.children()) if n.itemVisibilityChecked()),0)
                group.setIsMutuallyExclusive(True,idx)
            if current:
                canvas=self.iface.mapCanvas(); rect=QgsCoordinateTransform(current.crs(),canvas.mapSettings().destinationCrs(),project).transformBoundingBox(current.extent())
                if point_paths:
                    # Keep symbols and altitude labels visible at the raster edges.
                    rect.scale(1.25)
                canvas.setExtent(rect); canvas.refresh(); self.iface.setActiveLayer(current)
        if point_paths:
            try:
                warnings.extend(load_points(point_paths,folder,visible))
                self.iface.mapCanvas().refresh()
            except Exception as exc:
                warnings.append('Affichage des points : '+str(exc)+' ; GeoJSON conservés.')
                traceback.print_exc()
        launch_msg=''
        if scripts and self.launch.isChecked():
            workspace=scripts[visible].with_suffix('.gmw')
            try:
                if exe:
                    result=QProcess.startDetached(exe,[str(workspace)])
                    if not (result[0] if isinstance(result,tuple) else result): raise RuntimeError('Lancement refusé.')
                elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(workspace))): raise RuntimeError('Association .gmw indisponible.')
                launch_msg='\nDemande d’ouverture Global Mapper envoyée ; vérifier la vue.'
            except Exception as exc: launch_msg='\nOuverture automatique non réussie : '+str(exc)+'\nUtiliser le script .gms.'
        if warnings:
            with (folder/'LISEZ_MOI.txt').open('a',encoding='utf-8') as f: f.write('\n\nAvertissements :\n'+'\n'.join(warnings))
            launch_msg+='\n\n'+'\n'.join(warnings)
        self.status.setText('Résultats : '+str(folder)+launch_msg)
        QMessageBox.information(self,'Geomapia Terrain','Fichiers prêts :\n'+str(folder)+launch_msg+('\n\nSi nécessaire : Global Mapper > File > Run Script > Main View.' if scripts else ''))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
