from types import SimpleNamespace

from fsgs.displays import (
    display_id,
    display_label,
    fsuae_monitor,
    screen_index,
)


def display(name, horizontal=0, vertical=0, serial=""):
    geometry = SimpleNamespace(
        x=lambda: horizontal,
        y=lambda: vertical,
        width=lambda: 1920,
        height=lambda: 1080,
    )
    return SimpleNamespace(
        name=lambda: name,
        manufacturer=lambda: "Test Manufacturer",
        model=lambda: "Test Display",
        serialNumber=lambda: serial,
        geometry=lambda: geometry,
        refreshRate=lambda: 60.0,
    )


def use_window_settings(monkeypatch, settings, config=None):
    """Stub what GameDriver.window_size() reads: the game config, then the
    launcher settings."""
    from fsbc.settings import Settings
    from fsgs.context import fsgs

    monkeypatch.setattr(
        Settings,
        "get",
        lambda self, key, default="": settings.get(key, default),
    )
    monkeypatch.setattr(fsgs.config, "values", dict(config or {}))


def test_selected_display_survives_enumeration_and_position_changes():
    first = display("DP-1", -1920)
    second = display("HDMI-1", serial="second")
    selected = display_id(second)
    assert screen_index([first, second], selected, first) == 1
    moved = display("HDMI-1", 0, -1080, "second")
    assert screen_index([moved, first], selected, first) == 0


def test_disconnected_monitor_falls_back_to_primary():
    first = display("DP-1")
    primary = display("HDMI-1", 1920)
    assert (
        screen_index([first, primary], display_id(display("Missing")), primary)
        == 1
    )
    assert screen_index([first, primary], "", primary) == 1
    assert screen_index([first, primary], "primary", primary) == 1
    assert screen_index([], "primary") is None


def test_legacy_positions_remain_readable_with_vertical_displays():
    bottom = display("Bottom", 0, 1080)
    top = display("Top")
    assert screen_index([bottom, top], "left", bottom) == 1
    assert screen_index([bottom, top], "right", bottom) == 0


def test_display_label_contains_identity_resolution_and_position():
    label = display_label(display("DP-1", -1920, 100))
    assert "DP-1" in label
    assert "Test Display" in label
    assert "1920x1080" in label
    assert "-1920,100" in label


def test_native_fsuae_fullscreen_translation_does_not_use_qt_enumeration_order():
    left = display("DP-1", -1920)
    right = display("HDMI-1")
    assert fsuae_monitor([right, left], display_id(left), right) == "left"
    assert fsuae_monitor([right, left], display_id(right), left) == "right"
    assert (
        fsuae_monitor([right, left], display_id(display("Missing")), right)
        == "right"
    )
    monitors = [display(str(index), index * 1920) for index in range(4)]
    assert [
        fsuae_monitor(monitors, display_id(screen)) for screen in monitors
    ] == ["left", "middle-left", "middle-right", "right"]


def test_native_fsuae_reports_layouts_its_fullscreen_option_cannot_represent():
    monitors = [display(str(index), index * 1920) for index in range(5)]
    assert fsuae_monitor(monitors, display_id(monitors[2])) is None
    stacked = [display("top"), display("bottom", 0, 1080)]
    assert fsuae_monitor(stacked, display_id(stacked[1])) is None
    assert fsuae_monitor([], "primary") is None


def test_fsuae_starts_on_selected_display_not_launcher_monitor(monkeypatch):
    from fsgs.amiga.fsuae import FSUAE
    from fsgs.drivers.gamedriver import GameDriver

    first = display("DP-1")
    selected = display("HDMI-1", -1920)
    monkeypatch.setattr(
        GameDriver, "_screens", lambda: ([first, selected], first)
    )
    settings = {
        "monitor": display_id(selected),
        "window_width": "960",
        "window_height": "540",
    }
    use_window_settings(monkeypatch, settings)
    assert GameDriver.screen_rect_for_monitor(settings["monitor"]) == (
        -1920,
        0,
        1920,
        1080,
    )
    assert GameDriver.screen_index_for_monitor(settings["monitor"]) == 1
    args = []
    environment = {}
    FSUAE.center_window(args, environment, monitor=settings["monitor"])
    assert args == ["--monitor=left", "--window-x=-1440", "--window-y=270"]
    assert environment["SDL_VIDEO_WINDOW_POS"] == "-1440,270"


