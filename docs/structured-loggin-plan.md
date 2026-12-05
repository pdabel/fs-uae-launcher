# Plan: Structured logging for the launcher (#177)

## The problem, in plain English

The launcher writes its diagnostic messages in three different styles:

- plain `print()` with no level or source: `Resources.stream res/16x16/more.png`
- hand-made tags: `[SETTINGS] Set launcher_show_editor = 1`
- Python's `logging` defaults: `DEBUG:PLUGINS:Load expansion ...`

It is hard to tell where a line came from or how important it is, and routine
noise (every icon load, every widget destroyed, every window resize) buries
the lines that matter. There is no simple switch between normal and detailed
output.

## Measured starting point (main at 078d1a1c)

| Fact | Evidence |
| --- | --- |
| 757 `print()` calls in 121 non-test files | `git grep -c 'print(' -- '*.py' ':!*/tests/*' ':!*test*'` |
| Only 12 files use `logging` | e.g. `fsbc/application.py:13`, `fsgs/plugins/pluginmanager.py:20`, `fsgs/amiga/whdload.py:24` |
| 30 different `[TAG]` prefixes | `[SETTINGS]` x14, `[WHDLOAD]` x11, `[STARTUP]` x11, `[ARCHIVE]` x9 ... |
| 57 `traceback.print_exc()` calls | `git grep -n 'print_exc()'` |
| Logging set up twice, with different formats | `fsbc/logging.py:76-97` (`basicConfig`, default `LEVEL:name:` format) and `fsboot/__init__.py:42-55` (`--logging` flag, `[name]` format) |
| All stdout/stderr already copied into `<logs>/<App>.log.txt` with a timestamp per line | `fsbc/logging.py:39-61` (`FileOutput`), `fsbc/init.py:17` |
| Frozen Windows builds discard the console | `fsbc/logging.py:77-82` (`NullOutput`) |
| **Game password would be logged** (latent) | `launcher/server/Server.py:164-169`: `--password=<pw>` added to `args`, then `print("Starting netplay server, args =", args)`. Only in single-game mode; the launcher currently starts lobby mode with an empty password (`launcher/netplay/netplay.py:569-577`), so nothing leaks today |
| Settings already censor secret-looking keys | `fsbc/settings.py:85-96` (`log_key_value`) |
| Log file drops any line containing `database_password` | `fsbc/logging.py:52-53` |
| Tests that read printed output | `launcher/tests/test_python_compatibility.py:69-77`, `launcher/tests/test_update_manager.py:55-68` (capsys); `test_cd_checksums.py:231`, `test_game_overrides.py:269` (caplog) |
| Netplay server needs its own `--log-file` | `docs/netplay-go-server-design.md` line 351; unaffected by this work |

Noisiest lines in the issue's sample: `fsbc/resources.py:19`,
`fsui/qt/widget.py:38`, `fsui/qt/window.py` (24 prints),
`fsgs/drivers/gamedriver.py:312`, `launcher/ui/options.py:246`.

## Target design

1. **One format everywhere.** Each log line has a level and source:
   `[2026-12-02T21:18:22.791Z] - INFO launcher.settings: Loading from /path/Settings.ini`.
   The timestamp is UTC, ISO 8601, with milliseconds, and appears in both
   the log file and the console (user decision, replaces the old
   seconds-since-start prefix). In the file, captured `print()` lines get
   the same `[timestamp] - ` prefix.
2. **One logger per module:** `logger = logging.getLogger(__name__)`. The
   logger name replaces the `[TAG]` prefix.
3. **Two outputs, two levels**:
   - log file: `DEBUG`, so bug reports keep full detail
   - console: `INFO`; `--logging` switches the console to `DEBUG`
     (the existing flag, now handled in one place)
4. **Noisy third-party loggers** (`urllib3`, `PIL`, `asyncio`) capped at `WARNING`.
5. **Secrets redacted in one place**: a `logging.Filter` on both handlers
   masks values for keys or arguments containing `password`, `token`, `auth`,
   `email` or `username` (matching `fsbc/settings.py:86-91`). The existing
   `database_password` line drop in `FileOutput` stays.
