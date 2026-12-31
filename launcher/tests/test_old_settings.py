from types import SimpleNamespace

from fsbc.settings import Settings
from launcher import launcherapp
from launcher.launcherapp import LauncherApp


def test_startup_clears_the_old_sync_config_settings(monkeypatch, tmp_path):
    path = tmp_path / "Settings.ini"
    path.write_text(
        "[settings]\n"
        "max_cdrom_drives = 0\n"
        "max_cdrom_images = 0\n"
        "max_floppy_drives = 2\n"
        "max_floppy_images = 2\n"
        "max_hard_drives = 0\n"
        "mode = custom\n"
        "custom_option = 1\n"
        "fullscreen_mode = window\n"
        "[launcher]\n"
        "version = 3.1.66\n",
        encoding="UTF-8",
    )
    settings = Settings(path=str(path))
    # Keep the test from saving at interpreter exit.
    settings._atexit_registered = True
    settings.verbose = False
    monkeypatch.setattr(Settings, "_instance", settings)
    monkeypatch.setattr(launcherapp, "app", SimpleNamespace(settings=settings))
    monkeypatch.setattr(
        launcherapp,
        "fsgs",
        SimpleNamespace(config=SimpleNamespace(add_from_argv=lambda: False)),
    )
    monkeypatch.setattr(LauncherApp, "settings_loaded", False)
    monkeypatch.setattr("sys.argv", ["fs-uae-launcher"])

    LauncherApp.load_settings()

    # An empty value is not written back or passed to FS-UAE.
    assert {key: value for key, value in settings.values.items() if value} == {
        "custom_option": "1",
        "fullscreen_mode": "window",
    }
