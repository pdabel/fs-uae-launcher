# Netplay Lobby Browser

The **Net Play** page in FS-UAE Launcher discovers games on the lobby servers
you add. It can also run its own lobby when you host on **This computer**.
IRC was removed in [PR #164](https://github.com/pdabel/fs-uae-launcher/pull/164).

## Set up and join

1. Open **Settings → Net Play**. Set the name other players should see and
   add the lobby's hostname or `host:port`. The default port is TCP 25101.
2. Open **Net Play** from the launcher navigation rail. The Servers table
   shows whether each lobby is reachable. The Games table shows the title,
   host, players and server for each listed game. Running games remain
   visible without a **Join** action.
3. Select **Join** to take a slot. For an unlisted game, use **Join by ID…**
   with the lobby address and the ID from the host.
4. The launcher applies the host's configuration and looks up the required
   files by checksum. If a disk or ROM is missing, make it available in the
   file database and select **Re-check**. The activity log shows what the
   session is waiting for.
5. FS-UAE starts once all slots are filled and all players are ready for
   the same configuration.

Shared-screen games need FS-UAE 3.1.66. FS-UAE 3.2 numbers its netplay messages
differently, and leaves the game at once. See
[which FS-UAE to use](fs-uae-fork.md#which-fs-uae-to-start-from).

## Host a game

Choose a game or saved configuration, open **Net Play**, and select
**Host game**. Choose an online lobby or **This computer**, and set the
number of players. Games are listed by default. To share a game only with
invited players, clear **List this game** and use **Copy game ID** to give
them the ID and lobby address.

The host is a player too. Host configuration changes are published to the
session and clear readiness for the older version. **End game** ends the
hosted session. Other players use **Leave**.

### This computer

Under **Settings → Net Play**, set **Players reach this computer at** to
an address that the other players can reach, and choose a port if the
default is unsuitable. For internet play, forward that TCP port if the
host is behind a router that needs forwarding. The lobby uses the same
port for its API and games. **Copy address** gives players the address to
add to their server list.

The launcher starts a local `fsnp-server` lobby when you first host. It
watches that lobby over `127.0.0.1` while it runs, without requiring an
entry in your server list. The lobby stays up between games. **Stop
lobby** is available when stopping it would not interrupt an active game.
Closing the launcher stops the local lobby.

If the port is busy, choose a different port or stop the other lobby. If
the executable cannot start, see
[server startup errors](../fsnp-server/README.md#launcher-startup-errors).

## Polling and unresponsive servers

Each lobby has a separate watcher. Browsing begins when the page first
opens and continues while you use other pages. The browser de-duplicates
lobbies that it reaches through more than one address.

| Status | What to expect |
| --- | --- |
| Connecting | The first request is in flight. |
| Online | Listed games appear. Lobbies with presence enabled also show who's online. |
| Can't reach it | The launcher retries with exponential backoff, starting at 2 seconds and capped at 60 seconds. **Retry** requests an immediate check. |
| Doesn't list games | The server did not provide a game listing. Check that it runs a compatible `fsnp-server` in lobby mode. |

The listing poll waits up to 25 seconds for changes. A game you have joined
has its own session watcher, independent of the browser.

## Lobby API

The browser uses `POST /lobby` with `member`, `name` and `since`.
The launcher sends a random per-run member ID so two users with the same
name have separate presence entries. With presence enabled, a member counts
as online during a poll and for up to 35 seconds after the last response.
The local lobby enables presence. A standalone lobby operator can opt in
with `--presence` or `PRESENCE=1`.

The session API handles joining, config application and readiness. Games
created by this launcher's browser use automatic start. An absent
`auto_start` keeps manual start for other clients. An absent `listed`
keeps the game unlisted. See the
[server API reference](../fsnp-server/README.md#api) for request and
response details.

| Component | Responsibility |
| --- | --- |
| [LobbyBrowser and ServerWatcher](../launcher/netplay/lobby_browser.py) | Watch each lobby, merge listings and de-duplicate by lobby ID. |
| [LobbyBrowserPanel](../launcher/netplay/lobby_browser_panel.py) | Render the list and game state and open hosting and joining dialogs. |
| [Netplay and NetplaySession](../launcher/netplay/) | Run the local lobby, manage the session and launch FS-UAE when it starts. |
| [Lobby listing](../fsnp-server/internal/lobby/listing.go) | Track listing revisions and optional presence. |
| [Session state](../fsnp-server/internal/lobby/session.go) | Validate config versions and start once all slots are ready. |

## Linked Amigas

Some games join two or three Amigas, each with its own screen. The launcher
can link them through a lobby, with one FS-UAE for each player.

**The game must have a link of its own.** There are two kinds:

| Type | For | Players |
| --- | --- | --- |
| Linked Amigas: null-modem cable | Old games with a null-modem or serial link between two Amigas, such as *Stunt Car Racer* | 2 |
| Linked Amigas: shared controls | Games made for it: [Nitro 2027's serial version](netplay-linked-amigas-plan.md#what-is-known) | 2 or 3 |

**Some null-modem games need a fixed FS-UAE.** FS-UAE 3.1.66 and 3.2.35 on
PCs lose everything that a game receives in 9-bit serial mode.
*Stunt Car Racer* uses it, so every player needs
[a patched FS-UAE](fs-uae-fork.md). The launcher cannot work around this, but
the activity log says so when it happens. 8-bit games are not affected.

**To link *Stunt Car Racer*:** one player chooses *Computer Link* in the game,
and the other does so a few seconds later. If both choose it at the same
moment, both may end up on the screen for one player. Once it says *Link
complete*, one of them is asked for the drivers' names. Enter two, then choose
*Continue*.

A null-modem game waits for the other Amiga as it would with a real cable, so
it may run slower the longer the ping is. Games that check the cable's
handshake lines (CTS, DSR or CD) do not link, because FS-UAE always reads them
as off.

### Set up

**Settings → Net Play → Link Amigas by serial port** is on by default. There
is no address, port or serial device to set: the launcher joins FS-UAE's
serial port to the lobby that the game is on. Turned off, the launcher
neither offers to host these games nor joins them.

The lobby must run an `fsnp-server` that has this type of game. An older one
refuses to host it, and the activity log says so. In a source checkout,
`make -C fsnp-server` builds the one that **This computer** uses.

### Play

1. The host loads the game and selects **Net Play → Link Amigas…**. It opens
   the same dialog as **Host game**, with the null-modem cable chosen as
   **Type**. For a game made for shared controls, choose that instead.
2. The others select **Join**. The Games table marks the game as *linked
   Amigas*. **Join by ID…** works too.
3. FS-UAE starts for everyone once all are ready, as in other games.
4. Every player turns the link on in the game's own menu. With shared
   controls the activity log then says *Amigas linked*, with the ping and how
   many pictures late the controls are used. With a null-modem cable it says
   when the cable is plugged into both Amigas, which is before the game uses
   it.

Each player uses joystick port 1 of their own Amiga. While a linked game
runs, the configuration's own [Serial Port](architecture.md#serial-port) is
replaced. That option links two computers without a lobby.

| Activity log | What to do |
| --- | --- |
| This lobby is too old for linked Amigas | Update the lobby's `fsnp-server`. |
| This lobby does not have that kind of link | The same: it is from before the null-modem cable. |
| This FS-UAE has a bug that loses everything | Use [a patched FS-UAE](fs-uae-fork.md). |
| The other Amiga has been unplugged | The other player has quit FS-UAE or lost the connection. The link comes back with the connection; the game may have to link again. |
| It links separate Amigas, and that is turned off | Turn on the setting above. |
| Nothing after the game starts | Turn on the link in the game's menu, on every Amiga. |
| The game is waiting for the network | A connection got slower or uneven. Linking again in the game measures it again. |

### Between launcher and lobby

The listing and the session snapshot carry `link`, the kind of link the
game uses. They omit it for Net Play games. The server design has
[how it works](netplay-go-server-design.md#linked-amigas).

- To join, a launcher sends the `link` it can run. One that does not know
  linked games still lists them and offers **Join**, but the lobby refuses it
  with `409`.
- A lobby from before linked games refuses `link` with `400 unknown field`.
  The launcher then says that the lobby is too old. It must not try again
  without the field, as it does for `listed`, or it would host a Net Play game.
- A launcher reads the game's snapshot before it joins, since a player who
  joins by ID cannot know its type.

## Security

A listed game is visible to anyone who can reach its lobby, and anyone
with access to the lobby can claim a free slot in a listed game. An
unlisted game is omitted from listings. Treat its game ID as something
to share only with intended participants. Players who can access the
session can retrieve its config and game password.

To connect to a linked game's link takes a slot's player token, so being
able to see the game is not enough to read or send what the Amigas say. The
connection is not encrypted.

The launcher sends the configured netplay name and per-run member ID to
each watched lobby. A presence-enabled server can display the name to
other browsers. Netplay lobby traffic uses plain HTTP. The launcher
renders lobby names, player names and game titles as plain text.

## Rollout

The lobby browser, presence, local hosting and automatic start are
implemented. The [Go design](netplay-go-server-design.md#rollout) tracks
server rollout and the separate rejoin work. [Linked Amigas](#linked-amigas)
can be hosted and joined, but have not been played in FS-UAE through the
launcher yet; see [the plan](netplay-linked-amigas-plan.md#phases).

## Follow-ups pending feedback

- Flag a server in settings after a sustained period of failed requests.
- Consider a cancellable countdown after everyone becomes ready.
- Explore showing whether a player has the necessary files before joining
  without exposing the session's config in a listing.
