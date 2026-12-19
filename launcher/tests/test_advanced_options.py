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


@pytest.mark.parametrize(
    ("key", "value", "unsupported"),
    [
        (Option.WARP_MODE, "", False),
        (Option.WARP_MODE, "1", False),
        (Option.WARP_MODE, "yes", True),
        (Option.EFFECT, "crt", False),
        (Option.EFFECT, "sepia", True),
        (Option.CPU_IDLE, "0", False),
        (Option.CPU_IDLE, "10", False),
        (Option.CPU_IDLE, "11", True),
        (Option.CPU_IDLE, "-1", True),
        (Option.CPU_IDLE, "fast", True),
    ],
)
def test_unsupported_saved_values(key, value, unsupported):
    assert has_unsupported_value(key, value) is unsupported
