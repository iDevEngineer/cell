#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Pinned official upstream release. Keep compiler and source local to this checkout.
mkdir -p .toolchain dist
fetch() {
  local url="$1" path="$2" sha="$3"
  if [ ! -f "$path" ]; then curl -fL --retry 2 "$url" -o "$path.download"; mv "$path.download" "$path"; fi
  printf '%s  %s\n' "$sha" "$path" | shasum -a 256 -c
}
[ "$(uname -m)" = arm64 ] && [ "$(uname -s)" = Darwin ] || { echo "Cell 0.1 currently targets Apple Silicon macOS"; exit 1; }
fetch https://github.com/anomalyco/blood/releases/download/v0.0.28/blood-0.0.28-macos-arm64.tar.gz .toolchain/blood.tar.gz 67037f4b13d6e8eacfd9f320dac2a02f9f6fe393263bed06d02ba281db2d9ee1
fetch https://codeload.github.com/anomalyco/blood/tar.gz/refs/tags/v0.0.28 .toolchain/source.tar.gz e17887a617fc51a5b75e21d86ca3c5bb9fe53cf51bafbd142d64c20af16fdb31
[ -x .toolchain/blood ] || tar -xzf .toolchain/blood.tar.gz -C .toolchain
[ -d .toolchain/blood-0.0.28 ] || tar -xzf .toolchain/source.tar.gz -C .toolchain
cp src/terminal/*.blood .toolchain/blood-0.0.28/apps/bterm/
usr_python=/usr/bin/python3
"$usr_python" patches/brand-demo.py
# Restore pristine terminal sources then apply the tracked cursor-width patch.
tar -xzf .toolchain/source.tar.gz -C .toolchain blood-0.0.28/pkg/ui/terminal/{render,session,workspaces}.blood
"$usr_python" patches/cursor-width.py
# Apply the default cursor style to the pristine VT and patched pane sources.
tar -xzf .toolchain/source.tar.gz -C .toolchain blood-0.0.28/pkg/vt/{screen,terminal,ops}.blood
/usr/bin/python3 patches/cursor-shape.py
# Apply the native plain-transparency extension to pristine pinned host sources.
tar -xzf .toolchain/source.tar.gz -C .toolchain blood-0.0.28/pkg/ui/{abi.blood,gpu_abi_tests.blood,mac_shell_tests.blood,mac/ui_types.h,mac/shell_mac.m}
/usr/bin/python3 patches/window-opacity.py
/usr/bin/python3 patches/command-finish.py
tar -xzf .toolchain/source.tar.gz -C .toolchain blood-0.0.28/pkg/ui/{host/abi.blood,host/pointer_cursor_tests.blood,ui_host_abi.h,ui_host_abi_gen.h,mac/smoke_mac.m}
/usr/bin/python3 patches/display-ergonomics.py
/usr/bin/python3 patches/context-menu.py
export BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_JOBS="${BLOOD_JOBS:-4}"
(cd .toolchain/blood-0.0.28; ../blood --db ../../dist/store build --release bterm.main -o ../../dist/cell-native)
(cd src/agent-policy; ../../.toolchain/blood --db ../../dist/policy-store build --release -o ../../dist/cell-policy)
stage="$(mktemp -d dist/.cell-stage.XXXXXX)"
trap 'rm -rf "$stage"' EXIT
app="$stage/Cell.app"
mkdir -p "$app/Contents/"{MacOS,Resources,Helpers}
cp dist/cell-native "$app/Contents/MacOS/Cell"
cp dist/cell-policy "$app/Contents/Helpers/cell-policy"
cp assets/Info.plist "$app/Contents/Info.plist"
cp LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt "$app/Contents/Resources/"
mkdir -p "$app/Contents/Resources/fonts/mono"
cp assets/fonts/*.ttf assets/fonts/OFL.txt "$app/Contents/Resources/fonts/"
cp assets/fonts/mono/*.ttf "$app/Contents/Resources/fonts/mono/"
runtime="$app/Contents/Resources/Cell"
mkdir -p "$runtime/"{bin,scripts,skills/cell-execution}
cp bin/cell bin/cell_paths.py bin/cell_ssh.py "$runtime/bin/"
# The guardian is present in integrated security builds; never copy arbitrary checkout contents.
if [ -f bin/cell_guard.py ]; then cp bin/cell_guard.py "$runtime/bin/"; fi
cp scripts/{agent-session,agent-session.conf,integrate-agent,integrate-agent-mcp.py,install-cli.py} "$runtime/scripts/"
cp skills/cell-execution/SKILL.md "$runtime/skills/cell-execution/"
sips -z 1024 1024 assets/icon.png --out dist/icon.png >/dev/null
mkdir -p dist/Cell.iconset
for size in 16 32 128 256 512; do
  sips -z "$size" "$size" dist/icon.png --out "dist/Cell.iconset/icon_${size}x${size}.png" >/dev/null
  double=$((size*2))
  sips -z "$double" "$double" dist/icon.png --out "dist/Cell.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
/usr/bin/iconutil -c icns -o "$app/Contents/Resources/Cell.icns" dist/Cell.iconset
codesign --force --sign - --identifier com.syncedco.cell.policy "$app/Contents/Helpers/cell-policy"
codesign --force --sign - --identifier com.syncedco.cell "$app"
codesign --verify --deep --strict "$app"
rm -rf dist/Cell.app
mv "$app" dist/Cell.app
echo "Built dist/Cell.app. Quit the installed copy before manually replacing it."
