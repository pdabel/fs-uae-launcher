package link

import (
	"bytes"
	"errors"
	"io"
	"strings"
	"testing"
)

var testHandshake = Handshake{
	Slot:   2,
	GameID: "01234567-89ab-4cde-8f01-23456789abcd",
	Token:  strings.Repeat("0123456789abcdef", 2),
}

// TestHandshakeLayout pins the bytes, which launchers of other versions rely on.
func TestHandshakeLayout(t *testing.T) {
	want := "FSLK\x01\x02" + testHandshake.GameID + testHandshake.Token
	encoded := testHandshake.Encode()
	if string(encoded) != want || len(encoded) != 74 {
		t.Fatalf("encoded %q, want %q", encoded, want)
	}
	got, err := ReadHandshake(bytes.NewReader(encoded[len(Magic):]))
	if err != nil || got != testHandshake {
		t.Fatalf("read %+v (%v), want %+v", got, err, testHandshake)
	}
}

func TestHandshakeOfAnotherVersion(t *testing.T) {
	// Its layout may differ, so what follows must be neither read nor needed.
	r := bytes.NewReader([]byte{2, 0xff})
	if _, err := ReadHandshake(r); !errors.Is(err, ErrVersion) {
		t.Fatalf("err %v, want ErrVersion", err)
	}
	if r.Len() != 1 {
		t.Errorf("%d bytes left unread, want 1", r.Len())
	}
}

func TestShortHandshake(t *testing.T) {
	encoded := testHandshake.Encode()[len(Magic):]
	for _, length := range []int{0, 1, 2, len(encoded) - 1} {
		if _, err := ReadHandshake(bytes.NewReader(encoded[:length])); err == nil {
			t.Errorf("%d bytes were enough", length)
		}
	}
}

func TestReadMessages(t *testing.T) {
	stream := bytes.NewReader([]byte{
		0x01,
		0x02,
		0x03, 7, 0xa5,
		0x04, 7, 0x03,
		0x05, 7,
		0x06, 9,
	})
	for i, want := range []message{
		{kind: msgLook},
		{kind: msgStopLooking},
		{kind: msgControls, data: [2]byte{7, 0xa5}},
		{kind: msgStep, data: [2]byte{7, 0x03}},
		{kind: msgLeave, data: [2]byte{7}},
		{kind: msgPong, data: [2]byte{9}},
	} {
		got, err := readMessage(stream)
		if err != nil || got != want {
			t.Fatalf("message %d: %+v (%v), want %+v", i, got, err, want)
		}
	}
	if _, err := readMessage(stream); err != io.EOF {
		t.Errorf("at the end: %v, want EOF", err)
	}
}

func TestReadBadMessages(t *testing.T) {
	// Unknown, one that only the server sends, and one cut short.
	for _, stream := range [][]byte{{0x00}, {0x07}, {0x81, 1, 0, 2}, {0x03, 1}} {
		if m, err := readMessage(bytes.NewReader(stream)); err == nil {
			t.Errorf("% x was read as %+v", stream, m)
		}
	}
}

func TestServerMessageLayout(t *testing.T) {
	if got, want := lateMessage(0x01020304, 5), []byte{0x84, 1, 2, 3, 4, 5}; !bytes.Equal(got, want) {
		t.Errorf("late % x, want % x", got, want)
	}
	if got, want := pingMessage(9, 0x0102), []byte{0x86, 9, 1, 2}; !bytes.Equal(got, want) {
		t.Errorf("ping % x, want % x", got, want)
	}
}
