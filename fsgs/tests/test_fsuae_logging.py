import logging
import os
from types import SimpleNamespace

import fsgs.amiga.fsuae as fsuae_module
from fsgs.amiga.fsuae import FSUAE

SECRET = "two words, and more"


def test_secret_config_values_are_fully_masked(monkeypatch, caplog):
    monkeypatch.setattr(
        FSUAE, "start_with_args", classmethod(lambda cls, *a, **k: None)
    )
    caplog.set_level(logging.DEBUG, logger="fsgs.amiga.fsuae")

    _, config_file = FSUAE.start_with_config(
        [f"netplay_password = {SECRET}", "floppy_drive_0 = game.adf"]
    )
    try:
        with open(config_file, encoding="UTF-8") as f:
            written = f.read()
    finally:
        os.remove(config_file)

    assert "words" not in caplog.text and "more" not in caplog.text
    assert "netplay_password = ***" in caplog.text
    assert "floppy_drive_0 = game.adf" in caplog.text
    assert f"netplay_password = {SECRET}" in written


def test_secret_environment_values_are_fully_masked(monkeypatch, caplog):
    settings = SimpleNamespace(
        values={"MY_SERVICE_TOKEN": SECRET, "SDL_HINT_X": "1"}
    )
    monkeypatch.setattr(
        fsuae_module, "app", SimpleNamespace(settings=settings)
    )
    caplog.set_level(logging.DEBUG, logger="fsgs.amiga.fsuae")
    env = {}

    FSUAE.add_environment_from_settings(env)

    assert "words" not in caplog.text and "more" not in caplog.text
    assert "MY_SERVICE_TOKEN = ***" in caplog.text
    assert "SDL_HINT_X = 1" in caplog.text
    assert env["MY_SERVICE_TOKEN"] == SECRET
