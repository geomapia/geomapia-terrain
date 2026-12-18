# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Non-blocking update checks; never installs or runs remote code."""
from .language import tr as _t
import configparser
import json
import time
from pathlib import Path
from qgis.PyQt.QtCore import QObject, QTimer, QSettings, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtNetwork import QNetworkRequest, QNetworkReply
from qgis.PyQt.QtWidgets import QMessageBox, QPushButton
from qgis.core import QgsNetworkAccessManager
from .update_logic import API, release_info

SET = 'GeomapiaTerrain/updates/'


def installed_version():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(str(Path(__file__).with_name('metadata.txt')), encoding='utf-8')
    return cfg.get('general', 'version')


class UpdateChecker(QObject):
    def __init__(self, iface):
        super().__init__(iface.mainWindow())
        self.iface = iface
        self.settings = QSettings()
        self.reply = None
        self.manual = False
        self.stopped = False
        self.timed_out = False
        self.notice = None
        self.periodic = QTimer(self)
        self.periodic.setInterval(60 * 60 * 1000)
        self.periodic.timeout.connect(self.check)
        self.startup = QTimer(self)
        self.startup.setSingleShot(True)
        self.startup.timeout.connect(self.check)
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self.timeout)
        self.periodic.start()
        self.startup.start(15000)

    def enabled(self):
        return self.settings.value(SET+'enabled', False, type=bool)

    def set_enabled(self, value):
        self.settings.setValue(SET+'enabled', bool(value))
        if value:
            self.startup.start(1000)
        else:
            self.clear_notice()
            if self.reply is not None and not self.manual:
                self._cancel_reply()

    def check(self, manual=False):
        if self.stopped:
            return
        if self.reply is not None:
            if manual:
                self.manual = True
                self.iface.messageBar().pushMessage('Geomapia Terrain', _t('gt762'), duration=4)
            return
        if not manual:
            if not self.enabled():
                return
            try:
                last = float(self.settings.value(SET+'last_attempt', 0))
            except (ValueError, TypeError):
                last = 0
            now = time.time()
            if 0 <= now-last < 86400:
                return
        self.settings.setValue(SET+'last_attempt', time.time())
        self.manual = bool(manual)
        self.timed_out = False
        try:
            req = QNetworkRequest(QUrl(API))
            req.setRawHeader(b'Accept', b'application/vnd.github+json')
            req.setRawHeader(b'User-Agent', b'GeomapiaTerrain-update-check')
            req.setRawHeader(b'X-GitHub-Api-Version', b'2022-11-28')
            # Use QGIS network/proxy settings; no auth token or project data is sent.
            req.setAttribute(QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.AlwaysNetwork)
            if hasattr(QNetworkRequest, 'RedirectPolicyAttribute'):
                req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
            self.reply = QgsNetworkAccessManager.instance().get(req)
            self.reply.setReadBufferSize(2_000_001)
            self.reply.readyRead.connect(self.guard_size)
            self.reply.finished.connect(self.finished)
            self.deadline.start(15000)
        except Exception as e:
            self._cancel_reply()
            if manual:
                self.info(_t('gt765') + str(e))

    def guard_size(self):
        if self.reply is not None and self.reply.bytesAvailable() > 2_000_000:
            self.reply.abort()

    def timeout(self):
        if self.reply is not None:
            self.timed_out = True
            self.reply.abort()

    def _cancel_reply(self):
        self.deadline.stop()
        reply, self.reply = self.reply, None
        if reply is not None:
            try:
                reply.finished.disconnect(self.finished)
            except (TypeError, RuntimeError):
                pass
            reply.abort()
            reply.deleteLater()

    def stop(self):
        self.stopped = True
        self.startup.stop(); self.periodic.stop()
        self._cancel_reply()
        self.clear_notice()

    def info(self, message):
        self.iface.messageBar().pushMessage('Geomapia Terrain', message, duration=8)

    def finished(self):
        reply, self.reply = self.reply, None
        self.deadline.stop()
        if reply is None:
            return
        manual = self.manual
        result = None
        error = None
        try:
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            if self.timed_out:
                raise ValueError(_t('gt766'))
            if status == 404:
                raise ValueError(_t('gt767'))
            if status in (403,429):
                raise ValueError(_t('gt768'))
            if reply.error() != QNetworkReply.NoError or status != 200:
                raise ValueError(_t('gt769') + str(status or '—') + ').')
            if reply.url().toString() != API:
                raise ValueError(_t('gt770'))
            raw = bytes(reply.readAll())
            if len(raw) > 2_000_000:
                raise ValueError(_t('gt771'))
            result = release_info(json.loads(raw.decode('utf-8')), installed_version())
        except Exception as e:
            error = str(e)
        finally:
            reply.deleteLater()
        if self.stopped or (not manual and not self.enabled()):
            return
        if error:
            if manual:
                self.info(_t('gt765')+error)
            return
        if result is None:
            if manual:
                self.info(_t('gt772'))
            return
        if not manual and self.settings.value(SET+'ignored_version','',type=str)==result['version']:
            return
        self.clear_notice()
        if manual:
            self.offer(result)
        else:
            # Automatic checks never interrupt a running geographic treatment.
            bar = self.iface.messageBar()
            self.notice = bar.createMessage('Geomapia Terrain', _t('gt774')+result['version']+_t('gt775'))
            button = QPushButton(_t('gt776'), self.notice)
            button.clicked.connect(lambda checked=False: self.open_notice(result))
            self.notice.layout().addWidget(button)
            bar.pushWidget(self.notice, duration=0)

    def clear_notice(self):
        notice, self.notice = self.notice, None
        if notice is not None:
            try:
                self.iface.messageBar().popWidget(notice)
            except (RuntimeError, TypeError):
                pass

    def open_notice(self, result):
        self.clear_notice()
        self.offer(result)

    def offer(self, result):
        # Plain text for remote release notes: no markup or remote images.
        box = QMessageBox(self.iface.mainWindow())
        from qgis.PyQt.QtCore import Qt
        box.setTextFormat(Qt.PlainText)
        box.setWindowTitle(_t('gt777'))
        box.setText(_t('gt778')+result['version'])
        box.setInformativeText(_t('gt779')+installed_version()+_t('gt780'))
        # Keep the publisher's notes accessible without translating third-party text.
        from qgis.PyQt.QtWidgets import QPlainTextEdit
        details = QPlainTextEdit(box)
        details.setReadOnly(True)
        details.setPlainText(result['notes'])
        details.setMaximumHeight(155)
        details.setMinimumWidth(320)
        box.layout().addWidget(details, box.layout().rowCount(), 0, 1,
                               box.layout().columnCount())
        download = box.addButton(_t('gt781'), QMessageBox.AcceptRole)
        notes = box.addButton(_t('gt782'), QMessageBox.ActionRole)
        ignore = box.addButton(_t('gt783'), QMessageBox.ActionRole)
        later = box.addButton(_t('gt784'), QMessageBox.RejectRole)
        box.setDefaultButton(later)
        box.setEscapeButton(later)
        box.exec_()
        choice = box.clickedButton()
        if choice == download:
            QDesktopServices.openUrl(QUrl(result['download']))
        elif choice == notes:
            QDesktopServices.openUrl(QUrl(result['page']))
        elif choice == ignore:
            self.settings.setValue(SET+'ignored_version', result['version'])
