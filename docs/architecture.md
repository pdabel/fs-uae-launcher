# FS-UAE Launcher Architecture

A map of the launcher's Python packages, how they depend on each other, how
the application starts, and where its data lives. Diagrams are Mermaid and
render on GitHub and in VS Code's Markdown preview.

| | |
|---|---|
| **Scope** | The Python launcher (`fs-uae-launcher`). The Go netplay server has its own notes in [fsnp-server/README.md](../fsnp-server/README.md) and [netplay-go-server-design.md](netplay-go-server-design.md). |
| **Out of scope** | `venv-*/` |

## Responsibility groups

The diagram shows selected dependencies rather than an exhaustive import
graph, but the base packages are strict layers, each with a guard test.
`fsbc` imports nothing above it (`fsbc/tests/test_layering.py`): the launcher
passes in its version, logs directory and translation function through
`initialize_application()`. `fsui` and `fsgs` sit side by side on `fsbc` and
import neither each other nor `launcher` and `workspace`
(`fsui/test/test_layering.py`, `fsgs/tests/test_layering.py`). They translate
through the `fsbc` hook (`fsui.res.gettext`, `fsgs.res.gettext`), not
`launcher.i18n`, and the game drivers in `fsgs` read screen geometry from the
running Qt application directly.

```mermaid
flowchart TB
    subgraph app["Applications"]
        launcher["launcher/<br/>Main window, dashboard, settings,<br/>config panels, scanning, netplay client"]
        workspace["workspace/<br/>Tool windows: ADF/HDF creator,<br/>joystick config, login, locker upload"]
    end

    subgraph domain["Game-system services"]
        fsgs["fsgs/<br/>Platforms, drivers, databases,<br/>archives, downloads, OpenRetro client"]
    end

    subgraph ui["UI toolkit"]
        fsui["fsui/<br/>Widget abstraction over Qt 6 (QtPy/PySide6),<br/>themes, dialogs, layouts"]
    end

    subgraph base["Framework and bootstrap"]
        fsbc["fsbc/<br/>Application, Settings, Signal,<br/>paths, tasks, logging"]
        fspy["fspy/<br/>zipfile patches"]
        fstd["fstd/<br/>desktop helpers"]
        fsboot["fsboot/<br/>sys.path, base dir,<br/>portable mode"]
    end

    subgraph ext["External"]
        qt["Qt 6 / PySide6 / QtAwesome"]
        fsuae["FS-UAE emulator process"]
        fsnp["fsnp-server (Go)"]
        lobbies["Lobby servers<br/>(fsnp-server --lobby)"]
        openretro["OpenRetro / oagd.net"]
    end

    launcher --> fsui
    launcher --> fsgs
    launcher --> fsbc
    launcher --> fsboot
    launcher --> lobbies
    launcher --> fsnp
    launcher --> workspace
    workspace --> fsui
    workspace --> fsgs
    fsgs --> fsbc
    fsgs --> fspy
    fsgs --> fsuae
    fsgs --> openretro
    fsgs -- "screen geometry" --> qt
    fsui --> fsbc
    fsui --> qt
    fsbc --> fsboot
```

### Package responsibilities

