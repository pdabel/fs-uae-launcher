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
| Review of each Haiku PR | **Sonnet 5.5** (fsl-code-review skill) | Catches wrong levels, swallowed exceptions, leaked secrets |

Haiku is enough for the bulk of the work. Only the logging core (C2) and
the reviews need Sonnet.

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
| -- | `feat/structured-logging` | Integration PR into `main` (all of C1-C10) | -- | C10 |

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
   *"Logging. Use `logger = logging.getLogger(__name__)` and `%`-style
   arguments; no `print()` for diagnostics (ruff `T20`). Never log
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
   | is `print(e)` / `print(repr(e))` inside `except` | `logger.warning("<what failed>: %s", e)` (or `logger.exception` if a traceback is useful) |
   | prints only blank lines or separators (`"-" * 79`, `""`) | delete it |

3. Message text:
   - remove `[TAG] ` prefixes (`[SETTINGS] `, `[WHDLOAD] `, ...) -- the
     logger name replaces them;
   - use `%s` arguments, not f-strings or `+`:
     `print("Loading from", path)` -> `logger.info("Loading from %s", path)`;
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
git grep -nE 'logger\.\w+\(f"' -- <this commit's paths>        # must print nothing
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
- README, `docs/architecture.md` and AGENTS.md (+ copy) describe the
  logging setup and convention.
- All CI jobs green for every commit in the stack.

## Delegation prompt template (Haiku, C3-C9)

> Repository: /home/dave/fs-uae-launcher. Work in a new branch
> `<branch>` created with `git switch -c <branch> --no-track <previous branch>`.
> Task: commit `<C#>` from the plan at
> `/home/dave/.copilot/session-state/bc0b796c-61e7-4186-a687-f94a20cf5114/files/issue-177-structured-logging-plan.md`.
> Read the "Target design" and "C3-C9 -- Per-package migration" sections and follow
> the rules exactly, only for these paths: `<paths>`. Run every command in
> "Checks before each commit"; fix failures by amending this commit. Make one
> commit titled `<title>`, with the Co-authored-by trailer. Push and open a PR
> against `<previous branch>` that links #177. Stop and report if a rule
> doesn't fit a case, rather than guessing.
