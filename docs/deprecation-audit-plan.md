# Deprecation audit for issue #190

| | |
| --- | --- |
| Issue | [#190 · Audit any deprecation warnings](https://github.com/pdabel/fs-uae-launcher/issues/190) asks whether the project uses deprecated libraries, functions, or classes. |
| Status | Second audit complete. Remediation pending review. |
| Audit date | 2026-12-05 |
| Source reviewed | `7c9c996e` on `fix/logging-crash-handler`. The first draft reviewed `a3918048` on `fix-build-version-tag`. |

## Findings and implementation order

### 1. Restore the broken build and archive paths

- [ ] **macOS notarization.** Apple stopped accepting `altool` notarization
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
- [ ] **TorrentZip compatibility.** The optional `deterministic --torrentzip`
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

- [ ] **`xml.etree.cElementTree`.** Switch game database sync to
  `xml.etree.ElementTree`. The alias has been deprecated since Python 3.3.
  Exercise the parser with a local fixture while mocking the HTTP boundary.
  [Import](../fsgs/ogd/GameDatabaseSynchronizer.py#L5) ·
  [Python documentation](https://docs.python.org/3.12/library/xml.etree.elementtree.html)
- [ ] **`QCheckBox.stateChanged(int)`.** The shared checkbox wrapper connects
  to this signal, deprecated since Qt 6.9. Switch to `checkStateChanged`
  through the existing Qt import surface and preserve the wrapper's
  argument-free `changed` signal and its inhibition behavior. A PySide6
  6.12.0 probe toggled a checkbox and received both payloads (`int` and
  `Qt.CheckState`) with zero Python warnings. Verify both user and
  programmatic toggles and the inhibited case offscreen.
  [Checkbox wrapper](../fsui/qt/CheckBox.py#L17) ·
  [Qt obsolete members](https://doc.qt.io/qt-6/qcheckbox-obsolete.html) ·
  [PySide6 signal documentation](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QCheckBox.html)
- [ ] **Deprecated `typing` aliases.** Ruff found 46 UP006 annotation
  uses and 27 UP035 imports across 15 modules. Use built-in generics and
  replace `typing.DefaultDict` and `typing.Callable` with
  `collections.defaultdict` and `collections.abc.Callable` respectively.
  Apply the targeted Ruff fixes, resolve the remaining imports by hand,
  then add UP006, UP035, and UP023 to the existing Ruff rules once clean.
  [Ruff configuration](../pyproject.toml#L8) ·
  [Python typing documentation](https://docs.python.org/3.12/library/typing.html#deprecated-aliases)
- [ ] **Windows folder lookup.** The Windows-only `SHGetFolderPathW`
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

| API | Current evidence and disposition |
| --- | --- |
| [`GameDriver`](../fsgs/drivers/gamedriver.py#L745) | The `args`, `config`, `env`, `fsgs`, `set_env`, `add_arg`, `create_temp_dir`, and `create_temp_file` warning shims have no in-tree callers identified. Check plugin and downstream use before removal. |
| [`SaveHandler.fsgs`](../fsgs/saves.py#L176), [`Button.clicked`](../fsui/qt/Button.py#L27), [`ImageButton.clicked`](../fsui/qt/ImageButton.py#L33) | No callers of these warning shims identified. The wrapped Qt buttons' own `clicked` connections are legitimate. |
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

- [ ] Move direct `setup.py install` and `setup.py build` invocations into
  the legacy packaging migration already tracked in the
  [Python dependency modernization plan](python-dependency-modernization.md).
  Cover the generated Makefile, Debian rules, RPM spec, and the documented
  install recipes together. A setuptools configuration file can still be
  used with a standards-based frontend.
  [Bootstrap](../bootstrap#L183) · [Debian rules](../debian/rules#L8) ·
  [RPM spec](../fs-uae-launcher.spec#L59) ·
  [Compiling guide](compiling.md#L84) ·
  [PyPA guidance](https://packaging.python.org/en/latest/discussions/setup-py-deprecated/)
- [ ] Replace deprecated debhelper compat level 9 with a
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

- **Go build toolchains.** `go.mod` declares a 1.22 language minimum.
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
- **Intel macOS runners.** GitHub's runner-images announcement lists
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
- **Script maintenance.** Consider `apt-get install -y` for consistency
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
