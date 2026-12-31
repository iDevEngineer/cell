#!/usr/bin/python3
"""Fail CI when Cell's native, bundle or broker version markers drift."""
from pathlib import Path
import plistlib
import re

root = Path(__file__).resolve().parents[1]
with (root / "assets/Info.plist").open("rb") as f:
    info = plistlib.load(f)
version = info["CFBundleShortVersionString"]
build = info["CFBundleVersion"]
if not re.fullmatch(r"\d+\.\d+\.\d+", version) or not re.fullmatch(r"[1-9]\d*", build):
    raise SystemExit("Invalid bundle version/build number")
expected = {
    "src/terminal/args.blood": [
        f'VERSION_TRIPLE: str = "{version}"',
        f'VERSION: str = "cell {version}"',
    ],
    "src/terminal/package.blood": [f'version: "{version}"'],
    "src/agent-policy/package.blood": [f'version: "{version}"'],
    "bin/cell": [f'"version":"{version}"'],
    "scripts/integrate-agent-mcp.py": [f'"version": "{version}"'],
    "README.md": [f"**v{version} Alpha", f"build {build}:"],
}
for path, tokens in expected.items():
    content = (root / path).read_text(encoding="utf-8")
    for token in tokens:
        if token not in content:
            raise SystemExit(f"Version drift in {path}: expected {token}")
print(f"Cell v{version}, build {build}: version markers match")
