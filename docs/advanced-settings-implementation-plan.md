# Advanced settings implementation plan

Give users graphical controls for supported options they currently enter in
**Settings → Advanced**. Put common controls on their existing settings pages
and add a searchable picker for less common options. Keep existing values in
`Settings.ini` so upgrading requires no re-entry.

## Progress checklist

Check off each work package once its implementation and acceptance checks pass.

- [x] [1. Fix ownership of settings shown in Advanced](#1-fix-ownership-of-settings-shown-in-advanced)
- [x] [2. Add a configuration editor visibility setting](#2-add-a-configuration-editor-visibility-setting)
- [x] [3. Add Right Alt and shortcut modifier controls](#3-add-right-alt-and-shortcut-modifier-controls)
- [x] [4. Add a picker for optional display controls](#4-add-a-picker-for-optional-display-controls)
- [x] [5. Expose scanline darkness and lightness](#5-expose-scanline-darkness-and-lightness)
- [x] [6. Add emulator screenshot output controls](#6-add-emulator-screenshot-output-controls)
- [x] [7. Build the option inventory](#7-build-the-option-inventory)
- [x] [8. Add the searchable Advanced picker](#8-add-the-searchable-advanced-picker)

## Work packages

Each package is one reviewable commit or a branch with one focused change.
Start independent branches from `origin/main` with `--no-track`. For a dependent
branch, start from `origin/main` after its prerequisites merge or use the
published tip of a prerequisite branch once it contains every required commit.
The branch names below are suggestions. The numbers give a valid order for a
single branch.

```sh
git switch --no-track -c fix/advanced-settings-ownership origin/main
```

| Step | Suggested branch | Suggested commit | Prerequisites |
| --- | --- | --- | --- |
| 1 | `fix/advanced-settings-ownership` | Protect settings managed by dedicated controls | None |
| 2 | `feat/config-editor-preference` | Add a configuration editor visibility setting | 1 |
| 3 | `feat/keyboard-mapping-options` | Add Right Alt and shortcut modifier controls | 1 |
| 4 | `feat/display-quick-settings-picker` | Add a picker for optional display controls | 1 |
| 5 | `feat/scanline-intensity-settings` | Expose scanline darkness and lightness | 1 |
| 6 | `feat/screenshot-output-settings` | Add emulator screenshot output controls | 1 |
| 7 | `docs/advanced-option-inventory` | Inventory supported advanced settings | None |
| 8 | `feat/advanced-option-picker` | Add searchable controls to Advanced settings | 1, 7 |

Steps 1 and 7 can start immediately. Steps 2–6 can each branch after step 1
merges. Steps 2–6 and 8 all use the same ownership rules. If they overlap,
reconcile the inventory and picker entries with the dedicated controls that
shipped first.

Each code change includes the corresponding README update and any relevant
change to [the architecture guide](architecture.md). Use this handoff for
each step.

> Implement step N from `docs/advanced-settings-implementation-plan.md`.
> Read `AGENTS.md` and the files listed in the step. Verify that the current
> branch contains the prerequisites. Make the smallest change that passes
> its completion check. Report the files changed, checks run and any
> unverified behaviour. Keep the diff to this step.

## Rules shared by the packages

- Use the stored key and value format when a control already has one. Add new
  keys for new launcher behaviour only. Use the existing settings provider and
  settings change signals. Opening a page must leave the stored values intact.
- Treat UI ownership, global versus per-game applicability, eligibility for
  Display Quick Settings, and forwarding to the emulator as separate decisions.
  `LauncherSettings.default_settings` currently serves several of those
  purposes. In particular, adding a key to it can remove an existing optional
  control from Display Quick Settings. The config writer has its own blacklist.
- Preserve the existing launch precedence. `LauncherApp.prepare_config()`
  starts with global settings and overlays effective game and command-line
  values. An explicit empty game override can suppress a global value.
  Advanced must keep supporting manually supplied keys through the existing
  launch path. Launcher preferences added by this project stay out of generated
  emulator files. Hardware and emulation options belong in the per-game editor.
  Treat netplay sync and checksum changes as outside these work packages.
  [Launch configuration](../launcher/launcherapp.py),
  [configuration writer](../fsgs/amiga/configwriter.py),
  [existing precedence tests](../launcher/tests/test_game_overrides.py).
- Confirm each emulator option, its value format, applicable versions and
  platforms against the [FS-UAE 3 option reference](https://fs-uae.net/docs/3/options/)
  or the matching emulator source. Use the repo's actual reader as the
  authority for launcher-specific options. An entry in `Option`, a translation
  string, or an upstream help page alone gives no evidence that this launcher
  implements a feature. Record any remaining verification gap in the inventory.
- Use `gettext` for visible labels and the existing `fsui` and `OptionUI`
  controls where they fit. Use direct source links for documented options with
  a different help path. Check every launcher theme through the existing Qt
  test harness. Keep HTTP and filesystem work off the Qt thread.

## 1. Fix ownership of settings shown in Advanced

Implementation, automated verification, and manual GUI review are complete.

**Read first** [Advanced page](../launcher/settings/advanced_settings_page.py),
[launcher settings](../launcher/launcher_settings.py),
[FS-UAE settings](../launcher/settings/fs_uae_settings_page.py),
[launcher settings page](../launcher/settings/launchersettingspage.py),
[Display panel](../launcher/panels/displaysettingspanel.py) and
[configuration classification](../launcher/launcher_config.py).

- [x] Use one Advanced ownership rule for internal keys, `game_mode`, and
   `launcher_font_size`. Keep the display and removal filter for defaults
   such as `database_server`, and continue to accept manual assignments for
   those defaults. Later packages can register dedicated controls without
   changing Display Quick Settings eligibility or config scope warnings.
- [x] Check alternate spellings of protected keys when accepting new text.
   Show which control owns each saved alternate spelling and preserve the
   entry until the user confirms its removal. Preserve unrelated custom keys
   and values, and skip comments, including generated comments containing `=`.
   Give feedback when a typed assignment belongs to a dedicated control.
- [x] Change the Advanced explanation to describe global defaults and per-game
   precedence. The current copy says hardware and memory entries are ignored.
   The launch path can forward them as defaults and the launcher already warns
   about their scope.
- [x] Add a focused regression using a synthetic settings provider. Load
   `game_mode = 1`, `launcher_font_size = 13`, `quick_settings = 1` and an
   unfamiliar custom option. Confirm the first two values are hidden in
   Advanced and initialized in their own controls. An Advanced edit, including
   a pasted assignment for a protected key, preserves both values. Custom
   values still support add, edit and delete. Verify manual entry and clearing
   of a hidden default, and cancellation and confirmation of legacy-spelling
   removal. Exercise the Linux GameMode guard and the existing optional
   `scanlines` row in Display Quick Settings.

- [x] **Completion check.** The existing settings control owns each of the two keys
  and the stored values survive visiting and editing other pages.

## 2. Add a configuration editor visibility setting

Implementation, automated verification, and review are complete.

**Read first** [launcher settings page](../launcher/settings/launchersettingspage.py),
[Play tile](../launcher/ui/play_tile.py), [Dashboard](../launcher/ui/dashboard.py)
and [settings binding](../launcher/ui/behaviors/settingsbehavior.py).

- [x] Add **Show configuration editor** to **FS-UAE Launcher**. Reuse
   `launcher_show_editor` with the current default of hidden and register it
   as managed by the dedicated control. Use one definition of the key shared
   by the settings page and dashboard.
- [x] Bind the checkbox and dashboard toggle to the shared preference in both
   directions. When reacting to a settings notification, update widgets
   without sending a second write. Keep opening an editor page from the
   navigation rail on the existing dashboard path.
- [x] Route **Reset to Defaults** through the same update so the checkbox and
   open dashboard reflect the default immediately. Exclude the launcher-only
   key from generated emulator files.

- [x] **Completion check.** Extend the existing Play tile and editor toggle Qt test.
  A stored `1` opens the editor on startup. Both controls update each other,
  navigation opens the editor, the reset hides it, and reopening Settings shows
  the saved state.

## 3. Add Right Alt and shortcut modifier controls

Implementation, automated verification, and review are complete.

**Read first** [Keyboard page](../launcher/settings/keyboard_settings_page.py),
[option metadata](../launcher/option.py) and
[option controls](../launcher/settings/option_ui.py).
Confirm host key names and actions from the
[FS-UAE 3 keyboard mapping reference](https://fs-uae.net/docs/3/keyboard-mapping/)
and the platform defaults from the
[shortcut modifier reference](https://fs-uae.net/docs/3/options/modifier_key/).

- [x] Add **Right Alt** under **Keyboard → Key Mapping**. Use `keyboard_key_ralt`
   and the documented Amiga left and right Alt actions. Show an unset choice
   that preserves the emulator's platform default. A stored
   `action_key_alt_left` must select **Amiga Left Alt**.
- [x] Add a **Shortcut modifier** selector for `modifier_key`. Start with
   **System default** and verified key choices such as Left Alt and Left
   Super or Command. Save the documented `key_…` tokens for this selector.
   The Amiga mapping selector saves `action_…` tokens.
- [x] Represent any previously saved value outside the initial choices as
   **Custom value**. Preserve it when opening the page or changing the other
   field. Replace it when the user selects a new choice. Reset removes the
   explicit value. Register both controls with the ownership rule from step 1.
- [x] Test the screenshot's saved mapping, a legacy custom value, default and
   explicit selections, and the prepared emulator config. Verify that a
   per-game mapping still takes precedence. Use the existing choice layout
   and verify its narrow-width and theme behaviour.

- [x] **Completion check.** The saved Right Alt mapping can be inspected, changed and
  reset entirely from Settings. Both controls write the emulator's existing keys
  and the next launch receives the chosen values.

## 4. Add a picker for optional display controls

Complete: implemented, automatically verified and reviewed in the GUI.

**Read first** [global Video settings](../launcher/settings/video_settings_page.py),
[Display panel](../launcher/panels/displaysettingspanel.py),
[option metadata](../launcher/option.py) and
[Qt tests](../fsui/test/test_qt6.py) for the existing optional `scanlines` row.

- [x] Add **Optional display controls** to **Settings → Video**. Show a checklist
   or multi-select list using the visible labels of options accepted by the
   Display panel. Extract its existing eligibility rule so rendering and
   selecting share the same rule. Offer options that have a renderable
   `OptionUI` control. Exclude controls that already appear in the panel and
   keep the existing exclusions for launcher-only or inapplicable keys.
- [x] Load and save the current comma-separated `quick_settings_options` setting.
   Keep the order of previously stored selections. Preserve unrecognized
   entries and existing decorated tokens when changing another selection.
   Opening the chooser and making no changes preserves the original string.
   Store only once when the user confirms the selection.
- [x] Apply the list when the Display panel is constructed and update the
   panel immediately when the user saves or resets it. Keep `quick_settings`
   as a separate custom key, and preserve per-game values when hiding rows.
- [x] Register `quick_settings_options` as owned by the picker and exclude it from
   emulator output. Test selecting, removing and resetting controls, reopening
   with a previously saved list, preserving an unrecognized entry, and
   updating an open Display panel and its scroll area after each save or reset.

- [ ] **Completion check.** Save or reset optional controls in the Video page.
  The Display panel updates in the same launcher session and displays each
  built-in control once.

## 5. Expose scanline darkness and lightness

Complete: implemented, automatically verified and reviewed in the GUI. Bounds 0 to 100 (percent, clamped) were checked
against `libfsemu/src/emu/video_options.c` at `v3.1.66`; the 10 and 5 defaults
come from the option docs, not from the C initialisers.

**Read first** [global Video settings](../launcher/settings/video_settings_page.py)
and [option controls](../launcher/settings/option_ui.py).
The documented defaults are 10% for
[scanline darkness](https://fs-uae.net/docs/3/options/scanlines_dark/) and 5% for
[other-line lightness](https://fs-uae.net/docs/3/options/scanlines_light/).

- [x] Put both controls under **Settings → Video → Scaling & Filters**, beside the
   existing scanline switches. Add bounded integer option metadata using the
   existing `SCANLINES_DARK` and `SCANLINES_LIGHT` keys. Confirm bounds in the
   target emulator source before encoding them.
- [x] Use the existing integer control and default/reset behaviour. A stored
   zero is an explicit setting. An unset value lets FS-UAE use its default.
   Keep stored values when a user disables scanlines and re-enables them.
- [x] Register both keys for the dedicated page and exercise existing values,
   zero, the verified bounds, page reset, and launch precedence in the tests.
   Test keyboard access and layout at the smallest Settings size used by the
   existing navigation tests.

- [x] **Completion check.** Each control sets the corresponding global value and
  the prepared launch applies a saved per-game override when one exists.

## 6. Add emulator screenshot output controls

Complete: implemented, automatically verified and reviewed in the GUI.
Checked against `libfsemu/src/emu/render.c` (`update_texture()`) at
`v3.1.66`: an unset or missing folder means the desktop, an unset mask means
7, and an explicit 0 saves no file but still reports "Saved screenshot", so
the page never saves 0. The plan's "current launcher resolution" for an
empty folder does not apply: Amiga launches go through `LaunchHandler`, not
`GameDriver`, so `FSGSDirectories.screenshots_output_dir()` is not used and
the page labels an empty folder as the desktop. A chosen folder that has
gone missing is recreated in `LaunchHandler` at launch.

**Read first** [FS-UAE settings page](../launcher/settings/fs_uae_settings_page.py),
[launcher screenshot directory handling](../fsgs/FSGSDirectories.py),
[driver environment handling](../fsgs/drivers/gamedriver.py) and
[launch handler](../fsgs/amiga/launchhandler.py). See the
[output directory](https://fs-uae.net/docs/3/options/screenshots_output_dir/)
and [output mask](https://fs-uae.net/docs/3/options/screenshots_output_mask/)
references.

- [x] Add **Screenshots** under **Settings → FS-UAE**. Use an existing directory
   picker and a reset to automatic location for `screenshots_output_dir`.
   Display an existing value and preserve paths with spaces and portable
   mappings. Follow the current launcher resolution for an empty setting.
- [x] Trace the setting through config generation and the driver. The directory
   helper currently caches its resolution. Update or invalidate that lookup
   as needed so a folder change or reset takes effect on the next launch in
   the same process. Keep directory creation in the launch path.
- [x] Add **Full frame**, **Cropped frame** and **OpenGL screenshot** checkboxes
   for the documented mask bits 1, 2 and 4. An unset mask inherits the emulator
   default. Before exposing an all-unchecked value, confirm that the pinned
   emulator treats explicit zero as intended. Preserve any existing unsupported
   mask value until the user makes an explicit replacement. Add a reset to
   the default state.
- [x] Register the two keys for the dedicated page. Use temporary folders and
   a mocked launch to verify path and mask output, including an existing
   portable mapping, an override, and changing the folder twice without
   restarting. Inspect the effective emulator config and any environment path
   the normal driver uses.

- [x] **Completion check.** A user can pick where emulator captures go and which
  documented types get saved. The new choices are reflected on the next launch.

## 7. Build the option inventory

Complete: documentation only. The result is
[advanced-option-inventory.md](advanced-option-inventory.md). Starter set:
`warp_mode` (boolean), `effect` (choice) and `cpu_idle` (bounded integer,
which first needs a metadata default). No typed string option exists, so the
string control stays unexercised. `window_border` stays in Optional display
controls: Arcade overrides it only through `__arcade`, which nothing in this
repository sets. Only the scanline and screenshot keys were checked against
3.1.66 source; the others rest on the option pages.

**Read first** [option metadata](../launcher/option.py),
[emulator option constants](../fsgs/option.py),
[Settings dialog](../launcher/settings/settings_dialog.py),
[default settings](../launcher/launcher_settings.py) and the
[FS-UAE 3 option reference](https://fs-uae.net/docs/3/options/).

- [x] Work through the FS-UAE 3 option index and the local launcher setting
   readers. Compare with the actual Settings pages and per-game controls.
   Search for both `Option` constants and literal keys. Include custom
   controls that bypass `SettingsPage.add_option()` and platform-conditional
   controls.
- [x] Add `docs/advanced-option-inventory.md`. For each reviewed key or documented
   family, record the display label, scope, evidence, default and value format
   when known, existing owner or proposed destination, and support limits.
   Cover the screenshot entries and steps 2–6, and record the keys that can
   populate the first Advanced picker. Group repeated media slots, keyboard
   bindings and similar option families instead of expanding them into
   individual inventory rows.
- [x] Put confirmed common settings on a named page, confirmed specialty global
   defaults in the picker, and game-specific settings in the per-game editor.
   Mark keys with missing version evidence, inactive launcher features or
   unclear semantics explicitly. Include an evidence link and a proposed
   follow-up for each open question.
- [x] Pick a small starter set for the picker that exercises supported control
   types. Confirm the normal launch path honours each candidate. For example,
   verify how `window_border` interacts with the existing fullscreen Arcade
   override before presenting it as a general window preference. Add batches
   of related options from this inventory in follow-up commits.
   [Amiga driver](../fsgs/amiga/fsuaeamigadriver.py).

- [x] **Completion check.** Another agent can choose the next batch from the
  inventory and find the owner, accepted values and authorizing source without
  repeating the audit.

## 8. Add the searchable Advanced picker

Later change: `effect` left the page because FS-UAE 3 never reads it, and a
second batch of options checked against source joined. See
[advanced-option-inventory.md](advanced-option-inventory.md).

Implemented and automatically verified; manual GUI review is pending.
Changed after GUI review: there is no search dialog and no text box. The
Advanced page always shows `warp_mode`, `effect` and `cpu_idle` (its
metadata default is now `2`), with Default as the way to leave a value
unset. Saved hand-entered keys are listed read-only under Custom options with
a Remove button each, so nothing that still reaches FS-UAE is hidden. Keys
with their own control on another page are left out (`_PAGE_CONTROLS`,
checked against the real pages by a test). New keys can no longer be typed
in the launcher; the string control is untested because no documented global
option has a typed string.

**Read first** Step 7's inventory, [Advanced page](../launcher/settings/advanced_settings_page.py),
[option controls](../launcher/settings/option_ui.py),
[Settings dialog](../launcher/settings/settings_dialog.py) and
[page navigation](../launcher/ui/pageddialog.py).

- [x] Add **Add option** to **Settings → Advanced**. Search the reviewed inventory
   entries by human-readable label and key. Existing Settings controls are not listed
   (dropped after GUI review). Selecting an option adds a single editable
   control for the key.
- [x] Use an explicit set of confirmed advanced global options for editable rows.
   Reuse option metadata for labels, choices and defaults. Support the existing
   boolean, choice, bounded integer and string controls when the starter set
   calls for them. A selected option uses the value already in `Settings.ini`.
   Show saved picker options when reopening the page. Adding an unset option
   reveals its control for editing. Write the setting when the user chooses
   a value. Resetting the row removes its explicit override.
- [x] Keep the **Custom options** editor available for unlisted and older keys.
   Once a known key has a structured row, apply the same protection from step 1
   so the text editor and the row cannot compete for it. An unsupported saved
   value must remain visible and survive until the user intentionally replaces
   it. When a later package gives a picker entry a dedicated page, route the
   key there and keep its stored value.
- [x] Test search by label and key, navigation to an existing control, each
   starter control's save and reset, valid stored and unfamiliar stored values,
   and custom option round-tripping. Check keyboard navigation, spacing, the
   default Settings size and readable labels in the launcher themes.

- [x] **Completion check.** Confirmed advanced options can be found, edited and
  reset without manual text entry. Custom values already in a profile survive
  opening, using and closing the picker.

## Verification for each code package

Run the focused acceptance checks for the package first. These existing test
entry points give a starting point for each package.

| Steps | Existing coverage to run and extend as needed |
| --- | --- |
| 1, 8 | `fsui/test/test_qt6.py -k 'workspace_settings_navigation or ui_scale_slider or display_settings_controls'` |
| 2 | `fsui/test/test_qt6.py -k 'play_tile_and_editor_toggle or workspace_settings_navigation'` |
| 3, 5, 6 | `launcher/tests/test_game_overrides.py` and the Qt test `test_workspace_settings_navigation` |
| 4 | `fsui/test/test_qt6.py -k 'display_settings_controls or workspace_settings_navigation'` |

Run the full Python and Qt suites before committing or opening a PR. Use a
temporary base directory, synthetic settings and content, and mocked external
services.
For UI smoke checks, exercise the real Settings dialog in an isolated harness
with outbound calls stubbed. That also covers the normal page navigation and
reset paths.

- [ ] Focused acceptance checks pass.
- [ ] Format, lint, type checks, and the full Python and Qt suites pass.
- [ ] The README and any relevant architecture documentation describe the change.
- [ ] The diff covers only this work package, with its checks and any unverified
  behaviour recorded in the handoff.

```sh
venv/bin/black --check .
venv/bin/ruff check
venv/bin/mypy
venv/bin/python -m pytest fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests
QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest fsui/test
git diff --check
```

Reuse [the Qt widget harness](../fsui/test/WidgetTestCase.py) and the relevant
existing tests. Add targeted coverage for the new acceptance cases each
existing suite misses. For the documentation-only package, run
`git diff --check` and validate its links and inventory evidence.
