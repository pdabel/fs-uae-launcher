import logging

from fsbc.logging import redact_secrets
from fsgs.amiga.amiga import Amiga
from fsgs.option import Option

logger = logging.getLogger(__name__)

CONFIG_KEY_BLACKLIST = [
    "_*",
    "amigamemo_url",
    "config_feature",
    "config_name",
    "config_search",
    "configurations_dir_mtime",
    "database_arcade",
    "database_dos",
    "database_gba",
    "database_locker",
    "database_nes",
    "database_show_adult",
    "database_show_games",
    "database_snes",
    "database_url",
    "developer",
    "front_sha1",
    "hol_url",
    "irc_nick",
    "kickstarts_dir_mtime",
    "languages",
    "last_cd_dir",
    "last_floppy_dir",
    "last_hd_dir",
    "last_rom_dir",
    "last_scan",
    "last_settings_page",
    Option.LAUNCHER_SHOW_EDITOR,
    Option.LAUNCHER_THEME,
    Option.MONITOR,
    "lemon_url",
    "mobygames_url",
    "netplay_feature",
    "parent_uuid",
    "platform",
    "players",
    "primary_joystick",
    "publisher",
    Option.QUICK_SETTINGS_OPTIONS,
    "screen1_sha1",
    "screen2_sha1",
    "screen3_sha1",
    "screen4_sha1",
    "screen5_sha1",
    "search_path",
    "title_sha1",
    "variant_rating",
    "variant_uuid",
    "whdload_url",
    "wikipedia_url",
    "x_*",
    "year",
]


class ConfigWriter(object):
    def __init__(self, config):
        self.config = config

    def create_fsuae_config(self):
        logger.debug("create_fsuae_config")
        c = []

        num_drives = 0
        for i in range(Amiga.MAX_FLOPPY_DRIVES):
            key = f"floppy_drive_{i}"
            value = self.config.get(key)
            if value:
                num_drives = i + 1
        num_drives = max(1, num_drives)

        logger.debug("CONFIG")
        c.append("[fs-uae]")
        for key in sorted(self.config.keys()):
            ignore = False
            if key.startswith("floppy_drive_"):
                for i in range(4):
                    if key == f"floppy_drive_{i}":
                        if i >= num_drives:
                            ignore = True
                            break
            normalized_key = key.lower().replace("-", "_")
            for ignore_key in CONFIG_KEY_BLACKLIST:
                if ignore_key == normalized_key or (
                    ignore_key.endswith("*")
                    and normalized_key.startswith(ignore_key[:-1])
                ):
                    ignore = True
            if ignore:
                continue
            value = self.config[key]
            # Keys such as netplay_password are masked, not printed.
            logger.debug(f"{redact_secrets(f'{key} = {value!r}')}")
            value = value.replace("\\", "\\\\")
            if value:
                c.append(f"{key} = {value}")

        return c
