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

// Preserve event history across LAN reconnects.
type statusDetector struct {
	seen       map[[32]byte]time.Time
	lastRing   time.Time
	gateActive bool
}

func (d *statusDetector) accept(command uint32, payload []byte, now time.Time) (ring, gate2 bool) {
	if command != 8 {
		return false, false
	} // unsolicited STATUS only, never query replies
	var message struct {
		DPS map[string]json.RawMessage `json:"dps"`
		T   json.RawMessage            `json:"t"`
	}
	if json.Unmarshal(payload, &message) != nil {
		return false, false
	}
	return d.acceptRing(message.DPS["154"], message.T, now), d.acceptGate2(message.DPS["233"])
}

// DP 154 is Tuya's doorbell-picture report. Never export image data.
func (d *statusDetector) acceptRing(image, timestamp json.RawMessage, now time.Time) bool {
	var picture string
	if json.Unmarshal(image, &picture) != nil || picture == "" {
		return false
	}
	raw := string(timestamp)
	var quoted string
	if json.Unmarshal(timestamp, &quoted) == nil {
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
	if !d.lastRing.IsZero() && now.Sub(d.lastRing) < 2*time.Second {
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
	d.seen[digest], d.lastRing = now, now
	return true
}

// The XIRAN OR-VID-MA-1079/B reports a boolean DP 233 pulse for Gate 2.
func (d *statusDetector) acceptGate2(state json.RawMessage) bool {
	switch string(state) {
	case "true":
		wasActive := d.gateActive
		d.gateActive = true
		return !wasActive
	case "false":
		d.gateActive = false
	}
	return false
}

func monitorEvents(ctx context.Context, cfg config, out *reporter) {
	detector := &statusDetector{}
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

func listenEvents(ctx context.Context, cfg config, out *reporter, detector *statusDetector) bool {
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
		if err == nil {
			now := time.Now()
			ring, gate2 := detector.accept(header.Cmd, payload, now)
			if ring {
				out.emit(map[string]any{"type": "doorbell", "event_type": "ring", "timestamp": now.UTC().Format(time.RFC3339Nano)})
			}
			if gate2 {
				out.emit(map[string]any{"type": "gate_2"})
			}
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