def test_monitor_identity_is_not_written_to_emulator_config():
    from fsgs.amiga.configwriter import ConfigWriter

    config = ConfigWriter(
        {"monitor": display_id(display("DP-1")), "amiga_model": "A500"}
    ).create_fsuae_config()
    assert "amiga_model = A500" in config
    assert not any(line.startswith("monitor =") for line in config)


def test_actual_fsuae_process_receives_selected_screen_position(monkeypatch):
    from unittest.mock import Mock
    from fsgs.amiga.fsuae import FSUAE
    from fsgs.drivers.gamedriver import GameDriver

    selected = display_id(display("HDMI-1"))
    use_window_settings(
        monkeypatch, {"window_width": "960", "window_height": "540"}
    )
    monkeypatch.setattr(
        GameDriver,
        "screen_rect_for_monitor",
        lambda monitor: (1920, -1080, 1920, 1080),
    )
    monkeypatch.setattr(
        GameDriver, "fsuae_monitor_for_monitor", lambda monitor: "right"
    )
    monkeypatch.setattr(
        "fsgs.amiga.fsuae.PluginExecutableFinder.find_executable",
        lambda self, name: "/emulator/fs-uae",
    )
    monkeypatch.setattr(
        FSUAE, "add_environment_from_settings", lambda env: None
    )
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.delenv("__GL_SYNC_TO_VBLANK", raising=False)
    process = Mock()
    monkeypatch.setattr("fsgs.amiga.fsuae.subprocess.Popen", process)
    FSUAE.start_with_args(["/temporary/config.fs-uae"], monitor=selected)
    args = process.call_args.args[0]
    assert args == [
        "/emulator/fs-uae",
        "/temporary/config.fs-uae",
        "--monitor=right",
        "--window-x=2400",
        "--window-y=-810",
    ]
    assert (
        process.call_args.kwargs["env"]["SDL_VIDEO_WINDOW_POS"] == "2400,-810"
    )


def test_missing_fsuae_executable_fails_before_starting_a_process(
    monkeypatch,
):
    from unittest.mock import Mock

    import pytest

    from fsgs.amiga.fsuae import FSUAE

    monkeypatch.setattr(
        "fsgs.amiga.fsuae.PluginExecutableFinder.find_executable",
        lambda self, name: None,
    )
    process = Mock()
    monkeypatch.setattr("fsgs.amiga.fsuae.subprocess.Popen", process)
    with pytest.raises(Exception, match="Could not find fs-uae executable"):
        FSUAE.start_with_args(["/temporary/config.fs-uae"])
    process.assert_not_called()


def test_generic_driver_uses_same_monitor_for_window_placement(monkeypatch):
    from fsgs.drivers.gamedriver import GameDriver

    use_window_settings(monkeypatch, {})
    driver = SimpleNamespace(
        window_size=GameDriver.window_size,
        screen_rect=lambda: (-1920, 0, 1920, 1080),
    )
    environment = {}
    GameDriver.update_environment_with_centering_info(driver, environment)
    assert environment["SDL_VIDEO_WINDOW_POS"] == "-1440,270"
    assert environment["FSGS_WINDOW_CENTER"] == "-960,540"


def test_window_size_prefers_the_game_config(monkeypatch):
    from fsgs.drivers.gamedriver import GameDriver

    use_window_settings(
        monkeypatch,
        {"window_width": "1280", "window_height": "720"},
        config={"window_width": "640", "window_height": ""},
    )
    assert GameDriver.window_size() == (640, 720)


