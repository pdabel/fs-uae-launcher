# FSNP Server in Go

Design proposal for replacing the Python netplay game server in `launcher/server/game.py` with a static Go binary that speaks the same wire protocol, isolates client failures, reconnects players, and can host many games from one process.

| | |
|---|---|
| **Status** | Phases one to three done — steps 1–10: the server is built, verified in real FS-UAE sessions, spawned and bundled by the launcher, the Python server is deleted, the lobby hosts many games on one port, 25101, and each game's config lives in its lobby session (step 10). IRC has since been replaced by the lobby browser in [netplay-rooms-design.md](netplay-rooms-design.md). Rejoin (phase four) is a nice-to-have, not started |
| **Date** | 2026-09-13 |
| **Protocol** | FSNP v1, byte-compatible |
| **Scope** | server + launcher spawn path; one small fix to the emulator client, reconnect later |
| **Client source** | `fs-uae/libfsemu/src/emu/netplay.c` — `v3.1.66` (branch `fs-uae-3.1`, what's played today) and master `fd6fa3656` |

## Contents

1. [Summary](#summary)
2. [How it works today](#how-it-works-today)
3. [The wire contract](#the-wire-contract)
4. [What the C client actually does](#what-the-c-client-actually-does)
5. [What breaks](#what-breaks)
6. [Proposed Go design](#proposed-go-design)
7. [Design details](#design-details)
8. [Launcher integration](#launcher-integration)
9. [Future: the session owns the config](#future-the-session-owns-the-config)
10. [Repository layout](#repository-layout)
11. [Go package layout](#go-package-layout)
12. [Rollout](#rollout)
13. [Risks](#risks)

## Summary

The current server is a 760-line Python script that runs one game per process, spawned by re-executing the whole launcher. It works, but a single client hiccup kills the session for everyone, reconnect is stubbed, and the 50 Hz tick competes with reader threads for the GIL. None of that is inherent to the protocol — it's the process and threading model.

The proposal keeps **FSNP v1 byte-identical** (FS-UAE's C client is the fixed party) and changes what's behind the socket: a game goroutine that owns all state, per-connection reader and writer goroutines talking to it over channels, a deadline-based ticker, and an optional HTTP lobby so the Docker image can host more than one fixed game.

> **Found while reading the C client:** the emulator actually played today (`v3.1.66`, branch `fs-uae-3.1`) matches `game.py` exactly. But the fork's **master** renumbered the extended-message commands in June 2025 (`fd6fa3656`, "Allow 8 players + 1 spectator/streamer") without touching `game.py`. Against a master build the Python server's first post-handshake word is an unknown command and the emulator disconnects. The Go server needs to decide which numbering it speaks — see [What the C client actually does](#what-the-c-client-actually-does).

> **Decided:** target `v3.1.66` — it's the released version, and what both people actually running netplay sessions here use today. Master's 9-player renumbering isn't a live decision to make; it only becomes relevant if a client build newer than `v3.1.66` enters use, at which point it needs a deliberate protocol-version bump, not a silent break. The Go server ships as a static binary next to the launcher, with the lobby API and multi-game hosting as a second phase. Reconnect needs client-side work and was scoped as a third phase; it has since been redesigned to avoid that and moved to phase four, after config in the session (see [Rollout](#rollout)).

## How it works today

Hosting from the launcher (`/hostgame`) picks a free port from 25102–25500, re-executes `sys.executable + sys.argv + --server`, sleeps two seconds, and opens a window whose close button calls `process.kill()`. The Docker image runs the same script standalone on port 25101 with a fixed player count.

Inside the process there are four kinds of thread sharing two locks:

```mermaid
flowchart LR
    accept["accept thread<br/><small>1 s timeout loop</small>"]
    client["client thread × N<br/><small>recv(1) handshake, recv(4) loop</small>"]
    loop["game loop thread<br/><small>sleep + busy-wait, 20 ms</small>"]
    main["main thread<br/><small>poll game.stop / 100 ms</small>"]
    game["<b>Game state</b><br/><small>game.lock, clients[], frame<br/>mem/rnd rings, Client.lock each</small>"]
    sockets["client sockets"]

    accept -- spawns --> client
    client -- "input, checks, pong" --> game
    loop -- "frame++, broadcast, ping" --> game
    game -- "sendall() inline, under lock" --> sockets
    client -. "any exception → game.stop = True" .-> main
    loop -. "any exception → game.stop = True" .-> main

    style game stroke-width:2px
```

Readers and the tick both mutate one shared `Game` under locks, and sends happen inline from whichever thread holds the lock. The dashed edges are the failure path — an exception anywhere stops the game for every player.

## The wire contract

This is the part that must not change. The emulator's netplay client (`libfsemu/src/emu/netplay.c` in the fs-uae repo) speaks it, and every quirk below is observable from the other side of the socket.

### Handshake

TCP with `TCP_NODELAY`. The first four bytes are either `PING` (server replies `PONG` and closes — this is what `ConnectionTester` uses) or `FSNP` followed by:

| Bytes | Field | Notes |
|------:|-------|-------|
| 1 | protocol version | must equal `1`, else `ERROR_PROTOCOL_MISMATCH` |
| 4 | password hash | `sha1("FSNP" + ascii_only(password))[:4]`, big-endian. Non-ASCII characters are silently dropped. **Four zero bytes when no password is configured** — see below. |
| 8 | emulator version | player 0 sets the reference; others must match or get `ERROR_EMULATOR_MISMATCH` |
| 3 | session key | 24-bit; server assigns on first join, checked on rejoin |
| 1 | player | `0xFF` = new player, else slot to resume |
| 3 | tag | three ASCII bytes, default `PLY` |
| 4 | resume-from-packet | outbound sequence to replay from; today always rejected if > 0 |

The server then queues `SESSION_KEY`, `PLAYERS` (`player << 8 | num_players`), and one `PLAYER_TAG_n` per connected player, and flushes.

**No password is not the hash of the empty password.** `g_fs_emu_netplay_password` is zero-initialised and the SHA-1 is computed only when the `netplay_password` option is set (`netplay.c:71` and `:210`), and `fs_config_get_const_string` treats an empty value as unset (`conf.c:88`) — so a client with no password configured, or an empty one, sends **four zero bytes**, never a digest. `game.py` matched this by accident of structure: `game_password = 0` was the default and only a `--password=` argument replaced it. A Go server that hashes its configured password unconditionally expects `sha1("FSNP")` and rejects every real client with `ERROR_WRONG_PASSWORD`; `fsnp.ExpectedPasswordHash` exists for exactly this reason and returns 0 for an empty password. `sha1("FSNP")` is still reachable and still produced by hashing — an all-non-ASCII password filters down to no bytes on both sides — so the special case is the empty string alone, not "a password that hashes to nothing".

This was found in the field, not by reading: the launcher's Host Game button builds `/hostgame <host>:<port> <players>` with no password (`netplay_panel.py`), so every game hosted that way was rejected with `ERROR_WRONG_PASSWORD` — and because `fs_emu_netplay_on_disconnect` warns and then continues in offline mode (`netplay.c:270`, its own `FIXME`), both emulators ran *separate local games* that looked like netplay with no input ever relayed. Checked against `game.py` side by side afterwards, both started exactly as `Server.start()` does with no `--password` and both clients sending four zero bytes: Python joined both players and relayed both input events, and the Go server now does the same. The offline-mode fallback itself is unchanged pre-existing client behaviour, reachable against either server on any handshake rejection or mid-game disconnect; it only became visible because the server was rejecting everyone.

### Message words

After the handshake, both directions are a stream of 32-bit big-endian words. The top three bits select the kind:

```
bit   31 30 29 28 ........ 24 23 ............................ 0
      ┌──┬──────────────────┬────────────────────────────────┐
ext   │ 1│   command (7)    │           data (24)            │
      └──┴──────────────────┴────────────────────────────────┘
      ┌──┬──┬──────────────────────────────────────────────────┐
frame │ 0│ 1│              frame number (30)                   │
      └──┴──┴──────────────────────────────────────────────────┘
      ┌──┬──┬──┬───────────────┬────────────────────────────────┐
input │ 0│ 0│ 1│    unused     │        input event (24)        │
      └──┴──┴──┴───────────────┴────────────────────────────────┘
```

Server → client frame words are the tick; client → server frame words are acks. `MESSAGE_TEXT` is the only variable-length message: its 24-bit data carries the byte count of a payload that follows immediately.

Extended commands. `game.py` and the played emulator (`v3.1.66`) agree; the fork's **master** diverges from 15 upward:

| Command | `game.py` = `netplay.c` @ `v3.1.66` | `netplay.c` @ master `fd6fa3656` | Client handles it? |
|---------|----:|----:|---|
| `READY` | 0 | 0 | no |
| `MEM_CHECK` | 5 | 5 | sends only |
| `RND_CHECK` | 6 | 6 | sends only |
| `PING` | 7 | 7 | replies with `PING 0` |
| `PLAYERS` | 8 | 8 | yes |
| `PLAYER_TAG_0..5` | 9–14 | 9–14 | yes |
| `PLAYER_TAG_6..8` | — | 15–17 | yes |
| `PLAYER_PING` | 15 | **18** | yes |
| `PLAYER_LAG` | 16 | **19** | yes |
| `SET_PLAYER_TAG` | 17 | **20** | no |
| `PROTOCOL_VERSION` | 18 | **21** | no |
| `EMULATION_VERSION` | 19 | **22** | no |
| `ERROR` | 20 | **23** | warns, disconnects |
| `TEXT` | 21 | **24** | yes |
| `SESSION_KEY` | 22 | **25** | stores it |
| `HALT` | 23 | 26 | no |

Any command the client doesn't handle falls through to "unknown (ext) message" and it **disconnects**. `MAX_PLAYERS` is 6 on `v3.1.66` and 9 on master.

**Confirmed by diff, not inferred: `FS_EMU_NETPLAY_PROTOCOL_VERSION` is `1` on both branches** — the renumbering shipped without touching the version byte the client sends in the handshake (`data[4]`, checked in `game.py` with strict equality). So a server genuinely cannot tell which command table a connecting client expects; the handshake carries no signal for it. The only other version-shaped data on the wire is the 8-byte emulator version (major/minor/revision from `PACKAGE_MAJOR/MINOR/REVISION`), which exists to reject *mismatched* players joining the same game, not to negotiate protocol — using it to guess the command table would mean hardcoding a table of known release numbers into the server, which breaks the moment someone builds from a different point in history.

The Go server should ship speaking the `v3.1.66` column — that's what players run and what `game.py` has always sent. The master renumbering is a real protocol change hiding behind an unchanged version byte; the clean way to adopt it is to bump `FS_EMU_NETPLAY_PROTOCOL_VERSION` to 2 on master (a one-line, one-character change), have the Go server accept both versions in the handshake, and select the command table per connection on that byte. Silently renumbering, as master does now, breaks every existing server with no way for the server to even detect the mismatch — it just watches an unexplained disconnect.

### Behaviour the client can observe

- Server sends a frame word every 20 ms and flushes each client's queue on that tick; other queued words ride along. A queue also auto-flushes at 100 entries.
- Input events are broadcast to **all** players, including the sender. The emulator relies on the echo.
- Ping every 10 frames; `PLAYER_LAG` and `PLAYER_PING` status for every player every 100 frames.
- Mem/rnd checksum words are tagged with the client's most recent frame ack; once every client has passed frame *f*, the values for *f* are compared.
- If any client falls more than 25 frames behind, the server stops advancing until it catches up.

## What the C client actually does

`libfsemu/src/emu/netplay.c` is ~870 lines and, apart from the command renumbering and three extra `PLAYER_TAG` handlers on master, is identical between `v3.1.66` and master. The parts that constrain the server are below; line numbers are from `v3.1.66`.

### Per-frame sequence (`fs_emu_netplay_wait_for_frame`, lines 369–467)

The emulator thread blocks on a condition variable until the receive thread has seen a server frame word ≥ the frame it wants. It then sends, in this order: `RND_CHECK` (24-bit checksum), `MEM_CHECK` (24-bit checksum), then the frame ack `FRAME | frame`. So on the server, checksum words for frame *f* arrive **before** the ack for *f*, while the client's recorded frame is still *f−1*. The Python server tags them with `client.frame` at arrival — i.e. *f−1* — and compares across clients at that index. The Go server must keep that attribution rule exactly, or every game will desync-fail on frame 1.

Input events received from the server are queued with the frame word acting as a sentinel; when the emulator processes frame *f* it drains the queue up to the sentinel for *f*. If the sentinel's frame doesn't match, the client calls `exit(1)`. Frame words therefore must be sent in order, exactly once each, and every input event for a frame must precede that frame's word — which the Python server's "queue then flush on tick" ordering guarantees and the Go writer must too.

### Stalls are tolerated

The condvar wait loops with 100 ms timeouts for as long as it takes, checking only for quit and for the "Abort" button on the pre-frame-1 dialog. A server pause — drift stall today, reconnect grace window later — simply freezes the emulator. No timeout, no error.

### Disconnect is terminal (lines 261–299)

On any socket error, on `MESSAGE_ERROR`, or on an unknown command, the client goes to "offline mode" and never reconnects. `g_fs_emu_netplay_resume_at_packet` is initialised to 0 and never written; `g_fs_emu_netplay_session_key` is stored but never used. **Server-side resume is dead code until the client is changed.**

### Text messages

`TEXT` data is `from_player << 16 | len`, so `len` is 16-bit and the server must not let a payload exceed 65 535 bytes or the length corrupts the sender field. The client only keeps `FSE_MAX_CHAT_STRING_LENGTH` = 128 bytes and drains the rest byte-by-byte. Messages from the sender's own player number are dropped on receipt (already echoed locally), so the server's broadcast-to-all is correct.

### Handshake bytes (lines 726–765)

Confirmed identical to the server's parse: `FSNP`, version, 4 password bytes, 8 emulator-version bytes (`"FSUAE"` + major, minor, revision), 3-byte session key, player byte (`-1` → `0xFF`), 3-byte tag (`UNK` if unset; the launcher sets `netplay_tag`), 4-byte resume-from-packet. The password is the first 4 bytes of the same SHA-1 the server computes, ASCII-only filtering included.

### Client bugs that constrain the server

| | Where | Effect | Fix |
|---|---|---|---|
| **C1** | `receive_thread`, line 645: `if (bytes_read == 4)` should be `if (count == 4)` | A 4-byte word split across two `recv` calls is silently dropped, `count` reaches 4, and the next `recv(…, 0, …)` returns 0 → treated as disconnect. Rare on a LAN, likely on the internet when a flush straddles a segment boundary. | Root cause is a one-word change in the client — not made; out of scope here, this project doesn't touch fs-uae's C source. **Mitigated server-side instead:** `Client.__send_data` in `game.py` now caps every `sendall()` at `MAX_SEND_CHUNK` (1,400 bytes), splitting larger flushes rather than handing the OS one large buffer likely to fragment across a segment boundary. Reduces the chance of triggering C1; doesn't eliminate it — the bug is still live in the client for any large enough send from any server. |
| **C2** | No reconnect path | Any blip ends netplay for that player permanently. | Client work: on error, reconnect with stored session key + player number + last received sequence, then let the server replay. |
| **C3** | `wait_for_frame` before frame 1 shows a dialog with only "Abort" | Fine — but the server should send a `TEXT` or status word when waiting on stragglers so the host knows who hasn't joined. | Optional; server can do this without client changes. |

### Verified against a captured session

A real two-player capture (loopback, two `fs-uae v3.1.66` instances against `game.py`, ~6,168 frames / ~2 minutes) turns several of the claims above from "derived by reading source" into "observed in production traffic":

- **Emulator version in the handshake reads `FSUAE` `03 01 42`** — literally 3.1.66 — independently confirming this session, and the earlier branch inspection, are the same build.
- **Command numbers on the wire are the `v3.1.66`/`game.py` column, not master's.** `SESSION_KEY` arrives as ext command `22`, `PLAYER_PING`/`PLAYER_LAG` as `15`/`16` — exactly as documented, and as expected since nothing on the wire could select otherwise (see [Command numbers don't match the emulator](#the-wire-contract) above).
- **The RND_CHECK → MEM_CHECK → FRAME send order holds for every single one of 6,164 cycles**, no exceptions — confirming the ordering claimed from reading `wait_for_frame` is real, not just what the source implies.
- **Frame-attribution is exactly right.** Tagging each checksum with the *previous* acked frame and comparing across clients at that index produces **zero mismatches across all 6,164 common frames** for this session — the invariant the sync check depends on holds in practice, and this capture is now a ready-made regression fixture for it.
- **A quirk not obvious from source alone: tag-broadcast count depends on join order.** Player 0 (joined first) receives its own `PLAYER_TAG_0` twice (once from `send_player_tags` at its own connect, again from the loop-start broadcast in `__game_loop`) but `PLAYER_TAG_1` only once. Player 1 (joined second) receives *both* tags twice — once from its own connect-time `send_player_tags` (which now sees both clients) and again from loop start. Harmless (the client just overwrites), but a Go rewrite that "simplifies" tag broadcasting into a single clean call per join will silently change this — worth keeping as an explicit test case rather than rediscovering it as a diff against real traffic.
- **Correcting an early misreading on my part:** a narrow first look made `MEM_CHECK` appear to be a suspicious constant. It isn't — both instances report an honestly zero checksum for the first 16 frames (RAM genuinely unwritten during early boot), then diverge into normal-looking varying values that still match exactly between the two clients frame-for-frame.
- **Client bug C1 doesn't reproduce here, as predicted.** Every one of the ~20,000 client→server payloads is exactly 4 bytes (the client never batches sends); every server→client payload is a multiple of 4 bytes even when coalesced up to 28 bytes (7 words) in one segment. No word is ever split across a TCP segment on loopback, so this capture can't exercise C1 — that still needs a real, imperfect network, not a local one.

The application-layer bytes behind these findings are committed at [fsnp-server/internal/fsnp/testdata/](../fsnp-server/internal/fsnp/testdata/) for reuse as golden test data — see [docs/netplay-fixtures/README.md](netplay-fixtures/README.md) for what's in each file and why they live in the Go module rather than here.

## What breaks

These are the concrete problems the rewrite should fix. They're labelled so the proposal can point back at them.

| ID | Problem | Where |
|----|---------|-------|
| **W0** | **Command numbers diverge between the two forks' branches.** `game.py` matches `v3.1.66`, but fs-uae master shifted `PLAYER_PING` and everything after it by +3 behind the same protocol-version byte. Against a master build, `game.py`'s `SESSION_KEY` (22) is read as `EMULATION_VERSION`, unhandled, and the emulator disconnects. Not a live break today; a trap for the next emulator release. | `game.py:97-104` vs master `netplay.c:121-130` |
| **W1** | **One failure ends the game for everyone.** A client thread exception sets `game.stop`. A client that disconnects returns silently from `receive_loop` (the `# FIXME`), stays in `clients[]` with `playing=True`, and the next `sendall` to its dead socket raises inside the game loop — same outcome. | `game.py:280-282`, `game.py:294-296` |
| **W2** | **Reconnect is stubbed.** Session keys are issued and verified, but `resume_from_packet > 0` always returns `ERROR_CANNOT_RESUME` and nothing buffers outbound bytes, so replay is impossible. | `game.py:436-445` |
| **W3** | **The tick is hostage to the GIL.** The loop sleeps to 1 ms before the deadline and then busy-waits, starving the reader threads. Reader threads contend with the tick in turn; that jitter appears directly as the `lag` figure players see. | `game.py:486-498` |
| **W4** | **Byte-at-a-time I/O.** The handshake reads with `recv(1)` per byte; the message loop issues a syscall per 4-byte word. | `game.py:214-220`, `game.py:289-302` |
| **W5** | **Module-global state.** `game`, `num_clients`, `game_password` and `port` are globals; `Game.check_synchronization` uses the global `game` instead of `self`. This is why a process can only ever run one game. | `game.py:56-65`, `game.py:617-656` |
| **W6** | **No clean shutdown.** Non-daemon threads blocked in `recv` keep the process alive after `run_server` returns, so the launcher must `kill()` it. `launch_timeout` counts from the last *connection*, not from start. | `game.py:714-721`, `Server.py:27-31` |
| **W7** | **Lock ordering is by convention.** `game.lock → Client.lock` is nested in `__send_to_clients` and `send_ping`. The reverse nesting doesn't occur today, but nothing checks it. | `game.py:500-509` |
| **W8** | **No readiness signal, no structured logs.** Everything is `print`. The launcher's own comment says it should read stdout instead of `sleep(2.0)`. | `Server.py:22-24` |
| **W9** | **Handshake has no deadline; text length unbounded.** A half-open connection holds a reader thread forever. `MESSAGE_TEXT` accepts up to 16 MB per message. | `game.py:348-359` |
| **W10** | **Deployment mismatch.** The Docker image runs one fixed-size game on 25101, but `/startgame` expects an HTTP `/game/create` lobby API on that port — a service that isn't in this repo. The Dockerfile's `iconv` step writes to stdout and changes nothing. | `netplay.py:473`, `Dockerfile` |

## Proposed Go design

The organising rule: **one goroutine owns each game's state, and everything else talks to it over channels.** No mutex guards game state, so W1, W5 and W7 disappear by construction and `go test -race` keeps them gone.

```mermaid
flowchart LR
    ctx["ctx / signals<br/><small>SIGTERM, stdin EOF</small>"]
    listener["listener<br/><small>Accept(), ctx</small>"]
    reader["reader × conn<br/><small>bufio + io.ReadFull</small>"]
    game["<b>game goroutine</b><br/><small>owns Game — no locks<br/>select { events, tick, ctx }<br/>sync check once per frame</small>"]
    ticker["ticker<br/><small>deadline += 20 ms</small>"]
    writer["writer × conn<br/><small>bufio, flush on tick</small>"]
    ring["resume ring<br/><small>last N seq per player</small>"]
    conn["TCP conn"]

    ctx -- "cancel → Close(), deadlines" --> listener
    ctx --> game
    listener -- go --> reader
    reader == "chan event<br/><small>ack · input · check · pong · text · gone</small>" ==> game
    ticker -- tick --> game
    game == "chan []byte<br/><small>bounded</small>" ==> writer
    writer --> ring --> conn
    conn -- "inbound bytes" --> reader
    writer -. "chan full → mark slow,<br/>drop or pause this player" .-> game

    style game stroke-width:2px
```

State lives in one goroutine; readers and writers are per-connection and disposable. A dead or slow connection surfaces as an event or a full channel, and the game goroutine decides what to do with *that* player. Nothing blocks the tick.

| | Today | Proposed |
|---|---|---|
| Concurrency | Thread per client + game loop + accept + main | Goroutine per connection direction + one game goroutine |
| State | Shared `Game` under two locks | Owned by one goroutine, channels in/out |
| Sending | Inline `sendall()` under the lock | Non-blocking channel write, flushed by writers |
| Failure | Exception anywhere → stop everything | Connection failure is a per-player event |
| Exit | Needs `kill()` | `context` cancel; process exits on its own |

Addresses W1, W3, W4, W5, W6, W7.

## Design details

### Protocol package with golden tests

`internal/fsnp` holds the constants (the `v3.1.66` numbering, `MAX_PLAYERS = 6`; the master table behind a protocol-version switch when that's bumped), `type Message uint32` with `IsExt()`, `Command()`, `Data()`, `IsFrame()`, `IsInput()`, an `encoding/binary.BigEndian` codec, `PasswordHash(string) uint32`, and `ReadHandshake(io.Reader)`. *(W0)*

**Fixtures don't need a captured session to get started — they're generated straight from the existing source.** `create_game_password`, `create_ext_message` and `int_to_bytes` in `game.py` are pure functions; a small script imports `game.py` and runs them over a matrix of inputs (empty/ASCII/non-ASCII passwords, every player/tag/command combination) to produce exact golden vectors — e.g. `create_game_password("secret")` → `bd2ec2ea`, checked directly against a running interpreter, not assumed. The handshake byte layout is likewise fixed-offset construction with no runtime branching (`fs_emu_netplay_connect`, `netplay.c` lines 726–765), so it's transcribed by reading, not captured. This is more thorough than a single pcap for edge cases (wrong password, oversized text, every extended command) a happy-path two-player session would never produce on its own.

A real capture (see [Verified against a captured session](#what-the-c-client-actually-does) above) is complementary, not a substitute. The application-layer bytes from it — both handshakes, both directions of both connections, ~6,164 frames of RND/MEM_CHECK pairs with known-correct cross-client attribution and zero mismatches — are extracted and committed at [fsnp-server/internal/fsnp/testdata/](../fsnp-server/internal/fsnp/testdata/), the only copy (the raw pcap itself isn't committed anywhere; it's 30× larger and mostly TCP/IP framing and unrelated traffic). [docs/netplay-fixtures/](netplay-fixtures/) holds the human-readable manifest, README, and the `extract_fixtures.py` script that regenerates the testdata files from any similarly-captured session — not a second copy of the bytes. The codec is verified against both a hand-built matrix and one real session end to end.

### Writer discipline the client depends on

Because of the sentinel scheme in `wait_for_frame`, the writer for each connection must (a) emit every frame word exactly once and in order, (b) put all input events for frame *f* before frame word *f*, and (c) — until client bug C1 is fixed — never issue a `Write` larger than 1 400 bytes, so a word can't straddle a TCP segment. (a) and (b) fall out of a single game goroutine producing the byte stream; (c) is a check in the writer.

### Deterministic tick

A deadline loop — `next = next.Add(20 * time.Millisecond)`, sleep until `next` — rather than sleep-then-spin. Go's runtime timers are sub-millisecond on Linux and macOS, and Go ≥ 1.16 uses high-resolution timers on Windows. Not `time.Ticker`: it *skips* periods when a wakeup is late, where this loop fires the missed ticks back to back so no frame is lost — the same accumulation `game.py` got from `self.time = target_time`. The first real session (rollout step 6) ran on `time.Ticker` and lost 11 frames in 7.6 minutes that way. When a client is more than `maxDrift` frames behind, the loop keeps ticking but doesn't advance `frame`; pings, text and disconnect events keep flowing during the stall instead of the whole loop sleeping. *(W3)*

### Player loss without collateral damage (phase one)

The client can't reconnect today, so the first thing to get right is what happens to *everyone else* when one player drops. The game goroutine receives a `gone` event, marks the slot, broadcasts a `TEXT` word ("PLY2 disconnected") and `ERROR_GAME_STOPPED` to the remaining players, and shuts that game down cleanly — no traceback, no orphaned process, other games in the same daemon unaffected. *(W1)*

**What players see, observed in the step 9 session.** Two emulators through the lobby, 3,229 frames in sync; quitting P2 logged `player disconnected` → `stopping game reason="player P2 left"` → `game ended` in the same millisecond. P1 then *carried on* — not in netplay, but in the client's offline fallback (`netplay.c:270`): on `ERROR_GAME_STOPPED` it warns and keeps emulating locally. Relaunching P2 nine seconds later got `no game for password` from the lobby, since the game was gone, and P2 fell back to offline mode too, booting from frame 0. On screen that reads as "P2 rejoined and the two games are out of sync"; in fact neither emulator was in netplay any more. `game.py` produced the same outcome — its process exited when a player left, so a relaunched player got "connection refused" and went offline the same way.

### Rejoin (phase four)

> **Revised after the step 9 session, and sequenced last: a nice-to-have.** Config in the session (phase three) comes first — config sync over IRC is the bigger day-to-day pain, and a dropped player can start a fresh game today. The original plan below needs a client change; the replay plan after it may not.

**Original plan — resume, needs client work (C2).** Each writer keeps a ring of the last *N* outbound bytes indexed by sequence number (the sequence the client reports as `resume-from-packet`). A handshake with a valid session key for an occupied slot replays from that offset and swaps the connection in. On disconnect the game pauses for a grace window (30 s to start), broadcasts a `TEXT` word so the other players see "PLY2 reconnecting", then gives up with `ERROR_GAME_STOPPED`. The client half is the real work: on socket error, reconnect instead of going offline, sending the stored session key, player number and the count of words received so far. This project doesn't change fs-uae's C source, so this route is blocked; the session-key machinery stays issued, verified and unused. *(W2)*

**Replay plan — rejoin by relaunching, no client change.** The step 9 session showed what a dropped player actually does: relaunch the emulator, which boots from frame 0 and connects as a new player. Frame 0 is where every netplay game starts, and the server has seen every word it sent to that slot since then. So:

1. **On a drop after start, pause instead of stopping.** Don't send `ERROR_GAME_STOPPED`; stop advancing `frame` (the drift-stall machinery already does this), hold the slot for a grace window, and `TEXT` the others "P2 dropped — waiting for them to rejoin". The survivors freeze, which the client tolerates indefinitely ([Stalls are tolerated](#stalls-are-tolerated)), so they never fall back to offline mode. If the window expires, stop with `ERROR_GAME_STOPPED` as today.
2. **A new-player handshake for a started game with a vacant slot is a rejoin.** Same password (so, in the lobby, the same game), same emulator version, `0xFF` player byte — give it the vacant slot rather than `ERROR_GAME_FULL`/`ERROR_GAME_STARTED`.
3. **Replay that slot's whole outbound stream from frame 0** — tags, frame words, every relayed input — then resume everyone. The emulator re-derives identical state from identical inputs, which is the assumption all of netplay already rests on.

What it needs from the server: the full per-slot outbound history rather than a ring (frame words are 4 bytes × 50/s, plus inputs — roughly 1 MB per player per hour, cheap), and a rule for the sync check during catch-up (keep every frame's checksums and verify the replay, or skip frames below the pause point).

**The unknown that decides it: how fast the client consumes a backlog.** If `fs-uae` runs faster than real time when frame words are already queued, catch-up takes seconds. If it paces itself at 50 Hz regardless, rejoining takes as long as the game has run so far — a minute for the step 9 session, half an hour for a long match — which is no better than starting over. Answer this first, by reading the client's frame pacing or by a spike that replays a captured stream into a fresh emulator, before building anything else here.

### Many games per process, and the missing lobby

With `Game` a value rather than a global, a single daemon hosts many games. Phase two adds the small HTTP endpoint the `/startgame` path has been calling all along:

```
GET /game/create?players=2&password=secret
→ id=…&password=secret&port=25101&addresses=203.0.113.4
```

with `launch-timeout` reaping games nobody joins. The Docker image becomes a real netplay host rather than one fixed game. *(W5, W10)*

**Decided: one port for everything.** The lobby's HTTP API and every game it hosts share **25101**, so a host behind a home router or in Docker forwards exactly one port — no range, no per-port Docker proxy, no pool to size. The earlier draft of this section gave each game its own listener from a pool (25102–25500); that was the obvious shape, not a necessary one.

The FSNP handshake carries no game id — a new player sends session key 0 and player `0xFF`, and the tag and emulator version aren't unique — so a shared port needs something else to route on. Two things make it work without touching the client:

- **Sniff the first four bytes.** `GET ` (or any other HTTP method) goes to the lobby's `http.Server` through a one-connection listener that replays the bytes already read; `PING` gets `PONG` and a close, so `ConnectionTester` works unchanged; `FSNP` goes to the game router. Anything else is closed. The sniff runs under the same 5 s handshake deadline as the FSNP handshake itself.
- **Route `FSNP` on the password hash.** The router reads the rest of the handshake, looks the 4-byte hash up in a `map[uint32]*Game` of live games, and hands the connection — handshake already parsed — to that game. No match is `ERROR_WRONG_PASSWORD`, the same code a wrong password gets from a single game. This needs one small export in `internal/game`: a `HandleConn` variant that accepts a parsed handshake rather than reading it again.

That makes the password the game's address, so the lobby must keep hashes unique across live games:

- **No password given → the lobby generates one** (short, random, ASCII so the filtering in `PasswordHash` is a no-op). It reaches every player for free: `__netplay_password` is a `sync` key, and `/startgame` already stores the returned password rather than the one it sent.
- **A user-chosen password whose hash matches a live game's → `409`.** At a handful of live games a 32-bit collision is vanishingly rare; the check makes uniqueness a guarantee rather than a probability. Hash 0 (an empty password) is never accepted for a lobby game, since that would be every passwordless client.

What that costs: a lobby game can't be passwordless, and a rejected handshake can't say which game the player meant. Neither changes the threat model — the hash was always the only thing keeping strangers out of a game, now it also picks the game.

`/game/create` returns `port=25101` for every game; the launcher already uses whatever port it's handed. Other choices for the first cut:

| | |
|---|---|
| `id` | 128-bit `crypto/rand`, formatted as a UUIDv4 — the same shape `/hostgame` already puts in `__netplay_game` |
| `addresses` | `--public-addresses` / `PUBLIC_ADDRESSES` (comma-separated) if set; otherwise the request's `Host` header minus the port — the op reached the lobby by that name, so players usually can too |
| Body | `url.Values.Encode()`, `text/plain`. Key order is irrelevant to `parse_qs` |
| Errors | `400` for `players` outside 1..6 or an over-long password, `409` for a hash collision, `503` past `--max-games` |
| Reaping | per-game launch timeout, default 15 min — long enough to sync a config over IRC. A game that ends for any reason leaves the router map and the registry |
| Shutdown | SIGTERM cancels the root context: every game sends `ERROR_GAME_STOPPED`, then `http.Server.Shutdown` |
| Also | `GET /healthz`. `POST /game`, `hostToken` and `GET /game/{id}` came in phase three (step 10); `/metrics` isn't built |

**`/hostgame` moves to 25101 too**, without the router: it still spawns one single-game `fsnp-server` per hosted game, which needs no routing and so keeps allowing passwordless games. The random 25102–25500 port existed because the Python server didn't exit reliably and a stale process could hold its port; the Go server exits on its own, so that reason is gone (and `new_host_port`, which reshuffled on every call because its guard was inverted, goes with it). If 25101 is busy, `/hostgame` fails at once and says so — the 5× backoff retry only ever helped a server that was slowly dying, and against a long-running lobby on the same machine it's a minute of waiting for nothing. `/hostgame host:port` still picks a port explicitly. The one case this doesn't cover — a Docker lobby *and* `/hostgame` on the same machine — could later be solved by `/hostgame` creating its game in the local lobby when `/healthz` answers, which is also what phase four needs; not in this step.

**Client-side bugs in `/startgame` fixed in the same step**, because each breaks the lobby however correct the server is: `parse_qs` drops blank values by default, so a `password=` response raises `KeyError` (now `keep_blank_values=True`, though the lobby no longer returns one); the password was interpolated into the URL unescaped (now `params=`); and `requests.get` had no timeout on the UI thread (now 10 s).

One shape decision to make here rather than later: a `Game` should be constructable *before* its FSNP listener opens, and hold more than FSNP state — see [Future: the session owns the config](#future-the-session-owns-the-config). It costs nothing in phase two and avoids a retrofit in phase three. *(Already true: `game.New` takes no listener, and `Serve` is separate. The lobby side isn't yet: `Lobby.Create` routes the hash and starts `Game.Run` at once, which phase three splits — see the proposal.)*

### Hardening

- `SetReadDeadline` of ~5 s on the handshake; a half-open socket can't hold a slot.
- Cap inbound `MESSAGE_TEXT` at 1 KB (the client only displays 128 bytes anyway); close the connection on overflow. Outbound length is 16-bit by protocol, so the cap also protects the `from_player` field.
- `crypto/subtle.ConstantTimeCompare` for the password — it's still a 32-bit clear-text hash fixed by v1, so document that rather than pretend otherwise. TLS or a real key exchange is a v2 protocol change and needs the C client.

*(W9)*

### Sync checking

Same semantics as today — checks tagged with the client's last-acked frame (they arrive *before* the ack, see the per-frame sequence above), verified once every client has passed it — but run on the game goroutine, so "once per frame, not once per client" (the existing FIXME) holds by construction. On mismatch, log every player's value for the offending frame, broadcast the desync error, and shut that game down cleanly without touching others.

One thing found while building it: `game.py` doesn't actually do what the paragraph above says. `__check_game` loops `while oldest_frame > verified_frame`, calls `check_synchronization(verified_frame + 1)`, and increments `verified_frame` regardless — but `check_synchronization` returns early, without comparing anything, if any client's frame is `<= check_frame`, which is always the case for the slowest client when `check_frame == oldest_frame`. In steady state (every client acks each frame within the tick) that's every frame: the Python server verifies frame 0 and then skips essentially all others, only ever comparing when a client acks two or more frames between ticks. The Go `checkGame` verifies tag *k* only once `k < oldestFrame()` and never advances past a frame it hasn't compared. `TestReplayCapturedSession` confirms the captured session passes every frame under the stricter rule, so this is a fix, not a behaviour change players could notice — but it does mean the Go server can report a desync the Python one would have let through.

### Observability

`log/slog` with `game`, `player` and `frame` fields on every line; a one-line JSON readiness event on stdout (below); an optional `/metrics` exposing frame, per-player lag, ping average and stall count — the same numbers `__print_status` dumps every 200 frames today. *(W8)*

**`--log-file` is not optional in practice.** Logs go to stderr, which the launcher inherits — but `fsbc/logging.py` replaces `sys.stdout`/`sys.stderr` with `NullOutput` in frozen builds, and a packaged launcher started without a console has no usable stderr for the child to inherit at the OS level either. So `Server.start()` always passes `--log-file=<logs_dir>/fsnp-server.log.txt` (appended, next to the launcher's own logs); without it, server output in a packaged build is simply gone. `LOG_FILE` works as an env var too, for the Docker image.

**Password diagnostics.** A rejected handshake logs both the expected and received hash plus `server_password_set`/`client_sent_password`, because the two failure directions have opposite causes: a client sending 0 against a server expecting a hash means the game has a password that player doesn't, and the reverse means the server was started without the password the players are using. The hashes are 32-bit truncations already sent in the clear on the wire ([Hardening](#hardening)), so logging them discloses nothing new.

**Input-event logging.** `--log-input` (on by default) logs every relayed input event: sender slot and tag, server frame, the raw 24-bit event, and the `action`/`state` it decodes to — an input event is `state << 16 | action` (`fs_emu_queue_input_event`, `libfsemu/src/emu/input.c`), where `action` identifies which Amiga port the input targets and comes from each emulator's *own* input configuration. Two players pressing "the same" button therefore send *different* actions when mapped to different ports, and the *same* action when both are mapped to one — which is the thing to check first when input appears not to reach the other player. The periodic status line also carries `inputs_in`/`inputs_out` per player, so a player who is sending nothing at all (client-side problem) is distinguishable at a glance from one whose events are relayed but ignored.

## Launcher integration

The Python side changes in one place: `launcher/server/Server.py`. It stops re-executing the launcher and instead runs a bundled binary with the same flag names, so `netplay.py` and `ServerWindow.py` are untouched.

| Concern | Today | Proposed |
|---------|-------|----------|
| Spawn | `sys.executable + sys.argv + --server` (whole launcher, all imports) | ✓ `fsnp-server --port= --players= --password= --exit-on-stdin-close`, static binary, `CGO_ENABLED=0`, cross-compiled per platform |
| Readiness | `time.sleep(2.0)` | ✓ Read stdout until `{"event":"listening","port":25102}` — 0.38 s measured, and a failure to come up is now an error instead of a 2 s wait followed by a broken game |
| Shutdown | `process.kill()` from the window's close handler | ✓ `Server.stop()` closes stdin; the server cancels its context, sends `ERROR_GAME_STOPPED`, exits (1 ms measured, both players notified). `kill()` after `STOP_TIMEOUT` is the fallback; the old `Server.kill()` alias for `stop()` has been removed |
| Docker | `python:3.13-alpine`, single game on 25101 | ✓ `FROM scratch`, a lobby on 25101 since step 9 (`LOBBY=false` for one fixed game), all settings by env, built for `linux/amd64`, `linux/arm64` and `linux/arm/v7`. **6.9 MB** on disk, 2.9 MB compressed — up from 3.7 MB before the lobby, almost all of it `net/http`. `compose.yaml` adds an IRC server |
| Packaging | Nothing extra — it's Python | ✓ `fsbuild/build.sh` compiles the binary into `$BINDIR` — the PyInstaller output directory — right after the Qt trimming, and `bundle.sh` carries it into the plugin unchanged |

### Locating the binary

Not hardcoded, not `$PATH`, not a user-facing settings field — the launcher already solves "find an external executable" for every emulator it runs, and the Go server should use the same mechanism rather than inventing a fourth option.

`fsgs/plugins/pluginexecutablefinder.py::PluginExecutableFinder().find_executable(name)` is what `FSUAE.start_with_args` calls to find `fs-uae` itself ([fsgs/amiga/fsuae.py:29](../fsgs/amiga/fsuae.py#L29)), and what every emulator driver calls for its own binary ([fsgs/drivers/gamedriver.py:85](../fsgs/drivers/gamedriver.py#L85)). It tries, in order: a sibling dev-project directory, `<base_dir>/System/<PluginName>/<OS>/<Arch>/` (then legacy `Plugins/` and `Data/Plugins/`), a side-by-side `.app` bundle on macOS, side-by-side the launcher's own executable, and a side-by-side plugin directory. Adding `fsnp-server` as a `known_executables` entry (e.g. `"fsnp-server": "FS-UAE-Netplay-Server"`) gets `Server.py` the packaged-build lookup, the per-OS/per-arch directory layout, and the `.exe` suffix on Windows for free — the same code path, same conventions, same failure mode (`None` → a clear "could not find executable" error) as `fs-uae` itself.

**The dev-mode mismatch, resolved.** The finder's dev-mode branch (`find_executable_in_development_project_dir`) assumes the plugin is a *sibling checkout* next to `fs-uae-launcher` — exactly how `fs-uae` sits next to this repo on disk — not a directory nested inside it. The options were to move `fsnp-server` to its own sibling repo for perfect consistency with every other plugin, or keep it nested and add a dev-mode check. **Decision: keep it nested.** The protocol table is specified in this repo's doc and both sides have to change together, so a second repo would add release coordination for consistency nothing else needs; a sibling repo is the better call only if `fsnp-server` is ever shipped to people who don't have the launcher. `find_server_executable()` in `Server.py` therefore checks `<repo>/fsnp-server/fsnp-server` (where `go build -o fsnp-server ./cmd/fsnp-server` puts it, and gitignored there) when `fsboot.development()` is set, before falling through to `PluginExecutableFinder` — which stays generic, knowing only the sibling-checkout convention that every other plugin follows. A developer who hasn't built the binary gets the expected path printed and a `ServerError` naming it.

## Future: the session owns the config

> **Status: done, phase three** (step 10 in [Rollout](#rollout)): the lobby session API, the Python client, applying the document and `NetplaySession` all landed and were verified in real sessions. This section still describes IRC as the place players chat and find games; IRC has since gone, replaced by the lobby browser in [netplay-rooms-design.md](netplay-rooms-design.md). Nothing in phases one and two depended on it. It was written down early because it changes what a game *is* in the Go server, which was cheap to get right in phase two and expensive to retrofit — and phase two kept that door open: `game.New` takes no listener. `netplay.c` is untouched by everything in this section — this is a launcher↔server contract only.
>
> **Revised after checking it against the code.** The first draft assumed a fixed checksum key order (it depends on each user's Sync Config), had no way for a player to claim a slot, and had the FSNP listener opening at start (under the single-port lobby there is no per-game listener). The proposal below is the corrected one.

### The problem it solves

Today a netplay "game" is two unrelated things glued together by the op's launcher: an **IRC channel**, where players agree on the config, and an **FSNP session**, where the emulators sync frames. The FSNP server knows nothing about the config; the config lives in the op's `LauncherConfig` and is pushed to everyone else as a stream of IRC privmsgs. From `launcher/netplay/netplay.py`:

| Step | Mechanism | Where |
|---|---|---|
| Op picks a server | `/hostgame` or `/startgame` → `__netplay_*` keys set locally | `command_hostgame`, `command_startgame` |
| Op sends config | One `__config key value` privmsg per key in `sync_keys_list`, then `__endconfig` | `send_config` (also fired on every `join`) |
| Clients apply it | `set_config` — allowlist check against `sync_keys_set`, kickstart/disk keys resolved by SHA-1 in the local file database | `set_config`, `set_kickstart_config`, `set_file_config` |
| Agreement is checked | `__check key value` / `__verify` round-trips, read back by eye in the channel | `command_check`, `command_verify` |
| Start | `__prestart seq hash` → each client compares `LauncherConfig.checksum()` and replies `__ackstart` → op counts acks → `__start` | `initiate_start_sequence`, `on_ackstart`, `handle_game_instruction` |

The keys and the hash are already well defined: `build_cfg()` in `launcher/launcher_config.py` tags each key `sync` and/or `checksum` (every `checksum` key is also `sync`), and `checksum_config()` is a SHA-1 over the checksum keys' values in list order. That list is *not* fixed today, though: it depends on each user's Sync Config limits, which phase three removes — see [The Sync Config limits go](#the-sync-config-limits-go). **The data model is done; the problem is where it lives.**

What that placement costs, all of which the UX patches so far have been working around:

- **Mismatch is discovered at `__prestart`**, as a bare "not the same config hash" — the op has to `/check` keys one at a time to find which one. The server could know *why* a player isn't ready.
- **There is one copy of the truth and it's the op's launcher.** Op disconnects: game gone. Player joins late: hope the op's `send_config` on `join` reaches them. Player rejoins: same. Rejoin (phase four) would make this sharper — the *emulator* could rejoin, but the launcher's notion of the game couldn't.
- **Every feedback message is hand-rolled** — a `privmsg`, a `channel.info`, or `LauncherConfig.set("__netplay_host_last_error", …)` picked up by `on_config`. There's no state a UI can render; only a log it can append to.
- **The `__` command parser is the least robust code in the path.** `__prestart`/`__start`/`__ackstart` do `a, b = arg.split(" ")` with no validation, `__ackstart` isn't op-gated, and `__check` echoes `LauncherConfig.get(key)` for any key an op names, including local paths.
- **It's plaintext IRC** on port 6667 — config, hashes and the game password included. Not fixable without a TLS-capable IRC client.

### The proposal

The lobby from phase two already creates the game; make it own the game's whole lifecycle, with the config as a document on it and FSNP as the last phase rather than the whole thing.

```mermaid
stateDiagram-v2
    [*] --> created: POST /game (password hash reserved, not routed)
    created --> configuring: host PUTs config
    configuring --> configuring: config changed → all ready flags cleared
    configuring --> ready: every slot claimed and ready, hashes match
    ready --> configuring: config changed / player leaves
    ready --> running: host POSTs start → hash routed, Game.Run starts
    running --> ended: last player gone / desync / host stop
    created --> ended: idle timeout
    configuring --> ended: idle timeout
    running --> ended: launch-timeout (no FSNP joins)
    ended --> [*]
```

**What changes in the Go server: when a game becomes an FSNP session, not what a `Game` is.** Today `Lobby.Create` registers the password hash in the router and starts `Game.Run` straight away, so a lobby game accepts FSNP connections from the moment it's created. Phase three separates the two:

- `POST /game` **reserves** the hash. Uniqueness is still checked at create, so a clashing user-chosen password still gets its `409` then rather than at start, but the router doesn't route on a reserved hash.
- `POST /game/{id}/start` **routes** it and starts `Game.Run`. Before start, a handshake with that password finds no game and gets `ERROR_WRONG_PASSWORD` — harmless, because no launcher starts `fs-uae` before the state is `running`.

The config document, its version, the key lists, the slots and the tokens are lobby state, held on the lobby's `entry`. None of it is FSNP state, so `Game` needn't grow fields for it; `game.New` taking no listener is what keeps this cheap. The lobby-side split of reserve from route is new work.

**Timeouts.** Phase two's per-game launch timeout (default 15 min, "long enough to sync a config over IRC") counts from create. With a configuring state that's the wrong clock: a group can legitimately spend longer than that finding a disk. Pre-start games are reaped by an **idle timeout** instead — no `PUT`, `ready`, join or poll for 10 minutes by default (`--idle-timeout`) — and the FSNP launch timeout counts from `start`, when it's measuring what it was meant to: emulators failing to connect.

**Launcher↔server API.** JSON over the lobby's HTTP port; `GET /game/create` stays as it is for the IRC path: its game runs at once and has no session, and the session calls refuse it. Host-only and player calls carry their token as `Authorization: Bearer <token>`; errors are `{"error": "…"}` with `400` invalid, `403` wrong token, `404` no such game or slot, `409` wrong state for the call. Field names are snake_case, for the Python side. Config values are always JSON strings — `checksum_config` hashes `str(value)` and `game.ConfigHash` takes strings, so the launcher stringifies before sending and the server rejects anything else.

| Call | Who | Does |
|---|---|---|
| `POST /game {players, password, tag, keys:{sync:[…], checksum:[…]}}` | host | Creates the game in `created` and reserves the password hash. `keys` is the host's sync key set and its ordered checksum key list, duplicates kept (see [below](#key-lists-travel-with-the-document)). The host takes slot 0. Returns `201` with `id`, `password` (generated if none was given), `players`, `port`, `addresses`, a `host_token` for the host-only calls, `slot` (0) and slot 0's `player_token`. Every `checksum` key must be a `sync` key |
| `POST /game/{id}/players {tag}` | each other player | Claims the lowest free slot; returns `slot` and a `player_token` that authorises that slot's calls. `409` when every slot is taken. Without this, "every slot ready" has nothing to count and anyone with the id could mark any slot ready |
| `DELETE /game/{id}/players/{n}` | that slot's player, or the host | Frees the slot (leaving, or the host kicking); state drops back to `configuring` |
| `GET /game/{id}` | anyone with the id | `state`, `revision`, `config_version`, `config`, both key lists, the server's `hash`, and per slot: `status` (`empty`/`waiting`/`ready`/`missing`/`mismatch`), `tag`, and the reported `hash` and `missing`. `revision` counts every visible change — joins, leaves, readies, config, state — and `config_version` only the document's, so a join doesn't invalidate anyone's `ready`. Long-poll on `?since=<revision>`: answers when the revision passes it, or after 25 s unchanged. A game that ends while being polled answers `ended`; asked for afterwards, `404` |
| `PUT /game/{id}/config` | host | Whole document. A key outside the sync set from create is a `400`. The server writes the [server-owned keys](#server-owned-keys) itself and refuses host values for them, computes the hash with `game.ConfigHash` over the checksum list from create, bumps the version, clears every `ready` |
| `POST /game/{id}/players/{n}/ready {config_version, hash, missing:{key: sha1}}` | that slot's player | "I applied version *v*, got hash *h*, and couldn't find these files." `missing` is what `config_apply.apply_config` already returns: the SHA-1 key (which names the slot, e.g. `x_floppy_drive_1_sha1`) mapped to the SHA-1 it was sent. A stale `config_version` is a `409` — the player applied a document that has since changed. A mismatched hash or a non-empty `missing` is a not-ready *with a reason* |
| `POST /game/{id}/start` | host | Refused unless the state is `ready`; otherwise routes the password hash, starts `Game.Run` and flips every subscriber's `GET` to `running` — that's the signal to launch `fs-uae` |
| `DELETE /game/{id}` | host | Ends it |

A missing file is also a hash mismatch: `resolve_config` clears a slot it can't fill, so that player's hash differs too. The panel should show *missing* rather than *mismatch* whenever `missing` is non-empty — it's the cause, and the one the player can act on.

#### The Sync Config limits go

> **Done** — see Rollout step 10.

**Design goal: netplay settings don't change how a game loads or launches.** Phase three removes the Sync Config dialog and its limits, and restores the fixed `Amiga.MAX_*` hardware maximums (4 floppy drives, 20 floppy images, 4 CD-ROM drives, 20 CD-ROM images, 4 hard drives) everywhere.

The limits — Default (the `Amiga.MAX_*` values), Fast (4 floppy drives, 4 floppy images, no CD-ROM or hard drives) or Custom (0–20 each), set per user in `launcher/sync_settings.py` — were added in #23 to shorten the IRC sync, which sends one message per key. Once the config is one `PUT` to the lobby there's nothing left for them to speed up. They also reach well beyond netplay: #23 replaced `Amiga.MAX_*` with `sync_settings.MAX_*` in the code that loads, prepares and launches *every* game, so a netplay setting decides how many media slots a single-player game gets:

| Where | What the limit controls |
|---|---|
| `fsgs/amiga/launchhandler.py` | which floppies and CD-ROMs are prepared at launch — with Fast's CD-ROM limit of 0 the CD-ROM loops don't run at all |
| `fsgs/amiga/configwriter.py` | the drive count written to fs-uae — Custom allows more than the hardware's 4 |
| `fsgs/amiga/valueconfigloader.py` | which media paths are shortened against the floppy and CD-ROM directories when a game loads (`contract_paths`) — images past the limit still load, with their full paths |
| `fsgs/amiga/amigacontext.py`, `launcher/ui/MediaListGroup.py` | how many images the media list holds |
| `launcher/launcher_config.py` | which keys exist at all (`build_cfg`, `refresh_keys`, the reset values) |

Those effects follow from reading the loops; none has been reproduced in a session yet. Either way the fix is the same: delete `sync_settings.py`, `SyncConfigDialog` and `LauncherConfig.refresh_keys()`, and put `Amiga.MAX_*` back at every call site above.

**Why it lands with phase three, not before.** While config still goes over IRC, the full key set is the slow sync again on any IRC server not configured like `fsnp-server/irc/netplay.conf` (see the flood-limit entry in [Risks](#risks)). Removing the limits and taking config off IRC are one change.

#### Key lists travel with the document

Today the checksum key list isn't fixed: `build_cfg` appends the floppy, CD-ROM and hard-drive keys up to the per-user limits above. So:

- **Two launchers with different limits hash different lists** and can never agree, however identical their configs.
- **`resolve_config` drops keys outside the *local* sync set**, so a host with more floppy slots than a player loses disks on the player's side with nobody told.

Removing the limits fixes both for launchers of the same version. The host's lists are part of the game anyway: sent at `POST /game`, returned by `GET /game/{id}`, and used by every player both to bound what it applies (`resolve_config`'s `sync_keys` argument, which already takes the set as a parameter) and to hash (`checksum_config` over the document's checksum list — exactly what `test_checksum_golden.py` already does when it patches `checksum_keys`). That's a safeguard rather than a fix now, and it costs a few hundred bytes per game:

- **The server needs them regardless**, to validate keys and compute the hash without growing an Amiga vocabulary — it treats both lists as opaque strings.
- **Launchers of different versions** can still disagree whenever `build_cfg` changes; hashing against the document's lists means they agree on the hash when they agree on the config.

**The document's lists say what the host sent, not what a player accepts.** The server checks a `PUT` only against the lists the host gave it at create, so those lists are host input like the values. Each player applies a key only when it is in the document's sync list *and* this launcher would take it over the network: in its own `build_cfg` sync set, or a media SHA-1 key, matched by name so that a host's extra media slots still resolve. Anything else — a key a newer launcher added, or a local-only key such as a raw `hard_drive_0` path — is left as it is locally. If it is a checksum key, the player's hash then differs, so the slot shows a mismatch and the game can't start on a config one launcher can't honour.

#### Server-owned keys

`__netplay_game`, `__netplay_password`, `__netplay_players` and `__netplay_addresses` are checksum keys, and `__netplay_port` is a sync key, but each is a fact about the game the server already holds. The server writes them into the document on every `PUT` and rejects a host-supplied value for any of them, so a host can't produce a document that disagrees with the game it describes — and the only way to change one is to change the game. `__netplay_state_dir_name` stays host-owned.

#### Slots aren't FSNP player numbers

A lobby slot is a launcher-side identity: who has joined, and who is ready. FSNP assigns its player numbers first-come at the handshake, and the handshake carries nothing that could tie a connection back to a lobby slot — a new player sends session key 0 and player `0xFF` (see [Many games per process](#many-games-per-process-and-the-missing-lobby)). Making the two match would need a client change, so the panel must not present the lobby slot as the in-game player number. Open question, to settle before the panel is built: whether anything a player sees in-game follows the FSNP number (join order) rather than the config, in which case the panel should say so.

**What the Python side becomes.** `handle_game_instruction` and the whole `__` command set are deleted. In their place: a small HTTP client plus one thread that long-polls `GET /game/{id}` and raises a `Signal` per change, which the panel renders as *state* — a player list with ready/missing-file/hash-mismatch per row, and a start button that's enabled exactly when the server would accept `start`. The apply step survives: `set_config`, `set_kickstart_config` and `set_file_config` have already been folded into `launcher/netplay/config_apply.py`, whose `apply_config` takes a document and returns the `missing` map — the genuinely useful part of the current code, and the body of the `ready` call. What it still needs is to take the document's sync set rather than reading `LauncherConfig.sync_keys_set`.

**What IRC is still for.** Chat, and finding each other. **Decided: one announce line.** When an op creates a game, their launcher posts `__session <host>:<port> <game-id>` in the game channel, and again whenever someone joins it; every other launcher in the channel joins that game on the lobby when the line comes from an op, and fetches the config from there. That is the only protocol traffic left on IRC — one line instead of one per sync key — and it carries no config, hash or password itself. That cuts the traffic, not the exposure: `GET /game/{id}` needs no token, and its snapshot carries the whole document, `__netplay_password` included, so anyone who reads the line can fetch the password or join a free slot. The password keeps out people who don't see the channel, as it always has; it was never a secret from the channel. `/joingame <host>:<port> <game-id>` does the same by hand, for an announcement that was missed.

**Decided: `/customgame` goes.** It pointed players at a single-game `fsnp-server` with no lobby, which has nowhere to hold a config; without the IRC sync there is nothing left for it to do. `/hostgame` (a local lobby) and `/startgame` (a remote one) cover hosting, and the image's single-game mode stays for use outside the launcher.

### Trade-offs

- **This is a rewrite of `netplay.py`'s command layer, not a patch** — the less fun half of the work. It was held back until the lobby existed and had run real sessions for that reason; it now comes before rejoin. The Go side is small; the value is in deleting Python.
- **The lobby port must be reachable**, which it already must be for `/startgame` (W10) — and since phase two it's the same port as the games, 25101. Games hosted from the launcher (`/hostgame`) would need the local `fsnp-server` to run in lobby mode too — `--lobby`, same port. **That changes `/hostgame`'s behaviour:** today it spawns a single-game server with whatever password it's given, empty included, and a lobby game can't be passwordless. An empty `/hostgame` password would get a generated one instead, which reaches every player through the document as it does for `/startgame` — but it's a visible change and needs saying in the command's help.
- **`hostToken` is the only auth and it's clear text over HTTP.** That's the same threat model as the v1 FSNP password (a 32-bit hash in the clear, [Hardening](#hardening)) — no worse than today, not better. TLS on the lobby is straightforward in Go and doesn't involve the C client, so unlike FSNP it *could* be fixed here; not in scope for the first cut.
- **The document's key set is defined in Python** (`build_cfg`'s `sync` and `checksum` tags). The server treats both lists as opaque strings handed to it at `POST /game`, so `launcher_config.py` stays the single source and the Go side doesn't grow an Amiga-config vocabulary. The cost is that a buggy or hostile host can send any key list it likes; the server's checks are only "keys are in the list" and "the hash is over the list", which is all the start gate needs.

## Repository layout

The Go server gets its own top-level directory, sibling to `launcher/`, `fsgs/`, `fsbc/`, not nested under `launcher/server/`. This repo already treats a different toolchain as a separate top-level tree — `debian/`, `pyinstaller/`, `arcade/` all sit next to the Python package tree rather than inside it — and a Go module is the same kind of thing: its own `go.mod`, its own dependency graph, no reason for `go build ./...` to know the rest of the repo exists. `launcher/server/` keeps its narrower job — the Python-side glue that spawns and supervises the binary — and shrinks once `game.py` is deleted.

```
fsnp-server/                  new top-level dir, its own Go module
  go.mod
  go.sum
  cmd/fsnp-server/main.go
  internal/fsnp/              protocol codec + golden tests
  internal/game/              game goroutine, conn.go
  internal/lobby/             ✓ phase two
  Makefile                    local builds, with or without a Go install
  Dockerfile                  ✓ replaced launcher/server/Dockerfile
  compose.yaml                ✓ the lobby, for a netplay host
  .dockerignore
  README.md
```

There is no `entrypoint.sh`: the old image needed one to invoke `python -u game.py` with the env vars interpolated, but `cmd/fsnp-server` reads `PORT`/`PLAYERS`/`PASSWORD`/`LOG_FILE` itself, so the binary is the entrypoint. `go.sum` does not exist either — the module has no dependencies outside the standard library.

What moves and what changes outside `fsnp-server/`:

| File | Change |
|------|--------|
| `launcher/server/Server.py` | ✓ done — spawns the compiled binary instead of re-exec'ing Python; locates it via the existing `PluginExecutableFinder` (see below) |
| `launcher/server/game.py`, `launcher/server/entrypoint.sh`, `launcher/server/Dockerfile` | ✓ done — deleted in step 8, along with `launcher/apps/fs_uae_netplay_server.py` and the `--server` entry point. `launcher/server/` now holds only `Server.py` and `ServerWindow.py`, the Python-side glue |
| `.github/workflows/container.yml` | ✓ done — `file:`/`context:` now `fsnp-server/Dockerfile` / `fsnp-server`, and the QEMU step is gone (see step 8) |
| `.github/workflows/ci.yml`, `.github/workflows/netplay-server.yml` | ✓ done — a reusable `Netplay Server` workflow runs `make -C fsnp-server check` (gofmt, vet, `-race` tests) then `make -C fsnp-server build`, called from `ci.yml` as `check-netplay-server` |
| `.github/workflows/release.yml`, `macos.yml`, `linux.yml` | ✓ no change needed — `release.yml` delegates to the other two, and both already run `fsbuild/build`. The Go build went into `fsbuild/build.sh` instead, which is the one place that knows each platform's `$BINDIR`. No `GOOS`/`GOARCH` matrix either: every runner builds natively for itself |

## Go package layout

```
cmd/fsnp-server/main.go             flags, env, signal handling, readiness line, --lobby ✓ built, 6 tests
internal/fsnp/message.go            Message codec, constants, error codes            ✓ built
internal/fsnp/password.go           PasswordHash                                     ✓ built
internal/fsnp/handshake.go          Handshake struct, parse/encode, PING probe       ✓ built
internal/fsnp/*_test.go             golden tests against internal/fsnp/testdata/      ✓ built, 8 tests, 92.2% coverage
internal/fsnp/testdata/             canonical fixture bytes (see docs/netplay-fixtures/) ✓ built
internal/game/game.go               Game state machine (lifecycle from created, not from first conn), tick loop, drift stall, sync check ✓ built
internal/game/conn.go               handshake, reader/writer goroutines              ✓ built (rejoin history is phase four)
internal/game/clock.go              Clock interface; RealClock's catch-up ticker     ✓ built
internal/game/*_test.go             net.Pipe() clients, fake clock, -race            ✓ built, 27 tests, 89% coverage, replays the captured session
internal/lobby/                     ✓ phase two: port-25101 sniffer, password-hash router, registry, HTTP /game/create; 11 tests over loopback TCP, 91% coverage
internal/lobby/session.go, api.go   ✓ phase three: reserve-then-route, slots and tokens, config document with key lists, ready/missing per slot, long-poll GET, start gate, idle reaping; 11 tests
internal/game/confighash.go         ConfigHash, the server's checksum_config          ✓ built, golden cases shared with launcher/netplay/tests/test_checksum_golden.py
```

`internal/fsnp`, `internal/game`, `internal/lobby` and `cmd/fsnp-server` are real code as of this doc revision, in `fsnp-server/` at the repo root per [Repository layout](#repository-layout) — `go build ./...`, `go vet ./...`, and `gofmt -l .` all clean, `go test ./... -race` passes. The tests are the part Python never had: `TestSyncCheckInvariant` and `TestTagBroadcastAsymmetry` in `internal/fsnp` turn the captured-session findings above into regressions, and `internal/game` goes further — `TestStartupMatchesCapture` checks the server's first words to each client against the captured bytes (join-order tag asymmetry included), and `TestReplayCapturedSession` is the "fake emulator": it feeds both captured client streams through a running game, frame by frame, and requires every one of the 6,164 common frames to verify with no desync. `net.Pipe()` gives in-memory clients, a fake clock drives the ticker and the launch timeout, so none of it depends on wall-clock timing. CI runs all of it: `.github/workflows/netplay-server.yml` calls `make -C fsnp-server check` and then `build`, and `ci.yml` invokes it as `check-netplay-server`. It goes through `make` rather than raw `go` commands so CI cannot drift from what a developer runs locally, and it builds the binary too — `fsbuild/build.sh` covers that in a packaged build, but only on the platform jobs and only after a long PyInstaller step.

## Rollout

The order matters — the golden fixtures gate everything after them. Status is kept current here as each step lands, rather than left to go stale.

1. **Pin the command table (W0). — done.** Target is `v3.1.66` — the released version, and what's actually in use — not master. `internal/fsnp` hardcodes `v3.1.66` numbering (see step 4). Master's renumbering needs no action right now; it only becomes relevant if a newer client build enters use, at which point it needs a real protocol-version bump on fs-uae master, not a silent one.
2. **Fix client bug C1. — mitigated server-side, root cause not fixed.** The real fix is a one-line change in `receive_thread` (`fs-uae/libfsemu/src/emu/netplay.c`) — deliberately not made; this project doesn't modify fs-uae's C source. Instead, `launcher/server/game.py`'s `Client.__send_data` now caps every `sendall()` at 1,400 bytes (`MAX_SEND_CHUNK`), splitting larger flushes into several small ones rather than one buffer likely to fragment across a segment boundary. This reduces the chance of hitting C1 without touching the client; the Go writer should do the same (see "Writer discipline the client depends on" below) — that's the part that carries forward regardless of whether the C client is ever fixed.
3. **Generate golden fixtures. — done.** Source-derived vectors (`create_game_password`/`create_ext_message`/`int_to_bytes` run over a matrix of inputs) plus the captured-session fixtures, committed at [fsnp-server/internal/fsnp/testdata/](../fsnp-server/internal/fsnp/testdata/) — the only copy, see [docs/netplay-fixtures/README.md](netplay-fixtures/README.md).
4. **Build `internal/fsnp` against the fixtures. — done.** Codec, password hash and handshake parse round-trip the generated and captured bytes; `v3.1.66` command numbers are hardcoded per the pinned table above. 8 tests, 92.2% coverage, `-race` clean. Code lives in `fsnp-server/internal/fsnp/`.
5. **Build the single-game server. — done.** `fsnp-server/internal/game` plus `cmd/fsnp-server`. One goroutine owns the game; per-connection reader and writer goroutines talk to it over channels; a deadline ticker drives the 20 ms frame (see step 6 for why it isn't `time.Ticker`); writers cap each socket write at 1,400 bytes. Feature-matched against `game.py` — same handshake responses and error codes, `SESSION_KEY`/`PLAYERS`/tags-at-join then tags-at-start, status at frame 0 and every 100, ping every 10 (never re-sent while one is outstanding), 100-entry auto-flush, input echo to all, `TEXT` broadcast, check-before-ack attribution, the drift stall at 25 frames that waits for *every* player to reach the current frame — verified against the capture over `net.Pipe()` and again over real TCP with the binary (400 frames in 8.03 s, `PONG` probe, SIGTERM → `ERROR_GAME_STOPPED` → exit 0). Deliberate departures from `game.py`, each a test: (a) **the sync check verifies every frame** — `game.py`'s `__check_game` advanced `verified_frame` even when `check_synchronization` bailed out because the slowest player was still *at* that frame, so in steady state it checked almost nothing; the Go version verifies tag *k* once every player is past it, and the captured session still yields zero mismatches under that rule. (b) **A player leaving before the game starts frees its slot** instead of leaving a dead socket in `clients[]` for the first tick to trip over; after start, a loss broadcasts `TEXT` "`<tag> disconnected`" then `ERROR_GAME_STOPPED` and the game ends cleanly (rejoin, phase four, would add a grace window). (c) **Rejoin with a valid session key is refused with `ERROR_CANNOT_RESUME` even when `resume-from-packet` is 0** — `game.py` swapped the connection in without transferring any state (its own `FIXME`), which can't have worked; the client never sends this today. (d) `--launch-timeout` counts from process start, not from the last connection (W6). (e) Inbound `TEXT` is capped at 1 KB and the handshake has a 5 s deadline (W9). `main.go` takes the same `--port/--players/--password/--launch-timeout` flags as `game.py` (`PORT`/`PLAYERS`/`PASSWORD` env for Docker), prints `{"event":"listening","port":N}` on stdout, and has an opt-in `--exit-on-stdin-close` for the launcher to use in step 7.
6. **Play a real session with FS-UAE. — done.** `cd fsnp-server && go run ./cmd/fsnp-server --port=25100 --players=2 --password=test`, two `fs-uae v3.1.66` processes on one machine pointed at it via `--netplay_server=127.0.0.1 --netplay_port= --netplay_password= --netplay_tag=`, a full match of Sensible Soccer. 22,808 frames over 7.6 minutes; no `mem check` / `rnd check` failure under the stricter every-frame sync check, no warnings of any kind, `ping_ms=0 lag_ms=0` throughout (loopback), and gameplay was indistinguishable from the Python server. Ending it by quitting one emulator produced `player disconnected` → `stopping game reason="player P2 left"` → `game ended` and the process exited on its own — the W1/W6 fix, observed. One finding from the log: the `status` timestamps, otherwise steady at 4.000 s ± 1 ms, stepped forward by whole multiples of 20 ms seven times (`+20`, `+20`, `+80`, `+20`, `+20`, `+40`, `+20` ms) — 11 ticks lost across the session, because `time.Ticker` skips periods when the runtime timer fires late rather than catching up. Not perceptible in play, but not what the design specifies either; `RealClock` now runs its own deadline loop that delivers late ticks back to back (`TestRealClockTickerKeepsSchedule`). A second match on the fixed ticker — 14,624 frames, 4.9 minutes, again no desync or warnings — held every status line at 4.000 s ± 1 ms with no steps at all: 292.001 s to frame 14600 is 14,600.05 ticks at 50 Hz, zero lost. The only blip was one status line showing both clients 2–3 frames behind with `lag_ms=45`/`17`, gone by the next — a late wakeup absorbed as a burst of catch-up frames instead of a permanent deficit. Accepted gaps for a loopback run, as expected: realistic latency wasn't exercised and client bug C1 can't trigger without a split `recv()`; `tc netem` / Network Link Conditioner can approximate the former later.
7. **Swap the launcher spawn path. — done.** `Server.start()` now locates the binary (`"fsnp-server": "FS-UAE-Netplay-Server"` added to `known_executables`, plus the nested dev-mode check above), spawns it with the same flag names `game.py` took, and blocks on the readiness line instead of `sleep(2.0)` — 0.38 s in practice. It reads that line on a helper thread so a server that starts but never prints can't hang the UI thread, and raises `ServerError` for each way this fails: binary not found, immediate exit (port in use), non-JSON or unexpected output, and no readiness line within `READY_TIMEOUT`. `stop()` closes stdin — the server sends `ERROR_GAME_STOPPED` to both players and exits, measured at 1 ms — with `wait(STOP_TIMEOUT)` then `kill()` as the fallback; `ServerWindow.on_close` calls it, and the old `Server.kill()` alias for `stop()` has since been removed. `netplay.py` needed one change: `/hostgame` reports a start failure to the channel instead of announcing a game id and opening a window for a server that isn't running. **Found while testing, and fixed in the server:** `net.Listen("tcp", "0.0.0.0:port")` makes Go bind a *dual-stack IPv6* socket, and on macOS/BSD that does not conflict with an existing IPv4 listener on the same port — so the server reported itself listening while every IPv4 connection went to the other process. `listenNetwork()` now asks for `tcp4` on the IPv4 wildcard, which is also what `game.py`'s `socket.socket()` always did, so a port conflict is the bind error it should be (`TestDefaultListenConflicts`). **Packaging (the second half of this step).** `fsbuild/build.sh` builds the binary into `$BINDIR` — the directory PyInstaller has just populated — immediately after the Qt trimming, with `CGO_ENABLED=0 go build -trimpath -ldflags="-s -w"` (3.8 MB on macOS x86-64). `$BINDIR` is where `fsboot.executable_dir()` resolves to in a frozen build, so the finder's *side-by-side* branch picks it up with no second plugin archive to version and release; `bundle.sh` already copies that whole directory (or, on macOS, the `.app` containing it) into the plugin, so nothing downstream needed changing, and `fsbuild/sign` runs `codesign --deep` over the bundle, which covers the Go binary too. Verified by running the build fragment against both a relative `$BINDIR` (what the script really uses) and an absolute one, and by resolving the lookup through `find_executable` in a simulated frozen layout.

No workflow changes were needed: `release.yml` delegates to `linux.yml` and `macos.yml`, and both already run `fsbuild/build`. There is no `GOOS`/`GOARCH` cross-compile matrix either — each runner builds natively for itself, which is simpler than the doc originally assumed. Two things to know about that: the build now **requires a Go toolchain** and fails loudly with a message if `go` is missing, rather than silently shipping a bundle whose netplay cannot start; and it relies on the Go preinstalled on the GitHub runner images rather than an `actions/setup-go` step, which is worth adding (SHA-pinned, like every other action here) if that ever proves flaky. `GOTOOLCHAIN=auto` means a runner with Go ≥ 1.21 fetches what `go.mod` asks for anyway. Note also that **nothing builds for Windows today** — neither `ci.yml` nor `release.yml` has a Windows job — so the `.exe` handling in the finder and in `build.sh` (`$SYSTEM_EXE`) is prepared but unexercised.

For development mode, `fsnp-server/Makefile` builds the binary where `Server.py` looks for it — `make` from that directory, with `make check` for gofmt/vet/`-race` tests and `make help` to list the rest. **A local Go install is optional:** with no `go` on `PATH` the same commands run inside a `golang` container, and `GO_DOCKER=1` forces that path even when Go is present. The container cross-compiles for the *host* OS and architecture rather than its own — the image is Linux, so without `GOOS`/`GOARCH` a macOS or Windows developer would get a Linux binary that cannot run — which `CGO_ENABLED=0` makes free. Build and module caches are mounted at `.gocache/` so repeat container builds are not cold, and `--user` keeps the output owned by the invoking user rather than root — verified by building on macOS through the Linux container and getting a user-owned Mach-O binary that runs, and that `Server.py`'s dev-mode lookup finds. The image is the Debian-based `golang:` tag rather than the alpine one the `Dockerfile` uses, because `-race` needs cgo and therefore gcc. `make` is a convenience, not part of the release path: `fsbuild/build.sh` calls `go build` directly, and its flags and the Makefile's are commented as a pair to keep in step. If the binary is missing anyway, `Server.start()` raises `ServerError` naming the command to run and `/hostgame` reports that into the channel.
8. **Delete the Python server. — done.** Gone: `launcher/server/game.py`, `launcher/server/entrypoint.sh`, `launcher/server/Dockerfile`, `launcher/apps/fs_uae_netplay_server.py`, the `fs-uae-netplay-server` branch in `launcher/apps/__init__.py`'s `find_app`, the legacy `--server` argument, and the help-text line in `fs_uae_launcher.py`. `launcher/server/` keeps `Server.py` and `ServerWindow.py`. The image moved in the same change, as it had to — the old Dockerfile copied `game.py` and `entrypoint.sh`: `fsnp-server/Dockerfile` cross-compiles with `FROM --platform=$BUILDPLATFORM golang` (the Go toolchain does this natively, so no QEMU emulation of a compiler) and ships `FROM scratch` with the static binary as the entrypoint — **2.9 MB** against the old `python:3.13-alpine` image, no shell, no libc, no package manager, `USER 101` by numeric uid since there is no `/etc/passwd` to name one in. No `entrypoint.sh` is needed because the server reads its own env vars. Verified by building the image and playing a two-player game through it: both players joined, both input events relayed. `container.yml` now points `file:`/`context:` at `fsnp-server/Dockerfile` and `fsnp-server`, and its QEMU step is removed — with a `$BUILDPLATFORM` build stage and a `scratch` runtime nothing is ever emulated, including for a future multi-arch build. `PASSWORD` is deliberately not declared as `ENV` (it trips Docker's `SecretsUsedInArgOrEnv` lint, and the server already defaults to no password; pass `-e PASSWORD=…` at runtime). `game.py` remains the reference implementation this port was written against and is cited throughout `internal/`; it lives in git history from here — last present at `f9f0e2ec`.

9. **Phase two: lobby. — done, single-port.** Everything on 25101 — see [Many games per process](#many-games-per-process-and-the-missing-lobby) for the design. One commit each:
   1. **`/startgame` client fixes** — `keep_blank_values=True` (a `password=` response raised `KeyError`), `params=` for the query (the password went into the URL unescaped), a 10 s timeout (it had none, on the UI thread). Checked against a stub server.
   2. **`game.HandleJoin(nc, hs)`** — `HandleConn` split so the router parses the handshake once and hands over; `HandleJoin` keeps the protocol and password checks, so a misrouted connection is refused, not joined.
   3. **`internal/lobby`** — `sniff.go` (first-four-bytes dispatch: `FSNP` to the router, `PING` → `PONG`, anything else replayed into an `http.Server`; routing by hash lives here too, so there is no separate `router.go`), `lobby.go` (registry, generated 8-character passwords, hash uniqueness, removal on `Run` return), `http.go` (`/game/create`, `/healthz`). `port` comes from the request's `Host` header, so a NAT or Docker port mapping reports the port players can reach — `80` when the header has no port, as HTTP clients omit the default. *Added in review:* HTTP read, write and idle timeouts, and failed `Accept`s retried with backoff instead of ending `Serve`, so held-open HTTP connections can't exhaust descriptors and stop every game. 11 tests over real loopback TCP, `-race`, stable across 30 repeated runs. One test-only finding: `sendError` puts `ERROR` *ahead* of already-queued words, which still flush behind it — harmless, since the client disconnects on reading `ERROR`.
   4. **Lobby mode** — `--lobby` is a switch (`LOBBY=true`), not an address: lobby games share the lobby's port, so `--host`/`--port` mean the same in both modes. `--max-games`, `--game-launch-timeout`, `--public-addresses`; single-game flags under `--lobby` log a warning. The readiness line gains `"mode"`; `Server.py` reads only `event` and `port`. `run()` takes its context, args and stdio so tests drive both modes end to end.
   5. **Docker** — the image defaults to lobby mode (`LOBBY=true`; `-e LOBBY=false` restores one fixed game — the plan's `MODE=game` became this). `fsnp-server/README.md`. Checked in real containers, including a published port of 25191 → container 25101 reported as 25191.
   6. **`/hostgame` on 25101** — default port 25101, fails at once when busy. *Revised in review:* the launcher's `is_port_free` pre-check is gone — binding without `SO_REUSEADDR`, it refused a port still in `TIME_WAIT` after the previous game, which the server's own listener binds fine (reproduced on macOS). The server's bind decides instead, and a failed listen is reported on stdout as `{"event":"error","reason":"address_in_use",…}`, which `Server.start` raises as `PortInUseError`. `new_host_port` (whose inverted guard reshuffled on every call) and the retry loop are gone. Checked with mocks: default port, explicit port, busy port, server start failure.
   7. **`compose.yaml`** — added after the session below: the lobby plus InspIRCd 4.12.1 with `irc/netplay.conf`, which relaxes the flood limits the launcher's config sync trips (see [Risks](#risks)). *Both went when IRC was removed (#164); `compose.yaml` now runs the lobby alone.*

   **Verified in real sessions.** Two `fs-uae v3.1.66` instances from the command line against the lobby image: 3,229 frames in sync, `ping_ms=0 lag_ms=0–1`, inputs relayed both ways, game removed from the registry the moment a player quit; a player using the wrong password got `no game for password` and the client's offline fallback (see [Player loss](#player-loss-without-collateral-damage-phase-one) for what that looks like). From the launcher, `/startgame 127.0.0.1 2` against the lobby image and a local InspIRCd: `GET /game/create?players=2&password=` → 200, generated password parsed, `__netplay_*` keys sent to the channel, the connection tester's `PING` verified the host on the shared port.

   **Not verified: a game started from the launcher.** The launcher's start sequence counts players *in the IRC channel* against `__netplay_players` (`on_ackstart`), so it needs a second launcher in the channel, not a command-line emulator — the first attempt stopped at "wanted 2 players, has 1". The code from Start to the emulator (`do_start_game` → `start_local_game`, writing `netplay_server`/`port`/`password`) is unchanged by this step, and the emulator's side of it is what the command-line sessions verified, so the residual risk is small; it's left for the next two-launcher session. Likewise `/hostgame` on 25101 has been checked with mocks and real listeners but not yet hosted from the launcher. *Superseded:* step 10 replaced this start path, and its real sessions started and hosted games from the launcher.
10. **Phase three: config in the session. — done.** Comes before rejoin: config sync over IRC is the day-to-day pain (see the flood-limit entry in [Risks](#risks)), rejoin is a nice-to-have. See [Future: the session owns the config](#future-the-session-owns-the-config) for the design, revised after checking it against the code.

    Done:
    - **Apply step extracted** (#85). `launcher/netplay/config_apply.py`: `resolve_config` is pure and takes the sync set, limits and file lookup as arguments; `apply_config` wires it to the live config and returns the `missing` map. Tested in `launcher/netplay/tests/test_config_apply.py`.
    - **Shared hash** (#87). `game.ConfigHash` in Go, with `internal/game/testdata/config-hash.json` as golden cases that both it and `checksum_config` (`test_checksum_golden.py`) are tested against, so the two can't drift.

    - **Lobby session API.** `internal/lobby/session.go` and `api.go`: the hash reserved at create and routed at start, slots and bearer tokens, the config document with its key lists and server-owned keys, `ready` with `config_version` and `missing`, the long-poll `GET`, the start gate, an idle timeout before start (`--idle-timeout`, default 10 min) and the launch timeout from start. `GET /game/create` is unchanged. 11 tests over loopback TCP, lobby coverage 91.7%; smoke-tested on the built binary, where Python's `checksum_config` algorithm over the returned document reproduces the server's hash.

    - **Python client.** `launcher/netplay/lobby_client.py`: `LobbyClient`, one call per endpoint, and `SessionWatcher`, the long-poll thread. Tested against a fake session and, in `test_lobby_contract.py`, a real lobby.
    - **Apply against the document.** `config_apply.apply_document` applies a snapshot filtered by the document's sync keys and hashes it over the document's checksum list. Media SHA-1 keys are matched by name, not listed up to the Sync Config limits; an empty kickstart SHA-1 means no kickstart rather than a missing one, which would otherwise block every game whose host has none set.
    - **`NetplaySession`.** `launcher/netplay/session.py`: every launcher, the host included, applies each config version and reports ready; the host pushes its sync keys, debounced, on every local change; every launcher starts FS-UAE when the game turns `running`. Lobby calls run on one worker thread.
    - **`/hostgame` on a local lobby.** `Server(lobby=True, public_addresses=…)`.
    - **The launcher uses it.** `/startgame` and `/hostgame` create a lobby game and announce it; players join on the announcement or `/joingame`; Start asks the lobby; the panel lists each slot as ready, missing (naming the files) or config differs, and enables Start only when the lobby would accept it. Deleted: `handle_game_instruction` and the whole `__` command set, `send_config`, `/ready`, `/notready`, `/check`, `/verify`, `/sendconfig` and `/customgame`; added `/recheck` and `/joingame`. `test_netplay_flow.py` runs a host and a player through to both launching, against a real lobby.

    - **Sync Config limits removed.** `sync_settings.py`, `SyncConfigDialog` and its button, and `LauncherConfig.refresh_keys()` are gone; `Amiga.MAX_*` is back in `build_cfg`, the reset values, the launch handler, the config writer and loader, `AmigaContext` and the media list. That also fixes the class-level reset values, which had put the hard-drive keys inside the CD-ROM images loop. Old `max_*` and `mode` entries in a user's settings file are now ignored.

    - **Verified in real sessions** — two launchers, two FS-UAE instances — with one player missing a disk, which the IRC path reported only as a bare hash mismatch; and, single-player, that a CD-ROM game and a game with more than four floppy images load and launch with every disc and image — the cases the limits affected.
11. **Phase four: rejoin. — not started, redesigned; nice to have.** Rejoin by relaunch and replay from frame 0, pausing the others meanwhile — no client change, see [Rejoin](#rejoin-phase-four). First task: find out whether `fs-uae` consumes a backlog of frame words faster than real time, which decides whether the rest is worth building. Test by quitting one emulator mid-game and relaunching it with the same password.

## Risks

> **The C client is the source of truth.** It's in `fs-uae/libfsemu/src/emu/netplay.c`, and reading it settled the timing question — the emulator waits indefinitely for the next frame word, so server pauses are safe — but exposed the command-number divergence (W0) and the partial-read bug (C1). Any future change to either side needs the other checked in the same change.

- **Two repos, one protocol, no version signal.** The constants now live in `game.py`, `netplay.c` and (soon) `internal/fsnp`. The table in this doc is the spec; a mismatch is a bug in whichever side diverged. fs-uae master already has one, and — confirmed by diff — the handshake's protocol-version byte doesn't expose it, so a server can't detect or reject an incompatible client cleanly; it just gets an unexplained disconnect after the handshake succeeds. Any future wire change to `netplay.c` must bump `FS_EMU_NETPLAY_PROTOCOL_VERSION` or this happens again.
- **Quirk preservation.** Sender echo of input events, checksums attributed to the previous frame, 3-byte session key, 100-word auto-flush, `PLAYER_TAG_0 + i`, `PING`/`PONG` probe, 16-bit text length. Each is a golden test, not a code comment.
- **Unhandled commands disconnect the client.** `READY`, `SET_PLAYER_TAG`, `PROTOCOL_VERSION`, `EMULATION_VERSION` and `HALT` are defined on both sides, but the client drops the connection if it receives any of them. The Go server must never send them to a v1 client.
- **Stale netplay keys — resolved.** Recorded here as a password left by an earlier game surviving into a no-password game: `prepare_config()` copied each `__netplay_*` value into `netplay_server`/`netplay_password`/`netplay_port` only when non-empty. That copy is made into each launch's own config, so an earlier game can't leave one behind; only a loaded config or custom options could, and lobby games always have a password now. The live problem was the other way round: **Leave** or **End game** before a game started didn't clear the `__netplay_*` keys (`end_session()` cleared the session before `on_session_change()` could reset them), so the next plain **Start** launched a single-player game as that netplay game — FS-UAE told the old server, password and port, with its save states in the game's *Net Play* folder. Now `end_session()` resets the keys (except from `begin_session()`, which follows a game that has just set its own), and a netplay launch writes all three FS-UAE keys from `__netplay_*`, empty ones included; outside a netplay game, keys set by hand for FS-UAE's own netplay are left alone. Tests: `test_netplay_flow.py` (leaving before the start clears the config) and `launcher/tests/test_netplay_launch_config.py`.
- **IRC flood limits stall the config sync.** The launcher sends a game's config as one channel message per setting (48 of them) back to back, and resends it whenever a player joins. A stock InspIRCd 4 (`commandrate` 1/s after a `threshold` of 10, 10 KB `recvq`) delivered 80 such messages in 71.5 s — about 40 s per sync — and a long config can overrun `recvq` and disconnect the op. `fsnp-server/irc/netplay.conf` fixes it for the bundled `compose.yaml` (80 messages in under 0.1 s); any other IRC server players use needs the same allowance. This is very likely the "buffer setting" an earlier two-player test needed changing. Phase three removes the problem by taking config off IRC. *Gone: phase three took config off IRC, and #164 removed IRC and `irc/netplay.conf`.*
- **Windows timers.** Verify 20 ms tick accuracy on a Windows build; fall back to a hybrid sleep-then-short-spin only if measured jitter demands it.
- **Distribution.** The launcher is PyInstaller-packaged; a Go toolchain enters the build — one `go build` per platform, no cgo, and `fsbuild/build.sh` fails loudly rather than shipping a bundle without the server. Contributors who only touch the Python side need no Go install: `fsnp-server/Makefile` falls back to a `golang` container.
- **Protocol v2 temptation.** Single-port multiplexing, TLS and explicit frame numbers on checksum words are all worthwhile, but each needs the emulator to change. Ship v1 in Go and run real sessions first.
- **Phase-three scope.** Moving config into the session is the change that deletes the most fragile Python, which made it tempting to pull forward; it waited until the lobby existed and real sessions had run on the Go server, and both are now true. What remains is that it's a rewrite of the launcher's netplay command layer and panel, not a patch — scope it as such. The apply step it keeps is already extracted and tested (`config_apply.py`), so the rewrite has a fixed point to build around. *Done in step 10.*
- **The Sync Config limits leaked out of netplay. — fixed in phase three.** They were meant to shorten the IRC sync, but also set how many media slots *every* game got at launch and in the media list, and between players with different limits the checksum key lists differed, so hashes could never match. Phase three removed them ([The Sync Config limits go](#the-sync-config-limits-go)), and the document's key lists guard against the same thing between launcher versions.

---

Source references: `launcher/server/Server.py`, `launcher/netplay/netplay.py`, `launcher/netplay/connection_tester.py`; `fs-uae/libfsemu/src/emu/netplay.c` and `libfsemu.h` at `fd6fa3656`. `launcher/server/game.py` and `launcher/server/Dockerfile` were deleted in rollout step 8 and are in git history, last present at `f9f0e2ec`.
