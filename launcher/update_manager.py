import logging
import threading

import requests

import launcher.version
from fsbc.application import Application
from fsbc.system import windows, macosx, linux
from fsbc.util import compare_versions, unused
from fstd.desktop import open_url_in_browser
from .launcher_settings import LauncherSettings
from .launcher_signal import LauncherSignal

logger = logging.getLogger(__name__)


class UpdateManager:
    @classmethod
    def run_update_check(cls):
        threading.Thread(target=cls.update_thread_function).start()

    @classmethod
    def update_thread_function(cls):
        try:
            cls._update_thread_function()
        except Exception:
            logger.exception("Update check failed")

    @classmethod
    def series(cls):
        if "dev" in Application.instance().version:
            return "devel"
        elif "beta" in Application.instance().version:
            return "beta"
        return "stable"

    @classmethod
    def _update_thread_function(cls):
        if windows:
            platform = "windows"
        elif macosx:
            platform = "macosx"
        elif linux:
            platform = "linux"
        else:
            platform = "other"
        url = f"https://fs-uae.net/{cls.series()}/latest-{platform}"
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        version_str = r.text.strip()
        logger.debug("latest version available: %s", version_str)
        logger.debug("current version: %s", launcher.version.VERSION)
        result = compare_versions(version_str, launcher.version.VERSION)
        update_available = result > 0 and version_str != "9.9.9"
        # Info only when an update exists; otherwise routine detail.
        logger.log(
            logging.INFO if update_available else logging.DEBUG,
            "update check result: %s",
            result,
        )
        if update_available:
            web_url = f"https://fs-uae.net/{cls.series()}/download/"
            LauncherSignal.broadcast("update_available", version_str, web_url)
            # Safe from this worker thread: setting signals are queued for the UI.
            LauncherSettings.set("__update_available", version_str)

    @classmethod
    def start_update(cls, version_str):
        unused(version_str)
        web_url = f"https://fs-uae.net/{cls.series()}/download/"
        open_url_in_browser(web_url)