| Package | Responsibility | Key modules |
|---|---|---|
| `fsboot/` | First thing imported. `init()` records startup arguments and sets up `sys.path`. `base_dir()` resolves the data root lazily: existing `~/FS-UAE`, otherwise `documents_dir()/FS-UAE`, with portable markers and configured overrides taking precedence. | [fsboot/__init__.py](../fsboot/__init__.py) |
| `fsbc/` | Framework base: `Application`, `Settings` (persisted key/value), `Signal`, `Task`, path and desktop helpers, logging setup (`logging.py`: one root logger, a DEBUG log file and an INFO console with UTC timestamps, secret redaction, `print()` capture). | [application.py](../fsbc/application.py), [settings.py](../fsbc/settings.py), [signal.py](../fsbc/signal.py), [init.py](../fsbc/init.py), [logging.py](../fsbc/logging.py) |
| `fspy/`, `fstd/` | Small stdlib patches and desktop-environment helpers. | [fspy/zipfile.py](../fspy/zipfile.py) |
| `fsui/` | Toolkit-neutral widget API (`Panel`, `Button`, `Choice`, layouts, dialogs) implemented on Qt in `fsui/qt/`. Owns the theme engine, and routes Qt's own messages into `logging` under their Qt category. | [fsui/qt/qt.py](../fsui/qt/qt.py), [modern_theme.py](../fsui/qt/modern_theme.py), [retro_theme.py](../fsui/qt/retro_theme.py) |
| `fsgs/` | Game and emulator services: the `fsgs` context singleton, platforms and drivers, SQLite databases, archive reading, file scanning, OpenRetro sync, plugin discovery. Plugin lookup uses `x86-64`, `x86`, or `ARM64` architecture folders. Some driver code also depends on Qt display information. | [context.py](../fsgs/context.py), [Database.py](../fsgs/Database.py), [amiga/launchhandler.py](../fsgs/amiga/launchhandler.py), [drivers/gamedriver.py](../fsgs/drivers/gamedriver.py) |
| `launcher/` | The application: `LauncherApp`, `LauncherWindow`, the dashboard shell, configuration panels, the Settings dialog, startup scans, netplay client, option metadata. | [launcherapp.py](../launcher/launcherapp.py), [ui/launcherwindow.py](../launcher/ui/launcherwindow.py), [ui/dashboard.py](../launcher/ui/dashboard.py), [option.py](../launcher/option.py) |
| `workspace/` | Secondary tool windows opened from the launcher (ADF and HDF creators, joystick configuration, OpenRetro login/logout, locker upload, refresh), built from `fsui` widgets and styled by `WorkspaceTheme` (`workspace/ui/theme.py`). | [workspace/apps](../workspace/apps) |
| `fsnp-server/` | Go netplay server, run as a child process when hosting a game. | [fsnp-server/README.md](../fsnp-server/README.md) |
| `fsbuild/` | Build and packaging scripts (PyInstaller, DMG, deb). Not imported at runtime. | |

## Startup sequence

```mermaid
sequenceDiagram
    autonumber
    participant S as fs-uae-launcher (script)
    participant B as fsboot
    participant C as launcher.apps (dispatcher)
    participant M as launcher.apps.fs_uae_launcher
    participant A as LauncherApp
    participant Q as fsui / Qt
    participant W as LauncherWindow
    participant D as Dashboard

    S->>B: fsboot.init()
    Note over B: Record startup arguments,<br/>set up sys.path
    S->>C: main()
    C->>C: Select app_main; initialize_application()
    Note over B: base_dir() resolves lazily<br/>when application services request it
    C->>M: app_main()
    M->>A: LauncherApp()
    A->>Q: fsui.Application → init_qt()
    Q->>Q: initialize_qt_style()
    Note over Q: Fusion style + theme palette/QSS<br/>from Option.LAUNCHER_THEME
    M->>A: start()
    A->>A: pre_start(): load_settings, StartupScan<br/>(configs, kickstarts), load_plugins
    A->>A: run_config_or_game(argv)
    A->>W: LauncherWindow.open()
    W->>D: Dashboard(self)
    Note over D: navigation rail + content stack<br/>(workspace / embedded NetplayPage)
    M->>Q: app.run()  (Qt event loop)
    Q-->>M: quit
    M->>M: save settings, restart_if_requested()
```

## Main window composition

Empty-library overlay controls are parented to the overlay before their
visibility is set. This prevents hint labels and action buttons from briefly
appearing as standalone windows and generating stray Wayland startup activation
requests.
The library search field receives initial focus before the main window is
maximized, avoiding Qt 6.12's Wayland text-input warnings for an initially
focused non-editable control.

