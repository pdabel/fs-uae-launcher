# Launcher startup and shutdown fixes plan

The 5 December 2026 source launch reported four startup issues and an unhandled Qt menu exception while closing. Prioritize the shutdown exception and restoring LHA support. The icon layout has been updated locally.

| Log message | Finding | Priority |
| --- | --- | --- |
| `LhaFile module import problem` | The Python 3.15.1 environment has no importable `lhafile`. The launcher only registers `.lha` support after the import succeeds. | Restore functionality first |
| Eight missing launcher icon resources | All nine launcher icon sizes now load from the preferred paths in an offscreen Qt check. | Bundle and startup verification pending |
| `No settings path specified` and `Using default ...` | The settings provider selected its built-in path and reported loading the existing file. | Reduce expected startup noise |
| Three `without remove_listener implementation` warnings | The behavior classes logged an `AttributeError` while accessing or connecting the parent's `destroyed` signal. The supplied log omits the parent types. | Confirm the affected lifecycles before changing them |
| Shutdown `AttributeError` in `AutoCloseMenu.mousePressEvent` | The handler reads an attribute that is assigned after menu construction. The exact close sequence still needs reproduction. | Fix the unhandled UI exception |

## 1. Restore LHA support in the development environment

[`fsgs/archive.py`](../fsgs/archive.py) catches the import failure and leaves `.lha` out of the supported extensions. [Pipfile](../Pipfile) already declares `lhafile~=0.3.1`, and [Pipfile.lock](../Pipfile.lock) pins 0.3.1. The [deprecation audit](deprecation-audit-plan.md) records a successful build from the hash-verified source distribution on Linux with Python 3.15.1. This review confirmed that the current venv cannot locate the module.

- Install the locked 0.3.1 release into the interpreter used to launch the app, preferably from the lockfile or using an artifact verified against its hashes. For a targeted local repair, the command is `venv-3.15/bin/python -m pip install 'lhafile==0.3.1'`. If installation fails, capture the build output and compare it with the source-build result in the audit.
- Verify the API the launcher uses with `venv-3.15/bin/python -c 'from lhafile import LhaFile'`. Run `venv-3.15/bin/python -m pytest fsgs/tests/test_archive.py::test_lha_archives_are_read` to check that the synthetic archive is actually read. Confirm the import error is gone on an isolated launch.
- If a clean environment or a packaged build also omits the dependency, fix that installation or bundling path and verify LHA reads in the resulting artifact. Update the README and [build instructions](compiling.md) if the repository setup changes.

## 2. Put the launcher icons at the preferred resource paths

[`LauncherApp`](../launcher/launcherapp.py) requests the `fs-uae-launcher` icon from the `launcher` package. [`Icon.data_for_size()`](../fsui/qt/Icon.py) checks `res/<size>x<size>/` first and then `res/<size>/`. [`Resources.stream()`](../fsbc/resources.py) warns on the first package lookup miss. The 16-pixel launcher icon already used the preferred layout. The eight other sizes were added at their preferred paths and their old copies were removed. Resized copies of `fs-uae.png` were also added to the eight new directories, with the source image retained.

- The offscreen Qt check loaded all nine launcher icon sizes without missing-resource warnings.
- Smoke-test a source launch and staged bundle to verify that both find the packaged assets.

## 3. Log normal settings path selection at debug level

[`Settings.instance()`](../fsbc/settings.py) creates a settings object without an explicit path. [`LauncherApp.load_settings()`](../launcher/launcherapp.py) loads that singleton. The provider's default is `<base>/Data/Settings.ini`, which matches the path in the supplied log.

- Replace the two warnings for default path selection with a single debug message. Keep the selected path, precedence, and write-back to `settings.path` so subsequent saves use the same file.
- Use temporary INI files to verify default and explicit paths, precedence, and load/save behavior. Confirm that an existing default file loads without either startup warning and that the existing missing-file and read-error diagnostics still surface.

## 4. Verify the listener lifecycle and fix the affected callers

[`SettingsBehavior`](../launcher/ui/behaviors/settingsbehavior.py) and [`ConfigBehavior`](../launcher/ui/behaviors/configbehavior.py) register listeners and try to connect removal to the parent's `destroyed` signal. Both behaviors hold a weak reference to the parent. The [signal registry](../fsbc/signal.py) also holds weak references to bound listener instances, so the startup messages alone do not establish a leak. Some callers use plain [`fsui.Group`](../fsui/common/group.py) objects, which are candidates for the warnings.

- Reproduce with synthetic settings and record the parent type and constructor for each warning. Check whether each parent lacks a destruction signal or whether connecting to it raised `AttributeError`.
- For a plain group, verify that the behavior lives with its owner and that delivery to a collected group stops safely. If the group can be removed while still referenced, tie cleanup to the actual owning widget or disposal path. For a Qt-backed caller, fix or use its existing destruction hook and verify explicit listener removal when the widget is destroyed.
- Exercise initial value delivery, updates while alive, and repeated creation and disposal. After disposal, publish the relevant settings and config events and verify there are no stale or duplicate callbacks. Use the confirmed lifecycle to decide when an absent `destroyed` signal warrants a warning.

## 5. Remove the unsafe popup mouse handler

The shutdown traceback stops at `self._parent()` in [`AutoCloseMenu.mousePressEvent()`](../fsui/qt/Menu.py). The menu constructor leaves `_parent` unset until `Menu.set_parent()` runs. A missing attribute fits the logged exception at that line. An expired weak reference would return `None` and could fail later at `parent.widget()`. The trace does not identify the specific popup or establish the order of events during shutdown.

- Reproduce the reported close sequence and identify the popup involved. The [launcher main menu](../launcher/ui/launcherwindow.py) is a candidate because it uses `PopupMenu`. Check whether the failure requires an open popup, a click on its opener, or a mouse event during window teardown.
- Remove the `AutoCloseMenu.mousePressEvent()` override if reproduction confirms default Qt behavior is sufficient. Its hit-test currently ends in `pass` and the handler always delegates to Qt if it reaches the end. Check uses of `PopupMenu` and the parent references before removing any associated wiring.
- Add an offscreen regression check for mouse input on a popup created without an assigned opener. In an isolated launcher session, also verify action selection, outside-click dismissal, clicking the opener again, and closing the main window with a popup open. The close sequence should produce no unhandled exception and the popup should dismiss normally.

## Implementation and verification

Treat the venv repair as local setup. If repository changes are needed, use separate commits for dependency setup, icon resources, settings logging, listener lifecycle, and popup handling as applicable. Update the README and relevant docs alongside code changes.

Run the repository's format, lint, type, and Python checks for code changes, plus the offscreen Qt suite for the icon, lifecycle, and popup work. For the final startup and shutdown check, use a disposable launcher data directory with synthetic settings and isolate the process from external services. Verify that the launcher opens, uses the expected settings, has its application icon, and reads a synthetic LHA archive. Close the launcher with the main popup open and check the log for the reported exception. Full startup, shutdown, and regression checks remain to be run during implementation.
