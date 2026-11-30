package main

import (
	"context"
	"encoding/json"
	"testing"
	"time"

	"github.com/michalmie/ha-orno-xiran-local/bridge/internal/lan"
)

type fakeUnlockSession struct {
	writes  int
	command uint32
	payload []byte
	header  lan.Header
	body    []byte
	err     error
}

func (s *fakeUnlockSession) Send(command uint32, _ []byte, payload []byte) error {
	s.writes++
	s.command = command
	s.payload = payload
	return nil
}
func (s *fakeUnlockSession) Recv(time.Duration) (lan.Header, []byte, error) {
	return s.header, s.body, s.err
}

func TestUnlockIsOneExplicitDP148Write(t *testing.T) {
	session := &fakeUnlockSession{header: lan.Header{Cmd: 7, HasReturnCode: true, ReturnCode: 0}}
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	if err := issueUnlock(ctx, session, "fake-device"); err != nil {
		t.Fatal(err)
	}
	var body struct {
		Device string         `json:"devId"`
		DPS    map[string]any `json:"dps"`
	}
	if err := json.Unmarshal(session.payload, &body); err != nil {
		t.Fatal(err)
	}
	if session.writes != 1 || session.command != 7 || body.Device != "fake-device" || len(body.DPS) != 1 || body.DPS["148"] != true {
		t.Fatal("opening request differed from verified scene command")
	}
}

func TestUnconfirmedUnlockIsNotRetried(t *testing.T) {
	session := &fakeUnlockSession{err: context.DeadlineExceeded}
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	if err := issueUnlock(ctx, session, "fake-device"); err == nil || err.Error() != "delivery_unknown" {
		t.Fatal("timeout misreported as success")
	}
	if session.writes != 1 {
		t.Fatal("physical action was replayed")
	}
	session = &fakeUnlockSession{header: lan.Header{Cmd: 7, HasReturnCode: true, ReturnCode: 1}}
	if err := issueUnlock(ctx, session, "fake-device"); err == nil || err.Error() != "rejected" {
		t.Fatal("negative acknowledgement accepted")
	}
}

func TestUnlockOptInAndCommandGuards(t *testing.T) {
	calls := 0
	handler := commandHandler{execute: func(context.Context, config) error { calls++; return nil }}
	cfg := fixtureConfig()
	command := bridgeCommand{Action: "unlock"}
	if handler.handle(context.Background(), cfg, command) != "disabled" || calls != 0 {
		t.Fatal("default settings could open door")
	}
	cfg.Unlock = true
	if handler.handle(context.Background(), cfg, bridgeCommand{Action: "anything_else"}) != "unsupported_command" || calls != 0 {
		t.Fatal("arbitrary command executed")
	}
	if reason := handler.handle(context.Background(), cfg, command); reason != "" || calls != 1 {
		t.Fatal("explicit command was not dispatched")
	}
	if handler.handle(context.Background(), cfg, command) != "busy" || calls != 1 {
		t.Fatal("rapid duplicate command executed")
	}
	cfg.Protocol = "3.4"
	if err := unlockDevice(context.Background(), cfg); err == nil || err.Error() != "unsupported_protocol" {
		t.Fatal("unsupported wire protocol was used")
	}
}
