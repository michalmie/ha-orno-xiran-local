# Build, test and publish

Use Python 3.14 and Go 1.26.2 or newer. No real credentials are needed for tests.

```sh
uv sync --frozen
uv run ruff check custom_components tests scripts
uv run ruff format --check custom_components tests scripts
uv run pytest -q
cd bridge
go test -race ./...
go vet ./...
cd ..
python3 scripts/build.py
python3 scripts/collect_licenses.py
python3 scripts/package.py
```

The build script cross-compiles static Linux amd64 and arm64 executables into the
integration directory. Packaging checks the versions, ELF architecture and all
required files, creates `checksums.json`, then produces `dist/orno_xiran_local.zip`
with `manifest.json` at the ZIP root as required by HACS `zip_release`.
`dist/SHA256SUMS` describes the archive. Generated executables and archives are not
committed. Never add your HA configuration or captures to this repository.

## GitHub publication

The prepared metadata uses `michalmie/ha-orno-xiran-local`. If publishing elsewhere,
update manifest documentation/issue links, codeowners and README installation URL.
Create a public repository with issues enabled, a description and topics such as
`home-assistant`, `hacs`, `tuya`, `doorbell` and `orno`.

Run and review CI before publishing. The release workflow is manually triggered:
it validates the requested version against `manifest.json`, runs Python and Go
checks, builds both binaries, collects licenses, and creates a **draft release**
with the HACS ZIP. Review its assets and notes before publishing the draft. A Git
tag alone is not enough for HACS ZIP installation.

The repository can then be installed through HACS **Custom repositories**. Inclusion
in HACS's default catalog requires a separate submission and review; follow the
[official default-repository process](https://www.hacs.xyz/docs/publish/include/).
Do not describe a custom repository as already accepted into that catalog.

For hardware bug reports, provide the monitor model/firmware, HA version and
architecture, sanitized diagnostics and whether the monitor had WAN access. Do
not attach raw packet captures or configuration entries. Features that move a
gate or unlock a door require a separately reviewed, owner-controlled test.
