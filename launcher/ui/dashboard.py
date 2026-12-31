import fsui
from fsui.qt import modern_theme
from fsui.qt.qt import theme_applied
from fsui.qt import (
    Qt,
    QSize,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSignalBlocker,
    QSplitter,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QPoint,
    QStackedWidget,
)
from launcher.i18n import gettext
from launcher.launcher_settings import LauncherSettings
from launcher.option import Option
from launcher.ui.navigation_icons import navigation_icon
from launcher.ui.play_tile import PlayTile

MODERN_STYLESHEET = """
            QWidget#dashboard { background: @window@; }
            QFrame#navigation { background: @nav@;
                border-right: 1px solid @nav_border@; }
            QLabel#brand { font-size: 23px; font-weight: 700; color: @brand@; }
            QLabel#brandCaption, QLabel#eyebrow { color: @caption@;
                font-size: 11px; }
            QLabel#sectionTitle { color: @text@; font-size: 15px;
                font-weight: 600; }
            QPushButton[nav="true"] { background: transparent;
                color: @nav_text@; border: 0; border-radius: @radius_small@;
                text-align: left; padding: 11px 14px; }
            QPushButton[nav="true"]:hover { background: @nav_hover@; color: @brand@; }
            QPushButton[nav="true"]:checked { background: @pressed@;
                color: @accent_soft@; border-left: 3px solid @accent@; }
            QFrame#library { background: @surface@; }
            QFrame#editor { background: @surface@; }
            QFrame#playTile { background: @raised@;
                border: 1px solid @border_strong@; border-radius: @radius@; }
            QLabel#playTitle { color: @brand@; font-size: 21px;
                font-weight: 700; }
            QLabel#playSubtitle { color: @muted@; font-size: 12px; }
            QLabel#playDetails { color: @muted@; font-size: 13px; }
            QToolButton#playLink { background: transparent; border: 0;
                border-radius: @radius_small@; padding: 2px; }
            QToolButton#playLink:hover { background: @hover@; }
            QPushButton#playButton { background: @accent@; color: @accent_text@;
                border: 1px solid @accent_hover@; border-radius: @radius@;
                font-size: 17px; font-weight: 700; padding: 10px 28px; }
            QPushButton#playButton:hover { background: @accent_hover@; }
            QPushButton#playButton:disabled { background: @launch_disabled@;
                color: @disabled_text@; border-color: @border_strong@; }
            QWidget#emptyState { background: transparent; }
            QLabel#emptyStateTitle { color: @brand@; font-size: 17px;
                font-weight: 600; }
            QLabel#emptyStateHint { color: @muted@; font-size: 12px; }
            QPushButton#emptyStateAction { background: @pressed@;
                border: 1px solid @accent@; color: @accent_soft@;
                padding: 8px 18px; }
            QToolButton { background: @raised@; color: @text@;
                border: 1px solid @border_strong@; border-radius: @radius_small@; padding: 8px; }
            QToolButton:hover { background: @hover@; }
            QToolButton:checked { background: @highlight@; border-color: @accent@; }
            QSplitter::handle { background: @window@; }
            QSplitter::handle:hover { background: @accent@; }
            QScrollArea { border: 0; background: @surface@; }
        """

PALETTE_STYLESHEET = """
                QWidget#dashboard, QFrame#navigation {
                    background: palette(window); color: palette(window-text); }
                QFrame#navigation { border-right: 2px solid palette(shadow); }
                QLabel#brand { font-size: 23px; font-weight: 700; }
                QLabel#brandCaption, QLabel#eyebrow { font-size: 11px; }
                QLabel#sectionTitle { font-size: 15px; font-weight: 600; }
                QPushButton[nav="true"] { text-align: left; padding: 7px 8px; }
                QPushButton[nav="true"]:checked {
                    background: palette(highlight); color: palette(highlighted-text); }
                QFrame#playTile { background: palette(base);
                    border: 2px solid palette(shadow); }
                QLabel#playTitle { font-size: 21px; font-weight: 700; }
                QLabel#playSubtitle { font-size: 12px; }
                QLabel#playDetails { font-size: 13px; }
                QToolButton#playLink { padding: 2px; }
                QPushButton#playButton { font-size: 17px; font-weight: 700;
                    padding: 10px 28px; }
                QWidget#emptyState { background: transparent; }
                QLabel#emptyStateTitle { font-size: 17px; font-weight: 600; }
                QLabel#emptyStateHint { font-size: 12px; }
                QToolButton { padding: 8px; }
                QSplitter::handle { background: palette(window); }
                QSplitter::handle:hover { background: palette(highlight); }
                QScrollArea { border: 0; background: palette(window); }
            """


