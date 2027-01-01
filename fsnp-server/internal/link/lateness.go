package link

import (
	"slices"
	"time"
)

const (
	// pictureTime is how long one of the game's pictures is shown: two
	// frames of a PAL Amiga.
	pictureTime = 40 * time.Millisecond

	// latenessMargin is for the time a byte spends in the server and the
	// launchers rather than on the network.
	latenessMargin = 10 * time.Millisecond

	minLateness = 1
	maxLateness = 9

	// roundTripWindow is how many round trips are remembered: the last 5 s.
	roundTripWindow = 20

	// minRoundTrips are needed from each player before a round begins.
	minRoundTrips = 5
)

// roundTrips are one player's latest ping times.
type roundTrips struct {
	samples [roundTripWindow]time.Duration
	count   int // ever added
}

func (r *roundTrips) add(sample time.Duration) {
	r.samples[r.count%roundTripWindow] = sample
	r.count++
}

func (r *roundTrips) enough() bool { return r.count >= minRoundTrips }

// last is the latest round trip, or 0 before there is one.
func (r *roundTrips) last() time.Duration {
	if r.count == 0 {
		return 0
	}
	return r.samples[(r.count-1)%roundTripWindow]
}

// slow is the second longest that is remembered: what this player's
// connection regularly takes, unevenness included, without letting a single
// hiccup make a whole game late. It needs two samples.
func (r *roundTrips) slow() time.Duration {
	sorted := slices.Clone(r.samples[:min(r.count, roundTripWindow)])
	slices.Sort(sorted)
	return sorted[len(sorted)-2]
}

// chooseLateness returns how many pictures late controls must be used for
// them to arrive in time between any two players, given each player's round
// trip to the server. A byte takes half of its sender's and half of its
// receiver's, so the two longest decide.
func chooseLateness(slowRoundTrips []time.Duration) int {
	sorted := slices.Clone(slowRoundTrips)
	slices.Sort(sorted)
	longest := sorted[len(sorted)-1]
	second := sorted[len(sorted)-2]
	needed := (longest+second)/2 + latenessMargin
	pictures := int((needed + pictureTime - 1) / pictureTime) // rounded up
	return min(max(pictures, minLateness), maxLateness)
}