def test_window_size_defaults_when_unset_or_invalid(monkeypatch):
    from fsgs.drivers.gamedriver import GameDriver

    use_window_settings(monkeypatch, {"window_width": "wide"})
    assert GameDriver.window_size() == (960, 540)


def test_screen_helpers_fall_back_without_a_qt_application(monkeypatch):
    from fsgs.drivers.gamedriver import GameDriver

    monkeypatch.setattr(GameDriver, "_screens", lambda: ([], None))
    assert GameDriver.screen_rect_for_monitor("primary") == (0, 0, 1280, 720)
    assert GameDriver.screen_index_for_monitor("primary") == 0
    assert GameDriver.fsuae_monitor_for_monitor("primary") is None
    assert GameDriver.screen_refresh_rate_for_monitor("primary") == 0


def test_refresh_rate_uses_selected_qt_screen_when_xrandr_does_not_match(
    monkeypatch,
):
    from fsgs.drivers.gamedriver import GameDriver

    screen = display("DP-1")
    monkeypatch.setattr(GameDriver, "_screens", lambda: ([screen], screen))
    tool = SimpleNamespace(
        screens_xrandr=lambda: {(0, 0, 800, 600): {"refresh_rate": 50}}
    )
    monkeypatch.setattr(
        "fsgs.drivers.gamedriver.RefreshRateTool", lambda: tool
    )
    assert GameDriver.screen_refresh_rate_for_monitor(display_id(screen)) == 60


def test_refresh_rate_uses_xrandr_when_its_geometry_matches(monkeypatch):
    from fsbc.system import System
    from fsgs.drivers.gamedriver import GameDriver

    # Pin Linux: on Windows and macOS the Qt rate is used without xrandr.
    monkeypatch.setattr(System, "windows", False)
    monkeypatch.setattr(System, "macos", False)
    screen = display("DP-1")
    monkeypatch.setattr(GameDriver, "_screens", lambda: ([screen], screen))
    tool = SimpleNamespace(
        screens_xrandr=lambda: {(0, 0, 1920, 1080): {"refresh_rate": 50.02}}
    )
    monkeypatch.setattr(
        "fsgs.drivers.gamedriver.RefreshRateTool", lambda: tool
    )
    assert (
        GameDriver.screen_refresh_rate_for_monitor(display_id(screen)) == 50.02
    )


# Synthetic "xrandr -q" output: two connected displays side by side, one
# with a named mode, and a disconnected output.
XRANDR_OUTPUT = b"""\
Screen 0: minimum 8 x 8, current 3600 x 1080, maximum 32767 x 32767
HDMI-1 connected primary 1920x1080+0+0 (normal left inverted right) 531mm x 298mm
   1920x1080     60.00*+  50.00
   Amiga         50.02
DP-1 connected 1680x1050+1920+0 (normal left inverted right) 474mm x 296mm
   1680x1050     59.95 +  49.97*
VGA-1 disconnected (normal left inverted right x axis y axis)
"""


def test_xrandr_screens_are_keyed_by_geometry_with_current_rate(monkeypatch):
    import io

    from fsgs.refreshratetool import RefreshRateTool

    monkeypatch.setattr(
        "fsgs.refreshratetool.subprocess.Popen",
        lambda args, stdout: SimpleNamespace(stdout=io.BytesIO(XRANDR_OUTPUT)),
    )
    screens = RefreshRateTool().screens_xrandr()
    assert {key: value["refresh_rate"] for key, value in screens.items()} == {
        (0, 0, 1920, 1080): 60.0,
        (1920, 0, 1680, 1050): 49.97,
    }


def test_missing_xrandr_falls_back_to_the_qt_refresh_rate(
    tmp_path, monkeypatch
):
    from fsbc.system import System
    from fsgs.drivers.gamedriver import GameDriver
    from fsgs.refreshratetool import RefreshRateTool

    # The real command with an empty PATH: /usr/bin/env starts, finds no
    # xrandr and exits 127 with nothing on stdout. No exception is raised.
    monkeypatch.setenv("PATH", str(tmp_path))
    assert RefreshRateTool().screens_xrandr() == {}

    monkeypatch.setattr(System, "windows", False)
    monkeypatch.setattr(System, "macos", False)
    screen = display("DP-1")
    monkeypatch.setattr(GameDriver, "_screens", lambda: ([screen], screen))
    assert GameDriver.screen_refresh_rate_for_monitor(display_id(screen)) == 60


