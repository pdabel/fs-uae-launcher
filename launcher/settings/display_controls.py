import re

from fsui.qt import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    Qt,
    QVBoxLayout,
)
from launcher.i18n import gettext
from launcher.launcher_settings import LauncherSettings
from launcher.option import Option, options
from launcher.settings.option_ui import OptionUI

# Offer display settings from the existing metadata. The picker also shows
# eligible legacy selections so they can be removed without editing the file.
_PICKER_OPTIONS = {
    Option.FULLSCREEN_MODE,
    Option.RTG_SCANLINES,
    Option.SCANLINES,
    Option.SMOOTHING,
    Option.WINDOW_BORDER,
}

_EXCLUDED_OPTIONS = {
    Option.BEZEL,
    Option.G_SYNC,
    Option.KEYBOARD_KEY_RALT,
    Option.MODIFIER_KEY,
    Option.MONITOR,
    Option.QUICK_SETTINGS_OPTIONS,
    Option.SCALE,
    Option.STRETCH,
    Option.VIDEO_SYNC,
    Option.ZOOM,
}


def _is_optional_control(key: str) -> bool:
    return (
        key in options
        and key not in _EXCLUDED_OPTIONS
        and key not in LauncherSettings.default_settings
        and OptionUI.has_value_control(Option.get(key))
    )


def _option_key(token: str) -> str:
    return token.partition("[")[0].strip().lower()


def _split_tokens(value: str) -> list[str]:
    # Skip commas inside a bracket suffix so editing a different selection
    # keeps both known and unknown decorated entries byte for byte.
    if not value:
        return []
    tokens = []
    start = 0
    for match in re.finditer(r"\[[^\[\]]*\]|,", value):
        if match.group() == ",":
            tokens.append(value[start : match.start()])
            start = match.end()
    tokens.append(value[start:])
    return tokens


def selected_display_controls(value: str) -> list[str]:
    keys = map(_option_key, _split_tokens(value))
    return list(dict.fromkeys(filter(_is_optional_control, keys)))


class OptionalDisplayControlsDialog(QDialog):
    def __init__(self, parent, value: str):
        super().__init__(parent)
        self.value = value
        self.saved_keys = set(selected_display_controls(value))
        title = gettext("Optional display controls")
        self.setWindowTitle(title)
        layout = QVBoxLayout(self)
        label = QLabel(
            gettext("Choose which extra controls appear in Display settings.")
        )
        label.setWordWrap(True)
        layout.addWidget(label)

        self.controls = QListWidget(self)
        self.controls.setAccessibleName(title)
        labels = [
            (gettext(Option.get(key)["description"]) or key, key)
            for key in _PICKER_OPTIONS | self.saved_keys
            if _is_optional_control(key)
        ]
        for label_text, key in sorted(
            labels, key=lambda entry: (entry[0].casefold(), entry[1])
        ):
            item = QListWidgetItem(label_text, self.controls)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setCheckState(
                Qt.CheckState.Checked
                if key in self.saved_keys
                else Qt.CheckState.Unchecked
            )
        self.controls.setCurrentRow(0)
        self.controls.setFocus()
        layout.addWidget(self.controls)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            gettext("Save")
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(460, 320)

    def selected_value(self) -> str:
        keys = []
        for index in range(self.controls.count()):
            item = self.controls.item(index)
            if item.checkState() == Qt.CheckState.Checked:
                keys.append(item.data(Qt.ItemDataRole.UserRole))
        removed = self.saved_keys.difference(keys)
        tokens = [
            token
            for token in _split_tokens(self.value)
            if _option_key(token) not in removed
        ]
        tokens.extend(key for key in keys if key not in self.saved_keys)
        return ",".join(tokens)

    @classmethod
    def choose(cls, parent, value: str) -> str | None:
        dialog = cls(parent, value)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                return dialog.selected_value()
            return None
        finally:
            dialog.deleteLater()
