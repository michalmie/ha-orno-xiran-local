package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"strconv"
	"sync"
	"time"

	"github.com/michalmie/ha-orno-xiran-local/bridge/internal/lan"
)

// The existing owner's Tuya rule targets this exact doorphone with DP 148=true.
// Tuya documents DP 148 as accessory_lock. This is opt-in and never polled,
// automatically retried, sent on startup, or sent on shutdown.
func unlockPayload(deviceID string, at time.Time) []byte {
	value, _ := json.Marshal(map[string]any{"devId": deviceID, "uid": deviceID, "t": strconv.FormatInt(at.Unix(), 10), "dps": map[string]bool{"148": true}})
	return value
}

type unlockSession interface {
	Send(uint32, []byte, []byte) error
	Recv(time.Duration) (lan.Header, []byte, error)
}

func issueUnlock(ctx context.Context, session unlockSession, deviceID string) error {
	// One write only. If delivery or acknowledgement is uncertain, report that
	// uncertainty rather than replaying a physical opening command.
	if session.Send(7, nil, unlockPayload(deviceID, time.Now())) != nil {
		return errors.New("delivery_unknown")
	}
	deadline, _ := ctx.Deadline()
	for ctx.Err() == nil {
		header, body, err := session.Recv(time.Until(deadline))
		if err != nil {
			return errors.New("delivery_unknown")
		}
		if header.Cmd != 7 {
			continue
		}
		if header.HasReturnCode && header.ReturnCode != 0 {
			return errors.New("rejected")
		}
		var document map[string]any
		if bytes.Contains(body, []byte("data unvalid")) {
			return errors.New("rejected")
		}
		if len(body) > 0 {
			if json.Unmarshal(body, &document) != nil {
				return errors.New("delivery_unknown")
			}
			if document["Error"] != nil || document["error"] != nil || document["success"] == false {
				return errors.New("rejected")
			}
		}
		if header.HasReturnCode || len(body) > 0 {
			return nil
		}
		return errors.New("delivery_unknown")
	}
	return errors.New("delivery_unknown")
}

func unlockDevice(ctx context.Context, cfg config) error {
	if !cfg.Unlock {
		return errors.New("disabled")
	}
	if cfg.Protocol != "3.3" {
		return errors.New("unsupported_protocol")
	}
	life, cancel := context.WithTimeout(ctx, 8*time.Second)
	defer cancel()
	session, err := lan.Dial(life, cfg.Host, cfg.DeviceID, cfg.LocalKey, lan.V33)
	if err != nil {
		return errors.New("cannot_connect")
	}
	defer session.Close()
	stop := context.AfterFunc(life, func() { _ = session.Close() })
	defer stop()
	return issueUnlock(life, session, cfg.DeviceID)
}

type bridgeCommand struct {
	ID     string `json:"id"`
	Action string `json:"action"`
}
type commandHandler struct {
	mu      sync.Mutex
	last    time.Time
	execute func(context.Context, config) error
}

func (h *commandHandler) handle(ctx context.Context, cfg config, command bridgeCommand) string {
	if command.Action != "unlock" {
		return "unsupported_command"
	}
	if !cfg.Unlock {
		return "disabled"
	}
	if !h.mu.TryLock() {
		return "busy"
	}
	defer h.mu.Unlock()
	if !h.last.IsZero() && time.Since(h.last) < 3*time.Second {
		return "busy"
	}
	h.last = time.Now()
	if err := h.execute(ctx, cfg); err != nil {
		return err.Error()
	}
	return ""
}

func readCommands(ctx context.Context, cfg config, input *bufio.Reader, out *reporter, cancel context.CancelFunc) {
	defer cancel()
	handler := &commandHandler{execute: unlockDevice}
	for {
		line, err := input.ReadSlice('\n')
		if err != nil {
			return
		}
		var command bridgeCommand
		if json.Unmarshal(line, &command) != nil || len(command.ID) != 32 {
			continue
		}
		if _, err := hex.DecodeString(command.ID); err != nil {
			continue
		}
		go func() {
			reason := handler.handle(ctx, cfg, command)
			out.emit(map[string]any{"type": "command_result", "id": command.ID, "ok": reason == "", "error": reason})
		}()
	}
}
