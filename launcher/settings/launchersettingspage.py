import os

import fsboot
import fsgs
from launcher.settings.maintenance_settings_page import DefragmentDatabasesTask

import fsui
import qtawesome as qta
from fsbc.application import app
from fsui.qt import QPalette
from fsui.qt.qt import apply_launcher_theme, applied_launcher_theme
from fsui.common.spacer import Spacer
from fsui.extra.taskdialog import TaskDialog
from launcher.launcher_settings import LauncherSettings
from launcher.option import Option
from launcher.res import gettext
from launcher.settings.settings_page import SettingsPage
from launcher.settings.ui_scale import UIScaleSlider


class _HelpButtonSpacer(Spacer):
    """As wide as a help button, also after a theme or font change."""

    def __init__(self, help_button):
        super().__init__(0)
        self.help_button = help_button

    def get_min_width(self):
        return self.help_button.get_min_width()


class LauncherSettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent)
        self.add_header(f"{fsgs.product} Launcher")

        self.show_editor_checkbox = fsui.CheckBox(
            self.content_parent,
            gettext("Show configuration editor"),
            check=LauncherSettings.get(Option.LAUNCHER_SHOW_EDITOR) == "1",
        )
        self.show_editor_checkbox.changed.connect(self.on_show_editor_changed)
        self.content_layout.add(self.show_editor_checkbox, margin_bottom=10)
        self.options_on_page.add(Option.LAUNCHER_SHOW_EDITOR)

        theme_group = self.add_option(Option.LAUNCHER_THEME)
        self.theme_choice = theme_group.widget
        self.preview_label = fsui.MultiLineLabel(
            self.content_parent,
            gettext(
                "Theme and font changes are previewed immediately. Restart "
                "the launcher to refresh icons and window sizes."
            ),
            640,
        )
        self.content_layout.add(
            self.preview_label, fill=True, margin_bottom=10
        )
        self.restart_button = fsui.Button(
            self.content_parent, gettext("Restart Launcher")
        )
        palette = self.restart_button.widget().palette()
        self.restart_button.widget().setIcon(
            qta.icon(
                "fa5s.redo",
                color=palette.color(QPalette.ColorRole.ButtonText).name(),
            )
        )
        self.restart_button.set_tooltip(
            gettext("Restart to fully apply the selected theme and font")
        )
        self.restart_button.activated.connect(self.on_restart_button)
        self.ui_scale = UIScaleSlider(self.content_parent)
        self.content_layout.add(
            self.ui_scale, fill=True, margin_top=10, margin_bottom=10
        )
        self.options_on_page.add(Option.LAUNCHER_FONT_SIZE)
        self.content_layout.add(self.restart_button, margin_bottom=10)
        LauncherSettings.add_listener(self)

        self.add_option(Option.LAUNCHER_CLOSE_BUTTONS)

        self.add_section(gettext("Window Placement"))
        from launcher.settings.monitorbutton import MonitorChoice

        monitor_group = fsui.Group(self.content_parent)
        monitor_group.layout = fsui.HorizontalLayout()
        # Same columns as the add_option rows above. There is no help button
        # here, so the spacer keeps its place.
        monitor_group.label_layout = fsui.HorizontalLayout()
        monitor_group.label_layout.add(
            fsui.Label(
                monitor_group,
                gettext("Preferred launcher display") + ":",
            ),
        )
        monitor_group.layout.add(monitor_group.label_layout, margin_right=20)
        self.launcher_monitor_choice = MonitorChoice(
            monitor_group, setting_key="launcher_monitor"
        )
        self.options_on_page.add("launcher_monitor")
        monitor_group.layout.add(self.launcher_monitor_choice, expand=True)
        monitor_group.layout.add(
            _HelpButtonSpacer(theme_group.help_button), margin_left=10
        )
        self.align_labels_with(monitor_group)
        self.content_layout.add(
            monitor_group, fill=True, margin_top=10, margin_bottom=10
        )

        self.add_section(gettext("Data Location"))
        self.portable_checkbox = fsui.CheckBox(
            self.content_parent,
            gettext("Portable mode"),
            check=fsboot.is_portable(),
        )
        self.portable_checkbox.changed.connect(self.on_portable_changed)
        self.content_layout.add(self.portable_checkbox, margin_bottom=10)
        self.content_layout.add(
            fsui.MultiLineLabel(self.content_parent, fsboot.base_dir(), 640),
            fill=True,
        )
        self.portable_folder_button = fsui.Button(
            self.content_parent, gettext("Choose Data Folder...")
        )
        palette = self.portable_folder_button.widget().palette()
        self.portable_folder_button.widget().setIcon(
            qta.icon(
                "fa5s.folder-open",
                color=palette.color(QPalette.ColorRole.ButtonText).name(),
            )
        )
        self.portable_folder_button.enable(fsboot.is_portable())
        self.portable_folder_button.activated.connect(self.on_portable_folder)
        self.content_layout.add(self.portable_folder_button, margin_top=10)

        self.add_section(gettext("Maintenance"))
        label = fsui.MultiLineLabel(
            self.content_parent,
            gettext(
                "Defragmenting the databases will improve performance "
                "by ensuring that tables and indices are stored contiguously "
                "on disk. It will also reclaim some storage space."
            ),
            640,
        )
        self.content_layout.add(label, fill=True, margin_top=20)
        button = fsui.Button(
            self.content_parent, gettext("Defragment Databases")
        )
        button.activated.connect(self.on_defragment_button)
        self.content_layout.add(button, margin_top=20)

    def on_destroy(self):
        LauncherSettings.remove_listener(self)

    def on_setting(self, key, value):
        if key == Option.LAUNCHER_SHOW_EDITOR:
            with self.show_editor_checkbox.changed.inhibit:
                self.show_editor_checkbox.check(value == "1")
        elif key in (Option.LAUNCHER_THEME, Option.LAUNCHER_FONT_SIZE):
            self.preview_theme(theme_changed=key == Option.LAUNCHER_THEME)

    def on_show_editor_changed(self):
        LauncherSettings.set(
            Option.LAUNCHER_SHOW_EDITOR,
            "1" if self.show_editor_checkbox.is_checked() else "0",
        )

    def preview_theme(self, theme_changed=True):
        """Apply the saved theme and font to the running application.

        A font-only change keeps the theme currently applied, which may come
        from the command line rather than from settings.
        """
        qapplication = getattr(app, "qapplication", None)
        if qapplication is None:
            return
        theme = LauncherSettings.get(Option.LAUNCHER_THEME)
        if not theme_changed:
            applied = applied_launcher_theme()
            if applied is not None:
                theme = applied
        apply_launcher_theme(
            qapplication,
            theme,
            LauncherSettings.get(Option.LAUNCHER_FONT_SIZE),
        )

    def on_restart_button(self):
        from fsui.qt import QMessageBox
        from fsui.qt.helpers import QParent

        answer = QMessageBox.question(
            QParent(self),
            gettext("Restart Launcher"),
            gettext(
                "Restart the launcher to apply your settings?\n\n"
                "Active netplay sessions and hosted servers will stop. "
                "Unsaved configuration changes may be lost."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            app.request_restart()
        except OSError as error:
            fsui.show_error(str(error), gettext("Unable to save settings"))

    def on_defragment_button(self):
        TaskDialog(self.window, DefragmentDatabasesTask()).show()

    def reset_portable_checkbox(self):
        self.portable_checkbox.blockSignals(True)
        self.portable_checkbox.check(fsboot.is_portable())
        self.portable_checkbox.blockSignals(False)

    def on_portable_changed(self):
        enabled = self.portable_checkbox.is_checked()
        self.reset_portable_checkbox()
        self.change_portable_mode(enabled)

    def on_portable_folder(self):
        self.change_portable_mode(True)

    def change_portable_mode(self, enabled):
        from fsui.qt import QMessageBox
        from fsui.qt.helpers import QParent
        from launcher.portable import PortableModeChange
        from launcher.scanner import Scanner

        if Scanner.running:
            fsui.show_error(
                gettext(
                    "Wait for the database scan to finish before changing portable mode."
                ),
                gettext("Portable Mode"),
            )
            return
        destination = fsui.pick_directory(parent=self.window)
        if not destination:
            return
        copy_data = True
        while os.path.isdir(destination) and os.listdir(destination):
            dialog = QMessageBox(QParent(self))
            dialog.setWindowTitle(gettext("Data Folder Already Exists"))
            dialog.setText(
                gettext(
                    "This folder already contains files. Use it as the data "
                    "folder without copying, or choose another folder to copy "
                    "your current data there?\n\n{folder}"
                ).format(folder=destination)
            )
            use_existing = dialog.addButton(
                gettext("Use Existing Data"), QMessageBox.ButtonRole.AcceptRole
            )
            choose_new = dialog.addButton(
                gettext("Choose New Folder"), QMessageBox.ButtonRole.ActionRole
            )
            dialog.addButton(QMessageBox.StandardButton.Cancel)
            dialog.setDefaultButton(
                dialog.button(QMessageBox.StandardButton.Cancel)
            )
            dialog.exec()
            if dialog.clickedButton() == use_existing:
                copy_data = False
                break
            if dialog.clickedButton() != choose_new:
                return
            destination = fsui.pick_directory(parent=self.window)
            if not destination:
                return
        override = os.environ.get("FS_UAE_BASE_DIR")
        if (
            not enabled
            and override
            and os.path.realpath(override) != os.path.realpath(destination)
        ):
            fsui.show_error(
                gettext(
                    "This launch uses FS_UAE_BASE_DIR, which overrides the normal data folder. Choose that folder or launch without this override."
                ),
                gettext("Unable to change portable mode"),
            )
            return
        marker_root = fsboot.portable_dir() or fsboot.executable_dir()
        change = PortableModeChange(
            fsboot.base_dir(),
            destination,
            os.path.join(marker_root, "Portable.ini"),
            enabled,
            os.path.join(fsboot.app_config_dir("fs-uae-launcher"), "base-dir"),
            copy_data=copy_data,
        )
        try:
            change.validate()
            title = (
                gettext("Enable Portable Mode")
                if enabled
                else gettext("Disable Portable Mode")
            )
            if copy_data:
                message = gettext(
                    "Copy launcher data to this folder and restart?\n\n"
                    "{folder}\n\nOriginal files will be kept. Files outside "
                    "the current data folder will stay in their current "
                    "locations."
                ).format(folder=destination)
            else:
                message = gettext(
                    "Use the data already in this folder and restart?\n\n"
                    "{folder}\n\nIts existing contents will not be changed."
                ).format(folder=destination)
            answer = QMessageBox.question(
                QParent(self),
                title,
                message
                + gettext(
                    "\n\nActive netplay sessions and hosted servers will "
                    "stop. Unsaved configuration changes may be lost."
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                app.request_restart(portable_change=change)
        except OSError as error:
            fsui.show_error(
                str(error), gettext("Unable to change portable mode")
            )
