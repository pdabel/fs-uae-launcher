"""The Serial Port option, with pseudo-terminals for serial ports and plain
sockets for FS-UAE and the other computer."""

import os
import socket
import sys
import time
from types import SimpleNamespace

import pytest

from fsbc.task import TaskFailure
from launcher import serial_port
from launcher.launcher_config import LauncherConfig
from launcher.launcherapp import AmigaLaunchTask
from launcher.netplay.link_cable import WHOLE_RUNS
from launcher.serial_port import (
    SERIAL_CONNECT,
    SERIAL_DEVICE,
    SERIAL_LISTEN,
    SerialConnection,
    SerialDevice,
    join_serial_port,
    parse_address,
    plug_in_serial_port,
    split_serial_port,
)

posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="needs pseudo-terminals"
)


@pytest.mark.parametrize(
    "value, kind, place",
    [
        ("/dev/ttyUSB0", SERIAL_DEVICE, "/dev/ttyUSB0"),
        ("tcp://0.0.0.0:1234", SERIAL_LISTEN, "0.0.0.0:1234"),
        ("tcp://127.0.0.1:5000/wait", SERIAL_LISTEN, "127.0.0.1:5000/wait"),
        ("tcp-connect://amiga:1234", SERIAL_CONNECT, "amiga:1234"),
        ("tcp-connect://", SERIAL_CONNECT, ""),
    ],
)
def test_a_value_survives_being_shown(value, kind, place):
    assert split_serial_port(value) == (kind, place)
    assert join_serial_port(kind, place) == value


@pytest.mark.parametrize("value", ["", "none", "None", " "])
def test_off(value):
    assert split_serial_port(value) == ("", "")
    config = {"serial_port": value}
    assert plug_in_serial_port(config) is None
    assert config == {"serial_port": value}


def test_it_stays_on_this_computer():
    # A device or an address of one player is wrong for the others.
    assert "serial_port" not in LauncherConfig.sync_keys_list
    assert "serial_port" not in LauncherConfig.checksum_keys
    # It has a control, so it is not a custom option.
    assert not LauncherConfig.is_custom_option("serial_port")
    assert "serial_port" in LauncherConfig.no_custom_config
    assert "serial_port" not in LauncherConfig.no_save_keys_set


def test_addresses():
    assert parse_address("amiga") == ("amiga", 1234)
    assert parse_address(" 192.168.1.20:5000 ") == ("192.168.1.20", 5000)
    assert parse_address("[::1]:5000") == ("::1", 5000)


@pytest.mark.parametrize(
    "text", ["", ":1234", "amiga:0", "amiga:70000", "amiga:x", "a b", "a/wait"]
)
def test_an_address_that_cannot_work_is_refused(text):
    with pytest.raises(ValueError, match="should look like"):
        plug_in_serial_port({"serial_port": f"tcp-connect://{text}"})


def test_fs_uae_waits_by_itself():
    config = {"serial_port": "tcp://0.0.0.0:1234"}
    assert plug_in_serial_port(config) is None
    assert config["serial_port"] == "tcp://0.0.0.0:1234"


def test_to_connect_fs_uae_waits_for_the_launcher():
    config = {"serial_port": "tcp-connect://amiga:1234"}
    connection = plug_in_serial_port(config)
    assert config["serial_port"] == f"tcp://127.0.0.1:{connection.port}"


# --- A serial port of this computer ------------------------------------------


@pytest.fixture
def terminal():
    """(the other end of the cable, the port, its path)"""
    other, port = os.openpty()
    yield other, port, os.ttyname(port)
    os.close(other)
    os.close(port)


@posix_only
def test_a_device_passes_bytes_as_they_are_while_fs_uae_runs(terminal):
    import termios

    other, port, path = terminal
    before = termios.tcgetattr(port)
    config = {"serial_port": path}
    device = plug_in_serial_port(config)
    assert config == {"serial_port": path}
    everything = bytes(range(256))  # no end of line: a terminal would wait
    seen = []

    def run_sequence():
        # FS-UAE opens it itself.
        opened = os.open(path, os.O_RDWR | os.O_NOCTTY)
        os.write(other, everything)
        seen.append(os.read(opened, 1000))
        os.write(opened, everything)
        seen.append(os.read(other, 1000))  # with nothing sent back
        os.close(opened)

    AmigaLaunchTask(SimpleNamespace(run_sequence=run_sequence), device).run()
    assert seen == [everything, everything]
    after = termios.tcgetattr(port)
    after[3] &= ~termios.PENDIN  # macOS sets it as it goes back to lines
    assert after == before


