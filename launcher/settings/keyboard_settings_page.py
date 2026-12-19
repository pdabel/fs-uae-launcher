from launcher.i18n import gettext
from launcher.option import Option
from launcher.settings.settings_page import SettingsPage


class KeyboardSettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent)
        gettext("Keyboard Settings")
        title = gettext("Keyboard")
        self.add_header(title)

        self.add_option(Option.KEYBOARD_INPUT_GRAB)
        self.add_option(Option.FULL_KEYBOARD)
        self.add_option(Option.SWAP_CTRL_KEYS)
        self.add_option(Option.RAW_INPUT)
        self.add_option(Option.MODIFIER_KEY)

        self.add_section(gettext("Key Mapping"))

        self.add_option(Option.KEYBOARD_KEY_RALT)
        self.add_option("keyboard_key_backslash")
        self.add_option("keyboard_key_equals")
        self.add_option("keyboard_key_insert")
        self.add_option("keyboard_key_less")