class Dashboard(fsui.Panel):
    PAGES = (
        ("Overview", QStyle.StandardPixmap.SP_ComputerIcon),
        ("Floppy drives", QStyle.StandardPixmap.SP_DriveFDIcon),
        ("CD-ROM drives", QStyle.StandardPixmap.SP_DriveCDIcon),
        ("Hard drives", QStyle.StandardPixmap.SP_DriveHDIcon),
        ("ROM & memory", QStyle.StandardPixmap.SP_FileDialogDetailedView),
        ("Controllers", QStyle.StandardPixmap.SP_DesktopIcon),
        ("Expansions", QStyle.StandardPixmap.SP_FileDialogContentsView),
        ("Display settings", QStyle.StandardPixmap.SP_TitleBarMaxButton),
        ("Advanced", QStyle.StandardPixmap.SP_FileDialogListView),
    )

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.netplay_page = None
        self.widget().setObjectName("dashboard")
        self.set_min_size((1000, 720))
        self.restyle()
        root = QHBoxLayout(self.widget())
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.navigation = self._navigation()
        root.addWidget(self.navigation)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(24, 24, 24, 0)
        body_layout.setSpacing(16)
        root.addWidget(body, 1)

        self.content_stack = QStackedWidget()
        self.workspace = QWidget()
        workspace_layout = QVBoxLayout(self.workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(12)
        self.content_stack.addWidget(self.workspace)
        body_layout.addWidget(self.content_stack, 1)

        self.play_tile = PlayTile(owner)
        workspace_layout.addWidget(self.play_tile)

        toggles = QHBoxLayout()
        toggles.setSpacing(8)
        toggles.addStretch(1)
        self.library_toggle = self._tool(
            QStyle.StandardPixmap.SP_FileDialogContentsView,
            gettext("Show library"),
        )
        self.library_toggle.setCheckable(True)
        self.library_toggle.setChecked(True)
        toggles.addWidget(self.library_toggle)
        self.edit_toggle = self._tool(
            QStyle.StandardPixmap.SP_FileDialogDetailedView,
            gettext("Edit configuration"),
        )
        self.edit_toggle.setCheckable(True)
        toggles.addWidget(self.edit_toggle)
        workspace_layout.addLayout(toggles)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(16)
        self.library = self._section(gettext("Library"), "library")
        self.library.setMinimumWidth(300)
        self.library.layout().addWidget(self._scroll(owner.books[1]), 1)
        self.splitter.addWidget(self.library)

        self.editor = self._section(gettext("Configuration"), "editor")
        self.editor.setMinimumWidth(380)
        self.editor_scroll = self._scroll(owner.books[2])
        self.editor.layout().addWidget(self.editor_scroll, 1)
        self.splitter.addWidget(self.editor)
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setSizes([450, 850])
        workspace_layout.addWidget(self.splitter, 1)
        # Connected once the panels they show and hide exist.
        self.library_toggle.toggled.connect(self._toggle_library)
        self.edit_toggle.toggled.connect(self._toggle_editor)
        LauncherSettings.add_listener(self)
        self.on_setting(
            Option.LAUNCHER_SHOW_EDITOR,
            LauncherSettings.get(Option.LAUNCHER_SHOW_EDITOR),
        )

        status = owner.status_bar.widget()
        status.setFixedHeight(30)
        body_layout.addWidget(status)
        status.show()
        body_layout.setSpacing(12)
        theme_applied.connect(self.restyle)
        owner.closed.connect(self._remove_listener)
        self._show_page(0)

    def restyle(self):
        """Re-render theme colours; called again after a live theme change."""
        if fsui.theme_variant == "modern":
            self.widget().setStyleSheet(modern_theme.render(MODERN_STYLESHEET))
        else:
            self.widget().setStyleSheet(PALETTE_STYLESHEET)
        if hasattr(self, "nav_buttons"):
            for button, (_, icon) in zip(self.nav_buttons, self.PAGES):
                button.setIcon(self._icon(icon))
            self.netplay_button.setIcon(
                self._icon(QStyle.StandardPixmap.SP_DriveNetIcon)
            )
            for button, icon in self._extra_icons:
                button.setIcon(self._icon(icon))
            self.library_toggle.setIcon(
                self._icon(QStyle.StandardPixmap.SP_FileDialogContentsView)
            )
            self.edit_toggle.setIcon(
                self._icon(QStyle.StandardPixmap.SP_FileDialogDetailedView)
            )
            self.play_tile.restyle_icons()

    def _toggle_editor(self, checked):
        LauncherSettings.set(
            Option.LAUNCHER_SHOW_EDITOR, "1" if checked else "0"
        )

    def on_setting(self, key, value):
        if key != Option.LAUNCHER_SHOW_EDITOR:
            return
        checked = value == "1"
        # Settings can change from the dialog or from navigation in this window.
        with QSignalBlocker(self.edit_toggle):
            self.edit_toggle.setChecked(checked)
        self.editor.setVisible(checked)

    def on_theme_changed(self):
        """Re-measure the scrolled panels after a font change."""
        for panel in (self.owner.books[1], self.owner.books[2]):
            widget = panel.widget()
            widget.setMinimumSize(
                max(280, panel.get_min_width()),
                max(100, panel.get_min_height()),
            )

    def _icon(self, standard_icon):
        if isinstance(standard_icon, str):
            return navigation_icon(standard_icon)
        names = {
            QStyle.StandardPixmap.SP_ComputerIcon: "fa5s.home",
            QStyle.StandardPixmap.SP_DriveFDIcon: "fa5s.save",
            QStyle.StandardPixmap.SP_DriveCDIcon: "fa5s.compact-disc",
            QStyle.StandardPixmap.SP_DriveHDIcon: "fa5s.hdd",
            QStyle.StandardPixmap.SP_FileDialogDetailedView: "fa5s.sliders-h",
            QStyle.StandardPixmap.SP_DesktopIcon: "fa5s.gamepad",
            QStyle.StandardPixmap.SP_TitleBarMaxButton: "fa5s.desktop",
            QStyle.StandardPixmap.SP_FileDialogContentsView: "fa5s.th-large",
            QStyle.StandardPixmap.SP_FileDialogListView: "fa5s.code",
            QStyle.StandardPixmap.SP_DriveNetIcon: "fa5s.network-wired",
            QStyle.StandardPixmap.SP_TitleBarMenuButton: "fa5s.ellipsis-h",
            QStyle.StandardPixmap.SP_MediaPlay: "fa5s.play",
        }
        return navigation_icon(names[standard_icon])

    def _navigation(self):
        frame = QFrame()
        frame.setObjectName("navigation")
        frame.setFixedWidth(216)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 26, 16, 22)
        layout.setSpacing(6)
        brand = QLabel("FS-UAE")
        brand.setObjectName("brand")
        layout.addWidget(brand)
        caption = QLabel(gettext("AMIGA LAUNCHER"))
        caption.setObjectName("brandCaption")
        layout.addWidget(caption)
        layout.addSpacing(30)
        self.nav_group = QButtonGroup(frame)
        self.nav_buttons = []
        self._extra_icons = []
        icon_size = (
            QSize(24, 24)
            if fsui.theme_variant in ("windows311", "workbench")
            else QSize(20, 20)
        )
        for index, (title, icon) in enumerate(self.PAGES):
            button = QPushButton(
                self._icon(icon), gettext(title).replace("&", "&&")
            )
            button.setProperty("nav", True)
            button.setCheckable(True)
            button.setMinimumHeight(42)
            button.setIconSize(icon_size)
            button.setToolTip(gettext(title))
            self.nav_group.addButton(button, index)
            layout.addWidget(button)
            self.nav_buttons.append(button)
        self.nav_group.idClicked.connect(self._show_page)
        self.nav_buttons[0].setChecked(True)
        layout.addStretch(1)
        self.netplay_button = QPushButton(
            self._icon(QStyle.StandardPixmap.SP_DriveNetIcon),
            gettext("Net play"),
        )
        self.netplay_button.setProperty("nav", True)
        self.netplay_button.setCheckable(True)
        self.netplay_button.setMinimumHeight(42)
        self.netplay_button.setIconSize(icon_size)
        self.netplay_button.setToolTip(gettext("Net play"))
        self.nav_group.addButton(self.netplay_button, len(self.PAGES))
        layout.addWidget(self.netplay_button)
        for title, icon, callback in (
            ("Settings", "fa5s.cog", self.owner.on_settings_button),
            (
                "Tools & account",
                QStyle.StandardPixmap.SP_TitleBarMenuButton,
                self._tools,
            ),
        ):
            button = QPushButton(
                self._icon(icon), gettext(title).replace("&", "&&")
            )
            button.setProperty("nav", True)
            button.setMinimumHeight(42)
            button.setIconSize(icon_size)
            button.clicked.connect(callback)
            layout.addWidget(button)
            self._extra_icons.append((button, icon))
        return frame

    def _tool(self, icon, tooltip):
        button = QToolButton()
        button.setIcon(self._icon(icon))
        button.setIconSize(QSize(20, 20))
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setFixedSize(40, 40)
        return button

    def _section(self, title, name):
        frame = QFrame()
        frame.setObjectName(name)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 16, 14, 12)
        layout.setSpacing(12)
        label = QLabel(title)
        label.setObjectName("sectionTitle")
        layout.addWidget(label)
        return frame

    def _scroll(self, panel):
        area = QScrollArea()
        area.setWidgetResizable(True)
        widget = panel.widget()
        width, height = panel.get_min_width(), panel.get_min_height()
        widget.setMinimumSize(max(280, width), max(100, height))
        area.setWidget(widget)
        widget.show()
        return area

    def _show_page(self, index):
        if index == len(self.PAGES):
            self.show_netplay()
            return
        self.content_stack.setCurrentWidget(self.workspace)
        self.library_toggle.setEnabled(True)
        self.edit_toggle.setEnabled(True)
        if index > 0 and not self.edit_toggle.isChecked():
            # Choosing a configuration page implies wanting the editor.
            self.edit_toggle.setChecked(True)
        self.owner.books[2].set_page(index)
        self.nav_buttons[index].setChecked(True)
        width = self.owner.books[2].get_min_width()
        height = self.owner.books[2].get_min_height()
        self.owner.books[2].widget().setMinimumSize(width, height)

    def show_netplay(self):
        if self.netplay_page is None:
            from launcher.netplay.netplay_page import NetplayPage

            self.netplay_page = NetplayPage(self)
            self.content_stack.addWidget(self.netplay_page.widget())
        self.content_stack.setCurrentWidget(self.netplay_page.widget())
        self.netplay_button.setChecked(True)
        self.library_toggle.setEnabled(False)
        self.edit_toggle.setEnabled(False)
        self.netplay_page.on_show()

    def _tools(self):
        menu = self.owner.create_menu()
        menu.qmenu.exec(
            self.navigation.mapToGlobal(
                QPoint(16, self.navigation.height() - 60)
            )
        )

    def _toggle_library(self, checked):
        self.library.setVisible(checked)

    def _remove_listener(self):
        LauncherSettings.remove_listener(self)
        if self.netplay_page is not None:
            self.netplay_page.shutdown()
        self.play_tile.shutdown()
        theme_applied.disconnect(self.restyle)
