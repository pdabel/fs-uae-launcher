"""This launcher's end of a linked game: one Amiga's serial port, joined to
the others through the lobby.

FS-UAE listens for its serial port on this computer (serial_port =
tcp://127.0.0.1:PORT). LinkCable connects to that port and to the lobby, on
a thread of its own, until FS-UAE has exited. There are two kinds of link.

A serial cable is for old null-modem games. CableEnd passes on what the two
Amigas send, as it is.

With shared controls the Amiga asks for every picture, giving its player's
controls, and is told everyone's from some pictures ago. AmigaEnd answers it
here, at once, from what has arrived; only what the others press crosses the
network. The Amiga must never wait for a round trip to the lobby, or the game
slows down. See "Linked Amigas" in docs/netplay-go-server-design.md.

The Amiga asks with three bytes and is answered with six:

    asks     kind + number, a byte, check
    answer   the same first byte, status, the bytes of slots 0 to 2, check

The number goes up by one with each question, so one that is asked again gets
the same answer again and counts once. A check is the sum of the bytes before
it + 0x5a. The status has the players in bits 0-1 and the slot in bits 2-3; it
is 0 while the others aren't there yet and LOST once they have gone.

What the other players send is only ever passed on to the emulated serial port.
It is never logged or shown, and nor is the player's token. This module has no
launcher dependencies, so it can be tested on its own.
"""

import collections
import contextlib
import logging
import select
import socket
import struct
import threading
import time

logger = logging.getLogger(__name__)

# The kinds of link this launcher can run, as the lobby names them.
LINK_CONTROLS = "controls"  # shared controls, for games made for it
LINK_SERIAL = "serial"  # a null-modem cable, for old games

# The fewest and the most players that each kind can have.
LINK_PLAYERS = {LINK_CONTROLS: (2, 3), LINK_SERIAL: (2, 2)}
LINK_KINDS = tuple(LINK_PLAYERS)

# Shared controls: the three bytes of an answer to the Amiga set the most.
MIN_LINK_PLAYERS, MAX_LINK_PLAYERS = LINK_PLAYERS[LINK_CONTROLS]

# Between the Amiga and AmigaEnd: the kinds of question, and the answers.
ASK_HELLO = 0x80  # is everyone there?
ASK_STEP = 0xA0  # everyone's next byte, while setting a game up
ASK_PICTURE = 0xC0  # everyone's controls for the next picture
ASK_CLOSE = 0xE0
KIND_MASK = 0xE0
QUESTION_SIZE = 3
HELLO_VERSION = 1
LOST = 0x80
CHECK = 0x5A

# To the lobby; see "Shared-controls messages" and "Serial cable messages" in
# the design.
LOOK = 0x01
STOP_LOOKING = 0x02
CONTROLS = 0x03
STEP = 0x04
LEAVE = 0x05
PONG = 0x06
BYTES = 0x07

# From the lobby.
LINKED = 0x81
OTHER_CONTROLS = 0x82
OTHER_STEP = 0x83
LATE = 0x84
LEFT = 0x85
PING = 0x86
OTHER_BYTES = 0x87  # a length, and that many bytes
CABLE = 0x88
MAX_BYTES = 255  # in one message

HANDSHAKE_MAGIC = b"FSLK"
HANDSHAKE_VERSION = 1
ANSWER_ACCEPTED = 0
ANSWER_UNSUPPORTED = 1

MAX_LATENESS = 9

# How many more bytes of a kind another player can have given than this Amiga.
# To give one they need everyone's from at most MAX_LATENESS before the last,
# so a launcher that is further ahead isn't playing the game. Without a limit
# it could fill this computer's memory while FS-UAE is paused.
MAX_AHEAD = MAX_LATENESS + 1

# How many of each player's latest bytes are kept. This Amiga never needs one
# from before its last MAX_AHEAD, and the others are at most MAX_AHEAD further.
KEPT_BYTES = 2 * MAX_AHEAD

