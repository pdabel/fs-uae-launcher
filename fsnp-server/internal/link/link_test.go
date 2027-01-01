package link

import (
	"bytes"
	"context"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"math/rand/v2"
	"net"
	"os"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/pdabel/fs-uae-launcher/fsnp-server/internal/game"
)

const testTimeout = 5 * time.Second

func TestMain(m *testing.M) {
	// A round waits for a few pings from everyone.
	pingInterval = 10 * time.Millisecond
	os.Exit(m.Run())
}

// manualClock is a game.Clock that only moves when told to.
type manualClock struct {
	mu     sync.Mutex
	now    time.Time
	timers []*manualTimer
}

type manualTimer struct {
	due     time.Time
	every   time.Duration // 0 = once
	c       chan time.Time
	stopped bool
}

func newManualClock() *manualClock {
	return &manualClock{now: time.Date(2027, 1, 1, 0, 0, 0, 0, time.UTC)}
}

func (c *manualClock) Now() time.Time {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.now
}

func (c *manualClock) add(d, every time.Duration) *manualTimer {
	c.mu.Lock()
	defer c.mu.Unlock()
	timer := &manualTimer{due: c.now.Add(d), every: every, c: make(chan time.Time, 100)}
	c.timers = append(c.timers, timer)
	return timer
}

func (c *manualClock) After(d time.Duration) <-chan time.Time { return c.add(d, 0).c }

func (c *manualClock) NewTicker(d time.Duration) game.Ticker {
	return &manualTicker{clock: c, timer: c.add(d, d)}
}

type manualTicker struct {
	clock *manualClock
	timer *manualTimer
}

func (t *manualTicker) C() <-chan time.Time { return t.timer.c }

func (t *manualTicker) Stop() {
	t.clock.mu.Lock()
	defer t.clock.mu.Unlock()
	t.timer.stopped = true
}

func (c *manualClock) advance(d time.Duration) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.now = c.now.Add(d)
	for _, timer := range c.timers {
		for !timer.stopped && !timer.due.After(c.now) {
			select {
			case timer.c <- timer.due:
			default: // a long jump: the ticks waiting already are enough
			}
			timer.stopped = timer.every == 0
			timer.due = timer.due.Add(timer.every)
		}
	}
}

// waitTimers waits until the link has set n timers in all, so that a test
// doesn't move the clock before the link has looked at it.
func (c *manualClock) waitTimers(t *testing.T, n int) {
	t.Helper()
	eventually(t, fmt.Sprintf("%d timers", n), func() bool {
		c.mu.Lock()
		defer c.mu.Unlock()
		return len(c.timers) >= n
	})
}

func eventually(t *testing.T, what string, condition func() bool) {
	t.Helper()
	deadline := time.Now().Add(testTimeout)
	for !condition() {
		if time.Now().After(deadline) {
			t.Fatalf("gave up waiting for %s", what)
		}
		time.Sleep(time.Millisecond)
	}
}

func discardLogger() *slog.Logger { return slog.New(slog.NewTextHandler(io.Discard, nil)) }

// running is a link with its Run goroutine.
type running struct {
	t      *testing.T
	l      *Link
	cancel context.CancelFunc
	ended  chan struct{} // closed after err is set
	err    error
}

func runLink(t *testing.T, cfg Config) *running {
	t.Helper()
	if cfg.Logger == nil {
		cfg.Logger = discardLogger()
	}
	l, err := New(cfg)
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	r := &running{t: t, l: l, cancel: cancel, ended: make(chan struct{})}
	go func() {
		r.err = l.Run(ctx)
		close(r.ended)
	}()
	t.Cleanup(func() {
		cancel()
		_ = r.wait()
	})
	return r
}

func (r *running) wait() error {
	r.t.Helper()
	select {
	case <-r.ended:
		return r.err
	case <-time.After(testTimeout):
		r.t.Fatal("the link did not end")
		return nil
	}
}

