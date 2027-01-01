package lobby

import (
	"bytes"
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/pdabel/fs-uae-launcher/fsnp-server/internal/fsnp"
	"github.com/pdabel/fs-uae-launcher/fsnp-server/internal/link"
)

// linkedGame is a linked game that has been created, and its players' tokens
// by slot.
type linkedGame struct {
	Created
	tokens []string
}

// newLinkedGame creates one and lets the others join, without starting it.
func (h *harness) newLinkedGame(players int) linkedGame {
	h.t.Helper()
	return h.newGameLinkedBy(link.KindControls, players)
}

func (h *harness) newGameLinkedBy(kind link.Kind, players int) linkedGame {
	h.t.Helper()
	var c Created
	h.mustCall(http.StatusCreated, "POST", "/game", "", CreateRequest{
		Players: players, Tag: "HST", Keys: testKeys, Listed: true, AutoStart: true,
		Link: kind,
	}, &c)
	g := linkedGame{Created: c, tokens: []string{c.PlayerToken}}
	for range players - 1 {
		var j joined
		h.mustCall(http.StatusCreated, "POST", "/game/"+c.ID+"/players", "",
			joinRequest{Tag: "PL", Link: kind}, &j)
		g.tokens = append(g.tokens, j.PlayerToken)
	}
	return g
}

// startLinked gets everyone ready, which starts the game.
func (h *harness) startLinked(g linkedGame) {
	h.t.Helper()
	set := h.putConfig(g.Created, testConfig)
	for slot, token := range g.tokens {
		report := ReadyRequest{ConfigVersion: set.ConfigVersion, Hash: set.Hash}
		if status := h.ready(g.ID, slot, token, report); status != http.StatusNoContent {
			h.t.Fatalf("slot %d ready: status %d", slot, status)
		}
	}
	wantState(h.t, h.snapshot(g.ID), StateRunning)
}

// plugIn sends a link handshake and returns the server's answer.
func (h *harness) plugIn(hs link.Handshake) (*client, byte) {
	h.t.Helper()
	c := h.dial()
	c.write(hs.Encode())
	return c, c.read(1)[0]
}

func (h *harness) plugInOK(g linkedGame, slot int) *client {
	h.t.Helper()
	c, answer := h.plugIn(link.Handshake{Slot: slot, GameID: g.ID, Token: g.tokens[slot]})
	if answer != link.AnswerAccepted {
		h.t.Fatalf("slot %d: answer %d, want accepted", slot, answer)
	}
	return c
}

func (c *client) read(size int) []byte {
	c.t.Helper()
	_ = c.nc.SetReadDeadline(time.Now().Add(5 * time.Second))
	b := make([]byte, size)
	if _, err := io.ReadFull(c.nc, b); err != nil {
		c.t.Fatalf("read: %v", err)
	}
	return b
}

// nextLinkMessage answers pings until something else arrives. The types and
// sizes are those of the design doc.
func (c *client) nextLinkMessage() []byte {
	c.t.Helper()
	sizes := map[byte]int{0x81: 3, 0x82: 2, 0x83: 2, 0x84: 5, 0x85: 1, 0x86: 3, 0x87: 1, 0x88: 1}
	for {
		kind := c.read(1)[0]
		size, known := sizes[kind]
		if !known {
			c.t.Fatalf("unknown link message 0x%02x", kind)
		}
		data := c.read(size)
		if kind != 0x86 {
			return append([]byte{kind}, data...)
		}
		c.write([]byte{0x06, data[0]})
	}
}

// waitLinkEnd reads until the server closes the connection.
func (c *client) waitLinkEnd() {
	c.t.Helper()
	_ = c.nc.SetReadDeadline(time.Now().Add(5 * time.Second))
	if _, err := io.Copy(io.Discard, c.nc); err != nil && strings.Contains(err.Error(), "timeout") {
		c.t.Fatal("the connection was not closed")
	}
}

