import logging
from weakref import ref
from .qt import Qt, QSignal

logger = logging.getLogger(__name__)

_windows: set = set()


# noinspection PyPep8Naming
def WindowBase(BaseClass):

    # noinspection PyPep8Naming
    class WindowBaseImplementation(BaseClass):

        closed = QSignal()

        def __init__(self, parent, *args, title="", border=True, **kwargs):
            super().__init__(parent, *args, **kwargs)

            self.setWindowTitle(title)

            self.layout = None
            self._size_specified = False
            self.already_closed = False
            self.close_listeners = []
            _windows.add(self)
            self.destroyed.connect(self.__destroyed)
            self.closed.connect(self.__closed)
            self._window = ref(self)
            self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            if not border:
                self.setWindowFlags(
                    Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.NoDropShadowWindowHint
                )
            self._centered_on_initial_show = False
            if hasattr(self, "accepted"):
                self.accepted.connect(self.__accepted)
            if hasattr(self, "rejected"):
                self.rejected.connect(self.__rejected)

        def center_on_initial_show(self):
            if self._centered_on_initial_show:
                return
            if self.layout and not self._size_specified:
                self.set_size(self.layout.get_min_size())
            self.on_resize()
            self.center_on_parent()
            self._centered_on_initial_show = True

        def __closed(self):
            logger.debug("%s.__closed", self)
            _windows.remove(self)

        def __destroyed(self):
            logger.debug("%s.__destroyed", self)

        def get_parent(self):
            return None

        def add_close_listener(self, function):
            self.closed.connect(function)

        def get_window(self):
            return self

        def get_container(self):
            return self

        def set_icon(self, icon):
            self.setWindowIcon(icon.qicon())

        def set_icon_from_path(self, _):
            pass

        def get_position(self):
            return self.pos().x(), self.pos().y()

        def set_position(self, position):
            self.move(position[0], position[1])

        def get_size(self):
            return self.width(), self.height()

        def set_size(self, size):
            self._size_specified = True
            self.resize(size[0], size[1])

        def get_title(self):
            return self.windowTitle()

        def set_title(self, title):
            self.setWindowTitle(title)

        def is_maximized(self):
            return self.windowState() == Qt.WindowState.WindowMaximized

        def maximize(self, maximize=True):
            if maximize:
                self.showMaximized()
            else:
                self.setWindowState(Qt.WindowState.WindowNoState)

        def minimize(self):
            self.setWindowState(Qt.WindowState.WindowMinimized)

        def get_window_center(self):
            return self.x() + self.width() // 2, self.y() + self.height() // 2

        def center_on_parent(self):
            real_parent = self.parent()
            if real_parent:
                pp = real_parent.x(), real_parent.y()
                ps = real_parent.width(), real_parent.height()
                ss = self.get_size()
                self.move(
                    pp[0] + (ps[0] - ss[0]) // 2, pp[1] + (ps[1] - ss[1]) // 2
                )

        def center_on_screen(self):
            frect = self.frameGeometry()
            frect.moveCenter(self.screen().availableGeometry().center())
            self.move(frect.topLeft())

        def set_background_color(self, color):
            p = self.palette()
            p.setColor(self.backgroundRole(), color)
            self.setPalette(p)

        def is_shown(self):
            return self.isVisible()

        def showEvent(self, _):
            if self.layout and not self._size_specified:
                self.set_size(self.layout.get_min_size())
            self.on_resize()

        def raise_and_activate(self):
            self.raise_()
            self.activateWindow()

        def on_close(self):
            pass

        def closeEvent(self, event):
            logger.debug("%s.closeEvent", self)
            event.accept()
            self.__on_close()

        def __rejected(self):
            logger.debug("%s.__rejected", self)
            self.__on_close()

        def __accepted(self):
            logger.debug("%s.__accepted", self)
            self.__on_close()

        def __on_close(self):
            logger.debug("WindowMixin.cleanup_on_close_event")
            if self.already_closed:
                logger.debug("Looks like a duplicate event, ignoring this one")
                return

            self.closed.emit()
            self.on_close()

            self.already_closed = True

        def resizeEvent(self, _):
            self.on_resize()

        def on_resize(self):
            if self.layout:
                self.layout.set_size(self.get_size())
                self.layout.update()

        def close(self):
            # keep this method override, it is here so references to
            # object.close can be connected to signals
            super().close()

    return WindowBaseImplementation
