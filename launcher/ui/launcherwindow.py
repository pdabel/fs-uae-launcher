import logging
import sys
import weakref

import fsgs as fsgs_module
import fstd.desktop
import fsui
import launcher.ui
from fsbc.application import Application
from fsbc.util import unused
from fsgs.context import default_context
from fsgs.ogd.locker import is_locker_enabled
from launcher.i18n import gettext
from launcher.implicit_handler import ImplicitConfigHandler
from launcher.launcher_config import LauncherConfig
from launcher.launcher_settings import LauncherSettings
from launcher.launcher_signal import LauncherSignal
from launcher.option import Option
from launcher.panels.additionalconfigpanel import AdditionalConfigPanel
from launcher.panels.cdpanel import CDPanel
from launcher.panels.displaysettingspanel import DisplaySettingsPanel
from launcher.panels.expansionspanel import ExpansionsPanel
from launcher.panels.floppiespanel import FloppiesPanel
from launcher.panels.harddrivespanel import HardDrivesPanel
from launcher.panels.inputpanel import InputPanel
from launcher.panels.mainpanel import MainPanel
from launcher.panels.romrampanel import RomRamPanel
from launcher.ui.aboutdialog import AboutDialog
from launcher.ui.book import Book
from launcher.ui.bottombar.GameInfoPanel import GameInfoPanel
from launcher.ui.bottombar.ScreenshotsPanel import ScreenshotsPanel
from launcher.ui.config.configscrollarea import ConfigScrollArea
from launcher.ui.ConfigurationsPanel import ConfigurationsPanel
from launcher.ui.kickstartimportdialog import KickstartImportDialog
from launcher.ui.skin import Skin
from launcher.ui.statusbar.StatusBar import StatusBar
from launcher.update_manager import UpdateManager
from workspace.apps.adf_creator_app import ADFCreatorWindow
from workspace.apps.hdf_creator_app import HDFCreatorWindow
from workspace.apps.locker_uploader import LockerUploaderWindow
from workspace.apps.login import LoginWindow
from workspace.apps.logout import LogoutWindow
from workspace.apps.refresh import RefreshWindow

logger = logging.getLogger(__name__)