// TestLinkedGame walks one from create to controls, and to its end.
func TestLinkedGame(t *testing.T) {
	h := startLobby(t, Config{})
	g := h.newLinkedGame(2)
	if s := h.snapshot(g.ID); s.Link != link.KindControls {
		t.Errorf("snapshot has link %q", s.Link)
	}
	var listing Listing
	h.mustCall(http.StatusOK, "POST", "/lobby", "", ListingRequest{}, &listing)
	if len(listing.Games) != 1 || listing.Games[0].Link != link.KindControls {
		t.Errorf("listing %+v", listing.Games)
	}

	h.startLinked(g)
	players := []*client{h.plugInOK(g, 0), h.plugInOK(g, 1)}
	for _, p := range players {
		p.write([]byte{0x01}) // look
	}
	// Neither is linked until both have answered five pings.
	for range 5 {
		for _, p := range players {
			ping := p.read(4)
			if ping[0] != 0x86 {
				t.Fatalf("got % x, want a ping", ping)
			}
			p.write([]byte{0x06, ping[1]})
		}
	}
	var round byte
	for slot, p := range players {
		m := append(p.nextLinkMessage(), p.nextLinkMessage()...)
		if len(m) != 10 || m[0] != 0x81 || int(m[2]) != slot || m[3] != 2 || m[4] != 0x84 {
			t.Fatalf("slot %d got % x, want linked and late", slot, m)
		}
		round = m[1]
	}
	players[1].write([]byte{0x03, round, 0x42})
	if m := players[0].nextLinkMessage(); !bytes.Equal(m, []byte{0x82, 1, 0x42}) {
		t.Fatalf("got % x, want slot 1's controls", m)
	}

	h.mustCall(http.StatusNoContent, "DELETE", "/game/"+g.ID, g.HostToken, nil, nil)
	for _, p := range players {
		p.waitLinkEnd()
	}
	h.waitLen(0)
}

// TestSerialCableGame walks one from create to bytes in both directions.
func TestSerialCableGame(t *testing.T) {
	h := startLobby(t, Config{})
	g := h.newGameLinkedBy(link.KindSerial, 2)
	if s := h.snapshot(g.ID); s.Link != link.KindSerial {
		t.Errorf("snapshot has link %q", s.Link)
	}
	h.startLinked(g)
	players := []*client{h.plugInOK(g, 0), h.plugInOK(g, 1)}
	for slot, p := range players {
		if m := p.nextLinkMessage(); !bytes.Equal(m, []byte{0x88, 1}) {
			t.Fatalf("slot %d got % x, want plugged in", slot, m)
		}
	}
	for slot, p := range players {
		carried := []byte{0xa8, 0x00, byte(slot)}
		p.write(append([]byte{0x07, 3}, carried...))
		other := players[1-slot]
		if m := other.nextLinkMessage(); !bytes.Equal(m, []byte{0x87, 3}) {
			t.Fatalf("slot %d got % x, want three bytes", 1-slot, m)
		}
		if got := other.read(3); !bytes.Equal(got, carried) {
			t.Fatalf("slot %d got % x, want % x", 1-slot, got, carried)
		}
	}
	h.mustCall(http.StatusNoContent, "DELETE", "/game/"+g.ID, g.HostToken, nil, nil)
	for _, p := range players {
		p.waitLinkEnd()
	}
	h.waitLen(0)
}

func TestAnEmulatorCannotReachALinkedGame(t *testing.T) {
	h := startLobby(t, Config{})
	g := h.newLinkedGame(2)
	h.startLinked(g)
	h.join(g.Password, "EMU").waitError(fsnp.ErrWrongPassword)
	h.plugInOK(g, 0) // the game itself is unharmed
}

