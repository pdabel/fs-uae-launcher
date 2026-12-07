# Launcher icon cleanup plan

## Scope and audit baseline

The read-only audit on 7 December 2026 covered 170 PNGs in the working copy of `launcher/res`, including the in-progress move of the launcher branding into size-named directories. The target layout for retained square PNGs is `launcher/res/<width>x<height>/<filename>.png`. Use the native PNG dimensions and keep the filename when moving it.

Recheck the inventory and working-tree changes before implementing. Treat the existing launcher-icon moves and the new FS-UAE variants as input to reconcile. Preserve unrelated edits. The audit traced source and packaging paths and inspected PNG dimensions. Runtime and packaged checks are part of the implementation below.

Assign each work item as a separate reviewable commit. Items 1 and 2 can be prepared independently from the same baseline. Land item 3 after item 2 because it removes the remaining numeric-only directories. Item 4 can be prepared independently and then validated against the integrated result. If agents work concurrently, give them separate checkouts and integrate in that order.

## Work item 1 — Delete 55 unreferenced PNGs

Recheck exact resource paths and indirect callers before deletion. Each name in this table ends in `.png`. The folder is relative to `launcher/res`.

| Folder | Files |
| --- | --- |
| `16x16/` (23) | `add`, `arrow_down`, `arrow_down_2`, `cog`, `cog_2`, `delete`, `flag_green`, `flag_red`, `help`, `lightning`, `lock_open`, `lock_red`, `medal_gold_2`, `monitor_left`, `monitor_middle_left`, `monitor_middle_right`, `monitor_right`, `page_white_world`, `rating_fav`, `thumb_down_shadow`, `thumb_up_shadow`, `tick`, `warning` |
| Resource root (31) | `auto_download_16`, `browse_button`, `cd_button`, `database_url_16`, `download_16`, `download_32`, `favorite_button`, `favorite_button_2`, `file_16`, `game_16`, `hardware_button`, `hd_button`, `help_16`, `hol_url_16`, `joystick`, `joystick_button`, `lemon_url_16`, `missing_game_16`, `mobygames_url_16`, `not_important_button`, `ok_button`, `ok_button_2`, `open_button`, `rating_down_16`, `rating_up_16`, `save_as_button`, `search_group`, `update_available_32`, `user_menu`, `warning_32`, `wikipedia_url_16` |
| `32/` (1) | `settings` |

Check same-name files by package and size. In particular, `launcher/res/16x16/settings.png` still has a consumer. Check the dynamic platform lookup in [ConfigurationsBrowser](../launcher/ui/ConfigurationsBrowser.py) before extending the removal list. Its resource key is the lowercased database platform ID. Retain `amiga`, `cd32`, `cdtv`, `game-gear`, `gb`, `gba`, `gbc`, `lynx`, `n64`, `nds`, `nes`, `ngc`, `ps2`, `psx`, `smd`, `sms`, `snes`, `tg16`, and `wii` in `16x16/`, with their attribution in `launcher/res/README.txt`.

**Acceptance.** Each deletion is supported by a search of code, tests, indirect loaders and packaging. A newly discovered consumer is documented and its asset stays until that consumer has been migrated.

## Work item 2 — Remove superseded widgets and their 12 PNGs

1. In [LauncherWindow](../launcher/ui/launcherwindow.py), remove construction of the old navigation buttons that are hidden during dashboard installation. Trace the callers before pruning tab-specific helpers in [WindowWithTabs](../launcher/ui/WindowWithTabs.py). Keep the library and editor books, page registration order, configuration search focus, media panels, status bar, and the `create_menu()` entry point that the dashboard invokes. Update any tests that construct pages through the old registration signature. The dashboard selects editor pages by index, so verify each page maps to the same control after the change.
2. Delete `32/main-menu.png`, `32/quick-settings-sidebar.png`, and the eight `32x32/` images named `application-x-firmware`, `applications-games`, `audio-card`, `drive-harddisk`, `go-home`, `media-floppy`, `media-optical`, and `system-shutdown`. Check whether any files covered by `32x32/copyright` remain before removing the notice. The notice lists `audio-card-fs.png`, while the resource is named `audio-card.png`.
3. In [launch.py](../launcher/ui/launch.py), remove the unreferenced `LaunchGroup` and its exclusive `StartButton` and `FullscreenToggleButton` helpers after rechecking callers. Remove their unused imports and delete root-level `fullscreen_16.png` and `windowed_16.png`. Preserve `LaunchDialog`, `ScreenInfoLabel`, and the active fullscreen settings and controls elsewhere.

**Acceptance.** The dashboard opens, each editor page opens from its existing button, and the main menu and window/fullscreen selection still work. No startup path requests the 12 removed PNGs.

