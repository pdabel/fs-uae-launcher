# Python, packaging and dependency follow-ups

This queue records open work. See the [build guide](compiling.md) for the
current support target and [CI and tests](architecture.md#tests) for the
test matrix.

## Python support

- Smoke-test the Python 3.15 frozen artifacts on native Ubuntu and macOS
  desktops before claiming support for those builds. Verify the window and
  bundled netplay server start, then check Play tile artwork across themes,
  narrow layouts, saved configurations and a game without artwork.
- Decide whether Python 3.13, Python 3.14 and Apple Silicon macOS are
  support targets before adding CI coverage for them.
- Plan Intel macOS coverage and artifact publishing before GitHub retires
  the hosted Intel runner used by
  [macOS builds](../.github/workflows/macos.yml) and
  [tests](../.github/workflows/macos-test.yml).
  [GitHub runner announcement](https://github.com/actions/runner-images/issues/13045)

## Packaging

- Move generated setuptools metadata into a maintained `pyproject.toml`
  build backend. Validate both the Debian and RPM installation paths that
  consume the generated setup file. Check the Debian debhelper dependency
  and policy metadata and test native frozen bundles separately.
- Windows packaging is outside the support target. If support is revisited,
  evaluate the Win32 folder lookup as part of native startup testing.

## Dependencies

- Review direct dependencies and intentional pins. The lockfile is audited
  by [pip-audit](../.github/workflows/dependency-audit.yml).
- The proposed move from Dependabot to Renovate is tracked in
  [issue #191](https://github.com/pdabel/fs-uae-launcher/issues/191).
- Consider publishing an SBOM alongside the dependency audit.

## Typing

- Extend mypy's `check_untyped_defs` package by package, following the
  `launcher/netplay` override in [pyproject.toml](../pyproject.toml).
  Use qualified PySide6 enum names when touching function bodies.
- Add type annotations to module and public API boundaries as code is
  updated.
