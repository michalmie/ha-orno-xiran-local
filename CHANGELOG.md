# Changelog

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
