import fsui
from launcher.launcher_settings import LauncherSettings
from launcher.res import gettext
from launcher.settings.settings_page import SettingsPage


class LanguageSettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent)
        title = gettext("Language")
        self.add_header(title)

        hori_layout = fsui.HorizontalLayout()
        self.content_layout.add(hori_layout, fill=True)
        hori_layout.add(fsui.Label(self.content_parent, gettext("Language:")))
        hori_layout.add_spacer(0, expand=True)
        self.language_choice = LanguageSettingChoice(self.content_parent)
        hori_layout.add(self.language_choice)

        self.content_layout.add_spacer(20)

        information = ""
        information += gettext(
            "When Automatic is specified, your preferred language is set "
            "based on information from the operating system (or English, "
            "if a supported language is not detected)."
        )
        self.content_layout.add(
            fsui.MultiLineLabel(self.content_parent, information, 640)
        )

        label = fsui.Label(
            self.content_parent,
            "You can help translate FS-UAE on crowdin.net:",
        )
        self.content_layout.add(label, margin_top=20)
        label = fsui.URLLabel(
            self.content_parent,
            "https://crowdin.com/project/fs-uae",
            "https://crowdin.com/project/fs-uae",
        )
        self.content_layout.add(label, margin_top=5)


class LanguageSettingChoice(fsui.Choice):
    def __init__(self, parent):
        fsui.Choice.__init__(self, parent)
        selected_language = LauncherSettings.get("language")
        k = 0
        selected_index = 0
        for label, language_key, icon_name in LANGUAGE_ITEMS:
            self.add_item(
                label,
                fsui.Image(f"workspace:res/16x16/flag-{icon_name}.png"),
            )
            if language_key == selected_language:
                selected_index = k
            k += 1
        if selected_index > 0:
            self.set_index(selected_index)

    def on_changed(self):
        index = self.get_index()
        LauncherSettings.set("language", LANGUAGE_ITEMS[index][1])


LANGUAGE_ITEMS = [
    # language name, language code, country flag code
    (gettext("Automatic"), "", "unknown"),
    ("Čeština", "cs", "cz"),
    ("Dansk", "da", "dk"),
    ("Deutsch", "de", "de"),
    ("English", "en", "gb"),
    ("Esperanto", "eo", "eo"),
    ("Español", "es", "es"),
    ("Français", "fr", "fr"),
    ("Eλληνικά", "el", "gr"),  # greek
    ("Italiano", "it", "it"),
    ("Magyar", "hu", "hu"),  # hungarian
    ("Nederlands", "nl", "nl"),
    ("Norsk (bokmål)", "nb", "no"),
    ("Polski", "pl", "pl"),
    ("Português", "pt", "pt"),
    ("Srpski", "sr", "rs"),  # srpski or српски
    ("Svensk", "sv", "se"),
    ("Suomi", "fi", "fi"),
    ("Türkçe", "tr", "tr"),
]
