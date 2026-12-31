import fsui
from fsbc.application import app
from fsui.qt import Qt
from launcher.i18n import gettext
from launcher.launcher_config import LauncherConfig
from launcher.launcher_settings import LauncherSettings
from launcher.option import N_, Option
from launcher.settings.advanced_options import (
    PAGE_CONTROL_PAGES,
    PICKER_OPTIONS,
    has_unsupported_value,
    option_label,
    page_control_message,
)
from launcher.settings.settings_page import SettingsPage
from launcher.ui.behaviors.settingsbehavior import SettingsBehavior

_DEDICATED_CONTROLS = {
    Option.GAME_MODE: N_("Change GameMode in Settings → FS-UAE on Linux."),
    Option.LAUNCHER_FONT_SIZE: N_(
        "Change Interface Font Size in Settings → FS-UAE Launcher."
    ),
    Option.LAUNCHER_SHOW_EDITOR: N_(
        "Use Show configuration editor in Settings → FS-UAE Launcher."
    ),
    Option.KEYBOARD_KEY_RALT: N_(
        "Change Right Alt in Settings → Keyboard → Key Mapping."
    ),
    Option.MODIFIER_KEY: N_(
        "Change Shortcut modifier in Settings → Keyboard."
    ),
    Option.QUICK_SETTINGS_OPTIONS: N_(
        "Use Optional display controls in Settings → Video."
    ),
    Option.SCREENSHOTS_OUTPUT_DIR: N_(
        "Change Screenshots in Settings → FS-UAE."
    ),
    Option.SCREENSHOTS_OUTPUT_MASK: N_(
        "Change Screenshots in Settings → FS-UAE."
    ),
    Option.SCANLINES_DARK: N_(
        "Change Scanline darkness in Settings → Video → Scaling & Filters."
    ),
    Option.SCANLINES_LIGHT: N_(
        "Change Other-line lightness in Settings → Video → Scaling & Filters."
    ),
}


def _canonical_key(key):
    return key.lower().replace("-", "_")


def _is_managed(canonical_key):
    return (
        canonical_key in _DEDICATED_CONTROLS
        or canonical_key in PICKER_OPTIONS
        or canonical_key in PAGE_CONTROL_PAGES
    )


def _is_protected(key):
    canonical_key = _canonical_key(key)
    return canonical_key.startswith("__") or _is_managed(canonical_key)


def _is_custom_option(key):
    """A saved key that only the old Advanced text box could edit."""
    return key not in LauncherSettings.default_settings and not _is_protected(
        key
    )


def _owner_message(canonical_key):
    owner = _DEDICATED_CONTROLS.get(canonical_key)
    if owner is not None:
        return gettext(owner)
    if canonical_key in PICKER_OPTIONS:
        return gettext("Use Add option to edit {label}.").format(
            label=option_label(canonical_key)
        )
    if canonical_key in PAGE_CONTROL_PAGES:
        return page_control_message(canonical_key)
    return gettext("Names beginning with two underscores are reserved.")


def _alias_note(key):
    """Explain a saved alternate spelling of a managed key, or return None."""
    canonical_key = _canonical_key(key)
    if key == canonical_key or not _is_managed(canonical_key):
        return None
    return gettext("Alternate spelling of {canonical_key}. {owner}").format(
        canonical_key=canonical_key, owner=_owner_message(canonical_key)
    )


class _SavedValueLabel(fsui.MultiLineLabel):
    """Clips a long value without spaces instead of widening the page."""

    def get_min_width(self):
        return self.min_width


class _CustomOptionRow(fsui.Panel):
    """A saved custom option shown read-only, with a Remove button."""

    def __init__(self, parent, key, value, on_remove):
        super().__init__(parent)
        self.key = key
        self.layout = fsui.HorizontalLayout()
        text = f"{key} = {value}"
        note = _alias_note(key)
        if note is None and LauncherConfig.is_config_only_option(key):
            note = gettext(
                "Applies to every game. It is usually better set per game."
            )
        if note:
            text += "\n" + note
        self.label = _SavedValueLabel(self, text, 560)
        # Saved values are shown as typed, never as markup.
        self.label._widget.setTextFormat(Qt.TextFormat.PlainText)
        self.layout.add(self.label, expand=True, fill=True)
        self.remove_button = fsui.Button(self, gettext("Remove"))
        self.remove_button.widget().setAccessibleName(
            gettext("Remove {key}").format(key=key)
        )
        self.remove_button.activated.connect(lambda: on_remove(key))
        self.layout.add(self.remove_button, margin_left=10)


class AdvancedSettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent)
        self.add_header(gettext("Advanced"))

        label = fsui.MultiLineLabel(
            self.content_parent,
            gettext(
                "These options set global defaults. Choose Default to let "
                "FS-UAE decide. A per-game value takes precedence."
            ),
            640,
        )
        self.content_layout.add(label, fill=True, margin_bottom=10)

        # Every reviewed option is always shown, aligned like the other pages.
        # Reset to Defaults clears them through options_on_page.
        self.notes = {}
        for key in PICKER_OPTIONS:
            self.add_option(key)
            note = fsui.MultiLineLabel(self.content_parent, "", 640)
            note._widget.setTextFormat(Qt.TextFormat.PlainText)
            self.content_layout.add(note, fill=True)
            self.notes[key] = note
        SettingsBehavior(self, PICKER_OPTIONS)

        # Options typed into the old text box. They still reach FS-UAE, so
        # show them and let the user remove any they no longer want.
        self.custom_rows = {}
        custom_keys = [
            key
            for key in sorted(app.settings.values)
            if app.settings[key] != ""
            and (_is_custom_option(key) or _alias_note(key) is not None)
        ]
        if custom_keys:
            self.custom_heading = fsui.HeadingLabel(
                self.content_parent, gettext("Custom options")
            )
            self.content_layout.add(
                self.custom_heading, margin_top=20, margin_bottom=10
            )
            self.content_layout.add(
                fsui.MultiLineLabel(
                    self.content_parent,
                    gettext(
                        "These were entered by hand and are still passed to "
                        "FS-UAE. Remove any you no longer need."
                    ),
                    640,
                ),
                fill=True,
                margin_bottom=10,
            )
            for key in custom_keys:
                row = _CustomOptionRow(
                    self.content_parent,
                    key,
                    app.settings[key],
                    self.remove_custom_option,
                )
                self.custom_rows[key] = row
                self.content_layout.add(row, fill=True, margin_bottom=6)

    def on_settings(self, key, value):
        note = self.notes.get(key)
        if note is None:
            return
        if has_unsupported_value(key, value):
            note.set_text(
                gettext(
                    "Saved value {value} is not one of the choices. "
                    "It is kept until you choose another value."
                ).format(value=value)
            )
        else:
            note.set_text("")
        self.relayout()

    def remove_custom_option(self, key):
        row = self.custom_rows.pop(key, None)
        if row is None:
            return
        settings = app.settings
        settings[key] = ""
        settings.values.pop(key, None)
        self.content_layout.remove(row)
        row.hide()
        row.widget().deleteLater()
        self.relayout()

    def relayout(self):
        self.scroll_area.on_resize()
        self.content_layout.update()
