"""LauncherConfig.load_file: sections, naming, overrides and failures."""

import pytest


@pytest.fixture
def loader(tmp_path, monkeypatch):
    """LauncherConfig with settings and config state kept in dicts.

    Nothing reaches the user's settings file or the live fsgs config: the
    test sees what load_file hands to load() and which settings it writes.
    """
    import fsboot
    from fsbc.settings import Settings
    from launcher.launcher_config import LauncherConfig

    state = {"settings": {}, "loaded": [], "defaults": 0, "overrides": 0}

    def load_default_config():
        state["defaults"] += 1

    def apply_game_overrides():
        state["overrides"] += 1

    monkeypatch.setattr(fsboot, "is_portable", lambda: False)
    monkeypatch.setattr(
        Settings,
        "get",
        lambda self, key, default="": state["settings"].get(key, ""),
    )
    monkeypatch.setattr(
        Settings,
        "set",
        lambda self, key, value: state["settings"].update({key: value}),
    )
    monkeypatch.setattr(LauncherConfig, "load", state["loaded"].append)
    monkeypatch.setattr(LauncherConfig, "get", lambda key, default="": default)
    monkeypatch.setattr(LauncherConfig, "set", lambda key, value: None)
    monkeypatch.setattr(
        LauncherConfig, "load_default_config", load_default_config
    )
    monkeypatch.setattr(
        LauncherConfig, "apply_game_overrides", apply_game_overrides
    )
    return LauncherConfig, state


def test_fs_uae_section_overrides_legacy_config_section(loader, tmp_path):
    config_class, state = loader
    path = tmp_path / "Saved.fs-uae"
    path.write_text(
        "[config]\namiga_model = A500\nfloppy_drive_0 = Spiel.adf\n"
        "[fs-uae]\namiga_model = A1200\n"
        "__config_name = Zoë: Part 1?\n",
        encoding="UTF-8",
    )

    assert config_class.load_file(str(path)) is True

    assert state["loaded"] == [
        {
            "amiga_model": "A1200",
            "floppy_drive_0": "Spiel.adf",
            "__config_name": "Zoë: Part 1?",
        }
    ]
    # create_fs_name makes the stored name safe to use as a file name.
    assert state["settings"]["config_name"] == "Zoë - Part 1"
    assert state["settings"]["config_path"] == str(path)
    assert state["overrides"] == 1
    assert state["defaults"] == 0


def test_name_falls_back_to_file_name(loader, tmp_path):
    config_class, state = loader
    path = tmp_path / "My Game.fs-uae"
    path.write_text("[fs-uae]\namiga_model = A500\n")

    assert config_class.load_file(str(path)) is True

    assert state["settings"]["config_name"] == "My Game"


def test_missing_file_returns_false_without_loading(loader, tmp_path):
    config_class, state = loader

    assert config_class.load_file(str(tmp_path / "missing.fs-uae")) is False

    assert state["loaded"] == []
    assert state["defaults"] == 0
    assert "config_path" not in state["settings"]


def test_failed_load_falls_back_to_default_config(
    loader, tmp_path, monkeypatch
):
    config_class, state = loader
    path = tmp_path / "Broken.fs-uae"
    path.write_text("[fs-uae]\namiga_model = A500\n")

    def failing_load(config):
        raise ValueError("synthetic failure")

    monkeypatch.setattr(config_class, "load", failing_load)

    assert config_class.load_file(str(path)) is False

    assert state["defaults"] == 1
