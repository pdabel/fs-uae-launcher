"""The Serial Port option: what the emulated serial port is plugged into.

It is kept in serial_port, FS-UAE's own option, so that a value written by
hand shows up in the launcher and a saved configuration works without it:

    /dev/ttyUSB0             a serial port of this computer
    tcp://0.0.0.0:1234       FS-UAE waits for a connection there
    tcp-connect://host:1234  FS-UAE connects to another computer

FS-UAE has no such thing as the last: with TCP it can only wait. The launcher
makes that connection, and joins it to an FS-UAE that waits on this computer.
See "Serial port" in docs/architecture.md.

Nothing here has a user interface. What goes over the line is never logged.
"""

import contextlib
import logging
import os
import select
import socket
import sys
import threading
import time
from typing import Any

from fsbc.task import TaskFailure
from launcher.i18n import gettext
from launcher.netplay.link_cable import (
    HOLD_SECONDS,
    POLL_SECONDS,
    acknowledge_at_once,
    free_local_port,
    send_at_once,
    writes_whole_runs,
)
from launcher.netplay.lobby_servers import format_lobby, parse_lobby

logger = logging.getLogger(__name__)

# The ways to plug it in, in the order that they are shown.
SERIAL_DEVICE = "device"
SERIAL_LISTEN = "listen"
SERIAL_CONNECT = "connect"

LISTEN_PREFIX = "tcp://"
CONNECT_PREFIX = "tcp-connect://"

# The port FS-UAE uses if none is given.
DEFAULT_PORT = 1234
DEFAULT_LISTEN_ADDRESS = f"0.0.0.0:{DEFAULT_PORT}"

LOCAL_RETRY_SECONDS = 0.5
REMOTE_RETRY_SECONDS = 2.0
LOCAL_TIMEOUT = 0.2
REMOTE_TIMEOUT = 3.0


def split_serial_port(value):
    """serial_port -> (how it is plugged in, where), or ("", "") if it is
    not. join_serial_port() gives the same value back."""
    value = value.strip()
    if value.lower() in ("", "none"):
        return "", ""
    for kind, prefix in (
        (SERIAL_CONNECT, CONNECT_PREFIX),
        (SERIAL_LISTEN, LISTEN_PREFIX),
    ):
        if value.lower().startswith(prefix):
            return kind, value[len(prefix) :]
    return SERIAL_DEVICE, value


def join_serial_port(kind, where):
    where = where.strip()
    if kind == SERIAL_CONNECT:
        return CONNECT_PREFIX + where
    if kind == SERIAL_LISTEN:
        return LISTEN_PREFIX + where
    return where


def default_serial_device():
    """One that this computer is likely to have: a USB adapter, or else the
    first built-in port."""
    import glob

    for pattern in ("/dev/ttyUSB*", "/dev/ttyACM*", "/dev/cu.usbserial*"):
        found = sorted(glob.glob(pattern))
        if found:
            return found[0]
    return "/dev/ttyS0"


def parse_address(text):
    """host[:port] -> (host, port); ValueError, for the user, if it isn't."""
    text = text.strip()
    try:
        host, port = parse_lobby(text, DEFAULT_PORT)
    except ValueError:
        host, port = "", 0
    if (
        not host
        or any(c.isspace() or c in "/[]" for c in host)
        or not 1 <= port <= 65535
    ):
        raise ValueError(
            gettext(
                "The serial port is set to connect to another computer, but "
                "its address is missing or not valid. It should look like "
                "192.168.1.20:1234."
            )
        )
    return host, port


def plug_in_serial_port(config, emulator_log=None):
    """Get serial_port ready for FS-UAE, which logs to emulator_log. Returns
    what must be started and stopped around it, or None. Raises ValueError, with a message for the
    user, if it can't work."""
    kind, where = split_serial_port(config.get("serial_port", ""))
    if kind == SERIAL_DEVICE:
        return SerialDevice(where)
    if kind == SERIAL_CONNECT:
        connection = SerialConnection(*parse_address(where), emulator_log)
        config["serial_port"] = f"{LISTEN_PREFIX}127.0.0.1:{connection.port}"
        return connection
    return None


class SerialDevice:
    """Sets a serial port up as FS-UAE needs it, for as long as it runs.

    FS-UAE opens it and sets only the speed. By default a port is set up for
    a terminal: it holds back what it receives until the end of a line, sends
    it back, and changes some of it. So the launcher turns that off, and keeps
    the port open so that it stays off."""

    def __init__(self, path):
        self._path = path
        self._descriptor: int | None = None
        self._before: list[Any] | None = None

    def start(self):
        if sys.platform == "win32":
            raise TaskFailure(
                gettext(
                    "FS-UAE cannot use a serial port of this computer on "
                    "Windows. Choose one of the TCP connections for Serial "
                    "Port, or turn it off."
                )
            )
        import termios
        import tty

        try:
            # Without O_NONBLOCK this waits for a modem to answer.
            self._descriptor = os.open(
                self._path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK
            )
            if os.isatty(self._descriptor):
                self._before = termios.tcgetattr(self._descriptor)
                tty.setraw(self._descriptor)
                attributes = termios.tcgetattr(self._descriptor)
                # No modem to wait for, and no RTS/CTS: games that use those
                # lines do so themselves.
                attributes[2] |= termios.CLOCAL | termios.CREAD
                attributes[2] &= ~termios.CRTSCTS
                termios.tcsetattr(
                    self._descriptor, termios.TCSANOW, attributes
                )
                termios.tcflush(self._descriptor, termios.TCIOFLUSH)
        except (OSError, termios.error) as e:
            self.stop()
            reason = e.args[1] if len(e.args) > 1 else str(e)
            message = gettext(
                "Could not open the serial port {path}: {reason}."
            ).format(path=self._path, reason=reason)
            if isinstance(e, PermissionError):
                message += "\n\n" + gettext(
                    "On most Linux systems, your user must be in the group "
                    "dialout or uucp to use it."
                )
            raise TaskFailure(message) from e
        logger.info(f"serial port {self._path!r} is ready for FS-UAE")

    def stop(self):
        if self._descriptor is None:
            return
        if self._before is not None:
            import termios

            # Fails if it was unplugged, and then nothing needs it.
            with contextlib.suppress(OSError, termios.error):
                termios.tcsetattr(
                    self._descriptor, termios.TCSANOW, self._before
                )
        os.close(self._descriptor)
        self._descriptor = self._before = None