// player is a launcher's end of a connection. It answers pings by itself,
// and hands over everything else.
type player struct {
	t        *testing.T
	slot     int
	nc       net.Conn
	messages chan []byte // closed when the connection ends
	write    sync.Mutex
	noPongs  atomic.Bool // stops answering pings
}

// connect plugs a player in over loopback TCP, as in real use.
func (r *running) connect(slot int) *player {
	r.t.Helper()
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		r.t.Fatal(err)
	}
	defer ln.Close()
	nc, err := net.Dial("tcp4", ln.Addr().String())
	if err != nil {
		r.t.Fatal(err)
	}
	served, err := ln.Accept()
	if err != nil {
		r.t.Fatal(err)
	}
	go r.l.Handle(served, slot)

	r.t.Cleanup(func() { _ = nc.Close() })
	_ = nc.SetReadDeadline(time.Now().Add(testTimeout))
	var answer [1]byte
	if _, err := io.ReadFull(nc, answer[:]); err != nil || answer[0] != AnswerAccepted {
		r.t.Fatalf("answer %d (%v), want accepted", answer[0], err)
	}
	_ = nc.SetReadDeadline(time.Time{})
	p := &player{t: r.t, slot: slot, nc: nc, messages: make(chan []byte, 1<<16)}
	go p.read()
	return p
}

// sentSizes has how many bytes follow the type of each message the server sends.
var sentSizes = map[messageType]int{
	msgLinked: 3, msgOtherControls: 2, msgOtherStep: 2, msgLate: 5, msgLeft: 1, msgPing: 3,
	msgOtherBytes: 1, msgCable: 1,
}

func (p *player) read() {
	defer close(p.messages)
	for {
		var first [1]byte
		if _, err := io.ReadFull(p.nc, first[:]); err != nil {
			return
		}
		size, known := sentSizes[messageType(first[0])]
		if !known {
			p.t.Errorf("player %d: unknown message 0x%02x", p.slot, first[0])
			return
		}
		m := make([]byte, 1+size)
		m[0] = first[0]
		if _, err := io.ReadFull(p.nc, m[1:]); err != nil {
			return
		}
		if messageType(m[0]) == msgOtherBytes {
			carried := make([]byte, m[1])
			if _, err := io.ReadFull(p.nc, carried); err != nil {
				return
			}
			m = append(m, carried...)
		}
		if messageType(m[0]) == msgPing {
			if !p.noPongs.Load() {
				_ = p.trySend(byte(msgPong), m[1])
			}
			continue
		}
		p.messages <- m
	}
}

func (p *player) trySend(b ...byte) error {
	p.write.Lock()
	defer p.write.Unlock()
	_, err := p.nc.Write(b)
	return err
}

func (p *player) send(b ...byte) {
	p.t.Helper()
	if err := p.trySend(b...); err != nil {
		p.t.Fatalf("player %d: %v", p.slot, err)
	}
}

// next returns the next message, or nil when the connection has ended.
func (p *player) next() []byte {
	p.t.Helper()
	select {
	case m := <-p.messages:
		return m
	case <-time.After(testTimeout):
		p.t.Fatalf("player %d: nothing arrived", p.slot)
		return nil
	}
}

func (p *player) expect(want ...byte) {
	p.t.Helper()
	if got := p.next(); !bytes.Equal(got, want) {
		p.t.Fatalf("player %d got % x, want % x", p.slot, got, want)
	}
}

// expectNothing checks that nothing but pings arrives for a moment.
func (p *player) expectNothing() {
	p.t.Helper()
	select {
	case m := <-p.messages:
		p.t.Fatalf("player %d got % x, want nothing", p.slot, m)
	case <-time.After(50 * time.Millisecond):
	}
}

// expectLinked reads the start of a round and returns its number.
func (p *player) expectLinked(players int) byte {
	p.t.Helper()
	m := p.next()
	if len(m) != 4 || messageType(m[0]) != msgLinked || int(m[2]) != p.slot || int(m[3]) != players {
		p.t.Fatalf("player %d got % x, want linked in slot %d of %d", p.slot, m, p.slot, players)
	}
	late := p.next()
	if messageType(late[0]) != msgLate || binary.BigEndian.Uint32(late[1:5]) != 0 || late[5] < minLateness {
		p.t.Fatalf("player %d got % x, want a lateness from picture 0", p.slot, late)
	}
	return m[1]
}

