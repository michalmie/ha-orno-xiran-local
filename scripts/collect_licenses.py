"""Collect module notices from downloaded modules, including Go's runtime license."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "custom_components/orno_xiran_local/licenses"


def json_stream(text: str):
    decoder = json.JSONDecoder()
    while text.strip():
        text = text.lstrip()
        value, offset = decoder.raw_decode(text)
        yield value
        text = text[offset:]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--metadata", type=Path, help="Pre-generated go list -m -json all output")
    parser.add_argument("--module-cache", type=Path, help="Remap /cache/mod when building with Docker")
    parser.add_argument("--go-license", type=Path)
    args = parser.parse_args()
    DESTINATION.mkdir(parents=True, exist_ok=True)
    if not args.metadata:
        subprocess.run(["go", "mod", "download", "all"], cwd=ROOT / "bridge", check=True)
    text = (
        args.metadata.read_text()
        if args.metadata
        else subprocess.check_output(["go", "list", "-m", "-json", "all"], cwd=ROOT / "bridge", text=True)
    )
    index = []
    for module in json_stream(text):
        if module.get("Main"):
            continue
        if not module.get("Dir"):
            raise SystemExit(f"Run go mod download all before collecting notices: {module['Path']}")
        source = Path(module["Dir"])
        if args.module_cache:
            source = args.module_cache / source.relative_to("/cache/mod")
        notices = [
            path
            for path in source.iterdir()
            if path.is_file() and path.name.upper().startswith(("LICENSE", "LICENCE", "NOTICE", "COPYING"))
        ]
        if not notices:
            raise SystemExit(f"Missing license: {module['Path']}")
        name = module["Path"].replace("/", "_") + "@" + module["Version"]
        destination = DESTINATION / name
        destination.mkdir(exist_ok=True)
        for path in sorted(notices):
            shutil.copyfile(path, destination / path.name)
        index.append({"module": module["Path"], "version": module["Version"], "notices": name})
    license_path = args.go_license
    if license_path is None:
        license_path = Path(subprocess.check_output(["go", "env", "GOROOT"], text=True).strip()) / "LICENSE"
    shutil.copyfile(license_path, DESTINATION / "Go-LICENSE")
    shutil.copyfile(ROOT / "bridge/internal/lan/LICENSE", DESTINATION / "aventproxy-LICENSE")
    (DESTINATION / "modules.json").write_text(json.dumps(index, indent=2) + "\n")
    print(f"Collected notices for {len(index)} modules, Go and aventproxy")


if __name__ == "__main__":
    main()
