import hashlib
import logging
import os
import sqlite3
import threading
from configparser import ConfigParser, NoSectionError

from fsbc.application import call_after

import fsboot

from fsbc.paths import Paths
from fsbc.signal import Signal
from fsgs.checksumtool import ChecksumTool
from fsgs.FSGSDirectories import FSGSDirectories
from fsgs.amiga.amiga import Amiga
from fsgs.amiga.valueconfigloader import ValueConfigLoader
from fsgs.context import fsgs
from launcher.option import Option
from .launcher_settings import LauncherSettings

logger = logging.getLogger(__name__)


def build_cfg():
    cfg = [
        ("amiga_model", "", "checksum", "sync"),
        ("ntsc_mode", "", "checksum", "sync"),
        ("accuracy", "", "checksum", "sync"),
        ("chip_memory", "", "checksum", "sync"),
        ("slow_memory", "", "checksum", "sync"),
        ("fast_memory", "", "checksum", "sync"),
        ("zorro_iii_memory", "", "checksum", "sync"),
        ("bsdsocket_library", "", "checksum", "sync"),
        ("uaegfx_card", "", "checksum", "sync"),
        ("joystick_port_0", ""),
        ("joystick_port_0_mode", "", "checksum", "sync"),
        ("joystick_port_0_autofire", "", "checksum", "sync"),
        ("joystick_port_1", ""),
        ("joystick_port_1_mode", "", "checksum", "sync"),
        ("joystick_port_1_autofire", "", "checksum", "sync"),
        ("joystick_port_2", ""),
        ("joystick_port_2_mode", "", "checksum", "sync"),
        ("joystick_port_2_autofire", "", "checksum", "sync"),
        ("joystick_port_3", ""),
        ("joystick_port_3_mode", "", "checksum", "sync"),
        ("joystick_port_3_autofire", "", "checksum", "sync"),
        ("floppy_drive_count", "", "checksum", "sync"),
        ("cdrom_drive_count", "", "checksum", "sync"),
        # this is not an Amiga device, so no need to checksum / sync
        ("joystick_port_4_mode", "", "custom"),
        ("kickstart_file", ""),
        ("x_kickstart_file", "", "no_save"),
        ("x_kickstart_file_sha1", "", "checksum", "sync", "no_save"),
        ("kickstart_ext_file", ""),
        ("x_kickstart_ext_file", "", "no_save"),
        ("x_kickstart_ext_file_sha1", "", "checksum", "sync", "no_save"),
        (Option.X_WHDLOAD_ARGS, "", "checksum", "sync"),
        (Option.X_WHDLOAD_VERSION, "", "checksum", "sync"),
        ("floppy_drive_count", "", "checksum", "sync"),
        ("floppy_drive_speed", "", "checksum", "sync"),
        ("cdrom_drive_count", "", "checksum", "sync"),
        ("dongle_type", "", "checksum", "sync"),
        ("__netplay_game", "", "checksum", "sync"),
        ("__netplay_password", "", "checksum", "sync"),
        ("__netplay_players", "", "checksum", "sync"),
        ("__netplay_port", "", "sync"),
        ("__netplay_addresses", "", "checksum", "sync"),
        ("__netplay_host", ""),
        ("__netplay_ready", ""),
        ("__netplay_state_dir_name", "", "checksum", "sync"),
        ("__version", ""),
        ("__error", ""),
        ("x_game_uuid", ""),
        ("x_game_xml_path", ""),
        ("title", "", "custom"),
        ("sub_title", "", "custom"),
        ("viewport", "", "custom"),
        ("year", ""),
        ("developer", ""),
        ("publisher", ""),
        ("languages", ""),
        ("players", ""),
        ("protection", ""),
        ("hol_url", ""),
        ("wikipedia_url", ""),
        ("database_url", ""),
        ("lemon_url", ""),
        ("mobygames_url", ""),
        ("amigamemo_url", ""),
        ("whdload_url", ""),
        ("mobygames_url", ""),
        ("thelegacy_url", ""),
        ("homepage_url", ""),
        ("longplay_url", ""),
        ("variant_uuid", ""),
        ("game_uuid", ""),
        ("download_file", ""),
        ("download_page", ""),
        ("download_terms", ""),
        ("download_notice", ""),
        ("x_missing_files", ""),
        ("x_game_notice", ""),
        ("x_variant_notice", ""),
        ("x_variant_warning", ""),
        ("x_variant_error", ""),
        ("x_joy_emu_conflict", ""),
        ("screen1_sha1", ""),
        ("screen2_sha1", ""),
        ("screen3_sha1", ""),
        ("screen4_sha1", ""),
        ("screen5_sha1", ""),
        ("front_sha1", ""),
        ("title_sha1", ""),
        ("mouse_integration", "", "checksum", "sync"),
        ("cdrom_drive_0_delay", "", "checksum", "sync"),
        ("cpu", "", "checksum", "sync"),
        ("graphics_card", "", "checksum", "sync"),
        ("graphics_memory", "", "checksum", "sync"),
        ("accelerator", "", "checksum", "sync"),
        ("accelerator_memory", "", "checksum", "sync"),
        ("blizzard_scsi_kit", "", "checksum", "sync"),
        ("motherboard_ram", "", "checksum", "sync"),
        ("sound_card", "", "checksum", "sync"),
        ("jit_compiler", "", "checksum", "sync"),
        ("__database", ""),
        ("platform", ""),
        ("save_disk", "", "checksum", "sync"),
        ("network_card", "", "checksum", "sync"),
        ("freezer_cartridge", "", "checksum", "sync"),
        (Option.A7800_A78_HEADER, "", "checksum", "sync"),
        (Option.A7800_MODEL, "", "checksum", "sync"),
        (Option.A7800_PORT_1_TYPE, "", "checksum", "sync"),
        (Option.A7800_PORT_2_TYPE, "", "checksum", "sync"),
        (Option.NES_MODEL, "", "checksum", "sync"),
        (Option.ATARI_MODEL, "", "checksum", "sync"),
        (Option.C64_MODEL, "", "checksum", "sync"),
        (Option.CARTRIDGE_SLOT, "", "checksum", "sync"),
        (Option.FILE_LIST, "", "custom", "sync"),
        (Option.FLOPPY_DRIVE_VOLUME_EMPTY, "", "sync"),
        (Option.GAME_NAME, ""),
        ("mame_rom_set", "", "custom", "checksum", "sync"),
        (Option.NEOGEO_MODEL, "", "checksum", "sync"),
        (Option.NES_INES_HEADER, "", "checksum", "sync"),
        (Option.NES_MODEL, "", "checksum", "sync"),
        (Option.SMD_EMULATOR, "", "checksum", "sync"),
        (Option.SMD_MODEL, "", "checksum", "sync"),
        (Option.SMD_PORT_1_TYPE, "", "checksum", "sync"),
        (Option.SMD_PORT_2_TYPE, "", "checksum", "sync"),
        ("refresh_rate", "", "custom", "checksum", "sync"),
        (Option.TAPE_DRIVE_0, "", "checksum", "sync"),
        ("tape_image_0", "", "checksum", "sync"),
        (Option.VARIANT_NAME, ""),
        (Option.ZXS_MODEL, "", "checksum", "sync"),
    ]
    for _i in range(Amiga.MAX_FLOPPY_DRIVES):
        cfg.append((f"floppy_drive_{_i}", ""))
        cfg.append(
            (f"x_floppy_drive_{_i}_sha1", "", "checksum", "sync", "no_save")
        )
    for _i in range(Amiga.MAX_FLOPPY_IMAGES):
        cfg.append((f"floppy_image_{_i}", ""))
        cfg.append(
            (f"x_floppy_image_{_i}_sha1", "", "checksum", "sync", "no_save")
        )
    for _i in range(Amiga.MAX_CDROM_DRIVES):
        cfg.append((f"cdrom_drive_{_i}", ""))
        cfg.append(
            (f"x_cdrom_drive_{_i}_sha1", "", "checksum", "sync", "no_save")
        )
    for _i in range(Amiga.MAX_CDROM_IMAGES):
        cfg.append((f"cdrom_image_{_i}", ""))
        cfg.append(
            (f"x_cdrom_image_{_i}_sha1", "", "checksum", "sync", "no_save")
        )
    for _i in range(Amiga.MAX_HARD_DRIVES):
        cfg.append((f"hard_drive_{_i}", ""))
        cfg.append(
            (f"hard_drive_{_i}_label", "", "checksum", "sync", "custom")
        )
        cfg.append(
            (f"hard_drive_{_i}_priority", "", "checksum", "sync", "custom")
        )
        cfg.append(
            (f"x_hard_drive_{_i}_sha1", "", "checksum", "sync", "no_save")
        )
    return cfg


