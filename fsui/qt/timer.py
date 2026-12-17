import logging

import fsui.qt

logger = logging.getLogger(__name__)


class IntervalTimer(fsui.qt.QObject):

    activated = fsui.qt.QSignal()

    def __init__(self, interval):
        super().__init__()
        self._timer_id = self.startTimer(interval)

    # noinspection PyPep8Naming
    def timerEvent(self, _):
        self.activated.emit()

    def stop(self):
        # Kill the Qt timer here, on the thread that started it. Python's
        # garbage collector can free this object later on any thread, and Qt
        # can't stop a running timer from another thread: it warns, and the
        # launcher could then crash.
        if not self._timer_id:
            return
        logger.debug("Stop")
        self.killTimer(self._timer_id)
        self._timer_id = 0
        self.activated.disconnect()
