# SPDX-License-Identifier: GPL-2.0-or-later
"""Plugin-scoped Qt translator. The host Qt translator is never replaced."""
import re
from pathlib import Path
from xml.etree import ElementTree

SETTING = 'GeomapiaTerrain/language'
LANGUAGES = {'fr': 'Français', 'en': 'English'}
CONTEXT = 'GeomapiaTerrain'
_current = None
_translator = None
_fallback = {}
_tokens = re.compile(r'@(\d+)')


def preference():
    from qgis.PyQt.QtCore import QSettings
    value = QSettings().value(SETTING, 'auto', type=str)
    return value if value in LANGUAGES else 'auto'


def effective():
    from qgis.core import QgsApplication
    from qgis.PyQt.QtCore import QSettings, QLocale
    chosen = preference()
    if chosen != 'auto':
        return chosen
    # The running application reports its actual UI locale, even with a
    # regional number format different from the language used for menus.
    locale = QgsApplication.locale()
    if not locale:
        settings = QSettings()
        if settings.value('locale/overrideFlag', False, type=bool):
            locale = settings.value('locale/userLocale', '', type=str)
    code = re.split('[-_.@]', locale or QLocale().name())[0].lower()
    return code if code in LANGUAGES else 'en'


def activate():
    global _current, _translator, _fallback
    try:
        from qgis.PyQt.QtCore import QTranslator
        code = effective()
    except ImportError:
        QTranslator = None
        code = 'en'
    if _current == code:
        return code
    stem = Path(__file__).parent / 'i18n' / ('terrain_' + code)
    translator = QTranslator() if QTranslator else None
    fallback = {}
    if translator is None or not translator.load(str(stem.with_suffix('.qm'))):
        translator = None
        root = ElementTree.parse(stem.with_suffix('.ts'))
        fallback = {m.findtext('source'): m.findtext('translation')
                    for m in root.findall('context/message')}
    _translator, _fallback, _current = translator, fallback, code
    return code


def choose(value):
    from qgis.PyQt.QtCore import QSettings
    if value != 'auto' and value not in LANGUAGES:
        raise ValueError(value)
    settings = QSettings()
    settings.setValue(SETTING, value)
    settings.sync()
    return activate()


def language():
    return _current or activate()


def tr(key, *values):
    language()
    text = (_translator.translate(CONTEXT, key) if _translator is not None
            else _fallback[key])
    if not text:
        raise KeyError(key)
    if values:
        return _tokens.sub(lambda m: str(values[int(m.group(1))]), text)
    return text


def decimal(text):
    return text.replace('.', ',') if language() == 'fr' else text



def ask(parent, title, message, buttons, default):
    """Use the plugin language even when QGIS uses a different Qt locale."""
    from qgis.PyQt.QtWidgets import QMessageBox
    from qgis.PyQt.QtCore import Qt
    box = QMessageBox(QMessageBox.Question, title, message, buttons, parent)
    box.setTextFormat(Qt.PlainText)
    box.button(QMessageBox.Yes).setText(tr('yes'))
    box.button(QMessageBox.No).setText(tr('no'))
    box.setDefaultButton(default)
    return box.exec_()


def select_item(parent, title, label, items, index, editable):
    from qgis.PyQt.QtWidgets import QInputDialog
    dialog = QInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setComboBoxItems(items)
    dialog.setComboBoxEditable(editable)
    dialog.setTextValue(items[index])
    dialog.setCancelButtonText(tr('cancel'))
    dialog.setOkButtonText('OK')
    accepted = bool(dialog.exec_())
    return dialog.textValue(), accepted

