# Third-party notices

`bridge/internal/lan/` and the audio conversion in `bridge/g711.go` derive from
[thekoma/aventproxy](https://github.com/thekoma/aventproxy), MIT, copyright (c) 2026
thekoma, including work attributed upstream to LeonardPitzu. The original license
is kept at `bridge/internal/lan/LICENSE` and shipped as `licenses/aventproxy-LICENSE`.
Local modifications enforce the configured media peer and adapt the transport to
an HA-managed, local RTSP receiver.

Tuya Smart's public application identity and signing algorithm were researched
using [blakadder/tuya-uncover](https://github.com/blakadder/tuya-uncover) (CC0) and
[nalajcie/tuya-sign-hacking](https://github.com/nalajcie/tuya-sign-hacking). Embedded
application signing material identifies the shared app, not an individual user.

The bridge uses gortsplib, mediacommon, Pion libraries, kcp-go and their dependencies.
The Go module versions are pinned in `bridge/go.mod` and `bridge/go.sum`.
`scripts/collect_licenses.py` copies module and Go runtime notices into each binary
release. Home Assistant and its Python dependencies are provided by the user's
installation, not redistributed in this ZIP.

ORNO, XIRAN, Tuya and Home Assistant names identify compatibility. The project icon
is original artwork; this integration is not endorsed by those organizations.
