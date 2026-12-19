# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Geomapia Terrain 1.2.1."""
from .export_names import filename as export_name
from .language import tr as _t, ask, select_item, choose, preference, language, activate, LANGUAGES
import sys
import re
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
    # QGIS uses inclusive upper bounds. Place each cut strictly between the
    # two adjacent Float32 values so QML rounding cannot move a pixel across it.
    import numpy as np
    thresholds = THRESHOLDS
    def upper_bound(x):
        prev = float(np.nextafter(np.float32(x), np.float32(-np.inf)))
        return float(format((prev + x) / 2, '.14g'))
    upper = [upper_bound(x) for x in thresholds] + [float('inf')]
    colors = COLORS
    labels = LABELS
    from qgis.core import QgsGradientColorRamp, QgsGradientStop
    # Finite editor domain with a visible swatch beyond either outer break.
    # Actual pixel classes stay open-ended and use the Float32 bounds above.
    low, high = thresholds[0] - 1., thresholds[-1] + 1.
    stops = [QgsGradientStop((x-low)/(high-low), QColor(c))
             for x, c in zip(thresholds, colors[1:])]
    source = QgsGradientColorRamp(QColor(colors[0]), QColor(colors[-1]), True, stops)
    ramp = QgsColorRampShader(low, high)
    ramp.setSourceColorRamp(source)
    ramp.setClip(False)
    ramp.setColorRampType(QgsColorRampShader.Discrete)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(v,QColor(c),n) for v,c,n in zip(upper,colors,labels)])
    shader = QgsRasterShader(low, high)
    shader.setRasterShaderFunction(ramp)
    renderer = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader)
    renderer.setClassificationMin(low)
    renderer.setClassificationMax(high)
    layer.setRenderer(renderer)
    layer.triggerRepaint()


def checked_mapper(value):
    """Only launch a local Windows executable explicitly chosen by the user."""
    path = Path(value)
    if (sys.platform != 'win32' or not path.is_absolute()
            or not re.fullmatch(r'[A-Za-z]:', path.drive)
            or not path.is_file() or path.is_symlink()):
        raise RuntimeError(_t('gm_exe'))
    path = path.resolve(strict=True)
    if (not re.fullmatch(r'[A-Za-z]:', path.drive)
            or not re.fullmatch(r'global[ _]?mapper(?:[ _-]?\d+(?:\.\d+)*)?(?:_64bit)?\.exe',
                                path.name, re.IGNORECASE)):
        raise RuntimeError(_t('gm_name'))
    return str(path)


