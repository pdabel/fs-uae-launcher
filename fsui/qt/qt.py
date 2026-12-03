import atexit
import functools
import logging
import os
import sys
import threading
import weakref

import fsbc.application
import fsbc.desktop
import fsboot
from fsbc.settings import Settings

logger = logging.getLogger(__name__)


def configure_qt_environment():
    os.environ.setdefault("QT_API", "pyside6")
    desktops = os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":")
    if sys.platform.startswith("linux") and "GNOME" in desktops:
        os.environ.setdefault("QT_QPA_PLATFORMTHEME", "generic")


configure_qt_environment()

# noinspection PyUnresolvedReferences, PyPackageRequirements
from qtpy.QtCore import *

# noinspection PyUnresolvedReferences, PyPackageRequirements
from qtpy.QtGui import *

# noinspection PyUnresolvedReferences, PyPackageRequirements
from qtpy.QtWidgets import *

# noinspection PyUnresolvedReferences, PyPackageRequirements
from qtpy.QtCore import Signal

# noinspection PyUnresolvedReferences, PyPackageRequirements
from qtpy.QtCore import Signal as QSignal

# noinspection PyUnresolvedReferences, PyPackageRequirements
from qtpy.QtCore import QtMsgType, qInstallMessageHandler

# noinspection PyUnresolvedReferences, PyPackageRequirements
from qtpy.QtOpenGL import *
from qtpy.QtOpenGLWidgets import *

# The launcher's theme setting (Option.LAUNCHER_THEME).
LAUNCHER_THEME = "launcher_theme"


def open_url_in_browser(url):
    logger.debug(f"open_url_in_browser {url}")
    # noinspection PyCallByClass,PyTypeChecker,PyArgumentList
    QDesktopServices.openUrl(QUrl(url))


class DesktopScreens:
    def screenCount(self):
        return len(QGuiApplication.screens())

    def screenGeometry(self, index):
        return QGuiApplication.screens()[index].geometry()


class QtBaseApplication(QApplication):
    def desktop(self):
        return DesktopScreens()


# QtSystemMsg has the same value as QtCriticalMsg, so it needs no entry.
_QT_LOG_LEVELS = {
    QtMsgType.QtDebugMsg: logging.DEBUG,
    QtMsgType.QtInfoMsg: logging.INFO,
    QtMsgType.QtWarningMsg: logging.WARNING,
    QtMsgType.QtCriticalMsg: logging.ERROR,
    QtMsgType.QtFatalMsg: logging.CRITICAL,
}

# Per thread, because Qt logs from any thread: one thread being inside the
# handler must not drop another thread's message.
_qt_handler_state = threading.local()


def _qt_message_handler(mode, context, message):
    """Send Qt's own messages through logging instead of bare stderr."""
    # Logging a message can itself make Qt log; drop that to avoid recursion.
    if getattr(_qt_handler_state, "active", False):
        return
    _qt_handler_state.active = True
    try:
        category = context.category
        if not category or category == "default":
            category = "qt"
        level = _QT_LOG_LEVELS.get(mode, logging.WARNING)
        # These repeat on every focus change, so keep them off the console.
        if category.startswith("qt.qpa.wayland.textinput"):
            level = logging.DEBUG
        logging.getLogger(category).log(level, f"{message}")
    except Exception:
        # Qt calls this from C++, where an exception has nowhere to go.
        pass
    finally:
        _qt_handler_state.active = False


@functools.lru_cache()
def init_qt():
    # Before the application exists, so its start-up messages are caught too.
    qInstallMessageHandler(_qt_message_handler)
    # Qt calling a Python handler while the interpreter is shutting down
    # segfaults, so hand messages back to Qt before then.
    atexit.register(qInstallMessageHandler, None)
    fsbc.desktop.set_open_url_in_browser_function(open_url_in_browser)
    qapplication = QtBaseApplication(sys.argv)
    initialize_qt_style(qapplication)
    return qapplication


def initialize_qt_style(qapplication):
    launcher_theme = Settings.instance().get(LAUNCHER_THEME)
    for argument in sys.argv[1:]:
        if argument.startswith("--launcher-theme="):
            launcher_theme = argument.split("=", 1)[1]
    if launcher_theme and resolve_launcher_theme(launcher_theme) is None:
        Settings.instance().set(LAUNCHER_THEME, "fusion-plain")
    apply_launcher_theme(
        qapplication,
        launcher_theme,
        Settings.instance().get("launcher_font_size"),
    )


