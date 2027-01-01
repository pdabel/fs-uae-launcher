// Package link carries what two or three Amigas say to each other in a
// linked game, where each player runs their own FS-UAE. It is the server's
// end of both kinds of link: shared controls, one byte per player per picture,
// passed on to the others at once and used by every Amiga the same number of
// pictures late; and a serial cable between two Amigas, whose bytes are passed
// on as they come. The bytes themselves mean nothing to it.
//
// The messages and the reasons for them are in "Linked Amigas" in
// docs/netplay-go-server-design.md. FSNP is not involved.
package link

import (
	"context"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"math"
	"net"
	"os"
	"time"

	"github.com/pdabel/fs-uae-launcher/fsnp-server/internal/game"
)

// Kind is a kind of link, as "link" in the lobby's API names it.
type Kind string

const (
	KindControls Kind = "controls" // shared controls, for games made for it
	KindSerial   Kind = "serial"   // a null-modem cable, for old games
)

// Players returns how few and how many players a kind of link can join, and
// false if there is no such kind. Shared controls are limited by the three
// bytes of an answer to the Amiga, and a cable has two ends.
func (k Kind) Players() (fewest, most int, known bool) {
	switch k {
	case KindControls:
		return 2, 3, true
	case KindSerial:
		return 2, 2, true
	}
	return 0, 0, false
}

// pingInterval is a variable so tests can shorten it.
var pingInterval = 250 * time.Millisecond

const (
	// emptyTimeout is how long a link that everyone has left waits for one
	// of them to come back.
	emptyTimeout = 30 * time.Second

	eventQueueDepth = 256
)

// ErrLaunchTimeout is returned by Run when the players never were all
// connected.
var ErrLaunchTimeout = errors.New("link: not all players connected before the launch timeout")

// Config describes one link.
type Config struct {
	Kind          Kind
	Players       int
	LaunchTimeout time.Duration // give up if not all players have connected by then; 0 = never
	Clock         game.Clock    // nil = game.RealClock
	Logger        *slog.Logger  // nil = slog.Default()
}

// Link is one linked game. Construct it with New, then Run it, and give it
// connections with Handle.
type Link struct {
	cfg   Config
	clock game.Clock
	log   *slog.Logger

	silenceTimeout time.Duration // a field so that tests can shorten it

	events chan event
	done   chan struct{}

	// Everything below is owned by the Run goroutine.
	seats       []seat // by slot
	round       byte   // the latest round's number; wraps
	launched    bool   // all players have been connected at once
	emptySignal <-chan time.Time
}

// seat is one player's place in the game.
type seat struct {
	c        *conn // nil while nobody is connected
	looking  bool  // for a round
	playing  bool  // in the latest round
	pictures uint32

	pings      roundTrips
	pingNumber byte
	pingSentAt time.Time // zero while no answer is due
}

type eventKind int

const (
	eventJoin eventKind = iota
	eventMessage
	eventGone
)

type event struct {
	kind     eventKind
	c        *conn
	slot     int           // eventJoin
	accepted chan struct{} // eventJoin; closed once the connection has its seat
	message  message       // eventMessage
}

// New creates a link that is not running yet.
func New(cfg Config) (*Link, error) {
	fewest, most, known := cfg.Kind.Players()
	if !known {
		return nil, fmt.Errorf("link: unknown kind %q", cfg.Kind)
	}
	if cfg.Players < fewest || cfg.Players > most {
		return nil, fmt.Errorf("link: players must be %d..%d, got %d", fewest, most, cfg.Players)
	}
	if cfg.Clock == nil {
		cfg.Clock = game.RealClock{}
	}
	if cfg.Logger == nil {
		cfg.Logger = slog.Default()
	}
	return &Link{
		cfg:            cfg,
		clock:          cfg.Clock,
		log:            cfg.Logger,
		silenceTimeout: defaultSilenceTimeout,

		events: make(chan event, eventQueueDepth),
		done:   make(chan struct{}),
		seats:  make([]seat, cfg.Players),
	}, nil
}

// Run owns the link until it ends, and closes every connection as it does.
// It returns nil when ctx was cancelled or everyone has left, and
// ErrLaunchTimeout.
func (l *Link) Run(ctx context.Context) error {
	defer l.shutdown()

	var launchTimeout <-chan time.Time
	if l.cfg.LaunchTimeout > 0 {
		launchTimeout = l.clock.After(l.cfg.LaunchTimeout)
	}
	pingTicker := l.clock.NewTicker(pingInterval)
	defer pingTicker.Stop()

	for {
		select {
		case <-ctx.Done():
			return nil
		case <-launchTimeout:
			if !l.launched {
				return ErrLaunchTimeout
			}
			launchTimeout = nil
		case <-l.emptySignal:
			l.log.Info("everyone has left the link")
			return nil
		case <-pingTicker.C():
			l.ping()
		case ev := <-l.events:
			l.handle(ev)
		}
	}
}