@posix_only
@pytest.mark.parametrize("name", ["missing", "private"])
def test_a_device_that_cannot_be_opened_is_said(tmp_path, monkeypatch, name):
    if name == "private":
        # A test that runs as root may open anything.
        def refuse(*_):
            raise PermissionError(13, "Permission denied")

        monkeypatch.setattr(serial_port.os, "open", refuse)
    ran = []
    task = AmigaLaunchTask(
        SimpleNamespace(run_sequence=lambda: ran.append(1)),
        SerialDevice(str(tmp_path / name)),
    )
    with pytest.raises(TaskFailure) as failure:
        task.run()
    assert str(tmp_path / name) in failure.value.message
    assert ("dialout" in failure.value.message) == (name == "private")
    assert not ran


def test_windows_has_no_devices(monkeypatch):
    monkeypatch.setattr(serial_port.sys, "platform", "win32")
    with pytest.raises(TaskFailure, match="Windows"):
        SerialDevice("COM1").start()


# --- Connecting to another computer -------------------------------------------


def listen(port=0):
    server = socket.create_server(("127.0.0.1", port))
    server.settimeout(10)
    return server


def accept(server):
    connection, _ = server.accept()
    connection.settimeout(10)
    return connection


def receive(connection, size):
    data = b""
    while len(data) < size:
        part = connection.recv(size - len(data))
        assert part, "disconnected"
        data += part
    return data


@pytest.fixture
def line(monkeypatch):
    """(SerialConnection, where FS-UAE waits, where the other one does)"""
    monkeypatch.setattr(serial_port, "LOCAL_RETRY_SECONDS", 0.05)
    monkeypatch.setattr(serial_port, "REMOTE_RETRY_SECONDS", 0.05)
    with listen() as other:
        connection = SerialConnection(*other.getsockname())
        with listen(connection.port) as fs_uae:
            connection.start()
            yield connection, fs_uae, other
            connection.stop()
            assert not connection.is_alive()


def test_bytes_go_both_ways(line):
    _, fs_uae, other = line
    with accept(fs_uae) as here, accept(other) as there:
        # What FS-UAE sends just before the line is up may be lost, so the
        # other one begins: once that has arrived, it is up.
        everything = bytes(range(256)) * 4
        there.sendall(everything)
        assert receive(here, len(everything)) == everything
        here.sendall(everything[::-1])
        assert receive(there, len(everything)) == everything[::-1]


def test_a_packet_in_parts_arrives_whole(line, monkeypatch):
    monkeypatch.setattr(serial_port, "HOLD_SECONDS", 0.5)
    _, fs_uae, other = line
    with accept(fs_uae) as here, accept(other) as there:
        for sender, receiver in ((there, here), (here, there)):
            sender.sendall(b"one ")
            time.sleep(0.05)
            sender.sendall(b"packet")
            assert receiver.recv(100) == b"one packet"


def test_nothing_is_held_if_fs_uae_sends_packets_whole(monkeypatch, tmp_path):
    monkeypatch.setattr(serial_port, "HOLD_SECONDS", 60)
    log = tmp_path / "fs-uae.log.txt"
    log.write_bytes(WHOLE_RUNS)
    with listen() as other:
        connection = SerialConnection(*other.getsockname(), str(log))
        with listen(connection.port) as fs_uae:
            connection.start()
            with accept(fs_uae) as here, accept(other) as there:
                there.sendall(b"hello")
                assert receive(here, 5) == b"hello"
                here.sendall(b"hello")
                assert receive(there, 5) == b"hello"
            connection.stop()
            assert not connection.is_alive()


def test_it_comes_back_when_either_end_does(line):
    _, fs_uae, other = line
    here = accept(fs_uae)
    accept(other).close()  # the other FS-UAE quits
    with accept(other) as there:
        there.sendall(b"again")
        assert receive(here, 5) == b"again"
        here.close()
        with accept(fs_uae) as here:
            there.sendall(b"hello")
            assert receive(here, 5) == b"hello"


def test_the_other_computer_may_start_later(monkeypatch):
    monkeypatch.setattr(serial_port, "LOCAL_RETRY_SECONDS", 0.05)
    monkeypatch.setattr(serial_port, "REMOTE_RETRY_SECONDS", 0.05)
    port = serial_port.free_local_port()
    connection = SerialConnection("127.0.0.1", port)
    with listen(connection.port) as fs_uae:
        connection.start()
        with accept(fs_uae) as here:
            here.sendall(b"to nobody")
            time.sleep(0.2)
            with listen(port) as other, accept(other) as there:
                time.sleep(0.2)
                here.sendall(b"hello")
                assert receive(there, 5) == b"hello"
        connection.stop()
    assert not connection.is_alive()


def test_it_waits_for_fs_uae_before_it_connects():
    with listen() as other:
        other.settimeout(0.3)
        connection = SerialConnection(*other.getsockname())
        connection.start()
        with pytest.raises(TimeoutError):
            other.accept()
        connection.stop()
    assert not connection.is_alive()
