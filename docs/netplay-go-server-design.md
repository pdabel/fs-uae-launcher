# FSNP Server in Go

The Go server implements FSNP v1 as spoken by `fs-uae v3.1.66`. It can run
a single fixed game or a lobby that hosts multiple games on TCP 25101.
The launcher starts a local lobby when you host on **This computer**.

| | |
|---|---|
| **Status** | The Go server, bundled launcher integration, multi-game lobby and session config are implemented. The [lobby browser](netplay-rooms-design.md) replaced IRC. Rejoin remains open in [issue #188](https://github.com/pdabel/fs-uae-launcher/issues/188). |
| **Client source** | `fs-uae/libfsemu/src/emu/netplay.c` at tag `v3.1.66`. The comparison with master refers to `fd6fa3656`. |
| **Operation** | [fsnp-server README](../fsnp-server/README.md) covers installation, flags, deployment and the lobby API. |

## Contents

1. [Summary](#summary)
2. [The wire contract](#the-wire-contract)
3. [What the C client actually does](#what-the-c-client-actually-does)
4. [Go server design](#proposed-go-design)
5. [Design details](#design-details)
6. [Launcher integration](#launcher-integration)
7. [Session configuration](#session-configuration)
8. [Linked Amigas](#linked-amigas)
9. [Repository layout](#repository-layout)
10. [Rollout](#rollout)

## Summary

A goroutine owns each game's state, and per-connection readers and writers
communicate with it through channels. The game advances on a 20 ms
deadline loop. The lobby negotiates configuration and readiness over HTTP
before starting the FSNP game.

The legacy Python server ran one game per process. It matched v3.1.66's
wire numbering, which the Go server preserves. The renumbering at
`fd6fa3656`, which v3.2.35 was released with, uses the same protocol version byte, so changing
the command table requires deliberate compatibility work. See
[the client analysis](#what-the-c-client-actually-does).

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

These findings describe the removed Python server and explain the Go design.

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

<a id="proposed-go-design"></a>

## Go server design

The organising rule: **one goroutine owns each game's state, and everything else talks to it over channels.** No mutex guards game state, so W1, W5 and W7 disappear by construction and `go test -race` keeps them gone.

```mermaid
flowchart LR
    ctx["ctx / signals<br/><small>SIGTERM, stdin EOF</small>"]
    listener["listener<br/><small>Accept(), ctx</small>"]
    reader["reader × conn<br/><small>bufio + io.ReadFull</small>"]
    game["<b>game goroutine</b><br/><small>owns Game — no locks<br/>select { events, tick, ctx }<br/>sync check once per frame</small>"]
    ticker["ticker<br/><small>deadline += 20 ms</small>"]
    writer["writer × conn<br/><small>bufio, flush on tick</small>"]
    conn["TCP conn"]

    ctx -- "cancel → Close(), deadlines" --> listener
    ctx --> game
    listener -- go --> reader
    reader == "chan event<br/><small>ack · input · check · pong · text · gone</small>" ==> game
    ticker -- tick --> game
    game == "chan []byte<br/><small>bounded</small>" ==> writer
    writer --> conn
    conn -- "inbound bytes" --> reader
    writer -. "connection error" .-> game

    style game stroke-width:2px
```

State lives in one goroutine; readers and writers are per-connection and disposable. A dead or slow connection surfaces as an event or a full channel, and the game goroutine decides what to do with *that* player. The writer queue is bounded so socket writes do not block the tick.

| | Former Python server | Go server |
|---|---|---|
| Concurrency | Thread per client + game loop + accept + main | Goroutine per connection direction + one game goroutine |
| State | Shared `Game` under two locks | Owned by one goroutine, channels in/out |
| Sending | Inline `sendall()` under the lock | Non-blocking channel write, flushed by writers |
| Failure | Exception anywhere → stop everything | A failed connection ends only its running game |
| Exit | Needs `kill()` | `context` cancel; process exits on its own |

Addresses W1, W3, W4, W5, W6, W7.

## Design details

### Protocol package with golden tests

[internal/fsnp](../fsnp-server/internal/fsnp) implements the pinned command
table, message codec, password hash and handshake. Source-derived vectors
exercise edge cases, and the captured session verifies real traffic.
`TestStartupMatchesCapture` compares the game's startup words with the
capture. `TestReplayCapturedSession` drives both recorded client streams
through the game and checks the 6,164 common frames for desyncs.
The [fixture guide](netplay-fixtures/README.md) describes the capture and
the canonical files.

### Writer discipline the client depends on

Because of the sentinel scheme in `wait_for_frame`, the writer for each connection must (a) emit every frame word exactly once and in order, (b) put all input events for frame *f* before frame word *f*, and (c) — until client bug C1 is fixed — never issue a `Write` larger than 1 400 bytes, so a word can't straddle a TCP segment. (a) and (b) fall out of a single game goroutine producing the byte stream; (c) is a check in the writer.

### Deterministic tick

A deadline loop — `next = next.Add(20 * time.Millisecond)`, sleep until `next` — rather than sleep-then-spin. Go's runtime timers are sub-millisecond on Linux and macOS, and Go ≥ 1.16 uses high-resolution timers on Windows. Not `time.Ticker`: it *skips* periods when a wakeup is late, where this loop fires the missed ticks back to back so no frame is lost — the same accumulation `game.py` got from `self.time = target_time`. The first real session (rollout step 6) ran on `time.Ticker` and lost 11 frames in 7.6 minutes that way. When a client is more than `maxDrift` frames behind, the loop keeps ticking but doesn't advance `frame`; pings, text and disconnect events keep flowing during the stall instead of the whole loop sleeping. *(W3)*

### Player loss without collateral damage (phase one)

The client can't reconnect today, so the first thing to get right is what happens to *everyone else* when one player drops. The game goroutine receives a `gone` event, marks the slot, broadcasts a `TEXT` word ("PLY2 disconnected") and `ERROR_GAME_STOPPED` to the remaining players, and shuts that game down cleanly — no traceback, no orphaned process, other games in the same daemon unaffected. *(W1)*

**What players see, observed in the step 9 session.** Two emulators through the lobby, 3,229 frames in sync; quitting P2 logged `player disconnected` → `stopping game reason="player P2 left"` → `game ended` in the same millisecond. P1 then *carried on* — not in netplay, but in the client's offline fallback (`netplay.c:270`): on `ERROR_GAME_STOPPED` it warns and keeps emulating locally. Relaunching P2 nine seconds later got `no game for password` from the lobby, since the game was gone, and P2 fell back to offline mode too, booting from frame 0. On screen that reads as "P2 rejoined and the two games are out of sync"; in fact neither emulator was in netplay any more. `game.py` produced the same outcome — its process exited when a player left, so a relaunched player got "connection refused" and went offline the same way.

### Rejoin (phase four)

> **Revised after the step 9 session, and sequenced last: a nice-to-have.** Config in the session (phase three) comes first — config sync over IRC is the bigger day-to-day pain, and a dropped player can start a fresh game today. The original plan below needs a client change; the replay plan after it may not. See [issue #188](https://github.com/pdabel/fs-uae-launcher/issues/188).

**Original plan — resume, needs client work (C2).** Each writer keeps a ring of the last *N* outbound bytes indexed by sequence number (the sequence the client reports as `resume-from-packet`). A handshake with a valid session key for an occupied slot replays from that offset and swaps the connection in. On disconnect the game pauses for a grace window (30 s to start), broadcasts a `TEXT` word so the other players see "PLY2 reconnecting", then gives up with `ERROR_GAME_STOPPED`. The client half is the real work: on socket error, reconnect instead of going offline, sending the stored session key, player number and the count of words received so far. This project doesn't change fs-uae's C source, so this route is blocked; the session-key machinery stays issued, verified and unused. *(W2)*

**Replay plan — rejoin by relaunching, no client change.** The step 9 session showed what a dropped player actually does: relaunch the emulator, which boots from frame 0 and connects as a new player. Frame 0 is where every netplay game starts, and the server has seen every word it sent to that slot since then. So:

1. **On a drop after start, pause instead of stopping.** Don't send `ERROR_GAME_STOPPED`; stop advancing `frame` (the drift-stall machinery already does this), hold the slot for a grace window, and `TEXT` the others "P2 dropped — waiting for them to rejoin". The survivors freeze, which the client tolerates indefinitely ([Stalls are tolerated](#stalls-are-tolerated)), so they never fall back to offline mode. If the window expires, stop with `ERROR_GAME_STOPPED` as today.
2. **A new-player handshake for a started game with a vacant slot is a rejoin.** Same password (so, in the lobby, the same game), same emulator version, `0xFF` player byte — give it the vacant slot rather than `ERROR_GAME_FULL`/`ERROR_GAME_STARTED`.
3. **Replay that slot's whole outbound stream from frame 0** — tags, frame words, every relayed input — then resume everyone. The emulator re-derives identical state from identical inputs, which is the assumption all of netplay already rests on.

What it needs from the server: the full per-slot outbound history rather than a ring (frame words are 4 bytes × 50/s, plus inputs — roughly 1 MB per player per hour, cheap), and a rule for the sync check during catch-up (keep every frame's checksums and verify the replay, or skip frames below the pause point).

**The unknown that decides it: how fast the client consumes a backlog.** If `fs-uae` runs faster than real time when frame words are already queued, catch-up takes seconds. If it paces itself at 50 Hz regardless, rejoining takes as long as the game has run so far — a minute for the step 9 session, half an hour for a long match — which is no better than starting over. Answer this first, by reading the client's frame pacing or by a spike that replays a captured stream into a fresh emulator, before building anything else here.

<a id="many-games-per-process-and-the-missing-lobby"></a>

### Many games per process

In lobby mode one listener serves the HTTP API, the launcher's `PING`
probe and FSNP games. The sniffer in
[sniff.go](../fsnp-server/internal/lobby/sniff.go) reads four bytes and
dispatches each connection. The lobby routes FSNP to a running game by
its password hash. It enforces uniqueness across active and reserved
hashes and generates a password for games created without one.

The launcher creates both local and remote lobby games with `POST /game`.
`GET /game/create` is the legacy endpoint for games that run immediately.
See the [server API and settings](../fsnp-server/README.md#api) for fields,
limits and timeouts, and the [lobby browser guide](netplay-rooms-design.md)
for the launcher workflow.

### Hardening

- `SetReadDeadline` of ~5 s on the handshake; a half-open socket can't hold a slot.
- Cap inbound `MESSAGE_TEXT` at 1 KB (the client only displays 128 bytes anyway); close the connection on overflow. Outbound length is 16-bit by protocol, so the cap also protects the `from_player` field.
- `crypto/subtle.ConstantTimeCompare` for the password — it's still a 32-bit clear-text hash fixed by v1, so document that rather than pretend otherwise. TLS or a real key exchange is a v2 protocol change and needs the C client.

*(W9)*

### Sync checking

Same semantics as today — checks tagged with the client's last-acked frame (they arrive *before* the ack, see the per-frame sequence above), verified once every client has passed it — but run on the game goroutine, so "once per frame, not once per client" (the existing FIXME) holds by construction. On mismatch, log every player's value for the offending frame, broadcast the desync error, and shut that game down cleanly without touching others.

One thing found while building it: `game.py` doesn't actually do what the paragraph above says. `__check_game` loops `while oldest_frame > verified_frame`, calls `check_synchronization(verified_frame + 1)`, and increments `verified_frame` regardless — but `check_synchronization` returns early, without comparing anything, if any client's frame is `<= check_frame`, which is always the case for the slowest client when `check_frame == oldest_frame`. In steady state (every client acks each frame within the tick) that's every frame: the Python server verifies frame 0 and then skips essentially all others, only ever comparing when a client acks two or more frames between ticks. The Go `checkGame` verifies tag *k* only once `k < oldestFrame()` and never advances past a frame it hasn't compared. `TestReplayCapturedSession` confirms the captured session passes every frame under the stricter rule, so this is a fix, not a behaviour change players could notice — but it does mean the Go server can report a desync the Python one would have let through.

### Observability

The server uses `log/slog` for diagnostics and emits JSON readiness on
stdout. The periodic game status logs include frame, lag and ping. The
[server README](../fsnp-server/README.md#settings) lists logging options.

**`--log-file` is not optional in practice.** Logs go to stderr, which the launcher inherits — but `fsbc/logging.py` replaces `sys.stdout`/`sys.stderr` with `NullOutput` in frozen builds, and a packaged launcher started without a console has no usable stderr for the child to inherit at the OS level either. So `Server.start()` always passes `--log-file=<logs_dir>/fsnp-server.log.txt` (appended, next to the launcher's own logs); without it, server output in a packaged build is simply gone. `LOG_FILE` works as an env var too, for the Docker image.

**Password diagnostics.** A rejected handshake logs both the expected and received hash plus `server_password_set`/`client_sent_password`, because the two failure directions have opposite causes: a client sending 0 against a server expecting a hash means the game has a password that player doesn't, and the reverse means the server was started without the password the players are using. The hashes are 32-bit truncations already sent in the clear on the wire ([Hardening](#hardening)), so logging them discloses nothing new.

**Input-event logging.** `--log-input` (on by default) logs every relayed input event: sender slot and tag, server frame, the raw 24-bit event, and the `action`/`state` it decodes to — an input event is `state << 16 | action` (`fs_emu_queue_input_event`, `libfsemu/src/emu/input.c`), where `action` identifies which Amiga port the input targets and comes from each emulator's *own* input configuration. Two players pressing "the same" button therefore send *different* actions when mapped to different ports, and the *same* action when both are mapped to one — which is the thing to check first when input appears not to reach the other player. The periodic status line also carries `inputs_in`/`inputs_out` per player, so a player who is sending nothing at all (client-side problem) is distinguishable at a glance from one whose events are relayed but ignored.

## Launcher integration

[Server.py](../launcher/server/Server.py) starts the local lobby with the
configured port, public address, presence and name. It waits for the
`{"event":"listening","port":N}` readiness line and reports a failed
bind to the launcher. The server's stdin is held open during its lifetime.
When it closes, `--exit-on-stdin-close` cancels the server context.
`Server.stop()` falls back to killing the child after `STOP_TIMEOUT`.
Local hosting and the lobby lifecycle are documented in the
[browser guide](netplay-rooms-design.md#this-computer).

### Locating the binary

In development mode, the launcher first checks for
`fsnp-server/fsnp-server` under the checkout. Build it with
`make -C fsnp-server`. The launcher then uses the shared
[PluginExecutableFinder](../fsgs/plugins/pluginexecutablefinder.py) for
a packaged side-by-side binary or an installed
`System/FS-UAE-Netplay-Server/<OS>/<Arch>/` plugin.
[fsbuild/build.sh](../fsbuild/build.sh) puts the binary into the PyInstaller
output directory.

<a id="future-the-session-owns-the-config"></a>

## Session configuration

The lobby reserves a password hash at game creation and routes it only
when the session starts. It owns slots, authorization tokens, the
configuration document and the readiness checks. These are launcher-to-lobby
concerns. The FSNP game starts after the lobby changes the session to
`running`.

```mermaid
stateDiagram-v2
    [*] --> created: host creates game
    created --> configuring: host publishes config
    configuring --> ready: every slot claimed and ready
    ready --> configuring: config changes or a player leaves
    ready --> running: auto-start or authorized start request
    running --> ended: game ends
    created --> ended: idle timeout
    configuring --> ended: idle timeout
```

The host publishes a complete config document. Updating it increments
`config_version` and clears all slots' readiness. `revision` also changes
for visible events such as players joining or reporting ready. Each slot
reports the config version, its computed hash and any missing files.
Auto-start requires every slot, including the host, to be ready for the
current version. See the [endpoint reference](../fsnp-server/README.md#api)
for the request and response shapes.

### Key lists travel with the document

The Python launcher's `build_cfg()` defines the sync keys and the ordered
checksum-key list. The Go lobby stores the lists provided at creation.
It validates the host's document against those lists and hashes its
string values in checksum-key order, preserving duplicates.
[config-hash.json](../fsnp-server/internal/game/testdata/config-hash.json)
is shared by the Go and Python suites.

A player applies the document through its own local sync allowlist and
resolves media by SHA-1 in the local file database. Unknown keys or keys
unsuitable for remote application are skipped. The player's hash still
uses the session's checksum-key list, so unsupported checksum values can
prevent readiness.

### Server-owned keys

The server writes `__netplay_game`, `__netplay_password`,
`__netplay_players`, `__netplay_port` and `__netplay_addresses`.
It rejects a host document that supplies them.
`__netplay_state_dir_name` remains host-owned.

<a id="slots-arent-fsnp-player-numbers"></a>

### Lobby slots and FSNP player numbers

Lobby slots identify launchers for authorization and readiness. FSNP
assigns its player numbers when the emulators connect. The game handshake
carries no lobby slot identifier, so the two numbers are independent.

## Linked Amigas

Some games join several Amigas, each with its own screen. In a linked game
every player runs their own FS-UAE, and the lobby carries what the Amigas
say to each other over their serial ports. FSNP is not involved and does
not change. The [plan](netplay-linked-amigas-plan.md) has the background,
the measurements and the launcher's side.

One kind of link is **shared controls** (`"link": "controls"`), for 2 or 3 players: one byte per player per picture. Every Amiga runs the whole
game and uses the same controls for the same picture, a few pictures late,
which hides the network. The other is a **serial cable** (`"serial"`), for
2 players and old null-modem games: it carries the bytes as they are, and
cannot hide the network from the game.

### In the lobby

A game's `link` is chosen when it is created and never changes. Absent, it
is an FSNP game, as before. Creating, config sync, readiness, auto-start,
listing and ending are the same for both. What starts at `running` is a link
in place of an FSNP game.

- A launcher that joins says which kind of link it can run. Without the
  game's own kind it is refused, since it would start FS-UAE as an FSNP
  client.
- A linked game has a password like every other, because the config document
  carries one, but the FSNP router never finds the game by it.
- Launchers connect after the session reaches `running`.

### The link connection

The first four bytes, `FSLK`, tell the lobby's sniffer that a connection is
for a link:

| Bytes | Field |
| ---: | --- |
| 4 | `FSLK` |
| 1 | version, `1` |
| 1 | slot, from 0 |
| 36 | game ID, ASCII |
| 32 | that slot's player token, ASCII |

The server answers with one byte: `0` accepted, `1` unsupported version, `2`
refused. The version is checked before the rest is read, as another version
may have another layout. An unknown game, a game that is not running or not
linked, and a wrong slot or token all get `2`, so the answer says nothing
about which games exist.

A second connection for a slot replaces the first, so that a launcher can
come back before the server has noticed that its old connection is dead.

### Shared-controls messages

Each message is one byte for its type and a fixed number of bytes after it.
Numbers are big-endian. A type the receiver does not know ends the
connection, since its length is unknown too.

| Type | From | Message | Holds |
| ---: | --- | --- | --- |
| `0x01` | launcher | Look | Nothing. The Amiga is looking for the others |
| `0x02` | launcher | Stop looking | Nothing |
| `0x03` | launcher | Controls | round (1), this player's byte for the next picture (1) |
| `0x04` | launcher | Step | round (1), this player's byte for the next setup exchange (1), which is never late |
| `0x05` | launcher | Leave | round (1). The Amiga has closed the link |
| `0x06` | launcher | Pong | number (1), the one the ping had |
| `0x81` | server | Linked | round (1), your slot (1), players (1) |
| `0x82` | server | Controls | another player's slot (1), their next byte (1) |
| `0x83` | server | Step | another player's slot (1), their next byte (1) |
| `0x84` | server | Late | pictures (4), lateness (1) |
| `0x85` | server | Left | slot (1). That player has gone |
| `0x86` | server | Ping | number (1), the last measured round trip in ms (2), 0 before there is one |

**Rounds.** Players can close the link in the game and link again without
leaving the lobby game. Each time all of them are looking, a new round
begins and slot 0, the host, is player 1. The round's number, which wraps
at 256, lets the server ignore a message that crossed with the start of the
next one. A player who leaves is reported to the others at once. The others'
bytes are still passed on, so that they all reach the same last picture.

**Relaying.** The server passes each byte to the others at once, and never
back to its sender. It does not interpret it. A player's bytes arrive in the
order they were sent, but bytes of different players may arrive in a
different order at different launchers, which does not matter: each player's
byte is counted separately.

**How far ahead.** To give the controls of a picture, a player needs
everyone's from at most 9 pictures before the last one. So nobody can be more
than 10 ahead of a player whose Amiga is paused. A launcher that receives more
ends its connection to the lobby, and it keeps only the last 20 bytes of each
player, as no picture can need an earlier one. So another player cannot fill
its memory. Steps have the same limit.

**Lateness.** *Late* always follows *Linked*, and a launcher answers no
picture before it has it. It says that controls are used so many pictures
late *from here on*, in order with the bytes. `pictures` is the most that
the server has from any one player. No launcher can have answered a picture
that uses the controls of that picture or a later one, because it would have
needed bytes that the server has not sent. So all keep the old lateness for
pictures whose controls come from before it, and use the new one after. The
server sets the lateness once a round. The message allows changing it during
one.

**Choosing it.** The server pings each launcher every 250 ms and times the
answer with its own clock. A round waits until it has five from everyone.
A byte takes half of its sender's ping plus half of its receiver's. For each
player the server uses the second slowest of the last 20, which allows for an
uneven connection but not for a single hiccup. The two slowest players' halves
plus 10 ms are rounded up to whole pictures of 40 ms, from 1 to 9. Two players
with 50 ms each get 2.

### Serial cable messages

They have the same form as the others, and the server's pings are the same.
Any message of the other kind ends the connection.

| Type | From | Message | Holds |
| ---: | --- | --- | --- |
| `0x06` | launcher | Pong | number (1), the one the ping had |
| `0x07` | launcher | Bytes | length (1), 1 to 255, and that many bytes from the Amiga |
| `0x86` | server | Ping | as above |
| `0x87` | server | Bytes | length (1), 1 to 255, and that many bytes from the other Amiga |
| `0x88` | server | Cable | 1 (1) once the other end is connected, 0 once it isn't |

- The server passes bytes on at once and never interprets them. They arrive
  unchanged and in order, but may be divided into other messages.
- Bytes sent while the other end isn't connected are dropped, as on a real
  cable. Nothing is kept for a player who connects later.
- The messages around the bytes are there for the pings: an Amiga may send
  nothing for minutes, and a connection that has died looks the same.

**Keeping packets whole.** FS-UAE emulates a picture in a burst and then
sleeps, so a packet that a game sends across two pictures leaves it in two
parts up to 20 ms apart. *Stunt Car Racer* gives up on a packet with a gap of
about 3 ms. Only FS-UAE can tell where a packet ends, as it has the Amiga's
own clock. So there are two cases, and the sending launcher tells them apart by
FS-UAE's log:

| FS-UAE | What the sending launcher does |
| --- | --- |
| [With patch 0005](fs-uae-fork.md#the-patches) | Passes bytes on at once. FS-UAE writes each packet whole |
| Any other | Keeps bytes for 25 ms from the first that arrives, then sends all of them together |

The receiving launcher gives FS-UAE what arrives at once, and FS-UAE feeds it
to the Amiga at the port's own speed.

**An FS-UAE that stops reading.** While FS-UAE is paused, what arrives waits in
the system's socket buffers: about 2.6 MB on Linux, which is over two hours of
*Stunt Car Racer* but four minutes at 115200 baud. Once they are full, the
launcher closes its connection to FS-UAE, tells the player and connects again,
so that nothing follows a packet that was cut short. FS-UAE only takes the new
connection after it has read all that had waited, at the port's own speed, so
restarting the game is often quicker.

The 25 ms are enough for a game that waits for an answer to each packet: none of
a test program's were divided at pings of 1 to 75 ms. They are not enough for
one that sends packets one after the other, as a wait that began in one packet
may end in the next. Of those of *Stunt Car Racer*, between 36% and 49% were cut. The
game sends most of them again, but when the last answer of an exchange is lost
both Amigas wait for ever. This happened once in two games through the lobby. A
longer wait is no way out: an answer that takes more than about 100 ms can be
taken for one to the next question.

Measured with *Stunt Car Racer* between two emulators on one computer:

| | Three patches, 25 ms | Five patches, nothing kept |
| --- | --- | --- |
| Packets that leave FS-UAE in one piece | about 1% | about 99% |
| Updates a second in a race, no delay | 4.4 | 5.8 to 6.3 |
| The same at a ping of 60 ms | not measured | 5.2 |
| The same at a ping of 100 ms | not measured | 4.9 |

### Limits

| | |
| --- | --- |
| Handshake | 5 seconds, as for FSNP |
| Received | 16 KiB/s for each connection, or 80 KiB/s on a serial cable. Faster than that, the server reads more slowly |
| Sent | 1,024 messages may wait for each connection. One that falls further behind is dropped |
| Silence | 10 seconds. A launcher answers every ping, so it is gone |
| A write | 5 seconds |
| Never all connected | The link ends after the game launch timeout |
| Nobody connected | The link ends after 30 seconds, once all have been connected |

The link also ends when the host ends the game or the lobby stops. All
connections are then closed, which a launcher treats as everyone having left.

Each link is one goroutine that owns its state, with a reader and a writer
for each connection, as for an [FSNP game](#go-server-design). Logs have byte
counts, pings and connection times, never contents or tokens.

## Repository layout

| Path | Responsibility |
| --- | --- |
| [cmd/fsnp-server](../fsnp-server/cmd/fsnp-server) | Server flags, startup and readiness reporting. |
| [internal/fsnp](../fsnp-server/internal/fsnp) | FSNP v1 codec and canonical captured-session fixtures. |
| [internal/game](../fsnp-server/internal/game) | Game loop, emulator connections, checksums and replay tests. |
| [internal/link](../fsnp-server/internal/link) | Linked games: shared controls or a serial cable between the players' own Amigas. |
| [internal/lobby](../fsnp-server/internal/lobby) | Listener, registry, session API, listing and presence. |
| [launcher/server](../launcher/server) | Spawns and supervises the local server. |
| [launcher/netplay](../launcher/netplay) | Lobby browsing, config application and launcher-side session state. |

The module uses only the Go standard library. The container runs the
binary directly. See [the server development guide](../fsnp-server/README.md#development)
for local builds and tests.

## Rollout

- **Phase one, complete.** Pinned the v3.1.66 command table and added
  source-derived and captured golden tests. Verified the Go game loop
  against real v3.1.66 clients, switched the launcher to the compiled binary
  and removed the Python server. Client bug C1 is mitigated by the server
  write cap, with the emulator source kept as-is.
- **Phase two, complete.** Added the single-port lobby and verified
  multiplayer sessions and port mapping with the container image.
- **Phase three, complete.** Moved game configuration and readiness into
  the lobby session, replaced the IRC flow with the Net Play browser,
  and removed the obsolete Sync Config media limits. The launcher uses
  `Amiga.MAX_*` for its media slots.
- **Phase four, open.** [Rejoin](#rejoin-phase-four) remains a design.
  [Issue #188](https://github.com/pdabel/fs-uae-launcher/issues/188) tracks
  measuring whether the client can process a frame backlog faster than
  real time.
- **Linked Amigas, built.** The lobby can host games with
  [shared controls](#linked-amigas) or a
  [serial cable](#serial-cable-messages), and the launcher hosts and joins
  them. The cable carries *Stunt Car Racer* between two FS-UAE on one computer
  with [our patches](fs-uae-fork.md). Shared controls are tested with simulated
  Amigas only. Neither has been tried between two computers; the
  [plan](netplay-linked-amigas-plan.md#phases) has what is left.

## Risks

- A client built with the renumbered command table is incompatible with
  the pinned v3.1.66 server. Use the pinned codec and the golden tests when
  changing framing or timing.
- FSNP v1 has no rejoin on disconnect. A future design must account for
  how a relaunched emulator catches up.
- The lobby uses plain HTTP. See the
  [lobby browser security notes](netplay-rooms-design.md#security).
- The packaged launcher depends on the bundled server binary. The
  [native build script](../fsbuild/build.sh) fails when it cannot build one.
