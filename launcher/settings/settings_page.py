import fsui
from launcher.launcher_settings import LauncherSettings
from launcher.settings.option_ui import OptionUI
from launcher.settings.settings_header import SettingsHeader
from launcher.settings.settings_scroll_area import SettingsScrollArea


class SettingsPage(fsui.Panel):
    """A page in the Settings dialog. Every page scrolls when the window is
    too small for it: create widgets on content_parent and add them to
    content_layout, not to the page itself."""

    def __init__(self, parent):
        super().__init__(parent)
        self.layout = fsui.VerticalLayout()
        self.scroll_area = SettingsScrollArea(self)
        self.layout.add(self.scroll_area, fill=True, expand=True)
        self.content_parent = fsui.Panel(self.scroll_area)
        self.content_layout = fsui.VerticalLayout()
        self.content_layout.set_padding(20)
        self.content_parent.layout = self.content_layout
        self.scroll_area.set_widget(self.content_parent)
        self.icon_header = None
        self.options_on_page = set()
        self.option_groups = []
        self._labelled_rows = []

    def add_header(self, title):
        self.icon_header = SettingsHeader(self.content_parent, title)
        self.content_layout.add(self.icon_header, fill=True, margin_bottom=20)

    def add_option(self, name, description=""):
        group = OptionUI.create_group(
            self.content_parent, name, description=description, expand=True
        )
        self.option_groups.append(group)
        self.align_labels_with(group)
        self.content_layout.add(
            group, fill=True, margin_top=10, margin_bottom=10
        )
        self.options_on_page.add(name)
        return group

    def align_labels_with(self, group):
        """Start this row's control where the other rows' controls start."""
        self._labelled_rows.append(group)
        self._sync_label_widths()

    def _sync_label_widths(self, reset=False):
        label_layouts = [
            item.label_layout
            for item in self._labelled_rows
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
        self.scroll_area.on_resize()

    def add_section(self, title):
        label = fsui.HeadingLabel(self.content_parent, title)
        self.content_layout.add(label, margin_top=20, margin_bottom=20)

    def reset_to_defaults(self):
        for option in self.options_on_page:
            LauncherSettings.set(option, "")
