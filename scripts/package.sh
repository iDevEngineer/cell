#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
app="${1:-dist/Cell.app}"
archive="${2:-dist/Cell-macos-arm64.zip}"
[ -d "$app" ] || { echo "Build Cell first" >&2; exit 1; }
[ ! -e "$archive" ] || { echo "Archive already exists: $archive" >&2; exit 1; }
codesign --verify --deep --strict "$app"
# Do not leave a release-named archive if validation fails. Publish the validated
# ZIP atomically without replacing an existing file.
stage="$(mktemp -d "$(dirname "$archive")/.cell-package.XXXXXX")"
trap 'rm -rf "$stage"' EXIT
candidate="$stage/Cell.zip"
/usr/bin/ditto -c -k --keepParent "$app" "$candidate"
/usr/bin/python3 scripts/test-standalone-package.py "$candidate"
ln "$candidate" "$archive"
shasum -a 256 "$archive"
