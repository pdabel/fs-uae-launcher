import io
import logging
import sys
from unittest import mock

import pytest

import fsbc.debug as debug
from fsbc.tests.test_logging import log_env, read_lines, setup  # noqa: F401


@pytest.fixture(autouse=True)
def no_quit_signal(monkeypatch):
    monkeypatch.setattr(debug, "Signal", mock.Mock())


def crash():
    try:
        raise ValueError("password=hunter2")
    except ValueError:
        debug._handle_exception(*sys.exc_info())


@pytest.fixture
def crash_without_handlers():
    """Returns crash() run with an empty root logger. pytest adds its own
    handlers around each test phase, so they are removed at call time."""
    root = logging.getLogger()
    saved = root.handlers[:]

    def run():
        root.handlers[:] = []
        crash()

    yield run
    root.handlers[:] = saved


def test_logged_once_with_traceback_and_masked(log_env):  # noqa: F811
    setup(log_env)
    crash()
    text = "\n".join(read_lines(log_env))
    entries = [x for x in text.splitlines() if " CRITICAL " in x]
    assert len(entries) == 1
    assert "Unhandled exception in thread" in entries[0]
    assert "Traceback (most recent call last)" in text
    assert "ValueError: password=***" in text
    assert "hunter2" not in text


def test_without_handlers_writes_masked_text_to_stderr_once(
    crash_without_handlers, monkeypatch, capsys
):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "__stderr__", stream)
    crash_without_handlers()
    out = stream.getvalue()
    assert out.count("Traceback (most recent call last)") == 1
    assert "ValueError: password=***" in out
    assert "hunter2" not in out
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


def test_without_stderr_does_not_raise(crash_without_handlers, monkeypatch):
    monkeypatch.setattr(sys, "__stderr__", None)
    crash_without_handlers()


def test_keyboard_interrupt_exits_with_one():
    with pytest.raises(SystemExit) as info:
        debug._handle_exception(KeyboardInterrupt, KeyboardInterrupt(), None)
    assert info.value.code == 1


def test_failed_quit_signal_is_logged(log_env):  # noqa: F811
    setup(log_env)
    debug.Signal.return_value.notify.side_effect = RuntimeError("no quit")
    crash()
    text = "\n".join(read_lines(log_env))
    assert "Could not send the quit signal" in text
    assert "RuntimeError: no quit" in text