# noinspection PyMethodMayBeStatic
class LauncherWindow(fsui.Window):
    @classmethod
    def open(cls, parent=None):
        return fsui.open_window_instance(cls, parent)

    @classmethod
    def current(cls):
        return fsui.current_window_instance(cls)

    def __init__(self, fsgs=None):
        LauncherWindow._current = weakref.ref(self)
        # Old name
        if fsgs is not None:
            self.fsgs = fsgs
        else:
            self.fsgs = default_context()
        # New name
        self.gsc = self.fsgs

        from launcher.launcherapp import LauncherApp

        LauncherApp.pre_start()

        border = True
        if launcher.ui.get_screen_size()[1] <= 768:
            if fstd.desktop.is_running_gnome_3():
                border = False
                if "--window-border" in sys.argv:
                    border = True
        if "--no-window-border" in sys.argv:
            border = False

        if fsgs_module.product == "OpenRetro":
            app_name = "OpenRetro Launcher"
        else:
            app_name = "FS-UAE Launcher"
        title = f"{app_name} {Application.instance().version}"

        fsui.Window.__init__(
            self, None, title, border=border, separator=False, menu=False
        )
        Skin.set_background_color(self)

        # The dashboard shows books[1] (library) and books[2] (editor).
        self.books = [None]
        for column in (1, 2):
            book = Book(self)
            Skin.set_background_color(book)
            self.books.append(book)
            self.add_column_content(column)

        if launcher.ui.get_screen_size()[1] >= 720:
            self.screenshots_panel = ScreenshotsPanel(self)
            self.game_info_panel = GameInfoPanel(self)
        else:
            self.screenshots_panel = None

        self.status_bar = StatusBar(self)

        self.install_dashboard()

        LauncherSignal.add_listener("scan_done", self)
        LauncherSignal.add_listener("setting", self)

        self.update_title()
        self.check_for_update_once()
        self.implicit_config_handler = ImplicitConfigHandler(self)

    def install_dashboard(self):
        from fsui.qt import QWidget, Qt
        from launcher.ui.dashboard import Dashboard

        for child in self.real_widget().findChildren(
            QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly
        ):
            child.hide()
        self.dashboard = Dashboard(self)
        self.layout = fsui.VerticalLayout()
        self.layout.add(self.dashboard, fill=True, expand=True)
        self.dashboard.show()
        self.move_to_preferred_screen()
        geometry = self.real_window().screen().availableGeometry()
        self.real_window().setMinimumSize(1000, 720)
        self.set_size(
            (min(1920, geometry.width()), min(1040, geometry.height()))
        )
        self.center_on_screen()
        self.configurations_panel.text_field.focus()
        self.maximize()

    def move_to_preferred_screen(self):
        from fsui.qt import init_qt
        from fsgs.displays import screen_index

        application = init_qt()
        screens = application.screens()
        target = screen_index(
            screens,
            LauncherSettings.get("launcher_monitor"),
            application.primaryScreen(),
        )
        if target is None:
            return
        window = self.real_window()
        window.winId()
        window_handle = window.windowHandle()
        if window_handle is not None:
            window_handle.setScreen(screens[target])

    def on_destroy(self):
        logger.debug("LauncherWindow.on_destroy")
        LauncherSignal.remove_listener("scan_done", self)
        LauncherSignal.remove_listener("setting", self)

    checked_for_update = False

    @classmethod
    def check_for_update_once(cls):
        if cls.checked_for_update:
            return
        UpdateManager.run_update_check()
        cls.checked_for_update = True

    def on_scan_done_signal(self):
        logger.debug("LauncherWindow.on_scan_done_signal")
        LauncherConfig.update_kickstart()

    def update_title(self):
        auth = LauncherSettings.get(Option.DATABASE_AUTH)
        if auth:
            username = LauncherSettings.get(Option.DATABASE_USERNAME)
            login_info = username
        else:
            login_info = gettext("Not logged in")
        if fsgs_module.product == "OpenRetro":
            app_name = "OpenRetro Launcher"
        else:
            app_name = "FS-UAE Launcher"
        title = f"{app_name} {Application.instance().version} ({login_info})"
        self.set_title(title)

    def on_setting(self, key, value):
        if key == Option.DATABASE_AUTH:
            self.update_title()
        elif key == "launcher_monitor":
            self.move_to_preferred_screen()
            self.center_on_screen()
        else:
            unused(value)

    def add_column_content(self, column):
        if column == 1:
            self.configurations_panel = self.add_page(
                column, ConfigurationsPanel
            )
        elif column == 2:
            self.add_page(column, MainPanel)
            self.add_page(column, FloppiesPanel)
            self.add_page(column, CDPanel)
            self.add_page(column, HardDrivesPanel)
            self.add_scroll_page(column, RomRamPanel)
            self.add_page(column, InputPanel)
            self.add_scroll_page(column, ExpansionsPanel)
            self.add_scroll_page(column, DisplaySettingsPanel)
            self.add_scroll_page(column, AdditionalConfigPanel)
        self.books[column].set_page(0)

    def create_menu(self):
        menu = fsui.PopupMenu()

        if LauncherSettings.get(Option.DATABASE_AUTH):
            menu.add_item(
                gettext("Update Game Database"), self.on_update_game_database
            )
        menu.add_item(
            gettext("Update File Database"), self.on_update_file_database
        )

        menu.add_separator()

        menu.add_item(gettext("ADF Creator"), self.on_adf_creator)
        menu.add_item(gettext("HDF Creator"), self.on_hdf_creator)
        if LauncherSettings.get(Option.NETPLAY_FEATURE) != "0":
            menu.add_item(gettext("Net Play"), self.on_net_play)

        menu.add_separator()
        menu.add_item(
            gettext("Import Kickstarts") + "...", self.on_import_kickstarts
        )
        menu.add_item(
            gettext("Amiga Forever Import") + "...", self.on_import_kickstarts
        )

        menu.add_separator()
        self.add_user_menu_content(menu)

        menu.add_separator()

        if LauncherSettings.get(Option.LAUNCHER_SETUP_WIZARD_FEATURE):
            menu.add_item(
                gettext("Setup Wizard") + "...", self.on_setup_wizard
            )

        menu.add_preferences_item(gettext("Settings"), self.on_settings_button)

        menu.add_separator()
        menu.add_item(
            gettext("About {name}").format(name="OpenRetro.org"),
            self.on_what_is_this,
        )
        if fsgs_module.product == "OpenRetro":
            app_name = "OpenRetro Launcher"
        else:
            app_name = "FS-UAE Launcher"
        menu.add_about_item(
            gettext("About {name}").format(name=app_name), self.on_about
        )

        menu.add_separator()
        menu.add_about_item(gettext("Quit"), self.on_quit)
        return menu

    def add_page(self, column, content_class):
        book = self.books[column]
        instance = content_class(book)
        book.add_page(instance)
        return instance

    def add_scroll_page(self, column, content_class):
        book = self.books[column]
        instance = ConfigScrollArea(book)
        instance.set_widget(content_class(instance))
        book.add_page(instance)
        return instance

    def add_user_menu_content(self, menu):
        if LauncherSettings.get(Option.DATABASE_AUTH):
            if is_locker_enabled():
                menu.add_item(
                    gettext("Upload Files to OpenRetro Locker"),
                    self.on_upload_locker_files,
                )
            menu.add_item(gettext("Log Out"), self.on_log_out)
        else:
            menu.add_item(gettext("Log In / Register"), self.on_log_in)

    def on_log_in(self):
        logger.debug("on_log_in")
        LoginWindow.open(self)

    def on_log_out(self):
        logger.debug("on_log_out")
        LogoutWindow.open(self)

    def on_what_is_this(self):
        logger.debug("on_what_is_this")
        fstd.desktop.open_url_in_browser("https://openretro.org/about")

    def on_scan_button(self):
        from .scan import ScanDialog

        ScanDialog(self.get_window()).show()

    def on_settings_button(self):
        from launcher.settings.settings_dialog import SettingsDialog

        SettingsDialog.open(self)

    def on_setup_wizard(self):
        from launcher.setup.setupwizarddialog import SetupWizardDialog

        SetupWizardDialog.open(self)

    def on_about(self):
        dialog = AboutDialog(self.get_window())
        dialog.show()

    def on_quit(self):
        self.close()

    def on_import_kickstarts(self):
        KickstartImportDialog(self.get_window()).show()

    def on_update_file_database(self):
        self.on_scan_button()

    def on_update_game_database(self):
        RefreshWindow.open(self)

    def on_upload_locker_files(self):
        logger.debug("on_upload_locker_files")
        LockerUploaderWindow.open(self)

    def on_adf_creator(self):
        logger.debug("on_adf_creator")
        ADFCreatorWindow.open(self)

    def on_hdf_creator(self):
        logger.debug("on_hdf_creator")
        HDFCreatorWindow.open(self)

    def on_net_play(self):
        logger.debug("on_net_play")
        self.dashboard.show_netplay()
