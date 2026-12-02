import weakref
import logging
from fsbc.util import unused
from fsui.qt import Qt, QWidget, QPainter
from fsui.qt.helpers import QParent
from fsui.qt.widget import Widget

logger = logging.getLogger(__name__)


class Panel(Widget):
    def __init__(self, parent, paintable=False):
        unused(paintable)
        super().__init__(parent)
        self.set_widget(WidgetWithEventHandlers(QParent(parent), self))
        self._widget.move(0, 2000)
        self._widget.setAutoFillBackground(True)

        self._parent = weakref.ref(parent)
        self.layout = None
        self._painter = None

        self._ignore_next_left_down_event = False

    def on_left_down(self):
        pass

    def on_left_up(self):
        pass

    def on_left_dclick(self):
        pass

    def on_mouse_motion(self):
        pass

    def on_paint(self):
        pass

    def create_dc(self):
        from .DrawingContext import DrawingContext

        return DrawingContext(self._painter)

    def on_mouse_enter(self):
        pass

    def on_mouse_leave(self):
        pass

    def on_key_press(self, event):
        pass

    def add(self, child):
        if hasattr(self, "set_layout"):
            self.set_layout(child)
        else:
            self.layout = child


# noinspection PyProtectedMember
class WidgetWithEventHandlers(QWidget):
    def __init__(self, parent, owner):
        super().__init__(parent)
        self._owner = owner

    def owner(self):
        return self._owner

    def paintEvent(self, event):
        self.owner()._painter = QPainter(self)
        self.owner()._painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            self.owner().on_paint()
        except Exception:
            logger.exception("Painting failed")
        finally:
            self.owner()._painter = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            # A temp code is made in case _ignore_next_left_down_event is
            # altered inside on_left_down.
            ignore = self.owner()._ignore_next_left_down_event
            self.owner()._ignore_next_left_down_event = False
            if ignore:
                logger.debug("_ignore_next_left_down_event was True %s", self)
            else:
                self.owner().on_left_down()

    def keyPressEvent(self, event):
        self.owner().on_key_press(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.owner().on_left_up()

    def mouseMoveEvent(self, event):
        self.owner().on_mouse_motion()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.owner().on_left_dclick()

    def showEvent(self, event):
        self.owner().on_resize()

    def resizeEvent(self, event):
        self.owner().on_resize()

    def enterEvent(self, _):
        self.owner().on_mouse_enter()

    def leaveEvent(self, _):
        self.owner().on_mouse_leave()