6. **`print()` still works** during and after the migration: stdout and
   stderr remain captured into the log file, so nothing is lost
   part-way through.
7. **Guard rail**: ruff `T20` (flake8-print) blocks new `print()` calls
   outside an allowlist (build scripts, command-line tools, tests).
8. **Levels by meaning** (user decision):

   | Level | Use when |
   | --- | --- |
   | `CRITICAL` | We cannot continue: a catastrophic error |
   | `ERROR` | Something unexpected happened, but we dealt with it |
   | `WARNING` | It is actually fine, but someone should deal with it eventually |
   | `INFO` | Useful for support: version, settings file loaded, binary locations, netplay server port |
   | `DEBUG` | Everything else |

   A routine fallback that needs no follow-up (a missing optional icon
   size, the default settings path) is `DEBUG`, not `WARNING`.

### Decision needed (default chosen)

| Question | Default in this plan | Alternative |
| --- | --- | --- |
| Log file level | `DEBUG` (full detail for bug reports) | `INFO` (smaller files, less detail) |
| Console level | `INFO`; `--logging` -> `DEBUG` | `DEBUG` always |
| Logger names | `__name__` (`fsgs.plugins.pluginmanager`) | keep short names (`PLUGINS`, `BOOT`, `APP`) |

## Model choice

| Work | Model | Why |
| --- | --- | --- |
| C1 password hardening | **Haiku 5.5** | Latent and small; exact steps below. Sonnet reviews it |
| C2 logging core | **Sonnet 5.5** | Interacts with stdout capture, threads, frozen Windows, double-setup in `fsboot`; easy to cause duplicate lines or lose output |
| C3-C9 per-package migration | **Haiku 5.5** | Mechanical, rule-driven rewrites with clear checks; each commit is independent |
| C10 ruff `T20` guard | **Haiku 5.5** | Config plus allowlist, verified by `ruff check` |
| C11 review follow-ups | **Haiku 5.5** | Three small edits, each spelled out below |
| C12 Qt messages | **Sonnet 5.5** | Runs inside Qt's C++ callback: must never raise or recurse, and must be installed before the application exists |
| C13 early warnings | **Haiku 5.5** | Moves one helper and changes one method, with exact code given |
| C14 crash handler | **Sonnet 5.5** | Runs as `sys.excepthook`; a mistake hides crashes, including before logging is set up |
| C15 netplay server output (optional) | **Sonnet 5.5** | Threads and pipes: a reader that stops can stall the server |
| Review of each Haiku PR | **Sonnet 5.5** (fsl-code-review skill) | Catches wrong levels, swallowed exceptions, leaked secrets |

Haiku is enough for the bulk of the work. The logging core (C2), the code
that runs inside Qt or the exception hook (C12, C14), the server pipe (C15)
and the reviews need Sonnet. Nothing here needs Opus.

## Commit and PR stack

Branch each step from the previous one with `--no-track`; one PR per
commit, chained, plus a final integration PR into `main` that merges the
whole stack in one go. Every commit must pass all checks on its own.