# An Amiga asks every picture while it looks for the others. One that has
# stopped was reset, or left the menu.
LOOKING_SECONDS = 1.0

# A picture that waited longer than this for another player's controls.
NOTICEABLE_WAIT = 0.005

# When to say that the network is holding the game up: how much of the last
# SLOW_CHECK_SECONDS' pictures had to wait.
SLOW_CHECK_SECONDS = 10.0
SLOW_SHARE = 0.2

AMIGA_RETRY_SECONDS = 0.5
LOBBY_RETRY_SECONDS = 2.0
LOBBY_TIMEOUT = 3.0

# The lobby pings four times a second, so silence means it's gone.
LOBBY_SILENCE_SECONDS = 5.0

# The longest the thread waits before it looks whether it should stop.
POLL_SECONDS = 0.25

# How long what an Amiga sends over a serial cable is kept, so that a packet
# goes on its way whole. FS-UAE emulates a picture in a burst and then sleeps,
# so a packet that is sent across two pictures comes out of it in two parts up
# to 20 ms apart, and games give up on a packet with such a gap in it. This
# only works for games that pause between packets: of those that Stunt Car
# Racer sends one after the other, it still cuts four in ten.
HOLD_SECONDS = 0.025

# What an FS-UAE with our patch logs as it opens the serial port. It knows
# where a packet ends, as it has the Amiga's own clock, and sends each of them
# whole, so nothing is kept here. See docs/fs-uae-fork.md.
WHOLE_RUNS = b"SERIAL: runs of bytes are written whole"

# What FS-UAE logs for every 9-bit word it receives, if it reads bytes as
# signed: it then never finds the markers that it puts between them itself.
NINE_BIT_BUG = b"FFFFFFA8 != A8"
LOG_CHECK_SECONDS = 2.0
LOG_READ_SIZE = 1 << 20


class LinkProtocolError(Exception):
    """The lobby sent something that makes no sense."""


def with_check(message):
    return bytes(message) + bytes([(sum(message) + CHECK) & 0xFF])


def handshake(game_id, slot, token):
    """What a launcher sends to plug its Amiga into a lobby's game."""
    return (
        HANDSHAKE_MAGIC
        + bytes([HANDSHAKE_VERSION, slot])
        + game_id.encode("ascii")
        + token.encode("ascii")
    )


def free_local_port():
    """A TCP port nothing on this computer listens on right now."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class LatestValues:
    """A list that only grows, of which only the end is kept. Values keep the
    number that they had in the whole list."""

    def __init__(self):
        self._kept: collections.deque[int] = collections.deque(
            maxlen=KEPT_BYTES
        )
        self.count = 0  # with those that aren't kept any more

    def append(self, value):
        self._kept.append(value)
        self.count += 1

    def value(self, number):
        # Counted from the end, so one that is gone raises IndexError.
        assert number < self.count
        return self._kept[number - self.count]


class LinkedRound:
    """From when the Amigas are linked until one of them leaves: every
    player's latest bytes that have arrived."""

    def __init__(self, number, slot, players):
        self.number = number
        self.slot = slot
        self.players = players
        self.lateness: int | None = None  # until the lobby says
        self.gone: set[int] = set()  # slots
        self.steps = [LatestValues() for _ in range(players)]
        self.controls = [LatestValues() for _ in range(players)]
        # For each picture that is settled, the one whose controls it uses.
        self.sources = LatestValues()

    def next_source(self):
        """For the first picture that isn't settled: lateness pictures ago.
        More lateness repeats a picture's controls, and less never goes back
        to earlier ones."""
        settled = self.sources.count
        previous = self.sources.value(settled - 1) if settled else -1
        return max(previous, settled - (self.lateness or 0))

    def source(self, picture):
        if picture < self.sources.count:
            return self.sources.value(picture)
        return self.next_source()

    def change_lateness(self, pictures, lateness):
        """Every launcher must change at the same picture. No player can have
        given more than pictures yet, so none can have answered one that uses
        that picture or a later one: those that use an earlier one keep the
        old lateness, everywhere."""
        if self.lateness is not None:
            while self.next_source() < pictures:
                self.sources.append(self.next_source())
        self.lateness = lateness

    def bytes_for(self, given, number):
        """Everyone's byte of that number; None while one hasn't come, and
        LOST if it never will."""
        if number < 0:
            return [0] * self.players  # before there were any
        missing = {
            slot for slot, values in enumerate(given) if values.count <= number
        }
        if missing:
            return LOST if missing & self.gone else None
        return [values.value(number) for values in given]


