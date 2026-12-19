import fsui
from fsgs.option import Option
from fsui.qt import Qt
from launcher.i18n import gettext
from launcher.launcher_settings import LauncherSettings
from launcher.ui.behaviors.settingsbehavior import SettingsBehavior

# Bits of screenshots_output_mask. FS-UAE 3.1.66 uses 7 (all three) when the
# key is unset. Bit 1 saves the full frame, 2 the cropped frame and 4 the
# OpenGL capture (render.c, update_texture).
FULL_FRAME = 1
CROPPED_FRAME = 2
OPENGL = 4
ALL_TYPES = FULL_FRAME | CROPPED_FRAME | OPENGL


def parse_mask(value):
    """Return the saved mask as an int, or None when it is not a number."""
    if value == "":
        return ALL_TYPES
    try:
        return int(value)
    except ValueError:
        return None


class ScreenshotsGroup(fsui.Group):
    """Screenshot folder and the types of screenshot FS-UAE should save."""

    def __init__(self, parent):
        super().__init__(parent)
        self.layout = fsui.VerticalLayout()

        self.folder_label = fsui.MultiLineLabel(self, "", 560)
        self.folder_label._widget.setTextFormat(Qt.TextFormat.PlainText)
        self.folder_label._widget.setAccessibleName(
            gettext("Screenshot folder")
        )
        self.layout.add(self.folder_label, fill=True)

        folder_row = fsui.HorizontalLayout()
        self.layout.add(folder_row, margin_top=6)
        self.choose_button = fsui.Button(self, gettext("Choose folder…"))
        self.choose_button.activated.connect(self.on_choose_folder)
        folder_row.add(self.choose_button)
        self.automatic_button = fsui.Button(
            self, gettext("Use automatic location")
        )
        self.automatic_button.activated.connect(self.on_automatic_folder)
        folder_row.add(self.automatic_button, margin_left=10)

        self.layout.add(
            fsui.Label(self, gettext("Screenshot types to save:")),
            margin_top=14,
        )
        self.type_boxes = {}
        for bit, text in (
            (FULL_FRAME, gettext("Full frame")),
            (CROPPED_FRAME, gettext("Cropped frame")),
            (OPENGL, gettext("OpenGL screenshot")),
        ):
            box = fsui.CheckBox(self, text)
            box.on_changed = lambda bit=bit: self.on_type_changed(bit)
            self.type_boxes[bit] = box
            self.layout.add(box, margin_top=6)

        self.mask_note = fsui.MultiLineLabel(self, "", 560)
        self.mask_note._widget.setTextFormat(Qt.TextFormat.PlainText)
        self.layout.add(self.mask_note, fill=True, margin_top=6)
        self.default_types_button = fsui.Button(
            self, gettext("Use default screenshot types")
        )
        self.default_types_button.activated.connect(self.on_default_types)
        self.layout.add(self.default_types_button, margin_top=6)

        self.refresh_folder()
        self.refresh_types()
        SettingsBehavior(
            self,
            [Option.SCREENSHOTS_OUTPUT_DIR, Option.SCREENSHOTS_OUTPUT_MASK],
        )

    # The behaviour calls this; the key says which part to refresh.
    def on_settings(self, key, value):
        if key == Option.SCREENSHOTS_OUTPUT_DIR:
            self.refresh_folder()
        else:
            self.refresh_types()

    def refresh_folder(self):
        saved = LauncherSettings.get(Option.SCREENSHOTS_OUTPUT_DIR)
        # With no folder set, FS-UAE 3.1.66 saves to the desktop itself
        # (render.c, update_texture), so say that rather than a path.
        self.folder_label.set_text(
            saved or gettext("Automatic (FS-UAE saves to your desktop)")
        )
        self.automatic_button.set_enabled(bool(saved))

    def refresh_types(self):
        saved = LauncherSettings.get(Option.SCREENSHOTS_OUTPUT_MASK)
        mask = parse_mask(saved)
        shown = ALL_TYPES if mask is None else mask & ALL_TYPES
        for bit, box in self.type_boxes.items():
            with box.changed.inhibit:
                box.check(bool(shown & bit))
        # Keep a saved value this page cannot show; the first change the
        # user makes replaces it.
        if mask is None or mask & ~ALL_TYPES or mask == 0:
            self.mask_note.set_text(
                gettext(
                    "Saved value {value} is not one of the choices above. "
                    "Changing a checkbox replaces it."
                ).format(value=saved)
            )
        else:
            self.mask_note.set_text("")
        self.default_types_button.set_enabled(saved != "")

    def on_choose_folder(self):
        start = LauncherSettings.get(Option.SCREENSHOTS_OUTPUT_DIR)
        path = fsui.pick_directory(
            parent=self.get_window(),
            message=gettext("Screenshot folder"),
            directory=start,
        )
        if path:
            LauncherSettings.set(Option.SCREENSHOTS_OUTPUT_DIR, path)

    def on_automatic_folder(self):
        LauncherSettings.set(Option.SCREENSHOTS_OUTPUT_DIR, "")

    def on_type_changed(self, bit):
        mask = 0
        for type_bit, box in self.type_boxes.items():
            if box.is_checked():
                mask |= type_bit
        if mask == 0:
            # FS-UAE saves no file for 0 but still reports "Saved
            # screenshot", so never save it. Put the box back instead.
            with self.type_boxes[bit].changed.inhibit:
                self.type_boxes[bit].check(True)
            return
        LauncherSettings.set(
            Option.SCREENSHOTS_OUTPUT_MASK,
            "" if mask == ALL_TYPES else str(mask),
        )

    def on_default_types(self):
        LauncherSettings.set(Option.SCREENSHOTS_OUTPUT_MASK, "")
