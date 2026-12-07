## Summary

On a developer machine, the Python and Qt suites could show 22 failures that CI never sees. None of them was a launcher bug: two were gaps in how the tests are kept away from the developer's own setup, and one was a package missing from a local venv.

- **Local `Portable.ini` (2 failures in `launcher/netplay/tests/test_apply_document.py`).** `fsboot` checks for a `Portable.ini` before `FS_UAE_BASE_DIR`, so a git-ignored `Portable.ini` in the checkout pointed the tests at the developer's real FS-UAE folder. That changed the game identity the tests rely on. A test that changes a setting could also write it back to the real `Data/Settings.ini` at exit. The root `conftest.py` now replaces `fsboot.portable_dir` with a function that returns `None`, and keeps the real lookup on `__wrapped__` so `launcher/tests/test_portable.py` still tests it.
- **Desktop dark mode (19 failures in `fsui/test/test_qt6.py`).** Qt reads the desktop's dark mode over DBus, even with `QT_QPA_PLATFORM=offscreen`. The plain theme then got a dark palette and light icons, but the tests expect light. The root `conftest.py` now sets `DBUS_SESSION_BUS_ADDRESS=disabled:`, which matches CI, where there is no session bus. `styleHints().setColorScheme(Light)` did not override the desktop setting, so Qt has to be stopped from reading it at all.
- **`lhafile` (1 failure).** This was a local venv missing a package that is already in `Pipfile`. There is no code change for it.

The launcher itself is unchanged. Following the desktop's dark mode is how Qt's Fusion style works, and only the tests assumed a light desktop.

## Changes

- `conftest.py`: stub out `fsboot.portable_dir`, and disable the DBus session bus before any Qt application exists.
- `fsbc/tests/test_test_isolation.py`: guard tests that fail if the stub stops working or the base directory no longer comes from `FS_UAE_BASE_DIR`.

## Testing

Run locally with a `Portable.ini` still in the checkout and the desktop in dark mode:

- `black --check .`, `ruff check`, `mypy`: pass
- Python suite (`pytest fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests`): 495 passed
- `QT_QPA_PLATFORM=offscreen pytest fsui/test`: 97 passed, 274 subtests passed
- The real `Data/Settings.ini` was not modified by the runs
