import logging

from fsui.qt import Qt, QSize, Signal, QFont
from fsui.qt import QListView, QStandardItemModel, QStandardItem
from .widget_mixin import WidgetMixin

logger = logging.getLogger(__name__)

BOLD_ROLE = Qt.ItemDataRole.UserRole + 1


class ListView(QListView, WidgetMixin):

    item_selected = Signal(object)
    item_activated = Signal(int)

    def __init__(self, parent, border=True):
        QListView.__init__(self, parent.get_container())
        self.init_widget(parent)
        self.viewport().installEventFilter(self.get_window())
        self.verticalScrollBar().installEventFilter(self.get_window())
        if not border:
            self.setFrameStyle(0)

        self._model = QStandardItemModel(self)
        self.setModel(self._model)
        selection_model = self.selectionModel()
        logger.debug("QListView selectionModel %s", selection_model)
        selection_model.selectionChanged.connect(self.__selection_changed)
        self.setEditTriggers(QListView.EditTrigger.NoEditTriggers)
        self.doubleClicked.connect(self.__double_clicked)
        self._row_height = 26

    def set_row_height(self, height):
        self._row_height = height

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Return:
            self.__double_clicked()
        else:
            super().keyPressEvent(event)

    def __double_clicked(self):
        index = self.get_index()
        if index is not None:
            self.on_activate_item(index)
            self.item_activated.emit(index)

    def on_activate_item(self, index):
        pass

    def __selection_changed(self):
        index = self.get_index()
        self.on_select_item(index)
        self.item_selected.emit(index)

    def set_default_icon(self, image):
        pass

    def set_items(self, items):
        self._model.clear()
        for item in items:
            if isinstance(item, str):
                self.add_item(item)
            elif isinstance(item, dict):
                label = item["label"]
                icon = item.get("icon", None)
                bold = item.get("bold", False)
                self.add_item(label, icon, bold)
            else:
                label, icon = item
                self.add_item(label, icon)

    def clear(self):
        self._model.clear()

    def add_item(self, label, icon=None, bold=False):
        item = QStandardItem(label)
        if icon:
            try:
                item.setIcon(icon.qicon(16))
            except TypeError:
                item.setIcon(icon.qicon)
        item.setData(bold, BOLD_ROLE)
        self._model.appendRow(item)
        self.refresh_items(self._model.rowCount() - 1)

    def refresh_items(self, row=None):
        """Re-apply row height and fonts, e.g. after a theme or font change."""
        rows = range(self._model.rowCount()) if row is None else [row]
        for index in rows:
            item = self._model.item(index)
            item.setSizeHint(QSize(-1, self._row_height))
            if item.data(BOLD_ROLE):
                font = self.font()
                font.setWeight(QFont.Weight.Bold)
                item.setFont(font)
            else:
                item.setData(None, Qt.ItemDataRole.FontRole)

    def get_item(self, index):
        return self._model.item(index).text()

    def get_item_count(self):
        return self._model.rowCount()

    def get_index(self):
        indices = self.selectionModel().selectedIndexes()
        if len(indices) == 0:
            return None
        return indices[0].row()

    def set_index(self, index):
        if index is None:
            index = -1
        idx = self._model.index(index, 0)
        self.scrollTo(idx)
        self.setCurrentIndex(idx)

    def select_item(self, index):
        self.set_index(index)

    def on_select_item(self, index):
        logger.debug("calling item_selected.emit")
        self.item_selected.emit(index)