```mermaid
flowchart LR
    LW["LauncherWindow<br/>(launcher/ui/launcherwindow.py)"]
    LW --> DB["Dashboard<br/>(launcher/ui/dashboard.py)"]
    DB --> NAV["Navigation rail<br/>navigation_icons.py"]
    DB --> STACK["QStackedWidget"]
    STACK --> WS["Workspace"]
    STACK --> NP["NetplayPage<br/>(launcher/netplay/netplay_page.py)"]
    WS --> LIB["ConfigurationsPanel<br/>(library / search)"]
    WS --> ED["Editor book<br/>MainPanel, Floppies, CD-ROM,<br/>Hard drives, ROM & RAM,<br/>Input, Expansions,<br/>Display settings, Additional"]
    WS --> PLAY["PlayTile<br/>cover, game details, screenshots,<br/>single Play action"]
    WS --> VIEW["Library and editor toggles<br/>between the tile and the panels"]
    NP --> PANEL["LobbyBrowserPanel<br/>servers, games, the game you're in,<br/>activity"]
    LW --> SET["SettingsDialog<br/>(launcher/settings/*)"]
```

The **Edit configuration** toggle below the Play tile and **Show configuration
editor** on the FS-UAE Launcher settings page share the `launcher_show_editor`
preference. Selecting a configuration page in the navigation rail also reveals
the editor. Both controls reflect settings changes immediately, and a page
reset hides the editor. The preference is stored in `Settings.ini` and the
emulator config writer filters it out. **Display settings** lives in that same
editor book and combines scaling, aspect ratio, bezel, zoom, configurable extra options,
fullscreen mode, screen information, game monitor selection, and V-Sync.
Per-game display overrides use stable game/config identities; the Settings
dialog retains global defaults. Fullscreen remains a global default control.
**Display settings** appears immediately above **Advanced** in the navigation rail.

The Video page's **Optional display controls** picker writes
`quick_settings_options` only when the user saves a changed selection. The
[picker and Display panel](../launcher/settings/display_controls.py) share
the option eligibility check. The picker offers display options and any
eligible entries already in the profile. It preserves the stored order,
bracket suffixes, and unrecognized entries when changing other selections.
The Display panel reads the list on construction and listens for changes to
it. It reuses retained rows, disposes of removed widgets, and recalculates
the scrollable content height. Saving or resetting the list updates the
panel immediately. Per-game overrides stay in the game override store.
The emulator config writer filters the list key out.

