from launcher.i18n import gettext
from launcher.launcher_config import LauncherConfig
from launcher.launcher_settings import LauncherSettings
from launcher.ui.IconButton import IconButton


class NewButton(IconButton):
    def __init__(self, parent):
        super().__init__(parent, "16x16/new_button.png")
        self.set_tooltip(gettext("New Config"))

    def on_activate(self):
        self.new_config()

    @staticmethod
    def new_config():
        LauncherConfig.load_default_config()
        LauncherSettings.set("parent_uuid", "")
