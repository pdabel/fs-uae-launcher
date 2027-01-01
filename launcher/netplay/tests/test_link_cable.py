"""The launcher's end of a linked game: AmigaEnd on its own, and LinkCable
between simulated Amigas and a real fsnp-server.

A simulated Amiga speaks as the driver in a game does, over a socket that it
listens on as FS-UAE does.
"""

import random
import socket
import struct
import threading
import time

import pytest

from launcher.netplay import link_cable
from launcher.netplay.link_cable import (
    ASK_CLOSE,
    ASK_HELLO,
    ASK_PICTURE,
    ASK_STEP,
    CABLE,
    HOLD_SECONDS,
    LATE,
    LEFT,
    LINKED,
    LINK_SERIAL,
    LOST,
    MAX_AHEAD,
    MAX_LATENESS,
    OTHER_BYTES,
    OTHER_CONTROLS,
    OTHER_STEP,
    PING,
    AmigaEnd,
    CableEnd,
    LinkCable,
    LinkProtocolError,
    LinkedRound,
    NineBitBugWatch,
    free_local_port,
    handshake,
    with_check,
    writes_whole_runs,
)
from launcher.netplay.lobby_client import LobbyClient

LINKED_KEYS = ["amiga_model"]


# --- AmigaEnd ----------------------------------------------------------------


class Bench:
    """An AmigaEnd with an Amiga's questions, and what it sent both ways."""

    def __init__(self):
        self.answers: list[list[int]] = []
        self.told: list[bytes] = []
        self.said: list[tuple[str, bool]] = []
        self.number = 0
        self.now = 0.0
        self.end = AmigaEnd(
            self.answered,
            self.told.append,
            lambda text, warning: self.said.append((text, warning)),
        )

    def answered(self, data):
        assert len(data) == 6 and with_check(data[:-1]) == data
        self.answers.append(list(data[1:5]))

    def ask(self, kind, value=0, again=False):
        """Ask as the Amiga does; returns what was answered at once."""
        if not again:
            self.number = (self.number + 1) % 32
        self.answers.clear()
        self.end.receive(with_check([kind | self.number, value]), self.now)
        return list(self.answers)

    def hello(self, again=False):
        return self.ask(ASK_HELLO, link_cable.HELLO_VERSION, again)

    def deliver(self, kind, *data):
        self.answers.clear()
        self.end.deliver(kind, bytes(data), self.now)
        return list(self.answers)

    def late(self, pictures, lateness):
        self.end.deliver(LATE, struct.pack(">IB", pictures, lateness), 0.0)

    def link(self, slot=0, players=2, lateness=1):
        assert self.hello() == [[0, 0, 0, 0]]
        self.deliver(LINKED, 7, slot, players)
        self.late(0, lateness)
        assert self.hello() == [[players | slot << 2, 0, 0, 0]]
        self.told.clear()


@pytest.fixture
def bench():
    return Bench()


def test_handshake_layout():
    game_id = "01234567-89ab-4cde-8f01-23456789abcd"
    token = "0123456789abcdef" * 2
    data = handshake(game_id, 2, token)
    assert data == b"FSLK\x01\x02" + game_id.encode() + token.encode()
    assert len(data) == 74


def test_looking_is_told_once_and_ends(bench):
    for _ in range(3):
        assert bench.hello() == [[0, 0, 0, 0]]
    assert bench.told == [b"\x01"]
    bench.now = 0.5
    bench.end.tick(bench.now)
    assert bench.told == [b"\x01"]
    bench.now = 2.0
    bench.end.tick(bench.now)  # it stopped asking
    assert bench.told == [b"\x01", b"\x02"]
    # A round that crossed with that is left again.
    bench.deliver(LINKED, 9, 0, 2)
    assert bench.told[-1] == b"\x05\x09"
    assert bench.end.round is None


