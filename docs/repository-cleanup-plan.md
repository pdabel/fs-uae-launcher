# Repository cleanup and efficiency plan

Reviewed on 13 December 2026 at `e8f6c813` on `fix/notarytool-190`. The review covers the tracked launcher, game-system and workspace packages, Qt toolkit, Go netplay server, tests, resources, packaging and CI. It follows the completed [dead-code cleanup](dead-code-cleanup.md) and the in-progress [deprecation audit](deprecation-audit-plan.md).

The largest supported removal is the 451-line `GameDatabaseClient`. Its sole runtime consumer uses only the database reference it wraps. The first scanner change should fix deletion detection. CI can eliminate a duplicate test invocation on each test-enabled job. The runtime efficiency packages below require a before-and-after comparison. The aim is a smaller code base: a package that would add more code than it removes goes ahead only for a bug fix or a measured, worthwhile gain.

## Delegation and order

Each package lands as one commit, stacked on the previous package's branch so this plan stays current; the commit that completes or drops a package updates its Status here. A package is marked cross-checked once its change has been tested by hand in the launcher and confirmed working. Each row can be handed to one implementation worker. Give the worker the named section, the reviewed commit and the shared verification rules. Each row should produce one reviewable change. Split the driver work from the refresh-rate work and land each while its parent branch is green.

| ID | Work package | Direction | Dependencies | Status |
| --- | --- | --- | --- | --- |
| C1 | Remove the OpenRetro database wrapper | Implement | None | Done: `cleanup/c1-remove-database-client`; cross-checked by hand 2026-12-16 |
| C2 | Remove unused base and launcher UI members | Implement | None | Done: `cleanup/c2-remove-unused-ui-members`; cross-checked by hand 2026-12-16 |
| C3 | Trim dormant configuration helpers | Implement | None | Done: `cleanup/c3-config-helpers`; cross-checked by hand 2026-12-16 |
| C4 | Trim frozen startup stubs and the CLI guard | Implement with a frozen smoke test | None | Done: `cleanup/c4-startup-stubs`; cross-checked 2026-12-16 from source and a Linux frozen build; macOS frozen check pending |
| C5 | Remove the obsolete current-mode implementation | Implement | None | Done: `cleanup/c5-current-mode`; cross-checked by hand 2026-12-16 on a single display |
| C6 | Remove the unused emulator lookup method | Implement | None | Done: `cleanup/c6-emulator-lookup`; cross-checked by hand 2026-12-16 |
| C7 | Fix scanner deletion stamps and remove an unused query | Reproduce and fix | None | Done: `cleanup/c7-scanner-deletion-stamps`; cross-checked by hand 2026-12-16 |
| C8 | Reduce repeated game-availability queries | Optional: measure; drop unless the gain justifies the added code | C7 | Dropped 2026-12-17, not measured: this cleanup is for fewer lines, and each would add code |
| C9 | Reduce repeated input accounting work in Go | Optional: measure; drop unless the gain justifies the added code | None | Dropped 2026-12-17, not measured: this cleanup is for fewer lines, and each would add code |
| C10 | Run the Python support tests once per CI job | Implement | None | Dropped: `cleanup/c10-python-support-once`; the gain is about 2 s a job |
| C11 | Measure library search updates during typing | Optional: measure; drop unless the gain justifies the added code | None | Dropped 2026-12-17, not measured: this cleanup is for fewer lines, and each would add code |
| C12 | Remove unused launcher-index query methods | Implement | None | Done: `cleanup/c12-launcher-index-queries`; cross-check pending |
| C13 | Remove completed plan documents | Implement | None; the deprecation audit and this plan wait for their own work | Done: `cleanup/c13-completed-plans`; review pending |

Start with C1, C2, C7 and C10. Apply C3–C6 as separate changes. C8, C9 and C11 are optional. Each adds code, so drop it unless its measurements show a clear gain. C13 touches only documents and can land at any time, from its own branch. If running workers concurrently, have them use separate branches and have the integrating reviewer reconcile the cleanup-log lines when merging.

### Shared instructions for implementation workers

- Read the applicable `AGENTS.md` and the repository skills for the files in your package. Recheck each reference against your branch head using `git grep`. Read the callers and their tests before deleting a symbol. Look for string-built names, base-class and Qt callbacks, CLI or environment invocation, build scripts and test doubles.
- Keep the commit within the named package. Preserve existing values and persisted formats. Record each removal as one line in `docs/dead-code-cleanup.md`. Do not add README notes for removals. Update `README` or other documentation only where it describes something the change alters, as in C10. For this plan, a symbol marked for removal has local evidence. If a new caller appears on your branch, return its file and line for review.
- Test with synthetic data and disposable directories or processes. Use `127.0.0.1` for local integration tests. Mock OpenRetro and other external services. Report any skip or environmental limitation with the command and outcome.
- Return the files changed, caller evidence, verification results, and any candidate that could not be verified. For performance work, include the fixture size, baseline and result on the same environment, and the invariants compared. When the benefit is marginal, report the measurements and add no code.

## Removal and simplification packages

### C1 — Pass the database directly to the OpenRetro synchronizer

**Done.** The scanner now passes its `GameDatabase` straight to `GameDatabaseSynchronizer`, and `fsgs/GameDatabaseClient.py` is deleted (`git log -- fsgs/GameDatabaseClient.py` finds the removal). The tests synchronize a disposable database inside the scanner's database context against mocked game and rating replies, with and without `FSGS_WRITE_DAT_FILES`. [Scanner constructor call](../launcher/gamescanner.py#L104), [synchronizer constructor](../fsgs/ogd/GameDatabaseSynchronizer.py#L24), [synchronization tests](../fsgs/tests/test_game_database_synchronizer.py#L144).

**Evidence (before the change).** `GameScanner._update_game_database` constructed `GameDatabaseClient` only to pass it to `GameDatabaseSynchronizer`. In the synchronizer, `client` was used only as `client.database`. The DAT tests created a namespace with that same single attribute. The methods in `GameDatabaseClient` had no consumer through this path or elsewhere in the tracked code. This was a whole-module removal even though the module appeared in the production import graph.

