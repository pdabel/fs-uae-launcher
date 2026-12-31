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
    LATE,
    LEFT,
    LINKED,
    LOST,
    OTHER_CONTROLS,
    OTHER_STEP,
    PING,
    AmigaEnd,
    LinkCable,
    LinkProtocolError,
    LinkedRound,
    free_local_port,
    handshake,
    with_check,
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
        for _ in range(10):
            given += chance.randrange(1, 20)
            lateness = chance.randrange(1, 10)
            for current in (first, second):
                # It has settled any number of pictures that it could.
                while chance.random() < 0.9 and current.next_source() < given:
                    current.sources.append(current.next_source())
                current.change_lateness(given, lateness)
        shortest = min(len(first.sources), len(second.sources))
        assert first.sources[:shortest] == second.sources[:shortest]
        assert first.next_source() >= given - 9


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


def start_linked_game(lobby_port, players):
    """A running linked game: its client, id, host token and slot tokens."""
    client = LobbyClient("127.0.0.1", lobby_port)
    created = client.create_game(
        players,
        "",
        "HST",
        LINKED_KEYS,
        LINKED_KEYS,
        auto_start=True,
        link="controls",
    )
    game_id = created["id"]
    tokens = [created["player_token"]]
    for _ in range(players - 1):
        joined = client.join(game_id, "PL", link="controls")
        tokens.append(joined["player_token"])
    config = client.set_config(
        game_id, created["host_token"], {"amiga_model": "A1200"}
    )
    for slot, token in enumerate(tokens):
        client.report_ready(
            game_id, slot, token, config["config_version"], config["hash"], {}
        )
    snapshot = client.game(game_id)
    assert (snapshot["state"], snapshot["link"]) == ("running", "controls")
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
