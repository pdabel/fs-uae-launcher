# Icon clean-up plan: launcher/res and theme-orphaned code

| | |
|---|---|
| **Status** | Planned, not started |
| **Date** | 2026-12-07 |
| **Branch** | `fix/icon-clean-up` |

## Context

The theme rework (Dashboard + `navigation_icons.py` qtawesome icons for the
`modern`, `plain`, `windows311` and `workbench` variants) replaced most of the
original PNG chrome, and the last commit (`e7f65bc4`) added new `NxN` app-icon
folders alongside the old bare `N` folders. The result is a `launcher/res`
folder with two layouts and many PNGs nothing loads. The goal is one `NxN`
folder layout, no unused icons, and no code left only to load or show them.

Key findings (checked with exact-filename grep, dynamic-load sites read by hand):

- **Bare `N` folders are already dead.** `fsui/qt/Icon.py:data_for_size` tries
  `res/{N}x{N}/` first, so every `N/fs-uae.png` is shadowed by the new `NxN`
  copy. `32/` additionally holds `main-menu.png`, `quick-settings-sidebar.png`
  (old tab bar) and `settings.png` (unreferenced). Nothing needs *moving* in
  `launcher/res`; the `N` folders are deleted. `workspace/res/48/` is the only
  live bare-size folder and is renamed to `48x48/`.
- **Old tab bar is built then hidden.** `LauncherWindow.__init__` still runs
  `add_column_content` (loads `32/main-menu.png`, the eight `32x32/*` Adwaita
  icons) and `install_dashboard()` (`launcher/ui/launcherwindow.py:181`) then
  hides every direct child. `TabPanel`, `TabButton` and the tab methods are dead
  in effect for all theme variants.
- **Settings-list PNGs are loaded then replaced.** `SettingsDialog._style_navigation`
  (`launcher/settings/settings_dialog.py:148`) overwrites every list icon with a
  `navigation_icon` in all variants; `SettingsHeader` ignores its `icon` argument
  (`launcher/settings/settings_header.py:10`). So `fs-uae.png` (all sizes),
  `16x16/hd.png` and the workspace `*-settings.png` icons are never shown.
- Smaller orphans: unused `VariantsBrowser` icon attributes, `GameInfoPanel.cover_overlay_square`,
  `launch.py`'s `LaunchGroup`/`StartButton`/`FullscreenToggleButton`, the
  `"info.png"` case in `IconButton`.
- **Not dead, left alone:** the `Skin` colour/gradient branches (live when the
  `ui_background_color` setting is set); `Book`, `BottomPanel` (base class),
  `Constants.SCREEN_SIZE/COVER_SIZE`; `launcher/res/README.txt` (credits the
  Amiga/CD32/CDTV 16px icons that stay); the About dialog credits text.

Decisions taken: sync `share/icons/hicolor` with the new app icons (not
`.ico`/`.icns`); remove the `res/{N}/` fallback from `Icon`; scope is icons plus
code orphaned by them or by the theme rework (removed-platform constants in
`fsgs/platform.py` stay).

Work continues on `fix/icon-clean-up`, one green commit per step below.

## Step 1 -- Remove the hidden tab bar

- `launcher/ui/launcherwindow.py`: in `add_column_content`/`_add_page`/`add_page`/
  `add_scroll_page`, keep `book.add_page(instance)` and `self.main_panel`/
  `self.configurations_panel` assignments; drop the `icon_name`/`tooltip`
  parameters, `fsui.Image(...)`, `add_tab`, `add_tab_button`, `add_tab_spacer`,
  `new_tab_group`, `select_tab`, `realize_tabs`. Remove `menu_button`,
  `open_main_menu`, `create_user_menu`, `on_custom_button`, `user_button`,
  `tab_panels`, `user_menu_close_time`, the `macosx and toolkit == "wx"` no-op,
  the hidden `BottomPanel` spacers and column 0/3 spacers. Before removing
  `open_main_menu`, confirm `Dashboard` does not call it (it may use
  `create_menu`, which stays if so).