// link connects every player and links them.
func (r *running) link() (players []*player, round byte) {
	r.t.Helper()
	for slot := range r.l.cfg.Players {
		players = append(players, r.connect(slot))
	}
	return players, look(players)
}

func look(players []*player) (round byte) {
	for _, p := range players {
		p.send(byte(msgLook))
	}
	for _, p := range players {
		round = p.expectLinked(len(players))
	}
	return round
}

func TestNewRefusesOtherNumbersOfPlayers(t *testing.T) {
	for _, players := range []int{0, 1, 4} {
		if _, err := New(Config{Kind: KindControls, Players: players}); err == nil {
			t.Errorf("%d players accepted", players)
		}
	}
	if _, err := New(Config{Kind: KindSerial, Players: 3}); err == nil {
		t.Error("a cable with three ends accepted")
	}
	if _, err := New(Config{Kind: "midi", Players: 2}); err == nil {
		t.Error("an unknown kind accepted")
	}
}

// TestEveryPlayerGetsTheSameBytes has everyone send at their own uneven pace.
func TestEveryPlayerGetsTheSameBytes(t *testing.T) {
	const count = 200
	for _, playerCount := range []int{2, 3} {
		t.Run(fmt.Sprintf("%d players", playerCount), func(t *testing.T) {
			t.Parallel()
			r := runLink(t, Config{Kind: KindControls, Players: playerCount})
			players, round := r.link()

			given := make([][]byte, playerCount)
			for slot := range given {
				given[slot] = make([]byte, count)
				for i := range given[slot] {
					given[slot][i] = byte(rand.IntN(256))
				}
			}
			var senders sync.WaitGroup
			for slot, p := range players {
				senders.Add(1)
				go func() {
					defer senders.Done()
					for i, value := range given[slot] {
						if rand.IntN(4) == 0 {
							time.Sleep(time.Duration(rand.IntN(3)) * time.Millisecond)
						}
						// Every tenth is a setup step, which is counted apart.
						kind := msgControls
						if i%10 == 0 {
							kind = msgStep
						}
						if err := p.trySend(byte(kind), round, value); err != nil {
							t.Errorf("player %d: %v", slot, err)
							return
						}
					}
				}()
			}
			for _, p := range players {
				controls, steps := make([][]byte, playerCount), make([][]byte, playerCount)
				for range count * (playerCount - 1) {
					m := p.next()
					switch messageType(m[0]) {
					case msgOtherControls:
						controls[m[1]] = append(controls[m[1]], m[2])
					case msgOtherStep:
						steps[m[1]] = append(steps[m[1]], m[2])
					default:
						t.Fatalf("player %d got % x", p.slot, m)
					}
				}
				for slot := range players {
					var wantControls, wantSteps []byte
					for i, value := range given[slot] {
						switch {
						case slot == p.slot: // their own never come back
						case i%10 == 0:
							wantSteps = append(wantSteps, value)
						default:
							wantControls = append(wantControls, value)
						}
					}
					if !bytes.Equal(controls[slot], wantControls) || !bytes.Equal(steps[slot], wantSteps) {
						t.Errorf("player %d got other bytes than player %d gave", p.slot, slot)
					}
				}
			}
			senders.Wait()
			for _, p := range players {
				p.expectNothing()
			}
		})
	}
}

func TestLeavingIsReportedAtOnce(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 3})
	players, round := r.link()

	players[1].send(byte(msgControls), round, 0x11)
	players[1].send(byte(msgLeave), round)
	for _, slot := range []int{0, 2} {
		// After the last byte, not before it.
		players[slot].expect(byte(msgOtherControls), 1, 0x11)
		players[slot].expect(byte(msgLeft), 1)
	}
	// The others still get each other's, and the one who left gets nothing.
	players[0].send(byte(msgControls), round, 0x22)
	players[2].expect(byte(msgOtherControls), 0, 0x22)
	players[1].expectNothing()
	// What they send after leaving is not passed on.
	players[1].send(byte(msgControls), round, 0x33)
	players[0].expectNothing()
}

