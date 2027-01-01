import hashlib
import importlib.machinery
import importlib.util
import logging
import os
import sys
from collections import defaultdict
from configparser import ConfigParser

import fsui
from fsbc.application import app
from fsbc.settings import Settings
from fsbc.task import Task
from fsbc.util import unused, is_uuid
from fsgs.archive import Archive
from fsgs.FSGSDirectories import FSGSDirectories
from fsgs.filedatabase import FileDatabase
from fsgs.amiga import whdload
from fsgs.amiga.amiga import Amiga
from fsgs.application import ApplicationMixin
from fsgs.context import fsgs
from fsgs.download import Downloader
from fsgs.platform import PLATFORM_IDS
from fsgs.util.archiveutil import ArchiveUtil
from launcher.i18n import gettext
from launcher.launcher_config import LauncherConfig
from launcher.launcher_settings import LauncherSettings
from launcher.option import Option
from launcher.serial_port import plug_in_serial_port
from launcher.startup_scan import StartupScan
from launcher.ui.behaviors.platformbehavior import AMIGA_PLATFORMS
from launcher.ui.download import DownloadGameWindow, DownloadTermsDialog
from launcher.ui.launch import LaunchDialog
from launcher.ui.launcherwindow import LauncherWindow

logger = logging.getLogger(__name__)


class StringDict(defaultdict):
    def get(self, item, default=""):
        return super().get(item, default)


