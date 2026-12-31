from fsbc.settings import Settings
from fsbc.user import get_user_name
from launcher.option import Option
from .launcher_signal import LauncherSignal


class LauncherSettings(object):
    base_dir = ""

    # These are not used any more, and should be removed from settings if
    # found.
    old_keys = {
        "config_base",
        "config_refresh",
        # Net play over IRC, and the columns of its tab.
        "irc_nick",
        "irc_nickserv_pass",
        "irc_server",
        "netplay_column_sizes",
        # The Sync Config dialog's media limits, removed in #97. FS-UAE does
        # not read them either.
        "max_cdrom_drives",
        "max_cdrom_images",
        "max_floppy_drives",
        "max_floppy_images",
        "max_hard_drives",
        "mode",
    }

    # The main use of default_settings is actually to hide the corresponding
    # options from advanced settings (because there is UI for them, or
    # because the settings are internal)
    default_settings = {
        "__netplay_ready": "",
        "__config_refresh": "",
        "automatic_input_grab": "",
        Option.ARCADE_DATABASE: "",
        "arcade_fullscreen": "",
        Option.ATARI_DATABASE: "",
        "audio_frequency": "",
        "audio_buffer_target_size": "",
        "builtin_configs": "",
        Option.C64_DATABASE: "",
        "config_changed": "0",
        "config_name": "Unnamed Configuration",
        "config_feature": "",
        "config_path": "",
        Option.CPC_DATABASE: "",
        "config_search": "",
        "config_xml_path": "",
        "configurations_dir_mtime": "",
        "database_auth": "",
        "database_email": "",
        "database_feature": "",
        "database_password": "",
        "database_server": "",
        Option.DATABASE_SHOW_ADULT: "",
        Option.DATABASE_SHOW_GAMES: "",
        Option.DATABASE_SHOW_UNPUBLISHED: "",
        "database_username": "",
        "device_id": "",
        Option.DOS_DATABASE: "",
        "fsaa": "",
        "floppy_drive_volume": "",
        Option.FLOPPY_DRIVE_VOLUME_EMPTY: "",
        "fullscreen": "",
        "game_uuid": "",
        "game_list_uuid": "",
        Option.GB_DATABASE: "",
        Option.GBA_DATABASE: "",
        Option.GBC_DATABASE: "",
        "initial_input_grab": "",
        "keep_aspect": "",
        "kickstarts_dir_mtime": "",
        "kickstart_setup": "",
        "language": "",
        "last_cartridge_dir": "",
        "last_cd_dir": "",
        "last_floppy_dir": "",
        "last_hd_dir": "",
        "last_rom_dir": "",
        "last_scan": "",
        "last_tape_dir": "",
        "last_settings_page": "",
        "launcher_monitor": "",
        Option.LAUNCHER_CLOSE_BUTTONS: "",
        Option.LAUNCHER_THEME: "",
        "low_latency_vsync": "",
        "maximized": "0",
        "middle_click_ungrab": "",
        "monitor": "",
        "mouse_speed": "",
        Option.NEOGEO_DATABASE: "",
        Option.NES_DATABASE: "",
        "netplay_feature": "1",
        Option.NETPLAY_HOST_PORT: "",
        "netplay_last_host_server": "",
        Option.NETPLAY_LINKED_AMIGAS: "",
        Option.NETPLAY_NAME: "",
        Option.NETPLAY_PUBLIC_ADDRESS: "",
        Option.NETPLAY_SERVERS: "",
        "netplay_tag": "",
        "parent_uuid": "",
        Option.PLATFORMS_FEATURE: "",
        "primary_joystick": "",
        Option.PSX_DATABASE: "",
        "scan_configs": "1",
        "scan_files": "1",
        "scan_roms": "1",
        "search_path": "",
        "secondary_joystick": "",
        Option.SMD_DATABASE: "",
        Option.SMD_EMULATOR: "",
        Option.SMS_DATABASE: "",
        Option.SNES_DATABASE: "",
        "stereo_separation": "",
        "swap_ctrl_keys": "",
        "texture_filter": "",
        "texture_format": "",
        Option.TG16_DATABASE: "",
        Option.TGCD_DATABASE: "",
        "__variant_rating": "",
        "video_format": "",
        "video_sync": "",
        "video_sync_method": "",
        Option.WHDLOAD_PRELOAD: "",
        Option.WHDLOAD_SPLASH_DELAY: "",
        Option.WHDLOAD_QUIT_KEY: "",
        "zoom": "",
        Option.ZXS_DATABASE: "",
    }

    settings = default_settings.copy()

    initialize_from_config = {"fullscreen"}

    @classmethod
    def get(cls, key):
        return Settings.instance().get(key)

    @classmethod
    def set(cls, key, value):
        Settings.instance()[key] = value

    @classmethod
    def keys(cls):
        return Settings.instance().values.keys()

    @classmethod
    def items(cls):
        return Settings.instance().values.items()

    @classmethod
    def add_listener(cls, listener):
        LauncherSignal.add_listener("setting", listener)

    @classmethod
    def remove_listener(cls, listener):
        LauncherSignal.remove_listener("setting", listener)

    @classmethod
    def copy_irc_nick_to_netplay_name(cls):
        """The netplay name replaced the IRC nick: start it from the nick a
        user already chose, before old_keys clears it."""
        if not cls.get(Option.NETPLAY_NAME).strip():
            nick = cls.get("irc_nick").strip()
            if nick:
                cls.set(Option.NETPLAY_NAME, nick)

    @classmethod
    def get_netplay_name(cls):
        """The name other players see, at most 32 bytes as the lobby
        allows."""
        value = (
            cls.get(Option.NETPLAY_NAME).strip() or get_user_name() or "User"
        )
        return value.encode("utf-8")[:32].decode("utf-8", "ignore")

    @classmethod
    def linked_amigas_enabled(cls):
        """Whether to host and join games that link separate Amigas."""
        value = cls.get(Option.NETPLAY_LINKED_AMIGAS)
        if not value:
            value = Option.get(Option.NETPLAY_LINKED_AMIGAS)["default"]
        return value == "1"

    @classmethod
    def get_netplay_host_port(cls):
        try:
            port = int(cls.get(Option.NETPLAY_HOST_PORT))
        except ValueError:
            port = int(Option.get(Option.NETPLAY_HOST_PORT)["default"])
        return min(max(port, 1024), 65535)
