import logging

import fsui.qt

logger = logging.getLogger(__name__)


class IntervalTimer(fsui.qt.QObject):

    activated = fsui.qt.QSignal()

    def __init__(self, interval):
        super().__init__()
        self.startTimer(interval)

    def __del__(self):
        logger.debug("IntervalTimer.__del__ %s", self)

    # noinspection PyPep8Naming
    def timerEvent(self, _):
        self.activated.emit()

    def stop(self):
        logger.debug("Stop")
        self.activated.disconnect()