class LauncherApp(ApplicationMixin, fsui.Application):
    auto_detect_game = True

    def __init__(self):
        fsui.Application.__init__(self, "fs-uae-launcher")
        self.set_icon(fsui.Icon("fs-uae-launcher", "pkg:launcher"))
        self.fsgs = fsgs
        self._restart_arguments = None
        # Try to auto-detect game when launching with an archive

    def request_restart(self, portable_change=None):
        import fsboot

        if self._restart_arguments is not None:
            return
        if portable_change is not None:
            from launcher.scanner import Scanner

            if Scanner.running:
                raise OSError(
                    "Wait for the database scan to finish before changing portable mode."
                )
            portable_change.validate()
        arguments = [sys.executable]
        if not getattr(sys, "frozen", False):
            arguments.append(os.path.abspath(sys.argv[0]))
        arguments.append("--base-dir=" + fsboot.base_dir())
        self.save_settings()
        self._portable_change = portable_change
        self._restart_arguments = arguments
        self.qapplication.closeAllWindows()
        self.qapplication.quit()

    def restart_if_requested(self):
        if self._restart_arguments is not None:
            change = getattr(self, "_portable_change", None)
            if change is not None:
                from qtpy.QtCore import Qt
                from qtpy.QtWidgets import QProgressDialog

                progress_message = (
                    "Copying launcher data..."
                    if change.copy_data
                    else "Updating data location..."
                )
                progress = QProgressDialog(progress_message, "", 0, 0)
                progress.setCancelButton(None)
                progress.setWindowModality(Qt.WindowModality.ApplicationModal)
                progress.setMinimumDuration(0)
                progress.show()

                def update(path):
                    progress.setLabelText(
                        progress_message + "\n" + os.path.basename(path)
                    )
                    self.qapplication.processEvents()

                try:
                    change.apply(update)
                except Exception as error:
                    raise OSError(
                        "Portable mode could not be changed. Your original data "
                        "has not been moved.\n\n" + str(error)
                    ) from error
                finally:
                    progress.close()
                self._restart_arguments[-1] = "--base-dir=" + str(
                    change.destination
                )
            os.execv(self._restart_arguments[0], self._restart_arguments)

    def on_idle(self):
        self.fsgs.signal.process()

    @classmethod
    def pre_start(cls):
        logger.debug("FSUAELauncherApplication.pre_start")
        cls.load_settings()
        StartupScan.config_startup_scan()
        StartupScan.kickstart_startup_scan()
        cls.load_plugins()

    @classmethod
    def start(cls):
        cls.pre_start()
        logger.debug("FSUAELauncherApplication.start")

        if cls.run_config_or_game():
            return False
        LauncherWindow.open()
        return True

    @classmethod
    def run_config_or_game(cls):
        config_path = None
        archive_path = None
        floppy_image_paths = []
        cdrom_image_paths = []
        config_uuid = None
        floppy_extensions = Amiga.FLOPPY_EXTENSIONS
        cdrom_extensions = (".cue", ".iso")
        archive_extensions = (".zip", ".lha")

        last_arg = sys.argv[-1]
        file_ext = os.path.splitext(last_arg)[-1].lower()
        if file_ext == ".fs-uae":
            config_path = last_arg
        elif file_ext in archive_extensions:
            archive_path = last_arg
        elif is_uuid(last_arg):
            config_uuid = last_arg.lower()
        for arg in sys.argv[1:]:
            if not arg.startswith("--"):
                _, ext = os.path.splitext(arg)
                if ext in floppy_extensions:
                    floppy_image_paths.append(arg)
                elif ext in cdrom_extensions:
                    cdrom_image_paths.append(arg)

        if config_path:
            logger.debug(f"Config path given: {config_path}")
            if not os.path.exists(config_path):
                logger.warning("Config path does not exist")
                return True
            LauncherConfig.load_file(config_path)
            fsgs.config.add_from_argv()
            return cls.run_config_directly()

        if archive_path:
            logger.debug(f"Archive path given: {archive_path}")
            if not os.path.exists(archive_path):
                logger.warning("Archive path does not exist")
                return True
            archive = Archive(os.path.realpath(archive_path))
            archive_name = os.path.basename(archive_path)
            # We want to exclude pure directory entries when checking for
            # archives with only floppies.
            arc_files = [
                x for x in archive.list_files() if not x.endswith("/")
            ]
            if all(
                map(lambda f: f.lower().endswith(floppy_extensions), arc_files)
            ):
                logger.debug("Archive contains floppy disk images only")
                floppy_image_paths = arc_files
            else:
                if cls.auto_detect_game:
                    archive_util = ArchiveUtil(archive_path)
                    archive_uuid = archive_util.create_variant_uuid()
                    logger.debug(
                        f"Try auto-detecting variant, uuid = {archive_uuid}",
                    )
                    LauncherSettings.set("config_path", "")
                    if fsgs.load_game_variant(archive_uuid):
                        logger.debug(f"Auto-detected variant {archive_uuid}")
                        LauncherConfig.apply_game_overrides()
                        logger.debug("Adding archive files to file index")
                        for archive_file in archive.list_files():
                            stream = archive.open(archive_file)
                            data = stream.read()
                            size = len(data)
                            sha1 = hashlib.sha1(data).hexdigest()
                            FileDatabase.add_static_file(
                                archive_file, size=size, sha1=sha1
                            )
                        fsgs.config.add_from_argv()
                        fsgs.config.set("__config_name", archive_name)
                        LauncherConfig.post_load_values(fsgs.config)
                        return cls.run_config_directly()

                values = whdload.generate_config_for_archive(archive_path)
                values["hard_drive_0"] = archive_path
                values.update(fsgs.config.config_from_argv())
                values["__config_name"] = archive_name
                return cls.run_config_directly_with_values(values)

        if floppy_image_paths:
            enum_paths = tuple(enumerate(floppy_image_paths))
            values = {}
            values.update(fsgs.config.config_from_argv())
            max_drives = int(values.get("floppy_drive_count", "4"))
            values.update(
                {f"floppy_drive_{k}": v for k, v in enum_paths[:max_drives]}
            )
            values.update({f"floppy_image_{k}": v for k, v in enum_paths[:20]})
            values["__config_name"] = "Default"
            return cls.run_config_directly_with_values(values)

        if cdrom_image_paths:
            enum_paths = tuple(enumerate(cdrom_image_paths))
            values = {"amiga_model": "CD32"}
            values.update(fsgs.config.config_from_argv())
            max_drives = int(values.get("cdrom_drive_count", "1"))
            values.update(
                {f"cdrom_drive_{k}": v for k, v in enum_paths[:max_drives]}
            )
            values.update({f"cdrom_image_{k}": v for k, v in enum_paths[:20]})
            values["__config_name"] = "Default"
            return cls.run_config_directly_with_values(values)

        if config_uuid:
            logger.debug(f"Config uuid given: {config_uuid}")
            variant_uuid = config_uuid
            LauncherSettings.set("config_path", "")
            if fsgs.load_game_variant(variant_uuid):
                logger.debug("Loaded variant")
            else:
                logger.warning("Could not load variant, try to load game")
                game_uuid = config_uuid
                variant_uuid = fsgs.find_preferred_game_variant(game_uuid)
                logger.debug(f"Preferred variant: {variant_uuid}")
                fsgs.load_game_variant(variant_uuid)
            LauncherConfig.apply_game_overrides()
            fsgs.config.add_from_argv()
            LauncherConfig.post_load_values(fsgs.config)
            return cls.run_config_directly()

    @classmethod
    def run_config_directly(cls):
        cls.start_game()
        return True

    @classmethod
    def run_config_directly_with_values(cls, values):
        LauncherSettings.set("config_path", "")
        LauncherConfig.load(values)
        LauncherConfig.post_load_values(values)
        return cls.run_config_directly()

    _plugins_loaded = False

    @classmethod
    def load_plugins(cls):
        if cls._plugins_loaded:
            return
        cls._plugins_loaded = True

        plugins_dir = FSGSDirectories.get_plugins_dir()
        if plugins_dir:
            dont_write_bytecode = sys.dont_write_bytecode
            try:
                cls._load_plugins(plugins_dir)
            finally:
                sys.dont_write_bytecode = dont_write_bytecode

    @staticmethod
    def _load_plugins(plugins_dir):
        logger.debug("Loading plugins")
        for full_name in os.listdir(plugins_dir):
            name, ext = os.path.splitext(full_name)
            if ext.lower() != ".py":
                continue
            path = os.path.join(plugins_dir, full_name)
            logger.debug(f"Loading {path}")
            name = "plugin_" + hashlib.sha1(path.encode("UTF-8")).hexdigest()
            logger.debug(f"{name}")
            try:
                loader = importlib.machinery.SourceFileLoader(name, path)
                spec = importlib.util.spec_from_file_location(
                    name, path, loader=loader
                )
                if spec is None:
                    raise ImportError(f"Cannot load plugin {path}")
                previous = sys.modules.get(name)
                plugin = previous
                if plugin is None:
                    plugin = importlib.util.module_from_spec(spec)
                sys.modules[name] = plugin
                try:
                    loader.exec_module(plugin)
                except BaseException:
                    if previous is None:
                        sys.modules.pop(name, None)
                    else:
                        sys.modules[name] = previous
                    raise
                logger.debug(f"Name: {getattr(plugin, 'name', '')}")
                logger.debug(f"Version: {getattr(plugin, 'version', '')}")
                plugin.fsgs = fsgs
                plugin.plugin_dir = os.path.dirname(path)
                plugin.fsgs_init()
            except Exception:
                logger.exception(f"Could not load plugin {path}")
                continue
            else:
                logger.debug(f"{name} initialized")

    settings_loaded = False

    @classmethod
    def load_settings(cls):
        if cls.settings_loaded:
            return
        cls.settings_loaded = True

        settings = Settings.instance()
        settings.load()
        path = settings.path
        logger.debug(f"loading last config from {path!r}")
        if not os.path.exists(path):
            logger.info("settings file does not exist")
        # noinspection PyArgumentList
        cp = ConfigParser(interpolation=None)
        try:
            cp.read([path])
        except Exception as e:
            logger.warning(f"Could not read settings: {e}")
            return

        # Before the old keys go: irc_nick is one of them.
        LauncherSettings.copy_irc_nick_to_netplay_name()
        for key in LauncherSettings.old_keys:
            if app.settings.get(key):
                logger.debug(f"Removing old key {key}")
                app.settings.set(key, "")

        if fsgs.config.add_from_argv():
            logger.debug("Configuration specified via command line")
            # Prevent the launcher from loading the last used game
            LauncherSettings.set("parent_uuid", "")
        elif LauncherSettings.get("config_path"):
            if LauncherConfig.load_file(LauncherSettings.get("config_path")):
                logger.debug("Loaded last configuration file")
            else:
                logger.warning("Failed to load last configuration file")
                LauncherConfig.load_default_config()
        else:
            pass

        # Argument --new-config[=<platform>]
        new_config = "--new-config" in sys.argv
        new_config_platform = None
        for platform_id in PLATFORM_IDS:
            if "--new-config=" + platform_id in sys.argv:
                new_config = True
                new_config_platform = platform_id
        if new_config:
            LauncherConfig.load_default_config(platform=new_config_platform)
            # Prevent the launcher from loading the last used game
            LauncherSettings.set("parent_uuid", "")

    @staticmethod
    def save_settings():
        extra = {}
        for key, value in fsgs.config.values.items():
            if key.startswith("__"):
                # keys starting with __ are never saved
                continue
            extra["config/" + str(key)] = str(value)
        app.settings.save(extra=extra)

    @classmethod
    def start_game(cls):
        from .netplay.netplay import Netplay

        netplay = Netplay.current()
        if netplay is not None and (
            netplay.session is not None or netplay.joining is not None
        ):
            # A netplay game starts by itself once every player is ready.
            fsui.show_warning(netplay.start_requested(), gettext("Net Play"))
        elif fsgs.amiga.cd_checksums_pending:
            # A newly loaded or inserted CD only reaches the config once its
            # checksum is ready; until then the previous CD is still set, so
            # starting now would run the game with the wrong CD.
            fsui.show_warning(
                gettext(
                    "CD image checksums are still being calculated. "
                    "Please wait a moment and try again."
                )
            )
        else:
            cls.start_local_game()

    @classmethod
    def start_local_game(cls, link_cable=None):
        """link_cable joins the Amiga's serial port to the other players',
        in a netplay game that links separate Amigas."""
        logger.info("START LOCAL GAME")
        logger.debug(
            f"x_missing_files {LauncherConfig.get('x_missing_files')}"
        )

        if LauncherConfig.get("x_missing_files"):
            if LauncherConfig.get("download_file"):
                if LauncherConfig.get(
                    "download_terms"
                ) and not Downloader.check_terms_accepted(
                    LauncherConfig.get("download_file"),
                    LauncherConfig.get("download_terms"),
                ):
                    from .ui.launcherwindow import LauncherWindow

                    dialog = DownloadTermsDialog(
                        LauncherWindow.current(), fsgs
                    )
                    if not dialog.show_modal():
                        return

            elif LauncherConfig.get("download_page"):
                from .ui.launcherwindow import LauncherWindow

                DownloadGameWindow(LauncherWindow.current(), fsgs).show()
                return
            else:
                fsui.show_error(
                    gettext(
                        "This game variant cannot be started "
                        "because you don't have all required files."
                    )
                )
                return

        platform_id = LauncherConfig.get(Option.PLATFORM).lower()
        if platform_id in AMIGA_PLATFORMS:
            cls.start_local_game_amiga(link_cable)
        else:
            fsui.show_error(f"Unsupported platform: {platform_id or '(none)'}")

    @classmethod
    def start_local_game_amiga(cls, link_cable=None):
        # make sure x_kickstart_file is initialized
        LauncherConfig.set_kickstart_from_model()

        cs = Amiga.get_model_config(LauncherConfig.get("amiga_model"))[
            "ext_roms"
        ]
        if len(cs) > 0:
            # extended kickstart ROM is needed
            if not LauncherConfig.get("x_kickstart_ext_file"):
                fsui.show_error(
                    gettext(
                        "No extended kickstart found for this model. "
                        "Try 'scan' function."
                    )
                )
                return

        config = LauncherConfig.copy()
        prepared_config = cls.prepare_config(config)
        if link_cable is not None:
            cls.prepare_linked_config(prepared_config, link_cable.port)
        else:
            try:
                link_cable = plug_in_serial_port(
                    prepared_config,
                    os.path.join(
                        FSGSDirectories.get_logs_dir(), "fs-uae.log.txt"
                    ),
                )
            except ValueError as e:
                fsui.show_error(str(e))
                return

        model = LauncherConfig.get("amiga_model")
        if model.startswith("CD32"):
            platform = "CD32"
        elif model == "CDTV":
            platform = "CDTV"
        else:
            platform = "Amiga"
        name = LauncherSettings.get("config_name")
        uuid = LauncherConfig.get("x_game_uuid")

        from fsgs.saves import SaveHandler

        save_state_handler = SaveHandler(fsgs, name, platform, uuid)

        from fsgs.amiga.launchhandler import LaunchHandler

        launch_handler = LaunchHandler(
            fsgs, name, prepared_config, save_state_handler
        )

        from .ui.launcherwindow import LauncherWindow

        task = AmigaLaunchTask(launch_handler, link_cable)
        dialog = LaunchDialog(
            LauncherWindow.current(), gettext("Launching FS-UAE"), task
        )
        dialog.show()

        def on_show_license_information(license_text):
            unused(license_text)
            return True

        fsgs.file.on_show_license_information = on_show_license_information

        LauncherConfig.set("__running", "1")
        task.start()

    @staticmethod
    def prepare_linked_config(config, port):
        """Give FS-UAE a serial port to link by, in place of its netplay:
        with netplay_server set, the players would share one Amiga."""
        for key in [x for x in config.keys() if x.startswith("netplay_")]:
            del config[key]
        config["serial_port"] = f"tcp://127.0.0.1:{port}"

    @classmethod
    def prepare_config(cls, original_config):
        config = StringDict(str)
        for key, value in LauncherSettings.items():
            # We now show warnings on status bar instead
            config[key] = value

        config["base_dir"] = FSGSDirectories.get_base_dir()

        for key, value in original_config.items():
            if value:
                config[key] = value

        empty_game_overrides = {
            key
            for key, value in LauncherConfig.get_game_overrides().items()
            if value == "" and not original_config.get(key, "")
        }
        for key in empty_game_overrides:
            config[key] = ""

        if not config["joystick_port_0_mode"]:
            config["joystick_port_0_mode"] = "mouse"
        if not config["joystick_port_1_mode"]:
            if config["amiga_model"].startswith("CD32"):
                config["joystick_port_1_mode"] = "cd32 gamepad"
            else:
                config["joystick_port_1_mode"] = "joystick"
        if not config["joystick_port_2_mode"]:
            config["joystick_port_2_mode"] = "none"
        if not config["joystick_port_3_mode"]:
            config["joystick_port_3_mode"] = "none"

        from .devicemanager import DeviceManager

        devices = DeviceManager.get_devices_for_ports(config)
        for port in range(4):
            key = f"joystick_port_{port}"
            if not config.get(key):
                # key not set, use calculated default value
                config[key] = devices[port].id

        for remove_key in [
            "database_username",
            "database_password",
            "database_username",
            "database_email",
            "database_auth",
            "device_id",
        ]:
            if remove_key in config:
                del config[remove_key]

        # A netplay game tells FS-UAE its own server, password and port,
        # empty ones included, so nothing older in the config survives.
        # Outside one, keys set by hand for FS-UAE's netplay stay.
        if config.get("__netplay_game", ""):
            config["netplay_server"] = config.get("__netplay_host", "")
            config["netplay_password"] = config.get("__netplay_password", "")
            config["netplay_port"] = config.get("__netplay_port", "")

        # copy actual kickstart options from x_ options

        config["kickstart_file"] = config["x_kickstart_file"]
        config["kickstart_ext_file"] = config["x_kickstart_ext_file"]

        if not config["kickstart_file"]:
            # Warning will have been shown on the status bar
            config["kickstart_file"] = "internal"

        # Copy default configuration values from model defaults. The main
        # purpose of this is to let the launch code know about implied defaults
        # so it can for example configure correct ROM files for expansions.

        model_config = Amiga.get_current_config(config)
        for key, value in model_config["defaults"].items():
            if not config.get(key):
                config[key] = value

        # make sure FS-UAE does not load other config files (Host.fs-uae)
        config["end_config"] = "1"

        if config.get("__netplay_game", ""):
            logger.debug("fixing config for netplay game")
            for key in [x for x in config.keys() if x.startswith("uae_")]:
                logger.debug(f"* removing option {key}")
                del config[key]
            # Only one player's Amiga would hear what is plugged in there,
            # and from then on it would differ from the others.
            config["serial_port"] = ""

        return config


# Files left behind by older versions, not cleaned up automatically:
# Documents/FS-UAE/Cache/File Database.sqlite
# Documents/FS-UAE/Data/Game Database.sqlite
# Documents/FS-UAE/Data/Launcher.sqlite
# Documents/FS-UAE/Logs/FS-UAE.log
# Documents/FS-UAE/Logs/FS-UAE.log.txt
# Documents/FS-UAE/Data/Database.sqlite
# Documents/FS-UAE/Cache/Files.sqlite
# Documents/FS-UAE/Cache/Locker.sqlite
# Documents/FS-UAE/Cache/oagd.net.sqlite
# Documents/FS-UAE/Cache/Games.sqlite


class AmigaLaunchTask(Task):
    def __init__(self, launch_handler, link_cable=None):
        Task.__init__(self, "Amiga Launch Task")
        self.launch_handler = launch_handler
        self.link_cable = link_cable

    def run(self):
        if self.link_cable is None:
            self.launch_handler.run_sequence()
            return
        # Plugged in for as long as FS-UAE runs, however it ends.
        self.link_cable.start()
        try:
            self.launch_handler.run_sequence()
        finally:
            self.link_cable.stop()
