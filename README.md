# ORNO XIRAN Local

![ORNO XIRAN Local](custom_components/orno_xiran_local/brand/icon.png)

A Home Assistant custom integration for receiving video and audio from a Tuya-based
ORNO XIRAN doorphone over the local network. Install it through HACS as an **integration**.
It does not require a separate Supervisor app or an external go2rtc installation.

[Polska instrukcja](docs/README.pl.md) · [Protocol and limitations](docs/protocol.md)

**Initial experimental release.** Tested with one ORNO XIRAN OR-VID-MA-1079/B.
Other Tuya doorphones and firmware versions are not confirmed compatible.

| Feature | Status |
| --- | --- |
| Local H.264 camera, snapshots and HA streaming | Implemented; live video decode verified |
| Incoming audio | Implemented: PCM 16 kHz to AAC-LC through local FFmpeg |
| One-time Tuya credential retrieval | Implemented; EU account verified |
| Manual credentials with no cloud requests | Implemented |
| Connection and resolution entities | Implemented |
| Ring button events | Not implemented |
| Microphone / outgoing speech | Not implemented |
| Door or gate unlocking | Not implemented |
| Restarting the device with its WAN access blocked | Not yet verified |

## Requirements

- Home Assistant **2026.10.4 or newer**, on Linux **amd64** or **arm64**.
- A compatible monitor reachable from HA over its private IPv4 address.
- TCP 6668 and bidirectional UDP between HA and the monitor. Discovery optionally
  listens on UDP 6666/6667 on the same subnet. No router port forwarding is needed.
- Either a Tuya account for the one-time setup, or the device ID, local key,
  **P2P password** and Tuya user ID (UID) already obtained for your own device.

The P2P password, local key and account password are three different values.
A local key alone is insufficient for this native media transport.

## Install with HACS

1. Open **HACS → ⋮ → Custom repositories**.
2. Add `https://github.com/michalmie/ha-orno-xiran-local`, category **Integration**.
3. Download **ORNO XIRAN Local** and restart Home Assistant.
4. Open **Settings → Devices & services → Add integration → ORNO XIRAN Local**.

[Open this repository in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=michalmie&repository=ha-orno-xiran-local&category=integration).

HACS installs the `orno_xiran_local.zip` release asset, including both Linux binaries
and their checksums. Installing only a GitHub source archive will not work without
building the bridge. Custom-repository installation does not mean inclusion in the
default HACS catalog. See the [official HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/).

For manual installation, extract the release ZIP into
`/config/custom_components/orno_xiran_local/`, then restart HA.

## Configure

Choose **Get credentials from Tuya (once)** to log in, select your doorphone and
enter its current LAN address. The account password, cookies and account session
are used in memory during setup and are not saved in the integration entry.
The EU region has been tested; other listed regions are experimental. Accounts
requiring CAPTCHA or additional verification may need manual setup.

Choose **I already have device credentials** to configure without cloud requests.
Enter the device ID, local key, P2P password and UID. Protocol 3.3 is verified on
the tested XIRAN; 3.4 and 3.5 are available but unverified on XIRAN hardware.
Setup must receive valid H.264 parameter sets before it creates an entry.

Reserve the monitor's address in DHCP. Use the integration's **Reconfigure** menu
after an address change; blank credential fields retain the existing keys.
Re-pairing or resetting the monitor can invalidate those keys. **Configure** lets
you enable or disable incoming audio.

The integration creates a camera, a connection binary sensor and a resolution sensor.
Add the camera to a standard HA camera card. Incoming audio playback depends on
the browser and HA's stream player. The camera connects on demand for live playback
or a requested snapshot. Five seconds after the last RTSP consumer disconnects,
it releases the monitor. HA can keep its stream open for about 30 seconds after
you leave the player. Disable camera stream preloading to allow standby. The
connection sensor is off during standby; the camera remains available to open.
Video is streamed, not recorded by this integration.

## What “local” means here

After provisioning, the bridge connects directly to the configured private device
address. It does not call Tuya APIs, use a cloud relay or refresh cloud credentials.
The RTSP output binds only to HA's loopback interface and uses a random URL token.
Binary files are included in the release; there are no runtime binary downloads.

This does **not** establish that the device itself is independent of Tuya. Tests
so far ran with the device's internet connection enabled. Operation after a device
power cycle with WAN blocked, long-term credential validity, ring events and
outgoing speech remain unverified. Do not replace an existing doorbell automation
with this integration expecting offline ring notifications.

Home Assistant stores the required device credentials in its normal configuration
entry storage; protect your HA configuration and backups accordingly. Downloaded
integration diagnostics contain only connection state and media counters, with no
keys, device ID, IP address or stream token.

## Troubleshooting and removal

- **No valid video:** check the current monitor IP, all four credential fields,
  LAN firewall rules and protocol version. Stop other test clients while diagnosing.
- **Missing bridge / checksum error:** reinstall the HACS release, rather than a
  source archive. Check that your HA architecture is supported.
- **No discovered IP:** discovery is optional. Enter the DHCP address manually;
  discovery does not cross VLAN boundaries.
- **No ring entity or microphone button:** these features are not included in this release.

Delete the entry in **Devices & services** to stop its local bridge. Remove the
repository in HACS and restart HA to uninstall the code. This does not reset or
unpair the monitor from Tuya. Existing Tuya/WebRTC integrations are separate.

## Development, credits and license

See [CONTRIBUTING.md](CONTRIBUTING.md) for builds, tests and publishing a release.
The source is MIT licensed. The native transport derives from
[thekoma/aventproxy](https://github.com/thekoma/aventproxy), with work credited there
to LeonardPitzu. Public Tuya Smart signing information comes from
[blakadder/tuya-uncover](https://github.com/blakadder/tuya-uncover) and
[nalajcie/tuya-sign-hacking](https://github.com/nalajcie/tuya-sign-hacking).
Original notices are retained in [THIRD_PARTY.md](THIRD_PARTY.md) and the release's
`licenses/` directory. This is an independent project, unaffiliated with ORNO or Tuya.
