#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1 BLOOD_JOBS="${BLOOD_JOBS:-4}"
cp src/terminal/*.blood .toolchain/blood-0.0.28/apps/bterm/
tar -xzf .toolchain/source.tar.gz -C .toolchain blood-0.0.28/pkg/ui/terminal/{render,session,workspaces}.blood
/usr/bin/python3 patches/cursor-width.py
(cd .toolchain/blood-0.0.28; ../blood --db ../../dist/store test --engine native apps/bterm)
(cd src/agent-policy; ../../.toolchain/blood --db ../../dist/policy-store test --engine vm)
# Run in a normal terminal session, not inside a pre-existing restricted sandbox.
 /usr/bin/python3 -m unittest discover -s tests -v
