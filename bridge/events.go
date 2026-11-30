package main

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"net"
	"strconv"
	"time"

	"github.com/michalmie/ha-orno-xiran-local/bridge/internal/lan"
)

// DP 154 is Tuya's read-only doorbell-picture report, observed on this XIRAN.
// A coordinated physical press test remains pending. Never export image data.
type ringDetector struct {
	seen     map[[32]byte]time.Time
	received time.Time
}

func (d *ringDetector) accept(command uint32, payload []byte, now time.Time) bool {
	if command != 8 {
		return false
	} // unsolicited STATUS only, never query replies
	var message struct {
		DPS map[string]json.RawMessage `json:"dps"`
		T   json.RawMessage            `json:"t"`
	}
	if json.Unmarshal(payload, &message) != nil {
		return false
	}
	var picture string
	if json.Unmarshal(message.DPS["154"], &picture) != nil || picture == "" {
		return false
	}
	raw := string(message.T)
	var quoted string
	if json.Unmarshal(message.T, &quoted) == nil {
		raw = quoted
	}
	_, err := strconv.ParseInt(raw, 10, 64)
	if err != nil {
		return false
	}
	// Freshness is based on a live unsolicited STATUS, not the device clock:
	// a monitor with WAN/NTP blocked can legitimately have an incorrect clock.
	// Dial has already consumed the initial query response. Keep the last image
	// digest across reconnects so a repeated snapshot is not a new visitor.
	digest := sha256.Sum256([]byte(picture))
	if _, seen := d.seen[digest]; seen {
		return false
	}
	if !d.received.IsZero() && now.Sub(d.received) < 2*time.Second {
		return false
	}
	if d.seen == nil {
		d.seen = make(map[[32]byte]time.Time)
	}
	if len(d.seen) >= 64 {
		var oldest [32]byte
		first := true
		for key, at := range d.seen {
			if first || at.Before(d.seen[oldest]) {
				oldest = key
				first = false
			}
		}
		delete(d.seen, oldest)
	}
	d.seen[digest], d.received = now, now
	return true
}

func monitorEvents(ctx context.Context, cfg config, out *reporter) {
	detector := &ringDetector{}
	delay := 2 * time.Second
	for ctx.Err() == nil {
		connected := listenEvents(ctx, cfg, out, detector)
		if ctx.Err() != nil {
			return
		}
		out.emit(map[string]any{"type": "events_status", "connected": false})
		if connected {
			delay = 2 * time.Second
		}
		select {
		case <-ctx.Done():
			return
		case <-time.After(delay):
		}
		delay = min(delay*2, 60*time.Second)
	}
}

func listenEvents(ctx context.Context, cfg config, out *reporter, detector *ringDetector) bool {
	version, _ := lan.ParseVersion(cfg.Protocol)
	setup, cancel := context.WithTimeout(ctx, 12*time.Second)
	session, err := lan.Dial(setup, cfg.Host, cfg.DeviceID, cfg.LocalKey, version)
	cancel()
	if err != nil {
		return false
	}
	defer session.Close()
	stop := context.AfterFunc(ctx, func() { _ = session.Close() })
	defer stop()
	out.emit(map[string]any{"type": "events_status", "connected": true})
	heartbeat := time.Now().Add(lan.HeartbeatInterval)
	for ctx.Err() == nil {
		header, payload, err := session.Recv(time.Until(heartbeat))
		var networkError net.Error
		if err != nil && !(errors.As(err, &networkError) && networkError.Timeout()) {
			return true
		}
		if err == nil && detector.accept(header.Cmd, payload, time.Now()) {
			out.emit(map[string]any{"type": "doorbell", "event_type": "ring", "timestamp": time.Now().UTC().Format(time.RFC3339Nano)})
		}
		if !time.Now().Before(heartbeat) {
			if session.Heartbeat() != nil {
				return true
			}
			heartbeat = time.Now().Add(lan.HeartbeatInterval)
		}
	}
	return true
}
