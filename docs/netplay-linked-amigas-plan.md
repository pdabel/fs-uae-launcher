# Linked Amigas: a lobby game type for two or three separate Amigas

**Status:** proposed, 2026-12-31. Nothing is built in this repository. A prototype on
one computer runs at full speed with a 100 ms round trip, so the suggestion is to go
ahead with [shared controls](#two-kinds-of-link) once the
[remaining checks](#phase-0-is-it-playable) pass.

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
| Tried with delay | Yes, 100 ms | No |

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
| Linking was not reliable | The first attempt stopped at "please wait"; it worked after both Amigas were restarted. Cause unknown | [Phase 5](#phase-5-serial-cable) measures it first |
| The game times out quickly | Its [disassembly](https://github.com/Vesuri/stuntcarracer) allows about 3 ms between the bytes of a setup packet | Uneven delivery may break setup. Holding packets until complete may help; not proven |
| It waits for the other player during a race | Same source, `handleNetworkProtocol` | Delay will probably lower the frame rate. How much is unknown |
| `parallel_port = tcp://` is output only | `doprinter()` writes to the socket and nothing reads it | It cannot link two Amigas |
| CTS, DSR and CD always read as off over TCP | `getserstat()` returns early without a serial device | A game that waits for them will not link |

**Not tried:** any network delay, two computers, Windows, macOS, or any other game.

### The FS-UAE fix

In `readser()`, for both the TCP and the device path:

```diff
-				*buffer = buf[0];
+				*buffer = (uae_u8) buf[0];
```

```diff
-		*buffer = b;
+		*buffer = (uae_u8) b;
```

This repository does not modify FS-UAE's source, so the fix goes to
[FS-UAE](https://github.com/FrodeSolheim/fs-uae), branch `fs-uae-3.1`. From the
source, 8-bit serial games are not affected by the bug, and Nitro 2027 confirms it.

Worth sending at the same time: `TCP_NODELAY` on the serial port's connection, which
would make `TCP_QUICKACK` unnecessary on every system.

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

### Lobby API

| Call | Change |
| --- | --- |
| `POST /game` | Optional `"link"`: `"controls"` with 2 or 3 `players`, or later `"serial"` with 2. Absent means an FSNP game, as before. Anything else is `400` |
| `POST /game/{id}/players` | Optional `"link"`: the kind this launcher can run. Joining a linked game without the same kind is `409`, "needs a newer launcher" |
| `GET /game/{id}` | `link`, omitted for FSNP games |
| `POST /lobby` | `link` on each game, omitted for FSNP games |

Creating, config sync, ready reports, auto-start, listing and ending are reused.
Both sides update separately, so two cases need care:

- **New launcher, old lobby.** The lobby answers `400 unknown field`.
  `LobbyClient.create_game` now retries without the optional fields; it must not do
  that for `link`, or it would silently create an FSNP game. Say that the lobby is
  too old instead.
- **Old launcher, new lobby.** It lists the game and offers **Join**. The `409` above
  stops it before it can start FS-UAE as an FSNP client.

### The link connection

`sniff.go` picks the protocol from the first four bytes. `FSLK` is new:

| Bytes | Field |
| ---: | --- |
| 4 | `FSLK` |
| 1 | version, `1` |
| 1 | slot, from 0 |
| 36 | game ID, ASCII |
| 32 | that slot's player token, ASCII |

The server answers with one byte: `0` accepted, `1` unsupported version, `2`
refused. An unknown game and a wrong token both get `2`. What follows depends on the
game's `link`. For both kinds:

- `TCP_NODELAY` on both sides, small bounded buffers, a write deadline and a rate cap.
- The link ends when the host ends the game, or when the players have not all
  connected within the game launch timeout.
- Logs have byte counts, timings and connection times, never contents or tokens.

This lives in a new package, `fsnp-server/internal/link`. In the lobby, `entry.g`
now also means "has started"; that becomes a small interface which both
`game.Game` and the link satisfy. The FSNP router must not find a linked game by
password hash.

#### Shared controls

Each launcher sends its player's byte for each picture, and the server passes it on to
the others at once. The launcher answers its Amiga from the bytes that have arrived and
its own player's, which never leave the computer. (Sending complete sets back to all
would be simpler, but each player would then wait for their own byte's round trip.)

| Message | From | Holds |
| --- | --- | --- |
| Controls | launcher | This player's byte for the next picture |
| Step | launcher | This player's byte for the next setup exchange, which is never late |
| Byte | server | Controls or step: another player's slot and next byte |
| Late | server | How many pictures late controls are used from here on |
| Left | server | A player has gone, so the game shows `LINK LOST` at once |
| Ping | both | To measure each player's round trip |

- **The Amiga is answered at once by its own launcher**, which only waits if another
  player's byte has not arrived. This is what keeps the speed.
- **Every launcher must use the bytes of the same picture for the same picture**, also
  when the lateness changes. A *late* message is sent in order with the bytes, and holds
  the most pictures that the server has from any player. No launcher can have answered
  one that uses a later picture, so the change starts with the first that does.
- **The server picks the lateness** when the game starts. A byte takes half of its
  sender's ping plus half of its receiver's. The slowest pair, plus a margin for
  unevenness, is rounded up to whole pictures of 40 ms, and is at least 1. Two players
  with 50 ms each to the server get 2. The first version keeps it for the whole game;
  the message allows changing it later.
- The server never interprets the bytes. The game itself checks that its races are
  still the same.
- A dropped connection ends the link in the first version. The game goes back to its
  settings screen, and the players can link again from there.

The messages between the Amiga and the launcher are those of `src/serlink.s`. Any game
that speaks them can use this kind of link, not only Nitro 2027.

#### Serial cable

Everything after the `0`, in both directions, is the raw contents of the cable.

- The server never interprets the bytes.
- Bytes sent while the other end is not connected are dropped, as on a real cable.
- A second connection for a slot replaces the first, so a launcher can reconnect.
- The link also ends when neither end has been connected for 30 seconds.
- The rate cap is well above MIDI speed (about 6 KB/s with markers).

### Launcher

1. The session snapshot says the game is a linked one. The launcher keeps this in a
   local key, `__netplay_link`, which is neither `sync` nor `checksum`. The config
   hash and its fixture do not change.
2. `prepare_config` then leaves out every `netplay_*` option and sets
   `serial_port = tcp://127.0.0.1:PORT`, on a free port, replacing any the user set.
3. A new `launcher/netplay/link_cable.py` connects to the lobby and to FS-UAE on a
   worker thread and works until FS-UAE exits. For shared controls it takes over the
   Amiga's side of the prototype's `tools/serial_hub.py`; for a cable it passes bytes
   both ways and reconnects to the lobby if the connection drops.
4. The activity log says when each Amiga is linked, the ping and the lateness. If a
   game runs slowly, it says whether pictures waited for the network or the computer
   could not keep up. For a cable it warns if FS-UAE's log contains `9-bit serial
   emulation sync lost`, which means its FS-UAE lacks the fix.

`/wait` is left out on purpose: with it, a cable that fails to connect leaves a black
screen with no explanation. Without it, the Amiga boots with the cable unplugged.

An answer that comes a millisecond late is not a problem, but the user interface must
not hold up the worker thread for tens of milliseconds. The prototype was a program of
its own. If the thread proves uneven, run it as a separate process.

Each player controls their own Amiga, so both use joystick port 1.

### User interface

- **Host game** gets a *Type* choice: *Same screen (Net Play)* or *Linked Amigas*, with
  *Linked Amigas (serial cable)* added in phase 5. It limits the number of players.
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

Move the agreed design into
[netplay-go-server-design.md](netplay-go-server-design.md) and
[netplay-rooms-design.md](netplay-rooms-design.md), with rollout entries.

### Phase 2: server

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

| File | Change |
| --- | --- |
| `launcher/netplay/lobby_client.py` | `link` on create and join, no fallback |
| `launcher/netplay/link_cable.py` (new) | Answers the Amiga, and talks to the lobby |
| `launcher/netplay/netplay.py`, `launcher/launcher_config.py`, `launcher/launcherapp.py` | Start and stop the link; `__netplay_link`; FS-UAE options |

Tests: the link against fake FS-UAE and lobby sockets, including damaged and repeated
questions from the Amiga and a drop; prepared config has `serial_port` and no
`netplay_*`; an FSNP game's prepared config is unchanged; a contract test with two
Python links through a real `fsnp-server`.

**Check Windows and macOS here**, before the user interface: without `TCP_QUICKACK`
each picture may wait about 40 ms or more for FS-UAE's bytes. If it does, the answers
are `TCP_NODELAY` in FS-UAE, or a question from the Amiga that fits in one byte.

### Phase 4: user interface and release

`launcher/netplay/lobby_browser_panel.py` and `lobby_browser.py`, Qt tests in every
theme, and user documentation with a list of games that have been tried. Then play a
full race between two homes.

### Phase 5: serial cable

First, with the fixed FS-UAE and a local relay that can add delay:

| Check | Go ahead if |
| --- | --- |
| Link *Stunt Car Racer*, from a fresh start, 10 times with plain forwarding | 10 of 10. If not, repeat with packets held until complete, and use whichever is reliable |
| A full race at 30, 60 and 100 ms round trip, with some jitter | Still enjoyable at 60 ms or more |

If 60 ms is not playable, stop: old games would then be for one home network only.
Otherwise add `"serial"` to the server, with tests that bytes arrive unchanged and in
order both ways, unplugged bytes are dropped and reconnecting works; then to the
launcher and the *Type* choice. 9-bit games will not work for players until they have
a fixed FS-UAE.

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
| How do players get a fixed FS-UAE, for phase 5? | Wait for an official release; until then, say in the dialog that some games need it |