- Remove the tab methods (`add_tab*`, `new_tab_group`, `select_tab`,
  `realize_tabs`, `add_tab_panel`, `add_tab_separator`, `toolbar`) from the
  WindowWithTabs base, `Skin.use_unified_toolbar` (`launcher/ui/skin.py:45`),
  `Constants.TAB_WIDTH/TAB_HEIGHT`.
- Delete `launcher/ui/TabPanel.py`, `launcher/ui/TabButton.py`.
- Delete icons: `res/32/main-menu.png`, `res/32/quick-settings-sidebar.png`,
  `res/user_menu.png`, `res/32x32/{go-home,media-floppy,media-optical,drive-harddisk,application-x-firmware,applications-games,audio-card,system-shutdown}.png`
  and `res/32x32/copyright` (it only covers those eight files).
- Update `fsui/test/test_qt6.py` anywhere it drives tabs.

## Step 2 -- Settings dialog and page icons

- `launcher/settings/settings_dialog.py`: pass the qtawesome name (the values of
  the `names` map in `_style_navigation`) to `add_page` instead of
  `fsui.Icon(...)`; `_style_navigation` reads it from `page_titles` and calls
  `navigation_icon(name)`. `launcher/ui/pageddialog.py` `add_page` stores the
  name and adds the list item without loading a PNG. `SettingsDialog` is the only
  `PagedDialog` subclass. Also drop the dead `use_scrolling` branch
  (`pageddialog.py:55-60`).
- `SettingsHeader`: drop the unused `icon`/`icon_position` parameters; remove the
  `icon = fsui.Icon(...)` lines in every settings page that only fed it
  (`launcher/settings/*_settings_page.py`, `launchersettingspage.py`,
  `gamedatabasesettingspage.py`, `whdload_settings_page.py`, `advanced_video_settings.py`).
- Delete now-unreferenced icons: every `launcher/res/*/fs-uae.png` (all sizes, including
  the ones added in `e7f65bc4`), `launcher/res/16x16/hd.png`, `workspace/res/16x16/{audio,database,indexing,keyboard,language,mouse,netplay,video}-settings.png`,
  `workspace/res/16x16/{joystick,joystick-settings,maintenance}.png`,
  `workspace/res/48/*-settings.png`, `workspace/res/48/settings.png`,
  `workspace/res/48/{arcade,folder,fs-uae-launcher,joystick,kickstarts,language,maintenance,plugins}.png`.
  Keep `16x16/{settings,gamepad,floppy,hd-volume,password,refresh,flag-*}` and
  `48/{web-browser,tools,password,refresh,floppy,hd-volume}`.

## Step 3 -- Orphaned icon code

- `launcher/ui/VariantsBrowser.py:23-28`: remove `icon`, `adf_icon`, `ipf_icon`,
  `cd_icon`, `hd_icon`, `missing_icon`; drop `use_horizontal_layout` and the dead
  `elif` at `launcher/ui/ConfigurationsPanel.py:130`.
- `launcher/ui/bottombar/GameInfoPanel.py:34`: remove `cover_overlay_square`.
- `launcher/ui/launch.py`: remove `LaunchGroup`, `StartButton`,
  `FullscreenToggleButton` (keep `LaunchDialog`, `ScreenInfoLabel`); remove the
  `StartButton` test at `fsui/test/test_qt6.py:~1990`.
- `launcher/ui/IconButton.py:21`: drop the `"info.png"` case; point the
  `test_qt6.py:1370/1385` tests at `16x16/information.png` (what `HelpButton` uses).
- `launcher/ui/scan.py:14` `ScanDialog.refresh_game_database` (no callers) and
  the `ConfigurationsBrowser` wx branch (~`:347`).

## Step 4 -- Delete unreferenced `launcher/res` files

Root: `adf_extended.dat` (the live copies are under `fsgs/res/amiga/`), `adf_game_16`, `auto_download_16`,
`browse_button`, `cd_button`, `cd_game_16`, `cover_overlay_square`,
`database_url_16`, `download_16`, `download_32`, `favorite_button`,
`favorite_button_2`, `fullscreen_16`, `game_16`, `hardware_button`, `hd_button`,
`hd_game_16`, `help_16`, `hol_url_16`, `info`, `ipf_game_16`, `joystick`,
`joystick_button`, `lemon_url_16`, `missing_game_16`, `mobygames_url_16`,
`not_important_button`, `ok_button`, `ok_button_2`, `open_button`,
`rating_down_16`, `rating_up_16`, `save_as_button`, `search_group`,
`update_available_32`, `warning_32`, `wikipedia_url_16`, `windowed_16` (`.png`).