class RoundStats:
    """How well the pictures of a round kept up."""

    def __init__(self, now):
        self.started = now
        self.pictures = 0
        self.waited = 0
        self.longest = 0.0
        self.warned = False
        self._check_started = now
        self._check_pictures = 0
        self._check_waited = 0

    def add(self, wait):
        late = wait > NOTICEABLE_WAIT
        self.pictures += 1
        self.waited += late
        self.longest = max(self.longest, wait)
        self._check_pictures += 1
        self._check_waited += late

    def became_slow(self, now):
        """Whether the network has started to hold the game up. True once a
        round, so that it is said once."""
        if self.warned or now - self._check_started < SLOW_CHECK_SECONDS:
            return False
        slow = self._check_waited > self._check_pictures * SLOW_SHARE
        self._check_started = now
        self._check_pictures = self._check_waited = 0
        self.warned = slow
        return slow

    def summary(self, now):
        """How it went, or None if there is nothing to say."""
        seconds = now - self.started
        if not self.pictures or seconds <= 0:
            return None
        return (
            f"{self.pictures / seconds:.0f} pictures/s, "
            f"{self.waited * 100 // self.pictures}% waited for another "
            f"player, the longest {self.longest * 1000:.0f} ms"
        )


class AmigaEnd:
    """Answers one Amiga, with shared controls. It has no sockets or clock of its own: answer(data)
    passes bytes to the Amiga, tell(data) a message to the lobby, and
    say(text, warning) something to the player."""

    # The messages that the lobby sends, and how many bytes follow each type.
    message_sizes = {
        LINKED: 3,
        OTHER_CONTROLS: 2,
        OTHER_STEP: 2,
        LATE: 5,
        LEFT: 1,
        PING: 3,
    }

    def __init__(self, answer, tell, say):
        self._answer = answer
        self._tell = tell
        self._say = say
        self._received = b""
        self._question: int | None = None  # the last one's first byte
        self._answered: bytes | None = None  # what it got; None as it waits
        # What it waits for: (kind, number of that kind, since when).
        self._asked: tuple[int, int, float] | None = None
        self.round: LinkedRound | None = None
        self._told_linked = False  # the Amiga knows of the round
        self._last_hello: float | None = None  # while it looks for others
        self._version_warned = False
        self._stats = RoundStats(0.0)
        self.round_trip_ms = 0  # to the lobby, as the lobby measured it

    # --- From the Amiga ----------------------------------------------------

    def receive(self, data, now):
        self._received += data
        while len(self._received) >= QUESTION_SIZE:
            question = self._received[:QUESTION_SIZE]
            # Skip anything else, such as what a Kickstart writes, and find
            # the next question after one that was damaged.
            if (
                question[0] < ASK_HELLO
                or with_check(question[:-1]) != question
            ):
                self._received = self._received[1:]
                continue
            self._received = self._received[QUESTION_SIZE:]
            self._ask(question[0], question[1], now)

    def _ask(self, question, value, now):
        kind = question & KIND_MASK
        again = question == self._question
        self._question = question
        if kind == ASK_HELLO:
            self._hello(value, again, now)
        elif kind == ASK_CLOSE:
            self.leave(now)
        elif again:
            # The answer was damaged; or it is still to come, and will.
            if self._answered is not None:
                self._answer(self._answered)
        elif self.round is None:
            self._give_answer(LOST)
        else:
            self._give(self.round, kind, value, now)

    def _give(self, current, kind, value, now):
        """The Amiga gives its player's byte, and wants everyone's."""
        picture = kind == ASK_PICTURE
        own = (current.controls if picture else current.steps)[current.slot]
        own.append(value)
        self._answered, self._asked = None, (kind, own.count - 1, now)
        self._tell(
            bytes([CONTROLS if picture else STEP, current.number, value])
        )
        self._settle(now)

    def _hello(self, version, again, now):
        if version != HELLO_VERSION:
            if not self._version_warned:
                self._version_warned = True
                self._say(
                    "the game needs another version of the launcher to link",
                    True,
                )
            return
        if again and self._told_linked:
            if self._answered is not None:
                self._answer(self._answered)
            return
        if self._told_linked:
            self.leave(now)  # it was linked, and has begun again
        if self.round is None:
            looking = self._last_hello is not None
            self._last_hello = now
            if not looking:
                self._tell(bytes([LOOK]))
            self._give_answer(0)
            return
        self._told_linked = True
        self._give_answer(self._status(self.round))

    def leave(self, now):
        """The Amiga has closed the link, or stopped looking."""
        if self.round is not None:
            self._tell(bytes([LEAVE, self.round.number]))
            self._end_round(now)
        elif self._last_hello is not None:
            self._tell(bytes([STOP_LOOKING]))
        self._last_hello = None

    def _end_round(self, now):
        summary = self._stats.summary(now)
        if summary:
            self._say(f"link closed: {summary}", False)
        self.round = self._asked = None
        self._told_linked = False

    # --- From the lobby ----------------------------------------------------

    def deliver(self, kind, data, now):
        if kind == PING:
            number, self.round_trip_ms = struct.unpack(">BH", data)
            self._tell(bytes([PONG, number]))
        elif kind == LINKED:
            self._begin_round(data[0], data[1], data[2], now)
        elif self.round is None:
            return  # the rest of a round that the Amiga has left
        elif kind == LATE:
            pictures, lateness = struct.unpack(">IB", data)
            self._change_lateness(self.round, pictures, lateness, now)
        else:
            self._other_player(self.round, kind, data, now)

    def _begin_round(self, number, slot, players, now):
        if (
            not MIN_LINK_PLAYERS <= players <= MAX_LINK_PLAYERS
            or slot >= players
        ):
            raise LinkProtocolError(f"slot {slot} of {players}")
        if self._last_hello is None:  # it stopped looking meanwhile
            self._tell(bytes([LEAVE, number]))
            return
        self.round = LinkedRound(number, slot, players)
        self._last_hello = None
        self._stats = RoundStats(now)

    def _change_lateness(self, current, pictures, lateness, now):
        if (
            lateness > MAX_LATENESS
            or pictures > current.controls[current.slot].count + MAX_AHEAD
        ):
            raise LinkProtocolError(f"late {lateness} from {pictures}")
        first = current.lateness is None
        current.change_lateness(pictures, lateness)
        if first:
            late = "1 picture" if lateness == 1 else f"{lateness} pictures"
            self._say(
                f"Amigas linked: you are player {current.slot + 1} of "
                f"{current.players}, ping {self.round_trip_ms} ms, controls "
                f"{late} late",
                False,
            )
        self._settle(now)

    def _other_player(self, current, kind, data, now):
        slot = data[0]
        if slot >= current.players or slot == current.slot:
            raise LinkProtocolError(f"a message about slot {slot}")
        if kind == LEFT:
            current.gone.add(slot)
            self._say(f"player {slot + 1} has left the link", True)
        else:
            given = (
                current.controls if kind == OTHER_CONTROLS else current.steps
            )
            if given[slot].count >= given[current.slot].count + MAX_AHEAD:
                raise LinkProtocolError(f"slot {slot} is too far ahead")
            given[slot].append(data[1])
        self._settle(now)

    def lobby_connected(self):
        """Its next hello tells the lobby that the Amiga is looking."""
        self._last_hello = None

    def lobby_lost(self, now):
        """The connection has ended: to the Amiga, all others have left."""
        self._last_hello = None
        if self.round is not None:
            self.round.gone.update(
                set(range(self.round.players)) - {self.round.slot}
            )
            self._settle(now)

    # --- Answering -----------------------------------------------------------

    def _settle(self, now):
        """Answer the Amiga if what it asked for is there."""
        current = self.round
        if self._asked is None or current is None:
            return
        kind, number, since = self._asked
        if kind == ASK_PICTURE:
            if current.lateness is None:
                return
            found = current.bytes_for(current.controls, current.source(number))
        else:
            found = current.bytes_for(current.steps, number)
        if found is None:
            return
        if found == LOST:
            self._give_answer(LOST)
            return
        if kind == ASK_PICTURE:
            if number == current.sources.count:
                current.sources.append(current.next_source())
            self._stats.add(now - since)
        self._give_answer(self._status(current), found)

    @staticmethod
    def _status(current):
        return current.players | current.slot << 2

    def _give_answer(self, status, values=()):
        padding = [0] * (MAX_LINK_PLAYERS - len(values))
        self._answered = with_check(
            [self._question, status, *values, *padding]
        )
        self._asked = None
        self._answer(self._answered)

    def tick(self, now):
        if (
            self._last_hello is not None
            and now - self._last_hello >= LOOKING_SECONDS
        ):
            self.leave(now)
        if self.round is not None and self._stats.became_slow(now):
            self._say(
                "the game is waiting for the network: a player's connection "
                "is slower or less even than when you linked. Linking again "
                "measures it again",
                True,
            )

    def wait(self, now):
        """How long until the next tick, if nothing arrives."""
        return POLL_SECONDS

    def close(self, now):
        """FS-UAE has gone."""
        self.leave(now)
        self._received = b""
        self._question = self._answered = None


