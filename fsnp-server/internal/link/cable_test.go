package link

import (
	"bytes"
	"math/rand/v2"
	"testing"
	"time"
)

// plugIn connects both ends of a serial cable.
func (r *running) plugIn() (players []*player) {
	r.t.Helper()
	players = []*player{r.connect(0), r.connect(1)}
	for _, p := range players {
		p.expect(byte(msgCable), 1)
	}
	return players
}

// put sends bytes along the cable, in one message.
func (p *player) put(carried ...byte) {
	p.t.Helper()
	p.send(append([]byte{byte(msgBytes), byte(len(carried))}, carried...)...)
}

// take reads count bytes off the cable, however they were divided.
func (p *player) take(count int) []byte {
	p.t.Helper()
	var taken []byte
	for len(taken) < count {
		m := p.next()
		if len(m) < 3 || messageType(m[0]) != msgOtherBytes || int(m[1]) != len(m)-2 {
			p.t.Fatalf("player %d got % x, want bytes off the cable", p.slot, m)
		}
		taken = append(taken, m[2:]...)
	}
	return taken
}

// TestCableCarriesEveryByteBothWays has both ends send at once, in pieces of
// every size.
func TestCableCarriesEveryByteBothWays(t *testing.T) {
	const count = 20000
	players := runLink(t, Config{Kind: KindSerial, Players: 2}).plugIn()
	sent := make([][]byte, len(players))
	failed := make(chan error, len(players))
	for slot, p := range players {
		random := rand.New(rand.NewPCG(1, uint64(slot)))
		sent[slot] = make([]byte, count)
		for i := range sent[slot] {
			sent[slot][i] = byte(random.Uint32())
		}
		go func() {
			for rest := sent[slot]; len(rest) > 0; {
				size := min(1+random.IntN(255), len(rest))
				message := append([]byte{byte(msgBytes), byte(size)}, rest[:size]...)
				if err := p.trySend(message...); err != nil {
					failed <- err
					return
				}
				rest = rest[size:]
			}
			failed <- nil
		}()
	}
	for slot, p := range players {
		if got := p.take(count); !bytes.Equal(got, sent[1-slot]) {
			t.Errorf("player %d got other bytes than were sent", slot)
		}
	}
	for range players {
		if err := <-failed; err != nil {
			t.Error(err)
		}
	}
}

// TestCableDropsBytesWithNobodyAtTheOtherEnd is what a real cable does: a
// player who plugs in later must not get what was sent before.
func TestCableDropsBytesWithNobodyAtTheOtherEnd(t *testing.T) {
	r := runLink(t, Config{Kind: KindSerial, Players: 2})
	first := r.connect(0)
	first.put(1, 2, 3)
	first.expectNothing()
	second := r.connect(1)
	first.expect(byte(msgCable), 1)
	second.expect(byte(msgCable), 1)
	first.put(4)
	if got := second.take(1); got[0] != 4 {
		t.Errorf("got %d, want 4", got[0])
	}
}

func TestCableSaysWhenTheOtherEndGoesAndComesBack(t *testing.T) {
	r := runLink(t, Config{Kind: KindSerial, Players: 2})
	players := r.plugIn()
	_ = players[1].nc.Close()
	players[0].expect(byte(msgCable), 0)
	back := r.connect(1)
	players[0].expect(byte(msgCable), 1)
	back.expect(byte(msgCable), 1)
	back.put(7)
	if got := players[0].take(1); got[0] != 7 {
		t.Errorf("got %d, want 7", got[0])
	}
}

// TestAQuietCableStaysPluggedIn: an Amiga may say nothing for minutes, but its
// launcher answers pings. One that doesn't has gone.
func TestAQuietCableStaysPluggedIn(t *testing.T) {
	r := runLink(t, Config{Kind: KindSerial, Players: 2})
	r.l.silenceTimeout = 200 * time.Millisecond // before anyone connects
	players := r.plugIn()
	time.Sleep(3 * r.l.silenceTimeout)
	players[0].put(9)
	if got := players[1].take(1); got[0] != 9 {
		t.Errorf("got %d, want 9", got[0])
	}
	players[1].noPongs.Store(true)
	players[0].expect(byte(msgCable), 0)
}

// TestCableRefusesSharedControls: a message of the other kind has no meaning
// here, so the connection that sent it ends.
func TestCableRefusesSharedControls(t *testing.T) {
	players := runLink(t, Config{Kind: KindSerial, Players: 2}).plugIn()
	players[1].send(byte(msgLook))
	players[0].expect(byte(msgCable), 0)
	for m := players[1].next(); m != nil; m = players[1].next() {
	}
}