| # | Branch | Commit | Model | Depends on |
| --- | --- | --- | --- | --- |
| C1 | `fix/netplay-server-args-password` | Stop logging the netplay game password | Haiku | `origin/main` |
| C2 | `feat/structured-logging-core` | Set up structured logging in one place | Sonnet | C1 |
| C3 | `refactor/logging-base-packages` | Log through `logging` in fsbc, fsboot, fspy | Haiku | C2 |
| C4 | `refactor/logging-fsui` | Log through `logging` in fsui | Haiku | C3 |
| C5 | `refactor/logging-fsgs-amiga` | Log through `logging` in fsgs/amiga and fsgs/drivers | Haiku | C4 |
| C6 | `refactor/logging-fsgs` | Log through `logging` in the rest of fsgs | Haiku | C5 |
| C7 | `refactor/logging-launcher-core` | Log through `logging` in launcher (non-UI), netplay, server | Haiku | C6 |
| C8 | `refactor/logging-launcher-ui` | Log through `logging` in launcher/ui, panels, settings | Haiku | C7 |
| C9 | `refactor/logging-workspace` | Log through `logging` in workspace | Haiku | C8 |
| C10 | `chore/ruff-no-print` | Block new print() calls with ruff T20 | Haiku | C9 |
| C11 | `fix/logging-review-followups` | Fix review findings on the logging stack | Haiku | C10 |
| C12 | `fix/logging-qt-messages` | Route Qt's own messages through logging | Sonnet | C11 |
| C13 | `fix/logging-early-warnings` | Give early start-up warnings the standard format | Haiku | C12 |
| C14 | `fix/logging-crash-handler` | Log uncaught exceptions through logging | Sonnet | C13 |
| C15 | `fix/logging-netplay-server-output` | Relog the netplay server's output (optional) | Sonnet | C14 |
| -- | `feat/structured-logging` | Integration PR into `main` (all of C1-C15) | -- | C15, or C14 without the optional step |

C1 is useful by itself; it can merge first if wanted.

---

## C1 -- Stop logging the netplay game password (Haiku)

Latent today (lobby mode, empty password), but the single-game path would
leak it the moment anything uses it.

**Files:** `launcher/server/Server.py`, `launcher/server/tests/test_server_start.py`.

1. Where `Server.start()` prints `args` (line ~169), print a copy with any
   `--password=...` value replaced by `--password=***`. Keep the real `args`
   for `subprocess.Popen`.
2. Check the rest of `launcher/server/` and `launcher/netplay/` for any other
   print/log of `password`, `host_token`, `player_token` or full config
   documents; fix any found the same way (AGENTS.md: tokens and passwords
   stay out of logs).
3. Test: start a `Server` in single-game mode with a password and a fake
   executable (or monkeypatched `subprocess.Popen`), capture output, assert
   the password text is absent and `--password=***` is present; assert
   `Popen` still received the real password.

**Done when:** the new test fails on `main` and passes here; full checks pass.

## C2 -- Set up structured logging in one place (Sonnet)

**Files:** `fsbc/logging.py`, `fsboot/__init__.py`, `fsbc/tests/test_logging.py` (new),
`README` (logs section), `docs/architecture.md` (fsbc row), `AGENTS.md` +
`cp AGENTS.md .github/copilot-instructions.md`.

1. In `fsbc/logging.py`, keep `MultiplexedOutput`, `FileOutput`,
   `NullOutput` and the stdout/stderr capture exactly as they are.
2. Replace `logging.basicConfig(...)` with explicit setup on the root logger:
   - remove any handlers already on the root logger (prevents duplicates
     from `fsboot`), set root level `DEBUG`;
   - **file handler**: writes formatted records to the same `FileOutput`
     (under the existing `lock`) so log lines and stray prints stay in order
     and get the same `[timestamp] - ` prefix; level `DEBUG`;
   - `FileOutput` writes `[<UTC ISO timestamp>] - ` at the start of each
     new line instead of the elapsed seconds;
   - **console handler**: writes to the original console stream (the one
     saved before capture, or `NullOutput` on frozen Windows), level `INFO`,
     or `DEBUG` when `--logging` was given;
   - the handlers must not write through the multiplexed `sys.stdout`,
     otherwise every record appears twice in the file;
   - formatter: `%(levelname)s %(name)s: %(message)s` for the file (the
     prefix comes from `FileOutput`), and
     `[<timestamp>] - %(levelname)s %(name)s: %(message)s` for the console;
     one shared helper produces the timestamp
     (`YYYY-MM-DDTHH:MM:SS.mmmZ`, UTC) so both outputs match;
   - a `RedactSecrets` `logging.Filter` on both handlers (rules in Target
     design item 5); it rewrites `record.msg`/`record.args` output, never
     drops the record;
   - `logging.getLogger(n).setLevel(logging.WARNING)` for `urllib3`, `PIL`,
     `asyncio`;
   - `logging.captureWarnings(True)`.
   - If the log file can't be opened, console logging must still work.
