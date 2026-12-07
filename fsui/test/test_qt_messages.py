import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fsui.qt.qt import QtMsgType, _qt_message_handler as handle
from fsui.qt.qt import qDebug, qWarning
from fsui.test.WidgetTestCase import WidgetTestCase


def context(category):
    return SimpleNamespace(category=category)


class QtMessageTest(WidgetTestCase):
    def test_qt_messages_reach_logging(self):
        # Emitted by Qt itself, so this also checks the handler is installed.
        with self.assertLogs("qt", logging.DEBUG) as logs:
            qWarning("probe warning")
            qDebug("probe debug")
        self.assertEqual(
            logs.output,
            ["WARNING:qt:probe warning", "DEBUG:qt:probe debug"],
        )

    def test_levels_follow_the_qt_message_type(self):
        with self.assertLogs("qt.test", logging.DEBUG) as logs:
            for mode in (
                QtMsgType.QtDebugMsg,
                QtMsgType.QtInfoMsg,
                QtMsgType.QtWarningMsg,
                QtMsgType.QtCriticalMsg,
                QtMsgType.QtSystemMsg,
                QtMsgType.QtFatalMsg,
            ):
                handle(mode, context("qt.test"), "probe")
        self.assertEqual(
            [record.levelname for record in logs.records],
            ["DEBUG", "INFO", "WARNING", "ERROR", "ERROR", "CRITICAL"],
        )

    def test_wayland_text_input_is_only_debug(self):
        name = "qt.qpa.wayland.textinput"
        with self.assertLogs(name, logging.DEBUG) as logs:
            handle(QtMsgType.QtWarningMsg, context(name), "probe")
        self.assertEqual(logs.records[0].levelname, "DEBUG")

    def test_unnamed_category_logs_as_qt(self):
        for category in (None, "", "default"):
            with self.assertLogs("qt", logging.DEBUG) as logs:
                handle(QtMsgType.QtWarningMsg, context(category), "probe")
            self.assertEqual(logs.records[0].name, "qt")

    def test_message_raised_while_logging_is_dropped(self):
        calls = []

        def log_again(*args):
            calls.append(args)
            handle(QtMsgType.QtWarningMsg, context("qt"), "nested")

        with patch.object(logging.Logger, "log", side_effect=log_again):
            handle(QtMsgType.QtWarningMsg, context("qt"), "outer")
        self.assertEqual(len(calls), 1)

    def test_logging_failure_does_not_reach_qt(self):
        with patch.object(logging.Logger, "log", side_effect=RuntimeError):
            handle(QtMsgType.QtWarningMsg, context("qt"), "probe")
        # The guard is released, so the next message is not lost.
        with self.assertLogs("qt", logging.DEBUG):
            handle(QtMsgType.QtWarningMsg, context("qt"), "after")


# The object is only destroyed while the interpreter tears the module down,
# which is after atexit callbacks have run.
_WARN_DURING_SHUTDOWN = """
from fsui.qt.qt import init_qt, qWarning

application = init_qt()


class WarnWhenDestroyed:
    def __del__(self):
        qWarning("late probe")


keep = WarnWhenDestroyed()
"""


class QtMessageShutdownTest(TestCase):
    def test_qt_message_during_shutdown_does_not_crash(self):
        # A separate process, because the failure is a segfault on exit.
        with tempfile.TemporaryDirectory() as home:
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    _WARN_DURING_SHUTDOWN,
                    # The child does not load conftest.py, so a local
                    # Portable.ini in the checkout would send it to the
                    # developer's real profile. --base-dir wins over it.
                    f"--base-dir={os.path.join(home, 'FS-UAE')}",
                ],
                cwd=Path(__file__).resolve().parents[2],
                env=dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen"),
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("late probe", result.stderr)