`16x16/`: `add`, `arrow_down`, `arrow_down_2`, `cog`, `cog_2`, `delete`,
`delete_grey`, `flag_green`, `flag_red`, `lightning`, `lock_open`, `lock_red`,
`medal_gold_2`, `monitor_{left,middle_left,middle_right,right}`,
`page_white_world`, `rating_fav`, `thumb_{up,down}_shadow`, `tick`, `warning`,
and the removed-platform icons `game-gear`, `gb`, `gba`, `gbc`, `lynx`, `n64`,
`nds`, `nes`, `ngc`, `ps2`, `psx`, `smd`, `sms`, `snes`, `tg16`, `wii`
(`ConfigurationsBrowser.get_item_icon` builds `16x16/{platform_id}.png` and falls
back to `controller.png`; only `amiga`, `cd32`, `cdtv` platforms remain).

Re-run the exact-filename cross-check before committing; every remaining file
must have a reference (literal, `IconButton` name, `Icon` name, or the
platform/`add_page` patterns).

## Step 5 -- Standardise the size-folder layout

- Delete the empty bare folders `launcher/res/{22,24,32,40,48,64,128,256}/`
  (only `fs-uae.png` duplicates were left after step 2).
- `git mv workspace/res/48 workspace/res/48x48`.
- `fsui/qt/Icon.py:data_for_size`: read only `res/{size}x{size}/{name}.png`.
  `qicon()` already skips sizes that are missing.
- Add `launcher/tests/test_resources.py`: every `"launcher:res/..."` and
  `"workspace:res/..."` literal in the tree resolves to a file, and every
  `fsui.Icon(name, "pkg:...")` name has at least one `NxN` file. This guards
  steps 1-5 and future deletions.
- Optional: remove the unused `gettext` import from `launcher/res/__init__.py`
  (keep the file).

## Step 6 -- Sync desktop icons

Copy `launcher/res/{22,24,32,48,64,128}x…/fs-uae-launcher.png` over
`share/icons/hicolor/{size}x{size}/apps/fs-uae-launcher.png` (16 and 256 are
already identical). `fs-uae-launcher.spec` lists directories only, so it is
unchanged. `.ico`/`.icns` are left as they are.

## Step 7 -- Documentation

- Add "Phase 4: icons and theme leftovers" to `docs/dead-code-cleanup.md`
  (what went, why, the `NxN`-only rule, the "not dead" list above).
- `docs/architecture.md`: note the `res/{N}x{N}/` icon layout and that
  `fsui.Icon` has no fallback, if it describes resources.
- If any step changes something the `fsl-structure` skill or `AGENTS.md`
  describes, update it, then run `cp AGENTS.md .github/copilot-instructions.md`.
- Note: `Temp/PR.md` and `Temp/PR-reply.md` were committed in `e7f65bc4`. Check
  whether `Temp/` is meant to be tracked.

## Verification

Per commit:
- `venv/bin/black --check . && venv/bin/ruff check` and `venv/bin/mypy`
- `venv/bin/python -m pytest fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests`
- `QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest fsui/test`

End to end, run `venv/bin/python fs-uae-launcher` with `-X dev`, and check the log for
`Resources`/`LookupError` messages in each theme variant (`modern`, `plain`,
`windows311`, `workbench`). In each variant check:
- window/taskbar icon and the About and Info dialogs (app icon)
- Dashboard navigation for all pages
- Settings dialog: every page's list icon and header
- configuration and variant lists (download arrows, ratings, platform icons)
- floppy/CD/HD selectors (browse, eject, add, remove, clear)
- status bar (warnings, lock, web link, flags)
- Kickstart import and scan dialogs (emblems)
- ADF/HDF creator, login and refresh windows (workspace 48x48 icons)
- launch progress dialog (`fs_uae_group.png`)
