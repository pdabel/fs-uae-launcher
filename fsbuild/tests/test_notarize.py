import importlib.machinery
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

import fsbuild

PROFILE = "test-profile"
SUBMISSION_ID = "2efe2717-52ef-43a5-96dc-0797e4ca1041"


def completed(stdout, returncode=0):
    return subprocess.CompletedProcess([], returncode, stdout=stdout)


def notarytoolJson(status):
    return json.dumps({"id": SUBMISSION_ID, "status": status}).encode()


@pytest.fixture
def notarizeFile(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTARIZATION_KEYCHAIN_PROFILE", PROFILE)
    file = tmp_path / "app.zip"
    file.write_bytes(b"zip")
    return str(file)


def mockSubprocess(monkeypatch, result):
    calls = []

    def fakeRun(args, **kwargs):
        calls.append(args)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(fsbuild.subprocess, "run", fakeRun)
    return calls


def test_notarize_accepted(monkeypatch, notarizeFile):
    calls = mockSubprocess(monkeypatch, completed(notarytoolJson("Accepted")))
    assert fsbuild.notarize(notarizeFile) == SUBMISSION_ID
    assert calls == [
        [
            "xcrun",
            "notarytool",
            "submit",
            notarizeFile,
            "--wait",
            "--keychain-profile",
            PROFILE,
            "--output-format",
            "json",
        ]
    ]


def test_notarize_rejected(monkeypatch, notarizeFile):
    mockSubprocess(monkeypatch, completed(notarytoolJson("Invalid"), 1))
    with pytest.raises(Exception) as failure:
        fsbuild.notarize(notarizeFile)
    message = str(failure.value)
    assert SUBMISSION_ID in message
    assert "Invalid" in message
    assert f"notarytool log {SUBMISSION_ID}" in message


def test_notarize_rejected_with_zero_exit(monkeypatch, notarizeFile):
    mockSubprocess(monkeypatch, completed(notarytoolJson("Invalid"), 0))
    with pytest.raises(Exception, match="Invalid"):
        fsbuild.notarize(notarizeFile)


def test_notarize_nonzero_exit_without_output(monkeypatch, notarizeFile):
    mockSubprocess(monkeypatch, completed(b"", 69))
    with pytest.raises(Exception, match="69"):
        fsbuild.notarize(notarizeFile)


def test_notarize_nonzero_exit_with_accepted_output(monkeypatch, notarizeFile):
    mockSubprocess(monkeypatch, completed(notarytoolJson("Accepted"), 1))
    with pytest.raises(Exception, match=SUBMISSION_ID):
        fsbuild.notarize(notarizeFile)


@pytest.mark.parametrize("output", [b"not json", b"[1, 2]", b'"text"'])
def test_notarize_unreadable_output(monkeypatch, notarizeFile, output):
    mockSubprocess(monkeypatch, completed(output))
    with pytest.raises(Exception, match="Could not read"):
        fsbuild.notarize(notarizeFile)


def test_notarize_profile_unset_runs_nothing(monkeypatch, notarizeFile):
    monkeypatch.delenv("NOTARIZATION_KEYCHAIN_PROFILE")
    calls = mockSubprocess(monkeypatch, completed(notarytoolJson("Accepted")))
    with pytest.raises(Exception, match="NOTARIZATION_KEYCHAIN_PROFILE"):
        fsbuild.notarize(notarizeFile)
    assert calls == []


def prepareDmg(monkeypatch, tmp_path):
    dmgPath = str(tmp_path / "app.dmg")
    Path(dmgPath).write_bytes(b"dmg")
    monkeypatch.setattr(fsbuild, "isMacOS", lambda: True)
    monkeypatch.setattr(fsbuild, "getDmgPath", lambda: dmgPath)
    events = []
    monkeypatch.setattr(fsbuild, "run", lambda args: events.append(args))
    return dmgPath, events


def test_notarize_dmg_staples_when_accepted(monkeypatch, tmp_path):
    dmgPath, events = prepareDmg(monkeypatch, tmp_path)
    monkeypatch.setattr(
        fsbuild, "notarize", lambda file: events.append(("notarize", file))
    )
    fsbuild.notarizeDmg()
    assert events == [
        ("notarize", dmgPath),
        ["xcrun", "stapler", "staple", dmgPath],
    ]


def test_notarize_dmg_does_not_staple_when_rejected(monkeypatch, tmp_path):
    dmgPath, events = prepareDmg(monkeypatch, tmp_path)

    def rejected(file):
        raise Exception("rejected")

    monkeypatch.setattr(fsbuild, "notarize", rejected)
    with pytest.raises(Exception, match="rejected"):
        fsbuild.notarizeDmg()
    assert events == []


def loadNotarizeScript(monkeypatch):
    # fsbuild/notarize has no .py extension, so load it by path. Importing
    # does not run it: main() is behind the __main__ guard.
    monkeypatch.setattr("sys.dont_write_bytecode", True)
    # The script adds "." to sys.path; keep that out of other tests.
    monkeypatch.setattr("sys.path", sys.path[:])
    scriptPath = Path(fsbuild.__file__).parent / "notarize"
    loader = importlib.machinery.SourceFileLoader(
        "fsbuild_notarize_script", str(scriptPath)
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def prepareScript(monkeypatch, bundlePath):
    script = loadNotarizeScript(monkeypatch)
    events = []
    monkeypatch.setattr(script, "getBundlePath", lambda: bundlePath)
    monkeypatch.setattr(
        script, "shell", lambda cmd: events.append(("shell", cmd))
    )
    monkeypatch.setattr(
        script, "notarize", lambda file: events.append(("notarize", file))
    )
    monkeypatch.setattr(script, "run", lambda args: events.append(args))
    return script, events


def test_notarize_script_staples_after_notarizing(monkeypatch):
    bundlePath = "fsbuild/_build/Name/macOS/x86-64/Name.app"
    script, events = prepareScript(monkeypatch, bundlePath)
    script.notarizeForMacOS()
    kinds = [e[0] if isinstance(e, tuple) else "run" for e in events]
    assert kinds == ["shell", "shell", "notarize", "run"]
    assert events[2] == ("notarize", "fsbuild/_build/notarize.zip")
    assert events[3] == ["xcrun", "stapler", "staple", bundlePath]


def test_notarize_script_rejection_does_not_staple(monkeypatch):
    script, events = prepareScript(monkeypatch, "x/Name.app")

    def rejected(file):
        raise Exception("rejected")

    monkeypatch.setattr(script, "notarize", rejected)
    with pytest.raises(Exception, match="rejected"):
        script.notarizeForMacOS()
    assert ["xcrun", "stapler", "staple", "x/Name.app"] not in events


def test_notarize_script_framework_exits_before_stapling(monkeypatch):
    script, events = prepareScript(monkeypatch, "x/Name.framework")
    with pytest.raises(SystemExit) as exit:
        script.notarizeForMacOS()
    assert exit.value.code == 0
    assert ("notarize", "fsbuild/_build/notarize.zip") in events
    assert not any(isinstance(e, list) for e in events)
