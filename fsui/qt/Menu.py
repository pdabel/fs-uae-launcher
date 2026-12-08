from fsui.qt import QMenu


class Menu:
    def __init__(self):
        self.qmenu = QMenu()

    def is_open(self):
        return self.qmenu.isVisible()

    def close(self):
        self.qmenu.close()

    def add_item(self, text, function=None, item_id=-1):
        text = text.replace("&", "&&")

        action = self.qmenu.addAction(text)
        if function is not None:
            action.triggered.connect(function)

    def add_about_item(self, text, function):
        self.add_item(text, function)

    def add_preferences_item(self, text, function):
        self.add_item(text, function)

    def add_separator(self):
        self.qmenu.addSeparator()