def confirm_mapper(parent, exe, workspace):
    exe = checked_mapper(exe)
    workspace = workspace.resolve(strict=True)
    if workspace.suffix.lower() != '.gmw' or not workspace.is_file():
        raise RuntimeError(_t('gm_project'))
    if ask(parent, _t('gm_title'), _t('gm_prompt', exe, workspace),
           QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return False
    result = QProcess.startDetached(checked_mapper(exe), [str(workspace)])
    if not (result[0] if isinstance(result, tuple) else result):
        raise RuntimeError(_t('gt468'))
    return True


class GeomapiaTerrain:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None
        self.updater = None
    def initGui(self):
        activate()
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
            self.dialog.language_combo.currentIndexChanged.connect(self.switch_language)
        if self.dialog.draw_tool is not None:
            return
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def switch_language(self):
        old = self.dialog
        if old is None or old.busy or old.draw_tool is not None:
            return
        choice = old.language_combo.currentData()
        if choice == preference():
            return
        previous = language()
        if choose(choice) == previous:
            return
        self.updater.clear_notice()
        new = TerrainDialog(self.iface, self.updater)
        for key in ('coords', 'vector_path', 'folder', 'exe'):
            getattr(new, key).setText(getattr(old, key).text())
        for key in ('mode', 'draw_shape', 'style', 'palette_mode', 'visible'):
            getattr(new, key).setCurrentIndex(getattr(old, key).currentIndex())
        new.layer.setCurrentIndex(new.layer.findData(old.layer.currentData()))
        for key, widget in old.local.items():
            new.local[key].setEditText(widget.currentText())
        for key, widget in old.products.items():
            new.products[key].setChecked(widget.isChecked())
        for key in ('selected', 'exact', 'file_exact', 'draw_exact', 'vectorize',
                    'raster_stats', 'load_qgis', 'show_points', 'export', 'launch'):
            getattr(new, key).setChecked(getattr(old, key).isChecked())
        new.draw_geometry, new.draw_crs = old.draw_geometry, old.draw_crs
        if new.draw_geometry is not None:
            new.describe_drawing(new.draw_geometry, new.draw_crs)
        new.tabs.setCurrentIndex(old.tabs.currentIndex())
        new.setGeometry(old.geometry())
        old.finished.disconnect(self._dialog_finished)
        old.cleanup_draw()
        old.close()
        self.dialog = new
        new.setAttribute(Qt.WA_DeleteOnClose)
        new.finished.connect(self._dialog_finished)
        new.language_combo.currentIndexChanged.connect(self.switch_language)
        new.update_draw_preview()
        self.run()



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
        self.setMinimumWidth(720)
        self.setWindowIcon(QIcon(str(Path(__file__).with_name('icon.png'))))
        root = QVBoxLayout(self)
        head = QLabel(_t('gt269'))
        head.setOpenExternalLinks(True)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(str(Path(__file__).parent / 'assets' / 'logo_interface.png')).scaled(82,82,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        header.addWidget(logo)
        header.addWidget(head,1)
        root.addLayout(header)
        self.tabs = QTabWidget(); root.addWidget(self.tabs)
        zone_tab=QWidget(); form=QFormLayout(zone_tab); self.tabs.addTab(zone_tab,_t('gt271'))
        self.mode = QComboBox()
        self.mode.addItems([_t('gt272'),_t('gt273'),_t('gt274'),_t('gt275'),_t('gt276'),_t('gt277')])
        form.addRow(_t('gt278'),self.mode)
        self.pages = QStackedWidget()
        form.addRow(self.pages)
        self.pages.addWidget(QLabel(_t('gt279')))
        page, f = self.page()
        self.layer = QComboBox()
        for l in QgsProject.instance().mapLayers().values():
            if is_polygon(l):
                self.layer.addItem(l.name(), l.id())
        active = iface.activeLayer()
        if active:
            idx = self.layer.findData(active.id())
            if idx >= 0: self.layer.setCurrentIndex(idx)
        self.selected = QCheckBox(_t('gt280'))
        self.exact = QCheckBox(_t('gt281')); self.exact.setChecked(True)
        f.addRow(_t('gt282'),self.layer); f.addRow(self.selected); f.addRow(self.exact)
        page, f = self.page()
        self.vector_path = QLineEdit(); f.addRow(_t('gt283'),self.browse_row(self.vector_path,'vector'))
        self.file_exact = QCheckBox(_t('gt281')); self.file_exact.setChecked(True); f.addRow(self.file_exact)
        page, f = self.page()
        self.coords = QLineEdit(); self.coords.setPlaceholderText('9.80, 9.95, 37.15, 37.25')
        f.addRow(_t('gt285'),self.coords)
        page, f = self.page()
        self.local = {}
        for r in ROLES:
            cb = QComboBox(); cb.setEditable(True); cb.addItem('')
            for l in QgsProject.instance().mapLayers().values():
                if isinstance(l,QgsRasterLayer) and Path(l.source()).is_file(): cb.addItem(l.source())
            b = QPushButton(_t('gt286'))
            b.clicked.connect(lambda checked=False,c=cb: self.pick_raster(c))
            w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0,0,0,0); h.addWidget(cb,1); h.addWidget(b)
            f.addRow(r,w); self.local[r]=cb
        page, f = self.page()
        self.draw_shape = QComboBox()
        self.draw_shape.addItem(_t('gt287'), 'polygon')
        self.draw_shape.addItem(_t('gt288'), 'rectangle')
        f.addRow(_t('gt289'), self.draw_shape)
        draw_buttons = QWidget(); draw_layout = QHBoxLayout(draw_buttons)
        draw_layout.setContentsMargins(0,0,0,0)
        draw_button = QPushButton(_t('gt290'))
        draw_button.clicked.connect(self.start_draw)
        clear_button = QPushButton(_t('gt291'))
        clear_button.clicked.connect(self.clear_draw)
        draw_layout.addWidget(draw_button, 1); draw_layout.addWidget(clear_button)
        f.addRow(draw_buttons)
        self.draw_summary = QLabel(_t('gt292')); self.draw_summary.setWordWrap(True)
        f.addRow(self.draw_summary)
        self.draw_exact = QCheckBox(_t('gt281')); self.draw_exact.setChecked(True)
        f.addRow(self.draw_exact)
        self.mode.currentIndexChanged.connect(self.pages.setCurrentIndex)
        self.mode.currentIndexChanged.connect(self.update_draw_preview)
        self.iface.mapCanvas().destinationCrsChanged.connect(self.update_draw_preview)
        self.products = {}
        w=QWidget(); h=QHBoxLayout(w); h.setContentsMargins(0,0,0,0)
        for r in ROLES:
            cb=QCheckBox({'DTM':_t('gt293'),'DSM':_t('gt294'),'nDSM':_t('gt295')}[r]); cb.setChecked(True); self.products[r]=cb; h.addWidget(cb)
        form.addRow(_t('gt296'),w)
        self.vectorize=QCheckBox(_t('gt297'))
        self.vectorize.setToolTip(_t('gt298'))
        form.addRow(self.vectorize)
        self.raster_stats=QCheckBox(_t('gt299')); self.raster_stats.setChecked(True)
        self.raster_stats.setToolTip(_t('gt300'))
        form.addRow(self.raster_stats)
        self.vector_note=QLabel(_t('gt301'))
        self.vector_note.setWordWrap(True); form.addRow(self.vector_note)
        def update_vector_option(*args):
            allowed=bool(self.local['nDSM'].currentText().strip()) if self.mode.currentIndex()==4 else self.products['nDSM'].isChecked()
            self.vectorize.setEnabled(allowed)
            if not allowed: self.vectorize.setChecked(False)
        self.mode.currentIndexChanged.connect(update_vector_option)
        self.products['nDSM'].toggled.connect(update_vector_option)
        self.local['nDSM'].editTextChanged.connect(update_vector_option)
        update_vector_option()
        self.folder=QLineEdit(self.settings.value(SET+'folder',str(Path.home()),type=str)); form.addRow(_t('gt303'),self.browse_row(self.folder,'folder'))
        carto_tab=QWidget(); form=QFormLayout(carto_tab); self.tabs.addTab(carto_tab,_t('gt304'))
        self.style=QComboBox(); self.style.addItem('Geomapia Shader — Standard','standard'); self.style.addItem('Geomapia Shader — Contrast','contrast'); self.style.addItem(_t('gt309'),'raw')
        ix=self.style.findData(self.settings.value(SET+'qgis_style','standard',type=str)); self.style.setCurrentIndex(max(0,ix))
        form.addRow('Geomapia Shader (DTM / DSM)',self.style)
        self.palette_mode=QComboBox()
        self.palette_mode.addItem(_t('gt313'),'adaptive')
        self.palette_mode.addItem(_t('gt315'),'absolute')
        self.palette_mode.setCurrentIndex(max(0,self.palette_mode.findData(self.settings.value(SET+'palette_mode','adaptive',type=str))))
        form.addRow(_t('gt318'),self.palette_mode)
        height_note=QLabel(_t('gt319'))
        form.addRow(height_note)
        self.palette_note=QLabel(); self.palette_note.setWordWrap(True); form.addRow(self.palette_note)
        def update_palette_note():
            raw=self.style.currentData()=='raw'
            self.palette_mode.setEnabled(not raw)
            self.palette_note.setText(_t('gt320') if raw else
                (_t('gt321')
                 if self.palette_mode.currentData()=='adaptive' else
                 _t('gt322')))
        self.palette_mode.currentIndexChanged.connect(update_palette_note)
        self.style.currentIndexChanged.connect(update_palette_note); update_palette_note()
        self.visible=QComboBox(); self.visible.addItems(list(ROLES)); form.addRow(_t('gt323'),self.visible)
        self.load_qgis=QCheckBox(_t('gt324')); self.load_qgis.setChecked(True); form.addRow(self.load_qgis)
        self.show_points=QCheckBox(_t('gt325'))
        self.show_points.setChecked(False)
        self.show_points.setToolTip(_t('gt326'))
        form.addRow(self.show_points)
        export_tab=QWidget(); export_layout=QVBoxLayout(export_tab); self.tabs.addTab(export_tab,_t('gt327'))
        self.export=QGroupBox(_t('gt328'))
        self.export.setCheckable(True); self.export.setChecked(False)
        export_form=QFormLayout(self.export); export_layout.addWidget(self.export); export_layout.addStretch()
        self.relief=QLineEdit(SHADER_RELIEF); self.relief.setReadOnly(True); export_form.addRow(_t('gt329'),self.relief)
        shader_note=QLabel(_t('gt330')); shader_note.setWordWrap(True); export_form.addRow(shader_note)
        self.launch=QCheckBox(_t('gt331')); export_form.addRow(self.launch)
        known_exe=Path(r'C:\Program Files\GlobalMapper22.0_64bit\global_mapper22.0.exe')
        saved_exe=self.settings.value(SET+'exe','',type=str)
        self.exe=QLineEdit(saved_exe or (str(known_exe) if known_exe.is_file() else '')); self.exe.setPlaceholderText(_t('gt334'))
        self.launch.setEnabled(sys.platform == 'win32')
        export_form.addRow('Global Mapper.exe',self.browse_row(self.exe,'exe'))
        self.mode.setToolTip(_t('resolution') + ': 15 m (GEM-15)')
        self.export.setToolTip(_t('export') + ' · Global Mapper')
        self.products['DTM'].setToolTip(_t('gt652'))
        self.products['DSM'].setToolTip(_t('gt653'))
        self.products['nDSM'].setToolTip(_t('gt654'))
        self.status=QLabel(_t('gt336')); self.status.setWordWrap(True); root.addWidget(self.status)
        info_tab=QWidget(); info_layout=QVBoxLayout(info_tab); self.tabs.addTab(info_tab,_t('gt337'))
        langrow = QHBoxLayout()
        self.language_combo = QComboBox()
        self.language_combo.addItem(_t('auto'), 'auto')
        for code, name in LANGUAGES.items():
            self.language_combo.addItem(name, code)
        self.language_combo.setCurrentIndex(self.language_combo.findData(preference()))
        self.language_combo.setAccessibleName(_t('language'))
        langrow.addWidget(QLabel(_t('language')))
        langrow.addWidget(self.language_combo, 1)
        info_layout.addLayout(langrow)
        note=QLabel('Geomapia Terrain v'+installed_version()+_t('gt339')+REVISION+_t('gt340')+DATA+_t('gt341')+_t('credit'))
        note.setWordWrap(True); note.setOpenExternalLinks(True); info_layout.addWidget(note)
        for label, filename in [(_t('gt342'), 'Guide_FR.html'), (_t('gt344'), 'Guide_EN.html')]:
            guide = QPushButton(label)
            guide.clicked.connect(lambda checked=False, name=filename: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(__file__).parent / 'docs' / name))))
            info_layout.addWidget(guide)
        updates_box=QGroupBox(_t('gt347'))
        updates_layout=QVBoxLayout(updates_box)
        auto_update=QCheckBox(_t('gt348'))
        auto_update.setChecked(updater.enabled())
        auto_update.toggled.connect(updater.set_enabled)
        updates_layout.addWidget(auto_update)
        check_update=QPushButton(_t('gt349'))
        check_update.clicked.connect(lambda checked=False: updater.check(manual=True))
        updates_layout.addWidget(check_update)
        update_note=QLabel(_t('gt350'))
        update_note.setWordWrap(True); updates_layout.addWidget(update_note)
        info_layout.addWidget(updates_box)
        info_layout.addStretch()
        h=QHBoxLayout(); root.addLayout(h)
        self.estimate_button=QPushButton(_t('gt351')); self.estimate_button.clicked.connect(self.estimate); h.addWidget(self.estimate_button)
        self.go=QPushButton(_t('gt352')); self.go.clicked.connect(self.execute); h.addWidget(self.go)
        self.close_button=QPushButton(_t('gt353')); self.close_button.clicked.connect(self.reject); h.addWidget(self.close_button)
        self.mode.currentIndexChanged.connect(lambda i: [c.setEnabled(i!=4) for c in self.products.values()])


        # Aide contextuelle : survol de l’onglet ou clic sur le bouton d’aide.
        self.add_tab_help(zone_tab, _t('gt354'),
            _t('gt355'),
            _t('gt356'))
        self.add_tab_help(carto_tab, _t('gt357'),
            _t('gt358'),
            _t('gt359'))
        self.add_tab_help(export_tab, _t('gt360'),
            _t('gt361'),
            _t('gt362'))
        self.add_tab_help(info_tab, _t('gt363'),
            _t('gt364'),
            _t('gt365'))

        from qgis.PyQt.QtWidgets import QScrollArea, QFrame
        for index in range(self.tabs.count()):
            page = self.tabs.widget(index)
            title = self.tabs.tabText(index)
            tip = self.tabs.tabToolTip(index)
            self.tabs.removeTab(index)
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            area.setWidget(page)
            self.tabs.insertTab(index, area, title)
            self.tabs.setTabToolTip(index, tip)
        self.tabs.setCurrentIndex(0)
        screen = self.iface.mainWindow().screen()
        height = screen.availableGeometry().height() if screen else 800
        self.resize(800, max(480, min(780, height - 100)))

    def add_tab_help(self, tab, title, purpose, instructions):
        """Aide au survol et consultable à la demande, sans traitement."""
        content = purpose + _t('gt366') + instructions
        index = self.tabs.indexOf(tab)
        self.tabs.setTabToolTip(index, content)
        button = QPushButton(_t('gt367'))
        button.setToolTip(content)
        button.setAccessibleName(_t('gt368') + title)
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
        self.draw_summary.setText(_t('gt292'))
        self.update_draw_preview()

    def start_draw(self):
        if self.busy or self.draw_tool is not None:
            return
        canvas = self.iface.mapCanvas()
        if not canvas.mapSettings().destinationCrs().isValid():
            QMessageBox.warning(self, 'Geomapia Terrain', _t('gt370'))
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
        instructions = (_t('gt371')
                        if shape=='polygon' else _t('gt372'))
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
        self.describe_drawing(geometry, crs)
        self.return_from_draw()
        self.estimate()

    def describe_drawing(self, geometry, crs):
        measure = QgsDistanceArea()
        measure.setSourceCrs(crs, QgsProject.instance().transformContext())
        measure.setEllipsoid('WGS84')
        try:
            area = abs(measure.measureArea(geometry))/1e6
            self.draw_summary.setText(_t('gt374', format(area, '.2f'), crs.authid() or crs.description()))
        except Exception:
            self.draw_summary.setText(_t('gt375'))

    def cancel_draw(self):
        if self.draw_tool is None: return
        self.return_from_draw()
        self.status.setText(_t('gt376'))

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
        b=QPushButton(_t('gt286')); h.addWidget(b)
        def browse():
            if kind=='folder': p=QFileDialog.getExistingDirectory(self,_t('gt377'),line.text())
            else:
                filt={'vector':_t('gt378'),'exe':_t('gt379')}[kind]
                p,_=QFileDialog.getOpenFileName(self,_t('gt380'),line.text(),filt)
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
        if not Path(p).is_file(): raise RuntimeError(_t('gt383'))
        details=[d for d in QgsProviderRegistry.instance().querySublayers(p) if QgsWkbTypes.geometryType(d.wkbType())==QgsWkbTypes.PolygonGeometry]
        if len(details)>1:
            names=[f'{i+1} — {d.name()}' for i,d in enumerate(details)]
            item,ok=select_item(self,_t('gt384'),_t('gt385'),names,0,False)
            if not ok: raise RuntimeError(_t('gt386'))
            d=details[names.index(item)]; l=QgsVectorLayer(d.uri(),d.name(),d.providerKey())
        elif details:
            d=details[0]; l=QgsVectorLayer(d.uri(),d.name(),d.providerKey())
        else: l=QgsVectorLayer(p,Path(p).stem,'ogr')
        if not is_polygon(l): raise RuntimeError(_t('gt388'))
        return l

    def zone(self):
        mode=self.mode.currentIndex(); project=QgsProject.instance()
        wgs=QgsCoordinateReferenceSystem('EPSG:4326')
        poly=None
        if mode==0:
            canvas=self.iface.mapCanvas(); rect=canvas.extent(); crs=canvas.mapSettings().destinationCrs()
        elif mode==3:
            try: west,east,south,north=map(float,self.coords.text().split(','))
            except ValueError: raise RuntimeError(_t('gt390'))
            if not (-180<=west<east<=180 and -60<=south<north<=84): raise RuntimeError(_t('gt391'))
            rect=QgsRectangle(west,south,east,north); crs=wgs
        elif mode==5:
            if self.draw_geometry is None or self.draw_crs is None:
                raise RuntimeError(_t('gt392'))
            crs=self.draw_crs
            geom=QgsGeometry(self.draw_geometry)
            if geom.isEmpty() or not geom.isGeosValid():
                raise RuntimeError(_t('gt393'))
            rect=geom.boundingBox()
            if self.draw_exact.isChecked():
                poly=QgsVectorLayer('MultiPolygon','Geomapia_AOI','memory'); poly.setCrs(crs)
                geom.convertToMultiType(); feat=QgsFeature(); feat.setGeometry(geom)
                ok,_=poly.dataProvider().addFeatures([feat])
                if not ok: raise RuntimeError(_t('gt397'))
                poly.updateExtents()
        elif mode in (1,2):
            layer=project.mapLayer(self.layer.currentData()) if mode==1 else self.polygon_file()
            if not is_polygon(layer) or not layer.crs().isValid(): raise RuntimeError(_t('gt398'))
            selected=mode==1 and self.selected.isChecked()
            if selected and not layer.selectedFeatureCount(): raise RuntimeError(_t('gt399'))
            features=layer.getSelectedFeatures() if selected else layer.getFeatures()
            crs=layer.crs(); poly=QgsVectorLayer('MultiPolygon','Geomapia_AOI','memory'); poly.setCrs(crs)
            provider=poly.dataProvider(); count=0
            for feat in features:
                g=QgsGeometry(feat.geometry())
                if g.isEmpty(): continue
                if not g.isGeosValid(): g=g.makeValid()
                if g.isEmpty() or g.type()!=QgsWkbTypes.PolygonGeometry:
                    raise RuntimeError(_t('gt400'))
                g.convertToMultiType(); new=QgsFeature(); new.setGeometry(g)
                ok,_=provider.addFeatures([new])
                if not ok: raise RuntimeError(_t('gt401'))
                count+=1
            if not count: raise RuntimeError(_t('gt402'))
            poly.updateExtents(); rect=poly.extent()
            if not (self.exact.isChecked() if mode==1 else self.file_exact.isChecked()): poly=None
        else: return None,None,None,0
        if not crs.isValid() or rect.isEmpty(): raise RuntimeError(_t('gt403'))
        # Emprise WGS84 pour la recherche des tuiles STAC.
        transform=QgsCoordinateTransform(crs,wgs,project)
        rect=transform.transformBoundingBox(rect)
        if rect.width()>180 or rect.yMinimum() < -60 or rect.yMaximum()>84: raise RuntimeError(_t('gt404'))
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
                self.status.setText(_t('gt405')); return
            _,_,_,area=self.zone(); volume=self.estimated_volume(area,roles)
            self.status.setText(_t('gt406', format(area, ',.1f'), len(roles), format(volume, ',.1f')))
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
                    journal=self.job_folder/export_name('log', '.txt')
                    with journal.open('a',encoding='utf-8') as out:
                        out.write(_t('gt409')+traceback.format_exc()+'\n')
                    details+=_t('gt410')+str(journal)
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
        if not roles: raise RuntimeError(_t('gt411'))
        if not self.folder.text().strip(): raise RuntimeError(_t('gt412'))
        base=Path(self.folder.text().strip()).expanduser()
        if not base.is_dir(): raise RuntimeError(_t('gt412'))
        relief=SHADER_RELIEF
        exe=self.exe.text().strip()
        if self.export.isChecked() and self.launch.isChecked():
            exe = checked_mapper(exe)
        self.settings.setValue(SET+'palette_mode',self.palette_mode.currentData()); self.settings.setValue(SET+'qgis_style',self.style.currentData()); self.settings.setValue(SET+'folder',str(base)); self.settings.setValue(SET+'shader',relief); self.settings.setValue(SET+'exe',exe)
        mode=self.mode.currentIndex()
        if mode!=4:
            rect,crs,poly,area=self.zone()
            if area>2500: raise RuntimeError(_t('gt415', format(area, '.0f')))
            volume=self.estimated_volume(area,roles)
            if shutil.disk_usage(base).free < max(volume*4,100)*1e6: raise RuntimeError(_t('gt416'))
            if ask(self,_t('gt417'),_t('gt418', format(area, '.1f'), format(volume, '.1f')),QMessageBox.Yes|QMessageBox.No,QMessageBox.Yes)!=QMessageBox.Yes: return
        folder=base/('Geomapia_Terrain_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')); folder.mkdir()
        self.job_folder=folder
        paths={}; acquisition_warnings=[]
        if mode!=4:
            progress=QProgressDialog(_t('gt421'),_t('gt422'),0,100,self)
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
                (folder/export_name('log', '.txt')).write_text(
                    'Geomapia Terrain '+installed_version()+' — '+REVISION+'\n'
                    +_t('gt423')+error_text+'\n'+'\n'.join(acquisition_warnings),encoding='utf-8')
        else:
            originals=[Path(self.local[r].currentText().strip()).expanduser().resolve() for r in roles]
            if len(set(originals))!=len(originals): raise RuntimeError(_t('gt424'))
            for r in roles:
                p=Path(self.local[r].currentText().strip()).expanduser()
                if not p.is_file(): raise RuntimeError(_t('gt425', r))
                paths[r]=ensure_float(p,r,folder,self)
            if len(set(paths.values()))!=len(paths): raise RuntimeError(_t('gt426'))
        missing=check_grids(paths)
        if missing and ask(self,_t('gt427'),_t('gt428'),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            raise RuntimeError(_t('gt429')+str(folder))
        scripts={r:write_gms(folder,paths,r) for r in roles} if self.export.isChecked() else {}
        visible=self.visible.currentText() if self.visible.currentText() in roles else roles[0]
        notes=['Geomapia Terrain '+installed_version(),'https://geomapia.tn',*([_t('gt431')] if mode==4 else [_t('gt432'), _t('gt433')+REVISION,'This dataset is produced by Google. CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/',DATA]),_t('gt435'),_t('gt436')+self.style.currentText(), _t('gt437')+self.palette_mode.currentText(), _t('gt438'), *([_t('gt439'), _t('gt440')+relief] if scripts else [_t('gt441')]), *[f'{r}: {p}' for r,p in paths.items()]]
        (folder/export_name('notes', '.txt')).write_text('\n'.join(notes),encoding='utf-8')
        warnings=list(acquisition_warnings)
        vector_layer=None
        if self.vectorize.isChecked() and 'nDSM' in paths:
            progress=QProgressDialog(_t('gt443'),_t('gt422'),0,100,self)
            progress.setWindowModality(Qt.WindowModal); progress.setMinimumDuration(0)
            progress.setAutoClose(False); progress.setAutoReset(False); progress.show()
            def vector_progress(value):
                progress.setValue(int(value)); QCoreApplication.processEvents()
                return not progress.wasCanceled()
            try:
                vector_layer,vector_path,qml_path,count=polygonize_height(paths['nDSM'],folder,vector_progress)
                with (folder/export_name('notes', '.txt')).open('a',encoding='utf-8') as f:
                    f.write(_t('gt444', count, vector_path, qml_path))
            except Exception as exc:
                warnings.append(_t('gt445')+str(exc)+_t('gt446'))
                with (folder/export_name('log', '.txt')).open('a',encoding='utf-8') as f: f.write(_t('gt447')+traceback.format_exc())
            finally:
                progress.hide(); progress.deleteLater()
        point_rows=[]; point_paths={}
        if self.raster_stats.isChecked() or self.show_points.isChecked():
            progress=QProgressDialog(_t('gt448'),_t('gt422'),0,100,self)
            progress.setWindowModality(Qt.WindowModal); progress.setMinimumDuration(0)
            progress.setAutoClose(False); progress.setAutoReset(False); progress.show()
            def stats_progress(value,role):
                progress.setLabelText(_t('gt449')+role+'…'); progress.setValue(int(100*value))
                QCoreApplication.processEvents()
                if progress.wasCanceled(): raise RuntimeError(_t('gt450'))
            try:
                counts=None
                if vector_layer is not None:
                    counts={}
                    request=QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
                    for feature in vector_layer.getFeatures(request):
                        k=int(feature['classe_id']); counts[k]=counts.get(k,0)+1
                csv_path,html_path,errors=write_reports(paths,folder,mode==4,counts,stats_progress,points_out=point_rows)
                warnings.extend(_t('gt451')+e for e in errors)
                with (folder/export_name('notes', '.txt')).open('a',encoding='utf-8') as f:
                    f.write(_t('gt452', csv_path, html_path))
            except Exception as exc:
                warnings.append(_t('gt451')+str(exc)+_t('gt446'))
                with (folder/export_name('log', '.txt')).open('a',encoding='utf-8') as f: f.write(_t('gt453')+traceback.format_exc())
            finally:
                progress.hide(); progress.deleteLater()
        if self.show_points.isChecked():
            try:
                point_paths,skipped=export_points(point_rows,folder)
                if skipped: warnings.append(_t('gt454', skipped))
                if not point_paths: warnings.append(_t('gt455'))
                else:
                    with (folder/export_name('notes', '.txt')).open('a',encoding='utf-8') as f:
                        f.write(_t('gt456')+'\n'.join(str(p) for p in point_paths.values())+'\n')
            except Exception as exc:
                warnings.append(_t('gt457')+str(exc)+_t('gt458'))
                traceback.print_exc()
        if self.load_qgis.isChecked():
            project=QgsProject.instance(); group=project.layerTreeRoot().insertGroup(0,folder.name); current=None
            for r in roles:
                prefix='Local ' if mode==4 else 'GEM-15 '
                layer=QgsRasterLayer(str(paths[r]),prefix+r)
                if not layer.isValid(): raise RuntimeError(_t('gt461')+str(paths[r]))
                shade=None
                if r=='nDSM':
                    try: set_height_style(layer)
                    except Exception as exc: warnings.append(r+' : '+str(exc)); traceback.print_exc()
                elif self.style.currentData()!='raw':
                    try:
                        layer,shade,limits=build_relief(layer,folder,r,self.style.currentData(),self.palette_mode.currentData())
                        with (folder/export_name('notes', '.txt')).open('a',encoding='utf-8') as f:
                            f.write(_t('gt462', r, format(limits[0], '.3f'), format(limits[1], '.3f')))
                    except Exception as exc:
                        warnings.append(r+_t('gt463')+str(exc)+_t('gt464')); traceback.print_exc()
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
                warnings.append(_t('gt466')+str(exc)+_t('gt467'))
                traceback.print_exc()
        launch_msg=''
        if scripts and self.launch.isChecked():
            workspace=scripts[visible].with_suffix('.gmw')
            try:
                if confirm_mapper(self, exe, workspace):
                    launch_msg = _t('gt470')
                else:
                    launch_msg = _t('gm_cancel')
            except Exception as exc: launch_msg=_t('gt471')+str(exc)+_t('gt472')
        if warnings:
            with (folder/export_name('notes', '.txt')).open('a',encoding='utf-8') as f: f.write(_t('gt473')+'\n'.join(warnings))
            launch_msg+='\n\n'+'\n'.join(warnings)
        self.status.setText(_t('gt474')+str(folder)+launch_msg)
        QMessageBox.information(self,'Geomapia Terrain',_t('gt475')+str(folder)+launch_msg+(_t('gt476') if scripts else ''))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