def test_controls_are_everyones_from_some_pictures_ago(bench):
    bench.link(slot=1, players=3, lateness=2)
    # The first two use none, so nothing needs to have arrived.
    assert bench.ask(ASK_PICTURE, 11) == [[3 | 1 << 2, 0, 0, 0]]
    assert bench.ask(ASK_PICTURE, 12) == [[3 | 1 << 2, 0, 0, 0]]
    assert bench.told == [b"\x03\x07\x0b", b"\x03\x07\x0c"]
    # The third waits for both others' first.
    assert bench.ask(ASK_PICTURE, 13) == []
    assert bench.deliver(OTHER_CONTROLS, 0, 21) == []
    assert bench.deliver(OTHER_CONTROLS, 2, 31) == [[3 | 1 << 2, 21, 11, 31]]


def test_steps_are_never_late(bench):
    bench.link(lateness=5)
    assert bench.ask(ASK_STEP, 1) == []
    assert bench.told == [b"\x04\x07\x01"]
    assert bench.deliver(OTHER_CONTROLS, 1, 99) == []
    assert bench.deliver(OTHER_STEP, 1, 2) == [[2, 1, 2, 0]]


def test_a_picture_waits_for_the_first_lateness(bench):
    bench.hello()
    bench.deliver(LINKED, 7, 0, 2)
    bench.hello()
    assert bench.ask(ASK_PICTURE, 1) == []
    bench.late(0, 1)
    assert bench.answers == [[2, 0, 0, 0]]


def test_a_repeated_question_counts_once(bench):
    bench.link()
    first = bench.ask(ASK_PICTURE, 5)
    assert bench.ask(ASK_PICTURE, 5, again=True) == first
    # One that still waits is answered once, when it can be.
    assert bench.ask(ASK_PICTURE, 6) == []
    assert bench.ask(ASK_PICTURE, 6, again=True) == []
    assert bench.deliver(OTHER_CONTROLS, 1, 9) == [[2, 5, 9, 0]]
    assert len(bench.told) == 2


def test_noise_and_damage_are_skipped(bench):
    bench.link()
    bench.answers.clear()
    question = with_check([ASK_PICTURE | 20, 5])
    damaged = question[:2] + bytes([question[2] ^ 1])
    for byte in b"Kickstart\xc0\x05" + damaged + question:
        bench.end.receive(bytes([byte]), 0.0)
    assert bench.answers == [[2, 0, 0, 0]]
    assert len(bench.told) == 1


def test_a_player_who_leaves(bench):
    bench.link()
    bench.deliver(OTHER_CONTROLS, 1, 9)
    assert bench.ask(ASK_PICTURE, 1) == [[2, 0, 0, 0]]
    bench.deliver(LEFT, 1)
    # What came before that still counts.
    assert bench.ask(ASK_PICTURE, 2) == [[2, 1, 9, 0]]
    assert bench.ask(ASK_PICTURE, 3) == [[LOST, 0, 0, 0]]
    assert ("player 2 has left the link", True) in bench.said


def test_a_waiting_amiga_hears_that_the_lobby_is_lost(bench):
    bench.link()
    bench.ask(ASK_PICTURE, 1)
    assert bench.ask(ASK_PICTURE, 2) == []
    bench.end.lobby_lost(0.0)
    assert bench.answers == [[LOST, 0, 0, 0]]


def test_closing_and_linking_again(bench):
    bench.link()
    assert bench.ask(ASK_CLOSE) == []
    assert bench.told == [b"\x05\x07"]
    assert bench.ask(ASK_PICTURE, 1) == [[LOST, 0, 0, 0]]
    # The rest of the old round no longer matters.
    assert bench.deliver(OTHER_CONTROLS, 1, 9) == []
    bench.told.clear()
    bench.link()


def test_an_amiga_that_was_reset_leaves(bench):
    bench.link()
    assert bench.hello() == [[0, 0, 0, 0]]
    assert bench.told == [b"\x05\x07", b"\x01"]


def test_pings_are_answered_and_shown(bench):
    bench.deliver(PING, 5, 0, 34)
    assert bench.told == [b"\x06\x05"]
    bench.link(lateness=2)
    assert bench.said == [
        (
            "Amigas linked: you are player 1 of 2, ping 34 ms, controls 2 "
            "pictures late",
            False,
        )
    ]