3. In `fsboot/__init__.py`, `--logging` no longer installs its own handler:
   record the flag (e.g. `fsboot.set("debug_logging", "1")`) and remove it
   from `sys.argv` as today; `fsbc.logging.setup_logging` reads it. Before
   `setup_logging` runs, early `fsboot` debug records are simply not shown
   (same as today without `--logging`).
4. Calling `setup_logging` twice must not add a second set of handlers.
5. Tests in `fsbc/tests/test_logging.py` (use `tmp_path`; restore root
   handlers and `sys.stdout`/`sys.stderr` in a fixture):
   - a `logger.info` record appears once in the file and once on the
     console, each starting with `[YYYY-MM-DDTHH:MM:SS.mmmZ] - ` (UTC),
     level and logger name;
   - `DEBUG` reaches the file but not the console by default; reaches the
     console with the debug flag;
   - a `print()` still reaches the file;
   - `"password=hunter2"` and `("--password=%s", "hunter2")` are redacted
     in both outputs;
   - calling setup twice gives one line per record;
   - `urllib3` debug records are dropped.
6. Docs: README "Logs" paragraph (where the log file is, what `--logging`
   does, levels); `docs/architecture.md` fsbc row mentions logging setup;
   AGENTS.md gains one Key Invariant bullet:
   *"Logging. Use `logger = logging.getLogger(__name__)` and f-string
   messages; no `print()` for diagnostics (ruff `T20`). Never log
   passwords, tokens or credentials."* Then copy to
   `.github/copilot-instructions.md`.

**Done when:** tests above pass; full checks pass; a human runs
`venv/bin/python fs-uae-launcher` once and confirms the log file and
console look right, with no duplicate lines.

---

## C3-C9 -- Per-package migration (Haiku)

### Scope per commit

| Commit | Paths | `print()` calls (approx.) |
| --- | --- | --- |
| C3 | `fsbc/`, `fsboot/`, `fspy/`, `fstd/` | 47 |
| C4 | `fsui/` | 64 |
| C5 | `fsgs/amiga/`, `fsgs/drivers/` | 161 |
| C6 | rest of `fsgs/` | 154 |
| C7 | `launcher/*.py`, `launcher/netplay/`, `launcher/server/`, `launcher/apps/fs_uae_launcher.py` | ~130 |
| C8 | `launcher/ui/`, `launcher/panels/`, `launcher/settings/` | 73 |
| C9 | `workspace/` | 33 |

**Never change** (leave every `print()`): `fsbuild/` (build tool output),
`launcher/apps/listdirs.py`, `launcher/apps/listplugins.py` (command-line
dumps meant for the terminal), any `tests/` directory, `po-update.py`,
`docs/`, `fsbc/logging.py` itself.

### Rules for each file

1. Add `import logging` and, after imports,
   `logger = logging.getLogger(__name__)`. If the module already has a
   logger (e.g. `getLogger("PLUGINS")`, `getLogger("APP")`,
   `getLogger("BOOT")`), rename it to `getLogger(__name__)`. Replace bare
   `logging.debug(...)` / `logging.info(...)` module calls with `logger.`.
2. Convert each diagnostic `print(...)` to a `logger` call:

   | The print... | Becomes |
   | --- | --- |
   | is routine tracing (method names, sizes, resource loads, widget/window lifecycle, "x = y" dumps) | `logger.debug` |
   | reports a normal one-off event users may care about (settings file loaded/saved, game started, server listening, plugin found) | `logger.info` |
   | starts with `WARNING`, or says something was ignored/missing/fell back | `logger.warning` |
   | starts with `ERROR`, or reports a failure | `logger.error` |
   | is `traceback.print_exc()` inside `except` | `logger.exception("<short description of what failed>")` |
   | is `print(e)` / `print(repr(e))` inside `except` | `logger.warning(f"<what failed>: {e}")` (or `logger.exception` if a traceback is useful) |
   | prints only blank lines or separators (`"-" * 79`, `""`) | delete it |