# Widgets that render their own stylesheets register here and are re-styled
# after apply_launcher_theme replaces the application palette and QSS.
class ThemeListeners:
    def __init__(self):
        self._refs = []

    def connect(self, method):
        self._refs.append(weakref.WeakMethod(method))

    def disconnect(self, method):
        self._refs = [
            ref for ref in self._refs if ref() is not None and ref() != method
        ]

    def notify(self):
        alive = []
        for ref in self._refs:
            callback = ref()
            if callback is None:
                continue
            try:
                callback()
            except RuntimeError:
                # The underlying Qt object is gone; drop the listener.
                continue
            alive.append(ref)
        self._refs = alive


theme_applied = ThemeListeners()
_applied_launcher_theme = None


def applied_launcher_theme():
    """The launcher_theme value last applied, including a command-line one."""
    return _applied_launcher_theme


def _layout_owner(widget):
    try:
        owner = widget.owner
    except AttributeError:
        return None
    return owner() if callable(owner) else owner


def _run_relayout_step(step):
    # One broken layout must not stop the theme change or the other layouts.
    try:
        step()
    except RuntimeError:
        logger.exception("Relayout step failed")
    except Exception:
        logger.exception("Relayout step failed")


def relayout_widgets():
    """Re-run fsui layouts, which only refresh on show and resize.

    A font change alters minimum sizes without resizing the widgets, so
    owners get ``on_theme_changed`` to re-measure, then every layout runs.
    """
    # QApplication.setFont does not reliably reach already-created widgets;
    # each window passes the change on to its children.
    for widget in QApplication.topLevelWidgets():
        if widget.windowType() in (Qt.WindowType.Window, Qt.WindowType.Dialog):
            QApplication.sendEvent(
                widget, QEvent(QEvent.Type.ApplicationFontChange)
            )
    owners = []
    for top in QApplication.topLevelWidgets():
        for widget in [top] + top.findChildren(QWidget):
            owner = _layout_owner(widget)
            if owner is not None and owner not in owners:
                owners.append(owner)
    for owner in reversed(owners):
        hook = getattr(owner, "on_theme_changed", None)
        if hook is not None:
            _run_relayout_step(hook)
    for order in (reversed(owners), owners):
        for owner in order:
            _run_relayout_step(owner.on_resize)


def resolve_launcher_theme(launcher_theme):
    """Map a launcher_theme setting to (variant, skin); None if unknown."""
    from fsui.qt.modern_theme import SKINS

    themes = {
        "fusion-plain": ("plain", ""),
        "fusion-windows311": ("windows311", ""),
        "fusion-workbench": ("workbench", ""),
    }
    for skin in SKINS:
        themes["fusion-" + skin] = ("modern", skin)
    return themes.get(launcher_theme or "fusion-modern")


def theme_default_point_size(launcher_theme):
    """Point size a theme uses when launcher_font_size is not overridden."""
    variant, skin = resolve_launcher_theme(launcher_theme) or ("plain", "")
    size = 0
    if variant == "modern":
        from fsui.qt.modern_theme import default_font_size

        size = default_font_size(skin)
    elif variant in ("windows311", "workbench"):
        from fsui.qt.retro_theme import default_font_size

        size = default_font_size(variant)
    return (
        size
        or QFontDatabase.systemFont(
            QFontDatabase.SystemFont.GeneralFont
        ).pointSize()
    )


def apply_launcher_theme(qapplication, launcher_theme, font_size=""):
    """Apply a theme to a running application; unknown names mean Fusion."""
    fusion_variant, skin = resolve_launcher_theme(launcher_theme) or (
        "plain",
        "",
    )
    qapplication.setStyleSheet("")
    qapplication.setStyle(QStyleFactory.create("Fusion"))
    qapplication.setPalette(qapplication.style().standardPalette())
    qapplication.setFont(
        QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
    )
    if fusion_variant == "modern":
        from fsui.qt.modern_theme import apply_modern_theme

        apply_modern_theme(qapplication, skin)
    elif fusion_variant in ("windows311", "workbench"):
        from fsui.qt.retro_theme import apply_retro_theme

        apply_retro_theme(qapplication, fusion_variant)
    try:
        launcher_font_size = int(font_size)
    except (TypeError, ValueError):
        launcher_font_size = 0
    if launcher_font_size:
        font = qapplication.font()
        font.setPointSize(launcher_font_size)
        qapplication.setFont(font)

    import fsui

    fsui.theme = "fusion"
    fsui.theme_variant = fusion_variant
    fsui.theme_skin = skin
    global _applied_launcher_theme
    _applied_launcher_theme = launcher_theme
    theme_applied.notify()
    relayout_widgets()
