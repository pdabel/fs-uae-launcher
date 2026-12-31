package link

import (
	"testing"
	"time"
)

func milliseconds(values ...int) []time.Duration {
	durations := make([]time.Duration, len(values))
	for i, value := range values {
		durations[i] = time.Duration(value) * time.Millisecond
	}
	return durations
}

func TestChooseLateness(t *testing.T) {
	for _, test := range []struct {
		name       string
		roundTrips []time.Duration
		want       int
	}{
		{"one computer", milliseconds(0, 0), 1},
		{"home network", milliseconds(3, 5), 1},
		{"just within one picture", milliseconds(30, 30), 1},
		{"just over one picture", milliseconds(31, 31), 2},
		{"the design's example", milliseconds(50, 50), 2},
		{"100 ms between players, uneven by 30 ms", milliseconds(80, 80), 3},
		{"150 ms between players", milliseconds(75, 75), 3},
		{"host's own lobby", milliseconds(0, 100), 2},
		{"three, where the slowest pair decides", milliseconds(80, 2, 60), 2},
		{"three, in any order", milliseconds(2, 60, 80), 2},
		{"never more than the most", milliseconds(3000, 3000), maxLateness},
	} {
		if got := chooseLateness(test.roundTrips); got != test.want {
			t.Errorf("%s: %d pictures late, want %d", test.name, got, test.want)
		}
	}
}

func TestSlowRoundTrip(t *testing.T) {
	var r roundTrips
	if r.last() != 0 {
		t.Errorf("last %v before any", r.last())
	}
	for _, sample := range milliseconds(50, 52, 400, 51) {
		r.add(sample)
	}
	if r.enough() {
		t.Error("4 samples were enough")
	}
	r.add(60 * time.Millisecond)
	if !r.enough() {
		t.Error("5 samples were not enough")
	}
	// The single hiccup of 400 ms is ignored, and the unevenness is not.
	if got := r.slow(); got != 60*time.Millisecond {
		t.Errorf("slow %v, want 60ms", got)
	}
	if got := r.last(); got != 60*time.Millisecond {
		t.Errorf("last %v, want 60ms", got)
	}
	// Old samples are forgotten.
	for range roundTripWindow {
		r.add(20 * time.Millisecond)
	}
	if got := r.slow(); got != 20*time.Millisecond {
		t.Errorf("slow %v after a quiet spell, want 20ms", got)
	}
}