3. Message text:
   - remove `[TAG] ` prefixes (`[SETTINGS] `, `[WHDLOAD] `, ...) -- the
     logger name replaces them;
   - use f-strings, not `%s` arguments or `+`:
     `print("Loading from", path)` -> `logger.info(f"Loading from {path}")`;
   - otherwise keep the wording; don't merge, split or reword messages.
4. **Never log secrets.** If a message would include a password, token,
   auth value, email, username, or a whole config/settings dict, don't log
   the value; log only the key or a count. Keep existing censoring
   (`fsbc/settings.py` `log_key_value`) intact.
5. Don't change behaviour: no new `raise`, no removed `except`, no control
   flow changes; keep code that only exists to print (e.g. a loop that
   prints screen refresh rates) only if its log call stays. Remove an
   `import traceback` only if nothing else uses it.
6. Keep commented-out code as it is.
7. Tests that read printed text with `capsys` must switch to `caplog` when
   the code they cover changes (C6 touches `launcher/tests/test_python_compatibility.py`
   if the plugin import message moves; C7 touches
   `launcher/tests/test_update_manager.py`). Assert the same message text.
   Don't add other tests: this is a refactor with no behaviour change.
8. If a module's diagnostics need code comments to explain a non-obvious
   level choice, add a short one; otherwise none.

### Checks before each commit (all must pass)

```sh
venv/bin/black .
venv/bin/black --check . && venv/bin/ruff check
venv/bin/mypy
venv/bin/python -m pytest fsbc fstd fspy fsgs/tests fsbuild/tests launcher/netplay launcher/server/tests launcher/tests
QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest fsui/test
git grep -n 'print(' -- <this commit's paths> ':!*/tests/*'   # only allowlisted files may remain
git grep -nE 'logger\.\w+\(.*%[srd].*",' -- <this commit's paths> # must print nothing
git grep -n 'print_exc' -- <this commit's paths>              # must print nothing
```

Never use `pipenv run`; never touch `Pipfile.lock`.

---

## C10 -- Block new print() calls (Haiku)

**Files:** `pyproject.toml`, AGENTS.md mention already added in C2.

1. Add `"T20"` to `[tool.ruff.lint] select`.
2. Add `per-file-ignores` with `["T201", "T203"]` for: `fsbuild/**`,
   `launcher/apps/listdirs.py`, `launcher/apps/listplugins.py`,
   `**/tests/**`, `fsui/test/**`, `po-update.py`, `fsbc/logging.py`, and
   any other file a migration commit deliberately left (list each with a
   one-line reason comment, like the existing ignores).
3. `venv/bin/ruff check` passes with no other changes.

---

## C11 -- Review follow-ups (Haiku)

Findings from the review of the stack as a whole. The two raised on #231
(the `upload_check` retry message) and #232 (the whole-file `T201` ignores)
are fixed on those branches.

**Files:** `fsgs/plugins/pluginmanager.py`, `README`, this plan.

1. `pluginmanager.py`, `Executable.popen`: replace the `logger.info` call
   that tags the command line as an execution with
   `logger.debug(f"Executing {self.path} {redact_secrets(repr(args))}")`
   and add `from fsbc.logging import redact_secrets` to the imports.
2. `README`, "Logs" section: replace "Passwords and tokens are masked in
   both." with "Log messages mask passwords and tokens, but check a log
   before sharing it: output that bypasses logging is not masked."
3. This plan: in the delegation template, point at
   `docs/structured-loggin-plan.md` and drop the co-author trailer.

**Tests:** none new; `git grep -n 'EXECUTE\]' -- '*.py'` prints nothing.

---

## C12 -- Route Qt's own messages through logging (Sonnet)

Qt's C++ code writes lines such as `qt.qpa.wayland.textinput: ...` straight
to the process's stderr. They have no timestamp or level, and they are
missing from the log file, because the capture only replaces Python's
`sys.stderr`.

**Files:** `fsui/qt/qt.py`, new `fsui/test/test_qt_messages.py`.

