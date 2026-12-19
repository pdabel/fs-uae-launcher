import fsui
from fsbc.application import app
from fsui.qt import QMessageBox, QParent, QSignalBlocker, Qt
from launcher.i18n import gettext
from launcher.launcher_config import LauncherConfig
from launcher.launcher_settings import LauncherSettings
from launcher.option import N_, Option
from launcher.settings.settings_page import SettingsPage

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


def _is_protected(key):
    canonical_key = _canonical_key(key)
    return canonical_key.startswith("__") or (
        canonical_key in _DEDICATED_CONTROLS
    )


def _belongs_in_text_editor(key):
    # Keep the historical display filter. Some hidden defaults only have
    # manual entry, so assignment validation uses _is_protected directly.
    return key not in LauncherSettings.default_settings and not _is_protected(
        key
    )


def _owner_message(canonical_key):
    owner = _DEDICATED_CONTROLS.get(canonical_key)
    if owner is not None:
        return gettext(owner)
    return gettext("Names beginning with two underscores are reserved.")


def _saved_alias_comments(keys):
    comments = {}
    for key in sorted(keys):
        canonical_key = _canonical_key(key)
        if key != canonical_key and canonical_key in _DEDICATED_CONTROLS:
            alias = gettext(
                "Saved spelling {spelling} = {canonical_key}."
            ).format(spelling=key, canonical_key=canonical_key)
            comments[key] = f"# {alias} {_owner_message(canonical_key)}"
    return comments


class AdvancedSettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent)
        title = gettext("Advanced")
        self.add_header(title)

        label = fsui.MultiLineLabel(
            self,
            gettext(
                "Enter custom options as key = value, one per line. "
                "Changes apply as you edit."
            ),
            640,
        )
        self.layout.add(label, fill=True, margin_bottom=10)

        label = fsui.MultiLineLabel(
            self,
            gettext(
                "These options set global defaults. A per-game value takes "
                "precedence. Set hardware and memory options per game when "
                "they only apply to a particular configuration."
            ),
            640,
        )
        self.layout.add(label, fill=True, margin_bottom=10)

        self.saved_alias_comments = _saved_alias_comments(app.settings.values)
        self.text_area = fsui.TextArea(self, font_family="monospace")
        self.text_area.set_text(self.get_initial_text())
        self.layout.add(self.text_area, fill=True, expand=True)
        self.ownership_feedback = fsui.MultiLineLabel(self, "", 640)
        self.ownership_feedback._widget.setTextFormat(Qt.TextFormat.PlainText)
        self.layout.add(self.ownership_feedback, fill=True)
        self.text_area.changed.connect(self.update_settings)

        if self.saved_alias_comments:
            self.remove_aliases_button = fsui.Button(
                self, gettext("Remove saved alternate spellings…")
            )
            self.remove_aliases_button.activated.connect(self.remove_aliases)
            self.layout.add(self.remove_aliases_button, margin_top=6)

    def update_settings(self):
        custom_values = {}
        protected_keys = set()
        for line in self.text_area.get_text().split("\n"):
            line = line.lstrip()
            if line.startswith(("#", ";")):
                continue
            key, separator, value = line.partition("=")
            key = key.strip()
            if not separator or not key:
                continue
            if _is_protected(key):
                protected_keys.add(_canonical_key(key))
            else:
                custom_values[key] = value.strip()

        settings = app.settings
        for key in list(settings.values):
            if _belongs_in_text_editor(key) and not custom_values.get(key):
                settings[key] = ""
                del settings.values[key]
        for key, value in custom_values.items():
            if settings[key] != value:
                settings[key] = value

        messages = dict.fromkeys(
            _owner_message(key) for key in sorted(protected_keys)
        )
        feedback = ""
        if messages:
            feedback = gettext("Managed assignments were skipped.") + " "
            feedback += " ".join(messages)
        self.ownership_feedback.set_text(feedback)
        self.layout.update()

    def remove_aliases(self):
        answer = QMessageBox.question(
            QParent(self),
            gettext("Remove saved alternate spellings"),
            gettext(
                "Remove these saved entries from the profile?\n\n{keys}"
            ).format(keys="\n".join(self.saved_alias_comments)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        settings = app.settings
        for key in self.saved_alias_comments:
            settings[key] = ""
            settings.values.pop(key, None)
        # Remove only the generated alias notes, keeping the rest of the edit
        # buffer intact and avoiding a second pass through assignment parsing.
        comments = set(self.saved_alias_comments.values())
        lines = self.text_area.get_text().split("\n")
        with QSignalBlocker(self.text_area):
            self.text_area.set_text(
                "\n".join(line for line in lines if line not in comments)
            )
        self.saved_alias_comments.clear()
        self.layout.remove(self.remove_aliases_button)
        self.remove_aliases_button.hide()
        self.layout.update()

    def get_initial_text(self):
        text = ""
        keys = app.settings.values.keys()
        for key in sorted(keys):
            if key in self.saved_alias_comments:
                text += self.saved_alias_comments[key] + "\n"
                continue
            if not _belongs_in_text_editor(key):
                continue
            if LauncherConfig.is_config_only_option(key):
                text += (
                    f"\n# {key} will here function as a global config "
                    "default and may cause\n# unexpected problems. It is "
                    "recommended to only use this as a per-config "
                    "option.\n"
                )
            value = app.settings[key]
            if LauncherConfig.get(key):
                text += (
                    f"\n# {key} is overridden by current " "configuration\n"
                )
            text += f"{key} = {value}\n"
            if LauncherConfig.get(key):
                text += "\n"
            if key in LauncherConfig.config_keys:
                text += "\n"
        return text
