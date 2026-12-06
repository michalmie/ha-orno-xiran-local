# Local events and controls — 0.2 beta

The local listener received unsolicited Tuya STATUS messages containing DP 154
and DP 231 on the tested XIRAN. Tuya documents DP 154 as the doorbell-picture
report and DP 148 as the `accessory_lock` boolean in its
[doorbell solution reference](https://developer.tuya.com/en/docs/iot-device-dev/doorbell_solution?id=Kayamyivh15ox).
The owner's existing opening rule was queried read-only and contained the action
`dpIssue`, targeting the same doorphone with `148: true`. No rule was executed.

The ring parser accepts non-empty DP 154 image reports from unsolicited command
8, discards status-query replies, debounces bursts and retains a bounded cache of
64 image digests across reconnects. No device-clock age check is required, since
an offline device may not have NTP. The initial query response is consumed during
the LAN handshake, rather than treated as a new ring. Image bodies/URLs are never
included in HA events or diagnostics. A controlled physical button correlation
and a WAN-blocked test remain pending; DP 231 is not treated as a ring because
its meaning has not been established.

Local opening is deliberately opt-in. A button sends one authenticated local
protocol-3.3 command 7, with a JSON payload containing only DP `148: true`, the
configured device ID and a timestamp. Nonzero return codes and explicit errors
are rejected. A missing acknowledgement is reported as uncertain delivery and
never causes an automatic retry. A valid acknowledgement indicates transport
acceptance, not a measured physical lock position, so this is a button rather
than a lock entity. There is no automatic opening, polling write or shutdown
write. Command tests use a fake receiver; no relay has been physically actuated.

HA sends explicit commands to its child over the existing private stdin pipe.
Only a fixed `unlock` action with a bounded request identifier is accepted, and
both HA and the child enforce the opt-in. Unknown commands and rapid repeated
requests cannot issue device commands. Credentials are not copied into command
arguments or dashboard configuration. There is no new network control endpoint.

## Gate 2 reports

On 6 December 2026, a read-only LAN session observed six unsolicited command 8
reports from the tested OR-VID-MA-1079/B. Three presses of **Gate 2** each produced
a boolean DP 233 `true` followed about two seconds later by `false`. The bridge
emits one event at the start of each pulse and tracks the release across LAN
reconnects. The configured Home Assistant action stays disabled until selected
in the integration options. The test listener issued no datapoint writes.
The report indicates Gate 2 activation. The monitor's `App_unlock` setting can
also route app commands to that output. If you use that setting, include the app
in the initial notification test.

## Remaining two-way speech work

The upstream protocol research identifies native IOCtrl command 8 as the
speaker start/stop control. The current native transport has only a verified
receive path. Outgoing KCP conversation selection, audio frame layout, codec
description and talk stop behaviour still need an original-app microphone
capture. Implementing a guessed packet layout would not establish working speech.

At the next supervised test, record a short original-app talk session, identify
those outbound packets, and then implement a bounded sender plus an authenticated
HA microphone path. Verify the outdoor speaker, microphone-off behaviour,
disconnect cleanup and that merely opening video never enables the microphone.
No microphone button or unverified audio sender is advertised in this beta.