1. In `fsui/qt/qt.py` add a module function `_qt_message_handler(mode,
   context, message)` and install it with
   `QtCore.qInstallMessageHandler(_qt_message_handler)` at the top of
   `init_qt()`, before `QtBaseApplication(sys.argv)`. `init_qt` is
   `functools.lru_cache`d, so this runs once per process.
2. Logger name: `context.category`, or `"qt"` when empty or `"default"`.
3. Levels: `QtDebugMsg` DEBUG, `QtInfoMsg` INFO, `QtWarningMsg` WARNING,
   `QtCriticalMsg` ERROR (`QtSystemMsg` is the same value), `QtFatalMsg`
   CRITICAL. Unknown values: WARNING.
4. Categories starting with `qt.qpa.wayland.textinput` log at DEBUG whatever
   their level: they repeat on every focus change.
5. Wrap the body in `try`/`except Exception: pass` and use a module-level
   flag to drop messages raised while the handler is already running, so
   logging can't recurse into Qt or raise into C++.
   Register `qInstallMessageHandler(None)` with `atexit`: a message that
   reaches a Python handler during interpreter shutdown segfaults.
6. Tests (offscreen, like the other `fsui/test` files): call `init_qt()`,
   then `QtCore.qWarning("probe")` and `qDebug`, and assert with
   `assertLogs` the logger name `qt` and levels. Use
   `QtCore.QLoggingCategory("qt.qpa.wayland.textinput")` with the handler
   called directly to check the Wayland downgrade. Tests uninstall nothing:
   the handler is process-wide until exit. A subprocess test logs a warning
   during shutdown and expects exit code 0.

**Done when:** a Wayland session shows no bare `qt.` lines on the console,
and the log file holds them with timestamps.

## C13 -- Early start-up warnings (Haiku)

`fsboot.EarlyRecords.emit` shows warnings logged before setup through
`logging.lastResort`, which prints the bare message with no timestamp,
level or source.

**Files:** `fsboot/__init__.py`, `fsbc/logging.py`,
`fsbc/tests/test_logging.py`.

1. Move `utc_timestamp` and `line_prefix` from `fsbc/logging.py` to
   `fsboot/__init__.py` unchanged (add `from datetime import datetime,
   timezone`). In `fsbc/logging.py` replace them with
   `from fsboot import line_prefix, utc_timestamp  # noqa: F401` (the
   existing test reads `fsbc.logging.utc_timestamp`). `fsboot` must not
   import `fsbc`: `fsbc` imports `fsboot`.
2. In `EarlyRecords.emit`, replace the `logging.lastResort.handle(record)`
   branch with: build the text as
   `line_prefix(record.created) + f"{record.levelname} {record.name}: "
   f"{record.getMessage()}"` and write it plus `"\n"` to `sys.stderr`,
   inside `try`/`except Exception: pass`.
3. Test: with `fsboot.early_records` attached (see
   `test_boot_records_before_setup_are_replayed` for the fixture),
   `logging.getLogger("fsboot").warning("probe")` with `capsys`, and assert
   stderr matches
   `^\[\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z\] - WARNING fsboot: probe$`.

## C14 -- Crash handler through logging (Sonnet)

`fsbc/debug.py` `_handle_exception` prints uncaught exceptions to stdout and
stderr with `print()`, so they carry no level, aren't masked, and appear
twice in the log file.

**Files:** `fsbc/debug.py`, `pyproject.toml`, new
`fsbc/tests/test_debug.py`.

1. Replace the four `print` calls with one
   `logger.critical(f"Unhandled exception in thread {thread.name}: "
   f"{error_id}", exc_info=(exc_type, exc_value, exc_traceback))`.
2. If the root logger has no handlers (logging never set up), also write
   `message` and `backtrace_string` to `sys.__stderr__`, so a crash during
   start-up is never silent.
3. `KeyboardInterrupt`: `logger.info(...)` instead of the print, then
   `sys.exit(1)` as now. `print(repr(e))` after the quit signal:
   `logger.exception("Could not send the quit signal")`.
