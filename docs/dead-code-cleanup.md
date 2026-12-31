# Cleanup log

What each cleanup pass removed, and the rules and decisions that still guide removals. Git history has the details: search it by the PR numbers below, or with `git log -S<name>`.

## Rules for removals

- A name is dead only when nothing outside its definition refers to it, comments aside. Before deleting, check for string-built names, Qt event overrides, `on_*` handlers and the dynamic listener lookups (`on_<key>_config`, `_setting`, `_option`, `_signal`), command-line and environment entry points, build scripts and test doubles.
- Code that is commented out is deleted, not kept (decided 2026-10-26). Commented-out callers go in the same commit as the code they call. FIXMEs that describe a real problem, data labels (ROM and Workbench names, the legacy path list in `launcherapp.py`), the WinUAE reference list in `launcher/ui/config/expand.py` and licence headers stay.
- ruff's `F401`, `F811` and `F841` run in CI, so unused imports and locals can't come back. Re-exports are exempt through `per-file-ignores` in `pyproject.toml`: every `__init__.py`, `fsui/qt/qt.py` and `fsui/qt/signal.py`.
- `fsgs` is internal, not a plugin API (decided 2026-10-27). Python plugins receive only the `fsgs` context object.
- `fsbuild/` is maintained by hand. fs-package generated it but is no longer run, and regenerating would lose the hand edits (decided 2026-10-27).
- Windows packaging is unsupported and the cx_Freeze path is gone (decided 2026-11-01). `bootstrap` stays: `fsbuild/bootstrap`, `debian/rules` and the RPM spec use the `setup.py` it generates.
- Icons follow the `NxN`-only rule. A square PNG lives at `<pkg>/res/<w>x<h>/<name>.png`, in the folder matching its size, and `fsui.Icon` reads only that path. `launcher/tests/test_resources.py` checks that every literal resource and icon name resolves and that each PNG's size matches its folder. Rectangular artwork stays in the resource root.
- Persisted formats stay: SQLite tables, columns and migrations are kept even when no code reads them any more (for example the `last_variant` table), because migrations dispatch by name and old databases must still open.

## Not dead, despite the tools

vulture reports hundreds of unused methods and attributes at 60% confidence. Nearly all are live:

- Qt event overrides and `on_*` handlers, called by the framework or looked up by name.
- Callback and `__exit__` parameters whose names are part of a signature.
- pytest fixtures used by parameter name or `autouse`, such as `private_config` in `test_apply_document.py` and `no_retry_delay` in `test_lobby_client.py`.
- Scripts run by hand or by the build: `docs/netplay-fixtures/extract_fixtures.py` and `po-update.py` (by hand), `fsbuild/fix-qt.py` (`fsbuild/build.sh`), `fsbuild/standalone.py` (`plugin.post.sh`), and `config.py` (imported by `bootstrap`).
- `launcher/ui/config/InputGroup.py`: its `if False:` keeps a `gettext` string in the translation catalogue on purpose.
- `launcher/res/__init__.py`'s `gettext` import, used by the settings pages and workspace apps.
- The `Skin` colour and gradient branches, live when `ui_background_color` is set.
- `Book`, `Constants.SCREEN_SIZE` and `COVER_SIZE`, and `Dashboard`'s call to `create_menu()`.
- `16x16/settings.png`, used by `additionalconfigpanel.py`, and the credits text in the About dialog.
- `Database.encode_path` and `decode_path`, used by the configuration scanner and the library browser.

## Deferred ideas

Raised by the FIXME review but not accepted as cleanup. Each needs a concrete failing case or a requirements decision first:

