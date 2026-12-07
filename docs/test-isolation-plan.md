# Plan: fix the local-only test failures

## The problem

On a developer machine the suites can show 22 failures that CI never sees:
3 in the Python suite and 19 in `fsui/test`. None of them is a launcher bug.
Two are gaps in how the tests are kept apart from the developer's own setup,
and one is a missing package.

| Failures | Cause | Fix |
| --- | --- | --- |
| 2 in `launcher/netplay/tests/test_apply_document.py` | A local `Portable.ini` in the checkout (ignored by git) wins over `FS_UAE_BASE_DIR`, because `fsboot` checks for it first. The tests then use the developer's real FS-UAE folder and its saved `config_path`, which changes the game identity the tests rely on | Test fix |
| 19 in `fsui/test/test_qt6.py` | Qt reads the desktop's dark mode over DBus, even with `QT_QPA_PLATFORM=offscreen`. The plain theme then gets a dark palette and light icons, but the tests expect light | Test fix |
| `fsgs/tests/test_archive.py::test_lha_archives_are_read` | `lhafile` is in `Pipfile` but not installed in the local venv | Install it; no code change |

How each cause was confirmed, without changing any files:

- With the `Portable.ini` lookup pointed outside the checkout, the Python
  suite passes apart from the `lhafile` test.
- With `DBUS_SESSION_BUS_ADDRESS=disabled:`, all of `fsui/test` passes on a
  dark-mode desktop.
- Qt's `styleHints().setColorScheme(Light)` did not override the desktop
  setting, so the fix has to stop Qt reading it at all.

The launcher following the desktop's dark mode is how Qt's Fusion style
works, and the icons follow the palette, so the app itself looks consistent.
Only the tests assume a light desktop, so the launcher stays as it is.

A related risk: while the tests use the real FS-UAE folder, a test that
changes a setting can write it back to the real `Data/Settings.ini` at exit
(see the comment in the root `conftest.py`). Check that file if the tests
have been run with a local `Portable.ini` in place.

## Changes

Branch `fix/test-isolation`, created from `origin/main` with `--no-track`.
Two commits and one PR. It does not depend on the logging stack.

### Commit 1: Keep the tests away from a local Portable.ini

File: root [conftest.py](/conftest.py), which already sets `FS_UAE_BASE_DIR`.

1. After setting it, replace `fsboot.portable_dir` with a function that
   returns `None`.
2. Set that function's `__wrapped__` to `fsboot.portable_dir.__wrapped__`.
   `launcher/tests/test_portable.py` uses `__wrapped__` to test the real
   lookup, so those tests keep working.
3. Comment, in plain words: a local Portable.ini would otherwise win over
   `FS_UAE_BASE_DIR` and point the tests at real data.
4. Guard test, for example `fsbc/tests/test_test_isolation.py`: assert that
   `fsboot.base_dir()` resolves to the `FS_UAE_BASE_DIR` folder, so this
   fails loudly if the isolation breaks again.

   The guard tests plant a synthetic `Portable.ini` (under `tmp_path`, with
   `fsboot.executable_dir` patched to it) and clear `portable_dir`'s cache,
   so they fail on a clean checkout too if the patch is removed. Without
   the planted file they would pass in CI either way.

   `fsui/test/test_qt_messages.py` runs a child Python that does not load
   `conftest.py`. It passes `--base-dir=<temp dir>`, which wins over a
   local `Portable.ini`, so the child cannot touch the developer's profile.

### Commit 2: Run the Qt tests in light mode whatever the desktop uses

File: the same root `conftest.py`, before any Qt application exists.

1. `os.environ["DBUS_SESSION_BUS_ADDRESS"] = "disabled:"`, with a short
   comment: Qt reads the desktop's dark mode over DBus, and the tests expect
   the default light palette.
2. This matches CI, which has no session bus.
3. If it affects a non-Qt test, move it into a new `fsui/test/conftest.py`.

### Local environment only (no commit)

Install `lhafile` into the venv the tests run in, for example:

```sh
venv-3.15/bin/python -m pip install "lhafile~=0.3.1"
```

It may need to build its C extension on a new Python. If it won't build,
report that; don't skip or change the test. Never use `pipenv`, and don't
touch `Pipfile.lock`.

## Model choice

All three are small, exact changes with no tricky logic: Haiku is enough.

## Checks

1. `black --check . && ruff check && mypy`
2. `python -m pytest fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests`:
   all pass, run with a local `Portable.ini` still in place.
3. `QT_QPA_PLATFORM=offscreen python -m pytest fsui/test`: all pass on a
   dark-mode desktop.
4. The modified time of the real `Data/Settings.ini` doesn't change across
   the runs.
5. CI is green on the PR.