func TestLinkRefusals(t *testing.T) {
	h := startLobby(t, Config{})
	g := h.newLinkedGame(2)
	waiting := h.newLinkedGame(2) // never starts
	h.startLinked(g)

	fsnpGame := h.newSession(1, "")
	set := h.putConfig(fsnpGame, testConfig)
	h.ready(fsnpGame.ID, 0, fsnpGame.PlayerToken,
		ReadyRequest{ConfigVersion: set.ConfigVersion, Hash: set.Hash})
	h.mustCall(http.StatusOK, "POST", "/game/"+fsnpGame.ID+"/start", fsnpGame.HostToken, nil, nil)

	noGame := "00000000-0000-4000-8000-000000000000"
	noToken := strings.Repeat("0", 32)
	for name, hs := range map[string]link.Handshake{
		"wrong token":          {Slot: 0, GameID: g.ID, Token: noToken},
		"another slot's token": {Slot: 0, GameID: g.ID, Token: g.tokens[1]},
		"the host's token":     {Slot: 0, GameID: g.ID, Token: g.HostToken},
		"no such slot":         {Slot: 2, GameID: g.ID, Token: g.tokens[1]},
		"slot 255":             {Slot: 255, GameID: g.ID, Token: g.tokens[1]},
		"no such game":         {Slot: 0, GameID: noGame, Token: g.tokens[0]},
		"not started":          {Slot: 0, GameID: waiting.ID, Token: waiting.tokens[0]},
		"an FSNP game":         {Slot: 0, GameID: fsnpGame.ID, Token: fsnpGame.PlayerToken},
	} {
		t.Run(name, func(t *testing.T) {
			c, answer := h.plugIn(hs)
			if answer != link.AnswerRefused {
				t.Errorf("answer %d, want refused", answer)
			}
			c.waitLinkEnd()
		})
	}

	t.Run("another version", func(t *testing.T) {
		c := h.dial()
		c.write([]byte("FSLK\x02"))
		if answer := c.read(1)[0]; answer != link.AnswerUnsupported {
			t.Errorf("answer %d, want unsupported", answer)
		}
		c.waitLinkEnd()
	})
}

func TestCreateLinkValidation(t *testing.T) {
	h := startLobby(t, Config{})
	for _, test := range []struct {
		kind    link.Kind
		players int
		want    int
	}{
		{"controls", 1, http.StatusBadRequest},
		{"controls", 2, http.StatusCreated},
		{"controls", 3, http.StatusCreated},
		{"controls", 4, http.StatusBadRequest},
		{"serial", 1, http.StatusBadRequest},
		{"serial", 2, http.StatusCreated},
		{"serial", 3, http.StatusBadRequest}, // a cable has two ends
		{"midi", 2, http.StatusBadRequest},
		{"Controls", 2, http.StatusBadRequest},
		{"", 4, http.StatusCreated}, // an FSNP game, with its own limit
	} {
		req := CreateRequest{Players: test.players, Keys: testKeys, Link: test.kind}
		if got := h.call("POST", "/game", "", req, nil); got != test.want {
			t.Errorf("link %q for %d: status %d, want %d", test.kind, test.players, got, test.want)
		}
	}
}

func TestJoiningALinkedGameNeedsItsKind(t *testing.T) {
	h := startLobby(t, Config{})
	var c Created
	h.mustCall(http.StatusCreated, "POST", "/game", "",
		CreateRequest{Players: 2, Keys: testKeys, Link: link.KindControls}, &c)
	path := "/game/" + c.ID + "/players"
	// As a launcher from before linked games joins, and one with another kind.
	h.mustCall(http.StatusConflict, "POST", path, "", map[string]string{"tag": "OLD"}, nil)
	h.mustCall(http.StatusConflict, "POST", path, "", map[string]string{"tag": "PL2", "link": "serial"}, nil)
	if s := h.snapshot(c.ID); s.Slots[1].Status != SlotEmpty {
		t.Fatalf("a refused launcher has slot 1: %+v", s.Slots[1])
	}
	h.mustCall(http.StatusCreated, "POST", path, "", map[string]string{"tag": "PL2", "link": "controls"}, nil)
}

