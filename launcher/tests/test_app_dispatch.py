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