class CableEnd:
    """One end of a serial cable between two Amigas. It has the same calls as
    AmigaEnd, and no sockets or clock either."""

    message_sizes = {PING: 3, CABLE: 1, OTHER_BYTES: 1}

    def __init__(self, answer, tell, say):
        self._answer = answer
        self._tell = tell
        self._say = say
        self.hold_seconds = HOLD_SECONDS  # 0 if FS-UAE sends packets whole
        self._other_end = False  # whether the other Amiga is plugged in
        self._pings = 0  # from the lobby, since it was connected
        self._announced = False
        self._held = b""  # from the Amiga, until _release_at
        self._release_at = 0.0
        self.round_trip_ms = 0  # to the lobby, as the lobby measured it

    def receive(self, data, now):
        """From the Amiga. With nobody at the other end it is lost, as on a
        real cable."""
        if not self._other_end:
            return
        if not self._held:
            self._release_at = now + self.hold_seconds
        self._held += data
        self.tick(now)

    def deliver(self, kind, data, now):
        """From the lobby."""
        if kind == PING:
            number, self.round_trip_ms = struct.unpack(">BH", data)
            self._pings += 1
            self._tell(bytes([PONG, number]))
            self._announce()
        elif kind == CABLE:
            self._set_other_end(bool(data[0]))
        else:
            self._answer(data)

    def _set_other_end(self, plugged_in):
        if self._announced and not plugged_in:
            self._say("the other Amiga has been unplugged", True)
            self._announced = False
        self._other_end = plugged_in
        self._announce()

    def _announce(self):
        # The first ping can't say how long one takes.
        if self._other_end and not self._announced and self._pings > 1:
            self._announced = True
            self._say(
                "serial cable plugged into both Amigas, ping "
                f"{self.round_trip_ms} ms",
                False,
            )

    def lobby_connected(self):
        self._pings = 0

    def lobby_lost(self, now):
        # That the connection is lost is said already.
        self._other_end = self._announced = False
        self._held = b""

    def tick(self, now):
        if self._held and now >= self._release_at:
            held, self._held = self._held, b""
            parts = [
                held[i : i + MAX_BYTES] for i in range(0, len(held), MAX_BYTES)
            ]
            self._tell(b"".join(bytes([BYTES, len(p)]) + p for p in parts))

    def wait(self, now):
        if not self._held:
            return POLL_SECONDS
        return min(max(self._release_at - now, 0), POLL_SECONDS)

    def close(self, now):
        """FS-UAE has gone."""
        self._held = b""


