import pytest

from launcher.option import Option
from launcher.settings.advanced_options import (
    PICKER_OPTIONS,
    has_unsupported_value,
    option_label,
)
from launcher.settings.option_ui import OptionUI


def test_options_have_labels_and_no_other_owner():
    from launcher.settings.advanced_options import PAGE_CONTROL_PAGES

    assert len(PICKER_OPTIONS) == len(set(PICKER_OPTIONS))
    for key in PICKER_OPTIONS:
        assert option_label(key) != key
        assert key not in PAGE_CONTROL_PAGES


@pytest.mark.parametrize("key", PICKER_OPTIONS)
def test_editable_options_can_render_a_control(key):
    assert OptionUI.has_value_control(Option.get(key))


# What FS-UAE 3.1.66 does when the key is not set, read from its source (see
# docs/advanced-option-inventory.md). The page marks these with (*).
@pytest.mark.parametrize(
    ("key", "default"),
    [
        (Option.MENU_AUTO_PAUSE, "0"),
        (Option.NOTIFICATION_DURATION, "10000"),
        (Option.FADE_IN_DURATION, "500"),
        (Option.FADE_OUT_DURATION, "125"),
        (Option.WINDOW_RESIZABLE, "1"),
        (Option.SAVE_STATE_COMPRESSION, "1"),
        (Option.LOG_FLUSH, "0"),
        (Option.LOG_BSDSOCKET, "0"),
    ],
)
def test_shown_defaults_match_the_emulator(key, default):
    assert Option.get(key)["default"] == default


@pytest.mark.parametrize(
    ("key", "value", "unsupported"),
    [
        (Option.WARP_MODE, "", False),
        (Option.WARP_MODE, "1", False),
        (Option.WARP_MODE, "yes", True),
        (Option.CPU_IDLE, "0", False),
        (Option.CPU_IDLE, "10", False),
        (Option.CPU_IDLE, "11", True),
        (Option.CPU_IDLE, "-1", True),
        (Option.CPU_IDLE, "fast", True),
        (Option.FADE_IN_DURATION, "0", False),
        (Option.FADE_OUT_DURATION, "10001", True),
        (Option.NOTIFICATION_DURATION, "60000", False),
        (Option.MENU_AUTO_PAUSE, "yes", True),
    ],
)
def test_unsupported_saved_values(key, value, unsupported):
    assert has_unsupported_value(key, value) is unsupported
