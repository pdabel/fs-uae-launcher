import logging
import threading

import fsui
from .WidgetTestCase import WidgetTestCase


class TestIntervalTimer(WidgetTestCase):
    def test_stopped_timer_can_be_released_on_another_thread(self):
        """A stopped timer has no Qt timer left for another thread to stop.

        The Scan dialog stops its timer when it closes, but Python's cyclic
        garbage collector can free the closed dialog later on any thread,
        such as the scanner's. Destroying a QObject that still has a running
        Qt timer from another thread logs "Timers cannot be stopped from
        another thread", and the launcher could then crash.
        """
        timer = fsui.IntervalTimer(1000)
        timer.activated.connect(lambda: None)
        timer.stop()
        holder = [timer]
        del timer

        def release():
            # The last reference goes here, so Qt destroys the object on
            # this thread.
            holder.clear()

        with self.assertNoLogs("qt", logging.WARNING):
            thread = threading.Thread(target=release)
            thread.start()
            thread.join()

    def test_stop_can_be_called_twice(self):
        timer = fsui.IntervalTimer(1000)
        timer.activated.connect(lambda: None)
        timer.stop()
        timer.stop()