cfg = build_cfg()
LOCAL_DISPLAY_OPTIONS = {
    Option.BEZEL,
    Option.MONITOR,
    Option.SCALE,
    Option.STRETCH,
    Option.VIDEO_SYNC,
    Option.ZOOM,
}


class LauncherConfig(object):
    _game_base_identity = None
    _game_base_values: dict[str, str] = {}
    _game_override_values: dict[str, str] = {}
    _game_overrides_available = False

    config_keys = [x[0] for x in cfg]

    default_config = {}
    for c in cfg:
        default_config[c[0]] = c[1]

    key_order = [x[0] for x in cfg]
    checksum_keys = [x[0] for x in cfg if "checksum" in x]
    sync_keys_list = [
        x[0] for x in cfg if "sync" in x and x[0] not in LOCAL_DISPLAY_OPTIONS
    ]
    sync_keys_set = set(sync_keys_list)
    no_custom_config = [x[0] for x in cfg if "custom" not in x]

    no_custom_config.append("__changed")
    no_custom_config.append("__ready")
    no_custom_config.append("__config_name")

    no_save_keys_set = set([x[0] for x in cfg if "no_save" in x])

    reset_values = {}
    for i in range(Amiga.MAX_FLOPPY_DRIVES):
        reset_values[f"floppy_drive_{i}"] = (
            f"x_floppy_drive_{i}_sha1",
            "",
        )
    for i in range(Amiga.MAX_FLOPPY_IMAGES):
        reset_values[f"floppy_image_{i}"] = (
            f"x_floppy_image_{i}_sha1",
            "",
        )
    for i in range(Amiga.MAX_CDROM_DRIVES):
        reset_values[f"cdrom_drive_{i}"] = (
            f"x_cdrom_drive_{i}_sha1",
            "",
        )
    for i in range(Amiga.MAX_CDROM_IMAGES):
        reset_values[f"cdrom_image_{i}"] = (
            f"x_cdrom_image_{i}_sha1",
            "",
        )
    for i in range(Amiga.MAX_HARD_DRIVES):
        reset_values[f"hard_drive_{i}"] = (
            f"x_hard_drive_{i}_sha1",
            "",
        )
    reset_values["x_kickstart_file"] = ("x_kickstart_file_sha1", "")
    reset_values["x_kickstart_ext_file"] = ("x_kickstart_ext_file_sha1", "")

    @classmethod
    def keys(cls):
        return fsgs.config.values.keys()

    @classmethod
    def copy(cls):
        return fsgs.config.copy()

    @classmethod
    def copy_for_save(cls):
        values = cls.copy()
        if cls._game_base_identity == cls.game_override_identity():
            for key in cls._game_override_values:
                values[key] = cls._game_base_values.get(key, "")
        return values

    @classmethod
    def get(cls, key, default=""):
        return fsgs.config.get(key, default)

    @classmethod
    def effective_monitor(cls):
        monitor = cls.get("monitor")
        if monitor or "monitor" in cls.get_game_overrides():
            return monitor
        return LauncherSettings.get("monitor")

    @classmethod
    def add_listener(cls, listener):
        # deprecated
        Signal("fsgs:config").connect(getattr(listener, "on_config"))

    @classmethod
    def remove_listener(cls, listener):
        # deprecated
        Signal("fsgs:config").disconnect(getattr(listener, "on_config"))

    @classmethod
    def set(cls, key, value, mark_changed=True):
        cls.set_multiple([(key, value)], mark_changed=mark_changed)

    @classmethod
    def set_multiple(cls, items, mark_changed=True):
        items = list(items)
        if not cls.game_overrides_available():
            fsgs.config.set(items, mark_changed=mark_changed)
            return

        updates = []
        overridden_base_changed = False
        base_changed = False
        for key, value in items:
            if not key.startswith("__"):
                if cls._game_base_values.get(key, "") != value:
                    base_changed = True
                    if key in cls._game_override_values:
                        overridden_base_changed = True
                cls._game_base_values[key] = value
            if key not in cls._game_override_values:
                updates.append((key, value))
        fsgs.config.set(updates, mark_changed=mark_changed)
        if overridden_base_changed and mark_changed:
            fsgs.config.set([("__ready", "0"), ("__changed", "1")])
        if base_changed:
            cls.notify_game_override_context()

    @classmethod
    def update_from_config_dict(cls, config_dict):
        changes = []
        for key, value in config_dict.items():
            if key in fsgs.config.values:
                if fsgs.config.values[key] != value:
                    changes.append((key, value))
            else:
                changes.append((key, value))
        cls.set_multiple(changes)

    @classmethod
    def sync_items(cls):
        for key, value in fsgs.config.values.items():
            if key in cls.sync_keys_set:
                yield key, value

    @classmethod
    def checksum(cls):
        return cls.checksum_config(fsgs.config.copy())

    @classmethod
    def checksum_config(cls, config, keys=None):
        """SHA-1 over config's values for keys, in order.

        keys defaults to this launcher's checksum list; a lobby game
        passes the document's, which every player hashes alike. A key
        missing from config raises KeyError, as fsnp-server's
        game.ConfigHash refuses one.
        """
        s = hashlib.sha1()
        for key in cls.checksum_keys if keys is None else keys:
            value = config[key]
            s.update(str(value).encode("UTF-8"))
        return s.hexdigest()

    @classmethod
    def update_kickstart_in_config_dict(cls, config_dict):
        logger.debug("update_kickstart_in_config")
        model = config_dict.setdefault(
            "amiga_model", cls.default_config["amiga_model"]
        )

        kickstart_file = config_dict.setdefault("kickstart_file", "")
        if kickstart_file:
            config_dict["x_kickstart_file"] = config_dict["kickstart_file"]
            if kickstart_file == "internal":
                config_dict["x_kickstart_file_sha1"] = Amiga.INTERNAL_ROM_SHA1
            else:
                sha1 = cls.checksum_explicit_rom(
                    kickstart_file,
                    FSGSDirectories.get_kickstarts_dir(),
                )
                config_dict["x_kickstart_file_sha1"] = sha1
        else:
            checksums = Amiga.get_model_config(model)["kickstarts"]
            for checksum in checksums:
                path = fsgs.file.find_by_sha1(checksum)
                if path:
                    config_dict["x_kickstart_file"] = path
                    config_dict["x_kickstart_file_sha1"] = checksum
                    break
            else:
                logger.warning("no suitable kickstart file found")
                config_dict["x_kickstart_file"] = ""
                config_dict["x_kickstart_file_sha1"] = Amiga.INTERNAL_ROM_SHA1

        if config_dict.setdefault("kickstart_ext_file", ""):
            config_dict["x_kickstart_ext_file"] = config_dict[
                "kickstart_ext_file"
            ]
            sha1 = cls.checksum_explicit_rom(
                config_dict["kickstart_ext_file"],
                FSGSDirectories.get_kickstarts_dir(),
            )
            config_dict["x_kickstart_ext_file_sha1"] = sha1
        else:
            checksums = Amiga.get_model_config(model)["ext_roms"]
            if len(checksums) == 0:
                config_dict["x_kickstart_ext_file"] = ""
                config_dict["x_kickstart_ext_file_sha1"] = ""
            else:
                for checksum in checksums:
                    path = fsgs.file.find_by_sha1(checksum)
                    if path:
                        config_dict["x_kickstart_ext_file"] = path
                        config_dict["x_kickstart_ext_file_sha1"] = checksum
                        break
                else:
                    config_dict["x_kickstart_ext_file"] = ""
                    config_dict["x_kickstart_ext_file_sha1"] = ""

    @classmethod
    def checksum_explicit_rom(cls, path, base_dir):
        if path.startswith("http://") or path.startswith("https://"):
            return path
        from fsgs.archive import Archive

        resolved_path = Paths.expand_path(path)
        try:
            if not Archive(resolved_path).exists(resolved_path):
                resolved_path = os.path.join(base_dir, path)
            if os.path.isdir(resolved_path):
                return ""
            if not Archive(resolved_path).exists(resolved_path):
                return ""
            return ChecksumTool(None).checksum_rom(resolved_path)
        except Exception as e:
            logger.warning(
                f"could not checksum kickstart ROM: {path!r}: {e!r}"
            )
            return ""

    @classmethod
    def update_kickstart(cls):
        config_dict = fsgs.config.values.copy()
        selection = {
            key: config_dict.get(key, "")
            for key in ("amiga_model", "kickstart_file", "kickstart_ext_file")
        }

        def update():
            cls.update_kickstart_in_config_dict(config_dict)
            metadata = [
                (key, config_dict[key])
                for key in (
                    "x_kickstart_file",
                    "x_kickstart_file_sha1",
                    "x_kickstart_ext_file",
                    "x_kickstart_ext_file_sha1",
                )
            ]

            def apply():
                if any(
                    cls.get(key, "") != value
                    for key, value in selection.items()
                ):
                    return
                cls.set_multiple(metadata)

            call_after(apply)

        threading.Thread(
            target=update, name="KickstartChecksumThread", daemon=True
        ).start()

    @classmethod
    def set_kickstart_from_model(cls):
        logger.debug("set_kickstart_from_model")
        config_dict = fsgs.config.values.copy()
        cls.update_kickstart_in_config_dict(config_dict)
        cls.update_from_config_dict(config_dict)

    @classmethod
    def load_default_config(cls, platform=""):
        logger.debug(f"load_default_config platform = {platform}")
        if platform:
            cls.load({Option.PLATFORM: platform})
        else:
            cls.load({})
        cls._game_base_identity = None
        cls._game_base_values = {}
        cls._game_override_values = {}
        cls._game_overrides_available = False
        LauncherSettings.set(Option.CONFIG_NAME, "Unnamed Configuration")
        LauncherSettings.set("config_path", "")
        LauncherSettings.set("config_xml_path", "")
        cls.notify_game_override_context()

    @classmethod
    def load(cls, config):
        cls._game_base_identity = None
        cls._game_base_values = {}
        cls._game_override_values = {}
        cls._game_overrides_available = False
        update_config = {}
        for key, value in cls.default_config.items():
            update_config[key] = value
        for key in list(fsgs.config.values.keys()):
            if key not in cls.default_config:
                # We need to broadcast changed for all config keys, also
                # the ones this class does not know about
                if key.startswith("__implicit_"):
                    # Unless it is an implicit config key, in which case
                    # it should be properly updated by another component, and
                    # we don't want to have the options flip-flop too much.
                    pass
                elif key in ["__changed"]:
                    # We handle this key explicitly, below.
                    pass
                else:
                    update_config[key] = ""

        for key, value in config.items():
            # if this is a settings key, change settings instead
            if key in LauncherSettings.initialize_from_config:
                LauncherSettings.set(key, value)
            else:
                update_config[key] = value

        cls.update_kickstart_in_config_dict(update_config)
        cls.fix_loaded_config(update_config)

        cd_selection = []
        for kind, count in (
            ("drive", Amiga.MAX_CDROM_DRIVES),
            ("image", Amiga.MAX_CDROM_IMAGES),
        ):
            for i in range(count):
                key = f"cdrom_{kind}_{i}"
                sha1_key = f"x_{key}_sha1"
                cd_selection.extend(
                    [
                        (key, update_config.pop(key)),
                        (sha1_key, update_config.pop(sha1_key)),
                    ]
                )
        cls.set_multiple(update_config.items())
        if "__changed" in update_config:
            # We specifically loaded __changed, probably in fix_loaded_config.
            logger.debug(
                f"__changed was explicitly set: {update_config['__changed']}"
            )
        else:
            # Mark config as unchanged (i.e. does not need to be saved).
            cls.set("__changed", "0")
        fsgs.amiga.update_cd_checksums(
            cd_selection,
            publish_config=cls.set_multiple,
            mark_changed=False,
        )

    @classmethod
    def fix_joystick_ports(cls, config):
        logger.debug(f"--- {config['joystick_port_0']}")
        logger.debug(f"--- {config['joystick_port_1']}")

        from .devicemanager import DeviceManager

        available = DeviceManager.get_joystick_names()
        available.extend(["none", "mouse", "keyboard"])
        available_lower = [x.lower() for x in available]

        device_ids = DeviceManager.get_joystick_ids()
        device_ids.extend(["none", "mouse", "keyboard"])

        # remove devices from available list if specified and found
        try:
            index = available_lower.index(config["joystick_port_1"].lower())
        except ValueError:
            pass
        else:
            del available[index]
            del available_lower[index]
        try:
            index = available_lower.index(config["joystick_port_0"].lower())
        except ValueError:
            pass
        else:
            del available[index]
            del available_lower[index]

        # if config in
        if config["joystick_port_1_mode"] in ["joystick", "cd32 gamepad"]:
            if not config["joystick_port_1"]:
                want = LauncherSettings.get("primary_joystick").lower()
                try:
                    index = available_lower.index(want)
                except ValueError:
                    index = -1
                logger.debug(f"available {available_lower}")
                logger.debug(f"want {want!r} index {index}")
                if index == -1:
                    index = len(available) - 1
                if index >= 0:
                    config["joystick_port_1"] = device_ids[index]
                    del available[index]
                    del available_lower[index]
                    del device_ids[index]
        elif config["joystick_port_1_mode"] in ["mouse"]:
            if not config["joystick_port_1"]:
                config["joystick_port_1"] = "mouse"
        elif config["joystick_port_1_mode"] in ["nothing"]:
            if not config["joystick_port_1"]:
                config["joystick_port_1"] = "none"

        if config["joystick_port_0_mode"] in ["joystick", "cd32 gamepad"]:
            if not config["joystick_port_0"]:
                want = LauncherSettings.get("secondary_joystick").lower()
                try:
                    index = available_lower.index(want)
                except ValueError:
                    index = -1
                if index == -1:
                    index = len(available) - 1
                if index >= 0:
                    config["joystick_port_0"] = device_ids[index]
                    del available[index]
                    del available_lower[index]
                    del device_ids[index]
        elif config["joystick_port_0_mode"] in ["mouse"]:
            if not config["joystick_port_0"]:
                config["joystick_port_0"] = "mouse"
        elif config["joystick_port_0_mode"] in ["nothing"]:
            if not config["joystick_port_0"]:
                config["joystick_port_0"] = "none"

    @classmethod
    def load_file(cls, path):
        try:
            return cls._load_file(path, "")
        except Exception:
            cls.load_default_config()
            logger.exception(f"Could not load config {path}")
        return False

    @classmethod
    def load_data(cls, data):
        logger.debug("Config.load_data")
        try:
            cls._load_file("", data)
        except Exception:
            cls.load_default_config()
            logger.exception("Could not load config data")

    @classmethod
    def create_fs_name(cls, name):
        name = name.replace(":", " - ")
        name = name.replace("*", "-")
        name = name.replace("?", "")
        name = name.replace("/", "-")
        name = name.replace("\\", "-")
        name = name.replace('"', "'")
        for i in range(3):
            name = name.replace("  ", " ")
        while name.endswith("."):
            name = name[:-1]
        name = name.strip()
        return name

    @classmethod
    def _load_file(cls, path, data):
        path = Paths.expand_path(path)
        if data:
            logger.debug("loading config from data")
        else:
            logger.debug(f"loading config from {path!r}")
            if not os.path.exists(path):
                logger.warning(f"config file does not exist: {path!r}")
        if data:
            raise Exception("_load_file (data) not implemented")
        else:
            config_xml_path = ""
            cp = ConfigParser(interpolation=None, strict=False)
            try:
                with open(path, "r", encoding="UTF-8") as f:
                    cp.read_file(f)
            except Exception as e:
                logger.warning(f"could not read config {path!r}: {e}")
                return False
            config = {}
            try:
                keys = cp.options("config")
            except NoSectionError:
                keys = []
            for key in keys:
                config[key] = cp.get("config", key)
            try:
                keys = cp.options("fs-uae")
            except NoSectionError:
                keys = []
            for key in keys:
                config[key] = cp.get("fs-uae", key)

        stored_path = (
            Paths.contract_path(path, force_real_case=False)
            if fsboot.is_portable()
            else path
        )
        LauncherSettings.set("config_path", stored_path)

        logger.debug(f"__changed before load: {cls.get('__changed')}")
        cls.load(config)
        logger.debug(f"__changed after load: {cls.get('__changed')}")
        # Changed may have been set by fix_loaded_config
        changed = cls.get("__changed", "0")

        config_name = config.get("__config_name", "")
        if config_name:
            config_name = cls.create_fs_name(config_name)
        else:
            config_name, ext = os.path.splitext(os.path.basename(path))

        LauncherSettings.set(Option.CONFIG_NAME, config_name)
        LauncherSettings.set("config_xml_path", config_xml_path)
        cls.set("__changed", changed)
        cls.apply_game_overrides()
        return True

    @classmethod
    def load_values(cls, values, uuid=""):
        LauncherSettings.set("config_path", "")
        platform_id = values.get("platform", "").lower()

        if platform_id in ["amiga", "cdtv", "cd32"]:
            value_config_loader = ValueConfigLoader(uuid=uuid)
            value_config_loader.load_values(values)
            config = value_config_loader.get_config()
            cls.load(config)
            values["__config_name"] = config.get("__config_name")
        else:
            raise Exception(f"Unsupported platform: {platform_id}")
        cls.post_load_values(values)
        cls.apply_game_overrides()

    @classmethod
    def game_override_identity(cls):
        config_path = LauncherSettings.get("config_path")
        if config_path:
            path = os.path.realpath(Paths.expand_path(config_path))
            return "config_path", os.path.normcase(path)
        variant_uuid = cls.get("variant_uuid")
        if variant_uuid:
            return "variant_uuid", variant_uuid.lower()
        return None

    @classmethod
    def apply_game_overrides(cls):
        from .game_overrides import game_override_store

        identity = cls.game_override_identity()
        cls._game_base_identity = identity
        cls._game_base_values = fsgs.config.values.copy()
        cls._game_override_values = {}
        cls._game_overrides_available = False
        if identity is not None:
            try:
                cls._game_override_values = game_override_store.get(identity)
            except (OSError, sqlite3.Error):
                logger.exception(
                    f"Could not load game overrides for {identity!r}; using the "
                    "game configuration without overrides",
                )
            else:
                cls._game_overrides_available = True
                fsgs.config.set(
                    cls._game_override_values.items(), mark_changed=False
                )
        cls.notify_game_override_context()

    @classmethod
    def set_from_netplay(cls, items):
        """Set values a netplay game's host decided.

        An override for this launcher's own game would keep its local
        value here, and the player's config would differ from the host's.
        So if the host's config changes an overridden key, the overrides
        stop applying: this is the host's game now. They stay stored, and
        apply again when that game is next loaded. A host applying its own
        document changes none of them, so its overrides stay in force.
        """
        items = list(items)
        overrides = cls.get_game_overrides()
        if any(
            key in overrides and fsgs.config.get(key) != value
            for key, value in items
        ):
            cls.leave_game_overrides()
        cls.set_multiple(items)

    @classmethod
    def leave_game_overrides(cls):
        """Stop applying the loaded game's overrides, until a game is next
        loaded."""
        cls._game_base_identity = None
        cls._game_base_values = {}
        cls._game_override_values = {}
        cls._game_overrides_available = False
        cls.notify_game_override_context()

    @classmethod
    def notify_game_override_context(cls):
        fsgs.signal.notify("config", ("__game_override_context", ""))

    @classmethod
    def game_overrides_available(cls):
        return (
            cls._game_overrides_available
            and cls._game_base_identity == cls.game_override_identity()
        )

    @classmethod
    def get_game_base_value(cls, key):
        if cls._game_base_identity != cls.game_override_identity():
            return ""
        return cls._game_base_values.get(key, "")

    @classmethod
    def get_game_overrides(cls):
        if cls.game_overrides_available():
            return cls._game_override_values.copy()
        return {}

    @classmethod
    def set_game_override(cls, key, value):
        from .game_overrides import game_override_store

        identity = cls.game_override_identity()
        if identity is None or not cls.game_overrides_available():
            raise ValueError("Game overrides are not available")
        game_override_store.set(identity, key, value)
        cls._game_override_values[key] = value
        fsgs.config.set(key, value, mark_changed=False)
        cls.notify_game_override_context()

    @classmethod
    def clear_game_override(cls, key):
        from .game_overrides import game_override_store

        identity = cls.game_override_identity()
        if identity is None or not cls.game_overrides_available():
            raise ValueError("Game overrides are not available")
        game_override_store.clear(identity, key)
        cls._game_override_values.pop(key, None)
        fsgs.config.set(key, cls.get_game_base_value(key), mark_changed=False)
        cls.notify_game_override_context()

    @classmethod
    def post_load_values(cls, values):
        logger.debug("POST_LOAD_VALUES")
        if values.get("__config_name", ""):
            logger.debug("__config_name was set")
            config_name = values.get("__config_name", "")
        else:
            config_name = (
                f"{values.get('game_name')} ({values.get('variant_name')})"
            )
        LauncherSettings.set("config_path", "")
        if config_name:
            config_name = cls.create_fs_name(config_name)
        LauncherSettings.set(Option.CONFIG_NAME, config_name)
        LauncherSettings.set("config_xml_path", "")
        cls.set("__changed", "0")

    @staticmethod
    def is_implicit_option(key):
        return key.startswith("__implicit_")

    @staticmethod
    def is_custom_uae_option(key):
        return key.startswith("uae_")

    @classmethod
    def is_custom_option(cls, key):
        return key not in cls.config_keys

    @classmethod
    def is_config_only_option(cls, key):
        if key in LauncherSettings.default_settings:
            # This key is specifically white-listed as a settings key
            return False
        if cls.is_custom_uae_option(key):
            return True
        if not cls.is_custom_option(key):
            return True
        return False

    @classmethod
    def fix_loaded_config(cls, config):
        logger.debug("Fix loaded config")

        checksum_tool = ChecksumTool(None)

        def fix_file_checksum(
            sha1_key, key, base_dir, is_rom=False, deferred=False
        ):
            path = config.get(key, "")
            # hack to synchronize URLs
            if path.startswith("http://") or path.startswith("https://"):
                sha1 = path
                config[sha1_key] = sha1
                return
            path = Paths.expand_path(path)
            sha1 = config.get(sha1_key, "")
            if not path:
                return
            if sha1:
                # assuming sha1 is correct
                return
            if deferred:
                # CD images can be large; resolve them after loading, on the
                # same worker used when inserting media.
                return
            if not os.path.exists(path):
                logger.debug(f"{path!r} does not exist")
                path = os.path.join(base_dir, path)
                if not os.path.exists(path):
                    logger.warning(f"{path!r} does not exist")
                    return
            if os.path.isdir(path):
                # could set a fake checksum here or something, to indicate
                # that it isn't supposed to be set..
                return
            logger.debug(f"checksumming {path!r}")
            size = os.path.getsize(path)
            if size > 64 * 1024 * 1024:
                # not checksumming large files right now
                logger.debug("not checksumming large file")
                return

            if is_rom:
                sha1 = checksum_tool.checksum_rom(path)
            else:
                sha1 = checksum_tool.checksum(path)
            config[sha1_key] = sha1

        for i in range(Amiga.MAX_FLOPPY_DRIVES):
            fix_file_checksum(
                f"x_floppy_drive_{i}_sha1",
                f"floppy_drive_{i}",
                FSGSDirectories.get_floppies_dir(),
            )
        for i in range(Amiga.MAX_FLOPPY_IMAGES):
            fix_file_checksum(
                f"x_floppy_image_{i}_sha1",
                f"floppy_image_{i}",
                FSGSDirectories.get_floppies_dir(),
            )
        for i in range(Amiga.MAX_CDROM_DRIVES):
            fix_file_checksum(
                f"x_cdrom_drive_{i}_sha1",
                f"cdrom_drive_{i}",
                FSGSDirectories.get_cdroms_dir(),
                deferred=True,
            )
        for i in range(Amiga.MAX_CDROM_IMAGES):
            fix_file_checksum(
                f"x_cdrom_image_{i}_sha1",
                f"cdrom_image_{i}",
                FSGSDirectories.get_cdroms_dir(),
                deferred=True,
            )
        for i in range(Amiga.MAX_HARD_DRIVES):
            fix_file_checksum(
                f"x_hard_drive_{i}_sha1",
                f"hard_drive_{i}",
                FSGSDirectories.get_hard_drives_dir(),
            )

        fix_file_checksum(
            "x_kickstart_file_sha1",
            "x_kickstart_file",
            FSGSDirectories.get_kickstarts_dir(),
            is_rom=True,
        )
        fix_file_checksum(
            "x_kickstart_ext_file_sha1",
            "x_kickstart_ext_file",
            FSGSDirectories.get_kickstarts_dir(),
            is_rom=True,
        )

        # Convert uaegfx_card to new graphics_card option
        uae_gfx_card = config.get(Option.UAEGFX_CARD, "")
        if uae_gfx_card:
            if uae_gfx_card == "1":
                if not config.get(Option.GRAPHICS_CARD, ""):
                    config[Option.GRAPHICS_CARD] = "uaegfx"
            del config[Option.UAEGFX_CARD]
            config["__changed"] = "1"
