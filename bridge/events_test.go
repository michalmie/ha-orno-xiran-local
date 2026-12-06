package main

import (
	"fmt"
	"testing"
	"time"
)

func ringPayload(picture string, timestamp int64) []byte {
	return []byte(fmt.Sprintf(`{"dps":{"154":%q},"t":%d}`, picture, timestamp))
}

func receivedRing(detector *statusDetector, command uint32, payload []byte, now time.Time) bool {
	ring, _ := detector.accept(command, payload, now)
	return ring
}

func TestRingRejectsRepliesReplaysAndDuplicateReports(t *testing.T) {
	detector := &statusDetector{}
	now := time.Unix(1900000000, 0)
	if receivedRing(detector, 10, ringPayload("photo-a", now.Unix()), now) {
		t.Fatal("query snapshot became a ring")
	}
	if receivedRing(detector, 8, []byte(`{"dps":{"231":"other-data"},"t":1900000000}`), now) {
		t.Fatal("unrelated DP became a ring")
	}
	if !receivedRing(detector, 8, ringPayload("photo-a", now.Unix()), now) {
		t.Fatal("physical ring was missed")
	}
	if receivedRing(detector, 8, ringPayload("photo-a", now.Unix()+10), now.Add(10*time.Second)) {
		t.Fatal("replayed image became another ring")
	}
	if receivedRing(detector, 8, ringPayload("photo-b", now.Unix()+1), now.Add(time.Second)) {
		t.Fatal("one press reported twice")
	}
	if !receivedRing(detector, 8, ringPayload("photo-b", now.Unix()+5), now.Add(5*time.Second)) {
		t.Fatal("second physical press was missed")
	}
	if receivedRing(detector, 8, ringPayload("photo-a", now.Unix()+10), now.Add(10*time.Second)) {
		t.Fatal("out-of-order replay became a ring")
	}
}

func TestRingWorksWithoutDeviceNTPAndRejectsMalformedValues(t *testing.T) {
	now := time.Unix(1900000000, 0)
	if !receivedRing(&statusDetector{}, 8, ringPayload("offline-image", 1), now) {
		t.Fatal("offline clock prevented a ring")
	}
	for _, payload := range []string{`{`, `{"dps":{"154":null}}`, `{"dps":{"154":false},"t":1}`, `{"dps":{"154":""},"t":1}`, `{"dps":{"154":"photo"}}`} {
		if receivedRing(&statusDetector{}, 8, []byte(payload), now) {
			t.Fatal("malformed event accepted")
		}
	}
}

func TestGate2AcceptsOnlyTheStartOfEachBooleanStatusPulse(t *testing.T) {
	detector := &statusDetector{}
	now := time.Unix(1900000000, 0)
	for _, report := range []struct {
		command uint32
		payload string
		want    bool
	}{
		{10, `{"dps":{"233":true}}`, false},
		{8, `{"dps":{"148":true}}`, false},
		{8, `{"dps":{"233":"true"}}`, false},
		{8, `{"dps":{"233":1}}`, false},
		{8, `{"dps":{"233":false}}`, false},
		{8, `{"dps":{"233":true}}`, true},
		{8, `{"dps":{"233":true}}`, false},
		{10, `{"dps":{"233":false}}`, false},
		{8, `{"dps":{"233":null}}`, false},
		{8, `{"dps":{"233":true}}`, false},
		{8, `{"dps":{"233":false}}`, false},
		{8, `{"dps":{"233":true}}`, true},
	} {
		ring, gate2 := detector.accept(report.command, []byte(report.payload), now)
		if ring || gate2 != report.want {
			t.Fatalf("command %d payload %s: ring=%t, gate2=%t, want gate2=%t", report.command, report.payload, ring, gate2, report.want)
		}
		now = now.Add(time.Second)
	}
}
