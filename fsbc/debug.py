import logging
import os
import sys
import threading
import traceback
from .signal import Signal

logger = logging.getLogger(__name__)
main_thread_id = threading.current_thread().ident
already_run = False


def is_running_in_debugger():
    return bool(sys.gettrace())


def enable_exception_handler(force=False):
    global already_run
    if already_run:
        return
    already_run = True

    if not force and is_running_in_debugger():
        logger.debug(
            "running in debugger, not enabling exception handler after all."
        )
        return False

    sys.excepthook = _handle_exception
    _enable_thread_exception_handler()
    return True


def _enable_thread_exception_handler():
    def run():
        self = threading.current_thread()
        try:
            self._run_()
        except BaseException:
            _handle_exception(*sys.exc_info())

    def set_ident(self):
        self._run_ = self.run
        self.run = run
        self._set_ident_()

    # noinspection PyProtectedMember
    threading.Thread._set_ident_ = threading.Thread._set_ident
    threading.Thread._set_ident = set_ident


def _handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        logger.info("handle_exception: KeyboardInterrupt caught")
        sys.exit(1)

    tb = traceback.extract_tb(exc_traceback)
    filename, line, function, dummy = tb.pop()
    try:
        filename = str(filename)
    except Exception:
        pass
    filename = os.path.basename(filename)
    thread = threading.current_thread()
    error_id = f"{exc_type.__name__}:{filename}:{function}:{line}"

    backtrace_string = "".join(
        traceback.format_exception(exc_type, exc_value, exc_traceback)
    )

    if logging.getLogger().handlers:
        logger.critical(
            f"Unhandled exception in thread {thread.name}: {error_id}",
            exc_info=(exc_type, exc_value, exc_traceback),
        )
    else:
        # Logging is not set up, which only happens when fsbc.init skips it.
        # Write the text directly, since the logger would just fall back to
        # logging.lastResort.
        message = (
            f"\nUnhandled exception detected in thread {thread.name}:"
            f"\n  {error_id}\n"
        )
        _write_to_stderr(message + backtrace_string)

    if thread.ident == main_thread_id:
        try:
            Signal("quit").notify()
        except Exception:
            logger.exception("Could not send the quit signal")


def _write_to_stderr(text):
    # sys.__stderr__ is None in windowless builds. The hook must never raise.
    try:
        from .logging import redact_secrets

        stream = sys.__stderr__
        if stream is not None:
            stream.write(redact_secrets(text))
            stream.flush()
    except Exception:
        pass
