from fsbc.signal import Signal
from .contextaware import ContextAware


# noinspection PyMethodMayBeStatic
class SignalContext(ContextAware):
    def __init__(self, context):
        ContextAware.__init__(self, context)

    def signal_name(self, signal):
        return f"fsgs:{signal}"

    def connect(self, signal, listener):
        Signal(self.signal_name(signal)).connect(listener)

    def disconnect(self, signal, listener):
        Signal(self.signal_name(signal)).disconnect(listener)

    def emit(self, signal, args):
        Signal(self.signal_name(signal)).notify(*args)

    def notify(self, signal, args):
        return self.emit(signal, args)

    def process(self):
        Signal.process_all_signals()