4. Keep the quit signal and everything else unchanged. Remove the
   `"fsbc/debug.py"` entry and its comment from `pyproject.toml`.
5. Tests: call `_handle_exception` with a raised `ValueError` whose text
   contains `password=hunter2`. With logging set up (reuse the `log_env`
   fixture from `fsbc/tests/test_logging.py`), the file has one `CRITICAL`
   entry with the traceback and `hunter2` is masked. With no root
   handlers, stderr still gets the traceback. Patch `fsbc.debug.Signal` so
   no real quit is sent.

## C15 -- Netplay server output (Sonnet, optional)

`fsnp-server` writes `time=... level=...` lines (Go `slog` text) to the
inherited stderr; with `--log-file` it also writes them to
`fsnp-server.log.txt`. Load the `fsl-netplay` skill first.

**Files:** `launcher/server/Server.py`,
`launcher/server/tests/test_server_start.py`.

1. Add `stderr=subprocess.PIPE` to the `Popen` in `Server.start`, and start
   a daemon thread (name `fsnp-server-stderr`) that reads lines until EOF
   for the life of the process. It must never stop early, or the server
   blocks once the pipe fills.
2. Relog each line under `logging.getLogger("fsnp-server")`. Take the level
   from `level=DEBUG|INFO|WARN|ERROR` in the line (WARN -> WARNING), default
   INFO, and pass the line through `redact_secrets`.
3. Keep the last 20 lines; when the server exits before the readiness line,
   add them to the `ServerError` text instead of "its own error message has
   already gone to stderr".
4. Update the comments at the top of the file and above `Popen`: the
   server's output now reaches the launcher log even in frozen builds.
5. Leave the Go server unchanged: it also runs standalone and in a
   container.
6. Tests: a fake server script that prints the readiness line on stdout
   and `level=WARN msg=x` lines on stderr; assert they are logged at
   WARNING under `fsnp-server`; a script that writes 1 MiB to stderr still
   starts (no deadlock); a script that fails includes its stderr in the
   `ServerError`.

**Trade-off:** lines are kept in both `fsnp-server.log.txt` and the
launcher log.

## Left as it is

- FS-UAE emulator output: a separate program with its own `fs-uae.log.txt`.
- Command-line output allowed by `T20` (`list-dirs`, `--help` and so on).
- Traceback continuation lines: they belong to the timestamped entry above.

## Acceptance criteria for #177

- Every launcher log line in the file and console starts with
  `[<UTC ISO 8601 timestamp>] - ` and shows the level and source
  module; no `[TAG]`-only or bare lines from launcher code remain.
- Default console output is `INFO` and above; `--logging` shows `DEBUG`.
- The log file keeps `DEBUG` detail.
- No password, token or credential appears in the log file or console
  (C1 test, C2 redaction tests).
- Starting the launcher, opening Settings, starting a game and quitting
  produces no duplicate log lines (manual check after C2 and after C9).
- `ruff check` fails if someone adds a diagnostic `print()`.
- Qt messages and uncaught exceptions appear in the log file in the standard
  format.
- README, `docs/architecture.md` and AGENTS.md (+ copy) describe the
  logging setup and convention.
- All CI jobs green for every commit in the stack.

## Delegation prompt template (Haiku steps)

Used for C3-C11 and C13. Fill in the step's values from the stack table.

> Repository: /home/dave/fs-uae-launcher. Create branch `<branch>` with
> `git switch -c <branch> --no-track <previous branch>`.
> Task: step `<C#>` of `docs/structured-loggin-plan.md`. Read "Target
> design" and the step's own section, and follow it exactly, changing only
> the files it lists. Run every command in "Checks before each commit";
> fix failures by amending the commit. Make one commit titled `<title>`,
> with no co-author or other attribution lines. Push and open a PR against
> `<previous branch>` that links #177. Stop and report if the plan doesn't
> fit what you find, rather than guessing.

A Sonnet reviewer then runs the `fsl-code-review` skill on the PR.