def test_one_picture_late_is_singular(bench):
    bench.deliver(PING, 5, 0, 3)
    bench.link(lateness=1)
    assert bench.said[0][0].endswith("controls 1 picture late")


def test_another_version_of_the_game_is_said_once(bench):
    for _ in range(3):
        assert bench.ask(ASK_HELLO, 9) == []
    assert len(bench.said) == 1 and bench.said[0][1]


@pytest.mark.parametrize(
    "kind, data",
    [
        (LINKED, [1, 0, 4]),
        (LINKED, [1, 0, 1]),
        (LINKED, [1, 2, 2]),
        (OTHER_CONTROLS, [2, 0]),
        (OTHER_STEP, [0, 0]),  # its own never come back
        (LEFT, [9]),
        (LATE, [0, 0, 0, 0, 10]),
        (LATE, [255, 255, 255, 255, 1]),
    ],
)
def test_nonsense_from_the_lobby_is_refused(bench, kind, data):
    bench.link()
    with pytest.raises(LinkProtocolError):
        bench.deliver(kind, *data)


def test_a_slow_network_is_said_once_a_round(bench):
    bench.link()
    bench.ask(ASK_PICTURE, 0)  # which uses none
    for picture in range(1500):
        bench.ask(ASK_PICTURE, 0)
        bench.now += 0.02  # what the other player's controls take
        bench.deliver(OTHER_CONTROLS, 1, 0)
        bench.end.tick(bench.now)
    slow = [text for text, warning in bench.said if warning]
    assert len(slow) == 1 and "waiting for the network" in slow[0]
    bench.ask(ASK_CLOSE)
    assert "the longest 20 ms" in bench.said[-1][0]


def test_a_quick_network_is_not_complained_about(bench):
    bench.link(lateness=2)
    for picture in range(1500):
        bench.deliver(OTHER_CONTROLS, 1, 0)
        assert bench.ask(ASK_PICTURE, 0)
        bench.now += 0.04
        bench.end.tick(bench.now)
    assert not [text for text, warning in bench.said if warning]
    bench.ask(ASK_CLOSE)
    assert bench.said[-1][0].startswith("link closed: 25 pictures/s, 0%")


def test_a_lateness_change_is_the_same_for_all():
    """Two rounds that are told of a change at different moments use the
    same controls for every picture."""
    for seed in range(200):
        chance = random.Random(seed)
        first, second = LinkedRound(1, 0, 2), LinkedRound(1, 1, 2)
        for current in (first, second):
            current.change_lateness(0, 2)
        given = 0
        settled: list[list[int]] = [[], []]
        for _ in range(10):
            given += chance.randrange(1, MAX_AHEAD)
            lateness = chance.randrange(1, 10)
            for current, sources in zip((first, second), settled):
                # It has settled any number of pictures that it could.
                while chance.random() < 0.9 and current.next_source() < given:
                    current.sources.append(current.next_source())
                current.change_lateness(given, lateness)
                sources.extend(
                    current.sources.value(picture)
                    for picture in range(len(sources), current.sources.count)
                )
        shortest = min(len(sources) for sources in settled)
        assert settled[0][:shortest] == settled[1][:shortest]
        assert first.next_source() >= given - 9


@pytest.mark.parametrize(
    "ask, other", [(ASK_PICTURE, OTHER_CONTROLS), (ASK_STEP, OTHER_STEP)]
)
def test_nobody_gets_far_ahead_of_a_paused_amiga(bench, ask, other):
    bench.link(players=3, lateness=MAX_LATENESS)
    for number in range(5):
        bench.ask(ask, number)
        bench.deliver(other, 1, number)
        bench.deliver(other, 2, number)
    # The Amiga asks nothing more. The others can go on for as long as they
    # need nothing from it, but no longer.
    for _ in range(MAX_AHEAD):
        bench.deliver(other, 1, 0)
    for _ in range(2):
        with pytest.raises(LinkProtocolError, match="slot 1 is too far"):
            bench.deliver(other, 1, 0)
    bench.deliver(other, 2, 0)  # each is counted separately
    bench.ask(ask, 0)
    bench.deliver(other, 1, 0)


