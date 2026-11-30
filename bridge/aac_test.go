package main

import (
	"bytes"
	"testing"

	"github.com/bluenviron/gortsplib/v5/pkg/format/rtpmpeg4audio"
	"github.com/pion/rtp"
)

func TestADTSStrippingAndRTPInteroperability(t *testing.T) {
	raw := []byte{1, 2, 3, 4}
	adts := append([]byte{0xff, 0xf1, 0x60, 0x40, 0x01, 0x7f, 0xfc}, raw...)
	decoded, err := readAAC(bytes.NewReader(adts))
	if err != nil || !bytes.Equal(decoded, raw) {
		t.Fatalf("ADTS strip failed: %v", err)
	}
	decoder := rtpmpeg4audio.Decoder{SizeLength: 13, IndexLength: 3, IndexDeltaLength: 3}
	if err := decoder.Init(); err != nil {
		t.Fatal(err)
	}
	units, err := decoder.Decode(&rtp.Packet{Header: rtp.Header{Marker: true}, Payload: aacRTPPayload(decoded)})
	if err != nil || len(units) != 1 || !bytes.Equal(units[0], raw) {
		t.Fatalf("RFC 3640 decoder rejected payload: %v", err)
	}
	// A truncated frame and a mismatched sample-rate declaration are rejected.
	if _, err := readAAC(bytes.NewReader(adts[:len(adts)-1])); err == nil {
		t.Fatal("accepted truncated AAC")
	}
	adts[2] = 0x50
	if _, err := readAAC(bytes.NewReader(adts)); err == nil {
		t.Fatal("accepted wrong sample rate")
	}
}
