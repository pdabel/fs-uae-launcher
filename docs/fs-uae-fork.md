# A patched FS-UAE

The launcher works with the released FS-UAE 3.1.66. Linking Amigas by a
null-modem cable needs fixes in FS-UAE itself for games that use 9-bit serial,
such as *Stunt Car Racer*. This page has the patches, how to build an FS-UAE
with them, and how to keep them in a fork.

Every player of such a game needs a patched FS-UAE. Shared-screen Net Play and
8-bit serial games work without it.

## The patches

They are in [fs-uae-patches](fs-uae-patches), each with its reason at the top.

| Patch | File in FS-UAE | Why | Needed |
| --- | --- | --- | --- |
| [0001](fs-uae-patches/0001-read-serial-bytes-as-unsigned.patch) | `src/od-fs/parser.cpp` | Without it a 9-bit game receives nothing | For 9-bit games |
| [0002](fs-uae-patches/0002-send-serial-bytes-at-once.patch) | `src/support/socket.cpp` | Each serial byte may wait about 40 ms. On Linux the launcher gets round it | For Windows and macOS |
| [0003](fs-uae-patches/0003-report-version-3.1.66.patch) | `configure.ac` | A build from git says that it is 0.0.0, and the server then refuses it in a Net Play game with a released 3.1.66 | For Net Play |
| [0004](fs-uae-patches/0004-give-serial-words-their-full-length.patch) | `src/od-win32/serial_win32.cpp` | Words left too early and at odd intervals, and *Stunt Car Racer* then stopped in the middle of most of its packets | For a link that does not get stuck |
| [0005](fs-uae-patches/0005-write-runs-of-serial-bytes-whole.patch) | `src/od-fs/parser.cpp`, `src/od-win32/parser.h`, `src/od-win32/serial_win32.cpp` | A packet sent across two pictures left with a hole of up to 20 ms in it | For a link that does not get stuck. Needs 0004 |

All five apply to `v3.1.66` and to the `fs-uae-3.1` branch, in this order. All but
0003 also apply to `v3.2.35`.

With only the first three *Stunt Car Racer* links and can race, but now and then one Amiga
misses the other's last answer and both wait for ever. 0004 and 0005 cost a
little time: a packet leaves once it is complete, not byte by byte.

## Which FS-UAE to start from

Use the **`fs-uae-3.1`** branch. It is v3.1.66 and three small fixes (at
`5c3fab92`, 2026-11-20).

| Version | Linked Amigas | Shared-screen Net Play |
| --- | --- | --- |
| `v3.1.66`, `fs-uae-3.1` | With the patches | Works |
| `v3.2.35`, which Ubuntu 26.04 packages | With all but 0003. Only 0001 was tried | **Does not work.** `fd6fa365` renumbered the messages, so it leaves with `received unknown (ext) message 22` |
| `main` (version 5) | Not tried. It has its own fix for the 9-bit bug | Not possible: it has no netplay code |

