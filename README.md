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
| Local doorbell events | Beta: native HA event from LAN DP 154 reports |
| Record on ring | Opt-in MP4 recording to HA media storage |
| Microphone / outgoing speech | Not implemented |
| Local door or gate opening | Beta, opt-in: DP 148; physical verification pending |
| External gate control from the monitor | Opt-in via local Gate 2 reports or a Home Assistant contact input |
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

The integration creates a camera, a connection binary sensor, a resolution sensor
and a local doorbell event entity. The event type is `ring`; its attributes do not
include the image URL or raw device payload.
Add the camera to a standard HA camera card. Incoming audio playback depends on
the browser and HA's stream player. The camera connects on demand for playback,
snapshots or recording. Five seconds after the last RTSP consumer disconnects,
it releases the monitor. HA can keep its stream open for about 30 seconds after
you leave the player. Disable camera stream preloading to allow standby. The
connection sensor is off during standby; the camera remains available to open.

## Record when the doorbell rings

In **ORNO XIRAN Local → Configure**, enable **Record when the doorbell rings**
and set **Clip duration (seconds)**. Recording is off by default and the default
duration is 30 seconds. A local ring starts the camera on demand. Home Assistant's
`camera.record` action saves a timestamped MP4 to its media directory, typically
`/media`. Open **Media → My media** to view the clips. An SD card is unnecessary.

Home Assistant starts one clip at a time. Additional rings during a recording
still update the doorbell event entity. Recordings accumulate until you remove them.

## Local doorbell and opening (0.2 beta)

A separate read-only LAN connection listens for doorbell-picture reports on DP 154.
It remains connected while video is in standby and sends no preview/talk commands.
Device-clock skew does not suppress events, and repeated images are deduplicated.
The local reports were observed on this XIRAN; a coordinated physical button test
and operation with the monitor's WAN blocked remain pending.

**Local opening is disabled by default.** Enabling it in Configure creates an
**Open door locally** button. It sends a single DP 148 `true` write over LAN,
matching the owner's existing Tuya opening rule and the documented `accessory_lock`
function. Only protocol 3.3 is supported for this command. No command is sent
on startup, reconnect, polling or shutdown; uncertain delivery is never retried.
No lock-position state is invented. Use a dashboard confirmation when placing
the button on a dashboard. Leave it disabled until an owner can verify the gate;
the physical relay has not been actuated during development. Existing configured
HA/Tuya opening actions are not automatically replaced by this beta.

Two-way speech is still pending: the native speaker control is known, but the
outgoing KCP audio framing/channel must be captured from the original app before
a microphone control can be implemented and validated.

## Open an external gate from the monitor

1. In **ORNO XIRAN Local → Configure**, enable **Control an external gate**.
2. Select **Gate 2 via LAN** as the source. It uses the monitor's existing LAN
   connection. Three physical presses on the tested OR-VID-MA-1079/B each
   produced a local DP 233 pulse. Other models or firmware may report differently.
3. Select a `cover` to open, a pulse-operated `switch`, a `button` to press or
   a `script` to run.

For a pulse-operated switch, the integration selects the garage-door contact
sensor when there is exactly one on the same device. Otherwise, choose the
position sensor in the next step. It must report `off` when the gate is physically
closed. The integration toggles the switch only in that state and ignores repeat
requests for ten seconds after sending the command. The other targets still use
a two-second interval. The opening action starts disabled.

For a switch whose position sensor is unavailable or unreliable, enable **Toggle
switch without checking gate position** in the target form. A pulse can open,
stop or close the gate depending on its position. The ten-second interval still
applies.

Existing setups can use **External contact sensor** as the source. Select the
`binary_sensor` that reads the monitor's dry contact. The default trigger is
`off` → `on`. Set the inverted option when a press changes the state from `on`
to `off`. Reload the integration if you rename the contact sensor entity.
[ORNO installation manual, pp. 4–9](https://files.orno.pl/support/ManualsUserPDF/ORNO/PL/OR-VID-MA-1079_manual_PL.pdf#page=4)

## What “local” means here

After provisioning, the bridge connects directly to the configured private device
address. It does not call Tuya APIs, use a cloud relay or refresh cloud credentials.
The RTSP output binds only to HA's loopback interface and uses a random URL token.
Binary files are included in the release; there are no runtime binary downloads.

This does **not** establish that the device itself is independent of Tuya. Tests
so far ran with the device's internet connection enabled. Operation after a device
power cycle with WAN blocked, long-term credential validity, ring events and
outgoing speech remain unverified. Keep existing notifications until the local ring entity has been verified
with the physical button on your own firmware.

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
- **Ring unavailable:** the local event listener has not connected yet.
- **No opening button:** local opening is disabled by default; enable it only for a supervised test.
- **No microphone button:** native outgoing audio still needs an original-app capture.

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