class NineBitBugWatch:
    """Looks in FS-UAE's log for the bug that keeps 9-bit games from linking.
    Nothing else shows it: the bytes reach FS-UAE, and it drops them."""

    def __init__(self, log_path):
        self._path = log_path
        self._position = 0
        self._check_at = 0.0
        self._found = log_path is None

    def found_now(self, now):
        """Whether it is there. True once."""
        if self._found or now < self._check_at:
            return False
        self._check_at = now + LOG_CHECK_SECONDS
        try:
            with open(self._path, "rb") as log:
                log.seek(self._position)
                text = log.read(LOG_READ_SIZE)
        except OSError:
            return False
        # Again next time, in case the end has only the beginning of it.
        self._position += max(len(text) - len(NINE_BIT_BUG), 0)
        self._found = NINE_BIT_BUG in text
        return self._found


def writes_whole_runs(log_path):
    """Whether the FS-UAE that logs there sends packets whole. Only to be asked
    once it has been connected to: until then the log is the last game's."""
    try:
        with open(log_path, "rb") as log:
            return WHOLE_RUNS in log.read(LOG_READ_SIZE)
    except OSError:
        return False


def send_at_once(connection):
    """Messages are a few bytes each and the other end waits for them."""
    connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    connection.setblocking(False)


