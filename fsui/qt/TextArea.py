import logging

import fsui.qt
from .widget_mixin import WidgetMixin

logger = logging.getLogger(__name__)


class TextArea(fsui.qt.QTextEdit, WidgetMixin):

    changed = fsui.qt.Signal()

    def __init__(
        self, parent, text="", read_only=False, font_family=None, border=True
    ):
        fsui.qt.QTextEdit.__init__(self, "", parent.get_container())
        self.init_widget(parent)
        if not border:
            self.setFrameStyle(fsui.qt.QFrame.Shape.NoFrame)
        self.setReadOnly(read_only)
        if font_family:
            if font_family == "monospace":
                # Take only the family, so the point size is still inherited
                # from the application font (launcher_font_size).
                fixed = fsui.qt.QFontDatabase.systemFont(
                    fsui.qt.QFontDatabase.SystemFont.FixedFont
                )
                font = fsui.qt.QFont(fixed.family())
                if not fsui.qt.QFontInfo(font).fixedPitch():
                    # The offscreen macOS theme can return "monospace", which
                    # CoreText may resolve to a proportional font.
                    families = fsui.qt.QFontDatabase.families(
                        fsui.qt.QFontDatabase.WritingSystem.Latin
                    )
                    for family in families:
                        if fsui.qt.QFontDatabase.isFixedPitch(family):
                            candidate = fsui.qt.QFont(family)
                            if fsui.qt.QFontInfo(candidate).fixedPitch():
                                font = candidate
                                break
                    else:
                        logger.warning(
                            "No fixed-pitch font found for text area"
                        )
            else:
                font = fsui.qt.QFont(font_family)
            self.setFont(font)
        if text:
            self.append_text(text)
        self.textChanged.connect(self.__text_changed)

    def get_text(self):
        return self.toPlainText()

    def set_text(self, text):
        self.setPlainText(text.replace("\n", "\r\n"))

    def append_text(self, text, color=None):
        if color is not None:
            self.setTextColor(fsui.qt.QColor(*color))
        else:
            self.setTextColor(
                self.palette().color(fsui.qt.QPalette.ColorRole.Text)
            )
        self.append(text.strip())
        self.moveCursor(fsui.qt.QTextCursor.MoveOperation.End)

    def scroll_to_start(self):
        self.moveCursor(fsui.qt.QTextCursor.MoveOperation.Start)

    def __text_changed(self):
        self.changed.emit()