- **Hardware defaults and validation:** questions about emulator values and devices with no failing case.
- **WHDLoad semicolons:** the game database uses `;` as a command separator, and no entry has a `;` inside a WHDLoad `CONFIG` value.
- **Snapshots and game-change metadata:** feature proposals with no agreed UI or storage design.
- **Scan-completion thread boundary:** verify how scan completion reaches the UI before changing it.
- **Generic download timeouts:** add finite streaming timeouts and clean up incomplete writes in the [implementation plan](download-timeouts-cleanup-plan.md).
- **Plural translation wrapper:** verify the argument order of [launcher/i18n.py's `ngettext`](../launcher/i18n.py#L139) before using it.

## Log

### Phases 1–3: dead code (#67, #78, #116, #119, #120, #138–#145)

Found with vulture, ruff and an import graph from `fs-uae-launcher` and the tests, each finding checked by hand.

- Modules nothing imported: `ConfigBrowser` and the config tree model behind it, the Directories settings page, and the broken `fsbuild/download.py`.
- Unused definitions in every package (`fsbc`, `fsboot`, `fsgs`, `fstd`, `fsui`, `workspace`, `launcher`, `fsbuild`), removed leaf first.
- Python 2 leftovers in `fsbc/debug.py` and `fsbc/init.py`. `TestGameNameUtil` moved from `fsgs/util/gamenameutil.py` to `fsgs/tests/test_gamenameutil.py`, keeping 28 of its 29 cases.
- 60 unused imports, 4 unused locals, a duplicate import and two one-consumer shims. The type comments became annotations first, so ruff could see the `typing` names they used.
- Branches that never ran: `if False:` and `if True:` wrappers and three `macosx and False` conditions, with `FullscreenModeButton` and its icons.
- 3,393 lines of commented-out code across 189 files.
- The cx_Freeze path, the scanner extensions for platforms removed in #72, and fixes to `po-update.py` and to two test directories CI had not been running.

### Phase 4: icons and theme leftovers (#241)

- The hidden tab bar (`WindowWithTabs`, `TabPanel`, `TabButton`, `Skin.use_unified_toolbar`, `Constants.TAB_WIDTH` and `TAB_HEIGHT`).
- The settings PNGs, replaced by qtawesome names, with `PagedDialog`'s `use_scrolling` branch and the header's unused subtitle.
- Orphaned UI code: unread icon attributes, `LaunchGroup`, `StartButton`, `FullscreenToggleButton`, the `info.png` case in `IconButton`, `ScanDialog.refresh_game_database` and its unused parameters.
- The icons those left unreferenced, the removed-platform icons and the bare-size folders.

### FIXME review (#203)

The 2026-11-23 review found 225 `FIXME` and 3 `TODO` markers in source. Stale ones were removed with the dead code they described. The stack also resolved Kickstart SHA-1s for explicit ROM paths, moved CD checksums off the UI thread and fixed short word-swapped archive reads. The remaining markers became tasks T1–T11, all done, among them centralized floppy extensions (T7) and the removal of display-mode switching (T11). No `TODO` or `FIXME` markers remain in source; `git grep -E '\b(TODO|FIXME)\b' -- . ':!docs' ':!ChangeLog'` finds only the dependency queue's name.

### Phase 5: repository cleanup (C1–C13)

One line per removal.

- `fsgs/GameDatabaseClient.py` (451 lines): `GameDatabaseSynchronizer` used only its `database` attribute, so the scanner now passes the `GameDatabase` directly.
- `fsbc/fs.py`: `encode_path`, `unicode_path` and `normalize_path` had no importers. `fsbc/path.py` has the live `unicode_path` and `normalize_path`; `encode_path` had no callers and needs no replacement.
- `Application.__settings`, `Resources.resource_sha1s`, and the empty `CurrentTaskProxy.set_download_indicator` and `set_upload_indicator`: never read or called.
- `launcher/settings/videosynccheckbox.py` and `DisplaySettingsPanel.monitor_button`: the V-Sync `OptionUI` group and `monitor_choice` are the live controls.
- `ConfigurationsBrowser.get_item_search_text`, the empty `ConfigurationsPanel.on_verified_button` and `on_favorite_button`, `RatingChoice.active_icon` and `ScreenshotsPanel.set_min_screenshots`: no callers or readers, including dynamic listener lookups.
- The eight write-only `WorkspaceTheme` fields (`title_font` to `title_glow_color`) and the `fsui` import only they used; the apps read only `has_close_buttons`.
- The `FileDatabase.get_last_event_stamps()` call in `ScanHelper.finish`: its result was discarded, and `finish` saves the stamps read at scan start.
- Dropped C10, removing the standalone `Check Python support` CI steps: it would save about 2.4 s a job, and the named step shows a packaging-policy failure at a glance.
- `LauncherConfig.load_data` and the data branch of `_load_file`, which raised for any input, and the uncalled `fix_joystick_ports`, `sync_items` and `is_implicit_option`.
- The three frozen-startup helpers in `fs-uae-launcher` (two empty, one that only printed path probes) and the always-true `if app_main is None:` guard in `launcher.apps.main`.
- `RefreshRateTool.get_current_mode`, `_get_current_mode_x`, its constructor's write-only fields, the Win32 and Quartz imports, `XRANDR_TEST_DATA`, and `Quartz`, `win32api` and `win32con` in the mypy override: nothing reached them; `screens_xrandr` is the live lookup.
- `GameDriver.find_emulator_executable`, `set_vsync`, the write-only `__vsync` field, and the `fsboot` import only the lookup used: `PluginExecutableFinder` is the live lookup.
- `Database.get_files`, `get_configuration_path`, `search_games`, `find_game` and `find_file`: no callers. The library searches through `find_games_new`, and file lookups go to `FileDatabase.find_file`.
- Six completed plans (`structured-loggin-plan.md`, `fixme-implementation-plan.md`, `launcher-icon-cleanup-plan.md`, `test-isolation-plan.md`, `next-steps.md`, `launcher-startup-shutdown-fixes-plan.md`), and `todo-fixme-inventory.md`, merged into this log. Open follow-ups from those plans were consolidated in the dependency queue and this log.
- C8 (scan SHA-1 query cache), C9 (Go input relay) and C11 (search typing delay): dropped without measuring. The cleanup aimed at fewer lines, and each would have added code for speed nobody had asked for.
- `SignalBehavior` and `SignalContext.add_behavior` in `fsgs/SignalContext.py`: no callers. The settings and config behaviours are the live ones.
- The dashboard's bottom strip: `launcher/ui/bottombar` (`ScreenshotsPanel`, `GameInfoPanel`, `BottomPanel`, `WebButton`, `EditButton`), `Skin.get_bottom_margin` and `get_window_padding_bottom`, and the `screenshot`, `screenshot_overlay`, `cover`, `cover_overlay`, `16x16/world` and `16x16/pencil` images. The Play tile now shows the game details, cover, screenshots and OpenRetro links.
- The dashboard's top bar (`_topbar`, `page_title`, the repeated configuration name, the fixed "LOCAL WORKSPACE" badge and its styles) and the dashboard's settings listener, which only fed that name. The library and editor toggles moved to a row between the Play tile and the panels.

### Follow-ups and close-out

- The locker comparison now normalizes the stored value and uses one setting snapshot per scan (#251). The frozen build includes the retro theme assets (#252). Scan cancellation and parent-window shutdown were fixed in #250.
- Removed the completed repository cleanup plan (#249) and the closed deprecation audit ([issue #190](https://github.com/pdabel/fs-uae-launcher/issues/190)). Platform and packaging follow-ups remain in the [modernization queue](python-dependency-modernization.md).
