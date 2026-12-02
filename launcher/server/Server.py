import atexit
import errno
import json
import logging
import queue
import subprocess
import threading
from os import path

import fsboot
from fsgs.plugins.pluginexecutablefinder import (
    PluginExecutableFinder,
    get_exe_name,
)

logger = logging.getLogger(__name__)

# Name of the netplay server executable. The plugin directory it is packaged
# in is defined by known_executables in pluginexecutablefinder.py.
EXECUTABLE_NAME = "fsnp-server"

# How long to wait for the server to report that it is listening before
# giving up on it.
READY_TIMEOUT = 10.0

# How long to wait for the server to exit on its own after being asked to
# stop, before killing it.
STOP_TIMEOUT = 2.0

# Log file the server appends to, in the launcher's usual logs directory.
# This is not just a convenience: fsbc.logging replaces sys.stdout/stderr
# with NullOutput in frozen builds, and a packaged launcher started without
# a console has no usable stderr for the child to inherit, so the log file
# is the only place server output reliably ends up.
LOG_NAME = "fsnp-server.log.txt"

# What to run to produce the development-mode binary. Packaged builds get it
# from fsbuild/build.sh, which drops it beside the launcher executable.
BUILD_HINT = (
    "cd fsnp-server && go build -o fsnp-server ./cmd/fsnp-server"
    ". If Go is not installed, on Debian/Ubuntu install it first with: "
    "sudo apt install golang-go; on macOS with Homebrew: brew install go"
    ". Alternatively, install Go from https://go.dev/dl/"
)


class ServerError(Exception):
    """The netplay server could not be found, started, or did not come up."""


class PortInUseError(ServerError):
    """The netplay server could not listen because its port is in use."""

    def __init__(self, port, message):
        super().__init__(message)
        self.port = port


def log_file_path():
    """Path the server should append its log to, or None if unavailable."""
    try:
        from fsgs.FSGSDirectories import FSGSDirectories

        return path.join(FSGSDirectories.get_logs_dir(), LOG_NAME)
    except Exception:
        logger.exception("Could not find the netplay server log path")
        return None


def find_server_executable():
    """Locate the fsnp-server binary.

    Uses the same PluginExecutableFinder as every emulator driver. In a
    packaged build fsbuild/build.sh puts the binary next to the launcher
    executable, which the finder's side-by-side branch picks up; a copy
    installed under System/FS-UAE-Netplay-Server/<OS>/<Arch>/ is found too,
    with the .exe suffix on Windows.

    Development mode needs one extra check first: the finder's dev-mode
    branch looks for a *sibling* project directory, which is how fs-uae and
    the other plugins are checked out, but the Go module for this server is
    nested inside this repository (fsnp-server/) instead. See "Locating the
    binary" in docs/netplay-go-server-design.md.
    """
    if fsboot.development():
        exe_file = path.join(
            fsboot.executable_dir(),
            "fsnp-server",
            get_exe_name(EXECUTABLE_NAME),
        )
        if path.isfile(exe_file):
            return path.normpath(exe_file)
        logger.debug("Netplay server is not built at %s", exe_file)
    return PluginExecutableFinder().find_executable(EXECUTABLE_NAME)


