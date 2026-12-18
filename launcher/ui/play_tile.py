"""One-click Play card shown above the library in the Modern Dark dashboard.

It holds everything about the selected game: its box cover, its name and
details with links to its OpenRetro page, a row of screenshots and a single
large Play button. The dashboard's editor toggle, below the tile, is
remembered in launcher settings through this module.
"""

import html
from functools import partial

from fsgs.network import openretro_url_prefix
from fstd.desktop import open_url_in_browser
from fsui.qt import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPixmap,
    QPushButton,
    QSize,
    QTimer,
    QToolButton,
    QVBoxLayout,
    Qt,
    QWidget,
)
from launcher.game_paths import GamePaths
from launcher.i18n import gettext
from launcher.launcher_config import LauncherConfig
from launcher.launcher_settings import LauncherSettings
from launcher.ui.Constants import Constants
from launcher.ui.ImageLoader import ImageLoader
from launcher.ui.behaviors.configbehavior import ConfigBehavior

EDITOR_SETTING = "launcher_show_editor"

# The title screen and up to five in-game screenshots, at half the size the
# old bottom strip drew them, so the row fits in the tile.
SCREENSHOT_COUNT = 6
THUMBNAIL_SIZE = (Constants.SCREEN_SIZE[0] // 2, Constants.SCREEN_SIZE[1] // 2)
THUMBNAIL_SPACING = 8
COVER_THUMBNAIL_SIZE = (
    Constants.COVER_SIZE[0] * 2 // 3,
    Constants.COVER_SIZE[1] * 2 // 3,
)
# The widest a detail line asks to be. A longer name is shortened rather
# than pushing the screenshots out of the tile.
TEXT_WIDTH = 420
SPACING = 16
COVER = "cover"
# Config keys that decide which artwork a game shows. The same saved name can
# carry different covers, so a change to any of them reloads the artwork.
ARTWORK_KEYS = frozenset(
    [
        "amiga_model",
        "x_game_uuid",
        "front_sha1",
        "cover_image",
        "covers_dir",
        "titles_dir",
        "screenshots_dir",
        *(f"screen{number}_sha1" for number in range(1, SCREENSHOT_COUNT)),
        *(f"screen{number}_image" for number in range(1, SCREENSHOT_COUNT)),
        "title_sha1",
        "title_image",
    ]
)


class ElidedLabel(QLabel):
    """A plain-text label that shortens its text with "…" to fit its width.

    It asks for the width of its full text, up to TEXT_WIDTH, but can be
    squeezed to nothing, so a long name never widens the window. The full
    text is kept as the tooltip, escaped because Qt shows a tooltip that
    looks like markup as rich text and the text comes from a database.
    """

    def __init__(self, object_name):
        super().__init__()
        self.setObjectName(object_name)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self._full_text = ""

    def full_text(self):
        return self._full_text

    def set_full_text(self, text):
        self._full_text = text
        self.setToolTip(f"<span>{html.escape(text)}</span>" if text else "")
        self._elide()
        self.updateGeometry()

    def sizeHint(self):
        # Measured from the full text: the shown text may be shortened.
        margins = self.contentsMargins()
        width = (
            self.fontMetrics().horizontalAdvance(self._full_text)
            + margins.left()
            + margins.right()
        )
        return QSize(min(width, TEXT_WIDTH), super().sizeHint().height())

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def _elide(self):
        metrics = self.fontMetrics()
        width = self.contentsRect().width()
        # elidedText() can shorten text that exactly fills the width, which
        # is the width sizeHint() asks for, so check whether it fits first.
        if metrics.horizontalAdvance(self._full_text) <= width:
            self.setText(self._full_text)
        else:
            self.setText(
                metrics.elidedText(
                    self._full_text, Qt.TextElideMode.ElideRight, width
                )
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()


class PlayTile(QFrame):
    def __init__(self, owner, parent=None):
        super().__init__(parent)
        self.owner = owner
        self._name = ""
        self._running = False
        self._progress = ""
        self._year = ""
        self._publisher = ""
        self._developer = ""
        self._variant_uuid = ""
        self._load_pending = False
        self.setObjectName("playTile")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACING, 14, SPACING, 14)
        layout.setSpacing(SPACING)

        # Box cover, details, screenshots, a gap, then the Play button.
        self.cover = QLabel()
        self.cover.setObjectName("playCover")
        self.cover.setFixedSize(*COVER_THUMBNAIL_SIZE)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover.hide()
        layout.addWidget(self.cover)

        self.text = text = QVBoxLayout()
        text.setSpacing(2)
        self.eyebrow = QLabel(gettext("READY TO PLAY"))
        self.eyebrow.setObjectName("eyebrow")
        text.addWidget(self.eyebrow)
        self.title = ElidedLabel("playTitle")
        self.title.setMinimumWidth(160)
        text.addWidget(self.title)
        # Year and companies, then the variant with its OpenRetro links.
        self.details = ElidedLabel("playDetails")
        text.addWidget(self.details)
        variant_row = QHBoxLayout()
        variant_row.setSpacing(2)
        self.variant = ElidedLabel("playDetails")
        variant_row.addWidget(self.variant)
        self.game_page_button = self._link_button(
            gettext("Open the game's page on OpenRetro"), self.on_game_page
        )
        variant_row.addWidget(self.game_page_button)
        self.edit_game_button = self._link_button(
            gettext("Edit the game on OpenRetro"), self.on_edit_game
        )
        variant_row.addWidget(self.edit_game_button)
        variant_row.addStretch(1)
        text.addLayout(variant_row)
        self.subtitle = ElidedLabel("playSubtitle")
        text.addWidget(self.subtitle)
        layout.addLayout(text)

        self.screenshots = QWidget()
        self.screenshots.setObjectName("playScreenshots")
        screenshot_layout = QHBoxLayout(self.screenshots)
        screenshot_layout.setContentsMargins(0, 0, 0, 0)
        screenshot_layout.setSpacing(THUMBNAIL_SPACING)
        self.thumbnails = []
        for _ in range(SCREENSHOT_COUNT):
            thumbnail = QLabel()
            thumbnail.setObjectName("playScreenshot")
            thumbnail.setFixedSize(*THUMBNAIL_SIZE)
            thumbnail.hide()
            screenshot_layout.addWidget(thumbnail)
            self.thumbnails.append(thumbnail)
        # An explicit minimum width stops the shown thumbnails from setting
        # the tile's minimum width. Without it a row of six would stop the
        # window from getting narrower, so they would never be hidden.
        self.screenshots.setMinimumWidth(1)
        self.screenshots.hide()
        layout.addWidget(self.screenshots)
        # Spare width goes here, keeping the Play button on the right.
        layout.addStretch(1)

        # Started on the first image to load, so a tile with nothing to
        # show runs no loader thread.
        self.image_loader = None
        slots = [COVER, *range(SCREENSHOT_COUNT)]
        # The loader keeps only weak references, so hold each request here.
        # The request held for a slot is also the only one whose reply is
        # still wanted.
        self._requests = {slot: None for slot in slots}
        self._loaded = [False] * SCREENSHOT_COUNT

        self.play_button = QPushButton(gettext("Play"))
        self.play_button.setObjectName("playButton")
        self.play_button.setMinimumSize(132, 56)
        self.play_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_button.setToolTip(
            gettext("Start the selected game or configuration")
        )
        self.play_button.clicked.connect(self.on_play)
        layout.addWidget(self.play_button)
        self.restyle_icons()
        LauncherSettings.add_listener(self)
        LauncherConfig.add_listener(self)
        self.on_setting("config_name", LauncherSettings.get("config_name"))
        self._update_subtitle()
        ConfigBehavior(
            self,
            [
                "__running",
                "__progress",
                "year",
                "publisher",
                "developer",
                "variant_uuid",
            ],
        )

    def shutdown(self):
        LauncherSettings.remove_listener(self)
        LauncherConfig.remove_listener(self)
        self._load_pending = False
        if self.image_loader is not None:
            self.image_loader.stop()

    @staticmethod
    def editor_visible_setting():
        return LauncherSettings.get(EDITOR_SETTING) == "1"

    @staticmethod
    def remember_editor_visible(visible):
        LauncherSettings.set(EDITOR_SETTING, "1" if visible else "0")

    def _link_button(self, tooltip, handler):
        button = QToolButton()
        button.setObjectName("playLink")
        button.setAutoRaise(True)
        button.setIconSize(QSize(14, 14))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.clicked.connect(handler)
        button.hide()
        return button

    def on_play(self):
        from launcher.launcherapp import LauncherApp

        LauncherApp.start_game()

    def on_game_page(self):
        if self._variant_uuid:
            open_url_in_browser(
                f"{openretro_url_prefix()}/game/{self._variant_uuid}"
            )

    def on_edit_game(self):
        if self._variant_uuid:
            open_url_in_browser(
                f"{openretro_url_prefix()}/game/{self._variant_uuid}"
                f"/edit#{self._variant_uuid}"
            )

    def on___running_config(self, value):
        self.set_running(value == "1")

    def set_running(self, running):
        self._running = running
        if not running:
            self._progress = ""
        self.play_button.setEnabled(not running)
        self.play_button.setText(
            gettext("Running") if running else gettext("Play")
        )
        self._update_subtitle()

    def on___progress_config(self, value):
        self._progress = value if self._running else ""
        self._update_subtitle()

    def on_year_config(self, value):
        self._year = value
        self._update_details()

    def on_publisher_config(self, value):
        self._publisher = value
        self._update_details()

    def on_developer_config(self, value):
        self._developer = value
        self._update_details()

    def on_variant_uuid_config(self, value):
        # The OpenRetro links only make sense for a database variant.
        self._variant_uuid = value
        self.game_page_button.setVisible(bool(value))
        self.edit_game_button.setVisible(bool(value))

    def on_config(self, key, value):
        # A config load sets many keys in a row, and the config name may be
        # set before or after them, or not change at all. Reload once, after
        # the load has finished.
        if key in ARTWORK_KEYS:
            self._schedule_load()

    def _schedule_load(self):
        if not self._load_pending:
            self._load_pending = True
            QTimer.singleShot(0, self._load_if_pending)

    def _load_if_pending(self):
        if self._load_pending:
            self.load_game()

    def on_setting(self, key, value):
        if key == "config_name":
            self._name = value.strip()
            self.load_game()
        elif key in ("parent_uuid", "config_path"):
            self._update_subtitle()
            if key == "parent_uuid":
                self.load_game()
            else:
                # config_path is set before the file's values are applied,
                # and two files can share a name and a $CONFIG/cover.png, so
                # reload once the load has finished.
                self._schedule_load()

    def load_game(self):
        """Show the selected game's name, variant and artwork."""
        self._load_pending = False
        game_paths = GamePaths.current()
        if self._name and LauncherSettings.get("parent_uuid"):
            # A database game is named "Game (Variant, ...)".
            name = game_paths.get_name() or self._name
            # "Amiga, ADF, GameBase" reads as "ADF · GameBase".
            variant = game_paths.get_variant().removeprefix("Amiga, ")
            variant = variant.replace(", ", " · ")
        elif self._name:
            # A saved configuration's name is the user's own: show all of it.
            name = self._name
            variant = ""
        else:
            name = gettext("Amiga 500 (default setup)")
            variant = ""
        self.title.set_full_text(name)
        self.play_button.setAccessibleName(
            gettext("Play {name}").format(name=name)
        )
        self.variant.set_full_text(variant)
        self.variant.setVisible(bool(variant))
        self._request_image(
            COVER,
            game_paths.get_cover_path,
            size=COVER_THUMBNAIL_SIZE,
            is_cover=True,
        )
        for index in range(SCREENSHOT_COUNT):
            self._request_image(
                index,
                partial(game_paths.get_screenshot_path, index),
                size=THUMBNAIL_SIZE,
            )
        self._update_screenshots()

    def _request_image(self, slot, find_path, **kwargs):
        """Find and load one image on the loader thread.

        Looking for the file can touch a slow drive, so find_path is passed
        to the loader to call there, not called here on the Qt thread. It
        reads config values only, which the Qt thread replaces whole.
        """
        self._requests[slot] = None
        if slot == COVER:
            self.cover.clear()
            self.cover.hide()
        else:
            self._loaded[slot] = False
            self.thumbnails[slot].clear()
        if self.image_loader is None:
            self.image_loader = ImageLoader()
        self._requests[slot] = self.image_loader.load_image(
            find_path, on_load=self._on_image_loaded, slot=slot, **kwargs
        )

    def _on_image_loaded(self, request):
        slot = request.args["slot"]
        # Ignore a late reply for a game that is no longer selected.
        if request is not self._requests[slot]:
            return
        image = request.image
        if image is None or image.qimage.isNull():
            return
        pixmap = QPixmap.fromImage(image.qimage)
        if slot == COVER:
            self.cover.setPixmap(pixmap)
            self.cover.show()
        else:
            self.thumbnails[slot].setPixmap(pixmap)
            self._loaded[slot] = True
        self._update_screenshots()

    def _update_details(self):
        companies = [
            company.strip()
            for company in self._publisher.split("/")
            if company.strip()
        ]
        for developer in self._developer.split("/"):
            developer = developer.strip()
            if developer and developer not in companies:
                companies.append(developer)
        details = " / ".join(
            value for value in (self._year, " · ".join(companies)) if value
        )
        self.details.set_full_text(details)
        self.details.setVisible(bool(details))
        self._update_screenshots()

    def _update_screenshots(self):
        """Show as many loaded screenshots as fit in the tile."""
        cover_width = (
            0 if self.cover.isHidden() else COVER_THUMBNAIL_SIZE[0] + SPACING
        )
        # Whatever is left after the margins, the cover, the details at the
        # width they ask for, the button and the gaps between the details,
        # the screenshots, the stretch and the button. The screenshots take
        # only that, so the layout never squeezes them.
        available = (
            self.width()
            - SPACING * 2
            - self.text.sizeHint().width()
            - cover_width
            - self._play_button_width()
            - SPACING * 3
        )
        fit = max(
            0,
            (available + THUMBNAIL_SPACING)
            // (THUMBNAIL_SIZE[0] + THUMBNAIL_SPACING),
        )
        shown = 0
        for thumbnail, loaded in zip(self.thumbnails, self._loaded):
            visible = loaded and shown < fit
            thumbnail.setVisible(visible)
            shown += visible
        self.screenshots.setVisible(shown > 0)

    def _play_button_width(self):
        return max(
            self.play_button.minimumWidth(),
            self.play_button.sizeHint().width(),
        )

    def _update_subtitle(self):
        if self._running and self._progress:
            text = self._progress
        elif LauncherSettings.get("parent_uuid"):
            text = gettext("Game from the online database")
        elif LauncherSettings.get("config_path"):
            text = gettext("Your saved configuration")
        else:
            text = gettext("Pick a game from the library below")
        self.subtitle.set_full_text(text)
        self._update_screenshots()

    def play_icon(self):
        return self._icon("fa5s.play", accent=True)

    def _icon(self, name, accent=False):
        import fsui
        import qtawesome as qta
        from fsui.qt import QApplication, QPalette, modern_theme

        if fsui.theme_variant == "modern":
            skin = modern_theme.palette()
            color = skin.accent_text if accent else skin.muted
        else:
            color = (
                QApplication.palette()
                .color(QPalette.ColorRole.ButtonText)
                .name()
            )
        return qta.icon(name, color=color)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_screenshots()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_screenshots()

    def restyle_icons(self):
        self.play_button.setIcon(self.play_icon())
        self.game_page_button.setIcon(self._icon("fa5s.globe"))
        self.edit_game_button.setIcon(self._icon("fa5s.pencil-alt"))


__all__ = ["PlayTile", "EDITOR_SETTING"]
