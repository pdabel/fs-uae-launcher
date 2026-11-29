import os
import shutil
import subprocess
from pathlib import Path

import pytest

import fsbuild


@pytest.mark.parametrize(
    ("machine", "expected"),
    [
        ("x86_64", "x86-64"),
        ("AMD64", "x86-64"),
        ("arm64", "ARM64"),
        ("aarch64", "ARM64"),
    ],
)
def test_get_architecture(monkeypatch, machine, expected):
    monkeypatch.setattr(fsbuild.platform, "machine", lambda: machine)

    assert fsbuild.getArchitecture() == expected


def test_get_architecture_rejects_unsupported_machine(monkeypatch):
    monkeypatch.setattr(fsbuild.platform, "machine", lambda: "mips")

    with pytest.raises(RuntimeError, match="Unsupported architecture: mips"):
        fsbuild.getArchitecture()


@pytest.mark.parametrize(
    ("machine", "override", "expected"),
    [
        ("x86_64", None, "x86-64"),
        ("arm64", None, "ARM64"),
        ("aarch64", None, "ARM64"),
        ("aarch64", "x86-64", "x86-64"),
    ],
)
def test_plugin_scripts_select_architecture(
    tmp_path, machine, override, expected
):
    # bundle.sh sources plugin.pre.sh, which maps `uname -m` in system.sh.
    # Run them on a copy of the tree, since plugin.pre.sh deletes its
    # build directory, with a fake uname standing in for the machine.
    root = Path(__file__).parents[2]
    (tmp_path / "fsbuild").mkdir()
    for name in ("fsbuild/system.sh", "fsbuild/plugin.pre.sh", "PACKAGE.FS"):
        shutil.copy(root / name, tmp_path / name)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    uname = bindir / "uname"
    uname.write_text(
        f'#!/bin/sh\n[ "$1" = -m ] && echo {machine} || echo Linux\n'
    )
    uname.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "FSBUILD_ARCH"}
    env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"
    if override:
        env["FSBUILD_ARCH"] = override

    output = subprocess.run(
        ["sh", "-c", '. ./fsbuild/plugin.pre.sh && echo "$PLUGIN_BINDIR"'],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout

    assert output.strip().endswith(f"/Linux/{expected}")
