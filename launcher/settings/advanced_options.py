from launcher.i18n import gettext
from launcher.option import Option, options

# Global options shown on the Advanced page. These are options reviewed in
# docs/advanced-option-inventory.md that the normal launch path passes to
# FS-UAE unchanged and that have no control on another Settings page. Add
# more in batches from that inventory.
PICKER_OPTIONS = (
    Option.WARP_MODE,
    Option.CPU_IDLE,
    Option.MENU_AUTO_PAUSE,
    Option.NOTIFICATION_DURATION,
    Option.FADE_IN_DURATION,
    Option.FADE_OUT_DURATION,
    Option.WINDOW_RESIZABLE,
    Option.SAVE_STATE_COMPRESSION,
    Option.LOG_FLUSH,
    Option.LOG_BSDSOCKET,
)


# Options that already have a control on a Settings page and are not hidden
# by LauncherSettings.default_settings. The text editor leaves these out and
# refuses typed assignments, so the control and the text cannot compete. The
# dedicated controls from earlier steps live in advanced_settings_page.py.
# A Qt test checks this list against the real pages.
_PAGE_CONTROLS = {
    "fs_uae": ["governor_warning", "log_autoscale", "log_input"],
    "keyboard": [
        "full_keyboard",
        "keyboard_input_grab",
        "keyboard_key_backslash",
        "keyboard_key_equals",
        "keyboard_key_insert",
        "keyboard_key_less",
        "raw_input",
    ],
    "mouse": ["joystick_port_0_autoswitch"],
    "audio": ["volume"],
    "video": ["rtg_scanlines", "scanlines"],
    "advanced_video": ["fullscreen_mode"],
}

PAGE_CONTROL_PAGES = {
    key: page for page, keys in _PAGE_CONTROLS.items() for key in keys
}


def _page_title(page):
    titles = {
        "fs_uae": "FS-UAE",
        "keyboard": gettext("Keyboard"),
        "mouse": gettext("Mouse"),
        "audio": gettext("Audio"),
        "video": gettext("Video"),
        "advanced_video": gettext("Advanced Video"),
    }
    return titles[page]


def page_control_message(key):
    return gettext("Change {label} in Settings → {page}.").format(
        label=option_label(key), page=_page_title(PAGE_CONTROL_PAGES[key])
    )


def option_label(key):
    description = options.get(key, {}).get("description", "")
    return gettext(description) if description else key


def has_unsupported_value(key, value):
    """True when a saved value is not one the control can show exactly."""
    if value == "":
        return False
    option = options[key]
    option_type = option["type"].lower()
    if option_type == "boolean":
        return value not in ("0", "1")
    if option_type == "choice":
        return value not in [choice[0] for choice in option["values"]]
    if option_type == "integer":
        try:
            number = int(value)
        except ValueError:
            return True
        return not option["min"] <= number <= option["max"]
    return False