func TestLinkingAgain(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	players, first := r.link()

	players[0].send(byte(msgLeave), first)
	players[1].expect(byte(msgLeft), 0)
	players[1].send(byte(msgLeave), first)
	second := look(players)
	if second == first {
		t.Fatalf("both rounds are number %d", first)
	}
	// A message that crossed with the new round's start is not part of it.
	players[0].send(byte(msgControls), first, 0x11)
	players[0].send(byte(msgLeave), first)
	players[0].send(byte(msgControls), second, 0x22)
	players[1].expect(byte(msgOtherControls), 0, 0x22)
}

func TestAnAmigaThatWasReset(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	players, _ := r.link()
	// It looks for the others without having left.
	players[0].send(byte(msgLook))
	players[1].expect(byte(msgLeft), 0)
	players[1].send(byte(msgLook))
	for _, p := range players {
		p.expectLinked(2)
	}
}

func TestWaitsForEveryoneToLook(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	first, second := r.connect(0), r.connect(1)
	first.send(byte(msgLook))
	first.expectNothing()
	first.send(byte(msgStopLooking))
	first.expectNothing() // and so it arrives before what the other sends
	second.send(byte(msgLook))
	second.expectNothing()
	first.send(byte(msgLook))
	first.expectLinked(2)
	second.expectLinked(2)
}

func TestADroppedConnectionCanComeBack(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	players, _ := r.link()
	_ = players[1].nc.Close()
	players[0].expect(byte(msgLeft), 1)

	look([]*player{players[0], r.connect(1)})
}

func TestASecondConnectionReplacesTheFirst(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	players, _ := r.link()
	replacement := r.connect(1)
	players[0].expect(byte(msgLeft), 1)
	if m := players[1].next(); m != nil {
		t.Fatalf("the old connection got % x, want its end", m)
	}
	// The old connection's end must not unplug the new one.
	look([]*player{players[0], replacement})
}

func TestAnUnknownMessageEndsTheConnection(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	players, _ := r.link()
	players[1].send(0x7f)
	players[0].expect(byte(msgLeft), 1)
	if m := players[1].next(); m != nil {
		t.Fatalf("got % x, want the end", m)
	}
}

func TestASilentPlayerIsDropped(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	r.l.silenceTimeout = 600 * time.Millisecond // before anyone connects
	served, silent := net.Pipe()
	defer silent.Close()
	handled := make(chan struct{})
	go func() {
		defer close(handled)
		r.l.Handle(served, 1)
	}()
	go func() { _, _ = io.Copy(io.Discard, silent) }() // reads, but answers no ping
	answering := r.connect(0)

	select {
	case <-handled:
	case <-time.After(testTimeout):
		t.Fatal("the silent player was kept")
	}
	// One that answers pings and has nothing else to say stays.
	answering.expectNothing()
}

