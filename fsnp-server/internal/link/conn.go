package link

import (
	"bufio"
	"net"
	"sync/atomic"
	"time"
)

const (
	// receiveRate caps what is read from one connection, in bytes a second.
	// A linked game sends under 100, and an Amiga's serial port at the
	// 115,200 bits a second these games use cannot carry more than 11,520.
	receiveRate = 16 << 10

	// readSize is the most taken from a socket at once, and so how far a
	// connection can get ahead of receiveRate.
	readSize = 512

	// sendQueueDepth is how many messages may wait for one connection
	// before it counts as too slow.
	sendQueueDepth = 1024

	// maxWriteSize is how much of the queue goes into one write.
	maxWriteSize = 1400

	// defaultSilenceTimeout is how long a launcher may send nothing. It answers
	// every ping, so after this it has gone, even if its connection hasn't
	// ended.
	defaultSilenceTimeout = 10 * time.Second

	writeTimeout = 5 * time.Second
)

// conn is one launcher's connection. The goroutine that accepted it reads;
// another writes. Only the link's goroutine sends on or closes out.
type conn struct {
	nc       net.Conn
	out      chan []byte
	received atomic.Int64 // bytes, for the log
	sent     atomic.Int64
	tooSlow  bool // its queue was full; owned by the link's goroutine
}

func newConn(nc net.Conn) *conn {
	return &conn{nc: nc, out: make(chan []byte, sendQueueDepth)}
}

// cappedReader reads from a connection no faster than receiveRate. Reading
// slowly makes TCP hold the sender back, so one that floods costs neither
// memory nor other players' time.
type cappedReader struct {
	c              *conn
	silenceTimeout time.Duration
	ready          time.Time // when what was read so far is paid for
}

func (r *cappedReader) Read(p []byte) (int, error) {
	time.Sleep(time.Until(r.ready))
	_ = r.c.nc.SetReadDeadline(time.Now().Add(r.silenceTimeout))
	n, err := r.c.nc.Read(p)
	r.c.received.Add(int64(n))
	if now := time.Now(); r.ready.Before(now) {
		r.ready = now
	}
	r.ready = r.ready.Add(time.Duration(n) * time.Second / receiveRate)
	return n, err
}

// readLoop posts each message to the link until the connection fails or
// sends something that isn't one, then reports it gone.
func (c *conn) readLoop(l *Link) error {
	reader := bufio.NewReaderSize(&cappedReader{c: c, silenceTimeout: l.silenceTimeout}, readSize)
	for {
		m, err := readMessage(reader)
		if err != nil {
			l.post(event{kind: eventGone, c: c})
			return err
		}
		if !l.post(event{kind: eventMessage, c: c, message: m}) {
			return nil // the link has ended
		}
	}
}

// writeLoop writes what is queued, together if several messages are waiting,
// until out is closed. After an error it keeps emptying out, so that the
// link's goroutine never waits; the closed connection makes the reader report
// the loss.
func (c *conn) writeLoop() {
	buffer := make([]byte, 0, maxWriteSize)
	for first := range c.out {
		buffer = append(buffer[:0], first...)
		buffer = c.appendWaiting(buffer)
		_ = c.nc.SetWriteDeadline(time.Now().Add(writeTimeout))
		n, err := c.nc.Write(buffer)
		c.sent.Add(int64(n))
		if err != nil {
			_ = c.nc.Close()
			for range c.out {
			}
			return
		}
	}
}

// appendWaiting adds messages that are already queued, without waiting.
func (c *conn) appendWaiting(buffer []byte) []byte {
	for len(buffer) < maxWriteSize {
		select {
		case next, open := <-c.out:
			if !open {
				return buffer
			}
			buffer = append(buffer, next...)
		default:
			return buffer
		}
	}
	return buffer
}
