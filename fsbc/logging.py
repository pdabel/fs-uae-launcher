import os
import sys
import logging
import threading

import re
import time
from datetime import datetime, timezone
from typing import Optional, TextIO

import fsboot


def utc_timestamp(epoch: float) -> str:
    """ISO 8601, UTC, milliseconds, e.g. 2026-12-02T21:18:22.791Z. UTC keeps
    logs from different machines and time zones comparable."""
    t = datetime.fromtimestamp(epoch, timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def line_prefix(epoch: float) -> str:
    return f"[{utc_timestamp(epoch)}] - "


# using this lock to serialize logging from different threads
lock = threading.RLock()


class MultiplexedOutput:
    def __init__(self, *files):
        self.files = files

    def flush(self):
        with lock:
            for f in self.files:
                try:
                    f.flush()
                except Exception:
                    pass

    def isatty(self):
        return False

    def write(self, msg):
        with lock:
            for f in self.files:
                try:
                    f.write(msg)
                except Exception:
                    pass


class FileOutput(object):
    def __init__(self, file_obj):
        self.file = file_obj
        self.new_line = True
        # Set while a log record is written, so its line is stamped with
        # the time of the event rather than the time of writing.
        self.record_time: Optional[float] = None

    def flush(self):
        return self.file.flush()

    def isatty(self):
        return False

    def write(self, msg):
        if isinstance(msg, str):
            self.write(msg.encode("UTF-8"))
            return
        # Keep database passwords out of the log file.
        if b"database_password" in msg:
            return

        if self.new_line:
            t = self.record_time
            if t is None:
                t = time.time()
            self.file.write(line_prefix(t).encode("ASCII"))

        self.file.write(msg)
        self.new_line = msg.endswith(b"\n")


class NullOutput(object):
    def flush(self):
        pass

    def isatty(self):
        return False

    def write(self, msg):
        pass


# Matches "<name> <separator> <value>" where the name contains a secret-like
# word, e.g. password=x, --password=x, netplay_password = x, "host_token": "x".
# The match starts at the word; text before it (netplay_, --) is kept as is.
# The word may only be followed by "_" or "-" segments (host_token_2), so
# plain words such as "author" or "tokens: 3" are left alone. Segments are
# letters and digits only, so the pattern can't backtrack exponentially.
_SECRET_WORD = r"(?:password|token|authorization|auth(?!or)|email|username)"
_SECRET_SUFFIX = r"(?:[_-][A-Za-z0-9]+)*"
_SECRET_KEY_RE = re.compile(_SECRET_WORD + _SECRET_SUFFIX + "$", re.IGNORECASE)

_SECRET_RE = re.compile(
    r"""
    (?P<key>
        """
    + _SECRET_WORD
    + _SECRET_SUFFIX
    + r"""
        ["']?
        \s*[=:]\s*
    )
    (?P<value>
        # Quoted values may contain escaped quotes ("a\"b").
        "(?:[^"\\]|\\.)*" | '(?:[^'\\]|\\.)*'
        # An HTTP auth scheme is followed by the credential itself.
        | (?:Bearer|Basic|Digest|Token|Negotiate)\s+[^\s,;&)\]}"']+
        | [^\s,;&)\]}"']+
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)

# A whole quoted argument such as '--password=two words' (as in a printed
# argument list): everything up to the closing quote is the value, so a
# space or comma in the password can't end the match early.
_QUOTED_ARG_RE = re.compile(
    r"""
    (?P<quote>["'])
    (?P<key>
        -{0,2}(?:[A-Za-z0-9]+[:_-])*
        """
    + _SECRET_WORD
    + _SECRET_SUFFIX
    + r"""
        =
    )
    (?:\\.|(?!(?P=quote))[^\\])*
    (?P=quote)
    """,
    re.IGNORECASE | re.VERBOSE,
)


def is_secret_key(name: str) -> bool:
    """True for names such as netplay_password or GITHUB_TOKEN, using the
    same words redact_secrets masks. Callers log "***" instead of the value,
    since a value with spaces or commas can't be fully masked as text."""
    return _SECRET_KEY_RE.search(name) is not None


def redact_secrets(text: str) -> str:
    text = _QUOTED_ARG_RE.sub(
        lambda m: m.group("quote") + m.group("key") + "***" + m.group("quote"),
        text,
    )
    return _SECRET_RE.sub(lambda m: m.group("key") + "***", text)


class RedactSecrets(logging.Filter):
    """Masks secret values in log records; never drops a record."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        redacted = redact_secrets(message)
        if redacted != message:
            # Arguments may hold the secret, so keep only the final text.
            record.msg = redacted
            record.args = ()
        # getMessage() leaves out tracebacks and stacks, which can quote
        # secrets too. Formatters reuse a set exc_text instead of
        # formatting exc_info again, so the masked text is what gets
        # written.
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(
                record.exc_info
            )
        if record.exc_text:
            record.exc_text = redact_secrets(record.exc_text)
        if record.stack_info:
            record.stack_info = redact_secrets(record.stack_info)
        return True


class _LockedStreamHandler(logging.StreamHandler):
    """Writes under the module lock, like MultiplexedOutput does, so log
    lines and print() output from other threads are never interleaved."""

    def emit(self, record: logging.LogRecord) -> None:
        with lock:
            super().emit(record)


class _FileHandler(_LockedStreamHandler):
    """Stamps the record's line in the file with the record's own time,
    matching the console even for records replayed later."""

    def emit(self, record: logging.LogRecord) -> None:
        output = self.stream
        with lock:
            output.record_time = record.created
            try:
                super().emit(record)
            finally:
                output.record_time = None


class _ConsoleFormatter(logging.Formatter):
    # The file gets its prefix from FileOutput; the console needs its own.
    def __init__(self) -> None:
        super().__init__("%(levelname)s %(name)s: %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        return line_prefix(record.created) + super().format(record)


def _release_capture(stream: object) -> TextIO:
    """Undoes a previous capture so that calling setup_logging again does not
    stack outputs (and duplicate lines). Returns the original stream."""
    if isinstance(stream, MultiplexedOutput):
        *captured, original = stream.files
        for f in captured:
            if isinstance(f, FileOutput):
                try:
                    f.file.close()
                except Exception:
                    pass
        return original
    return stream  # type: ignore[return-value]


def _replay_early_records(
    handlers: list[logging.Handler], console_handler: logging.Handler
) -> None:
    """Writes out fsboot's start-up records (sys.path, base_dir, ...), which
    are logged before this setup runs and would otherwise be lost."""
    early = fsboot.early_records
    logging.getLogger("fsboot").removeHandler(early)
    for record in early.records:
        for handler in handlers:
            # Early warnings were already shown on the console.
            if (
                handler is console_handler
                and record.levelno >= logging.WARNING
            ):
                continue
            if record.levelno >= handler.level:
                handler.handle(record)
    early.records.clear()


def setup_logging(
    log_name: str, logs_dir: str, *, console: Optional[TextIO] = None
) -> None:
    sys.stdout = _release_capture(sys.stdout)
    sys.stderr = _release_capture(sys.stderr)
    if sys.platform == "win32" and "FS_FORCE_STDOUT" not in os.environ:
        # noinspection PyUnresolvedReferences
        if hasattr(sys, "frozen"):
            # or win32console.GetConsoleWindow() == 0:
            sys.stdout = NullOutput()
            sys.stderr = NullOutput()

    # Log records go to the console through this saved stream, never through
    # the captured sys.stdout, which would also copy them into the file.
    console_stream = console if console is not None else sys.stdout
    if console_stream is None:
        console_stream = NullOutput()  # type: ignore[assignment]

    log_file = os.path.join(logs_dir, log_name)
    file_output: Optional[FileOutput] = None
    try:
        f = open(log_file, "wb")
    except Exception:
        # use MultiplexedOutput here too, for the mutex handling
        sys.stdout = MultiplexedOutput(sys.stdout)
        sys.stderr = MultiplexedOutput(sys.stderr)
    else:
        file_output = FileOutput(f)
        sys.stdout = MultiplexedOutput(file_output, sys.stdout)
        sys.stderr = MultiplexedOutput(file_output, sys.stderr)

    file_formatter = logging.Formatter("%(levelname)s %(name)s: %(message)s")
    console_formatter = _ConsoleFormatter()
    redact = RedactSecrets()

    # Drop handlers installed earlier (by a previous call or another
    # library's basicConfig), otherwise every record would be printed twice.
    root = logging.getLogger()
    for old in root.handlers[:]:
        root.removeHandler(old)
    root.setLevel(logging.DEBUG)

    console_handler = _LockedStreamHandler(console_stream)
    console_handler.setLevel(
        logging.DEBUG if fsboot.get("debug_logging") else logging.INFO
    )
    handlers: list[logging.Handler] = [console_handler]
    if file_output is not None:
        # The same FileOutput as the stdout capture: shared timestamp prefix
        # and ordering with stray print() output.
        file_handler = _FileHandler(file_output)  # type: ignore
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(file_formatter)
        handlers.append(file_handler)
    console_handler.setFormatter(console_formatter)
    for handler in handlers:
        handler.addFilter(redact)
        root.addHandler(handler)
    _replay_early_records(handlers, console_handler)

    for noisy in ("urllib3", "PIL", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    logging.captureWarnings(True)

    logger = logging.getLogger(__name__)
    if file_output is not None:
        logger.info("Logging to %s", log_file)
    else:
        logger.warning("Could not open log file %s", log_file)
