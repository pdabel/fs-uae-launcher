# Python and Dependency Modernization TODO

The open work on Python support, packaging, dependencies and typing. Done
items are removed; git history keeps them (the queue was first reviewed on
2026-10-25 and trimmed to its open items on 2026-12-17).

The target is Python 3.12+ on Ubuntu 24.04+ and macOS. Windows packaging is
outside this target.

## Where things stand

- **Dependencies:** `Pipfile` and `Pipfile.lock` declare Qt 6 through
  `pyside6-essentials`, QtPy and QtAwesome, with compatible-release ranges
  (ruff is pinned exactly). Dependabot (`.github/dependabot.yml`) opens update
  PRs, and `dependency-audit.yml` runs pip-audit on the lock on every push,
  every pull request and weekly.
- **Python versions:** CI tests and builds on Python 3.12 and 3.15, on
  Ubuntu 24.04 and macOS 15 Intel. On `main` at `473497ea` (checked
  2026-12-17) all eight test and build jobs passed.
- **Code quality:** CI runs black, ruff (including `UP031` and `UP032`,
  with no remaining findings) and mypy over every package. The Python suite
  runs with `-W default::DeprecationWarning`, and a DeprecationWarning from
  the project's own packages fails the tests.

## Open items

### Python support

- [ ] Decide whether to claim Python 3.15 support. CI's tests and frozen
  builds pass on it (see above); what CI doesn't check is that a frozen
  build starts and shows its window. Start the 3.15 Linux and macOS artifacts
  by hand before updating the support claim in the README and package
  metadata.
- [ ] Python 3.13 and 3.14, macOS ARM, and Debian package builds are not
  tested. Add them to CI only if they're going to be supported.

### Packaging

- [ ] Move the project name, version, Python requirement, dependencies and
  package and resource declarations into maintained packaging metadata
  (`pyproject.toml`) with a modern build backend. `bootstrap` generates a
  setuptools `setup.py` that `debian/rules` and the RPM spec use, so keep
  that path working while migrating, and test the Debian package and the
  frozen builds separately.

### Dependencies

- [ ] Review each direct dependency for maintenance status, supported
  Python versions and platforms, and document any intentional pins.
- [ ] Optionally, publish an SBOM alongside the pip-audit report.

### Typing

- [ ] Extend mypy's `check_untyped_defs` package by package, as done for
  `launcher/netplay` (the override in `pyproject.toml`). With it on for the
  whole tree, `venv/bin/mypy --check-untyped-defs` reports 818 errors in 118
  files (2026-12-17). Suggested order: `fsbc`, `fspy`, `workspace` and
  `launcher/server`, then `fsgs`, then the UI packages. Expect old short Qt
  enum names inside function bodies (`Qt.AlignCenter`, `Qt.UserRole`) among
  the errors; replace them with the qualified names.
- [ ] Add annotations at module and public API boundaries as code is
  touched, rather than in bulk rewrites without tests.
