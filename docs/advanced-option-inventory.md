# Advanced option inventory

Step 7 of the [advanced settings plan](advanced-settings-implementation-plan.md).
It records where each FS-UAE 3 option lives in the launcher, what is known
about it, and what the first Advanced picker (step 8) may offer. Choose the
next batch from this file without repeating the audit.

## How it was built

| Source | Used for |
| --- | --- |
| [FS-UAE 3 option index](https://fs-uae.net/docs/3/options/) | The list of documented keys: about 207 FS-UAE options once the numbered `floppy_image_N`, `cdrom_image_N` and `hard_drive_N` families are counted once each, 105 low-level `uae_*` options and 50 launcher options |
| `https://fs-uae.net/docs/3/options/<key>/` | Defaults, ranges and value formats, cited as **doc** below |
| [fsgs/option.py](../fsgs/option.py) | 536 `Option` constants |
| [launcher/option.py](../launcher/option.py) | 233 metadata entries (label, type, default, bounds); 201 pass `OptionUI.has_value_control` |
| `launcher/settings/`, `launcher/panels/`, `workspace/` | Which keys a control already edits, found by searching for both `Option.X` and the literal key |
| [fsgs/amiga/configwriter.py](../fsgs/amiga/configwriter.py), [launcherapp.py](../launcher/launcherapp.py) | Whether a saved global key reaches the emulator |
| FS-UAE 3.1.66 source, `libfsemu/src/emu/render.c` and `video_options.c` | Screenshot and scanline behaviour (steps 5 and 6) |

The index page says its low-level list "is not exhaustive", and its video and
audio pages are listed under "Needs update". Treat the doc pages as
evidence for the value format, not proof that 3.1.66 reads a key. The
screenshot, scanline and section 2 picker keys were checked against source.

Findings that hold for every key:

- A global value saved in `Settings.ini` reaches the emulator. `prepare_config()`
  copies all launcher settings, a per-game override is applied on top, and
  `ConfigWriter` writes every key that is not on `CONFIG_KEY_BLACKLIST`. An
  empty value is not written.
- `LauncherSettings.default_settings` hides a key from the Advanced page's
  Custom options list and from Display Quick Settings. None of the starter keys below is in
  it.
- `Settings.ini` is written when the launcher exits, not on each change.

## Destinations

| Code | Meaning |
| --- | --- |
| **Page** | A global control on a Settings page (named) |
| **Game** | Edited per game in the configuration panels (`launcher/panels/`) |
| **Quick** | Offered through Optional display controls (step 4) |
| **Picker** | Candidate for the Advanced page (step 8), which shows only options with no other Settings control |
| **Text** | No control yet. A saved value is listed read-only under Custom options on the Advanced page until it has metadata and a reason to move |
| **Skip** | Not offered: launcher-internal, deprecated or unsupported |

## 1. Keys with a dedicated owner

These already have one control. The Advanced page must not show a second
editable copy (step 1 protection).

| Keys | Label | Owner | Scope | Evidence and notes |
| --- | --- | --- | --- | --- |
| `fullscreen`, `fullscreen_mode`, `keep_aspect`, `monitor`, `video_sync`, `zoom`, `scale`, `stretch`, `bezel` | Video, Display panel | Page: Video; Game: Display panel | Global default plus per-game | Existing. `fullscreen_mode` is also in Advanced Video |
| `scanlines`, `rtg_scanlines` | Render scan lines | Page: Video → Scaling & Filters | Global; Quick | Existing |
| `scanlines_dark`, `scanlines_light` | Scanline darkness, Other-line lightness | Page: Video → Scaling & Filters | Global; per-game override honoured | Step 5. 0–100 percent, clamped (`video_options.c` at v3.1.66). Defaults 10 and 5 from the **doc** pages; the C initialisers were not read |
| `smoothing`, `window_border` | Smoothing, Show window border | Quick | Per game | Step 4 picker list. See section 5 for `window_border` |
| `fsaa`, `texture_filter`, `texture_format`, `video_format`, `video_sync_method`, `low_latency_vsync` | Advanced Video | Page: Advanced Video | Global | Existing. `g_sync` is a launcher key, see section 7 |
| `volume`, `stereo_separation`, `audio_frequency`, `audio_buffer_target_size`, `floppy_drive_volume`, `floppy_drive_volume_empty` | Audio | Page: Audio | Global | Existing. The **doc** page for `audio_buffer_target_size` gives 40 ms and 1–100 |
| `keyboard_key_backslash`, `keyboard_key_equals`, `keyboard_key_insert`, `keyboard_key_less`, `keyboard_key_ralt`, `modifier_key`, `full_keyboard`, `raw_input`, `swap_ctrl_keys`, `keyboard_input_grab` | Keyboard | Page: Keyboard | Global | Step 3 and existing. `modifier_key`: `key_lsuper` (macOS) or `key_lalt`, per the **doc** |
| `automatic_input_grab`, `initial_input_grab`, `middle_click_ungrab`, `mouse_speed`, `joystick_port_0_autoswitch` | Mouse | Page: Mouse | Global | Existing |
| `screenshots_output_dir`, `screenshots_output_mask` | Screenshots | Page: FS-UAE | Global | Step 6. Source: `render.c` `update_texture()`. No folder means the desktop; an unset mask means 7; mask 0 writes no file but still reports "Saved screenshot", so the page never saves it |
| `game_mode`, `governor_warning`, `log_autoscale`, `log_input` | FS-UAE page | Page: FS-UAE | Global | Existing |
| `whdload_quit_key` | WHDLoad | Page: WHDLoad | Global | Existing |
| `netplay_tag` | Net Play | Page: Net Play | Global | Existing; launcher key |
| `language` | Language | Page: Language | Global | Existing |
| `launcher_show_editor`, `quick_settings_options` | Launcher | Page: FS-UAE Launcher; Page: Video | Global, never written to the emulator config | Steps 2 and 4. On the config blacklist |
| `accelerator`, `accelerator_memory`, `blizzard_scsi_kit`, `bsdsocket_library`, `chip_memory`, `cpu`, `dongle_type`, `fast_memory`, `floppy_drive_speed`, `freezer_cartridge`, `graphics_card`, `graphics_memory`, `jit_compiler`, `motherboard_ram`, `network_card`, `slow_memory`, `sound_card`, `zorro_iii_memory`, `cdrom_drive_0_delay`, `kickstart_file`, `kickstart_ext_file` | Hardware, ROM and RAM | Game: configuration panels | Per game | Existing. Setting one globally in Advanced applies to every game, so keep these out of the picker |

## 2. Candidate Advanced picker keys

Documented, with launcher metadata, no owner. The destination column is the
proposal.

| Key | Label (metadata) | Type, default, bounds | Destination | Evidence and limits |
| --- | --- | --- | --- | --- |
| `warp_mode` | Start in warp mode | boolean, 0 | **Picker** (starter) | **doc**: boolean, default 0, "Start FS-UAE in warp mode" |
| `effect` | Effect | choice `0`, `2x`, `hq2x`, `scale2x`, `crt`; default `2x` | **Skip** (was a starter; removed) | **doc**: same five values, default `2x`. FS-UAE 3 never reads it: the key is not in the 3.1.66 source or the 3.2.35 binary. `GameDriver` uses it for other emulators. A saved value shows under Custom options. `shader` is the key FS-UAE reads |
| `cpu_idle` | Relax host CPU at fastest-possible CPU speed | integer 0–10, default 2 | **Picker** (starter) | **doc**: 0–10; "for exact or approximate CPU speeds, cpu_idle is not used"; the fastest-possible default is 2. Step 8 changed the metadata default from empty to `2` so the control renders |
| `crop` | Crop | choice `0`, `1`, `border`; default `1` | **Skip** | **doc** only. 3.1.66 never reads it: `crop` appears only as a screenshot file suffix (`render.c`) |
| `border` | Border | choice `1`, `0`, `large`; default `1` | **Skip** | **doc** only. 3.1.66 never reads it; `GameDriver` uses it for other emulators |
| `cheats` | Cheats | boolean, 0 | **Skip** | **doc** only. 3.1.66 never reads it |
| `log_flush` | Flush log after each log line | boolean, 0 | **Picker** (second batch) | `libfsemu/src/log.c`; off unless `1`. **doc**: "may affect performance" |
| `log_bsdsocket` | Log bsdsocket.library calls | boolean, 0 | **Picker** (second batch) | `src/fs-uae/main.c` `configure_logging()` |
| `menu_auto_pause` | Pause emulation while the menu is open | boolean, 0 | **Picker** (second batch) | `libfsemu/src/emu/menu.c` `enter_menu()` |
| `notification_duration` | On-screen message duration (ms) | integer 0–60000, default 10000 | **Picker** (second batch) | `libfsemu/src/emu/hud.c`; clamped. Warnings keep the default |
| `fade_in_duration` | Fullscreen fade-in at start (ms) | integer 0–10000, default 500 | **Picker** (second batch) | `libfsemu/src/emu/render.c`; clamped, 0 in a window |
| `fade_out_duration` | Fullscreen fade-out at exit (ms) | integer 0–10000, default 125 | **Picker** (second batch) | Same file, `handle_quit_sequence()`. An Arcade launch sets 500 when it is unset (`fsuaeamigadriver.py`) |
| `window_resizable` | Allow resizing the emulator window | boolean, 1 | **Picker** (second batch) | `libfsemu/src/ml/sdl.c` |
| `save_state_compression` | Compress save states | boolean, 1 | **Picker** (second batch) | `src/fs-uae/main.c`; off only for `0` |
| `clipboard_sharing` | (no metadata) | boolean, 0 | **Text** | `src/fs-uae/main.c`. Each netplay player has a different host clipboard, so a global value may desync games. Needs a netplay guard first |
| `window_hidden`, `window_minimized` | Window is hidden / minimized on startup | boolean, 0 | **Text** | `sdl.c` calls them "special flags for command line usage". A global value would start every game out of sight |
| `audio_buffer_target_bytes` | Audio buffer target size (bytes) | integer 1024–32768, 8192 | **Skip** | **doc**: deprecated since 2.3.14 in favour of `audio_buffer_target_size`, which has a Page |
| `load_state` | Load state by number | integer 1–9, empty default | **Skip** as a global default | Loads one slot on startup; a global value would load it for every game |
| `uaem_write_flags` | Write .uaem metadata files | flags, 1 | **Text** | **doc**: marked FIXME and "can affect net play"; `flags` has no control |

## 3. Documented, no launcher metadata

These are documented but have no entry in `launcher/option.py`, so they cannot
get a control until metadata exists. All stay in **Text** for now.

| Group | Keys | Destination | Notes |
| --- | --- | --- | --- |
| Media slots | `floppy_image_N`, `cdrom_image_N`, `floppy_drive_N`, `floppy_drive_N_sounds`, `cdrom_drive_0`, `cdrom_drive_count`, `floppy_drive_count`, `hard_drive_N` and its `_controller`, `_device`, `_file_system`, `_label`, `_priority`, `_read_only`, `_type` | **Game** | Edited by the floppy, CD and hard-drive panels. Never a global default |
| Serial port | `serial_port` | **Game** | Edited by **Serial Port** in the configuration's Advanced panel; see [Serial port](architecture.md#serial-port) |
| Joystick ports | `joystick_port_N`, `_autofire`, `_mode` | **Game** / Page: Controllers | `joystick_port_0_autoswitch` is on the Mouse page |
| Window geometry | `window_x`, `window_y`, `window_width`, `window_height`, `fullscreen_width`, `fullscreen_height`, `align_x`, `align_y`, `scale_x`, `scale_y`, `viewport`, `rtg_viewport`, `always_on_top` | Text | The **doc** lists `always_on_top` as unsupported. Window placement belongs to the compositor |
| Theme and menu | `theme`, `theme_*`, `cursor`, `sub_title`, `title` | Text | |
| Folders | `base_dir`, `cdroms_dir`, `controllers_dir`, `flash_memory_dir`, `floppies_dir`, `floppy_overlays_dir`, `hard_drives_dir`, `kickstarts_dir`, `logs_dir`, `save_states_dir`, `state_dir`, `state_dir_name` | **Skip** | Managed by Portable.ini and the launcher's data folder. Setting them in Advanced can conflict with that |
| Netplay | `netplay_server`, `netplay_port`, `netplay_password` | **Skip** | Set by the Net Play tab and `launcherapp.py`; outside these packages |
| Emulation | `accuracy`, `fpu`, `jit_memory`, `deterministic`, `cdfs`, `multiple_mice`, `fake_joysticks`, `mouse_integration`, `line_doubling`, `low_resolution`, `ntsc_mode`, `shader`, `uaenative_library`, `uaelog`, `writable_floppy_images`, `save_states`, `grab_input`, `input_grab`, `console_debugger`, `disable_aspect_correction`, `shared_volume`, `tape_drive_0`, `screenshots_output_prefix`, `localization`, `model`, `amiga_model` | **Game** or Text | Hardware and emulation options belong in the per-game editor (plan rules). `screenshots_output_prefix` is set per launch by `LaunchHandler.prepare_extra_settings()` |
| Misc | `accelerator_rom`, `cpuboard_flash_*`, `graphics_card_rom`, `fmv_rom`, `end_config`, `sync`, `assume_refresh_rate` | Text | ROM and expansion files, or set by the launcher |

## 4. Keys with metadata but no control

Metadata exists but no page renders it. 32 entries are rejected by
`OptionUI.has_value_control` (step 4), because their type is empty, a float or
double, an integer without bounds, or a choice without values. Examples:
`force_aspect` (double), `frame_time`,
`min_first_line_pal`, `min_first_line_ntsc`, `relative_paths`,
`expect_version` (no type), `uae_cpu_throttle`, `uae_cpu_frequency`
(integer without bounds), `uae_z3mapping`, `joystick_port_0_mode`.

Proposed follow-up: add a type and bounds from the **doc** page for each one
that is worth a control. Until then they stay in **Text**.

The 105 documented `uae_*` options are low-level, per-game hardware settings.
22 have metadata and 9 of those render. They stay out of the picker: apply
them per game. `uae_cpu_multiplier` and `uae_cpu_throttle` are marked FIXME in
the docs.

## 5. Starter set for step 8

| Key | Control | Why it is in | Launch path evidence |
| --- | --- | --- | --- |
| `warp_mode` | boolean | Exercises the boolean control | In metadata; not blacklisted, not in `default_settings`, not overridden in `LaunchHandler` |
| `effect` | choice | Exercised the choice control; since removed | The Amiga path passes the value through, but FS-UAE 3 ignores it (section 2) |
| `cpu_idle` | bounded integer | Exercises the integer control | Same. Its metadata default was set to `2` in step 8 |

No documented global option has the `string` type in the metadata. The string
control stays untested in the picker until one is typed. Candidate: give
`expect_version` a string type, then decide whether a global default makes
sense.

`window_border` is not in the picker because Optional display controls
already offers it. Its interaction with Arcade: `FSUAEAmigaDriver` sets
`window_border = 0` only when fullscreen and `Settings.instance()["__arcade"]`
is set ([fsuaeamigadriver.py:92-95](../fsgs/amiga/fsuaeamigadriver.py#L92-L95)).
Keys beginning with `__` are ignored when loading `Settings.ini`
([settings.py](../fsbc/settings.py)), and nothing in this repository sets
`__arcade`. The launcher's own launch path, `LaunchHandler`, does not read it.
So a saved `window_border` applies to every launch from the launcher and is
overridden only for launches that arrive through FS-UAE Arcade. Describe it as
a window preference that Arcade can override.

## 6. Launcher options in the doc index

The index lists 50 "FS-UAE Launcher options", such as `amiga_database`,
`database_server`, `launcher_theme`, `platform`, `quick_settings`,
`search_path` and `whdload_boot_dir`. They are launcher keys and are not valid
FS-UAE config keys. They stay on their own pages or in **Text**. The 120
launcher metadata keys that no doc list names are mostly platform and database
settings (`dos_*`, `nes_*`, `psx_*`, `mednafen_*`, `arcade_*`) for other
emulators, plus launcher internals. None is a candidate for this picker.

## 7. Open questions

| Question | Evidence | Proposed follow-up |
| --- | --- | --- |
| What does an explicit `0` do for `scanlines_dark` and `scanlines_light`? | Clamped 0–100 in `video_options.c`; the C initialiser defaults were not read | Treat 10 and 5 as documented defaults |
| Should `cpu_idle` default to `2`? | **doc**: 2 only applies to fastest-possible mode | Done in step 8; the label already names that mode |
| `g_sync` and `keyboard_key_ralt` have metadata but are not in the option index | Documented on the G-Sync and keyboard mapping pages instead | Leave with their current owners |
| What are `max_floppy_drives`, `max_floppy_images`, `max_cdrom_drives`, `max_cdrom_images`, `max_hard_drives` and `mode` in an old profile? | Saved by the Sync Config dialog removed in #97. Nothing in the launcher, the 3.1.66 source or the 3.2.35 binary reads the `max_*` keys, and 3.1.66 reads no `mode` | Do not add controls. They are in `LauncherSettings.old_keys`, so the launcher clears them at startup |