// TestAStalledPlayerIsDropped has one player that reads nothing while another
// sends all it can. A pipe has no buffer of its own, so the first write to
// the stalled one blocks.
func TestAStalledPlayerIsDropped(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 3})
	first, second := r.connect(0), r.connect(1)
	served, stalled := net.Pipe()
	defer stalled.Close()
	handled := make(chan struct{})
	go func() {
		defer close(handled)
		r.l.Handle(served, 2)
	}()
	// It behaves until the round has begun.
	reader := &player{t: t, slot: 2, nc: stalled, messages: make(chan []byte, 16)}
	var answer [1]byte
	if _, err := io.ReadFull(stalled, answer[:]); err != nil {
		t.Fatal(err)
	}
	var round byte
	stopped := make(chan struct{})
	go func() {
		defer close(stopped)
		for round == 0 {
			m := make([]byte, 4)
			if _, err := io.ReadFull(stalled, m[:1]); err != nil {
				return
			}
			if _, err := io.ReadFull(stalled, m[1:1+sentSizes[messageType(m[0])]]); err != nil {
				return
			}
			if messageType(m[0]) == msgPing {
				_ = reader.trySend(byte(msgPong), m[1])
			} else {
				round = m[1]
			}
		}
	}()
	for _, p := range []*player{first, second} {
		p.send(byte(msgLook))
	}
	reader.send(byte(msgLook))
	first.expectLinked(3)
	second.expectLinked(3)
	<-stopped

	go func() {
		for range sendQueueDepth * 3 {
			if first.trySend(byte(msgControls), round, 0x55) != nil {
				return
			}
		}
	}()
	// The other player gets every byte meanwhile, and hears of the drop.
	relayed, left := 0, false
	for relayed < sendQueueDepth*3 {
		m := second.next()
		switch {
		case m == nil:
			t.Fatal("the player who keeps up was dropped")
		case messageType(m[0]) == msgOtherControls:
			relayed++
		case messageType(m[0]) == msgLeft && m[1] == 2:
			left = true
		}
	}
	if !left {
		t.Error("the stalled player was kept")
	}
	select {
	case <-handled:
	case <-time.After(testTimeout):
		t.Error("the stalled player's connection was not ended")
	}
}

// TestAFloodIsHeldBack sends as fast as TCP takes it: the server must read no
// faster than its cap, and still serve the others.
func TestAFloodIsHeldBack(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	flooder, other := r.connect(0), r.connect(1)
	flooder.send(byte(msgLook))
	other.send(byte(msgLook))
	flooder.expectLinked(2)
	round := other.expectLinked(2)

	const duration = 500 * time.Millisecond
	start := time.Now()
	// An answer would wait behind the flood, and the reader with it.
	flooder.noPongs.Store(true)
	flood := bytes.Repeat([]byte{byte(msgControls), round, 0x55}, 1000)
	go func() {
		for flooder.trySend(flood...) == nil {
		}
	}()
	relayed := 0
	for time.Since(start) < duration {
		if m := other.next(); m == nil {
			t.Fatal("the other player was dropped")
		}
		relayed++
	}
	// The first readSize bytes are free, and time passes between the checks.
	allowed := int(time.Since(start).Seconds()*controlsRate+2*readSize) / 3
	if relayed > allowed {
		t.Errorf("%d bytes relayed in %v, want at most %d", relayed, duration, allowed)
	}
	other.send(byte(msgControls), round, 0x66)
	flooder.expect(byte(msgOtherControls), 1, 0x66)
}

func TestLaunchTimeout(t *testing.T) {
	clock := newManualClock()
	r := runLink(t, Config{Kind: KindControls, Players: 2, LaunchTimeout: time.Minute, Clock: clock})
	alone := r.connect(0)
	clock.waitTimers(t, 2)
	clock.advance(time.Minute)
	if err := r.wait(); !errors.Is(err, ErrLaunchTimeout) {
		t.Fatalf("Run returned %v, want ErrLaunchTimeout", err)
	}
	if m := alone.next(); m != nil {
		t.Fatalf("got % x, want the end", m)
	}
}

func TestLaunchedLinkOutlivesTheTimeout(t *testing.T) {
	clock := newManualClock()
	r := runLink(t, Config{Kind: KindControls, Players: 2, LaunchTimeout: time.Minute, Clock: clock})
	players := []*player{r.connect(0), r.connect(1)}
	clock.advance(time.Minute)
	for range minRoundTrips {
		clock.advance(pingInterval)
		time.Sleep(20 * time.Millisecond) // for the pongs
	}
	look(players) // it is still there
}

