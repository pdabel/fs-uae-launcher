import fsui
from launcher.i18n import gettext
from launcher.settings.lobby_servers_group import LobbyServersGroup
from launcher.settings.settings_page import SettingsPage


class NetplaySettingsPage(SettingsPage):
    def __init__(self, parent):
        super().__init__(parent)
        gettext("Net Play Settings")
        title = gettext("Net Play")
        self.add_header(title)

        self.add_option("netplay_name")
        self.add_option("netplay_tag")
        self.lobby_servers_group = LobbyServersGroup(self.content_parent)
        self.content_layout.add(
            self.lobby_servers_group,
            fill=True,
            margin_top=10,
            margin_bottom=10,
        )

        self.add_section(gettext("Linked Amigas"))
        self.add_option("netplay_linked_amigas")
        self.add_note(
            gettext(
                "For games that join two or three Amigas, each with its own "
                "screen. The launcher connects the emulated serial port "
                "through the lobby server by itself: there is no address or "
                "port to set."
            )
        )

        self.add_section(gettext("Hosting on this computer"))
        self.add_option("netplay_public_address")
        self.add_option("netplay_host_port")
        self.add_note(gettext("Forward this TCP port to this computer."))

    def add_note(self, text):
        self.content_layout.add(
            fsui.MultiLineLabel(self.content_parent, text, 500),
            fill=True,
            margin_bottom=10,
        )
