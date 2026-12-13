# Launcher icon clean-up plan

| | |
|---|---|
| **Status** | Done: steps 1-7 on `fix/icon-clean-up`. Step 7 is the documentation: `docs/dead-code-cleanup.md` (Phase 4) and `docs/architecture.md` (Icons) |
| **Date** | 2026-12-08 (merges the two plans written on 2026-12-07) |
| **Branch** | `fix/icon-clean-up` |

## Context

The theme rework (Dashboard + `navigation_icons.py` qtawesome icons) replaced
most of the original PNG chrome, and commit `e7f65bc4` added new `NxN`
app-icon folders alongside the old bare `N` folders. The audit on 7 December
2026 covered the 170 PNGs in `launcher/res` and found two folder layouts, many
PNGs nothing loads, and code that exists only to load or show them.

The goal:

- one layout: every square PNG lives at `<pkg>/res/<w>x<h>/<name>.png`, named
  as before and placed by its native dimensions;
- no unused icons;
- no code left only to load or show them.

Rectangular artwork stays where it is in the resource root: `cover.png`,
`cover_overlay.png`, `screenshot.png`, `screenshot_overlay.png`,
`fs_uae_group.png` and `kickstart.png`. Non-image files are out of scope.

### Findings

These were checked with an exact-filename grep, and the dynamic-load sites were
read by hand. Recheck them before each deletion (see *Rules for every step*).

- **Bare `N` folders are already dead.** `fsui/qt/Icon.py:data_for_size`
  tries `res/{N}x{N}/` first, so every `N/fs-uae.png` is shadowed by the
  `NxN` copy. `32/` also holds `main-menu.png`, `quick-settings-sidebar.png`
  (old tab bar) and `settings.png` (unreferenced). `workspace/res/48/` is the
  only live bare-size folder.
- **Old tab bar is built then hidden.** `LauncherWindow.__init__` still runs
  `add_column_content`, which loads `32/main-menu.png` and the eight `32x32/*`
  Adwaita icons. `install_dashboard()` (`launcher/ui/launcherwindow.py:181`)
  then hides every direct child. `TabPanel`, `TabButton` and the tab methods
  are dead in every theme.
- **Settings PNGs are loaded then replaced.** `SettingsDialog._style_navigation`
  (`launcher/settings/settings_dialog.py:148`) overwrites every list icon with a
  `navigation_icon`, and `SettingsHeader`
  (`launcher/settings/settings_header.py:10`) ignores its `icon` argument. So
  `fs-uae.png` (every size), `16x16/hd.png` and the workspace
  `*-settings.png` icons are never shown.
- **Attributes that are loaded but never read:** `VariantsBrowser`'s `icon`,
  `adf_icon`, `ipf_icon`, `cd_icon`, `hd_icon` and `missing_icon` (so
  `{adf,ipf,cd,hd}_game_16.png` and `16x16/delete_grey.png` are dead), and
  `GameInfoPanel.cover_overlay_square`.
- **Unreferenced classes:** `launch.py`'s `LaunchGroup`, `StartButton` and
  `FullscreenToggleButton`, which are the only users of `fullscreen_16.png` and
  `windowed_16.png`. Also the `"info.png"` special case in `IconButton`,
  which only a test exercises.
- **Platform icons.** `ConfigurationsBrowser.get_item_icon` builds
  `16x16/{platform_id}.png` and falls back to `16x16/controller.png`.
  `game_databases()` in `launcher/gamescanner.py` syncs only Amiga, CD32 and
  CDTV. A user's `Custom/` or `User/` database could list other platforms, but
  the launcher refuses to run them (`launcherapp.py:455`), so the generic
  controller icon is enough. Only `amiga`, `cd32` and `cdtv` stay.
- **Not dead, leave alone:**
  - the `Skin` colour and gradient branches, which are live when
    `ui_background_color` is set;
  - `Book`, `BottomPanel` (a base class) and
    `Constants.SCREEN_SIZE/COVER_SIZE`;
  - `Dashboard`'s call to `create_menu()`;
  - `launcher/res/README.txt`, but trim the credits for deleted platform icons;
  - the credits text in the About dialog;
  - `16x16/settings.png`. A `32/settings.png` with the same name is dead, so
    check each package and size separately.

### Decisions

- Remove the `res/{N}/` fallback from `fsui.Icon` and rename
  `workspace/res/48` to `48x48`, rather than keep the fallback for
  `workspace`.
