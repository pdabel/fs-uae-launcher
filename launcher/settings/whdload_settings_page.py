import fsui
from launcher.i18n import gettext
from launcher.settings.settings_page import SettingsPage


class WHDLoadSettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent)
        title = gettext("WHDLoad")
        self.add_header(title)

        label = fsui.MultiLineLabel(
            self.content_parent,
            gettext(
                "The following options only apply when you use the automatic "
                "WHDLoad support in FS-UAE Launcher, for example in relation with "
                "the online game database."
            ),
            640,
        )
        self.content_layout.add(label, fill=True, margin_top=0)

        self.add_option("whdload_preload")
        self.add_option("whdload_splash_delay")
        self.add_option("whdload_quit_key")
