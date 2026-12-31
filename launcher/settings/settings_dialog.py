import fsgs
import fsui
from fsui.qt.qt import theme_applied
from launcher.i18n import gettext
from launcher.launcher_settings import LauncherSettings
from launcher.launcher_signal import LauncherSignal
from launcher.option import Option
from launcher.settings.advanced_settings_page import AdvancedSettingsPage
from launcher.settings.advanced_video_settings import AdvancedVideoSettingsPage
from launcher.settings.audio_settings_page import AudioSettingsPage
from launcher.settings.fs_uae_settings_page import FSUAESettingsPage
from launcher.settings.gamedatabasesettingspage import GameDatabaseSettingsPage
from launcher.settings.joystick_settings_page import JoystickSettingsPage
from launcher.settings.keyboard_settings_page import KeyboardSettingsPage
from launcher.settings.language_settings_page import LanguageSettingsPage
from launcher.settings.launchersettingspage import LauncherSettingsPage
from launcher.settings.mouse_settings_page import MouseSettingsPage
from launcher.settings.netplay_settings_page import NetplaySettingsPage
from launcher.settings.plugins_settings_page import PluginsSettingsPage
from launcher.settings.scan_settings_page import ScanSettingsPage
from launcher.settings.video_settings_page import VideoSettingsPage
from launcher.settings.whdload_settings_page import WHDLoadSettingsPage
from launcher.ui.pageddialog import PagedDialog

SPACE = ""
# Room to leave for the window frame, whose size is unknown before it shows.
TITLE_BAR_HEIGHT = 40


class _FooterNote(fsui.Label):
    """Clipped in a narrow window, so that it cannot widen the page."""

    def get_min_width(self):
        return 0


class SettingsDialog(PagedDialog):
    @classmethod
    def open(cls, parent=None):
        return fsui.open_window_instance(cls, parent)

    def __init__(self, parent, index=0):
        PagedDialog.__init__(
            self,
            parent,
            f"{gettext('Settings')} - {fsgs.product} Launcher",
        )

        self.add_page(
            gettext("Common"),
            LanguageSettingsPage,
            "fa5s.globe",
            bold=True,
        )
        self.add_page(
            gettext("Controllers"),
            JoystickSettingsPage,
            "fa5s.gamepad",
        )
        self.add_page(
            gettext("Plugins"),
            PluginsSettingsPage,
            "fa5s.cog",
        )
        self.add_page(
            gettext("Advanced"),
            AdvancedSettingsPage,
            "fa5s.cog",
        )
        self.add_page(
            "FS-UAE",
            FSUAESettingsPage,
            "fa5s.microchip",
            bold=True,
        )
        self.add_page(
            gettext("Keyboard"),
            KeyboardSettingsPage,
            "fa5s.keyboard",
        )
        self.add_page(
            gettext("Mouse"),
            MouseSettingsPage,
            "fa5s.mouse",
        )
        self.add_page(
            gettext("Audio"),
            AudioSettingsPage,
            "fa5s.volume-up",
        )
        self.add_page(
            gettext("Video"),
            VideoSettingsPage,
            "fa5s.desktop",
        )
        self.add_page(
            gettext("Advanced Video"),
            AdvancedVideoSettingsPage,
            "fa5s.desktop",
        )
        self.add_page(
            f"{fsgs.product} Launcher",
            LauncherSettingsPage,
            "fa5s.home",
            bold=True,
        )
        self.add_page(
            gettext("File Database"),
            ScanSettingsPage,
            "fa5s.folder-open",
        )
        self.add_page(
            gettext("Game Database"),
            GameDatabaseSettingsPage,
            "fa5s.database",
        )
        if LauncherSettings.get(Option.NETPLAY_FEATURE) != "0":
            self.add_page(
                gettext("Net Play"),
                NetplaySettingsPage,
                "fa5s.network-wired",
            )
        self.add_page("WHDLoad", WHDLoadSettingsPage, "fa5s.hdd")

        # Old texts
        gettext("Advanced")

        self._style_navigation()

        last_index = self.get_page_index_by_title(
            LauncherSettings.get("last_settings_page")
        )
        index = last_index or index
        self.list_view.set_index(index)

        defaults_button = fsui.Button(self, gettext("Reset to Defaults"))
        defaults_button.activated.connect(self.__defaults_activated)
        self.button_layout.insert(0, defaults_button, fill=True)

        defaults_label = _FooterNote(
            self, gettext("Choices marked with (*) is the default setting")
        )
        # The large share leaves next to nothing for the spacer that some
        # themes put before their Close button.
        self.button_layout.insert(
            1, defaults_label, margin_left=20, expand=100
        )

        if fsui.theme_variant == "modern":
            width, height = 1000, 720
        elif fsui.theme_variant in ("windows311", "workbench"):
            width, height = 1100, 720
        else:
            width, height = 940, 560
        # Fit a small screen, title bar included; the pages scroll.
        available = self.real_window().screen().availableGeometry()
        self.set_size(
            (
                min(width, available.width()),
                min(height, available.height() - TITLE_BAR_HEIGHT),
            )
        )

        self.closed.connect(self.__closed)
        self.page_changed.connect(self.__page_changed)
        theme_applied.connect(self._style_navigation)

    def _style_navigation(self):
        from launcher.ui.navigation_icons import navigation_icon

        for index, item in enumerate(self.page_titles):
            self.list_view.model().item(index).setIcon(
                navigation_icon(item["icon_name"])
            )

    def __page_changed(self):
        index = self.get_index()
        LauncherSettings.set("last_settings_page", self.get_page_title(index))

    def __closed(self):
        theme_applied.disconnect(self._style_navigation)
        LauncherSignal.broadcast("settings_updated")

    def __defaults_activated(self):
        self.page.reset_to_defaults()