- Delete every `fs-uae.png` (Settings never shows it) rather than keep the
  16 and 48 px copies.
- Move the live square PNGs from the resource root into `16x16/` and `48x48/`.
- Sync `share/icons/hicolor` with the new app icons. Leave `.ico` and `.icns`
  as they are.
- Scope is icons, plus code orphaned by them or by the theme rework. The
  removed-platform constants in `fsgs/platform.py` stay.

### Rules for every step

- One green, reviewable commit per step, in order, on `fix/icon-clean-up`. Steps
  1-3 each remove code before deleting its icons, step 4 deletes what remains,
  and step 5 depends on steps 2 and 4.
- Before deleting a file, search for it in code, tests, indirect loaders
  (`IconButton` basenames, `fsui.Icon` names, the platform and `add_page`
  patterns) and packaging. If you find a consumer the audit missed, record it in
  the commit message and keep the asset until that consumer has moved.
- Keep filenames when moving files (`git mv`) so each diff reviews as a move.

## Step 1 -- Remove the hidden tab bar

- `launcher/ui/launcherwindow.py`:
  - In `add_column_content`, `_add_page`, `add_page` and `add_scroll_page`,
    keep `book.add_page(instance)` and the `self.main_panel` and
    `self.configurations_panel` assignments.
  - Drop the `icon_name` and `tooltip` parameters, `fsui.Image(...)`,
    `add_tab`, `add_tab_button`, `add_tab_spacer`, `new_tab_group`,
    `select_tab` and `realize_tabs`.
  - Remove `menu_button`, `open_main_menu`, `create_user_menu`,
    `on_custom_button`, `user_button`, `tab_panels` and
    `user_menu_close_time`, plus the `macosx and toolkit == "wx"` no-op, the
    hidden `BottomPanel` spacers and the column 0/3 spacers.
  - Keep `create_menu()`, which the dashboard calls, and confirm that
    `Dashboard` does not call `open_main_menu`.
  - The dashboard selects editor pages by index, so check that every page still
    maps to the same control.
- From the `WindowWithTabs` base, remove `add_tab*`, `new_tab_group`,
  `select_tab`, `realize_tabs`, `add_tab_panel`, `add_tab_separator` and
  `toolbar`. Also remove `Skin.use_unified_toolbar`
  (`launcher/ui/skin.py:45`) and `Constants.TAB_WIDTH/TAB_HEIGHT`. Trace the
  callers first.
- Keep the library and editor books, the page registration order, focus on the
  configuration search box, the media panels and the status bar.
- Delete `launcher/ui/TabPanel.py` and `launcher/ui/TabButton.py`.
- Delete these icons:
  - `res/32/main-menu.png`
  - `res/32/quick-settings-sidebar.png`
  - `res/user_menu.png`
  - the eight `res/32x32/` icons: `application-x-firmware`,
    `applications-games`, `audio-card`, `drive-harddisk`, `go-home`,
    `media-floppy`, `media-optical` and `system-shutdown`
  - `res/32x32/copyright`, which covers only those eight files (it names
    `audio-card` as `audio-card-fs.png`)
- Update `fsui/test/test_qt6.py` wherever it drives tabs or registers pages with
  the old signature.

## Step 2 -- Settings dialog and page icons

- `launcher/settings/settings_dialog.py`: pass the qtawesome name (the values of
  the `names` map in `_style_navigation`) to `add_page` instead of
  `fsui.Icon(...)`. `_style_navigation` reads the name from `page_titles` and
  calls `navigation_icon(name)`.
- `launcher/ui/pageddialog.py` `add_page`: store the name and add the list item
  without loading a PNG. `SettingsDialog` is the only `PagedDialog` subclass.
  If shared code changes, check the other `fsui/qt/ListView.py` callers. Also
  drop the dead `use_scrolling` branch (`pageddialog.py:55-60`).
- Keep the initial selection, the navigation order and live theme switching.
- `SettingsHeader`: drop the unused `icon` and `icon_position` parameters.
  Remove the `icon = fsui.Icon(...)` lines that only fed it in
  `launcher/settings/*_settings_page.py`, `launchersettingspage.py`,
  `gamedatabasesettingspage.py`, `whdload_settings_page.py` and
  `advanced_video_settings.py`.
