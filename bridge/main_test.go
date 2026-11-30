package main

import (
	"testing"

	"github.com/bluenviron/gortsplib/v5/pkg/base"
	"github.com/michalmie/ha-orno-xiran-local/bridge/internal/lan"
)

func fixtureConfig() config {
	return config{Host: "192.168.8.20", DeviceID: "test_device_0000000001", LocalKey: "0123456789abcdef",
		P2PPassword: "fakeP2Ppw", UID: "test_uid", Protocol: "3.3", Token: "0123456789abcdef0123456789abcdef", Audio: true}
}

func TestConfigRejectsNonLANAndMalformedSecrets(t *testing.T) {
	for _, host := range []string{"8.8.8.8", "127.0.0.1", "0.0.0.0", "224.0.0.1", "camera.example", "::1"} {
		cfg := fixtureConfig()
		cfg.Host = host
		if cfg.validate() == nil {
			t.Fatalf("accepted non-device host %s", host)
		}
	}
	cfg := fixtureConfig()
	if cfg.validate() != nil {
		t.Fatal("valid fixture rejected")
	}
	cfg.LocalKey = "short"
	if cfg.validate() == nil {
		t.Fatal("short key accepted")
	}
}

func TestMediaTokenAndSessionIsolation(t *testing.T) {
	handler := &mediaHandler{token: fixtureConfig().Token, probe: true}
	old := handler.reset()
	current := handler.reset()
	// A late packet from a previous session must not create a new stream.
	handler.onVideo(old, &lan.VideoFrame{NAL: []byte{0x68, 0x01}})
	if len(handler.pps) != 0 || handler.videoPackets != 0 {
		t.Fatal("stale session changed media")
	}
	handler.onVideo(current, &lan.VideoFrame{NAL: []byte{0x68, 0x01}})
	if len(handler.pps) != 2 {
		t.Fatal("current session ignored")
	}
	response, _, _ := handler.describe("wrong-token")
	if response.StatusCode != base.StatusNotFound {
		t.Fatal("token check bypassed")
	}
	response, _, _ = handler.describe(handler.token)
	if response.StatusCode != base.StatusServiceUnavailable {
		t.Fatal("empty stream accepted")
	}
	// Model-specific dimensions are deliberately ignored without a valid SPS.
	handler.onVideo(current, &lan.VideoFrame{Width: 1920, Height: 1080, NAL: []byte{0x67, 0x00}})
	if handler.width != 0 || handler.readySent {
		t.Fatal("invalid SPS accepted")
	}
}