1. Change `GameDatabaseSynchronizer` to take the database it already uses and store it once. Route rollback, rating cursor creation and rating watermark lookup through that reference.
2. Pass `game_database` from the scanner. Pass the fake database directly in the DAT test and keep its synthetic context. Remove the import and `fsgs/GameDatabaseClient.py` after checking for new consumers.
3. Preserve the existing synchronization, database version handling, authenticated custom source selection, cancellation rollback, and `FSGS_WRITE_DAT_FILES` export. Leave SQLite tables and migrations in place.

**Acceptance.** The existing DAT tests pass. Exercise synchronization with synthetic game and rating responses and a disposable database. Verify a successful update commits, cancellation rolls back, and the injected database handles both game and rating operations. Run `fsgs/tests` and the shared Python checks. [Game and rating update loop](../fsgs/ogd/GameDatabaseSynchronizer.py#L162), [transaction handling](../fsgs/ogd/GameDatabaseSynchronizer.py#L53).

### C2 — Remove unused base and launcher UI members

**Done.** Every name in the table below is removed in one commit, along with the `fsui` import `workspace/ui/theme.py` no longer needs. `git log -- fsbc/fs.py launcher/settings/videosynccheckbox.py` finds it. The dynamic listener lookups (`on_<key>_config`, `_setting`, `_option`, `_signal`) cannot resolve to the removed `on_*_button` handlers, and the workspace apps read only `has_close_buttons` from the theme.

**Evidence and edit list (before the change).** Each listed name had no tracked reader or caller outside its definition or assignments. The live controls have separate construction paths.

| Area | Remove | Evidence and acceptance |
| --- | --- | --- |
| Base utilities | `fsbc/fs.py`, `Application.__settings`, `Resources.resource_sha1s`, and the two empty indicator setters on `CurrentTaskProxy` | The remaining path functions in `fsbc/fs.py` have no module imports. `fsbc/path.py`, resource lookups and task progress have live consumers. Check portable paths and the base suite. [Live path module](../fsbc/path.py), [task proxy](../fsbc/task.py#L101). |
| Display settings | `launcher/settings/videosynccheckbox.py` and `DisplaySettingsPanel.monitor_button` | The live V-Sync control is the `OptionUI` group. `monitor_choice` is assigned and added to the layout directly. Keep both controls and their settings keys. [Live display controls](../launcher/panels/displaysettingspanel.py#L85). |
| Library and screenshots | `ConfigurationsBrowser.get_item_search_text`, the empty `ConfigurationsPanel.on_verified_button` and `on_favorite_button` handlers, `RatingChoice.active_icon`, and `ScreenshotsPanel.set_min_screenshots` | Search calls `Database.find_games_new`. The rating control still uses its active choices and the screenshot panel still uses `Constants.SCREEN_SIZE`. Check search, rating controls, dashboard layout and screenshot rendering. [Search path](../launcher/ui/ConfigurationsBrowser.py#L384), [rating control](../launcher/ui/ConfigurationsPanel.py#L206), [screenshot panel](../launcher/ui/bottombar/ScreenshotsPanel.py). |
| Workspace | The eight write-only fields in `WorkspaceTheme.__init__`, starting with `title_font` and ending with `title_glow_color` | Keep `WorkspaceTheme.instance()` and the live `has_close_buttons` setting. Check ADF and HDF creator construction and the close-button option. [Theme setting](../workspace/ui/theme.py), [creator](../workspace/apps/adf_creator_app.py#L24). |

Use separate commits for base utilities and UI if both touch enough files to obscure the review. Keep `on_*` methods outside the exact list until their framework call paths have been checked. Remove the `fsui` import from `workspace/ui/theme.py` if nothing still uses it. Run `fsbc`, `launcher/tests/test_resources.py`, `launcher/tests/test_game_overrides.py` and the full offscreen Qt suite. Exercise the default and alternate themes using the existing theme tests.

### C3 — Remove dormant configuration entry points

**Done.** `LauncherConfig.load_data`, `fix_joystick_ports`, `sync_items` and `is_implicit_option` are removed, and `_load_file` takes only a path; its file-reading code is unchanged apart from the dedent (`git diff -w` shows only the removed data branch). `launcher/tests/test_portable.py` calls the one-argument form. `launcher/tests/test_config_load.py` covers what no test did: `[fs-uae]` keys overriding the legacy `[config]` section, a UTF-8 file, the `__config_name` and file-name fallbacks for the config name, game overrides applied once, a missing file returning `False` without loading or falling back to defaults, and a failed load falling back to the default config. Those four tests pass against the loader before and after the change. Checked: black, ruff, mypy (411 files), the Python suite (512 passed) and the offscreen Qt suite (103 passed, 276 subtests). [File loader](../launcher/launcher_config.py#L547), [loader tests](../launcher/tests/test_config_load.py).

**Evidence (before the change).** `LauncherConfig.load_data` has no caller and delegates to the branch of `_load_file` that raises for non-empty input. `load_file` is the other caller and passes an empty data argument. `fix_joystick_ports`, `sync_items` and `is_implicit_option` have no tracked consumers. Netplay builds its document and config hash through the active key-list path. On the reviewed commit they were at lines 331, 553, 638, 662 and 865 of `launcher/launcher_config.py`. [Netplay session](../launcher/netplay/session.py).

1. Remove the text-loader method and its unsupported branch. Simplify `_load_file` to take a path while preserving the current result and error handling. `launcher/tests/test_portable.py` calls `_load_file(path, "")` directly; update that call in the same commit.
2. Remove the three uncalled helpers. Keep the joystick configuration, implicit settings, netplay key lists and their current callers.
3. Check legacy `[config]` and `[fs-uae]` sections, UTF-8, portable path contraction, fallback config naming, and application of per-game overrides. Cover any changed loader branch with a focused test if the existing tests miss it.

**Acceptance.** Loading a saved file succeeds and a missing or unreadable file follows the same failure path as before. Run portable, override, ROM and CD checksum tests and `launcher/netplay/tests/test_checksum_golden.py`. Compare the emitted emulator configuration for a representative synthetic saved game.

### C4 — Trim startup stubs and the always-true dispatch guard

**Done.** `fs-uae-launcher` no longer defines or calls `frozen_qpa_platform_plugin_path`, `frozen_python_libs` and `frozen_requests_ca_cert`, so a frozen build no longer prints its CA data path probes (one on Linux, two on macOS) before its output. Nothing reads that output, and Requests takes its CA data from `certifi`. `launcher.apps.main` loses the `if app_main is None:` guard that always held; the dispatch order is unchanged. Checked: `launcher/tests/test_app_dispatch.py` (2 passed); with a disposable home and `FS_UAE_BASE_DIR`, `--version`, `list-dirs`, `--app=list-plugins` and `--app=nonsense` give the same output and exit codes (0, 0, 0, 1) before and after. Linux frozen bundle, checked 2026-12-16: a separate clone of the branch with its own virtual environment, installed from `Pipfile.lock` with hashes (Python 3.15.2, PySide6 6.12.1, PyInstaller 6.22.3), because `fsbuild/build.sh` runs `fsbuild/fix-qt.py`, which deletes Qt folders from the PySide6 install it runs against. The workflow's `fsbuild/version`, `bootstrap`, `build` and `bundle` steps ran, with two stand-ins for tools not installed locally: Babel's `pybabel compile` for gettext's `msgfmt`, and `sed` for `unix2dos`. With a disposable home, offscreen and with no network (`unshare -rn`), the frozen `--version` printed only the version, `list-dirs` listed the disposable directories, `--app=nonsense` exited 1, and the launcher started and ran until stopped after 25 s. Its only errors were the missing device helper and the blocked update check, both expected there. The bundle has the Qt platform plugins (`xcb`, `wayland`, `offscreen` and others), `certifi/cacert.pem`, and a working `fsnp-server` beside the launcher. Cross-checked separately on 2026-12-16: nine command-line cases matched the previous commit from source and from Linux frozen builds, apart from the removed probe output; both bundles started offscreen with a mocked update check; the bundled `fsnp-server` passed the nine contract tests; and the Python and Qt suites, Black, Ruff and mypy passed on Python 3.12 and 3.15. A frozen build of the previous commit lacked the same theme SVGs, so that gap predates C4 (see Next stage). Pending: the macOS frozen check, which needs a Mac or a CI build.

**Evidence (before the change).** The frozen entry script calls two functions containing only `pass`. The certificate helper constructs a local directory list and prints path probes, then discards the list. It does no certificate configuration. In the app dispatcher, `if app_main is None` immediately follows `app_main = None`. On the reviewed commit the stubs were at line 27 of `fs-uae-launcher` and the guard at line 38 of `launcher/apps/__init__.py`. [frozen build entry](../fsbuild/build.sh#L13).

1. Remove the three frozen helpers and their call block. Keep `fsboot.init()`, `--version`, environment overrides, platform-specific startup behaviour outside those stubs, and the launcher dispatch order.
2. Flatten the always-true dispatch guard. Keep explicit `--app=` precedence, the positional `list-dirs` and `list-plugins` commands, unrecognised command-line handling and the default launcher path.
3. Run `launcher/tests/test_app_dispatch.py`. In disposable environments exercise source `--version`, both diagnostic app commands and an unknown explicit app. Check a Linux and a macOS frozen build with `--version` and a Qt start with external services mocked. Inspect the actual bundle for usable Qt platform plugins, CA data used by its Requests installation and the adjacent `fsnp-server`. Use the tracked build scripts and an isolated build environment.

**Acceptance.** Startup and diagnostic output keep their supported behaviour apart from the discarded frozen path probes. Record native bundle checks per platform. An offscreen source test alone leaves the frozen check pending.

### C5 — Remove the obsolete current-mode implementation

**Done.** `RefreshRateTool` keeps only `screens_xrandr` and its parser. `get_current_mode`, `_get_current_mode_x`, the constructor and its two write-only fields, the Win32 and Quartz imports, and `XRANDR_TEST_DATA` are removed, along with `Quartz`, `win32api` and `win32con` from the mypy `ignore_missing_imports` override. `GameDriver` still constructs it with no arguments. The notes in `docs/fixme-implementation-plan.md` (T11) and at the top of `docs/dead-code-cleanup.md` that called the current-mode lookup live are corrected. `launcher/tests/test_displays.py` adds the cases it lacked: an XRandR geometry match returns the XRandR rate (with Linux pinned, since Windows and macOS use Qt's rate), the parser keys synthetic `xrandr -q` output by geometry with each display's current rate, a missing `xrandr` (the real command with an empty `PATH`, where `/usr/bin/env` exits 127 with no output) gives no screens and falls back to Qt's rate, and a command that cannot start gives no screens. The selected-monitor, no-match and no-Qt-application cases were already covered. Cross-checked on 2026-12-16: by hand in the launcher on a single display (the screen info line, the refresh-rate override and a fullscreen launch; switching monitors was not tested), and separately on Python 3.12 and 3.15. [Refresh-rate tool](../fsgs/refreshratetool.py), [display tests](../launcher/tests/test_displays.py).

**Evidence (before the change).** `RefreshRateTool.get_current_mode` has no callers. It is the only caller of `_get_current_mode_x`, the only consumer of the Win32 and Quartz imports in this module, and unrelated to the active per-display `screens_xrandr` method. `XRANDR_TEST_DATA` has no caller. `ScreenInfoLabel.update_info` reaches the current per-display path through `GameDriver.screen_refresh_rate_for_monitor`. On the reviewed commit the mode code started at line 9 of `fsgs/refreshratetool.py`, the XRandR path at line 123 and the sample at line 181. [display lookup](../fsgs/drivers/gamedriver.py#L288), [UI caller](../launcher/ui/launch.py#L58).

1. Remove the two uncalled methods, their platform imports and the unused sample. Remove the constructor's two write-only fields after checking the only construction site still creates it without arguments. These are the only `Quartz`, `win32api` and `win32con` imports in the tree, so also drop those three names from the `ignore_missing_imports` override in `pyproject.toml`.
2. Keep the active XRandR parser, Qt geometry and refresh fallback, per-game monitor resolution, and the refresh-rate text shown in fullscreen. Keep parser or threading changes in a separate task if profiling later justifies them. The refresh-rate step in `docs/fixme-implementation-plan.md` told workers to keep `get_current_mode` and `_get_current_mode_x` because it assumed `screen_refresh_rate_for_monitor` reached them. It does not. C13 deletes that plan; if C5 lands first, correct the note in the same commit.
3. Verify the selected monitor, an XRandR geometry match, no match, and no Qt application. Use mocked display and command output. Run `launcher/tests/test_displays.py` and the offscreen Qt suite.

### C6 — Remove the unused emulator lookup method

**Done.** `GameDriver.find_emulator_executable`, `set_vsync`, the write-only `__vsync` field and the `fsboot` import only the lookup used are removed. No import, subclass, string lookup or test patch named them. Emulator lookup still goes through `PluginExecutableFinder`, and `use_vsync` still reads the `video_sync` and `g_sync` options. `launcher/tests/test_displays.py` adds the missing-emulator case nothing covered: with no `fs-uae` found, `FSUAE.start_with_args` raises "Could not find fs-uae executable" and starts no process. The `fsnp-server` case was already covered in `launcher/server/tests`. Cross-checked by hand in the launcher on 2026-12-16. [Driver](../fsgs/drivers/gamedriver.py), [executable finder](../fsgs/plugins/pluginexecutablefinder.py#L31).

**Evidence (before the change).** `GameDriver.find_emulator_executable` has no tracked consumers. The normal `GameDriver.run` path already goes through `PluginExecutableFinder`. The old driver also has a write-only `__vsync` value and no caller for its setter. The existing cleanup record treats the Python game-system helpers as internal while the plugin path remains live. On the reviewed commit the old lookup and setter were at line 653 of `fsgs/drivers/gamedriver.py` and the field at line 43. [Active lookup](../fsgs/drivers/gamedriver.py#L63), [existing plugin decision](dead-code-cleanup.md#open-questions).

1. Remove `find_emulator_executable`, `set_vsync` and the write-only field. Search imports, subclasses, string lookups and test patches for each name before editing. Keep additional driver candidates out of this change unless separately reviewed. `find_emulator_executable` is the only user of the `fsboot` import in `fsgs/drivers/gamedriver.py`, so remove that import too.
2. Preserve `PluginExecutableFinder` lookup order, architecture and side-by-side bundle lookup, the actual emulator process launch, and both launcher and emulator V-Sync settings.

**Acceptance.** Run plugin discovery and mocked emulator launch coverage in `launcher/server/tests` and `launcher/tests/test_displays.py`, plus the shared Python and Qt checks. Verify missing executables still produce the established failure. [Executable finder](../fsgs/plugins/pluginexecutablefinder.py#L31).

### C12 — Remove unused launcher-index query methods

**Done.** The five methods are removed from `Database`. `Database` and `FileDatabase` are sibling `BaseDatabase` subclasses, and every remaining `find_file` call is made on `FileDatabase` (or a mock of it in `launcher/tests/test_cd_checksums.py`). `encode_path` and `decode_path` keep their callers in `Database`, `launcher/configuration_scanner.py` and `launcher/ui/ConfigurationsBrowser.py`. Tables and migrations are unchanged.

**Evidence (before the change).** `Database.get_files`, `get_configuration_path`, `search_games`, `find_game` and `find_file` have no tracked consumers. The library reads through `find_games_new`, with separate query paths for local configurations and variants. The file lookup callers use the separate `FileDatabase.find_file`. The old wrappers use persisted tables that have other responsibilities. [Unused file and path queries](https://github.com/pdabel/fs-uae-launcher/blob/53f380d1/fsgs/Database.py#L49), [unused game queries](https://github.com/pdabel/fs-uae-launcher/blob/53f380d1/fsgs/Database.py#L133), [unused launcher-index file lookup](https://github.com/pdabel/fs-uae-launcher/blob/53f380d1/fsgs/Database.py#L168), [active file lookup caller](../fsgs/FSGameSystemContext.py#L38), [active library query](../launcher/ui/ConfigurationsBrowser.py#L400), [local and variant queries](../fsgs/Database.py#L69).

1. Remove the five methods from `Database` after verifying receiver types on the implementation branch. Keep `FileDatabase.find_file`, thread-local connections, all existing tables and migrations, and the active path encoding and decoding helpers.
2. Check the local configuration list, library search, variant selection and deletion with synthetic indexed entries. Run `launcher/tests/test_configuration_delete.py`, `launcher/tests/test_game_overrides.py` and the offscreen Qt suite.

**Acceptance.** A disposable index opens without migration changes, the existing search and variants return the same rows, and indexed configuration deletion succeeds through the normal path.

## Scanner correctness and efficiency

### C7 — Respect deletion event stamps and remove a discarded read

**Done.** `FileDatabase.get_last_event_stamps` reads the delete stamp from its own column. `FileScanner.scan` writes pending stamps in the same transaction as the final purge outside the scanned roots, so a cancelled scan rolls back both. `ScanHelper.finish` no longer makes the discarded read, and still saves the stamps captured at scan start. `launcher/tests/test_scan_stamps.py` drives the real file scanner and availability scan against disposable databases with a controlled clock. It covers the stamp mapping, an unchanged rescan (no SHA-1 check), a deleted file, a purged root, a cancelled purge, and a file removed during an availability scan; reverting either fix fails at least one test. [Stamp read](../fsgs/filedatabase.py#L231), [final purge and commit](../launcher/filescanner.py#L104), [stamps saved at finish](../launcher/gamescanner.py#L547), [tests](../launcher/tests/test_scan_stamps.py).

**Follow-up.** With the stamps fixed, a scan that only added files no longer counted as a deletion, and that exposed an old skip rule: it treated downloadable variants (`have` 1 and 2) as already available, so Scan Downloads left a downloaded game marked downloadable. The skip now rechecks a variant with all its files (`have` 4) only after a deletion, and any other variant only after an insert. `test_added_file_rechecks_downloadable_variant` covers both download states. [Skip rule](../launcher/gamescanner.py#L170).

Two review findings were not taken up. Two deletion scans in the same second, with an availability scan between them, would share a stamp; each file scan is followed by a longer availability scan, and insert stamps always had the same one-second limit. An upgrade keeping stale availability would need the old cached delete stamp, a copy of the insert stamp, to equal the real delete stamp; otherwise the first scan after upgrading rechecks every available variant.

**Reproduced (before the change).** A disposable SQLite metadata row with insert stamp `101` and delete stamp `202` returned insert `101` and delete `101`. Updating only the delete stamp to `303` still returned the same pair. `ScanHelper` uses those stamps to decide whether to recheck previously available games. A deletion-only scan can leave their availability stale. There is a second path to check in `FileScanner.scan`. It purges entries outside the selected roots after the per-root stamp updates, then commits that final purge without flushing the pending stamps. Finally, `ScanHelper.finish` makes a metadata query and discards the returned dictionary before persisting the stamps captured at scan start. [File DB read and write](../fsgs/filedatabase.py#L231), [scan invalidation](../launcher/gamescanner.py#L475), [availability shortcut](../launcher/gamescanner.py#L170), [final purge and commit](../launcher/filescanner.py#L104).

1. Add a regression with two distinct database stamps and one with a synthetic previously available game whose indexed file is removed. Assert the next availability scan rechecks the variant without an insert.
2. Map the deletion field to the second selected column. Reproduce a purge outside the selected roots, then persist the deletion stamp in the same successful transaction as that purge. Keep cancellation rollback and the existing per-directory commit boundaries. Use distinct timestamps in the fixtures so the test exercises the mapping and commit path.
3. Remove the discarded metadata read in `ScanHelper.finish` after confirming that it has no caller-visible effect. Persist the stamps from the beginning of the scan so a change during scanning can still trigger the next pass. Keep the data model and timestamp format stable.

**Acceptance.** Deletion-only and purge-only updates invalidate availability. An unchanged scan still skips eligible variants. Cancellation does not publish rolled-back changes. Run focused synthetic tests and the shared Python suite before beginning C8.

### C8 — Reduce repeated SHA-1 queries within a game scan

**Dropped 2026-12-17, not measured.** This cleanup is about removing lines, not speed, and nothing here was reported as slow. C8, C9 and C11 each add code for a gain no one has needed. Reopen one only with a measured, user-visible slowdown.

**Evidence.** `scan_game_database` checks each non-directory file entry until one is missing. The check can visit both the file and locker databases. Variants that share media can repeat the same database queries within a scan. Additionally, the file database uses a count for a membership query whose known launcher callers only consume truthiness. [Variant check loop](../launcher/gamescanner.py#L228), [file and locker lookup](../fsgs/FSGameSystemContext.py#L89), [indexed lookup](../fsgs/filedatabase.py#L134).

1. Build a disposable catalogue with shared and distinct synthetic checksums, archive members, a first missing file, a built-in file and locker fallback. Count actual file and locker queries for a cold scan and an unchanged scan. Capture variant and parent availability as the comparison output.
2. Measure a scan-local cache of lookup results. Keep its lifetime within a proven stable source view. The download rescan also writes file indexes, so check its interaction with the normal scanner before caching either hits or misses. If the scan cannot establish fresh reads at the required boundaries with a small change, use the SQL-only option. [Normal scan](../launcher/scanner.py#L59), [download rescan](../launcher/ui/download.py#L140).
3. Evaluate whether a bounded membership query, such as `SELECT 1 ... LIMIT 1`, yields a measurable benefit for duplicate paths. `file.sha1` is already indexed (`file_sha1` in `fsgs/filedatabase.py`), so expect little gain unless a checksum has many rows. `LockerDatabase.check_sha1` uses the same `count(*)` pattern. Recheck all callers before narrowing the return contract and preserve built-in and locker behaviour. Choose the smallest independently useful change.

**Acceptance.** The shared-media fixture yields fewer queries or consistently faster scans with identical availability. The mostly unique fixture has no material regression. Scans after adding or removing a file or changing locker mode still compute fresh results. Include fixture sizes, query counts, representative elapsed times and the affected tests in the handoff.

## Server, CI and UI efficiency

### C9 — Reduce work in the Go input hot path

**Dropped 2026-12-17, not measured.** This cleanup is about removing lines, not speed, and nothing here was reported as slow. C8, C9 and C11 each add code for a gain no one has needed. Reopen one only with a measured, user-visible slowdown.

**Evidence.** `onInput` broadcasts to live players, then traverses live players again to count relays and build a list of recipient slots. The list is consumed only when `LogInput` is enabled, and the CLI defaults it on. `flush` can drop a player during a broadcast, so folding the count and the logging into the broadcast loop can change observed counters or recipient output. [Input path](../fsnp-server/internal/game/game.go#L515), [flush behaviour](../fsnp-server/internal/game/game.go#L465), [CLI default](../fsnp-server/cmd/fsnp-server/main.go#L54).

1. Compare synthetic two- and four-player relay workloads with logging both enabled and disabled. The module has no Go benchmarks yet, so add them in `internal/game` using the existing test harness. Run them with `-benchmem`. Record ns/op and allocations/op against the pinned toolchain.
2. Start with keeping recipient-list allocation and population inside the enabled logging path, while updating counters in the existing post-broadcast order. Leave wider `livePlayers` and buffering changes for separate work if measurement establishes a need.
3. Check echoed sender input, recipient order, counter values, drop handling, flush boundaries and capped writes. Keep status logging and the wire contract readable alongside the existing code.

**Acceptance.** Show an allocation or timing reduction in a stated configuration without a material regression in the other. Run the Go race suite and its capture replay, input echo, input counter and writer cap tests. A benchmark gain alone does not satisfy this work package. [Capture and relay tests](../fsnp-server/internal/game/game_test.go#L577), [writer cap test](../fsnp-server/internal/game/game_test.go#L930), [input counter test](../fsnp-server/internal/game/game_test.go#L1018).

### C10 — Run Python support checks once per test job

**Dropped.** The duplicate run costs about 2.4 s a job (7 tests in 1.8 s, plus pytest start-up). Removing it would lose the separately named `Check Python support` step, which identifies a packaging-policy failure without opening the log. The workflows are unchanged. Decided 2026-12-16.

**Evidence (when reviewed).** Four workflows each run `fsbuild/tests/test_python_support.py` as a standalone step. The suite later in each same job includes `fsbuild/tests`, so every test in that file is collected again. The dedicated and build-with-tests paths apply the same relevant job conditions to both calls. The current file has seven test functions. [Linux tests](../.github/workflows/linux-test.yml#L77), [macOS tests](../.github/workflows/macos-test.yml#L48), [Linux build](../.github/workflows/linux.yml#L152), [macOS build](../.github/workflows/macos.yml#L102), [support tests](../fsbuild/tests/test_python_support.py).

1. Remove the four standalone invocations. Keep `fsbuild/tests` in each full Python command and preserve the build jobs' `inputs.run-tests` condition. The policy tests will report within the main Python step. This gives up the separately named `Check Python support` step that #109 and #156 introduced, so a packaging-policy failure is no longer distinguishable from other failures by step name alone. Record that trade-off in the PR.
2. Update the documents that describe the standalone step: the `Python support` row of the tests table in `docs/architecture.md`, the `linux-test.yml` summary in `.github/skills/fsl-ci-packaging/SKILL.md`, and both `README` mentions. The README command remains valid for local use, so keep it there and stop describing it as a separate CI step.
3. Verify collection before and after for the standalone file and for the suite. Validate workflow syntax and inspect the called jobs for both CI's test-first path and release or manual builds with tests enabled.
4. Check that the job order, supported interpreter matrix, checkout refs, action pins, permissions and publish gates still match the current workflow definitions. Validate locally or on a non-publishing CI run.

**Acceptance.** Each enabled OS and Python job executes the same support tests once. Build jobs with tests disabled still leave testing to the dedicated jobs. No CLI tooling or dependency changes are needed.

### C11 — Measure search refreshes before changing the library

**Dropped 2026-12-17, not measured.** This cleanup is about removing lines, not speed, and nothing here was reported as slow. C8, C9 and C11 each add code for a gain no one has needed. Reopen one only with a measured, user-visible slowdown.

**Evidence.** The search field sends every edit through `LauncherSettings`. The browser listener immediately runs the library query, resets the model and sets selection. There is no pause between keystrokes. This is exercised by the same flow that handles list filters and configuration refreshes. [Search field wiring](../launcher/ui/ConfigurationsPanel.py#L120), [settings write](../launcher/ui/ConfigurationsPanel.py#L197), [listener and selection](../launcher/ui/ConfigurationsBrowser.py#L275), [query and model update](../launcher/ui/ConfigurationsBrowser.py#L384).

1. Profile a rapid typing burst on small and large synthetic libraries. Count database calls, model resets and selection callbacks. Time from the final keystroke to the latest results. Exercise compact and modern layouts and the existing delete/config-refresh paths.
2. If measurements justify a change, propose a short coalescing delay for typed text only, with immediate clear and filter changes. Use the existing Qt timer pattern where possible. Scope and verify query threading explicitly if touching query execution. Keep I/O off the Qt event thread and apply UI state only there.
3. Pin current initial selection, keyboard activation, empty-state actions, saved configuration selection, and delete/refresh behaviour. Confirm a newer query wins and a closed browser cannot apply stale results. If the behaviour cannot be preserved in a small patch, report the measurements and leave this package at diagnosis.

**Acceptance.** A single final result for a burst of edits with fewer database queries and model resets, preserved filter and selection behaviour, and a recorded final-keystroke latency. Use mocked or synthetic data and offscreen Qt tests.

## Documentation

### C13 — Remove completed plan documents

**Done.** The six plans and `todo-fixme-inventory.md` are deleted. `docs/dead-code-cleanup.md` is now one cleanup log: the rules for removals, the "not dead" list, the deferred ideas from the FIXME review, and a short log of each pass, with the phase 5 removal lines unchanged. `python-dependency-modernization.md` keeps only its open items, including the `check_untyped_defs` follow-on from `next-steps.md` (818 errors with the flag on, 2026-12-17). The startup plan's item 4 is a Next stage TODO below. `README`, the cleanup log and the deprecation audit no longer link to deleted files.

**Evidence (before the change).** Six documents in `docs/` are plans whose work has landed. Together they hold about 1,500 lines, roughly a third of `docs/`. Git history keeps them.

| Document | Lines | Evidence of completion |
| --- | --- | --- |
| `structured-loggin-plan.md` | 489 | #223–#225 landed. The later steps are in the code: Qt messages are routed through logging (`fsui/qt/qt.py`), the crash handler in `fsbc/debug.py` logs, and `Server.py` passes `--log-file`. |
| `fixme-implementation-plan.md` | 455 | States that all eleven tasks were completed in #203. |
| `launcher-icon-cleanup-plan.md` | 315 | Status "Done: steps 1-7" (#241). |
| `test-isolation-plan.md` | 98 | Implemented in #239 (`conftest.py`, `fsbc/tests/test_test_isolation.py`). |
| `next-steps.md` | 89 | A 22 November session note; its items are marked done or tracked elsewhere. |
| `launcher-startup-shutdown-fixes-plan.md` | 55 | LHA support, the icons, the settings-path message (now `debug`) and the `AutoCloseMenu` handler are done. Item 4, the listener lifecycle, is not confirmed: the `remove_listener implementation` warnings remain in `fsgs/SignalContext.py` and the two `launcher/ui/behaviors` modules. |

1. Before deleting `next-steps.md`, move its two untracked leftovers somewhere current: the remaining strict mypy errors (about 807 under its count) and the follow-on `check_untyped_defs` packages. Put them in an issue or in `python-dependency-modernization.md`. Before deleting the startup plan, confirm item 4 or record it as an issue.
2. Delete the six documents. Fix the links to them: `README` and `docs/todo-fixme-inventory.md` link to the FIXME plan, `docs/dead-code-cleanup.md` links to the icon plan, and `docs/deprecation-audit-plan.md` links to the test-isolation plan. Recheck with `git grep` for each file name.
3. Merge `docs/todo-fixme-inventory.md` (81 lines) into `docs/dead-code-cleanup.md` as one short cleanup log. Keep the decisions and the "Not dead, despite the tools" list, which still guide removals. Drop narrative that only repeats git history.
4. Cut `docs/python-dependency-modernization.md` down to the items that are really open. `AGENTS.md` links to it, so keep the file. Some open checkboxes are stale: `.github/dependabot.yml` exists, and the suites pass on Python 3.15.2.

Keep `architecture.md`, `compiling.md`, both netplay design docs, `netplay-fixtures/` and `whdload-support.md` (linked from `launcher/ui/config/WHDLoadGroup.py`). Delete `deprecation-audit-plan.md` at its own step 12, when issue #190 closes. Delete this plan at close-out (see the end of this document).

**Acceptance.** `git grep` finds no link to a deleted file. Every link in the edited documents resolves. The `agent-instructions` CI check still passes, since `AGENTS.md` does not change.

## Areas to preserve

| Area | Evidence |
| --- | --- |
| SQLite migrations and schema | `BaseDatabase` dispatches migrations by versioned string names. Cold opens and upgrades can reach code that has no direct caller. [Migration dispatch](../fsgs/BaseDatabase.py#L124). |
| Qt, listeners and workspace apps | Qt invokes virtual event methods, and config, settings and signal behaviours resolve listener names dynamically. Workspace tools are reachable through launcher actions. [Config callbacks](../launcher/ui/behaviors/configbehavior.py#L28), [settings callbacks](../launcher/ui/behaviors/settingsbehavior.py#L29), [signal callbacks](../fsbc/signal.py#L39), [workspace overview](architecture.md#responsibility-groups). |
| Bundled resources and localization | The controller-manifest comparison matched all 1,548 tracked entries under `fsgs/res/input`. The GUID lookup also builds paths by OS and controller ID. PyInstaller packaging copies the data trees and existing launcher tests exercise literal UI resources. [Controller lookup](../fsgs/input/inputdevice.py#L105), [bundle data copy](../fsbuild/bundle.sh#L54), [resource tests](../launcher/tests/test_resources.py). |
| Public CLI and lobby compatibility | The Go single-game CLI is documented. `GET /game/create` is routed, documented and exercised by tests. The Python launcher uses the newer session API and auto-start, while the server still supports manual start. Any retirement here needs its own compatibility decision. [Single-game mode](../fsnp-server/README.md#a-single-fixed-game), [lobby API](../fsnp-server/README.md#api), [legacy route](../fsnp-server/internal/lobby/http.go#L25), [manual start route](../fsnp-server/internal/lobby/api.go#L223). |
| Go callbacks and test seams | A Go name-frequency scan raised `UnmarshalJSON`; the standard JSON decoder calls it through an interface. `Game.Stats` is used by the tests as an ordered synchronization point. Keep the shared hash and capture fixtures and preserve FSNP v1 framing, timing and byte order. [JSON decoder method](../fsnp-server/internal/lobby/api.go#L165), [test barrier](../fsnp-server/internal/game/game_test.go#L109), [wire contract](netplay-go-server-design.md#the-wire-contract). |
| Packaging and dependency paths | Read script entry points and reusable workflows as roots. Preserve translations, the PySide6 runtime dependencies and package-specific fallbacks. The package source, native and container lanes serve separate entry points. [Compiling guide](compiling.md), [dependency modernization queue](python-dependency-modernization.md). |

## Verification and baseline

Run in a scratch checkout with a working project virtual environment. For changed Python or Go paths, use the full relevant suites on the completed commit. A netplay change requires the real local Python-to-Go contract tests, including the local lobby flow. Use the repository test fixtures and a current binary built from the change.

```bash
venv/bin/black --check .
venv/bin/ruff check
venv/bin/mypy
QT_QPA_PLATFORM=offscreen venv/bin/python -W default::DeprecationWarning -m pytest \
  fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests
QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest fsui/test
make -C fsnp-server check
```

The baseline used repository-wide tracked-file and symbol searches, Python AST and import scans, a Go reference scan, and manual tracing of the candidates and their entry points. Optional Ruff diagnostics were used as leads. Each plan item is anchored to source evidence. Static scans cannot establish whether third-party scripts call internal names, and a source-only scan cannot establish frozen runtime behaviour.

| Baseline on the reviewed commit | Result |
| --- | --- |
| Black 26.10.1 | All 377 tracked Python files passed individual checks. The combined invocation timed out in this sandbox. |
| Ruff 0.17.6 and mypy | Passed |
| Python suite on 3.12.16 | 490 passed. The 26 tests depending on the real-lobby fixture were deselected because the sandbox denies TCP socket creation, including loopback. |
| Offscreen Qt suite on 3.12.16 | 102 passed and 276 subtests passed |
| Go 1.27.5 format, vet, and race tests for codec and game packages | Passed. The TCP-dependent lobby and CLI test suites remain unverified. |
| Native builds and runtime timings | Pending. The efficiency packages specify the measurements required before claiming an improvement. |

The plan was cross-checked on the same commit on Python 3.12.16 and 3.15.2, the CI interpreter matrix, with loopback TCP available. Every evidence claim was rechecked with `git grep` and by reading the code. The corrections are already in the packages above: a test caller for C3, the mypy override and an older FIXME-plan note for C5, an import for C6, index context for C8, missing benchmarks for C9, the doc updates and step-name trade-off for C10, and several line anchors. The checks that were limited in the original sandbox were rerun:

| Cross-check | Result |
| --- | --- |
| Black 26.10.1, combined `black --check .` | Passed on both interpreters |
| Ruff 0.17.6 and mypy 2.4.1 | Passed on both interpreters (mypy: 411 source files) |
| Python suite on 3.12.16 and 3.15.2, including the real-lobby tests | 516 passed on each (the 490 above plus the 26 deselected there) |
| Offscreen Qt suite on 3.12.16 and 3.15.2 | 102 passed and 276 subtests passed on each |
| `make -C fsnp-server check` on Go 1.27.5 | Passed for all four packages, including `internal/lobby` and `cmd/fsnp-server` |

## Next stage

Follow-up work found while checking the packages above. It is outside this cleanup, so each item gets its own branch from `origin/main` once the cleanup stack is done.

- [ ] **TODO: show screenshots in the Play tile.** The dashboard hides the bottom media strip (screenshots and game information) when the window is under 820 pixels tall ([dashboard resize rule](../launcher/ui/dashboard.py#L431)), so on a typical laptop the screenshots never appear. Show a row of small thumbnails (about 100×64, scaled from `Constants.SCREEN_SIZE`) in `PlayTile`, between the game title and the Play button, fitting as many as the width allows, up to six ([Play tile layout](../launcher/ui/play_tile.py#L56)). Load them through the existing `ImageLoader` and `GamePaths` screenshot paths, as `ScreenshotsPanel` does, so no image I/O runs on the Qt thread. Proposed: drop the screenshots from the bottom strip and give the game information its full width, so they are never shown twice; confirm this with the user before building it. Check each launcher theme, a narrow window, a game with no screenshots, and switching games.

- [x] **Done on `fix/locker-setting-compare`:** `Database.get_last_file_event_stamps` returns the stored locker value as text, so both the scan's comparison and the stamp update compare like with like; the column and stored values are unchanged. `test_unchanged_locker_setting_skips_available_variant` covers `"0"` and `"1"` and fails for both without the fix. `ScanHelper` also reads the setting once at the start of a scan and saves that value, not the one current at the end, so a change made during a scan is still seen by the next one; before, the always-changed comparison hid this. `test_locker_setting_changed_during_scan_rechecks_next_time` covers it. The scan also compares whether the locker is on (`"1"`, as `is_locker_enabled()` decides) rather than the raw values, so clearing the setting in Advanced Settings rechecks for removed files as `"0"` does, and `""` to `"0"` no longer triggers a recheck; `test_locker_change_follows_enabled_state` covers each change. **Was: (found in C7) the locker setting always looks changed once set.** `ScanHelper` compares the `database_locker` setting, a string, with the copy the launcher index saved at its last scan. The column is `INTEGER`, so SQLite stores `"0"` and `"1"` as integers, and `"0" != 0`. Once the OpenRetro Locker setting has been turned on or off, every availability scan treats it as changed and rechecks every variant, so the unchanged-scan shortcut never applies. The unset default `""` is stored as text and compares equal. Availability stays correct; only the skip is lost. Compare the two as strings, keep the column and stored values, and add a case to `launcher/tests/test_scan_stamps.py` with the setting at `"0"` and `"1"`. Decide whether this joins C8 or lands on its own. [Comparison](../launcher/gamescanner.py#L486), [column](../fsgs/Database.py#L459).

- [x] **Done on `fix/theme-icons-bundle`:** every PyInstaller call in `fsbuild/build.sh` adds `fsui/qt/res` as data at the same path, so the frozen themes find their icons beside the module. The source path is absolute because PyInstaller resolves relative data paths from `--specpath`. `test_frozen_builds_bundle_theme_icons` checks every icon the themes name exists and every PyInstaller call bundles them. The Debian and RPM packages already include the folder: the generated `setup.py` takes every file in a package. **Was: (found while checking C4) packaged builds lack the theme arrow and check icons.** The modern and retro themes load `check.svg`, `chevron-up.svg`, `chevron-down.svg` and `retro-chevron.svg` from `fsui/qt/res` beside the module (`Path(__file__).parent / "res"`), but `fsbuild/bundle.sh` copies only `fsui/res`, and PyInstaller does not collect the SVGs. A frozen Linux build of `cleanup/c4-startup-stubs` logged `qt.svg: Cannot open file '…/_internal/fsui/qt/res/chevron-down.svg'`, so drop-down and spin-box arrows and check marks are probably missing in packaged builds since #88. A frozen build of the commit before C4 lacks them too. Copy `fsui/qt/res` where the themes look (or resolve the path through the data directory as the other resources do), and check a frozen build in each theme. [Modern theme path](../fsui/qt/modern_theme.py#L309), [retro theme path](../fsui/qt/retro_theme.py#L143), [bundle copy](../fsbuild/bundle.sh#L57).

- [x] **Done on `fix/interval-timer-thread`:** `IntervalTimer` keeps its timer id, and `stop()` kills the Qt timer on the Qt thread, so a closed Scan window can be freed on any thread without the warning. `fsui/test/test_interval_timer.py` releases a stopped timer on a worker thread and fails on the warning without the fix. Cross-checked by hand 2026-12-17: repeated scans, closing during a scan, open-close cycles and quitting. Quitting with the Scan window still open skipped its `closed` signal (Qt deletes child windows without a close event), leaving the timer running and a scan without a stop request; the dialog now closes with its parent, cross-checked by hand 2026-12-17 (quitting idle, during a scan, and after closing the dialog). Because quitting now cancels a scan, `FileScanner.scan` also rolls back the folder it was scanning when cancelled, instead of purging its unvisited files and committing an archive whose members were not all indexed (the next scan skipped such an archive). `test_scan_cancelled_inside_archive_indexes_it_next_time` covers it. **Was: (found while checking C7) the Update File Database window can crash the launcher after it closes.** Fix this first, on its own branch from `origin/main`: it is a crash and it is on `main` too. The window polls the scanner with `fsui.IntervalTimer`, a parentless `QObject` that calls `startTimer`. Closing the window calls `IntervalTimer.stop()`, which only disconnects the `activated` signal and leaves the Qt timer running. Python's cyclic garbage collector can later free the closed window on a worker thread, such as the scanner thread, so Qt destroys a running timer from the wrong thread: it logs `QObject::~QObject: Timers cannot be stopped from another thread`, and the launcher can then crash. Seen on Linux with Python 3.15 after several scans, 7 seconds into an availability scan. That scan never committed, so a re-added game stayed missing until the next scan. An offscreen script that stops an `IntervalTimer` and releases it on another thread reproduces the warning; keeping the id `startTimer` returns and calling `killTimer` in `stop()` removes it. Fix `IntervalTimer` that way, so it is stopped on the Qt thread when the window closes, and add an offscreen Qt test that releases a stopped timer on a worker thread and asserts Qt logs no warning. Check closing the window during and after a scan, and several open-close cycles. [Timer](../fsui/qt/timer.py#L23), [Scan window](../launcher/ui/scan.py#L54).

- [x] **Done on `fix/listener-lifecycle`: confirmed harmless.** `SignalBehavior`, the only `WARNING`, had no callers (nothing calls `SignalContext.add_behavior`), so it is removed. The two `DEBUG` messages come from three plain `fsui.Group` parents, which have no Qt `destroyed` signal: `ConfigGroup` (settings) and `ModelGroup` and `RemovableMediaGroup` (config). Each is built once with the main window's pages and lives until the launcher exits, and the signal registry holds behaviours only weakly, so nothing leaks and no callback reaches a disposed group. The messages stay at `DEBUG`. Recheck this if one of those groups is ever put in a dialog that opens and closes. Cross-checked by hand 2026-12-17: changing settings on several games without saving. **Was: (from the startup plan, item 4) confirm the listener lifecycle.** `SettingsBehavior`, `ConfigBehavior` and `fsgs/SignalContext.py` log `without remove_listener implementation` when their parent has no usable `destroyed` signal. The signal registry holds weak references, so the warning alone doesn't prove a leak. Reproduce it, record each parent's type, and check that a disposed parent gets no further callbacks; plain `fsui.Group` parents are the likely source. Then either tie removal to the owning widget or stop warning when it's harmless. [Settings behaviour](../launcher/ui/behaviors/settingsbehavior.py#L19), [config behaviour](../launcher/ui/behaviors/configbehavior.py#L19), [signal context](../fsgs/SignalContext.py#L19).

## Close-out

When every package has landed or been dropped:

1. Check that `docs/dead-code-cleanup.md` has one line per removal, and a line for each optional package that was dropped, with its measurement.
2. Delete this plan and fix any links to it (`git grep repository-cleanup-plan`). Git history keeps it.