// shutdown closes every connection, which its launcher takes as all the
// others having left.
func (l *Link) shutdown() {
	close(l.done)
	for slot := range l.seats {
		if c := l.seats[slot].c; c != nil {
			l.seats[slot].c = nil
			close(c.out)
			_ = c.nc.Close()
		}
	}
}

// post gives the Run goroutine an event, or reports false if the link has
// ended.
func (l *Link) post(ev event) bool {
	select {
	case l.events <- ev:
		return true
	case <-l.done:
		return false
	}
}

// Handle plugs a connection into slot, which must be one of the game's and
// proved to be the caller's: the lobby has read the handshake and checked its
// token. It answers the handshake and blocks for the life of the connection.
func (l *Link) Handle(nc net.Conn, slot int) {
	if tcp, ok := nc.(*net.TCPConn); ok {
		_ = tcp.SetNoDelay(true)
	}
	defer nc.Close()
	c := newConn(nc)
	accepted := make(chan struct{})
	if !l.post(event{kind: eventJoin, c: c, slot: slot, accepted: accepted}) {
		Refuse(nc, AnswerRefused)
		return
	}
	select {
	case <-accepted:
	case <-l.done:
		select {
		case <-accepted: // just before the end, so shutdown has closed it
		default:
			Refuse(nc, AnswerRefused)
		}
		return
	}

	log := l.log.With("slot", slot, "addr", nc.RemoteAddr().String())
	log.Info("player connected to link")
	connectedAt := time.Now()
	written := make(chan struct{})
	go func() {
		defer close(written)
		c.writeLoop()
	}()
	err := c.readLoop(l)
	_ = nc.Close() // ends a write in progress
	<-written
	log.Info("player disconnected from link", "reason", disconnectReason(err),
		"connected_s", int(time.Since(connectedAt).Seconds()),
		"bytes_in", c.received.Load(), "bytes_out", c.sent.Load())
}

// disconnectReason says why a connection ended, for the log.
func disconnectReason(err error) string {
	switch {
	case err == nil || errors.Is(err, net.ErrClosed):
		return "closed by the server"
	case errors.Is(err, io.EOF):
		return "closed by the player"
	case errors.Is(err, os.ErrDeadlineExceeded):
		return "silent"
	}
	return err.Error()
}

// Refuse answers a handshake with anything but AnswerAccepted and closes the
// connection.
func Refuse(nc net.Conn, answer byte) {
	_ = nc.SetWriteDeadline(time.Now().Add(writeTimeout))
	_, _ = nc.Write([]byte{answer})
	_ = nc.Close()
}

func (l *Link) handle(ev event) {
	if ev.kind == eventJoin {
		l.join(ev.c, ev.slot)
		close(ev.accepted)
		return
	}
	slot := l.slotOf(ev.c)
	if slot < 0 {
		return // it was replaced or dropped, and these are its last events
	}
	if ev.kind == eventGone {
		l.disconnect(slot)
		return
	}
	l.receive(slot, ev.message)
}

func (l *Link) slotOf(c *conn) int {
	for slot := range l.seats {
		if l.seats[slot].c == c {
			return slot
		}
	}
	return -1
}

func (l *Link) join(c *conn, slot int) {
	if l.seats[slot].c != nil {
		l.log.Info("connection to link replaced", "slot", slot)
		l.disconnect(slot)
	}
	l.seats[slot] = seat{c: c}
	l.emptySignal = nil
	l.send(slot, []byte{AnswerAccepted})
	connected := 0
	for other := range l.seats {
		if l.seats[other].c != nil {
			connected++
		}
	}
	if connected < len(l.seats) {
		return
	}
	if !l.launched {
		l.launched = true
		l.log.Info("all players connected to link")
	}
	if l.cfg.Kind == KindSerial {
		for end := range l.seats {
			l.sendCable(end, true)
		}
	}
}

// sendCable tells one end of a serial cable whether the other is plugged in.
func (l *Link) sendCable(slot int, pluggedIn bool) {
	state := byte(0)
	if pluggedIn {
		state = 1
	}
	l.send(slot, []byte{byte(msgCable), state})
}

// disconnect empties a seat, telling the others if its player was in the
// round.
func (l *Link) disconnect(slot int) {
	c := l.seats[slot].c
	if c == nil {
		return
	}
	l.seats[slot].c = nil
	close(c.out)
	_ = c.nc.Close()
	l.leaveRound(slot)
	l.seats[slot] = seat{}

	connected := false
	for other := range l.seats {
		if l.seats[other].c != nil {
			connected = true
			if l.cfg.Kind == KindSerial {
				l.sendCable(other, false)
			}
		}
	}
	if connected {
		return
	}
	// Before all have been connected the launch timeout decides instead.
	if l.launched {
		l.emptySignal = l.clock.After(emptyTimeout)
	}
}

