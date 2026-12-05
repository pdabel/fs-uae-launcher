# Next steps

Written 2026-11-22, after the layering, lint and format work. Not committed;
a working note for picking up where we left off.

## Done this session

| PR | What |
| --- | --- |
| #166 | Docs: netplay phase three marked done; `amitools/`, `arcade/` dropped from the architecture doc |
| #167 | `fsbc` stops importing `launcher` and `fsgs`; guard test `fsbc/tests/test_layering.py` |
| #168 | `gettext` hook in `fsbc/i18n.py`; `fsui` stops importing `launcher` |
| #169 | Bug fix: games launched after opening the Net Play tab all shared `Save States/Default` |
| #170 | `ConfigBehavior` built in the launcher, not through `fsgs.Config` |
| #171 | Game drivers stop importing launcher config and options (`GameDriver.window_size()`, port `type_default`) |
| #172 | `fsgs` stops importing the launcher; guard test `fsgs/tests/test_layering.py` |
| #173 | Ruff's default rules (`E4`, `E7`, `E9`, `F`); `Lint` job runs before the tests |
| #174 | Whole tree black-formatted; `Format` job runs before the tests; CI takes ruff and black versions from `Pipfile.lock` |
| #175 | Blame ignores the reformat |
| #176 | `fsui` and `fsgs` stop importing each other and `workspace`; unused frameless window deleted; guard test `fsui/test/test_layering.py` |

## Next, in order

### 1. Finish the layering -- done (#176)

- `f13c54d9` fsgs and fsui stop importing each other: `LAUNCHER_THEME` key
  named in `fsui/qt/qt.py`; `fsbc.application.call_after` for the licence
  prompt; `GameDriver._screens()` reads `QGuiApplication.instance()`.
- `38b29845` deletes the unused frameless window (`FwsWindow`,
  `workspace/ui/window.py`, 24 images) and adds `fsui/test/test_layering.py`.

### 2. Dependency audit -- done on `chore/dependency-audit`

- `abbf318d` removes unused packages (Pillow, PyOpenGL, sentry-sdk,
  typing-extensions, importlib-metadata, macholib/pefile/pywin32-ctypes,
  pylint, rope, pytest-mypy), `pyside6` -> `pyside6-essentials`, `~=`
  ranges, clean relock.
- `3bb76f93` declares `lhafile` (was undeclared: no `.lha` in CI/bundles).
- Left: `debian/rules` and the RPM spec still `rm` a bundled `OpenGL` dir
  (now dead, harmless); check bundle size drop in the CI build artifacts.

### 3. Netplay leftovers (small)

- Stale keys: done on `fix/stale-netplay-keys` -- the real bug was Leave/End
  game before start not clearing `__netplay_*`; launch writes all three keys.

- **Stale `netplay_*` keys**, `launcher/launcherapp.py:571`: `netplay_server`,
  `netplay_password` and `netplay_port` are copied only when the `__netplay_*`
  value is non-empty, so old values can survive. The design doc's Risks
  section lists this as "not done". Lobby games now always get a generated
  password, so first check whether it's still reachable. Also check whether
  stale `netplay_*` keys in a saved config can make a single-player launch try
  to connect.
- **Rejoin (phase four)**: moved to issue #188 (low priority). Quitting
  and relaunching can't test it; read `netplay.c` pacing or replay a capture.

### 4. Smaller code-quality items -- done on `chore/deprecations`

- Resource streams closed (`Resources.read()`): 178 ResourceWarnings at
  startup under `-X dev` gone. `FSGSDirectories.initialize()` removed (only
  listdirs used it; the startup warning in the old plan was wrong).
- `fsbc.signal.set_dispatch()` replaces `__import__("fsui")`; the layering
  guard now sees dynamic imports. Print-only `__del__`s dropped.
- `get_window()` un-deprecated (user's choice: it's the toolkit-wide
  accessor). pytest `filterwarnings` fails on our own DeprecationWarnings.
- Earlier: #182 (conftest, margins, workspace UI), #184 (tester, signal).

### 5. Later

- Type checking: done on `ci/mypy` (whole tree passes default mypy; CI job).
  `check_untyped_defs`: launcher/netplay done (`types/netplay-strict`).
  Enum sweep done (`chore/qt-enum-names`, 267 names). Strict errors left: 807.
  Next: fsbc/fspy/workspace/server, fsgs, UI; old short Qt enum names
  inside function bodies (`Qt.AlignCenter`, `Qt.UserRole`, ...).
- A dependency vulnerability report in CI (for example `pip-audit`).
- Lobby browser follow-ups (start countdown, "Do I have this game?") wait on
  feedback from using it. See "Follow-ups pending feedback" in
  `docs/netplay-rooms-design.md`.

## Worth remembering

- **Merging:** GitHub's rebase and squash buttons both give commits new
  hashes. Anything that records a hash, like `.git-blame-ignore-revs`, goes in
  a follow-up PR after the merge.
- **Before every commit:** `venv/bin/black --check . && venv/bin/ruff check`,
  then both test suites. CI runs `Lint` and `Format` first, and the tests
  don't start until both pass.
- **Branches:** from `origin/main` with `--no-track`. Use
  `env -u GITHUB_TOKEN gh` for `gh` commands.
