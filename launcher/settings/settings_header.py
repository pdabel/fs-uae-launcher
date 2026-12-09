import fsui


class SettingsHeader(fsui.Group):
    def __init__(self, parent, title):
        fsui.Group.__init__(self, parent)
        self.layout = fsui.HorizontalLayout()

        self.title_label = fsui.HeadingLabel(self, title)
        font = self.title_label.font()
        font.setPixelSize(25)
        font.setBold(True)
        self.title_label.setFont(font)
        self.layout.add(self.title_label, expand=True, fill=True)