func TestEndsWhenEveryoneHasLeft(t *testing.T) {
	clock := newManualClock()
	r := runLink(t, Config{Kind: KindControls, Players: 2, Clock: clock})
	players := []*player{r.connect(0), r.connect(1)}
	for _, p := range players {
		_ = p.nc.Close()
	}
	clock.waitTimers(t, 2) // the ping ticker, and now the wait
	clock.advance(emptyTimeout - time.Second)
	back := r.connect(0) // which stops the wait
	clock.advance(time.Minute)
	back.send(byte(msgStopLooking))
	select {
	case <-r.ended:
		t.Fatal("ended although a player had come back")
	case <-time.After(50 * time.Millisecond):
	}
	_ = back.nc.Close()
	clock.waitTimers(t, 3)
	clock.advance(emptyTimeout)
	if err := r.wait(); err != nil {
		t.Fatalf("Run returned %v, want nil", err)
	}
}

func TestStoppingClosesEveryConnection(t *testing.T) {
	r := runLink(t, Config{Kind: KindControls, Players: 2})
	players, _ := r.link()
	r.cancel()
	if err := r.wait(); err != nil {
		t.Fatalf("Run returned %v, want nil", err)
	}
	for _, p := range players {
		if m := p.next(); m != nil {
			t.Fatalf("player %d got % x, want the end", p.slot, m)
		}
	}
	// One that comes too late is refused rather than left waiting.
	served, late := net.Pipe()
	defer late.Close()
	go r.l.Handle(served, 0)
	var answer [1]byte
	if _, err := io.ReadFull(late, answer[:]); err != nil || answer[0] != AnswerRefused {
		t.Fatalf("answer %d (%v), want refused", answer[0], err)
	}
}

func TestLogHasNoContents(t *testing.T) {
	var log lockedBuffer
	r := runLink(t, Config{Kind: KindControls, Players: 2, Logger: slog.New(
		slog.NewTextHandler(&log, &slog.HandlerOptions{Level: slog.LevelDebug}))})
	players, round := r.link()
	players[0].send(byte(msgControls), round, 0xa7)
	players[1].expect(byte(msgOtherControls), 0, 0xa7)
	_ = players[0].nc.Close()
	eventually(t, "the disconnection in the log", func() bool {
		return strings.Contains(log.String(), "bytes_in")
	})
	for _, content := range []string{"167", "a7", "A7"} {
		for _, field := range strings.Fields(log.String()) {
			if _, value, _ := strings.Cut(field, "="); value == content {
				t.Errorf("the log has a player's byte: %s", field)
			}
		}
	}
}

type lockedBuffer struct {
	mu sync.Mutex
	b  bytes.Buffer
}

func (b *lockedBuffer) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.b.Write(p)
}

func (b *lockedBuffer) String() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.b.String()
}

// --- The link's state on its own, without goroutines or a network ----------

// newSeated returns a link that isn't running, with everyone connected. The
// test takes the place of its goroutine, and of the writers.
func newSeated(t *testing.T, players int, clock game.Clock) (*Link, []*conn) {
	t.Helper()
	l, err := New(Config{Kind: KindControls, Players: players, Clock: clock, Logger: discardLogger()})
	if err != nil {
		t.Fatal(err)
	}
	conns := make([]*conn, players)
	for slot := range conns {
		served, client := net.Pipe()
		t.Cleanup(func() { _ = served.Close(); _ = client.Close() })
		conns[slot] = newConn(served)
		l.join(conns[slot], slot)
		if answer := <-conns[slot].out; !bytes.Equal(answer, []byte{AnswerAccepted}) {
			t.Fatalf("answer % x", answer)
		}
	}
	return l, conns
}

// measure lets every player answer count pings, each after its round trip.
func measure(l *Link, clock *manualClock, conns []*conn, count int, roundTrips []time.Duration) {
	bySpeed := make([]int, len(conns))
	for slot := range bySpeed {
		bySpeed[slot] = slot
	}
	slices.SortFunc(bySpeed, func(a, b int) int { return int(roundTrips[a] - roundTrips[b]) })
	for range count {
		l.ping()
		var passed time.Duration
		for _, slot := range bySpeed {
			ping := <-conns[slot].out
			clock.advance(roundTrips[slot] - passed)
			passed = roundTrips[slot]
			l.receive(slot, message{kind: msgPong, data: [2]byte{ping[1]}})
		}
	}
}

