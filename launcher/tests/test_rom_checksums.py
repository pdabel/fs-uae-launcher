import hashlib
import threading
from types import SimpleNamespace

from fsgs.amiga.amiga import Amiga
import launcher.launcher_config as launcher_config
from launcher.launcher_config import LauncherConfig


def test_update_kickstart_runs_in_worker_and_ignores_stale_selection(
    monkeypatch,
):
    class Config:
        values = {
            "amiga_model": "A1200",
            "kickstart_file": "kick.rom",
            "kickstart_ext_file": "",
        }

        def get(self, key, default=""):
            return self.values.get(key, default)

    config = Config()
    monkeypatch.setattr(
        launcher_config, "fsgs", SimpleNamespace(config=config)
    )
    callbacks = []
    callback_queued = threading.Event()
    applied = []
    worker_threads = []

    def update_config(cls, config_dict):
        worker_threads.append(threading.current_thread())
        config_dict.update(
            {
                "x_kickstart_file": "kick.rom",
                "x_kickstart_file_sha1": "sha1",
                "x_kickstart_ext_file": "",
                "x_kickstart_ext_file_sha1": "",
            }
        )

    def call_after(callback):
        callbacks.append(callback)
        callback_queued.set()

    monkeypatch.setattr(
        LauncherConfig,
        "update_kickstart_in_config_dict",
        classmethod(update_config),
    )
    monkeypatch.setattr(launcher_config, "call_after", call_after)
    monkeypatch.setattr(
        LauncherConfig,
        "set_multiple",
        classmethod(lambda cls, items: applied.extend(items)),
    )

    LauncherConfig.update_kickstart()
    assert callback_queued.wait(2)
    assert worker_threads[0] is not threading.current_thread()
    callbacks.pop()()
    assert applied == [
        ("x_kickstart_file", "kick.rom"),
        ("x_kickstart_file_sha1", "sha1"),
        ("x_kickstart_ext_file", ""),
        ("x_kickstart_ext_file_sha1", ""),
    ]

    callback_queued.clear()
    LauncherConfig.update_kickstart()
    assert callback_queued.wait(2)
    config.values["kickstart_file"] = "new-kick.rom"
    callbacks.pop()()
    assert len(applied) == 4


def test_explicit_rom_checksum(tmp_path):
    rom = tmp_path / "kick.rom"
    rom.write_bytes(b"kickstart data")

    sha1 = LauncherConfig.checksum_explicit_rom(
        str(rom),
        str(tmp_path),
    )

    assert sha1 == hashlib.sha1(b"kickstart data").hexdigest()


def test_explicit_rom_checksum_relative_to_kickstart_dir(tmp_path):
    rom = tmp_path / "kick.rom"
    rom.write_bytes(b"kickstart data")

    sha1 = LauncherConfig.checksum_explicit_rom("kick.rom", str(tmp_path))

    assert sha1 == hashlib.sha1(b"kickstart data").hexdigest()


def test_explicit_rom_checksum_missing_file():
    assert (
        LauncherConfig.checksum_explicit_rom("missing.rom", "/missing") == ""
    )


def test_explicit_rom_checksum_url():
    url = "https://example.invalid/kick.rom"
    assert LauncherConfig.checksum_explicit_rom(url, "/missing") == url


def test_update_explicit_kickstarts(tmp_path):
    kickstart = tmp_path / "kick.rom"
    kickstart.write_bytes(b"main kickstart")
    ext = tmp_path / "ext.rom"
    ext.write_bytes(b"extension kickstart")
    config = {
        "amiga_model": "A1200",
        "kickstart_file": str(kickstart),
        "kickstart_ext_file": str(ext),
    }

    LauncherConfig.update_kickstart_in_config_dict(config)

    assert config["x_kickstart_file"] == str(kickstart)
    assert (
        config["x_kickstart_file_sha1"]
        == hashlib.sha1(b"main kickstart").hexdigest()
    )
    assert config["x_kickstart_ext_file"] == str(ext)
    assert (
        config["x_kickstart_ext_file_sha1"]
        == hashlib.sha1(b"extension kickstart").hexdigest()
    )


def test_update_internal_kickstart():
    config = {
        "amiga_model": "A1200",
        "kickstart_file": "internal",
        "kickstart_ext_file": "",
    }

    LauncherConfig.update_kickstart_in_config_dict(config)

    assert config["x_kickstart_file"] == "internal"
    assert config["x_kickstart_file_sha1"] == Amiga.INTERNAL_ROM_SHA1
    assert config["x_kickstart_ext_file"] == ""
    assert config["x_kickstart_ext_file_sha1"] == ""
