#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1 BLOOD_JOBS="${BLOOD_JOBS:-4}"
cp src/terminal/*.blood .toolchain/blood-0.0.28/apps/bterm/
tar -xzf .toolchain/source.tar.gz -C .toolchain blood-0.0.28/pkg/ui/terminal/{render,session,workspaces}.blood
/usr/bin/python3 patches/cursor-width.py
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
(cd .toolchain/blood-0.0.28; ../blood --db ../../dist/store test --engine native apps/bterm)
# Test the native transparent pointer wire discriminant and host cursor lifecycle.
(cd .toolchain/blood-0.0.28; ../blood --db ../../dist/store test --engine native ui.pointer_cursor_tests)
# Test the real AppKit backing, not just the terminal's GPU colours.
(cd .toolchain/blood-0.0.28; ../blood --db ../../dist/store test --engine native 'ui.mac_shell_tests.macOS shell syncs NSWindow appearance and keeps standard windows opaque with lazy glass/frost views')
(cd src/agent-policy; ../../.toolchain/blood --db ../../dist/policy-store test --engine vm)
# Run in a normal terminal session, not inside a pre-existing restricted sandbox.
 /usr/bin/python3 -m unittest discover -s tests -v