// TestGamesWithoutALinkAreAsBefore uses the JSON that launchers from before
// linked games send, and looks for anything new in what they get.
func TestGamesWithoutALinkAreAsBefore(t *testing.T) {
	h := startLobby(t, Config{})
	var c Created
	h.mustCall(http.StatusCreated, "POST", "/game", "",
		map[string]any{"players": 3, "password": "", "tag": "HST", "keys": testKeys, "listed": true}, &c)
	h.mustCall(http.StatusCreated, "POST", "/game/"+c.ID+"/players", "", map[string]string{"tag": "PL2"}, nil)
	// A launcher that can run links may say so when it joins any game.
	h.mustCall(http.StatusCreated, "POST", "/game/"+c.ID+"/players", "",
		map[string]string{"tag": "PL3", "link": "controls"}, nil)

	var snapshot, listing json.RawMessage
	h.mustCall(http.StatusOK, "GET", "/game/"+c.ID, "", nil, &snapshot)
	h.mustCall(http.StatusOK, "POST", "/lobby", "", map[string]string{}, &listing)
	for _, body := range []json.RawMessage{snapshot, listing} {
		if strings.Contains(string(body), `"link"`) {
			t.Errorf("an FSNP game has a link: %s", body)
		}
	}
}

func TestLinkLaunchTimeoutReaps(t *testing.T) {
	after := make(chan time.Time)
	h := startLobby(t, Config{Clock: stillClock{after: after}})
	g := h.newLinkedGame(2)
	h.startLinked(g)
	alone := h.plugInOK(g, 0)
	close(after)
	alone.waitLinkEnd()
	h.waitLen(0)
}

func TestShutdownClosesLinks(t *testing.T) {
	h := startLobby(t, Config{})
	g := h.newLinkedGame(2)
	h.startLinked(g)
	players := []*client{h.plugInOK(g, 0), h.plugInOK(g, 1)}
	if err := h.stop(); err != nil {
		t.Fatalf("Serve returned %v", err)
	}
	for _, p := range players {
		p.waitLinkEnd()
	}
}

// TestAFloodedLinkDoesNotHoldUpTheLobby has one player send without pause
// and read nothing.
func TestAFloodedLinkDoesNotHoldUpTheLobby(t *testing.T) {
	h := startLobby(t, Config{})
	g := h.newLinkedGame(2)
	h.startLinked(g)
	h.plugInOK(g, 0)
	flooder := h.plugInOK(g, 1)
	flood := bytes.Repeat([]byte{0x01, 0x02}, 1<<15) // look, stop looking
	go func() {
		for {
			if _, err := flooder.nc.Write(flood); err != nil {
				return
			}
		}
	}()
	start := time.Now()
	for range 20 {
		h.snapshot(g.ID)
		h.newSession(2, "")
	}
	if elapsed := time.Since(start); elapsed > 2*time.Second {
		t.Errorf("40 calls took %v", elapsed)
	}
}

func TestTokensAreNotLogged(t *testing.T) {
	var mu sync.Mutex
	var log bytes.Buffer
	h := startLobby(t, Config{Logger: slog.New(slog.NewTextHandler(
		writerFunc(func(p []byte) (int, error) {
			mu.Lock()
			defer mu.Unlock()
			return log.Write(p)
		}), &slog.HandlerOptions{Level: slog.LevelDebug}))})
	g := h.newLinkedGame(2)
	h.startLinked(g)
	h.plugInOK(g, 0)
	wrong := strings.Repeat("f", 32)
	h.plugIn(link.Handshake{Slot: 1, GameID: g.ID, Token: wrong})
	_ = h.stop()

	mu.Lock()
	defer mu.Unlock()
	if !strings.Contains(log.String(), "link refused") {
		t.Fatal("the refusal is not in the log")
	}
	for _, token := range append([]string{g.HostToken, wrong}, g.tokens...) {
		if strings.Contains(log.String(), token) {
			t.Error("the log has a token")
		}
	}
}

type writerFunc func([]byte) (int, error)

func (f writerFunc) Write(p []byte) (int, error) { return f(p) }
