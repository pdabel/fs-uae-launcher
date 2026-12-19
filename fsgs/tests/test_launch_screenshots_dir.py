import os

from fsgs.amiga.launchhandler import LaunchHandler


def _handler(config):
    # Only the config is needed; skip the full launch setup.
    handler = LaunchHandler.__new__(LaunchHandler)
    handler.config = config
    return handler


def test_missing_chosen_folder_is_created(tmp_path):
    folder = os.path.join(str(tmp_path), "My Shots", "Amiga")
    _handler({"screenshots_output_dir": folder}).prepare_screenshots_dir()
    assert os.path.isdir(folder)


def test_empty_folder_leaves_desktop_choice_to_fs_uae(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _handler({"screenshots_output_dir": ""}).prepare_screenshots_dir()
    _handler({}).prepare_screenshots_dir()
    assert os.listdir(str(tmp_path)) == []


def test_relative_folder_is_not_created(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _handler({"screenshots_output_dir": "shots"}).prepare_screenshots_dir()
    assert not os.path.exists(os.path.join(str(tmp_path), "shots"))


def test_folder_that_cannot_be_created_does_not_stop_launch(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    folder = os.path.join(str(blocker), "shots")
    _handler({"screenshots_output_dir": folder}).prepare_screenshots_dir()
    assert not os.path.exists(folder)
