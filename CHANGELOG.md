# Changelog

## 0.2.0b6 — 2026-12-10

- Add **Record when the doorbell rings** in the integration options. Home Assistant
  records a timestamped MP4 to its media storage using the local camera and ring
  event. Recording is off by default, with a configurable 30-second clip duration.
- Start one clip at a time while continuing to publish each local ring event.

## 0.2.0b5 — 2026-12-06

- Add an opt-in switch toggle mode for gates with an unreliable or missing
  position sensor. Keep the ten-second interval between pulses and use the
  sensor check by default.

## 0.2.0b4 — 2026-12-06

- Select a pulse-operated switch as the gate target directly in the integration
  options. When the switch already has one garage-door contact sensor on the
  same device, the integration selects it automatically.
- Toggle the switch only when its contact sensor reports closed. Ignore repeat
  requests for ten seconds after sending the command.

## 0.2.0b3 — 2026-12-06

- Add **Gate 2 via LAN** as a source for the external gate action. Three presses
  on the tested XIRAN OR-VID-MA-1079/B each produced a local DP 233 pulse.
- Use one event per pulse. Existing contact sensor configurations retain their
  source and the opening action remains opt-in.

## 0.2.0b2 — 2026-12-06

- Add opt-in external gate control from a Home Assistant binary sensor connected
  to the monitor's dry contact. Open a cover, press a button or run a script.
- Support either contact polarity. Require a fresh input edge while Home Assistant
  is running and ignore repeat edges within two seconds.

External gate control was tested in Home Assistant with simulated inputs. The
physical monitor contact and gate installation still need an on-site test.

## 0.2.0b1 — 2026-11-30

- Add a native HA doorbell event entity using read-only local DP 154 reports.
- Keep event listening separate from on-demand video, without opening a preview.
- Add opt-in local opening via the verified DP 148 accessory-lock command.
- Send opening commands once and report uncertain delivery without retrying.
- Add command guards and HA/Go tests; opening remains disabled by default.

Beta limits: physical ring correlation, relay actuation and WAN-blocked validation
are pending. Native microphone transmission needs an original-app capture and is
not included. Existing Tuya opening controls remain available.

## 0.1.1 — 2026-11-30

- Connect to the monitor only when a live viewer or snapshot requests media.
- Release the native session and audio encoder after the last RTSP consumer leaves.
- Keep the HA camera available in standby, with the connection sensor off.
- Add tests for shared viewers, idle shutdown, reconnect and invalid-token isolation.

## 0.1.0 — 2026-11-30

- Add a Polish/English UI setup flow with one-time Tuya provisioning and manual credentials.
- Add a local H.264 camera and incoming audio through a packaged native bridge.
- Add connection and resolution diagnostics, reconfiguration and audio options.
- Bundle verified binaries for Linux amd64/arm64, checksums and license notices.
- Add HA config-flow/platform tests, native transport tests and release workflows.

Experimental: one XIRAN model tested. Ring events, outgoing speech, unlocking and
device cold-start with WAN blocked are not included or confirmed.
