#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
app="${1:-dist/Cell.app}"
archive="${2:-dist/Cell-macos-arm64.zip}"
[ -d "$app" ] || { echo "Build Cell first" >&2; exit 1; }
[ ! -e "$archive" ] || { echo "Archive already exists: $archive" >&2; exit 1; }
codesign --verify --deep --strict "$app"
/usr/bin/ditto -c -k --keepParent "$app" "$archive"
/usr/bin/python3 scripts/test-standalone-package.py "$archive"
shasum -a 256 "$archive"
