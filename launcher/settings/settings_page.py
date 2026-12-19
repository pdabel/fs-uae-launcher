import fsui
from launcher.launcher_settings import LauncherSettings
from launcher.settings.option_ui import OptionUI
from launcher.settings.settings_header import SettingsHeader


class SettingsPage(fsui.Panel):
    def __init__(self, parent, scrollable=False):
        super().__init__(parent)
        self.layout = fsui.VerticalLayout()
        self.scroll_area = None
        self._content_panel = None
        self.content_layout = self.layout
        if scrollable:
            self.scroll_area = fsui.VerticalScrollArea(self)
            self._content_panel = fsui.Panel(self.scroll_area)
            self.content_layout = fsui.VerticalLayout()
            self._content_panel.layout = self.content_layout
            self.layout.add(self.scroll_area, fill=True, expand=True)
        self.content_layout.set_padding(20)
        if self.scroll_area is not None:
            self.scroll_area.set_widget(self.content_parent)
        self.icon_header = None
        self.options_on_page = set()
        self.option_groups = []

    @property
    def content_parent(self):
        return self._content_panel if self._content_panel is not None else self

    def add_header(self, title):
        self.icon_header = SettingsHeader(self.content_parent, title)
        self.content_layout.add(self.icon_header, fill=True, margin_bottom=20)

    def add_option(self, name, description=""):
        group = OptionUI.create_group(
            self.content_parent, name, description=description, expand=True
        )
        self.option_groups.append(group)
        self._sync_label_widths()
        self.content_layout.add(
            group, fill=True, margin_top=10, margin_bottom=10
        )
        self.options_on_page.add(name)
        return group

    def _sync_label_widths(self, reset=False):
        label_layouts = [
            item.label_layout
            for item in self.option_groups
            if hasattr(item, "label_layout")
        ]
        if reset:
            for layout in label_layouts:
                layout.min_width = 0
        if label_layouts:
            width = max(layout.get_min_width() for layout in label_layouts)
            for layout in label_layouts:
                layout.min_width = width

    def on_theme_changed(self):
        self._sync_label_widths(reset=True)
        if self.scroll_area is not None:
            self.scroll_area.on_resize()

    def add_section(self, title):
        label = fsui.HeadingLabel(self.content_parent, title)
        self.content_layout.add(label, margin_top=20, margin_bottom=20)

    def reset_to_defaults(self):
        for option in self.options_on_page:
            LauncherSettings.set(option, "")
