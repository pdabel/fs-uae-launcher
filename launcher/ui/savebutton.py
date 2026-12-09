import logging
import os
import io
import time
import hashlib
import datetime
import fsui
from fsgs.context import fsgs
from launcher.launcher_config import LauncherConfig
from launcher.configuration_scanner import ConfigurationScanner
from launcher.i18n import gettext
from launcher.launcher_settings import LauncherSettings
from launcher.ui.IconButton import IconButton
from fsgs.Database import Database
from fsgs.FSGSDirectories import FSGSDirectories
from fsgs.filedatabase import FileDatabase

logger = logging.getLogger(__name__)


class SaveButton(IconButton):
    def __init__(self, parent):
        super().__init__(parent, "16x16/save_button.png")
        self.set_tooltip(gettext("Save Config"))
        LauncherConfig.add_listener(self)
        self.on_config("__changed", LauncherConfig.get("__changed"))

    def on_destroy(self):
        LauncherConfig.remove_listener(self)

    def on_config(self, key, value):
        if key == "__changed":
            self.enable(value == "1")

    def on_activate(self):
        logger.debug("SaveButton.on_activate")
        # try:
        self.save_config()

    @staticmethod
    def save_config():
        logger.debug("SaveButton.save_config")
        if fsgs.amiga.cd_checksums_pending:
            # The previous CD is still set until the new CD's checksum is
            # ready, so saving now would write the wrong CD to this config.
            fsui.show_warning(
                gettext(
                    "CD image checksums are still being calculated. "
                    "Please wait a moment and try again."
                )
            )
            return
        database = Database.get_instance()

        name = LauncherSettings.get("config_name").strip()
        if not name:
            logger.warning("no config_name")
            fsui.show_error(
                gettext(
                    "Please enter a name for the configuration before saving."
                )
            )
            return

        file_name = name + ".fs-uae"
        path = os.path.join(
            FSGSDirectories.get_configurations_dir(), file_name
        )
        with io.open(path, "w", encoding="UTF-8") as f:
            f.write("# FS-UAE configuration saved by FS-UAE Launcher\n")
            f.write(
                f"# Last saved: {datetime.datetime.today():%Y-%m-%d %H:%M:%S}\n"
            )
            f.write("\n[fs-uae]\n")
            config = LauncherConfig.copy_for_save()
            keys = sorted(config)
            for key in keys:
                value = config[key]
                if key.startswith("__"):
                    continue
                if key in LauncherConfig.no_save_keys_set:
                    continue
                if value == LauncherConfig.default_config.get(key, ""):
                    continue
                if value:
                    f.write(f"{key} = {value}\n")

        file_database = FileDatabase.get_instance()
        scanner = ConfigurationScanner()
        logger.info(f"adding config {path}")
        file_database.delete_file(path=path)
        with open(path, "rb") as f:
            sha1 = hashlib.sha1(f.read()).hexdigest()
        file_database.add_file(path=path, sha1=sha1)

        game_id = database.add_configuration(
            path=path, name=scanner.create_configuration_name(name)
        )
        database.update_game_search_terms(
            game_id, scanner.create_search_terms(name)
        )

        database.commit()
        file_database.commit()

        LauncherSettings.set("__config_refresh", str(time.time()))
        LauncherConfig.set("__changed", "0")