- Delete the icons that are now unreferenced:
  - every `launcher/res/*/fs-uae.png`, all sizes, including the copies added in
    `e7f65bc4`
  - `launcher/res/16x16/hd.png`
  - `workspace/res/16x16/`: `audio-settings`, `database-settings`,
    `indexing-settings`, `keyboard-settings`, `language-settings`,
    `mouse-settings`, `netplay-settings`, `video-settings`, `joystick`,
    `joystick-settings` and `maintenance`
  - `workspace/res/48/`: `*-settings.png`, `settings.png`, `arcade`, `folder`,
    `fs-uae-launcher`, `joystick`, `kickstarts`, `language`, `maintenance` and
    `plugins`
- Keep `workspace/res/16x16/{settings,gamepad,floppy,hd-volume,password,refresh,flag-*}`
  and `workspace/res/48/{web-browser,tools,password,refresh,floppy,hd-volume}`.

## Step 3 -- Orphaned icon code

- `launcher/ui/VariantsBrowser.py:23-29`: remove `icon`, `adf_icon`,
  `ipf_icon`, `cd_icon`, `hd_icon` and `missing_icon`. Drop
  `use_horizontal_layout` and the dead `elif` at
  `launcher/ui/ConfigurationsPanel.py:130`.
- `launcher/ui/bottombar/GameInfoPanel.py:34`: remove `cover_overlay_square`.
- `launcher/ui/launch.py`: recheck the callers, then remove `LaunchGroup`,
  `StartButton`, `FullscreenToggleButton` and their unused imports. Keep
  `LaunchDialog`, `ScreenInfoLabel` and the live fullscreen settings and
  controls elsewhere. Remove the `StartButton` test at
  `fsui/test/test_qt6.py:~1990`.
- `launcher/ui/IconButton.py:21`: drop the `"info.png"` case and point the
  `test_qt6.py:1370/1385` tests at `16x16/information.png`, the file
  `HelpButton` uses. Check both the themed and bitmap test cases.
- `launcher/ui/scan.py:14`: remove `ScanDialog.refresh_game_database`, which
  has no callers. Also remove the `ConfigurationsBrowser` wx branch (near
  line 347).
- Delete the icons these were the only users of:
  - `adf_game_16`, `ipf_game_16`, `cd_game_16`, `hd_game_16`
  - `cover_overlay_square`
  - `fullscreen_16`, `windowed_16`
  - `info`
  - `16x16/delete_grey`

## Step 4 -- Delete the remaining unreferenced `launcher/res` files

Each name below ends in `.png` unless shown otherwise.

- **Root:**
  - `adf_extended.dat` (the live copies are under `fsgs/res/amiga/`)
  - `auto_download_16`, `browse_button`, `cd_button`, `database_url_16`
  - `download_16`, `download_32`, `favorite_button`, `favorite_button_2`
  - `file_16`, `game_16`, `hardware_button`, `hd_button`
  - `help_16`, `hol_url_16`, `joystick`, `joystick_button`
  - `lemon_url_16`, `missing_game_16`, `mobygames_url_16`,
    `not_important_button`
  - `ok_button`, `ok_button_2`, `open_button`
  - `rating_down_16`, `rating_up_16`, `save_as_button`, `search_group`
  - `update_available_32`, `warning_32`, `wikipedia_url_16`
- **`16x16/`:**
  - `add`, `arrow_down`, `arrow_down_2`, `cog`, `cog_2`, `delete`
  - `flag_green`, `flag_red`, `help`, `lightning`, `lock_open`, `lock_red`
  - `medal_gold_2`
  - `monitor_{left,middle_left,middle_right,right}`
  - `page_white_world`, `rating_fav`, `thumb_{up,down}_shadow`, `tick`,
    `warning`
- **Removed-platform icons in `16x16/`:** `game-gear`, `gb`, `gba`, `gbc`,
  `lynx`, `n64`, `nds`, `nes`, `ngc`, `ps2`, `psx`, `smd`, `sms`, `snes`,
  `tg16` and `wii`. Remove their credits from `launcher/res/README.txt`.
- **`32/`:** `settings`

Run the exact-filename cross-check again before committing. Every file that
remains must have a reference: a literal path, an `IconButton` name, an `Icon`
name, or the platform or `add_page` patterns.

## Step 5 -- One `NxN` folder layout

