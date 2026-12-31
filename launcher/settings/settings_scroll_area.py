import fsui
from fsui.qt import (
    QAbstractSpinBox,
    QComboBox,
    QEvent,
    QObject,
    QSlider,
    Qt,
)


class _WheelGuard(QObject):
    """Let the wheel scroll the page instead of changing the setting that
    happens to be under the pointer, unless that control has the focus."""

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Wheel and not watched.hasFocus():
            # An ignored wheel event goes on to the parent, which scrolls.
            event.ignore()
            return True
        return False


class SettingsScrollArea(fsui.VerticalScrollArea):
    """Scrolls a Settings page that does not fit the window.

    The page is never narrower than its widest row, so every row ends at the
    same place; a window too narrow for that scrolls sideways.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._wheel_guard = _WheelGuard(self)

    def get_min_width(self):
        # The page's own minimum width would make the dialog's layout wider
        # than the window, which puts the scroll bar out of sight.
        return 0

    def on_resize(self):
        child = self.get_child()
        if child is None:
            return
        # Fill the height as well, for pages with a list that expands.
        child.set_size(
            (
                max(self.viewport().width(), child.get_min_width()),
                max(self.viewport().height(), child.get_min_height()),
            )
        )

    def showEvent(self, event):
        super().showEvent(event)
        for control_type in (QComboBox, QAbstractSpinBox, QSlider):
            for control in self.findChildren(control_type):
                # The default policy focuses the control on a wheel event,
                # before the guard sees it. Installing twice is harmless.
                control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                control.installEventFilter(self._wheel_guard)
