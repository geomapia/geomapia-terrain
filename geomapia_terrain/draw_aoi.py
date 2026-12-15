# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Interactive AOI capture in the canvas CRS; no editing of project layers."""
from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor, QCursor
from qgis.core import QgsGeometry, QgsPointXY, QgsRectangle, QgsWkbTypes
from qgis.gui import QgsMapTool, QgsRubberBand


def make_band(canvas):
    band = QgsRubberBand(canvas, QgsWkbTypes.PolygonGeometry)
    band.setStrokeColor(QColor(0, 112, 180, 255))
    band.setFillColor(QColor(0, 170, 220, 50))
    band.setWidth(2)
    return band


class DrawAOI(QgsMapTool):
    completed = pyqtSignal(object, object)  # geometry, CRS
    canceled = pyqtSignal()
    notice = pyqtSignal(str)

    def __init__(self, canvas, shape):
        super().__init__(canvas)
        self._canvas = canvas
        self.shape = shape
        self.crs = canvas.mapSettings().destinationCrs()
        self.points = []
        self.done = False
        self.band = make_band(canvas)
        self.cancel_timer = QTimer(self)
        self.cancel_timer.setSingleShot(True)
        self.cancel_timer.timeout.connect(self.canceled.emit)
        self.setCursor(QCursor(Qt.CrossCursor))

    def _geometry(self, points):
        if self.shape == 'rectangle':
            if len(points) < 2:
                return QgsGeometry()
            a, b = points[0], points[-1]
            return QgsGeometry.fromRect(QgsRectangle(a, b))
        if len(points) < 3:
            return QgsGeometry()
        return QgsGeometry.fromPolygonXY([points + [points[0]]])

    def _check_crs(self):
        if self._canvas.mapSettings().destinationCrs() != self.crs:
            self.notice.emit('SCR de la carte modifié : recommencer le tracé.')
            self.cancel()
            return False
        return True

    def canvasMoveEvent(self, event):
        if self.done or not self.points or not self._check_crs():
            return
        p = QgsPointXY(self.toMapCoordinates(event.pos()))
        self._preview(self.points + [p])

    def _preview(self, points):
        geometry = self._geometry(points)
        if not geometry.isEmpty() and geometry.area() > 0:
            self.band.setToGeometry(geometry, self.crs)
        else:
            self.band.reset(QgsWkbTypes.PolygonGeometry)
            for p in points:
                self.band.addPoint(p)

    def canvasReleaseEvent(self, event):
        if self.done or not self._check_crs():
            return
        if event.button() == Qt.RightButton:
            if self.shape == 'polygon':
                self.finish()
            else:
                self.cancel()
            return
        if event.button() != Qt.LeftButton:
            return
        p = QgsPointXY(self.toMapCoordinates(event.pos()))
        if self.points and p == self.points[-1]:
            return
        self.points.append(p)
        if self.shape == 'rectangle' and len(self.points) == 2:
            self.finish()
        else:
            self._preview(self.points)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.cancel(); event.accept()
        elif event.key() in (Qt.Key_Backspace, Qt.Key_Delete):
            if self.points:
                self.points.pop()
                self._preview(self.points)
            event.accept()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.shape == 'polygon':
            self.finish(); event.accept()
        else:
            super().keyPressEvent(event)

    def finish(self):
        if self.done or not self._check_crs():
            return
        geom = self._geometry(self.points)
        if geom.isEmpty() or geom.area() <= 0 or not geom.isGeosValid():
            self.notice.emit('Tracé invalide ou incomplet. Retour arrière pour corriger ; Échap pour recommencer.')
            if self.shape == 'rectangle':
                self.points = []
                self._preview([])
            return
        self.done = True
        self.completed.emit(geom, self.crs)

    def cancel(self):
        if not self.done:
            self.done = True
            self.canceled.emit()

    def deactivate(self):
        # External tool switch: defer callback until canvas has switched tools.
        if not self.done:
            self.done = True
            self.cancel_timer.start(0)
        super().deactivate()

    def dispose(self):
        self.done = True
        self.cancel_timer.stop()
        if self.band is not None:
            self._canvas.scene().removeItem(self.band)
            self.band = None
