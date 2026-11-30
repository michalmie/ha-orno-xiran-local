"""Create the HACS release ZIP from an explicit allowlist, never the workspace."""

import hashlib
import json
import re
import shutil
import struct
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/orno_xiran_local"


def main() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    version = manifest["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:b\d+)?", version):
        raise SystemExit("Invalid release version")
    checksums = {}
    for arch, machine in (("amd64", 62), ("arm64", 183)):
        relative = f"bin/linux_{arch}/xiran-bridge"
        content = (COMPONENT / relative).read_bytes()
        if content[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", content, 18)[0] != machine:
            raise SystemExit(f"Invalid Linux {arch} executable")
        checksums[relative] = hashlib.sha256(content).hexdigest()
    for name in ("Go-LICENSE", "aventproxy-LICENSE", "modules.json"):
        if not (COMPONENT / "licenses" / name).is_file():
            raise SystemExit("Collect third-party notices before packaging")
    (COMPONENT / "checksums.json").write_text(json.dumps(checksums, indent=2) + "\n")
    for name in ("LICENSE", "THIRD_PARTY.md"):
        shutil.copyfile(ROOT / name, COMPONENT / name)
    files = sorted(COMPONENT.glob("*.py"))
    files += [
        COMPONENT / name for name in ("manifest.json", "strings.json", "checksums.json", "LICENSE", "THIRD_PARTY.md")
    ]
    for folder in ("translations", "brand", "licenses", "bin"):
        files += sorted(path for path in (COMPONENT / folder).rglob("*") if path.is_file())
    for path in files:
        if path.is_symlink() or path.name.endswith((".private.json", ".pyc")) or path.name.startswith("."):
            raise SystemExit("Unexpected file in release input")
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    target = output / "orno_xiran_local.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            info = zipfile.ZipInfo(path.relative_to(COMPONENT).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
            mode = 0o755 if "bin" in path.relative_to(COMPONENT).parts else 0o644
            info.external_attr = (0o100000 | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (output / "SHA256SUMS").write_text(f"{digest}  {target.name}\n")
    print(f"Packaged {version}: {len(files)} files, {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
