# Building and developing FS-UAE Launcher

The supported development target is Python 3.12+ on Ubuntu 24.04+ and macOS,
with Qt 6.7+ and PySide6. The lockfile is the reference for dependency versions.
CI tests and builds with Python 3.12 and 3.15 on Ubuntu 24.04 and macOS 15 Intel.
The release workflow publishes Python 3.12 artifacts. See the
[modernization queue](python-dependency-modernization.md#python-support) for
native validation still pending.

## Run from a source checkout

Install [Pipenv](https://pipenv.pypa.io/en/latest/installation.html) and
Python 3.12. Run the following commands from the repository root.

```sh
pipenv --python 3.12
pipenv sync --dev
pipenv run python fs-uae-launcher
```

For an existing project virtual environment, run
`venv/bin/python fs-uae-launcher`. Use a fresh virtual environment after
changing Python minor versions.

For an emulation launch, the launcher must find an FS-UAE executable. A
development checkout can use a built `../fs-uae/fs-uae` from a sibling
project; [a patched FS-UAE](fs-uae-fork.md) has the steps. Other lookup locations include the base directory's `System`
plugins and binaries beside the launcher. The
[executable finder](../fsgs/plugins/pluginexecutablefinder.py) lists the
complete lookup order. For hosting netplay from source, build the local
server with `make -C fsnp-server`. The
[server development guide](../fsnp-server/README.md#development) explains
the Go toolchain and the Docker fallback.

### Ubuntu 24.04+

Install Python and the basic build tools for source development.

```sh
sudo apt install python3.12 python3.12-venv build-essential gettext dos2unix
```

For desktop startup, headless Qt tests and PyInstaller collection, consult
the X11 and OpenGL system package list in the
[Linux build workflow](../.github/workflows/linux.yml). Install the Go
toolchain from [the server module](../fsnp-server/go.mod) for native launcher
bundles.

### Side-by-side Python 3.15 on Ubuntu

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and use
a separate environment for compatibility testing.

```sh
uv python install 3.15
uv venv --python 3.15 --seed venv-3.15
uv tool install --python 3.15 pipenv
VIRTUAL_ENV="$PWD/venv-3.15" PIPENV_IGNORE_VIRTUALENVS=0 pipenv sync --dev
QT_QPA_PLATFORM=offscreen venv-3.15/bin/python -Wd -m pytest launcher/tests/test_python_compatibility.py
venv-3.15/bin/python fs-uae-launcher
```

The manifest keeps Python 3.12 as the development default. Use the same
`Pipfile.lock` for the compatibility run.

When `lhafile` needs to build from source, install a C compiler and the
headers for the chosen interpreter before running `pipenv sync --dev`.
The uv-installed interpreter includes its headers. Check the resulting
environment with `venv-3.15/bin/python -c "import lhafile, lzhlib"`.

### macOS

Install Xcode command-line tools and Python 3.12+. With Homebrew, install the
native build tools and expose GNU gettext on `PATH`.

```sh
brew install gettext dos2unix go
export PATH="$(brew --prefix gettext)/bin:$PATH"
```

Use the [macOS build workflow](../.github/workflows/macos.yml) for the
PyInstaller app and DMG build sequence. CI currently uses macOS 15 Intel.

## Build packages

The platform build workflows invoke `fsbuild/version`, `fsbuild/bootstrap`,
`fsbuild/configure`, `fsbuild/build`, `fsbuild/bundle` and `fsbuild/archive`.
PyInstaller builds the launcher and the build stage compiles `fsnp-server`
into the same output directory. The source-distribution path uses
`./bootstrap` to generate its legacy setuptools and Makefile files.
`make` compiles translations, and `make install` installs from those
generated files with the configured prefix. See the
[packaging follow-ups](python-dependency-modernization.md#packaging) for
distribution package validation. Windows packaging is outside the target.

The build version includes a sanitized branch suffix in development
(`fix/some-name` becomes `-fix-some-name`). Release builds use
`fsbuild/version --release` to keep the given version exactly.

### macOS signing

`fsbuild/sign` and `fsbuild/sign-dmg` are manual signing commands for the
app and DMG. CI builds are unsigned and unnotarized. See
[Apple's guide to the unknown-developer prompt](https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unknown-developer-mh40616/mac).

## Release

Run [the release workflow](../.github/workflows/release.yml) with type
`release`, the tag (for example `v3.2.0`) and `release_branch`.

- The workflow resolves the branch tip before building. Every build and the
  Git tag use that commit.
- A missing release branch fails validation. An existing tag is accepted
  for a rerun only when it points to that commit.
- The container build publishes the versioned image first. After verifying
  the Git tag, the workflow promotes that image to `latest` and publishes
  the GitHub release assets.

For the test commands and ordering, see
[CI and local tests](architecture.md#tests).
