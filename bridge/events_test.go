package main

import (
	"fmt"
	"testing"
	"time"
)

func ringPayload(picture string, timestamp int64) []byte {
	return []byte(fmt.Sprintf(`{"dps":{"154":%q},"t":%d}`, picture, timestamp))
}

func TestRingRejectsRepliesReplaysAndDuplicateReports(t *testing.T) {
	detector := &ringDetector{}
	now := time.Unix(1900000000, 0)
	if detector.accept(10, ringPayload("photo-a", now.Unix()), now) {
		t.Fatal("query snapshot became a ring")
	}
	if detector.accept(8, []byte(`{"dps":{"231":"other-data"},"t":1900000000}`), now) {
		t.Fatal("unrelated DP became a ring")
	}
	if !detector.accept(8, ringPayload("photo-a", now.Unix()), now) {
		t.Fatal("physical ring was missed")
	}
	if detector.accept(8, ringPayload("photo-a", now.Unix()+10), now.Add(10*time.Second)) {
		t.Fatal("replayed image became another ring")
	}
	if detector.accept(8, ringPayload("photo-b", now.Unix()+1), now.Add(time.Second)) {
		t.Fatal("one press reported twice")
	}
	if !detector.accept(8, ringPayload("photo-b", now.Unix()+5), now.Add(5*time.Second)) {
		t.Fatal("second physical press was missed")
	}
	if detector.accept(8, ringPayload("photo-a", now.Unix()+10), now.Add(10*time.Second)) {
		t.Fatal("out-of-order replay became a ring")
	}
}

func TestRingWorksWithoutDeviceNTPAndRejectsMalformedValues(t *testing.T) {
	now := time.Unix(1900000000, 0)
	if !(&ringDetector{}).accept(8, ringPayload("offline-image", 1), now) {
		t.Fatal("offline clock prevented a ring")
	}
	for _, payload := range []string{`{`, `{"dps":{"154":null}}`, `{"dps":{"154":false},"t":1}`, `{"dps":{"154":""},"t":1}`, `{"dps":{"154":"photo"}}`} {
		if (&ringDetector{}).accept(8, []byte(payload), now) {
			t.Fatal("malformed event accepted")
		}
	}
}