@pytest.mark.parametrize("ahead", [0, MAX_AHEAD])
def test_a_long_round_keeps_only_what_is_needed(bench, ahead):
    """With the others as far behind or ahead as they can be."""
    bench.link(lateness=MAX_LATENESS)
    pictures = 2000
    for number in range(ahead):
        bench.deliver(OTHER_CONTROLS, 1, number % 251)
    for number in range(pictures):
        source = number - MAX_LATENESS
        expected = [source % 256, source % 251] if source >= 0 else [0, 0]
        answers = bench.ask(ASK_PICTURE, number % 256)
        if not ahead and source >= 0:
            assert answers == []
            answers = bench.deliver(OTHER_CONTROLS, 1, source % 251)
        elif ahead:
            bench.deliver(OTHER_CONTROLS, 1, (number + ahead) % 251)
        assert answers == [[2, *expected, 0]]
    current = bench.end.round
    for values in (*current.controls, current.sources):
        assert values.count >= pictures - MAX_LATENESS
        assert len(values._kept) <= link_cable.KEPT_BYTES


# --- LinkCable and FS-UAE's socket --------------------------------------------


class ShortSocket:
    """A connection whose system takes only so many bytes of each send."""

    def __init__(self, connection, takes):
        self._connection = connection
        self._takes = takes

    def send(self, data):
        return self._connection.send(data[: self._takes])

    def __getattr__(self, name):
        return getattr(self._connection, name)


@pytest.fixture
def unread():
    """A LinkCable connected to an FS-UAE, what it said, and the FS-UAE's
    listener and connection."""
    said: list[str] = []
    cable = LinkCable(
        "127.0.0.1",
        free_local_port(),
        "0" * 36,
        0,
        "0" * 32,
        on_message=lambda text, warning: said.append(text),
        kind=LINK_SERIAL,
    )
    with socket.create_server(("127.0.0.1", cable.port)) as listener:
        listener.settimeout(5)
        cable._connect_amiga(0.0)
        connection, _ = listener.accept()
        with connection:
            connection.settimeout(5)
            yield cable, said, listener, connection
        if cable._amiga is not None:
            cable._amiga.close()


def read_to_the_end(connection):
    data = b""
    while part := connection.recv(1 << 16):
        data += part
    return data


def test_nothing_follows_a_packet_that_was_cut_short(unread):
    cable, said, listener, connection = unread
    cable._amiga = ShortSocket(cable._amiga, 1)
    cable._to_amiga(b"abc")
    cable._to_amiga(b"def")
    assert read_to_the_end(connection) == b"a"
    assert len(said) == 1 and "was unplugged" in said[0]
    # Reading finds the end, and then it connects again.
    cable._read_amiga(0.0)
    assert cable._amiga is None
    cable._connect_amiga(1.0)
    cable._to_amiga(b"ghi")
    again, _ = listener.accept()
    with again:
        again.settimeout(5)
        assert again.recv(3) == b"ghi"


