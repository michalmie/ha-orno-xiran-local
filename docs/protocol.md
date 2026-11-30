# Transport and validation

The bridge uses Tuya's encrypted local TCP signalling (port 6668), a local
ICE/STUN exchange and authenticated KCP media transport. The device's native P2P
password authenticates this media connection; it is not interchangeable with the
16-byte local key. The bridge accepts a media peer only when its IP matches the
configured LAN device. It supplies no cloud signaller or relay configuration.

The vendored client supports Tuya protocol 3.3/3.4/3.5; only 3.3 has been verified
on this XIRAN. H.264 dimensions come from a parsed SPS, because model-specific
header fields proved unreliable. Native FU-A payloads are passed to RTP without
double packetization. Incoming 16 kHz mono PCM is encoded locally as AAC-LC using
the existing HA FFmpeg binary, so HA's HLS player can retain the audio track.
No FFmpeg binary is redistributed. Unsupported input audio formats are not decoded.

The sidecar binds an ephemeral RTSP port on `127.0.0.1`, requires an unguessable
path token and receives credentials on stdin. Stdin closure or SIGTERM stops it.
Native sessions start only for authenticated RTSP consumers and stop after a
five-second idle grace period. It reconnects on native transport failure while
consumers remain, reports fixed error codes and media
metadata, and never writes plaintext media to disk. HA manages the process and
uses its built-in ffmpeg/stream integrations for snapshots and playback.

## Hardware validation, 2026-11-30

- One ORNO XIRAN OR-VID-MA-1079/B, private IPv4, protocol 3.3.
- One-time EU Tuya login, device selection and credential retrieval.
- Fresh sessions from cached credentials without runtime cloud API calls.
- The public bridge's credential probe received valid SPS/PPS.
- ffprobe identified H.264 and AAC-LC tracks; ffmpeg decoded 30 live frames.
- Stream dimensions depend on the device's current mode; the new bridge test
  reported 1280×720. Do not assume a fixed resolution.
- Sidecar process exit verified on parent stdin closure.

Tests were performed from a Home Assistant 2026.11.3 container on amd64, while
the monitor still had internet access. arm64 is cross-compiled and has no hardware
validation yet. Automated HA tests use the 2026.10.4 baseline.

## Still required before claiming fully offline doorbell support

1. With an owner present, block the monitor's WAN access and power-cycle it.
2. Check a fresh video session, audio reception and reconnection over a longer period.
3. Identify and validate a local ring event while pressing the physical button.
4. Validate microphone transport and audible output at the outdoor unit.
5. Investigate unlocking separately with explicit owner control; do not infer DP
   numbers or send actuator commands during discovery.

This release implements none of the last three device functions. There is no
fallback that silently routes failed local playback through Tuya.