def acknowledge_at_once(connection):
    """FS-UAE writes single bytes without TCP_NODELAY, so its system holds each
    back until the last was acknowledged, which can take 40 ms. Linux forgets
    this setting, so it is repeated after every read. Only Linux has it."""
    quick_acknowledge = getattr(socket, "TCP_QUICKACK", None)
    if quick_acknowledge is not None:
        with contextlib.suppress(OSError):
            connection.setsockopt(socket.IPPROTO_TCP, quick_acknowledge, 1)


class LinkCable(threading.Thread):
    """Joins the FS-UAE on this computer to its lobby game.

    kind is the game's kind of link. emulator_log is where FS-UAE logs, if a
    serial cable is to look there for what this FS-UAE can do. port is where
    FS-UAE must listen; it is chosen here, before FS-UAE is configured.
    on_message(text, warning) is called on this thread: marshalling onto the UI
    thread is the caller's job.
    """

    def __init__(
        self,
        host,
        lobby_port,
        game_id,
        slot,
        token,
        on_message,
        port=None,
        kind=LINK_CONTROLS,
        emulator_log=None,
    ):
        super().__init__(name=f"link-{game_id[:8]}", daemon=True)
        self.port = port or free_local_port()
        self._address = (host, int(lobby_port))
        self._handshake = handshake(game_id, slot, token)
        self._on_message = on_message
        self._stopped = threading.Event()
        self._amiga: socket.socket | None = None
        self._lobby: socket.socket | None = None
        self._amiga_retry_at = 0.0
        self._lobby_retry_at: float | None = 0.0  # None: not again
        self._lobby_received = b""
        self._lobby_heard = 0.0
        self._was_connected = False
        self._loss_reported = False
        self.kind = kind
        end = CableEnd if kind == LINK_SERIAL else AmigaEnd
        self.end: AmigaEnd | CableEnd = end(
            self._to_amiga, self._to_lobby, on_message
        )
        self._emulator_log = emulator_log if kind == LINK_SERIAL else None
        self._bug_watch = NineBitBugWatch(self._emulator_log)

    def stop(self, timeout=2.0):
        """Unplug it. It is a daemon thread, so one that is still busy trying
        to reach a lobby can be left to finish."""
        self._stopped.set()
        if self.is_alive():
            self.join(timeout)

    def run(self):
        logger.info(f"link cable started, FS-UAE's serial port = {self.port}")
        try:
            while not self._stopped.is_set():
                self._turn()
        except Exception:
            logger.exception("the link cable failed")
            self._on_message("the link between the Amigas has failed", True)
        finally:
            if self._amiga is not None:
                self._amiga.close()
            if self._lobby is not None:
                self._lobby.close()
            logger.info("link cable stopped")

    def _turn(self):
        now = time.monotonic()
        if self._amiga is None and now >= self._amiga_retry_at:
            self._connect_amiga(now)
        if (
            self._lobby is None
            and self._lobby_retry_at is not None
            and now >= self._lobby_retry_at
        ):
            self._connect_lobby()
        now = time.monotonic()
        if (
            self._lobby is not None
            and now - self._lobby_heard > LOBBY_SILENCE_SECONDS
        ):
            self._lose_lobby(now)
        self.end.tick(now)
        # Only once FS-UAE runs: until then the log is that of the last game.
        if self._amiga is not None and self._bug_watch.found_now(now):
            self._on_message(
                "this FS-UAE has a bug that loses everything this game "
                "receives over the serial port. The game needs an FS-UAE "
                "with the 9-bit serial fix to link",
                True,
            )
        connections = [c for c in (self._amiga, self._lobby) if c is not None]
        if not connections:
            self._stopped.wait(POLL_SECONDS)
            return
        ready, _, _ = select.select(
            connections, [], [], self.end.wait(time.monotonic())
        )
        # The lobby first: it may have just what the Amiga is about to ask.
        for connection in reversed(connections):
            if connection not in ready:
                continue
            if connection is self._lobby:
                self._read_lobby(time.monotonic())
            elif connection is self._amiga:
                self._read_amiga(time.monotonic())

    # --- FS-UAE --------------------------------------------------------------

    def _connect_amiga(self, now):
        self._amiga_retry_at = now + AMIGA_RETRY_SECONDS
        try:
            connection = socket.create_connection(
                ("127.0.0.1", self.port), timeout=0.2
            )
        except OSError:
            return  # it hasn't started yet
        send_at_once(connection)
        acknowledge_at_once(connection)
        self._amiga = connection
        logger.info("connected to FS-UAE's serial port")
        if isinstance(self.end, CableEnd) and self._emulator_log:
            whole = writes_whole_runs(self._emulator_log)
            self.end.hold_seconds = 0 if whole else HOLD_SECONDS
            logger.info(f"FS-UAE sends packets whole: {whole}")

    def _to_amiga(self, data):
        if self._amiga is None:
            return
        try:
            whole = self._amiga.send(data) == len(data)
        except BlockingIOError:
            whole = False
        except OSError:
            return  # it has gone, and reading finds out
        if not whole:
            # FS-UAE has read nothing for long, so it is probably paused.
            # Waiting for it would hold up the lobby's pings too. What comes
            # next must not follow a packet that was cut short, so end this
            # connection: reading then finds the end, as for the lobby below.
            logger.warning("FS-UAE doesn't read its serial port; unplugged it")
            self._on_message(
                "FS-UAE has read nothing from its serial port for too long, "
                "so the link was unplugged. If the game doesn't link again, "
                "restart it",
                True,
            )
            with contextlib.suppress(OSError):
                self._amiga.shutdown(socket.SHUT_RDWR)

    def _read_amiga(self, now):
        assert self._amiga is not None
        try:
            data = self._amiga.recv(4096)
            acknowledge_at_once(self._amiga)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if data:
            self.end.receive(data, now)
            return
        self._amiga.close()
        self._amiga = None
        self._amiga_retry_at = now + AMIGA_RETRY_SECONDS
        self.end.close(now)

    # --- The lobby -------------------------------------------------------------

    def _connect_lobby(self):
        """Blocks for up to LOBBY_TIMEOUT. Nothing is linked meanwhile, so the
        Amiga has nothing to wait for but a "not yet"."""
        connection = None
        try:
            connection = socket.create_connection(
                self._address, timeout=LOBBY_TIMEOUT
            )
            connection.sendall(self._handshake)
            answer = connection.recv(1)
            if not answer:
                raise ConnectionError("no answer")
            if answer[0] == ANSWER_ACCEPTED:
                send_at_once(connection)
        except OSError as e:
            if connection is not None:
                connection.close()
            self._lobby_retry_at = time.monotonic() + LOBBY_RETRY_SECONDS
            logger.debug(f"could not reach the lobby's link: {e}")
            self._report_loss()
            return
        if answer[0] != ANSWER_ACCEPTED:
            connection.close()
            self._lobby_retry_at = None
            self._refused(answer[0])
            return
        self._lobby = connection
        self._lobby_received = b""
        self._lobby_heard = time.monotonic()
        self.end.lobby_connected()
        if self._loss_reported:
            self._on_message("connected to the lobby again", False)
        else:
            self._on_message(
                "serial link connected to the lobby. Now choose the link in "
                "the game's own menu, on every Amiga",
                False,
            )
        self._was_connected = True
        self._loss_reported = False

    def _refused(self, answer):
        if answer == ANSWER_UNSUPPORTED:
            text = "the lobby needs another version of the launcher to link"
        elif self._was_connected:
            text = "the linked game has ended"
        else:
            text = "the lobby refused the link: has the game ended?"
        self._on_message(text, True)

    def _report_loss(self):
        if not self._loss_reported:
            self._loss_reported = True
            self._on_message(
                "no connection to the lobby for the link; trying again", True
            )

    def _to_lobby(self, data):
        if self._lobby is None:
            return
        try:
            whole = self._lobby.send(data) == len(data)
        except OSError:  # also when the lobby has read nothing for long
            whole = False
        if not whole:
            # Reading then finds the end. Losing it here instead would do so
            # in the middle of answering something else.
            with contextlib.suppress(OSError):
                self._lobby.shutdown(socket.SHUT_RDWR)

    def _read_lobby(self, now):
        assert self._lobby is not None
        try:
            data = self._lobby.recv(4096)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self._lose_lobby(now)
            return
        self._lobby_heard = now
        self._lobby_received += data
        try:
            self._deliver_messages(now)
        except LinkProtocolError as e:
            logger.warning(f"unexpected link message from the lobby: {e}")
            self._lose_lobby(now)

    def _deliver_messages(self, now):
        while self._lobby_received:
            kind = self._lobby_received[0]
            size = self.end.message_sizes.get(kind)
            if size is None:
                raise LinkProtocolError(f"type 0x{kind:02x}")
            if len(self._lobby_received) <= size:
                return
            start = 1
            if kind == OTHER_BYTES:  # what follows is how many there are
                start, size = 2, self._lobby_received[1]
                if len(self._lobby_received) < start + size:
                    return
            data = self._lobby_received[start : start + size]
            self._lobby_received = self._lobby_received[start + size :]
            self.end.deliver(kind, data, now)

    def _lose_lobby(self, now):
        assert self._lobby is not None
        self._lobby.close()
        self._lobby = None
        self._lobby_retry_at = now + LOBBY_RETRY_SECONDS
        self.end.lobby_lost(now)
        self._report_loss()
