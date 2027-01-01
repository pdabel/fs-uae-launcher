import fsui
from fsgs.option import Option
from fsui.qt import QComboBox
from launcher.i18n import gettext
from launcher.launcher_config import LauncherConfig
from launcher.serial_port import (
    DEFAULT_LISTEN_ADDRESS,
    SERIAL_CONNECT,
    SERIAL_DEVICE,
    SERIAL_LISTEN,
    default_serial_device,
    join_serial_port,
    split_serial_port,
)
from launcher.ui.behaviors import OptionsBehavior
from launcher.ui.behaviors.platformbehavior import (
    AMIGA_PLATFORMS,
    PlatformEnableBehavior,
)

LABEL_SPACING = 20


class SerialPortGroup(fsui.Panel):
    """Edits serial_port: how it is plugged in, and where."""

    def __init__(self, parent, widget_factory):
        super().__init__(parent)
        self.kinds = [SERIAL_DEVICE, SERIAL_LISTEN, SERIAL_CONNECT]
        # What to begin with, and then what was last there, for each kind.
        self.places = {
            SERIAL_DEVICE: default_serial_device(),
            SERIAL_LISTEN: DEFAULT_LISTEN_ADDRESS,
            SERIAL_CONNECT: "",
        }
        self.updating = False

        self.layout = fsui.VerticalLayout()
        row = fsui.HorizontalLayout()
        self.layout.add(row, fill=True)
        self.checkbox = fsui.CheckBox(self, gettext("Serial Port") + ":")
        widget_factory.align_label(self.checkbox)
        row.add(self.checkbox, margin_right=LABEL_SPACING)
        self.kind_choice = fsui.Choice(
            self,
            [
                gettext("Serial port of this computer"),
                gettext("TCP: wait for a connection"),
                gettext("TCP: connect to another computer"),
            ],
        )
        # Its texts are longer than other options'. In a narrow window they are
        # cut off, rather than making this row wider than the others.
        self.kind_choice.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.kind_choice.setMinimumContentsLength(8)
        row.add(self.kind_choice, expand=True)

        row = fsui.HorizontalLayout()
        self.layout.add(row, fill=True, margin_top=10)
        self.place_label = fsui.Label(self, "")
        widget_factory.align_label(self.place_label)
        row.add(self.place_label, margin_right=LABEL_SPACING)
        self.place_field = fsui.TextField(self)
        row.add(self.place_field, expand=True)

        self.checkbox.changed.connect(self.on_edited)
        self.kind_choice.changed.connect(self.on_kind_changed)
        self.place_field.changed.connect(self.on_edited)
        OptionsBehavior(self, LauncherConfig, [Option.SERIAL_PORT])
        PlatformEnableBehavior(self, AMIGA_PLATFORMS)

    def on_serial_port_option(self, value):
        """It was set: by a configuration that was loaded, or from here."""
        if self.updating:
            return
        kind, place = split_serial_port(value)
        if kind:
            self.places[kind] = place
        self.show_kind(kind)

    def show_kind(self, kind):
        """Without one it is off, and the kind shown stays."""
        self.updating = True
        try:
            self.checkbox.check(bool(kind))
            if kind:
                self.kind_choice.set_index(self.kinds.index(kind))
            shown = self.kinds[self.kind_choice.get_index()]
            self.place_field.set_text(self.places[shown])
            self.update_hints(shown, bool(kind))
        finally:
            self.updating = False

    def update_hints(self, kind, enabled):
        self.kind_choice.set_enabled(enabled)
        self.place_field.set_enabled(enabled)
        if kind == SERIAL_DEVICE:
            label = gettext("Device")
            example = "/dev/ttyUSB0"
            hint = gettext(
                "The serial port that the cable to the other computer or "
                "Amiga is plugged into."
            )
        elif kind == SERIAL_LISTEN:
            label = gettext("Address")
            example = DEFAULT_LISTEN_ADDRESS
            hint = gettext(
                "Where FS-UAE waits. With 0.0.0.0 any computer that can "
                "reach this one can connect, without a password; with "
                "127.0.0.1 only this computer can."
            )
        else:
            label = gettext("Address")
            example = "192.168.1.20:1234"
            hint = gettext(
                "The computer that waits for the connection, and its port."
            )
        self.place_label.set_text(label + ":")
        self.place_field.setPlaceholderText(example)
        self.place_field.set_tooltip(hint)
        self.kind_choice.set_tooltip(hint)

    def on_kind_changed(self):
        if self.updating:
            return
        self.show_kind(self.kinds[self.kind_choice.get_index()])
        self.save()

    def on_edited(self):
        if self.updating:
            return
        kind = self.kinds[self.kind_choice.get_index()]
        self.places[kind] = self.place_field.get_text()
        self.update_hints(kind, self.checkbox.is_checked())
        self.save()

    def save(self):
        value = ""
        if self.checkbox.is_checked():
            kind = self.kinds[self.kind_choice.get_index()]
            value = join_serial_port(kind, self.places[kind])
        # What is being typed must not be replaced, an empty field included.
        self.updating = True
        try:
            LauncherConfig.set(Option.SERIAL_PORT, value)
        finally:
            self.updating = False