The Video page scrolls to keep its controls reachable in compact dialogs.
It edits `scanlines_dark` and `scanlines_light` as bounded whole percentages
using the shared integer control. A checked **Default** box clears the
setting. An explicit `0` reaches the emulator, and existing fractional
values stay in the profile until the corresponding field is edited or reset.
The normal launch configuration overlay applies a game's value after the
global value. [FS-UAE 3.1.66 video options](https://github.com/FrodeSolheim/fs-uae/blob/v3.1.66/libfsemu/src/emu/video_options.c#L282-L292).

The FS-UAE page scrolls and holds a Screenshots group
([screenshots_group.py](../launcher/settings/screenshots_group.py)) for
`screenshots_output_dir` and `screenshots_output_mask`. Both reach the
emulator config through the normal launch overlay, which reads Settings on
every launch. FS-UAE 3.1.66 reads them in `update_texture()` in
[render.c](https://github.com/FrodeSolheim/fs-uae/blob/v3.1.66/libfsemu/src/emu/render.c):
an unset or missing folder means the desktop, and an unset mask means 7.
The page therefore shows an empty folder as "Automatic (FS-UAE saves to
your desktop)". The launcher's `FSGSDirectories.screenshots_output_dir()`
is used only by the generic `GameDriver` path, not by Amiga launches.
`LaunchHandler.prepare_screenshots_dir()` recreates a chosen absolute
folder that has gone missing, on the launch task, and logs a warning if it
cannot. The mask is a sum of bits 1 (full frame), 2 (cropped frame) and
4 (OpenGL). All three is stored as an empty value. The page never saves 0:
FS-UAE then writes no file but still reports "Saved screenshot". A saved
value it cannot show (for example 8) stays until a checkbox is changed.

Every Settings page scrolls. `SettingsPage` puts its content in a
[SettingsScrollArea](../launcher/settings/settings_scroll_area.py), so create
widgets on `content_parent` and add them to `content_layout`. The content is
never narrower than its widest row, which keeps the controls and help buttons
in columns, and a window too narrow for it scrolls sideways. The wheel scrolls
the page and changes a control only when that control has the focus. Rows built
without `add_option` join the label column through `align_labels_with`.

The Advanced page shows every option in `PICKER_OPTIONS`
([advanced_options.py](../launcher/settings/advanced_options.py)) through `SettingsPage.add_option`, so the
controls align and reset like any other page. Saved keys that only the old
text box could edit are listed read-only under Custom options, each with a
Remove button; there is no free-text entry any more. Keys hidden by
`default_settings`, the dedicated controls in `_DEDICATED_CONTROLS`, the
picker options and the keys in `_PAGE_CONTROLS` (other pages' controls) are
not listed. A saved alternate spelling of one of those keys is listed with a
pointer to its owner. A Qt test checks `_PAGE_CONTROLS` against the real
pages. A setting that gains its own Settings control should leave
`PICKER_OPTIONS` and join `_PAGE_CONTROLS`. Add more options from the
inventory in batches.

[advanced-option-inventory.md](advanced-option-inventory.md) records where
each documented FS-UAE option is edited, and which ones the Advanced picker
may offer.

The Play tile is the workspace's launch action. It loads artwork via
[ImageLoader](../launcher/ui/ImageLoader.py) and
[GamePaths](../launcher/game_paths.py), with lookup and decoding on the
loader thread and widget updates on the Qt thread.
During launch, its subtitle displays preparation/download progress and emulator
status from `__progress`. When the launch ends, the game's source hint returns.

### Advanced settings ownership

The [Advanced settings page](../launcher/settings/advanced_settings_page.py)
lists a saved key under Custom options only when nothing else edits it. It
leaves out internal keys, keys in `LauncherSettings.default_settings` and keys
that have their own control, such as GameMode and Interface Font Size. Case
and hyphen variants of those keys are listed with a note naming the canonical
setting, because they still reach the emulator. Each listed key can only be
removed. This is independent of Display Quick Settings eligibility. Launch
preparation applies custom settings as global defaults before overlaying game
values. `LauncherSettings.old_keys` holds keys that nothing reads any more;
`LauncherApp.load_settings()` clears them at startup.

The Keyboard page edits `keyboard_key_ralt` and `modifier_key` through
[OptionUI](../launcher/settings/option_ui.py). The choice control shows a
temporary **Custom value** row for a saved value outside its listed choices.
It refreshes from setting notifications, so page reset clears both overrides
in the widgets and on the next launch. **System default** stores an empty
value. The config writer omits empty values and forwards explicit choices
through the normal global and per-game precedence rules.

## Theme engine

Theme selection is one `Settings` key, `launcher_theme`, declared in
[launcher/option.py](../launcher/option.py) and dispatched by
`initialize_qt_style()` in [fsui/qt/qt.py](../fsui/qt/qt.py). Every theme
runs on Qt's Fusion style; themes differ by palette, stylesheet and font.

```mermaid
flowchart TD
    OPT["Option.LAUNCHER_THEME<br/>(Settings or --launcher-theme=)"] --> INIT["initialize_qt_style()"]
    INIT -->|"fusion-modern<br/>fusion-cyberpunk<br/>fusion-synthwave<br/>fusion-hologram<br/>fusion-terminal"| MOD["modern_theme.apply_modern_theme(app, skin)<br/>ModernPalette tokens → QPalette + rendered QSS"]
    INIT -->|"fusion-plain"| PLAIN["Fusion standard palette"]
    INIT -->|"fusion-windows311<br/>fusion-workbench"| RETRO["retro_theme.apply_retro_theme()<br/>bevelled palette + QSS"]
    INIT --> VAR["fsui.theme_variant =<br/>modern | plain | windows311 | workbench<br/>fsui.theme_skin = modern | cyberpunk | ..."]
    VAR --> UI["Dashboard, PagedDialog, LobbyBrowserPanel,<br/>MonitorHighlight, navigation_icons, IconButton,<br/>WarningsElement read modern_theme.palette()"]
```

Modern Dark and its skins share one stylesheet template; `modern_theme.render()`
substitutes `@token@` placeholders from the active `ModernPalette`, so adding a
skin is a palette record plus an option label.

The shared `SpinCtrl` keeps its editor inside the style's content bounds,
including on live theme changes. This preserves numeric-field padding alongside
dropdowns even on Qt 6.12, whose spinbox layout can discard the left inset.

Theme and font changes in Settings apply live. `apply_launcher_theme()`
updates the application palette and stylesheet and notifies `theme_applied`
listeners. **Interface Font Size** provides a slider and numeric control in
points. Dragging the slider applies the change on release. **Use Default
Size** restores the theme's default. **Restart Launcher** is available
when a full restart is needed.

## Icons

Square PNGs live in `<pkg>/res/<w>x<h>/<name>.png`, in the folder that matches
their pixel size (`launcher/res/16x16/`, `workspace/res/48x48/`). Rectangular
artwork (covers, screenshots, the group images) stays in the resource root.
[fsui/qt/Icon.py](../fsui/qt/Icon.py) reads only that path. It has no bare-size
fallback, and `qicon()` skips sizes that are not packaged.
[launcher/tests/test_resources.py](../launcher/tests/test_resources.py) checks
that every `launcher:res/` and `workspace:res/` literal and `IconButton` name
resolves, and that each PNG matches its folder.

Dashboard navigation and the Settings list icons are qtawesome glyphs, named in
[launcher/ui/navigation_icons.py](../launcher/ui/navigation_icons.py) and
coloured from the active palette, so they follow live theme changes. Settings
page headers take no icon. The desktop icon in `share/icons/hicolor` is a copy
of `launcher/res/{size}x{size}/fs-uae-launcher.png`; the `.ico` and `.icns`
files are separate.

## Data and external processes

```mermaid
flowchart LR
    subgraph basedir["Base directory (existing ~/FS-UAE, otherwise Documents/FS-UAE; portable or configured override)"]
        conf["Data/Settings.ini<br/>(fsbc.Settings)"]
        cfg["Configurations/*.fs-uae"]
        db1[("Data/Databases/Launcher.sqlite<br/>fsgs/Database.py<br/>configs, search index")]
        db2[("Data/Databases/&lt;platform&gt;.sqlite<br/>fsgs/GameDatabase.py<br/>OpenRetro metadata")]
        db3[("Data/Databases/Files.sqlite<br/>fsgs/filedatabase.py<br/>SHA-1 → path")]
        db4[("Data/Databases/Locker.sqlite<br/>fsgs/LockerDatabase.py")]
        media["Kickstarts/, Floppies/, CD-ROMs/,<br/>Hard Drives/, Cache/"]
    end

    scan["StartupScan / FileScanner<br/>(launcher/startup_scan.py, filescanner.py)"] --> db1
    scan --> db3
    sync["GameDatabaseSynchronizer<br/>(fsgs/ogd/)"] <--> openretro["openretro.org"]
    sync --> db2
    launch["LaunchHandler<br/>(fsgs/amiga/launchhandler.py)"] --> cfgw["ConfigWriter"]
    cfgw --> fsuae["FS-UAE process"]
    launch --> media
    np["Netplay<br/>(launcher/netplay/netplay.py)"] <--> lobbies["Lobby servers<br/>(POST /lobby, the session API)"]
    np --> fsnp["fsnp-server child process<br/>(launcher/server/Server.py)"]
```

`fsboot.base_dir()` resolves this root lazily. Explicit `--base-dir` takes
precedence, followed by a portable marker, `FS_UAE_BASE_DIR`, the saved
`base-dir` preference, and the default location. Without an override, an
existing `~/FS-UAE` is used; otherwise the root is `documents_dir()/FS-UAE`
(typically `~/Documents/FS-UAE`, depending on the desktop's Documents setting).
Custom portable directory mappings can also change the subfolders shown above.

### Serial port

**Advanced → Serial Port** plugs the emulated serial port into something, for
one configuration. It is off unless ticked.

| Choice | `serial_port` | What happens |
| --- | --- | --- |
| Serial port of this computer | `/dev/ttyUSB0` | FS-UAE opens the device. The launcher sets it up first. |
| TCP: wait for a connection | `tcp://0.0.0.0:1234` | FS-UAE waits for a connection at that address. |
| TCP: connect to another computer | `tcp-connect://192.168.1.20:1234` | The launcher connects there. |

To link two computers over TCP, one waits and the other connects to it. Either
may start first. To link two launchers on one computer, use `127.0.0.1:1234`
for both. With a serial port, each computer uses its own end of a null-modem
cable. Then turn the link on in the game's own menu.

- **TCP has no password and no encryption.** With `0.0.0.0`, anyone who can
  reach the port can connect. Use it on a network you trust. Over the
  internet, [link Amigas through a lobby](netplay-rooms-design.md#linked-amigas).
- **Serial ports of this computer do not work on Windows**, because FS-UAE
  only implements them for POSIX systems. The launcher says so at launch.
- **On Linux your user needs access to the port**, usually by being in the
  group `dialout` or `uucp`.
- **Some null-modem games need [a patched FS-UAE](fs-uae-fork.md)**, such as
  *Stunt Car Racer*, which uses 9-bit serial mode. FS-UAE sends 9-bit data in
  an encoding of its own, so those games can link to another FS-UAE but not to
  a real Amiga.
- **Net Play replaces the option.** Linked Amigas use the lobby's link. Players
  who share one Amiga get no serial port, because only one of them would hear
  what is plugged in, and the game would go out of step.

[launcher/serial_port.py](../launcher/serial_port.py) does the work, for as
long as FS-UAE runs:

- FS-UAE can only wait for TCP connections. To connect, `SerialConnection`
  has FS-UAE wait on a free local port and joins that to the other computer.
  It keeps trying until FS-UAE exits, and logs when it connects. Unless
  FS-UAE's log says that it sends packets whole, it holds what arrives for
  25 ms in both directions, as [the lobby's
  link](netplay-go-server-design.md#serial-cable-messages) does. It can only
  see the log of this computer's FS-UAE, so both should be the same build.
- FS-UAE sets only the speed of a device. A port that is still set up for a
  terminal echoes and changes bytes, so `SerialDevice` makes it raw, turns
  RTS/CTS off, keeps it open and restores it afterwards.

The value is neither synced nor hashed in Net Play, since it only makes sense
on one computer. FS-UAE does not know `tcp-connect://`, so a configuration
that uses it has to be started from the launcher.

## Tests

| Suite | Command | Platform |
|---|---|---|
| Python support | `python -m pytest fsbuild/tests/test_python_support.py` | Linux and macOS |
| Python | `python -W default::DeprecationWarning -m pytest fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests` | Linux and macOS |
| Qt widgets, panels and themes | `QT_QPA_PLATFORM=offscreen python -m pytest fsui/test` | Linux and macOS, offscreen |
| Lint (before the tests) | `ruff check` | Ubuntu |
| Format (before the tests) | `black --check .` | Ubuntu |
| Type check | `mypy` | Ubuntu |
| Go server | `make -C fsnp-server check` | Ubuntu with Go |

CI runs the Python support, Python and Qt checks as steps in the reusable
[Linux test](../.github/workflows/linux-test.yml) and
[macOS test](../.github/workflows/macos-test.yml) workflows. Both use a
Python 3.12/3.15 matrix. The top-level
[CI workflow](../.github/workflows/ci.yml) shows testing and building as
separate jobs: each platform build waits for its corresponding test job to
pass, while source and container builds and the Go server check are separate
jobs as well. The Linux and macOS
[build workflows](../.github/workflows/linux.yml) and
[build workflows](../.github/workflows/macos.yml) build for both Python
versions on pushes and dispatches, but only for 3.12 (what releases ship) on
pull requests, where they also skip the archive step since nothing is
uploaded. When called by CI they skip tests already run by the test jobs.
Release and manual builds run tests by default. A newer push to a pull
request cancels its CI run; runs on `main` and `release-*` are never
cancelled once started.

Ruff, Black and mypy run as jobs in `ci.yml`. Ruff and Black gate the
Python and Qt test workflows. The Go server checks run in
[netplay-server.yml](../.github/workflows/netplay-server.yml).

The Qt suite tests widgets, settings panels, theme components, and dashboard
composition. Dashboard tests construct a generic `fsui.Window` with stubbed
books and panels, and mock the lobby and the server process. Some launcher
handlers are called on that test owner, but the suite does not construct a
real `LauncherWindow` and is not an end-to-end launcher integration test.
