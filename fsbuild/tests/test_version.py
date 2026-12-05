import subprocess

import pytest

import fsbuild


@pytest.fixture
def base_version(tmp_path, monkeypatch):
    # calculateVersion reads BASEVERSION.FS from the working directory.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "BASEVERSION.FS").write_text("BASEVERSION_FS=3.2.0\n")
    monkeypatch.setattr(fsbuild.sys, "argv", ["fsbuild/__init__.py"])


def fake_git(branch=None, commit="abc1234"):
    # Stands in for git, so the tests never depend on the real checkout.
    def check_output(args, **kwargs):
        if args[:2] == ["git", "symbolic-ref"]:
            if branch is None:
                raise subprocess.CalledProcessError(128, args)
            return f"{branch}\n"
        if args[:2] == ["git", "rev-parse"]:
            return f"{commit}\n"
        raise AssertionError(f"Unexpected command: {args}")

    return check_output


@pytest.mark.parametrize(
    ("github_ref", "expected"),
    [
        ("refs/heads/main", "3.2.0-main"),
        ("refs/heads/stable", "3.2.0"),
        (
            "refs/heads/fix/logging-crash-handler",
            "3.2.0-fix-logging-crash-handler",
        ),
        ('refs/heads/feat/a b"c', "3.2.0-feat-a-b-c"),
        ("refs/pull/236/merge", "3.2.0-pull236merge"),
    ],
)
def test_version_from_github_ref(
    base_version, monkeypatch, github_ref, expected
):
    monkeypatch.setenv("GITHUB_REF", github_ref)
    monkeypatch.setattr(fsbuild.subprocess, "check_output", fake_git())

    assert str(fsbuild.calculateVersion()) == expected


def test_version_from_local_branch(base_version, monkeypatch):
    monkeypatch.delenv("GITHUB_REF", raising=False)
    monkeypatch.setattr(
        fsbuild.subprocess, "check_output", fake_git(branch="docs/notes")
    )

    assert str(fsbuild.calculateVersion()) == "3.2.0-docs-notes"


@pytest.mark.parametrize("github_ref", [None, "refs/tags/v3.2.0"])
def test_version_on_detached_head(base_version, monkeypatch, github_ref):
    if github_ref is None:
        monkeypatch.delenv("GITHUB_REF", raising=False)
    else:
        monkeypatch.setenv("GITHUB_REF", github_ref)
    monkeypatch.setattr(fsbuild.subprocess, "check_output", fake_git())

    assert str(fsbuild.calculateVersion()) == "3.2.0-abc1234"


@pytest.mark.parametrize("base", ["3.2.0", "3.2.0-beta1"])
def test_release_version_has_no_branch_tag(
    base_version, tmp_path, monkeypatch, base
):
    (tmp_path / "BASEVERSION.FS").write_text(f"BASEVERSION_FS={base}\n")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/release-3.2")
    monkeypatch.setattr(fsbuild.subprocess, "check_output", fake_git())

    assert str(fsbuild.calculateVersion(release=True)) == base


@pytest.mark.parametrize("branch", ["/", "..", "---"])
def test_branch_version_tag_rejects_empty_result(branch):
    with pytest.raises(Exception, match="Cannot make a version tag"):
        fsbuild.branchVersionTag(branch)