class LineEnd:
    """One of the two connections that SerialConnection joins."""

    def __init__(self, name, address, timeout, retry_seconds):
        self.name = name
        self.address = address
        self.timeout = timeout
        self.retry_seconds = retry_seconds
        self.retry_at = 0.0
        self.connection: socket.socket | None = None
        self.failure_logged = False
        self.held = b""  # for this end, until release_at
        self.release_at = 0.0

    def connect(self):
        try:
            connection = socket.create_connection(
                self.address, timeout=self.timeout
            )
        except OSError as e:
            self.retry_at = time.monotonic() + self.retry_seconds
            if not self.failure_logged:
                self.failure_logged = True
                logger.info(f"no connection to {self.name} yet: {e}")
            return
        send_at_once(connection)
        acknowledge_at_once(connection)
        self.connection = connection
        self.failure_logged = False
        logger.info(f"serial port connected to {self.name}")

    def read(self):
        """What has arrived, or None when there is nothing."""
        assert self.connection is not None
        try:
            data = self.connection.recv(4096)
            acknowledge_at_once(self.connection)
        except BlockingIOError:
            return None
        except OSError:
            data = b""
        if not data:
            self.disconnect()
            return None
        return data

    def discard_waiting(self):
        """Lose what was sent while nothing was at the other end, as on a
        real cable."""
        while self.connection is not None and self.read():
            pass

    def hold(self, data, now, seconds):
        """Keep data for a moment, so that a game's packet arrives whole; see
        HOLD_SECONDS."""
        if self.connection is None:
            return
        if not self.held:
            self.release_at = now + seconds
        self.held += data
        self.release(now)

    def release(self, now):
        if not self.held or now < self.release_at:
            return
        held, self.held = self.held, b""
        if self.connection is None:
            return
        try:
            whole = self.connection.send(held) == len(held)
        except OSError:  # also when it has read nothing for long
            whole = False
        if not whole:
            self.disconnect()

    def disconnect(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
            self.retry_at = time.monotonic() + self.retry_seconds
            logger.info(f"serial port disconnected from {self.name}")
        self.held = b""


class SerialConnection(threading.Thread):
    """Joins the FS-UAE on this computer to one that waits on another, or to
    anything else that speaks plain TCP. It keeps trying until it is stopped,
    so either may be started first.

    Packets are put together here in both directions: the other end may be an
    FS-UAE with no launcher in between. An FS-UAE with our patch does so
    itself. Whether it has the patch can only be known of the one on this
    computer, which logs to emulator_log; the other is taken to be the same."""

    def __init__(self, host, port, emulator_log=None):
        super().__init__(name="serial-connection", daemon=True)
        self.port = free_local_port()  # where FS-UAE must wait
        self._local = LineEnd(
            "FS-UAE",
            ("127.0.0.1", self.port),
            LOCAL_TIMEOUT,
            LOCAL_RETRY_SECONDS,
        )
        self._remote = LineEnd(
            format_lobby(host, port),
            (host, port),
            REMOTE_TIMEOUT,
            REMOTE_RETRY_SECONDS,
        )
        self._emulator_log = emulator_log
        self._sends_whole = False  # known once it has been connected to
        self._stopped = threading.Event()

    def stop(self, timeout=2.0):
        """It is a daemon thread, so one that is busy connecting can be left
        to finish."""
        self._stopped.set()
        if self.is_alive():
            self.join(timeout)

    def run(self):
        try:
            while not self._stopped.is_set():
                self._turn()
        except Exception:
            logger.exception("the serial connection failed")
        finally:
            self._local.disconnect()
            self._remote.disconnect()

    def _turn(self):
        local, remote = self._local, self._remote
        if local.connection is None and time.monotonic() >= local.retry_at:
            local.connect()
            if local.connection is not None and self._emulator_log:
                self._sends_whole = writes_whole_runs(self._emulator_log)
                logger.info(f"FS-UAE sends packets whole: {self._sends_whole}")
        # Not before FS-UAE runs: the other end would talk to nobody.
        if (
            local.connection is not None
            and remote.connection is None
            and time.monotonic() >= remote.retry_at
        ):
            remote.connect()
            if remote.connection is not None:
                local.discard_waiting()
        now = time.monotonic()
        wait = POLL_SECONDS
        for end in (local, remote):
            end.release(now)
            if end.held:
                wait = min(wait, end.release_at - now)
        connections = [
            end.connection
            for end in (local, remote)
            if end.connection is not None
        ]
        if not connections:
            self._stopped.wait(POLL_SECONDS)
            return
        ready, _, _ = select.select(connections, [], [], wait)
        hold_seconds = 0 if self._sends_whole else HOLD_SECONDS
        for end, other in ((local, remote), (remote, local)):
            if end.connection is not None and end.connection in ready:
                data = end.read()
                if data:
                    other.hold(data, time.monotonic(), hold_seconds)