func TestLatenessComesFromThePings(t *testing.T) {
	for _, test := range []struct {
		roundTrips []time.Duration
		want       byte
	}{
		{milliseconds(2, 3), 1},
		{milliseconds(50, 50), 2},
		{milliseconds(150, 40, 10), 3},
	} {
		clock := newManualClock()
		l, conns := newSeated(t, len(test.roundTrips), clock)
		for slot := range conns {
			l.receive(slot, message{kind: msgLook})
		}
		measure(l, clock, conns, minRoundTrips-1, test.roundTrips)
		for slot, c := range conns {
			if len(c.out) != 0 {
				t.Fatalf("player %d was linked after %d pings", slot, minRoundTrips-1)
			}
		}
		measure(l, clock, conns, 1, test.roundTrips)
		for slot, c := range conns {
			linked, late := <-c.out, <-c.out
			if want := []byte{byte(msgLinked), 1, byte(slot), byte(len(conns))}; !bytes.Equal(linked, want) {
				t.Errorf("pings %v: got % x, want % x", test.roundTrips, linked, want)
			}
			if want := []byte{byte(msgLate), 0, 0, 0, 0, test.want}; !bytes.Equal(late, want) {
				t.Errorf("pings %v: got % x, want % x", test.roundTrips, late, want)
			}
		}
		// The next ping tells the launcher its own.
		l.ping()
		if ping := <-conns[0].out; binary.BigEndian.Uint16(ping[2:]) != uint16(test.roundTrips[0].Milliseconds()) {
			t.Errorf("ping % x, want one with %v", ping, test.roundTrips[0])
		}
	}
}

func TestOnlyTheRightPongCounts(t *testing.T) {
	clock := newManualClock()
	l, conns := newSeated(t, 2, clock)
	l.receive(0, message{kind: msgPong, data: [2]byte{0}}) // never asked
	l.ping()
	number := (<-conns[0].out)[1]
	l.receive(0, message{kind: msgPong, data: [2]byte{number + 1}})
	l.ping() // the first is still due, so no second is sent
	if len(conns[0].out) != 0 {
		t.Error("pinged again before the answer")
	}
	l.receive(0, message{kind: msgPong, data: [2]byte{number}})
	l.receive(0, message{kind: msgPong, data: [2]byte{number}})
	if got := l.seats[0].pings.count; got != 1 {
		t.Errorf("%d round trips counted, want 1", got)
	}
}

func TestAPlayerWithAFullQueueIsClosed(t *testing.T) {
	clock := newManualClock()
	l, conns := newSeated(t, 2, clock)
	for range sendQueueDepth + 10 {
		l.send(0, []byte{byte(msgLeft), 1})
	}
	if !conns[0].tooSlow || len(conns[0].out) != sendQueueDepth {
		t.Errorf("too slow: %v, with %d waiting", conns[0].tooSlow, len(conns[0].out))
	}
	if _, err := conns[0].nc.Write([]byte{0}); !errors.Is(err, io.ErrClosedPipe) {
		t.Errorf("writing gave %v, want a closed connection", err)
	}
	if conns[1].tooSlow {
		t.Error("the other player was dropped too")
	}
}

// launcher is what a launcher does with the messages, as the design says: it
// answers its Amiga's pictures in order, each once everyone's controls for
// it are there.
type launcher struct {
	slot     int
	inbox    [][]byte // sent by the server, not arrived yet
	controls [][]byte // by slot, and then by picture
	lateness int
	sources  []int    // for each settled picture, the one whose controls it uses
	answers  [][]byte // for each answered picture, everyone's controls
}

func (a *launcher) nextSource() int {
	before := -1
	if len(a.sources) > 0 {
		before = a.sources[len(a.sources)-1]
	}
	return max(before, len(a.sources)-a.lateness)
}

