package link

import (
	"encoding/binary"
	"errors"
	"fmt"
	"io"
)

const (
	// Magic is how a link connection starts, which tells the lobby's sniffer
	// that it is one.
	Magic = "FSLK"

	// Version is the version of the handshake and of what follows it.
	Version = 1

	gameIDSize = 36 // a UUID
	tokenSize  = 32 // 128 bits in hex
)

// The server's one-byte answer to a handshake.
const (
	AnswerAccepted    byte = 0
	AnswerUnsupported byte = 1 // another version
	AnswerRefused     byte = 2 // anything else, without saying what
)

// ErrVersion is a handshake of a version this server does not speak.
var ErrVersion = errors.New("link: unsupported version")

// Handshake is what a launcher sends to plug its Amiga in.
type Handshake struct {
	Slot   int
	GameID string
	Token  string // that slot's player token; never log it
}

// ReadHandshake reads what follows Magic. The version decides the layout of
// the rest, so nothing after an unsupported one is read.
func ReadHandshake(r io.Reader) (Handshake, error) {
	var version [1]byte
	if _, err := io.ReadFull(r, version[:]); err != nil {
		return Handshake{}, err
	}
	if version[0] != Version {
		return Handshake{}, fmt.Errorf("%w %d", ErrVersion, version[0])
	}
	var rest [1 + gameIDSize + tokenSize]byte
	if _, err := io.ReadFull(r, rest[:]); err != nil {
		return Handshake{}, err
	}
	return Handshake{
		Slot:   int(rest[0]),
		GameID: string(rest[1 : 1+gameIDSize]),
		Token:  string(rest[1+gameIDSize:]),
	}, nil
}

// Encode returns the whole handshake, Magic included. The server only reads
// them; this is for tests, as is fsnp.Handshake.Encode.
func (h Handshake) Encode() []byte {
	b := append([]byte(Magic), Version, byte(h.Slot))
	b = append(b, h.GameID...)
	return append(b, h.Token...)
}

// messageType is a message's first byte. The high bit is set in those the
// server sends.
type messageType byte

const (
	// From a launcher.
	msgLook        messageType = 0x01 // the Amiga is looking for the others
	msgStopLooking messageType = 0x02
	msgControls    messageType = 0x03 // round, byte for the next picture
	msgStep        messageType = 0x04 // round, byte for the next setup exchange
	msgLeave       messageType = 0x05 // round
	msgPong        messageType = 0x06 // the ping's number

	// From the server.
	msgLinked        messageType = 0x81 // round, slot, players
	msgOtherControls messageType = 0x82 // slot, byte
	msgOtherStep     messageType = 0x83 // slot, byte
	msgLate          messageType = 0x84 // pictures (4), lateness
	msgLeft          messageType = 0x85 // slot
	msgPing          messageType = 0x86 // number, last round trip in ms (2)
)

// receivedSizes has how many bytes follow the type of each message a launcher
// may send.
var receivedSizes = map[messageType]int{
	msgLook:        0,
	msgStopLooking: 0,
	msgControls:    2,
	msgStep:        2,
	msgLeave:       1,
	msgPong:        1,
}

const maxReceivedSize = 2

// message is one message from a launcher.
type message struct {
	kind messageType
	data [maxReceivedSize]byte
}

// readMessage reads one message. One of an unknown type is an error: its
// length is unknown too, so nothing after it can be read.
func readMessage(r io.Reader) (message, error) {
	var first [1]byte
	if _, err := io.ReadFull(r, first[:]); err != nil {
		return message{}, err
	}
	m := message{kind: messageType(first[0])}
	size, known := receivedSizes[m.kind]
	if !known {
		return message{}, fmt.Errorf("link: unknown message type 0x%02x", first[0])
	}
	if _, err := io.ReadFull(r, m.data[:size]); err != nil {
		return message{}, err
	}
	return m, nil
}

func lateMessage(pictures uint32, lateness int) []byte {
	b := binary.BigEndian.AppendUint32([]byte{byte(msgLate)}, pictures)
	return append(b, byte(lateness))
}

func pingMessage(number byte, roundTripMilliseconds uint16) []byte {
	return binary.BigEndian.AppendUint16([]byte{byte(msgPing), number}, roundTripMilliseconds)
}