## Work item 3 — Move live square PNGs and finish the branding layout

Move the files in each row and update all callers in the same commit. Preserve filenames so each diff can be reviewed as a move.

| Destination | Root-level sources, all ending in `.png` | Call sites to check |
| --- | --- | --- |
| `16x16/` | `add_button`, `adf_game_16`, `browse_file_16`, `browse_folder_16`, `cd_game_16`, `cdrom_16`, `clear_button`, `eject_button`, `floppy_16`, `folder_16`, `fsuae_config_16`, `hd_game_16`, `ipf_game_16`, `na_emblem`, `new_button`, `ok_emblem`, `rating_fav_16`, `refresh_button`, `remove_button`, `save_button` | Search both literal `launcher:res/` calls and basename arguments to `IconButton`. Check the config and variant browsers, media and ROM controls, scan dialogs, and scan path and lobby settings. |
| `48x48/` | `amiga_forever_group` | [ImportGroup](../launcher/ui/imports/ImportGroup.py) |
| `128x128/` | `cover_overlay_square` | [GameInfoPanel](../launcher/ui/bottombar/GameInfoPanel.py) |

- Keep `fs-uae-launcher.png` at 16, 22, 24, 32, 40, 48, 64, 128, and 256 pixels in the matching `NxN` folders. The application requests all nine sizes. The Settings, About, and setup paths also use this branding.
- Keep `fs-uae.png` in `16x16/` and `48x48/` for the Settings list and FS-UAE page header respectively. Recheck those size requests before pruning. Compare the old and new 48-pixel files visually and preserve the intended rendering at the canonical path. Remove the eight shadowed numeric-folder copies and the seven unused new variants at 22, 24, 32, 40, 64, 128, and 256 pixels after verification. If item 4 lands first, re-evaluate whether Settings still needs the 16-pixel resource.
- Keep rectangular root-level artwork at its existing paths. This covers `cover.png`, `cover_overlay.png`, `screenshot.png`, `screenshot_overlay.png`, `fs_uae_group.png`, and `kickstart.png`. Keep non-image files outside this cleanup.
- Preserve the numeric-folder fallback in [the shared icon loader](../fsui/qt/Icon.py) for assets under `workspace/res`. [The bundle script](../fsbuild/bundle.sh) copies the launcher resource tree recursively. Desktop integration assets under `share/icons` and `icon` are separate from the launcher resource tree.

**Acceptance.** The numeric-only directories under `launcher/res` contain no remaining assets. Every moved PNG has the dimensions indicated by its destination. Existing call sites resolve the new path, and the staged bundle contains the retained artwork.

## Work item 4 — Finish two residual references

- **Settings list.** [SettingsDialog](../launcher/settings/settings_dialog.py) supplies `16x16/hd.png` via `fsui.Icon`. The list loads it before themed navigation replaces it. Update the settings navigation to supply its themed icon without that bitmap load. Preserve initial selection, navigation order, and live theme updates. Check other [PagedDialog](../launcher/ui/pageddialog.py) and [ListView](../fsui/qt/ListView.py) callers if changing shared code. Delete `16x16/hd.png` once its caller is gone.
- **Information button test.** Update the `info.png` fixture path in [test_qt6.py](../fsui/test/test_qt6.py) to exercise the production `16x16/information.png` path. Remove the `info.png` special case in [IconButton](../launcher/ui/IconButton.py), then delete root-level `info.png`. Keep `16x16/information.png` for the live help and notice paths. Verify both the themed and bitmap test cases.

**Acceptance.** Opening Settings and switching themes preserve the correct navigation icons. The information-button tests pass using the production resource path.

## Verification and handoff

- Run the repository format, lint, type and test commands in [AGENTS.md](../AGENTS.md) at each commit. Run the offscreen Qt suite with `QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest fsui/test`.
- Use an isolated launcher profile with synthetic records and no live services. Check cold startup and live switching across the eight themes listed in [launcher/option.py](../launcher/option.py). Exercise the dashboard menu and editor pages, Settings navigation and headers, platform icons and unknown-platform fallback, media buttons, status warnings, and scan/import/launch dialogs. Include the branding in the window, About dialog, and opt-in setup wizard.
- Smoke-test a staged launcher bundle in a disposable directory. Check that the retained images are packaged at their new paths and that the exercised screens report no missing launcher resources. Check the source launch as well because packaged data lookup takes a separate path.
- Update the root README and [architecture notes](architecture.md) alongside the relevant code changes. Record the layout convention, where the dashboard obtains its icons, and any deviations from this inventory.
- Return the commit or patch identifier, moved and removed file counts, the checks actually run, and any remaining resource consumers or unverified packaging platforms. Report any overlap with the existing startup icon migration.