def test_an_fs_uae_that_reads_nothing_is_unplugged(unread):
    """With a real socket, filled as while FS-UAE is paused."""
    cable, said, _, connection = unread
    packet = bytes(range(251))
    for _ in range(1_000_000):
        cable._to_amiga(packet)
        if said:
            break
    assert len(said) == 1
    for _ in range(100):
        cable._to_amiga(packet)
    # What FS-UAE reads once it goes on has no hole in it.
    data = read_to_the_end(connection)
    assert data == (packet * (len(data) // len(packet) + 1))[: len(data)]
    assert len(said) == 1


def test_an_fs_uae_that_has_exited_is_not_complained_about(unread):
    cable, said, _, connection = unread
    connection.close()
    for _ in range(10):
        cable._to_amiga(b"packet")
        time.sleep(0.01)
    assert said == []


# --- LinkCable with a real lobby ----------------------------------------------


class SimulatedAmiga(threading.Thread):
    """FS-UAE's end of the serial port, and a game that links by it. It asks
    for one picture after another as fast as it is answered."""

    def __init__(self, port, slot, pictures):
        super().__init__(daemon=True)
        self.slot = slot
        self.pictures = pictures
        self.listener = socket.create_server(("127.0.0.1", port))
        self.listener.settimeout(20)
        self.number = 0
        self.steps: list[list[int]] = []
        self.controls: list[list[int]] = []
        self.status = 0
        self.linked = threading.Event()
        self.go_on = threading.Event()  # after the last picture
        self.error: Exception | None = None

    def ask(self, kind, value):
        self.number = (self.number + 1) % 32
        question = kind | self.number
        self.connection.sendall(with_check([question, value]))
        if kind == ASK_CLOSE:
            return []
        answer = b""
        while len(answer) < 6:
            data = self.connection.recv(6 - len(answer))
            assert data, "the launcher has unplugged the port"
            answer += data
        assert answer[0] == question and with_check(answer[:-1]) == answer
        self.status = answer[1]
        return list(answer[2:5])

    def value(self, picture):
        return (picture * 7 + self.slot * 50) % 256

    def run(self):
        try:
            self.play()
        except Exception as e:
            self.error = e
        finally:
            self.listener.close()

    def play(self):
        self.connection, _ = self.listener.accept()
        with self.connection:
            self.connection.settimeout(20)
            self.connection.sendall(b"what a Kickstart writes")
            while not self.status & 3:
                self.ask(ASK_HELLO, link_cable.HELLO_VERSION)
                time.sleep(0.02)
            self.linked.set()
            for step in range(3):
                self.steps.append(self.ask(ASK_STEP, step * 10 + self.slot))
            for picture in range(self.pictures):
                self.controls.append(
                    self.ask(ASK_PICTURE, self.value(picture))
                )
            self.go_on.wait(20)
            # One more, which finds out whether the others are still there.
            for _ in range(20):
                self.ask(ASK_PICTURE, 0)
                if self.status == LOST:
                    break
            self.ask(ASK_CLOSE, 0)


def start_linked_game(lobby_port, players, kind="controls"):
    """A running linked game: its client, id, host token and slot tokens."""
    client = LobbyClient("127.0.0.1", lobby_port)
    created = client.create_game(
        players,
        "",
        "HST",
        LINKED_KEYS,
        LINKED_KEYS,
        auto_start=True,
        link=kind,
    )
    game_id = created["id"]
    tokens = [created["player_token"]]
    for _ in range(players - 1):
        joined = client.join(game_id, "PL", link=kind)
        tokens.append(joined["player_token"])
    config = client.set_config(
        game_id, created["host_token"], {"amiga_model": "A1200"}
    )
    for slot, token in enumerate(tokens):
        client.report_ready(
            game_id, slot, token, config["config_version"], config["hash"], {}
        )
    snapshot = client.game(game_id)
    assert (snapshot["state"], snapshot["link"]) == ("running", kind)
    return client, game_id, created["host_token"], tokens


class Player:
    def __init__(self, client, game_id, slot, token, pictures=100):
        self.said: list[str] = []
        self.cable = LinkCable(
            client.host,
            client.port,
            game_id,
            slot,
            token,
            on_message=lambda text, warning: self.said.append(text),
        )
        self.amiga = SimulatedAmiga(self.cable.port, slot, pictures)

    def start(self):
        self.cable.start()
        self.amiga.start()

    def stop(self):
        self.amiga.go_on.set()
        self.cable.stop()

    def heard(self, text):
        return any(text in line for line in self.said)


@pytest.fixture
def linked(lobby_port):
    games = []

    def link(players, pictures=100):
        client, game_id, host_token, tokens = start_linked_game(
            lobby_port, players
        )
        made = [
            Player(client, game_id, slot, token, pictures)
            for slot, token in enumerate(tokens)
        ]
        games.append((client, game_id, host_token, made))
        for player in made:
            player.start()
        return client, game_id, host_token, made

    yield link
    for client, game_id, host_token, made in games:
        for player in made:
            player.stop()
        try:
            client.end(game_id, host_token)
        except Exception:
            pass  # the test ended it


def wait_until(condition, timeout=15):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


@pytest.mark.parametrize("players", [2, 3])
def test_amigas_play_through_a_real_lobby(linked, players):
    pictures = 100
    _, _, _, made = linked(players, pictures)
    amigas = [player.amiga for player in made]
    wait_until(
        lambda: all(
            len(amiga.controls) == pictures or amiga.error for amiga in amigas
        )
    )
    for amiga in amigas:
        assert amiga.error is None
        assert amiga.status == players | amiga.slot << 2
        unused = [0] * (3 - players)
        assert amiga.steps == [
            [step * 10 + slot for slot in range(players)] + unused
            for step in range(3)
        ]
        # On one computer controls are one picture late, and all have the
        # same for every picture.
        assert amiga.controls == [
            [other.value(picture - 1) if picture else 0 for other in amigas]
            + unused
            for picture in range(pictures)
        ]
    assert all(player.heard("Amigas linked: you are") for player in made)


def test_quitting_one_fs_uae_ends_the_round_for_the_others(linked):
    _, _, _, (first, second) = linked(2)
    wait_until(lambda: len(second.amiga.controls) == 100)
    second.cable.stop()
    wait_until(lambda: first.heard("player 2 has left the link"))
    first.amiga.go_on.set()
    first.amiga.join(10)
    assert first.amiga.error is None and first.amiga.status == LOST


def test_the_host_ending_the_game_is_heard(linked, monkeypatch):
    monkeypatch.setattr(link_cable, "LOBBY_RETRY_SECONDS", 0.1)
    client, game_id, host_token, (first, second) = linked(2)
    wait_until(lambda: len(second.amiga.controls) == 100)
    client.end(game_id, host_token)
    wait_until(lambda: second.heard("the linked game has ended"))
    second.amiga.go_on.set()
    second.amiga.join(10)
    assert second.amiga.error is None and second.amiga.status == LOST


def test_a_lost_connection_comes_back(linked, monkeypatch):
    monkeypatch.setattr(link_cable, "LOBBY_RETRY_SECONDS", 0.1)
    _, _, _, (first, second) = linked(2)
    wait_until(lambda: len(first.amiga.controls) == 100)
    second.cable._lobby.shutdown(socket.SHUT_RDWR)
    wait_until(lambda: first.heard("player 2 has left the link"))
    wait_until(lambda: second.heard("connected to the lobby again"))


def test_a_wrong_token_is_refused_for_good(lobby_port):
    client, game_id, host_token, _ = start_linked_game(lobby_port, 2)
    said: list[str] = []
    cable = LinkCable(
        client.host,
        client.port,
        game_id,
        0,
        "f" * 32,
        on_message=lambda text, warning: said.append(text),
    )
    cable.start()
    try:
        wait_until(lambda: said)
        assert said == ["the lobby refused the link: has the game ended?"]
        assert cable._lobby_retry_at is None
    finally:
        cable.stop()
        client.end(game_id, host_token)
    assert not cable.is_alive()


def test_an_unreachable_lobby_is_said_once(monkeypatch):
    monkeypatch.setattr(link_cable, "LOBBY_RETRY_SECONDS", 0.01)
    said: list[str] = []
    cable = LinkCable(
        "127.0.0.1",
        free_local_port(),
        "0" * 36,
        0,
        "0" * 32,
        on_message=lambda text, warning: said.append(text),
    )
    cable.start()
    wait_until(lambda: said)
    time.sleep(0.6)
    cable.stop()
    assert said == ["no connection to the lobby for the link; trying again"]
    assert not cable.is_alive()


# --- A serial cable ----------------------------------------------------------


class CableBench:
    """A CableEnd, and what it sent both ways."""

    def __init__(self):
        self.to_amiga: list[bytes] = []
        self.told: list[bytes] = []
        self.said: list[tuple[str, bool]] = []
        self.end = CableEnd(
            self.to_amiga.append,
            self.told.append,
            lambda text, warning: self.said.append((text, warning)),
        )

    def plug_in(self):
        self.end.deliver(CABLE, b"\x01", 0.0)
        for number in (1, 2):
            self.end.deliver(PING, struct.pack(">BH", number, 42), 0.0)
        self.told.clear()


def test_bytes_go_to_the_lobby_as_they_come():
    """Once FS-UAE is known to send packets whole."""
    bench = CableBench()
    bench.end.hold_seconds = 0
    bench.end.receive(b"nobody is there", 0.0)
    assert bench.told == []
    bench.plug_in()
    bench.end.receive(b"\xa8\x00", 0.0)
    assert bench.told == [b"\x07\x02\xa8\x00"]
    # No more than 255 fit in a message.
    bench.told.clear()
    data = bytes(range(256)) * 2
    bench.end.receive(data, 0.0)
    assert bench.told == [
        b"\x07\xff"
        + data[:255]
        + b"\x07\xff"
        + data[255:510]
        # and the last two
        + b"\x07\x02"
        + data[510:]
    ]


def test_bytes_go_to_the_amiga_as_they_come():
    bench = CableBench()
    bench.plug_in()
    bench.end.deliver(OTHER_BYTES, b"packet", 1.0)
    assert bench.to_amiga == [b"packet"]


def test_a_packet_in_parts_goes_to_the_lobby_whole():
    bench = CableBench()
    bench.plug_in()
    assert bench.end.wait(0.0) == link_cable.POLL_SECONDS
    bench.end.receive(b"pac", 1.0)
    assert bench.end.wait(1.0) == pytest.approx(HOLD_SECONDS)
    bench.end.receive(b"ket", 1.02)
    assert bench.told == []
    # The second part doesn't put it off, or a steady stream never arrived.
    bench.end.tick(1.0 + HOLD_SECONDS)
    bench.end.tick(2.0)
    assert bench.told == [b"\x07\x06packet"]


@pytest.mark.parametrize("lost", ["lobby_lost", "close"])
def test_what_is_held_goes_with_the_connection(lost):
    bench = CableBench()
    bench.plug_in()
    bench.end.receive(b"late", 3.0)
    getattr(bench.end, lost)(3.0)
    bench.end.tick(4.0)
    assert bench.told == []


def test_an_fs_uae_that_sends_packets_whole_says_so(tmp_path):
    log = tmp_path / "fs-uae.log.txt"
    assert not writes_whole_runs(str(log))
    log.write_bytes(b"UAE: starting\n")
    assert not writes_whole_runs(str(log))
    log.write_bytes(b"UAE: starting\n" + link_cable.WHOLE_RUNS + b"\n")
    assert writes_whole_runs(str(log))


def test_what_the_player_hears_of_the_cable():
    bench = CableBench()
    bench.end.deliver(CABLE, b"\x01", 0.0)
    bench.end.deliver(PING, struct.pack(">BH", 1, 0), 0.0)
    assert bench.said == []  # the ping isn't known yet
    bench.end.deliver(PING, struct.pack(">BH", 2, 42), 0.0)
    bench.end.deliver(PING, struct.pack(">BH", 3, 43), 0.0)
    assert bench.told == [b"\x06\x01", b"\x06\x02", b"\x06\x03"]
    bench.end.deliver(CABLE, b"\x00", 0.0)
    bench.end.deliver(CABLE, b"\x01", 0.0)
    assert bench.said == [
        ("serial cable plugged into both Amigas, ping 42 ms", False),
        ("the other Amiga has been unplugged", True),
        ("serial cable plugged into both Amigas, ping 43 ms", False),
    ]


def test_the_nine_bit_bug_is_found_in_a_growing_log(tmp_path):
    log = tmp_path / "fs-uae.log.txt"
    watch = NineBitBugWatch(str(log))
    assert not watch.found_now(0.0)  # there is no log yet
    # A word that is really lost isn't the bug.
    line = b"SERIAL: 9-bit serial emulation sync lost, %s\n"
    log.write_bytes(line % b"42 != A8" + b"SERIAL: FFFFFF")
    assert not watch.found_now(10.0)
    with open(log, "ab") as f:
        f.write(b"A8 != A8\n")
    assert not watch.found_now(10.1)  # it doesn't read the log all the time
    assert watch.found_now(20.0)
    assert not watch.found_now(30.0)  # once is enough


class CableAmiga(threading.Thread):
    """FS-UAE's end of the serial port, and a game that sends packets to and
    fro. Each waits for the other's before it sends its next."""

    def __init__(self, port, slot, packets):
        super().__init__(daemon=True)
        self.slot = slot
        self.packets = packets
        self.listener = socket.create_server(("127.0.0.1", port))
        self.listener.settimeout(20)
        self.plugged_in = threading.Event()
        self.received: list[bytes] = []
        self.error: Exception | None = None

    def packet(self, slot, number):
        # All the values there are, and FS-UAE's 9-bit markers.
        return bytes((number * 16 + i + slot) % 256 for i in range(16))

    def run(self):
        try:
            connection, _ = self.listener.accept()
            with connection:
                connection.settimeout(20)
                self.plugged_in.wait(20)
                for number in range(self.packets):
                    if self.slot == 0:
                        self.send(connection, number)
                    self.received.append(self.read(connection))
                    if self.slot == 1:
                        self.send(connection, number)
        except Exception as e:
            self.error = e
        finally:
            self.listener.close()

    def send(self, connection, number):
        packet = self.packet(self.slot, number)
        connection.sendall(packet[:5])
        connection.sendall(packet[5:])

    def read(self, connection):
        data = b""
        while len(data) < 16:
            part = connection.recv(16 - len(data))
            assert part, "the launcher has unplugged the port"
            data += part
        return data


def test_two_amigas_talk_over_a_cable_through_a_real_lobby(
    lobby_port, tmp_path
):
    # One FS-UAE has neither of our fixes, and the other has both.
    logs = [tmp_path / "old.log.txt", tmp_path / "new.log.txt"]
    logs[0].write_bytes(b"sync lost, " + link_cable.NINE_BIT_BUG)
    logs[1].write_bytes(link_cable.WHOLE_RUNS)
    client, game_id, host_token, tokens = start_linked_game(
        lobby_port, 2, LINK_SERIAL
    )
    packets = 32
    said: list[list[str]] = [[], []]
    cables, amigas = [], []
    for slot, token in enumerate(tokens):
        cable = LinkCable(
            client.host,
            client.port,
            game_id,
            slot,
            token,
            on_message=lambda text, warning, slot=slot: said[slot].append(
                text
            ),
            kind=LINK_SERIAL,
            emulator_log=str(logs[slot]),
        )
        cables.append(cable)
        amigas.append(CableAmiga(cable.port, slot, packets))
    try:
        for thread in amigas + cables:
            thread.start()
        text = "serial cable plugged into both Amigas"
        wait_until(
            lambda: all(any(text in t for t in heard) for heard in said)
        )
        for amiga in amigas:
            amiga.plugged_in.set()
        for amiga in amigas:
            amiga.join(20)
        for amiga, other in zip(amigas, reversed(amigas)):
            assert amiga.error is None
            assert amiga.received == [
                other.packet(other.slot, number) for number in range(packets)
            ]
        ends = [c.end for c in cables if isinstance(c.end, CableEnd)]
        assert [end.hold_seconds for end in ends] == [HOLD_SECONDS, 0]
        # Only the player whose FS-UAE has the bug hears of it.
        bug = "needs an FS-UAE with the 9-bit serial fix"
        assert [sum(bug in t for t in heard) for heard in said] == [1, 0]

        cables[1].stop()
        wait_until(lambda: "the other Amiga has been unplugged" in said[0])
    finally:
        for cable in cables:
            cable.stop()
        client.end(game_id, host_token)
