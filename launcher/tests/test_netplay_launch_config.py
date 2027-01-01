from types import SimpleNamespace

import pytest

from launcher.launcher_config import LauncherConfig
from launcher.launcher_settings import LauncherSettings
from launcher.launcherapp import AmigaLaunchTask, LauncherApp

# What FS-UAE was told last time, left in a loaded config or custom options.
OLD = {
    "netplay_server": "old.example",
    "netplay_password": "old-password",
    "netplay_port": "25100",
}


def prepare(monkeypatch, config):
    monkeypatch.setattr(LauncherSettings, "items", lambda: {}.items())
    monkeypatch.setattr(LauncherConfig, "get_game_overrides", lambda: {})
    monkeypatch.setattr(
        "launcher.devicemanager.DeviceManager.get_devices_for_ports",
        lambda config: [SimpleNamespace(id="none") for _ in range(4)],
    )
    return LauncherApp.prepare_config(config)


def netplay_keys(prepared):
    return {key: prepared[key] for key in OLD}


def test_a_netplay_game_tells_fs_uae_only_its_own_server(monkeypatch):
    prepared = prepare(
        monkeypatch,
        {
            **OLD,
            "__netplay_game": "game-id",
            "__netplay_host": "203.0.113.5",
            "__netplay_password": "",
            "__netplay_port": "25101",
        },
    )
    assert netplay_keys(prepared) == {
        "netplay_server": "203.0.113.5",
        "netplay_password": "",
        "netplay_port": "25101",
    }


def test_outside_a_netplay_game_the_configs_own_keys_stay(monkeypatch):
    # Set by hand for FS-UAE's own netplay; the launcher isn't in a game.
    prepared = prepare(monkeypatch, dict(OLD))
    assert netplay_keys(prepared) == OLD


def test_a_linked_game_gets_a_serial_port_and_no_netplay(monkeypatch):
    prepared = prepare(
        monkeypatch,
        {
            **OLD,
            "netplay_tag": "DVE",
            "serial_port": "/dev/ttyS0",
            "__netplay_game": "game-id",
            "__netplay_host": "203.0.113.5",
            "__netplay_password": "secret",
            "__netplay_port": "25101",
            "floppy_drive_0": "Nitro.adf",
        },
    )
    LauncherApp.prepare_linked_config(prepared, 40123)
    assert prepared["serial_port"] == "tcp://127.0.0.1:40123"
    assert not [key for key in prepared if key.startswith("netplay_")]
    assert prepared["floppy_drive_0"] == "Nitro.adf"


def test_other_games_keep_their_serial_port(monkeypatch):
    prepared = prepare(monkeypatch, {"serial_port": "/dev/ttyS0"})
    assert prepared["serial_port"] == "/dev/ttyS0"


def test_players_who_share_one_amiga_have_no_serial_port(monkeypatch):
    # Only one of them would hear what is plugged in there.
    prepared = prepare(
        monkeypatch,
        {"serial_port": "/dev/ttyS0", "__netplay_game": "game-id"},
    )
    assert prepared["serial_port"] == ""


@pytest.mark.parametrize("fails", [False, True])
def test_the_cable_is_plugged_in_while_fs_uae_runs(fails):
    happened = []

    def run_sequence():
        happened.append("run")
        if fails:
            raise RuntimeError("FS-UAE is missing")

    task = AmigaLaunchTask(
        SimpleNamespace(run_sequence=run_sequence),
        SimpleNamespace(
            start=lambda: happened.append("start"),
            stop=lambda: happened.append("stop"),
        ),
    )
    if fails:
        with pytest.raises(RuntimeError):
            task.run()
    else:
        task.run()
    assert happened == ["start", "run", "stop"]