func (a *launcher) deliver(t *testing.T, m []byte) {
	switch messageType(m[0]) {
	case msgLinked:
	case msgOtherControls:
		a.controls[m[1]] = append(a.controls[m[1]], m[2])
	case msgLate:
		pictures := int(binary.BigEndian.Uint32(m[1:5]))
		if len(a.sources) > 0 && a.sources[len(a.sources)-1] >= pictures {
			t.Fatalf("player %d has already used picture %d, and the change is from %d",
				a.slot, a.sources[len(a.sources)-1], pictures)
		}
		for a.lateness > 0 && a.nextSource() < pictures {
			a.sources = append(a.sources, a.nextSource())
		}
		a.lateness = int(m[5])
	default:
		t.Fatalf("player %d got % x", a.slot, m)
	}
}

// answer answers the next picture, if its controls are there.
func (a *launcher) answer() bool {
	picture := len(a.answers)
	if picture >= len(a.controls[a.slot]) {
		return false // the Amiga hasn't asked: it gives its own as it does
	}
	source := a.nextSource()
	if picture < len(a.sources) {
		source = a.sources[picture]
	}
	all := make([]byte, len(a.controls)) // nothing pressed, before there are any
	if source >= 0 {
		for slot, given := range a.controls {
			if len(given) <= source {
				return false
			}
			all[slot] = given[source]
		}
	}
	if picture == len(a.sources) {
		a.sources = append(a.sources, source)
	}
	a.answers = append(a.answers, all)
	return true
}

// TestALatenessChangeIsTheSameForAll plays whole games in which messages
// arrive in a random order and the lateness changes at random moments. Every
// Amiga must use the same controls for every picture, or their games part.
func TestALatenessChangeIsTheSameForAll(t *testing.T) {
	const pictures = 150
	for seed := range uint64(300) {
		random := rand.New(rand.NewPCG(seed, 0))
		clock := newManualClock()
		l, conns := newSeated(t, 2+int(seed%2), clock)
		launchers := make([]*launcher, len(conns))
		for slot := range launchers {
			launchers[slot] = &launcher{slot: slot, controls: make([][]byte, len(conns))}
			l.receive(slot, message{kind: msgLook})
		}
		measure(l, clock, conns, minRoundTrips, make([]time.Duration, len(conns)))

		// What a launcher has sent and the server hasn't had yet.
		outboxes := make([][]message, len(conns))
		done := func(a *launcher) bool { return len(a.answers) == pictures }
		for steps := 0; ; steps++ {
			if steps > 1_000_000 {
				t.Fatalf("seed %d: the Amigas wait for each other", seed)
			}
			slot := random.IntN(len(conns))
			a := launchers[slot]
			for len(conns[slot].out) > 0 {
				a.inbox = append(a.inbox, <-conns[slot].out)
			}
			switch choice := random.IntN(100); {
			case choice == 0:
				l.setLateness(1 + random.IntN(maxLateness))
			case choice < 35:
				if len(a.inbox) > 0 {
					a.deliver(t, a.inbox[0])
					a.inbox = a.inbox[1:]
				}
			case choice < 65:
				if len(outboxes[slot]) > 0 {
					l.receive(slot, outboxes[slot][0])
					outboxes[slot] = outboxes[slot][1:]
				}
			case a.lateness == 0:
				// Not linked yet, as far as it knows.
			case len(a.controls[slot]) == len(a.answers) && !done(a):
				// The Amiga asks for a picture, and gives its own byte for it.
				value := byte(random.IntN(256))
				a.controls[slot] = append(a.controls[slot], value)
				outboxes[slot] = append(outboxes[slot],
					message{kind: msgControls, data: [2]byte{l.round, value}})
			default:
				a.answer()
			}
			if !slices.ContainsFunc(launchers, func(a *launcher) bool { return !done(a) }) {
				break
			}
		}
		for _, a := range launchers[1:] {
			for picture := range a.answers {
				if !bytes.Equal(a.answers[picture], launchers[0].answers[picture]) {
					t.Fatalf("seed %d: player %d has % x for picture %d, and player 0 % x", seed,
						a.slot, a.answers[picture], picture, launchers[0].answers[picture])
				}
			}
		}
	}
}