def test_xrandr_command_that_cannot_start_returns_no_screens(monkeypatch):
    from fsgs.refreshratetool import RefreshRateTool

    # Only when /usr/bin/env itself cannot run; a missing xrandr is above.
    def env_cannot_start(args, stdout):
        raise FileNotFoundError("/usr/bin/env")

    monkeypatch.setattr(
        "fsgs.refreshratetool.subprocess.Popen", env_cannot_start
    )
    assert RefreshRateTool().screens_xrandr() == {}


def test_saved_serial_follows_reconnected_monitor():
    saved = display_id(display("DP-1", serial="physical-monitor"))
    primary = display("HDMI-1", serial="other-monitor")
    reconnected = display("DP-2", serial="physical-monitor")
    assert screen_index([primary, reconnected], saved, primary) == 1


def test_ambiguous_serial_does_not_select_arbitrary_monitor():
    saved = display_id(display("DP-1", serial="duplicate"))
    primary = display("HDMI-1", serial="other")
    assert (
        screen_index(
            [
                display("DP-2", serial="duplicate"),
                primary,
                display("DP-3", serial="duplicate"),
            ],
            saved,
            primary,
        )
        == 1
    )


def test_explicit_context_monitor_overrides_global_selection(monkeypatch):
    from fsgs.amiga.fsuae import FSUAE
    from fsgs.drivers.gamedriver import GameDriver
    from launcher.launcher_config import LauncherConfig
    from launcher.launcher_settings import LauncherSettings

    monkeypatch.setattr(
        LauncherConfig, "get", lambda key: "global" if key == "monitor" else ""
    )
    monkeypatch.setattr(LauncherSettings, "get", lambda key: "")
    selected = []
    monkeypatch.setattr(
        GameDriver,
        "screen_rect_for_monitor",
        lambda monitor: selected.append(monitor) or (0, 0, 1920, 1080),
    )
    monkeypatch.setattr(
        GameDriver, "fsuae_monitor_for_monitor", lambda monitor: None
    )
    FSUAE.center_window([], {}, monitor="context")
    FSUAE.center_window([], {}, monitor="")
    assert selected == ["context", ""]


def test_startup_forwards_effective_monitor(tmp_path, monkeypatch):
    from fsgs.amiga.fsuae import FSUAE
    from unittest.mock import Mock

    startup = Mock()
    monkeypatch.setattr(FSUAE, "start_with_args", startup)
    _, path = FSUAE.start_with_config(
        ["amiga_model = A500"], monitor="context"
    )
    try:
        assert startup.call_args.kwargs["monitor"] == "context"
    finally:
        from pathlib import Path

        Path(path).unlink()


def test_amiga_driver_forwards_its_launch_context_monitor(monkeypatch):
    from fsgs.amiga.fsuae import FSUAE
    from fsgs.amiga.fsuaeamigadriver import FSUAEAmigaDriver
    from unittest.mock import Mock

    process = Mock()
    startup = Mock(return_value=(process, "/temporary/config.fs-uae"))
    monkeypatch.setattr(FSUAE, "start_with_config", startup)
    driver = SimpleNamespace(
        cwd=SimpleNamespace(path="/temporary"),
        launch_handler=SimpleNamespace(
            config={"monitor": "context"}, create_config=lambda: []
        ),
        emulator=SimpleNamespace(process=None),
        write_emulator_pid_file=Mock(),
        emulator_pid_file=lambda: "/temporary/emulator.pid",
    )
    FSUAEAmigaDriver.run(driver)
    assert startup.call_args.kwargs == {
        "cwd": "/temporary",
        "monitor": "context",
    }
    assert driver.emulator.process is process
