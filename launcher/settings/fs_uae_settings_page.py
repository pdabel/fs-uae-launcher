import fsui
from fsgs.option import Option
from launcher.res import gettext
from launcher.settings.screenshots_group import ScreenshotsGroup
from launcher.settings.settings_page import SettingsPage
from fsbc.system import linux


class FSUAESettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent, scrollable=True)
        self.add_header("FS-UAE")

        if linux:
            from launcher.settings.cpu_performance_group import (
                CPUPerformanceGroup,
            )

            self.add_option(Option.GAME_MODE)
            self.add_option(Option.GOVERNOR_WARNING)
            self.cpu_performance_group = CPUPerformanceGroup(
                self.content_parent
            )
            self.content_layout.add(
                self.cpu_performance_group, fill=True, margin_top=10
            )

        self.add_section(gettext("Screenshots"))
        self.screenshots_group = ScreenshotsGroup(self.content_parent)
        self.content_layout.add(self.screenshots_group, fill=True)
        self.options_on_page.add(Option.SCREENSHOTS_OUTPUT_DIR)
        self.options_on_page.add(Option.SCREENSHOTS_OUTPUT_MASK)

        label = fsui.MultiLineLabel(
            self.content_parent,
            gettext(
                "The following options may affect performance, "
                "so only enable them when needed for testing or "
                "debugging purposes."
            ),
            640,
        )
        self.content_layout.add(label, fill=True, margin_top=20)

        self.add_option(Option.LOG_AUTOSCALE)
        self.add_option(Option.LOG_INPUT)
