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


class TestScanDialogClosesWithParent(WidgetTestCase):
    """Quitting the launcher with the Scan dialog open.

    Qt deletes a child window with its parent without a closeEvent, so the
    dialog must close itself when its parent closes. Otherwise its timer
    keeps running and a scan in progress gets no stop request.
    """

    def open_dialog(self, fsgs):
        from launcher.ui.scan import ScanDialog

        fsgs.file.find_by_sha1.return_value = None
        parent = fsui.Window(None, title="Launcher test")
        parent.show()
        dialog = ScanDialog(parent)
        dialog.show()
        return parent, dialog

    def test_parent_close_stops_timer_and_scan(self):
        from launcher.scanner import Scanner

        with patch("launcher.ui.scan.fsgs") as fsgs, patch.object(
            Scanner, "stop_flag", False
        ):
            parent, dialog = self.open_dialog(fsgs)

            parent.close()
            self.application.sendPostedEvents(None, QEvent.Type.DeferredDelete)

            self.assertTrue(Scanner.stop_flag)
            self.assertEqual(dialog.timer._timer_id, 0)

    def test_dialog_closed_first_stops_following_parent(self):
        from launcher.scanner import Scanner

        with patch("launcher.ui.scan.fsgs") as fsgs, patch.object(
            Scanner, "stop_flag", False
        ):
            parent, dialog = self.open_dialog(fsgs)
            dialog.close()
            self.application.sendPostedEvents(None, QEvent.Type.DeferredDelete)

            # The dialog's Qt window is gone; closing the parent must not
            # try to close it again.
            with patch.object(dialog, "close") as close:
                parent.close()
                self.application.sendPostedEvents(
                    None, QEvent.Type.DeferredDelete
                )
            close.assert_not_called()