// send queues bytes for one player, and drops one whose queue is full: it
// has fallen seconds behind, and waiting for it would hold up the others.
// Closing the connection makes its reader report it gone. Emptying its seat
// here instead could tell the others that it left in the middle of telling
// them something else, such as that they are linked.
func (l *Link) send(slot int, b []byte) {
	c := l.seats[slot].c
	if c == nil || c.tooSlow {
		return
	}
	select {
	case c.out <- b:
	default:
		l.log.Warn("player too slow for link, dropping", "slot", slot)
		c.tooSlow = true
		_ = c.nc.Close()
	}
}

// tellOthers sends to everyone in the round but one player, or to everyone
// if except is -1.
func (l *Link) tellOthers(except int, b []byte) {
	for slot := range l.seats {
		if slot != except && l.seats[slot].playing {
			l.send(slot, b)
		}
	}
}

func (l *Link) receive(slot int, m message) {
	s := &l.seats[slot]
	switch m.kind {
	case msgLook:
		l.leaveRound(slot) // if it was reset, it never said that it left
		s.looking = true
		l.startRound()
		return
	case msgStopLooking:
		s.looking = false
		return
	case msgPong:
		if !s.pingSentAt.IsZero() && m.data[0] == s.pingNumber {
			s.pings.add(l.clock.Now().Sub(s.pingSentAt))
			s.pingSentAt = time.Time{}
			l.startRound() // it may have waited for this
		}
		return
	case msgBytes:
		// Dropped if the other end isn't plugged in, as on a real cable.
		for other := range l.seats {
			if other != slot {
				l.send(other, otherBytesMessage(m.carried))
			}
		}
		return
	}
	// The rest belongs to a round. One that the player has left, or that
	// crossed with the start of the next, no longer matters.
	if !s.playing || m.data[0] != l.round {
		return
	}
	switch m.kind {
	case msgControls:
		s.pictures++
		l.tellOthers(slot, []byte{byte(msgOtherControls), byte(slot), m.data[1]})
	case msgStep:
		l.tellOthers(slot, []byte{byte(msgOtherStep), byte(slot), m.data[1]})
	case msgLeave:
		l.leaveRound(slot)
	}
}

// startRound links the Amigas once all of them are looking and enough is
// known of everyone's connection.
func (l *Link) startRound() {
	slowRoundTrips := make([]time.Duration, len(l.seats))
	for slot := range l.seats {
		s := &l.seats[slot]
		if s.c == nil || !s.looking || !s.pings.enough() {
			return
		}
		slowRoundTrips[slot] = s.pings.slow()
	}
	l.round++
	for slot := range l.seats {
		s := &l.seats[slot]
		s.looking, s.playing, s.pictures = false, true, 0
	}
	for slot := range l.seats {
		l.send(slot, []byte{byte(msgLinked), l.round, byte(slot), byte(len(l.seats))})
	}
	lateness := chooseLateness(slowRoundTrips)
	l.log.Info("Amigas linked", "round", l.round, "players", len(l.seats),
		"late_pictures", lateness, "round_trips", slowRoundTrips)
	l.setLateness(lateness)
}

// setLateness changes how late controls are used, from the first picture
// that no launcher can have answered yet. To answer one, a launcher needs
// the controls of everyone else from lateness pictures before it, so none
// has gone beyond what the server has from the player who sent the most.
// Sent in order with the bytes, this makes all of them change at the same
// picture.
func (l *Link) setLateness(lateness int) {
	var pictures uint32
	for slot := range l.seats {
		pictures = max(pictures, l.seats[slot].pictures)
	}
	l.tellOthers(-1, lateMessage(pictures, lateness))
}

// leaveRound tells the others at once that a player has gone. They still get
// each other's bytes, so that all reach the same last picture.
func (l *Link) leaveRound(slot int) {
	s := &l.seats[slot]
	s.looking = false
	if !s.playing {
		return
	}
	s.playing = false
	l.log.Info("player left the round", "slot", slot, "round", l.round, "pictures", s.pictures)
	l.tellOthers(slot, []byte{byte(msgLeft), byte(slot)})
}

// ping asks each launcher for an answer, unless the last one is still due.
func (l *Link) ping() {
	for slot := range l.seats {
		s := &l.seats[slot]
		if s.c == nil || !s.pingSentAt.IsZero() {
			continue
		}
		s.pingNumber++
		s.pingSentAt = l.clock.Now()
		milliseconds := min(s.pings.last().Milliseconds(), math.MaxUint16)
		l.send(slot, pingMessage(s.pingNumber, uint16(milliseconds)))
	}
}
