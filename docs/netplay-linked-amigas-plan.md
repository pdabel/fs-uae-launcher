# Linked Amigas: a lobby game type for two or three separate Amigas

**Status:** started, 2026-12-31. [Both kinds of link](#two-kinds-of-link) are built in the
server and the launcher, and [described for players](netplay-rooms-design.md#linked-amigas).
Shared controls are tested with simulated Amigas. The serial cable carries *Stunt Car Racer*
between two FS-UAE on one computer, [with our patches](fs-uae-fork.md). A prototype of
shared controls on one computer runs at full speed with a 100 ms round trip.
Some of the [first checks](#phase-0-is-it-playable) are still to be made, two computers
above all.

Some games join several Amigas, each with its own screen. This plan adds that type of
game to `fsnp-server --lobby`: each player runs their own FS-UAE, and the lobby
carries what the Amigas say to each other.

## Two kinds of link

| | Shared controls | Serial cable |
| --- | --- | --- |
| `link` in the API | `"controls"` | `"serial"` |
| For | Games made for it: Nitro 2027 now | Old null-modem games, such as *Stunt Car Racer* |
| What travels | One byte per player per picture | The raw bytes on the cable |
| Players | 2 or 3 | 2 |
| Delay | Hidden: controls are used a few pictures late, and the game keeps its speed | Up to the game. Most wait for each other, so it slows down |
| FS-UAE | Works unmodified | 9-bit games need a [fixed FS-UAE](#the-fs-uae-fix) |
| Tried with delay | Yes, 100 ms | Yes, 100 ms, with *Stunt Car Racer* |

**Shared controls come first.** They are proven further, need no change to FS-UAE,
and are the only one that can hide the network. It is the idea Net Play itself uses:
every computer runs the whole race and gets the same controls for each picture. The
serial cable reuses the same lobby code afterwards.

## How it differs from Net Play

| | Net Play game (FSNP) | Linked game |
| --- | --- | --- |
| Amigas | One, kept identical on every computer | One for each player |
| Screen | Everyone sees the same | Each player has their own |
| Who keeps the players together | FS-UAE, every frame | The game, every picture |

FSNP v1 is not involved and does not change. A linked game must never start
FS-UAE with `netplay_server`, or the players would share one Amiga.

## What is known

### Shared controls

Tried with Nitro 2027 in unmodified FS-UAE 3.2.35, two cycle-exact A1200s on one
laptop. The prototype is on the `link-serial` branch of the `nitro-parallel-link`
repository: the Amiga's driver is `src/serlink.s`, the program that joins the ports
`tools/serial_hub.py`, and the results are in `docs/link_delay_test.md`.

| Finding | Evidence | Consequence |
| --- | --- | --- |
| Full speed with no delay | 25.0 pictures/s, the same as one Amiga, with controls 2 pictures late | The method works in FS-UAE |
| Full speed at 100 ms | 25.0 pictures/s for a whole race of over two minutes | The target is met on one computer |
| 2 pictures late, 80 ms, is fine to steer | Dave, in both runs | The usual lateness can be 2 |
| 8-bit serial works without the FS-UAE fix | As above | No new FS-UAE release is needed for this kind |
| Waiting back and forth is what costs time | The same game linked over the parallel port, with several exchanges for each byte, was seriously slow even without delay. FS-UAE works out a frame in a burst and then sleeps | The Amiga must be answered from its **own** computer, at once. It must never wait for the server |
| FS-UAE does not set `TCP_NODELAY` | `src/support/socket.cpp`; it writes single bytes | The system may hold them back about 40 ms. The prototype avoids this with `TCP_QUICKACK`, which **only Linux has** |
| A slow computer looks like a slow link | The first runs were on a laptop in its power-saving mode, which was changed together with the link, so the share of each is unknown | Tell the two apart in the log |

In simulation, with the real driver, three Amigas also keep full speed at 100 ms with
controls 2 pictures late, and at 150 ms it takes 3.

**Not tried:** an uneven connection, three Amigas in FS-UAE, two computers, FS-UAE
v3.1.66, Windows, macOS.

### Serial cable

Tried on one computer with FS-UAE 3.2.35 and *Stunt Car Racer*.

| Finding | Evidence | Consequence |
| --- | --- | --- |
| FS-UAE discards all 9-bit serial data on x86 | `readser()` in `src/od-fs/parser.cpp` returns a signed `char`, so marker `0xA8` never equals `0xA8`. The log had 37,713 `9-bit serial emulation sync lost` lines. The same code is in v3.1.66 and v3.2.35 | *Stunt Car Racer* (`SERPER = $8174`, 9-bit) needs a [fixed FS-UAE](#the-fs-uae-fix) |
| With that fixed, the game links | Two Amigas linked with a two-byte patch to a copy of the program, and one session ran for about three minutes through a relay | The approach works locally |
| Linking was not reliable | The first attempt stopped at "please wait"; it worked after both Amigas were restarted | Confirmed with the game: the next two findings |
| The game times out quickly | Its [disassembly](https://github.com/Vesuri/stuntcarracer) allows about 3 ms between the bytes of a setup packet | Packets must arrive whole |
| FS-UAE divides packets | A test program between two FS-UAE: with a ping of 37 ms, over a quarter of the packets had a gap of more than 3 ms. Kept for 25 ms, none had, but of *Stunt Car Racer*'s own packets four in ten still did | FS-UAE must [send them whole](netplay-go-server-design.md#serial-cable-messages). The launcher keeps them for 25 ms only if it does not |
| FS-UAE ends words early | In cycle exact mode they left after 1 to 13 lines instead of 16. The game missed an interrupt and sent the rest of its packet at the next vertical blank | [Patch 0004](fs-uae-fork.md#the-patches) |
| The bug can be recognised | Only it makes FS-UAE log `FFFFFFA8 != A8` | The launcher looks for that, and tells the player |
| It waits for the other player during a race | Same source, `handleNetworkProtocol` | Delay lowers the frame rate: 5.8 to 6.3 a second without any, 5.2 at a ping of 60 ms and 4.9 at 100 ms |
| `parallel_port = tcp://` is output only | `doprinter()` writes to the socket and nothing reads it | It cannot link two Amigas |
| CTS, DSR and CD always read as off over TCP | `getserstat()` returns early without a serial device | A game that waits for them will not link |

**Not tried:** two computers, a race to the end, Windows, macOS, or any other game.

### The FS-UAE fix

`readser()` reads each byte as a signed `char`. [A patched FS-UAE](fs-uae-fork.md) has the
patch, how to build FS-UAE with it, and how to keep it in a fork. This repository does not
hold FS-UAE's source. From the source, 8-bit serial games are not affected by the bug, and
Nitro 2027 confirms it.

The other patches there keep the game's packets whole. One of them sets `TCP_NODELAY` on the serial port's connection, which makes
`TCP_QUICKACK` unnecessary. Without either, packets between two emulators on one computer went
to and fro a quarter as fast.

## Design

```text
Amiga 1 ── FS-UAE ──tcp 127.0.0.1── launcher ──┐
                                               ├── fsnp-server :25101
Amiga 2 ── FS-UAE ──tcp 127.0.0.1── launcher ──┘
```

The launcher's end is the same place in both kinds of link, but does different work:
with shared controls it answers its Amiga itself, and with a cable it only passes
bytes on. Players reach the lobby on its existing port. Nobody has to forward a port except
whoever hosts the lobby, as now.

### Server

The lobby API, the link connection and the shared-controls messages are in the
[server design](netplay-go-server-design.md#linked-amigas), and what that means for older
launchers and lobbies in the [lobby browser guide](netplay-rooms-design.md#linked-amigas).

The messages between the Amiga and the launcher are those of `src/serlink.s`. Any game
that speaks them can use this kind of link, not only Nitro 2027.

#### Serial cable

The [server design](netplay-go-server-design.md#serial-cable-messages) has the messages. The
first proposal was to send the cable's bytes with nothing around them. They are in messages
instead, so that pings can find a connection that has died, and measure it for the player.

### Launcher

1. The session snapshot says the game is a linked one. `Netplay` then makes a
   `LinkCable` and passes it to `LauncherApp.start_local_game`. No config key says so,
   and the config hash and its fixture do not change.
2. `prepare_linked_config` leaves out every `netplay_*` option and sets
   `serial_port = tcp://127.0.0.1:PORT`, on a free port, replacing any the user set.
3. `launcher/netplay/link_cable.py` connects to the lobby and to FS-UAE on a
   worker thread and works until FS-UAE exits. For shared controls it has the
   Amiga's side of the prototype's `tools/serial_hub.py`; for a cable it passes bytes
   both ways. It reconnects to the lobby if the connection drops.
4. The activity log says when each Amiga is linked, the ping and the lateness. If a
   game runs slowly, it says whether pictures waited for the network or the computer
   could not keep up. For a cable it warns if FS-UAE's log contains `FFFFFFA8 != A8`, which
   means its FS-UAE lacks the fix.

`/wait` is left out on purpose: with it, a cable that fails to connect leaves a black
screen with no explanation. Without it, the Amiga boots with the cable unplugged.

An answer that comes a millisecond late is not a problem, but the user interface must
not hold up the worker thread for tens of milliseconds. The prototype was a program of
its own. If the thread proves uneven, run it as a separate process.

Each player controls their own Amiga, so both use joystick port 1.

### User interface

- **Settings → Net Play** has *Link Amigas by serial port*, on by default.
- **Host game** has a *Type* choice: *Same screen (Net Play)*, *Linked Amigas: null-modem
  cable* or *Linked Amigas: shared controls*. It limits the number of players.
- **Link Amigas…**, beside it, opens the same dialog with the cable chosen, for players who
  look for a serial link and not for a type of game to host.
- The Games table marks linked games.
- A note in the dialog: the game itself must support this link, and each player
  chooses it in the game's own menu.

### Security

- The slot's token is required to plug in, so a listed game's link cannot be read by
  someone who has not taken a slot.
- FS-UAE's port listens on `127.0.0.1` only.
- Peer bytes go only to the emulated serial port. They are never logged, shown or
  used as a path or command.
- Like the rest of the lobby, it is not encrypted.

## Phases

Each phase from 1 on is one reviewable commit or PR that passes both suites.

### Phase 0: is it playable?

No code in this repository. With the prototype and Nitro 2027:

| Check | Go ahead if | Result |
| --- | --- | --- |
| A race with no added delay | Normal speed | **Passed**, 25.0 pictures/s |
| A race at 100 ms | Normal speed, and still enjoyable | **Passed**, 2 pictures late |
| A race at 100 ms and uneven, up to 30 ms more each way | Normal speed at 2 or 3 pictures late | Not tried |
| Three Amigas | Normal speed, on a computer that can run three | Not tried |
| Two computers, on one network and then between two homes | As on one computer | Not tried. The prototype can, and passes its tests over a network 50 ms away |
| FS-UAE v3.1.66 | As 3.2.35 | Not tried |

**The two computers are the important one.** The prototype has its two halves apart for
it, as in the design: `Player` answers the Amiga on each computer, and `Table` is the
server's part. They are a first draft of phases 3 and 2, with their messages and tests.

### Phase 1: design record

**Done.** The server's part is in [netplay-go-server-design.md](netplay-go-server-design.md#linked-amigas)
and [netplay-rooms-design.md](netplay-rooms-design.md#linked-amigas). It adds to the
first proposal what linking again needs: rounds, and messages to look, stop looking and
leave.

### Phase 2: server

**Done** for shared controls, with synthetic players. It has not carried a real game yet.

| File | Change |
| --- | --- |
| `internal/link/` (new) | Handshake, bytes, lateness, limits |
| `internal/lobby/sniff.go` | Route `FSLK` |
| `internal/lobby/lobby.go`, `session.go`, `listing.go`, `api.go` | `link` field, started state, join check |
| `fsnp-server/README.md` | API and the link connection |

Tests, under the race detector: every player gets the same bytes in the same order,
with 2 and 3 players and uneven arrival; the lateness chosen for given pings; a change
of lateness gives every player the same controls for every picture; a player who leaves
is reported at once; wrong token, slot, game and version are refused; a stalled or
flooding player cannot grow memory or block the lobby; an `FSNP` handshake cannot reach
a linked game; shutdown closes links; requests without `link` behave exactly as before.

### Phase 3: launcher

**Built, except for the check on Windows and macOS.** Two and three simulated Amigas
play through real links and a real `fsnp-server`, and the prototype's real Amiga driver,
on an emulated 68000, passes its tests against the launcher's end. On Linux an answer
took 0.42 ms (median) and 0.73 ms at most, at 25 pictures/s.

| File | Change |
| --- | --- |
| `launcher/netplay/lobby_client.py` | `link` on create and join, no fallback |
| `launcher/netplay/link_cable.py` (new) | Answers the Amiga, and talks to the lobby |
| `launcher/netplay/netplay.py`, `launcher/launcherapp.py` | Start and stop the link; FS-UAE options |

Tests: the link against fake FS-UAE and lobby sockets, including damaged and repeated
questions from the Amiga and a drop; prepared config has `serial_port` and no
`netplay_*`; an FSNP game's prepared config is unchanged; a contract test with two
Python links through a real `fsnp-server`.

**Windows and macOS are still to be checked**, before a release: without `TCP_QUICKACK`
each picture may wait about 40 ms or more for FS-UAE's bytes. If it does, the answers
are `TCP_NODELAY` in FS-UAE, or a question from the Amiga that fits in one byte.

### Phase 4: user interface and release

**Built:** the setting, the *Type* choice, the mark in the Games table, their Qt tests
and the [player's guide](netplay-rooms-design.md#linked-amigas).

**Left:** play Nitro 2027 through the launcher, first on one computer, then a full race
between two homes. Then list the games that have been tried in the guide.

### Phase 5: serial cable

**Built** in the server and the launcher, and tried with *Stunt Car Racer* and five patches
to FS-UAE, on one computer with a relay that adds delay:

| Check | Result |
| --- | --- |
| Link *Stunt Car Racer*, from a fresh start, 10 times | 10 of 10 |
| Menus at 0, 30, 60 and 100 ms round trip | In step, for 42 to 138 choices each |
| A race at 0, 60 and 100 ms | In step for its first 15 to 40 seconds. Driven by a script, so no lap was finished |
| The unfixed FS-UAE | Stays at "Linking", and the launcher says why |

**Left:** a full race by two people, between two homes. Only they can say whether it is
enjoyable at their ping. 9-bit games will not work for players until they have a fixed
FS-UAE.

### Not planned: the parallel port

- FS-UAE's two-way parallel port is `vpar`, used with
  `parallel_port = raw:/path/to/pty`. It is not compiled on Windows.
- Every signal change is a message that must cross the network. The linked Nitro
  showed what that costs: seriously slow in FS-UAE even on one computer.
- Cables differ between games (ParNet, custom rings), so each wiring needs its own
  mapping.

## Decisions needed

| Question | Suggested |
| --- | --- |
| What should the feature be called? | *Linked Amigas* |
| Who chooses the lateness? | The server, from the players' pings, with no setting in the first version |
| Which FS-UAE versions must work? | The launcher's v3.1.66 and the installed 3.2.35 |
| How do players get a fixed FS-UAE, for phase 5? | From [a fork](fs-uae-fork.md), which has the patches until an official release does. The dialog says that some games need it |