class Server:
    def __init__(
        self,
        port,
        players,
        password,
        lobby=False,
        public_addresses="",
        presence=False,
        name="",
    ):
        """A local fsnp-server.

        By default it runs one game for players with password. With lobby
        it is a lobby instead, as /hostgame and the Net Play tab use:
        games are created over its HTTP API on the same port, and players
        and password only describe the game the launcher is about to
        create. Players are told public_addresses (comma-separated) rather
        than the name the launcher reaches the lobby by, which is this
        machine's loopback. presence shows launchers browsing the lobby
        who else is, and name is what they call it.
        """
        self.port = port
        self.players = players
        self.password = password
        self.lobby = lobby
        self.public_addresses = public_addresses
        self.presence = presence
        self.name = name
        self.process = None

    def start(self):
        """Start the netplay server and wait until it is listening.

        Raises PortInUseError if its port is in use, and ServerError if the
        executable cannot be found or launched, if it exits immediately for
        any other reason, or if it does not report that it is listening
        within READY_TIMEOUT.
        """
        exe_file = find_server_executable()
        if exe_file is None:
            message = f"Could not find the {EXECUTABLE_NAME} executable"
            if fsboot.development():
                # Running from a checkout: the binary is not built yet. Say
                # what to run rather than leaving it to be looked up.
                message += f". Build it with: {BUILD_HINT}"
            else:
                message += (
                    ". Reinstall the netplay server or the launcher package "
                    "that includes it"
                )
            raise ServerError(message)
        args = [
            exe_file,
            f"--port={self.port}",
            # Stop the server if the launcher goes away without closing it.
            "--exit-on-stdin-close",
        ]
        if self.lobby:
            args.append("--lobby")
            if self.public_addresses:
                args.append(f"--public-addresses={self.public_addresses}")
            if self.presence:
                args.append("--presence")
            if self.name:
                args.append(f"--name={self.name}")
        else:
            args.append(f"--players={self.players}")
            if self.password:
                args.append(f"--password={self.password}")
        log_file = log_file_path()
        if log_file:
            args.append(f"--log-file={log_file}")
            logger.debug("Netplay server log: %s", log_file)
        # The game password must not reach the console or the log file.
        shown_args = [
            "--password=***" if arg.startswith("--password=") else arg
            for arg in args
        ]
        logger.debug("Starting netplay server, args = %s", shown_args)
        # The server logs to stderr, which is inherited so its output shows
        # up alongside the launcher's own. Only the readiness line goes to
        # stdout, so this pipe cannot fill up and block the server.
        try:
            self.process = subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                close_fds=True,
            )
        except OSError as e:
            message = f"Could not launch netplay server {exe_file!r}: {e}."
            if e.errno in (errno.EACCES, errno.EPERM):
                message += (
                    " Check that this is a server executable file, that you "
                    "have permission to run it, and that its filesystem "
                    "allows execution."
                )
            elif e.errno == errno.ENOENT:
                message += (
                    " The executable or its required loader is missing. "
                    "Rebuild or reinstall the server for your operating "
                    "system."
                )
            elif e.errno == errno.ENOEXEC:
                message += (
                    " Rebuild or reinstall the server for your operating "
                    "system and CPU architecture."
                )
            else:
                message += (
                    " Check the operating-system error above and repair or "
                    "reinstall the server."
                )
            if fsboot.development():
                message += f" To build it from this checkout: {BUILD_HINT}"
            raise ServerError(message) from e
        atexit.register(self.stop)
        self.__wait_until_listening()

    def __wait_until_listening(self):
        line = self.__read_ready_line()
        try:
            event = json.loads(line)
        except ValueError:
            self.stop()
            raise ServerError(
                f"Unexpected output from netplay server: {line!r}"
            )
        if event.get("event") == "error":
            # The server could not listen and has exited; it says why.
            self.stop()
            message = event.get("message") or line
            if event.get("reason") == "address_in_use":
                raise PortInUseError(self.port, message)
            raise ServerError(f"Netplay server could not start: {message}")
        if event.get("event") != "listening":
            self.stop()
            raise ServerError(
                f"Netplay server did not start listening: {line!r}"
            )
        # With an explicit port the server either binds it or fails, so this
        # is a consistency check rather than a lookup. It does matter if
        # --port=0 is ever used, where the server picks the port itself.
        port = event.get("port")
        if port and int(port) != int(self.port):
            logger.info("Netplay server is listening on port %s", port)
            self.port = int(port)
        logger.info("Netplay server is listening on port %s", self.port)

    def __read_ready_line(self):
        """Read the server's one-line readiness event from stdout.

        Reads in a thread so a server that comes up but never prints cannot
        block the caller (the UI thread) indefinitely.
        """
        result = queue.Queue(maxsize=1)

        def read():
            try:
                result.put(self.process.stdout.readline())
            except Exception as e:
                result.put(e)

        thread = threading.Thread(
            target=read, name="fsnp-server-ready", daemon=True
        )
        thread.start()
        try:
            line = result.get(timeout=READY_TIMEOUT)
        except queue.Empty:
            self.stop()
            raise ServerError(
                "Netplay server did not report that it was listening "
                f"within {READY_TIMEOUT:g} seconds"
            )
        if isinstance(line, Exception):
            self.stop()
            raise ServerError(f"Could not read from netplay server: {line}")
        if not line:
            # EOF on stdout: the server exited instead of starting up. Its
            # own error message has already gone to stderr.
            returncode = self.process.wait(timeout=STOP_TIMEOUT)
            self.process = None
            raise ServerError(f"Netplay server exited with code {returncode}")
        return line.decode("UTF-8", "replace").strip()

    def stop(self):
        """Ask the server to stop, and wait briefly for it to exit."""
        process = self.process
        if process is None:
            return
        self.process = None
        if process.poll() is not None:
            return
        logger.debug("Server.stop")
        try:
            # Closing stdin makes the server cancel its context: it sends
            # ERROR_GAME_STOPPED to any connected players, then exits.
            if process.stdin is not None:
                process.stdin.close()
        except Exception:
            logger.exception("Could not close the netplay server's input")
        try:
            process.wait(timeout=STOP_TIMEOUT)
            return
        except subprocess.TimeoutExpired:
            logger.warning(
                "Netplay server did not exit on its own, killing it"
            )
        except Exception:
            logger.exception("Could not wait for the netplay server to exit")
        try:
            process.kill()
        except Exception:
            logger.exception("Could not kill the netplay server")

    def kill(self):
        """Deprecated alias for stop(), which shuts the server down cleanly."""
        self.stop()
