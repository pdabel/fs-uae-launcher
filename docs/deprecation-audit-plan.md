# Deprecation audit for issue #190

| | |
| --- | --- |
| Issue | [#190 · Audit any deprecation warnings](https://github.com/pdabel/fs-uae-launcher/issues/190) asks whether the project uses deprecated libraries, functions, or classes. |
| Status | Audit complete. Remediation in progress: see [Resume here](#resume-here). |
| Audit date | 2026-12-05 |
| Source reviewed | `7c9c996e` on `fix/logging-crash-handler`. The first draft reviewed `a3918048` on `fix-build-version-tag`. |

## Resume here

| | |
| --- | --- |
| **Next action** | Get the three stacked PRs through CI and review, starting with [PR #242](https://github.com/pdabel/fs-uae-launcher/pull/242). Check step 8 on a Mac. Then step 11. |
| **Branch** | A stack, merged from the bottom up: `fix/deprecations-190` (steps 1-7, 10, R1, R2; #242), `fix/go-toolchain-190` (step 9), `fix/notarytool-190` (step 8). |
| **Uncommitted work** | None |
| **Last session** | 2026-12-10: steps 1-10, R1 and R2 done and reviewed; gate and Go checks pass (516 Python tests, 102 Qt). |

To resume, tell Claude: *"Continue issue #190 from `docs/deprecation-audit-plan.md`."*

### Progress

Status is one of: To do, In progress, Awaiting commit, Done, Blocked, Deferred.

| Step | Work | Model | Needs | Status | Commit |
| --- | --- | --- | --- | --- | --- |
| 1 | Replace `cElementTree` | Haiku | | Done | "Replace the deprecated cElementTree import" |
| 2 | Replace `QCheckBox.stateChanged` | Sonnet | | Done | "Replace the deprecated checkbox signal" |
| 3 | Modernise `typing` aliases, enable the Ruff rules | Haiku | Step 1 | Done | "Replace the deprecated typing aliases" |
| 4 | Move the ADF and HDF creators off `Button.clicked` | Sonnet | | Done | "Use Button.activated in the disk creators" |
| 5 | Remove the unused project-owned shims | Sonnet | Step 4 | Done | "Remove the unused deprecated aliases" |
| 6 | Settle the widget and listener aliases | Haiku | Decision A | Done | "Keep the widget and listener aliases in use" |
| 7 | Remove the broken TorrentZip mode | Haiku | Decision B; step 3 | Done | "Remove the broken TorrentZip mode" |
| 8 | Migrate notarization to `notarytool` | Sonnet | Decision C; step 3 | Done; Mac check to do | "Notarize with notarytool" |
| 9 | Use a supported Go toolchain everywhere | Sonnet | Decision D | Done | "Build the netplay server with Go 1.27" |
| 10 | Make the workflows' apt commands consistent | Haiku | | Done | "Make the workflows' apt commands consistent" |
| R1 | Review fix: the `deterministic` command | Haiku | Decision F | Done | "Remove the unused deterministic zip command" |
| R2 | Review fix: declare the Qt 6.7 minimum | Haiku | | Done | "Declare the Qt 6.7 minimum" |
| 11 | Record the deferred items as issues | Opus | User approval | To do | |
| 12 | Final audit and close-out | Opus | Steps 1-11, R1, R2 | To do | |

### Decisions needed

A-D do not block steps 1-5.

| | Question | Recommendation | Answer |
| --- | --- | --- | --- |
| A | Migrate the widget aliases and `LauncherConfig` listener helpers, or keep them? | Keep those with callers and drop their "deprecated" comments: about 80 `enable`/`disable` calls and 42 listener calls gain nothing from a rename. Delete those with no callers. | Agreed 2026-12-09 |
| B | Fix `--torrentzip`, or remove it? | Remove. It crashes today and nothing in the tree uses it. | Agreed 2026-12-09 |
| C | Which notarization credentials? | A `notarytool` keychain profile. The release maintainer must confirm, and someone needs a Mac to check the result. | Recommendation taken 2026-12-10; maintainer still to confirm |
| D | Which Go release to build with? | The newest supported release, currently Go 1.27 in the Dockerfile. Keep `go 1.22` as the module minimum. | Recommendation taken 2026-12-10 |
| E | One branch, or a stack? | One branch and PR for steps 1-7 and 10. Separate branches from `main` for steps 8 and 9, which wait on a Mac check and CI. | Agreed 2026-12-09. Changed 2026-12-10: steps 9 and 8 are PRs stacked on #242, in that order. |
| F | Remove the `deterministic` command in `fspy/zipfile.py`, or repair it? (R1) | Remove. Nothing in the tree calls it, and removal settles two of the three review findings. | Agreed 2026-12-10 |

## How each step runs

1. **Brief.** The lead (Opus) sets the step to In progress above, then starts
   one `general-purpose` agent with the model in the table. The prompt is the
   step's section plus *Rules for the worker*. Steps run one at a time.
2. **Work.** The worker edits and tests, then reports. It does not commit.
3. **Review.** The lead reads the whole diff and runs the gate itself. If the
   work is wrong, the worker gets one correction. If it is still wrong, move
   up a model (Haiku, Sonnet, Opus) and note that in the step.
4. **Record.** The lead updates *Resume here* and *Progress*.
5. **Pause.** The lead summarises the step and asks: **commit and continue,
   commit and stop for the day, or leave uncommitted?** Never start the next
   step, commit, push or open a PR without an answer.

Each step is one commit that passes the gate, and includes its update to this
document.

### Rules for the worker

- Read `AGENTS.md` and every file you will change first.
- Change only what the step lists. If something else looks wrong, report it.
- Find code by symbol name. Line numbers in this document drift.
- Search for remaining callers before you delete anything. If you find one the
  step does not mention, stop and report it.
- Do not invent APIs. If you cannot confirm one exists, stop and report it.
- Do not commit, push, edit this document, touch `Pipfile.lock`, or use
  `pipenv run`.
- Delete only files you created. Never delete the scratchpad directory.
- Run app code only through pytest, whose `conftest.py` isolates it. For any
  other script, set `FS_UAE_BASE_DIR` to a new temporary folder, and never
  override `XDG_CONFIG_HOME` alone: that created `~/FS-UAE` on 2026-12-09, which
  hid the user's real settings.
- Tests use synthetic data, mocks and loopback only.
- Use descriptive names, and comment only what is not obvious.
- Report the files changed, the gate output, and anything you were unsure of.

### The gate

Always run the whole gate with both `venv-3.12` and `venv-3.15`, and never
with `venv`. A step passes only when both do.

```sh
for environment in venv-3.12 venv-3.15; do
  python=$environment/bin/python
  echo "== $environment"
  $python -m black --check . || break
  $python -m ruff check || break
  $python -m mypy || break
  $python -m pytest -q fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests || break
  QT_QPA_PLATFORM=offscreen $python -m pytest -q fsui/test || break
done
make -C fsnp-server check    # step 9 only
```

Baseline on 2026-12-09, the same on both: all clean, 499 Python tests, 97 Qt
tests (274 subtests). Go checks pass. Counts may rise but must not fall,
except where a step removes a test. One 3.12 Qt run also printed
`AttributeError: Slot 'Dashboard::' not found.` but passed.

Both environments were synced to `Pipfile.lock` on 2026-12-09 (Ruff 0.17.6).

## Steps

### Step 1: Replace `cElementTree` (Haiku)

**Files:** `fsgs/ogd/GameDatabaseSynchronizer.py`, new
`fsgs/tests/test_game_database_synchronizer.py`

1. Change the import to `import xml.etree.ElementTree as ElementTree`.
2. Read `write_dat_file`. It *writes* XML; nothing here parses it.
3. Add a test that calls `write_dat_file` with fake context and database
   objects, writes under `tmp_path`, and parses the result to check the header
   and one game with one ROM. Make no HTTP calls.

**Done when:** the gate passes and `git grep cElementTree -- '*.py'` is empty.

### Step 2: Replace `QCheckBox.stateChanged` (Sonnet)

**Files:** `fsui/qt/CheckBox.py`, `fsui/test/test_qt6.py`

1. Connect `checkStateChanged` instead of `stateChanged`. Keep the slot
   argument-free, and keep connecting after the initial `setChecked`, so
   construction stays silent.
2. Add Qt tests: a user click and `check()` each emit `changed` once;
   constructing with `check=True` emits nothing; nothing is emitted while
   `changed.inhibit` is set. See `SignalWrapper` in `fsui/qt/signal.py`.
3. End the test with `run_dialog()`, as the neighbouring tests do.

**Done when:** the gate passes and `git grep stateChanged -- '*.py'` is empty.

### Step 3: Modernise `typing` aliases (Haiku)

**Files:** the 15 modules Ruff lists, and `pyproject.toml`

1. Run `venv-3.12/bin/python -m ruff check --select UP006,UP035 --fix`.
2. Fix what remains by hand: delete unused `typing` imports, import `Callable`
   and `Iterator` from `collections.abc`, and in `fsgs/amiga/whdload.py`
   use `collections.defaultdict`. Leave `Optional` and `Any` alone.
3. In `pyproject.toml`, add `UP006`, `UP023` and `UP035` to Ruff's `select`,
   and update the comment above it.
4. Run `venv-3.12/bin/python -m black .`.

**Do not** change any runtime behaviour: this is annotations and imports only.

**Done when:** the gate passes with the new rules enabled.

### Step 4: Move the ADF and HDF creators off `Button.clicked` (Sonnet)

The audit missed these callers. Deleting the shim first would break both
windows as they open.

**Files:** `workspace/apps/adf_creator_app.py`,
`workspace/apps/hdf_creator_app.py`, `fsui/test/test_qt6.py`

1. Change the three `.clicked.connect` calls (one ADF, two HDF) to
   `.activated.connect`.
2. Add Qt tests that open each window and click Browse (and Create for HDF),
   with the handlers patched so no file dialog opens and no file is written.

**Done when:** the gate passes, and any `.clicked` left outside `fsui/qt` is
on a real Qt button.

### Step 5: Remove the unused project-owned shims (Sonnet)

Remove each of these, and any import left unused:

| File | Remove | First |
| --- | --- | --- |
| `fsgs/drivers/gamedriver.py` | `GameDriver`'s `args`, `config`, `env`, `fsgs`, `set_env`, `add_arg`, `create_temp_dir`, `create_temp_file` | Keep the `args` and `env` attributes set near the end of the file; they belong to another class |
| `fsgs/saves.py` | `SaveHandler.fsgs` | |
| `fsui/qt/Button.py`, `fsui/qt/ImageButton.py` | `clicked` | Step 4 is done |
| `fsbc/application.py` | `get`, `get_instance` | `fsbc/resources.py` uses `Application.instance()`. `Database` and `FileDatabase` have their own `get_instance`: leave those |
| `fsgs/BaseDatabase.py` | `create_cursor` | Its two callers use `self.cursor()` |
| `fsui/qt/qt.py` | `DesktopScreens`, `QtBaseApplication.desktop` | `test_screen_enumeration` drops the shim but still checks the screens and `fsui.get_screen_size()`. Keep `QtBaseApplication` |
| `launcher/server/Server.py` | `Server.kill` | Keep `process.kill()` in `stop()`. Correct the "deprecated alias" mention in `docs/netplay-go-server-design.md` |
| `fsbuild/system.sh` | `SYSTEM` | Keep `SYSTEM_OS` |

In `fsui/test/test_qt6.py`, also change the one `QEvent.DeferredDelete` to
`QEvent.Type.DeferredDelete`.

`launcher/launcherapp.py` does load outside Python plugins, but
[dead-code-cleanup.md](dead-code-cleanup.md) records the decision of
2026-10-27 to treat this code as internal, so plugins do not block removal.

**Done when:** the gate passes, and
`git grep -n 'DeprecationWarning' -- '*.py'` shows no shims.

### Step 6: Settle the widget and listener aliases (Haiku)

Follow decision A. As recommended:

1. `launcher/launcher_config.py`: drop the `# deprecated` comments on
   `add_listener` and `remove_listener`.
2. `fsui/qt/window.py`: delete `maximized`, `set_icon_from_path` and
   `get_title`. `fsui/qt/widget.py`: delete `visible`. Search again first,
   including `getattr` and tests.
3. Drop `# DEPRECATED` from the methods that stay in `widget.py`,
   `widget_mixin.py` and `window.py`. Change no method bodies.

**Done when:** the gate passes and
`git grep -nE '# (DEPRECATED|deprecated)$' -- '*.py'` is empty.

### Step 7: Remove the broken TorrentZip mode (Haiku)

Follow decision B. As recommended, in `fspy/zipfile.py`:

1. Remove `_get_compressor`, every `torrentzip` parameter and branch, the
   `--torrentzip` option, and the unused `zlib` import.
2. Keep the `deterministic` command and `--fix-pyc-timestamps`. Close both
   archives with context managers.
3. Add a test in `fspy/tests/test_zipfile.py`: archiving the same input twice
   gives identical bytes, and the entries read back correctly.

`ZipFile`, which `fsgs/archive.py` uses, must not change. If decision B is
"fix", rewrite this step first: the CRC code also reads the fourth size byte
with the wrong power and does not zero-pad the checksum.

**Done when:** the gate passes and
`git grep -niE 'torrentzip|_get_compressor' -- '*.py'` is empty.

### Step 8: Migrate notarization to `notarytool` (Sonnet)

Needs decision C. **Files:** `fsbuild/__init__.py`, `fsbuild/notarize`, new
`fsbuild/tests/test_notarize.py`, `docs/compiling.md`

1. Read Apple's TN3147 (linked in the audit) and confirm every flag there.
2. Replace `notarizeApp` and `checkNotarizationResult` with one function that
   runs `xcrun notarytool submit <path> --wait` as an argument list, with
   structured output and the agreed credentials.
3. On rejection, or no readable result, raise an error containing the
   submission ID. Never print credentials.
4. Use it from both callers. Staple only after acceptance, and keep the
   `.framework` early exit.
5. Mock the command in tests: accepted, rejected, command failure. Assert that
   stapling happens only when accepted.
6. Document the credential setup in `docs/compiling.md`.

**Do not** submit anything to Apple. **Still to do on a Mac:** check the flags
with `xcrun notarytool submit --help`, and confirm from a real submission that
the JSON has `id` and `status` keys, which Apple's documentation does not say.
Record that here when done.

**Done when:** the gate passes and `git grep altool -- fsbuild` is empty.

### Step 9: Use a supported Go toolchain everywhere (Sonnet)

Needs decision D. **Files:** `fsnp-server/go.mod`, `fsnp-server/Makefile`,
`fsnp-server/Dockerfile`, `.github/workflows/`, `docs/compiling.md`

1. Confirm the supported releases at <https://go.dev/doc/devel/release>.
2. Add a `toolchain` line to `go.mod`, and keep `go 1.22`. Confirm that the
   pinned `setup-go` reads it; both macOS workflows use `go-version-file`.
3. Match `GO_VERSION` in the Makefile and the Dockerfile's base image.
4. Check that the Linux workflows, which use the runner's Go, pick it up, and
   update the comment in `netplay-server.yml` if it goes stale.
5. Load the `fsl-ci-packaging` skill. Leave the build flags alone, and add no
   `require` lines.

With a `toolchain` line, an older local Go (1.26.8 here) downloads the newer
one. Report it if any offline packaging build would break.

**Done when:** `make -C fsnp-server check` and the gate pass. Docker is not
usable on this machine, so the image and macOS builds are checked in CI.

### Step 10: Make the workflows' apt commands consistent (Haiku)

**Files:** `.github/workflows/linux.yml`, `.github/workflows/linux-test.yml`

Change the three `sudo apt install` commands to `sudo apt-get install -y`.
Change nothing else.

**Done when:** `git grep -n 'apt install' -- .github/workflows` is empty.

### PR #242 review fixes (R1, R2)

The [review](https://github.com/pdabel/fs-uae-launcher/pull/242#pullrequestreview-6287951141)
of `639ab1f3` has three findings. Each was checked on 2026-12-10, and findings
1 and 2 on both Python versions:

| # | Finding | Verdict | Fix |
| --- | --- | --- | --- |
| 1 | `--torrentzip` is now taken as a file name (blocking) | **Valid, fix before merging.** Step 7 caused it: the command used to crash, and now exits 0 and can overwrite a file called `--torrentzip`. Few people could hit it. | R1 |
| 2 | The `.pyc` test is wrong | **Valid, fix in this PR.** Since PEP 552, bytes 4-7 are flags and the timestamp is in bytes 8-11, so `--fix-pyc-timestamps` does not work, and damages hash-based headers. The bug is older than this PR, but step 7 added a test and a comment that assert it. | R1 |
| 3 | `checkStateChanged` needs Qt 6.7 | **Valid, low risk.** Pipenv is safe, but the README, `debian/control` and the RPM spec set no minimum. Declare it; a fallback would bring the deprecated signal back. | R2 |

Each fix is a new commit on `fix/deprecations-190`, so there is no force-push.
Afterwards, with approval, push, update the PR description, and reply to the
review.

#### R1: Settle the `deterministic` command (Haiku)

Needs decision F. **Files:** `fspy/zipfile.py`, `fspy/tests/test_zipfile.py`

If removing (recommended):

1. Confirm again that nothing calls `create_deterministic_archive`,
   `convert_deterministic_archive` or `fspy.zipfile.main`.
2. Delete those three, the `__main__` block, and any import left unused.
   `ZipFile`, which `fsgs/archive.py` uses, must not change.
3. Delete the tests step 7 added, and their helpers. Keep the older `ZipFile`
   tests.

The old command line would then do nothing and exit 0, but touch no files.

If repairing (use Sonnet):

1. Parse the options with `argparse` (`allow_abbrev=False`) before opening any
   file, so an unknown option exits nonzero.
2. Test that `--torrentzip`, with and without a destination, exits nonzero,
   leaves the source and an existing `--torrentzip` file unchanged, and
   creates nothing.
3. For `--fix-pyc-timestamps`, zero bytes 8-11 only when the flags (bytes 4-7)
   are all zero. Leave hash-based files alone.
4. Replace the made-up `.pyc` data with `py_compile` output in the
   `TIMESTAMP`, `CHECKED_HASH` and `UNCHECKED_HASH` modes.

**Done when:** the gate passes. If removed,
`git grep -n deterministic_archive -- '*.py'` is empty, and the test count
falls by the three removed tests.

#### R2: Declare the Qt 6.7 minimum (Haiku)

**Files:** `README`, `debian/control`, `fs-uae-launcher.spec`

1. README: say Qt 6.7 or later is required, and use
   `"PySide6-Essentials>=6.7"`, quoted for the shell, in all three install
   commands.
2. `debian/control`: add `(>= 6.7)` to the five `python3-pyside6.*` entries.
3. Spec: `Requires: python3dist(pyside6) >= 6.7`.

Leave `Pipfile` and `CheckBox.py` alone. Debian and RPM builds cannot be
checked on this machine.

**Done when:** every install path states the minimum, and the gate passes.

### Step 11: Record the deferred items as issues (Opus)

Draft one issue for each, show the user, and create them only once approved:

| Item | Why it is deferred |
| --- | --- |
| Windows folder lookup (`SHGetFolderPathW`) | Needs Windows to verify; Windows packaging is unsupported |
| Debian and RPM packaging (`setup.py install`, debhelper 9) | Belongs with the packaging work in [python-dependency-modernization.md](python-dependency-modernization.md), and needs distribution build tools this machine lacks |
| Intel macOS runners, ending August 2027 | Needs a decision on x86-64 support |

Then set each item's row or checkbox in the audit to its issue number.

### Step 12: Final audit and close-out (Opus)

1. Run the gate, adding `-W default::DeprecationWarning` to the test commands
   as CI does. Record any dependency
   warnings here.
2. Tick or annotate every audit item below with its step or issue.
3. Write the PR description to `Temp/PR.md`, and ask before opening the PR.
4. Once CI passes, ask before closing #190.

---

# Audit reference

The findings behind the steps. Where this differs from the steps, follow the
steps.

## Findings

### 1. Restore the broken build and archive paths

- [x] (Step 8) **macOS notarization.** Apple stopped accepting `altool` notarization
  submissions on 2023-11-01. The manual app and DMG paths both submit and
  poll with `altool`. GitHub release workflows do not invoke those paths.
  Migrate both callers together to `xcrun notarytool submit --wait` using
  an argument list and structured output. Staple only after an accepted
  submission, preserve the framework handling in the app path, and report
  rejected submissions with their ID so the operator can retrieve the
  notary log. Prefer a keychain profile for the manual flow and confirm
  the credential migration with the release maintainer. Mock the command
  in tests for acceptance, rejection, and command failure. Check the flags
  on macOS without submitting a live notarization job.
  [Build helpers](../fsbuild/__init__.py#L55) ·
  [App caller](../fsbuild/notarize#L19) ·
  [DMG caller](../fsbuild/__init__.py#L578) ·
  [Apple migration guide](https://developer.apple.com/documentation/technotes/tn3147-migrating-to-the-latest-notarization-tool)
- [x] (Step 7) **TorrentZip compatibility.** The optional `deterministic --torrentzip`
  mode replaces CPython's private `zipfile._get_compressor` with a
  one-argument function. The installed Python 3.15.1 passed two arguments
  and raised `TypeError` on a one-file fixture. The regular deterministic
  path succeeded with the same input. This is a private API break with no
  in-tree caller outside the CLI. If the CLI mode stays, try the public
  `ZipFile.writestr(..., compresslevel=9)` API with a compatible fixture.
  Use context managers so both handles close on failure. Verify the ZIP
  entries, repeatability, and the TorrentZip comment and central-directory
  CRC. If no external users need the flag, remove the flag and its
  format-specific code as a separate change.
  [Archive implementation](../fspy/zipfile.py#L56) ·
  [Python 3.12 ZIP API](https://docs.python.org/3.12/library/zipfile.html#zipfile.ZipFile.writestr)

### 2. Replace live Python and Qt deprecations

- [x] (Step 1) **`xml.etree.cElementTree`.** Switch game database sync to
  `xml.etree.ElementTree`. The alias has been deprecated since Python 3.3.
  The module only writes XML with it (`write_dat_file`).
  [Import](../fsgs/ogd/GameDatabaseSynchronizer.py#L5) ·
  [Python documentation](https://docs.python.org/3.12/library/xml.etree.elementtree.html)
- [x] (Step 2) **`QCheckBox.stateChanged(int)`.** The shared checkbox wrapper connects
  to this signal, deprecated since Qt 6.9. Switch to `checkStateChanged`
  through the existing Qt import surface and preserve the wrapper's
  argument-free `changed` signal and its inhibition behavior. A PySide6
  6.12.0 probe toggled a checkbox and received both payloads (`int` and
  `Qt.CheckState`) with zero Python warnings. Verify both user and
  programmatic toggles and the inhibited case offscreen.
  [Checkbox wrapper](../fsui/qt/CheckBox.py#L17) ·
  [Qt obsolete members](https://doc.qt.io/qt-6/qcheckbox-obsolete.html) ·
  [PySide6 signal documentation](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QCheckBox.html)
- [x] (Step 3) **Deprecated `typing` aliases.** Ruff found 46 UP006 annotation
  uses and 27 UP035 imports across 15 modules. Use built-in generics and
  replace `typing.DefaultDict` and `typing.Callable` with
  `collections.defaultdict` and `collections.abc.Callable` respectively.
  Apply the targeted Ruff fixes, resolve the remaining imports by hand,
  then add UP006, UP035, and UP023 to the existing Ruff rules once clean.
  [Ruff configuration](../pyproject.toml#L8) ·
  [Python typing documentation](https://docs.python.org/3.12/library/typing.html#deprecated-aliases)
- [ ] (Step 11) **Windows folder lookup.** The Windows-only `SHGetFolderPathW`
  wrapper remains reachable even though Windows packaging is outside the
  current supported build matrix. Microsoft deprecates it in favor of
  `SHGetKnownFolderPath`. Track it as a Windows follow-up. Before changing the
  wrapper, map and verify the current profile, Documents, roaming app data,
  and public Documents lookups on Windows, including error handling and
  freeing the returned memory. Linux cannot validate this branch at runtime.
  [Wrapper](../fsboot/__init__.py#L136) ·
  [Public Documents caller](../fsbc/user.py#L25) ·
  [Microsoft documentation](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shgetfolderpathw)

The `QEvent.DeferredDelete` spelling in one Qt test can use
`QEvent.Type.DeferredDelete` for consistency. The `pos()` and `globalPos()`
calls in the configuration tooltip handler belong to `QHelpEvent` and
remain valid. [Qt test](../fsui/test/test_qt6.py#L2657) ·
[Tooltip handler](../launcher/ui/ConfigurationsBrowser.py#L179) ·
[QHelpEvent reference](https://doc.qt.io/qt-6.12/qhelpevent.html)

### 3. Retire project-owned aliases after checking callers

Steps 4-6.

| API | Current evidence and disposition |
| --- | --- |
| [`GameDriver`](../fsgs/drivers/gamedriver.py#L745) | The `args`, `config`, `env`, `fsgs`, `set_env`, `add_arg`, `create_temp_dir`, and `create_temp_file` warning shims have no in-tree callers identified. Check plugin and downstream use before removal. |
| [`SaveHandler.fsgs`](../fsgs/saves.py#L176), [`Button.clicked`](../fsui/qt/Button.py#L27), [`ImageButton.clicked`](../fsui/qt/ImageButton.py#L33) | **Corrected 2026-12-09:** `adf_creator_app.py` (one call) and `hdf_creator_app.py` (two) use `Button.clicked`; step 4 migrated them. The wrapped Qt buttons' own `clicked` connections are legitimate. |
| [`Application.get` and `get_instance`](../fsbc/application.py#L28), [`BaseDatabase.create_cursor`](../fsgs/BaseDatabase.py#L88) | `Application.get()` has no in-tree callers. Move the [resource lookup](../fsbc/resources.py#L41) to `Application.instance()` and the two database callers to `cursor()` before removing the aliases. |
| [`QtBaseApplication.desktop()`](../fsui/qt/qt.py#L58) | Only a test calls the local `DesktopScreens` shim for the Qt 5 API. Earlier removal is possible after checking plugin use. Retain independent coverage for live screen selection and geometry. |
| [`Server.kill()`](../launcher/server/Server.py#L314) | Deprecated alias for `stop()`, with no in-tree callers identified. Preserve the worker process's own `kill()` fallback and the server shutdown tests. |
| [`LauncherConfig.add_listener` / `remove_listener`](../launcher/launcher_config.py#L283) | 21 tracked calls to each helper. Decide whether to retain the helpers as supported APIs or migrate each connect/disconnect pair. Preserve listener lifetime and configuration notifications through the Net Play paths. |
| [`Widget`](../fsui/qt/widget.py#L223), [`WidgetMixin`](../fsui/qt/widget_mixin.py#L176), [`Window`](../fsui/qt/window.py#L260) | Several comment-marked methods still have live callers, including `enable()`, `disable()`, and `get_container()`. Inventory by receiver type before migrating. These names also appear on other widget and layout classes. |
| [`SYSTEM` shell alias](../fsbuild/system.sh#L26) | No tracked reads of this deprecated alias identified. Check downstream build scripts before removing it. |

Keep the compatibility paths for [saved `$BASE_DIR` values](../fsbc/paths.py#L47),
[legacy save directories](../fsgs/drivers/gamedriver.py#L385), and
[existing `uaegfx_card` configs](../launcher/launcher_config.py#L985) until
there is a migration plan. `uaegfx_card` also appears in the netplay
sync/checksum vocabulary.

### 4. Migrate legacy packaging

- [ ] (Step 11) Move direct `setup.py install` and `setup.py build` invocations into
  the legacy packaging migration already tracked in the
  [Python dependency modernization plan](python-dependency-modernization.md).
  Cover the generated Makefile, Debian rules, RPM spec, and the documented
  install recipes together. A setuptools configuration file can still be
  used with a standards-based frontend.
  [Bootstrap](../bootstrap#L183) · [Debian rules](../debian/rules#L8) ·
  [RPM spec](../fs-uae-launcher.spec#L59) ·
  [Compiling guide](compiling.md#L84) ·
  [PyPA guidance](https://packaging.python.org/en/latest/discussions/setup-py-deprecated/)
- [ ] (Step 11) Replace deprecated debhelper compat level 9 with a
  `debhelper-compat (= N)` build dependency and update the source archive
  manifest in `bootstrap`. Choose and test the level against the supported
  distribution versions. Review `Priority: extra`, `X-Python3-Version`,
  the policy version, and older RPM tags as part of that build verification.
  Check that disposable Debian and RPM builds install the launcher, its
  dependencies, and resources to the expected paths.
  [Debian control](../debian/control#L1) ·
  [Bootstrap file list](../bootstrap#L245) ·
  [Debhelper compatibility guide](https://manpages.debian.org/trixie/debhelper/debhelper-compat-upgrade-checklist.7.en.html)

## Toolchain and dependency follow-ups

- **Go build toolchains.** (Step 9) `go.mod` declares a 1.22 language minimum.
  macOS jobs also use it as their installed Go version because it has no
  `toolchain` directive. The Makefile fallback uses 1.24, the Dockerfile
  uses 1.27, and Linux CI and Linux packaging use the runner's Go. Go
  1.22 and 1.24 are out of upstream support. Use a supported compiler
  release across the shipped builds and keep the module minimum as a
  separate compatibility decision. The current `setup-go` supports
  preferring `toolchain` when reading `go.mod`. Verify the compiler version
  in the Linux test, build, and netplay jobs, both macOS jobs, the container
  build, and the Makefile fallback. Confirm the packaged binaries and
  retain the Go race and Python contract checks. No deprecated Go API
  was identified in the source sweep.
  [Go release policy](https://go.dev/doc/devel/release#policy) ·
  [setup-go version-file behavior](https://github.com/actions/setup-go/blob/main/docs/advanced-usage.md#using-the-go-version-file-input)
- **Intel macOS runners.** (Step 11) GitHub's runner-images announcement lists
  August 2027 for the last hosted Intel label, `macos-15-intel`. Both macOS
  workflows use it. Decide how to test and distribute x86-64 builds ahead
  of that deadline. Moving the workflows to Apple Silicon alone changes
  the architecture of the native artifacts.
  [Runner announcement](https://github.com/actions/runner-images/issues/13045) ·
  [macOS build](../.github/workflows/macos.yml#L37) ·
  [macOS tests](../.github/workflows/macos-test.yml#L16)
- **Dependency maintenance.** No direct dependency was identified as
  formally deprecated in the audit. QtPy 2.4.3 advertises classifiers
  through Python 3.11 and passed the local Qt suite on 3.15.1. The locked
  lhafile 0.3.1 ships CPython wheels through 3.13. Its hash-verified source
  distribution built on local Linux with Python 3.15.1 and passed the
  archive test. Keep testing both with the actual lockfile and packaged
  builds as part of the existing dependency maintenance review.
  [QtPy metadata](https://pypi.org/project/QtPy/2.4.3/) ·
  [lhafile files](https://pypi.org/project/lhafile/0.3.1/#files)
- **Script maintenance.** (Step 10) Consider `apt-get install -y` for consistency
  with the existing `apt-get update` in the Linux workflows.
  Recheck the PPA and system-`pip` advice in the compiling guide when the
  install recipes change. The direct dependency audit workflow checks
  known vulnerabilities in the lockfile.
  [Linux workflow](../.github/workflows/linux.yml#L60) ·
  [Linux tests](../.github/workflows/linux-test.yml#L30) ·
  [Dependency audit](../.github/workflows/dependency-audit.yml)

The first audit also noted HTTP requests without timeouts and an argument
order mismatch in the unused `ngettext` wrapper. Track these independently
of #190. [Download requests](../fsgs/download.py#L80) ·
[Translation wrapper](../launcher/i18n.py#L139)

## Verification and completion criteria

- The second pass compiled 381 tracked Python files and executable Python
  scripts with syntax and deprecation warnings treated as errors. Ruff
  0.17.2 reported the aliases above. The local Ruff differs from the 0.17.5
  lockfile pin. Static searches also covered representative removed
  Python and Qt APIs, Go imports and calls, and packaging/CI scripts.
- Using Python 3.15.1 and PySide6 6.12.0 in a clean temporary checkout,
  454 Python tests and 97 Qt tests passed, including 274 Qt subtests.
  No `DeprecationWarning`, `PendingDeprecationWarning`, or `FutureWarning`
  was reported. The sandbox denied sockets for 26 Python integration cases
  (6 failures and 20 setup errors).
  Go 1.26.8 passed formatting, vet, and the race tests for the FSNP codec
  and game packages. The CLI and lobby race tests hit the same socket
  restriction. Python 3.12, macOS, Windows, and release packaging were
  outside this runtime check.
- Keep the executable path as well as the working directory in the
  temporary checkout when repeating the tests. The portable folder lookup
  walks up from the executable before honoring `FS_UAE_BASE_DIR`.
  Use disposable settings, an offscreen Qt session, mocked external
  calls, and loopback for the real lobby fixtures.
  [Portable lookup](../fsboot/__init__.py#L232) · [Test isolation plan](test-isolation-plan.md)
- For each follow-up, run the relevant existing format, lint, type,
  Python, Qt, and Go checks with the project's pinned dependencies. Repeat
  the static checks with `ruff check --select UP006,UP023,UP035`.
  Repeat the warning audit on the Python 3.12/3.15 CI matrix. Keep the
  project warning gate and record any dependency warnings alongside
  their source and version. Verify affected package artifacts on their
  target platforms and update the README and relevant build documentation
  with implementation changes.
- Close #190 once the confirmed items have a documented disposition and
  follow-up coverage. Treat the runtime results as evidence for the paths
  exercised. The checkbox signal demonstrates why a warning-free run
  still needs a static audit.
