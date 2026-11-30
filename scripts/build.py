"""Build static sidecars; release installation never downloads an executable."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/orno_xiran_local"


def main() -> None:
    version = json.loads((COMPONENT / "manifest.json").read_text())["version"]
    for arch in ("amd64", "arm64"):
        output = COMPONENT / f"bin/linux_{arch}/xiran-bridge"
        output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["go", "build", "-trimpath", "-ldflags", f"-s -w -X main.version={version}", "-o", str(output), "."],
            cwd=ROOT / "bridge",
            env={**os.environ, "CGO_ENABLED": "0", "GOOS": "linux", "GOARCH": arch},
            check=True,
        )
        output.chmod(0o755)
        print(f"Built Linux {arch}")


if __name__ == "__main__":
    main()