- Move the live square PNGs from the root and update every caller in the same
  commit. Search both literal `launcher:res/` paths and the basenames passed to
  `IconButton`.
  - **To `16x16/`:**
    - `add_button`, `browse_file_16`, `browse_folder_16`, `cdrom_16`
    - `clear_button`, `eject_button`, `floppy_16`, `folder_16`
    - `fsuae_config_16`, `na_emblem`, `new_button`, `ok_emblem`
    - `rating_fav_16`, `refresh_button`, `remove_button`, `save_button`

    Callers to check: the config and variant browsers, the media and ROM
    controls, the scan dialogs, the scan-path settings and the lobby settings.
  - **To `48x48/`:** `amiga_forever_group`
    (`launcher/ui/imports/ImportGroup.py`)
- Keep `fs-uae-launcher.png` at 16, 22, 24, 32, 40, 48, 64, 128 and 256 px in
  the matching `NxN` folders. The app requests all nine sizes, and the About
  dialog and setup wizard use them too.
- Delete the bare folders `launcher/res/{22,24,32,40,48,64,128,256}/`, which
  are empty after steps 2 and 4.
- Run `git mv workspace/res/48 workspace/res/48x48`.
- `fsui/qt/Icon.py:data_for_size`: read only `res/{size}x{size}/{name}.png`.
  `qicon()` already skips missing sizes.
- Add `launcher/tests/test_resources.py`. It checks that every
  `"launcher:res/..."` and `"workspace:res/..."` literal in the tree resolves
  to a file, that every `IconButton` basename resolves, and that every
  `fsui.Icon(name, "pkg:...")` name has at least one `NxN` file. This guards
  the earlier steps and future deletions. It also checks that every retained
  PNG's dimensions match its folder.
- Optional: remove the unused `gettext` import from `launcher/res/__init__.py`
  and keep the file.

## Step 6 -- Sync desktop icons

Copy `launcher/res/{22,24,32,48,64,128}x…/fs-uae-launcher.png` over
`share/icons/hicolor/{size}x{size}/apps/fs-uae-launcher.png`. The 16 and 256 px
files are already identical. `fs-uae-launcher.spec` lists only directories, so
it does not change, and `fsbuild/bundle.sh` copies the resource tree
recursively. Leave `.ico` and `.icns` as they are.

## Step 7 -- Documentation

- Add "Phase 4: icons and theme leftovers" to `docs/dead-code-cleanup.md`.
  Cover what was removed and why, the `NxN`-only rule, and the *Not dead* list
  above.
- `docs/architecture.md`: record the `res/{w}x{h}/` layout, that `fsui.Icon`
  has no bare-size fallback, and where the dashboard and Settings get their
  icons (qtawesome via `navigation_icons.py`). Update the root README if it
  describes resources.
- If a step changes something that the `fsl-structure` skill or `AGENTS.md`
  describes, update it, then run
  `cp AGENTS.md .github/copilot-instructions.md`.
- `Temp/PR.md` and `Temp/PR-reply.md` were committed in `e7f65bc4`. Check
  whether `Temp/` is meant to be tracked.

## Verification

Run these on every commit:

- `venv/bin/black --check . && venv/bin/ruff check`
- `venv/bin/mypy`
- `venv/bin/python -m pytest fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests`
- `QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest fsui/test`

For the end-to-end check, use an isolated launcher profile with synthetic
records and no live services. Run `venv/bin/python -X dev fs-uae-launcher`.
Check the log for `Resources` and `LookupError` messages after a cold start
and while switching live between all eight themes in `launcher/option.py`
(`modern`, `cyberpunk`, `synthwave`, `hologram`, `terminal`, `plain`,
`windows311`, `workbench`). In each theme, check:

- the app icon in the window, the taskbar, the About and Info dialogs, and the
  opt-in setup wizard
- Dashboard navigation and the main menu for every page, and that each editor
  page opens from its own button
- the Settings dialog: every page's list icon and header
- configuration and variant lists: download arrows, ratings, platform icons
  and the fallback icon for unknown platforms
- floppy, CD and HD selectors: browse, eject, add, remove, clear
- the status bar: warnings, lock, web link, flags
- the Kickstart import and scan dialogs, including the emblems and the Amiga
  Forever group
- the ADF/HDF creator, login and refresh windows (the workspace `48x48` icons)
- the launch progress dialog (`fs_uae_group.png`) and window/fullscreen
  selection

Also smoke-test a staged bundle in a throwaway directory. Packaged data lookup
takes a different path, so check that the retained images are packaged at
their new paths and that no screen reports a missing resource.

## Handoff

Report the commit IDs, the number of files moved and removed, the checks
actually run, any resource consumers the audit missed, and any packaging
platforms not verified.
