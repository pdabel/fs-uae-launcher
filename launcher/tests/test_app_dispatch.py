import logging
import socket
import sys

import fsbc.init
import launcher.apps
from fsgs.FSGSDirectories import FSGSDirectories


def test_positional_command_sets_up_logging_like_app_option(
    tmp_path, monkeypatch
):
    started = []
    names = []
    monkeypatch.setattr(
        launcher.apps, "find_app", lambda name: lambda: started.append(name)
    )
    monkeypatch.setattr(
        fsbc.init,
        "initialize_application",
        lambda name, **kwargs: names.append(name),
    )
    monkeypatch.setattr(
        FSGSDirectories, "get_logs_dir", staticmethod(lambda: str(tmp_path))
    )
    monkeypatch.setattr(sys, "argv", ["fs-uae-launcher", "list-plugins"])
    # main() sets a process-wide default; keep it out of other tests.
    monkeypatch.setattr(socket, "setdefaulttimeout", lambda timeout: None)

    launcher.apps.main()

    assert names == ["list-plugins"]
    assert sys.argv == ["fs-uae-launcher"]
    assert len(started) == 1


class _StopHere(Exception):
    pass


def test_launcher_logs_argument_names_without_values(monkeypatch, caplog):
    import launcher.launcherapp
    from launcher.apps import fs_uae_launcher

    def stop():
        raise _StopHere()

    monkeypatch.setattr(launcher.launcherapp, "LauncherApp", stop)
    monkeypatch.setattr(
        sys,
        "argv",
        ["fs-uae-launcher", "--settings:database-password=two words"],
    )
    caplog.set_level(logging.DEBUG, logger=fs_uae_launcher.__name__)

    try:
        fs_uae_launcher.app_main()
    except _StopHere:
        pass

    assert "--settings:database-password" in caplog.text
    assert "two" not in caplog.text and "words" not in caplog.text
