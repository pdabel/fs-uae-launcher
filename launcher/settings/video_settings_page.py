import fsui
from fsui.qt import QParent
from launcher.i18n import gettext
from launcher.launcher_settings import LauncherSettings
from launcher.option import Option
from launcher.settings.display_controls import OptionalDisplayControlsDialog
from launcher.settings.settings_page import SettingsPage


class VideoSettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent, scrollable=True)
        gettext("Video Settings")
        title = gettext("Video")
        self.add_header(title)
        self.content_layout.add(
            fsui.MultiLineLabel(
                self.content_parent,
                gettext(
                    "These are global defaults. Quick Settings can override "
                    "them for individual games."
                ),
                640,
            ),
            fill=True,
            margin_bottom=10,
        )

        self.optional_controls_button = fsui.Button(
            self.content_parent, gettext("Optional display controls…")
        )
        self.optional_controls_button.activated.connect(
            self.on_optional_controls
        )
        self.content_layout.add(
            self.optional_controls_button, margin_bottom=10
        )
        self.options_on_page.add(Option.QUICK_SETTINGS_OPTIONS)

        self.add_option("fullscreen")
        self.add_option("monitor", gettext("Default game monitor"))

        self.add_section(gettext("Scaling & Filters"))
        self.add_option("zoom", gettext("Default zoom"))
        self.add_option("keep_aspect")

        self.add_option("scanlines")
        self.add_option("rtg_scanlines")
        self.add_option(Option.SCANLINES_DARK)
        self.add_option(Option.SCANLINES_LIGHT)

        self.add_section(gettext("Video Synchronization"))
        label = fsui.MultiLineLabel(
            self.content_parent,
            gettext(
                "Enabling the following option will synchronize the emulation "
                "to the display when the emulation refresh rate matches the "
                "screen refresh rate."
            ),
            640,
        )
        self.content_layout.add(label, fill=True, margin_top=0)
        self.video_sync_group = self.add_option(
            "video_sync", gettext("Default video synchronization")
        )

    def on_optional_controls(self):
        saved = LauncherSettings.get(Option.QUICK_SETTINGS_OPTIONS)
        selected = OptionalDisplayControlsDialog.choose(QParent(self), saved)
        if selected is not None and selected != saved:
            LauncherSettings.set(Option.QUICK_SETTINGS_OPTIONS, selected)