The server speaks v3.1.66's numbers, and [cannot tell the two
apart](netplay-go-server-design.md#the-wire-contract). To base the fork on
3.2.35 later, revert `fd6fa365` in it first.

## Build it on Linux

These steps were run on Ubuntu 26.04, x86-64, with GCC 15. Other systems have
not been tried.

1. Install what the build needs:

   ```sh
   sudo apt install build-essential git zip bison flex autoconf automake \
     libtool gettext pkgconf libsdl2-dev libopenal-dev libpng-dev \
     libglib2.0-dev libgl-dev libglu1-mesa-dev zlib1g-dev libx11-dev \
     libxi-dev libxtst-dev libmpeg2-4-dev
   ```

2. Get the source beside the launcher's own folder. With the folder named
   `fs-uae`, a launcher that runs from source finds the build by itself:

   ```sh
   cd ~     # the folder that has fs-uae-launcher in it
   git clone https://github.com/FrodeSolheim/fs-uae.git
   cd fs-uae
   git switch -c launcher-3.1 --no-track origin/fs-uae-3.1
   ```

3. Apply the patches, and commit them one at a time so that each can be sent
   upstream or dropped by itself:

   ```sh
   for patch in ../fs-uae-launcher/docs/fs-uae-patches/*.patch; do
     git apply --index "$patch"
     git commit -m "$(sed '/^diff --git/,$d' "$patch")"
   done
   ```

4. Build:

   ```sh
   ./bootstrap && ./configure && make -j"$(nproc)"
   ./fs-uae --version     # 3.1.66
   ```

## Make the launcher use it

| Launcher | What to do |
| --- | --- |
| Run from source | Nothing, if the folders are beside each other as above. `../fs-uae/fs-uae` is the first place it looks |
| Installed | Copy `fs-uae`, `fs-uae-device-helper` and `fs-uae.dat` into `System/FS-UAE/Linux/x86-64` in the FS-UAE folder, over the ones there. **Keep a copy of the old ones first** |

A copied build uses the system's libraries, so that computer needs SDL2, OpenAL,
GLib, libpng and libmpeg2 installed. Installing a new FS-UAE in the same place
replaces it.

The launcher's log says which one it started, after `using fs-uae executable`.

## Check that it works

- **9-bit serial:** host a game with **Link Amigas…** and turn the link on in the
  game. The unpatched FS-UAE writes `9-bit serial emulation sync lost, FFFFFFA8
  != A8` to `fs-uae.log.txt`, and the activity log says that it has the bug. With
  the patch neither appears.
- **Whole packets:** `fs-uae.log.txt` has `SERIAL: runs of bytes are written
  whole`, and the launcher's log says `FS-UAE sends packets whole: True`.
- **Net Play:** play against a released 3.1.66. If the server's log says
  `emulator version mismatch`, patch 0003 is missing.

What has been tested, with two emulators on one computer running Linux, and a
build of `fs-uae-3.1` with all five patches:

- *Stunt Car Racer* linked 10 times out of 10 from a fresh start, through a real
  `fsnp-server` and with the **Serial Port** option.
- It stayed in step for 138 menu choices in a row, and for 42 to 55 at each
  ping of 30, 60 and 100 ms.
- Its races start together and show the same time on both screens, up to a ping
  of 100 ms. Nobody has driven a race to the end.
- A build without patches stays at "Linking", and the activity log says why.
- A 9-bit test program lost no packet at pings of 1, 38 and 75 ms.

Two builds with only the first three patches played a shared-screen Net Play game
in step for 14 seconds. Not tested: two computers, a patched build against a
released 3.1.66, a game with shared controls on a build with 0005, a physical
serial cable, Windows and macOS.

## Keep it as a fork

1. Fork [FrodeSolheim/fs-uae](https://github.com/FrodeSolheim/fs-uae) on GitHub,
   with all its branches, not only `main`.
2. In the folder from above, point `origin` at the fork and keep the original as
   `upstream`. `YOUR-NAME` is your GitHub account:

   ```sh
   git remote rename origin upstream
   git remote add origin https://github.com/YOUR-NAME/fs-uae.git
   git push -u origin launcher-3.1
   ```

3. To take in upstream's later fixes:

   ```sh
   git fetch upstream
   git merge upstream/fs-uae-3.1
   ```

On another computer, clone the fork instead and go straight to the build.

- **Keep the version at three numbers.** `configure.ac` reads `3.1.66.1` as
  3.66.1. Change it only when the fork must no longer play with 3.1.66.
- **Do not renumber netplay messages** without a new protocol version, as 3.2
  did. The server needs the same change first.
- **FS-UAE is under the GPL, version 2.** Whoever gets a build from you must be
  able to get its source, which a public fork provides.
- Once the fork exists, its commits are the patches. Keep this folder in step, or
  replace it with a link to the fork.

### What the fork could do next

None of these has been started.

| Change | Gain |
| --- | --- |
| Fix [client bug C1](netplay-go-server-design.md#client-bugs-that-constrain-the-server) in `netplay.c`, one word | Net Play no longer drops a player when a message is split on the way. The server works around it now |
| Report CTS, DSR and CD as on for a TCP serial port | Null-modem games that check the cable's handshake lines could link |
| Let a player who lost the connection [come back](netplay-go-server-design.md#rejoin-phase-four) | A dropped connection no longer ends a Net Play game |
