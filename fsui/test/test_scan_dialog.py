from unittest.mock import Mock, patch

import fsui
from fsui.qt import QEvent
from launcher.launcher_signal import LauncherSignal
from .WidgetTestCase import WidgetTestCase


class TestKickstartStatusGroup(WidgetTestCase):
    def test_scan_done_after_window_closed(self):
        """A scan_done broadcast after the Scan dialog closed is harmless.

        The window's Qt widgets are deleted on close, but the Python group
        can outlive them (here the test holds it; in the launcher, reference
        cycles do). It must stop listening when its window closes, or the
        next scan_done -- such as Update Game Database -- touches a deleted
        QLabel.
        """
        from launcher.ui.scan import KickstartStatusGroup

        file_database = Mock()
        file_database.find_by_sha1.return_value = None
        with patch("launcher.ui.scan.fsgs") as fsgs:
            fsgs.file = file_database
            window = fsui.Window(None, title="Scan test")
            group = KickstartStatusGroup(window, "Amiga 500", "A500")
            window.show()

            # While the window is open, scan_done refreshes the icon.
            file_database.find_by_sha1.reset_mock()
            LauncherSignal.broadcast("scan_done")
            file_database.find_by_sha1.assert_called()

            window.close()
            self.application.sendPostedEvents(None, QEvent.Type.DeferredDelete)

            file_database.find_by_sha1.reset_mock()
            with self.assertNoLogs("fsbc.signal", level="ERROR"):
                LauncherSignal.broadcast("scan_done")
            file_database.find_by_sha1.assert_not_called()
        del group
