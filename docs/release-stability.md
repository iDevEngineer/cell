# Cell 0.1.0 release-quality pass

This is a targeted local release verification on an Apple Silicon Mac
(24 GiB memory, macOS 26.6.2). It is **not** an exhaustive security audit,
a proof of leak-free operation, or a claim that experimental Blood or macOS
Seatbelt constitute a production isolation platform.

## Security and recovery

Build 23 adds worker liveness leases, fail-closed reconciliation of abandoned
requests and a separate local command-lifetime guardian. The worker never
automatically replays an interrupted job or signals a saved PID. When the
worker dies abruptly, the guardian terminates the dedicated local command
group; interrupted work may already have changed files or remote state.
A deliberately detached descendant can outlive that group. Remote SSH
transport loss, cancellation or interruption is an uncertain outcome, not
permission to retry automatically. All existing per-command native consent
and pinned host/identity checks remain in place.

The sensitive state, jobs and workspace roots must be user-owned with mode
0700. Managed interactive launches use the same workspace-root check. The
guardian is launched with isolated Python startup, so a workspace-controlled
user-site hook cannot run before the sandboxed command. Standalone scripts
and the native policy helper are bundled without user credentials, history
or workspaces.

See [coordination](coordination.md) and [remote SSH](remote-ssh.md) for
behaviour, limitations and reproducible focused tests.

## Native stability and memory

The opt-in fixture launches an independent signed candidate with a disposable
home, synthetic shell scripts and eight real PTYs in four tabs across two
windows. Each pane emits printable Unicode and ANSI output while checking
cursor-position replies and periodically switching the alternate screen.
After the first scheduled phase the test abruptly kills **only** its own
candidate process. It checks all fixture children are gone, validates the
private session snapshot, restarts the candidate, checks the original
layout/CWD/title/focus with distinct fresh login PTYs and repeats the
output/response workload.

| Build / phase | Duration | Concurrent panes | Output | Verified replies | App RSS peak | Late median RSS | Orphaned fixture shells |
|---|---:|---:|---:|---:|---:|---:|---:|
| 22 initial | 180 s | 8 | 315.4 MiB | 2,200 | 299.22 MiB | 286.86 MiB | 0 |
| 22 recovered | 25 s | 8 | 44.5 MiB | 304 | 283.67 MiB | 282.25 MiB | 0 |
| 23 initial | 90 s | 8 | 159.6 MiB | 1,112 | 299.09 MiB | 299.09 MiB | 0 |
| 23 recovered | 25 s | 8 | 44.5 MiB | 304 | 298.59 MiB | 298.45 MiB | 0 |

The initial phases used a 25,000-line scrollback and reached a plateau: build
22 middle/late median RSS 285.26/286.86 MiB; build 23 298.82/299.09 MiB.
Memory measurements are app RSS, not GPU or aggregate process-tree memory.
The two soak runs occurred during the broader release work; they are
descriptive stability observations, not a controlled speed comparison.
For speed, use [the controlled paired performance measurements](performance.md).

Reproduce with a separately built app, not the installed app:

```sh
/usr/bin/python3 scripts/test-native-stability.py \
  --cell-app dist/Cell.app --duration 180 --recovery-seconds 25 \
  --output /tmp/cell-native-stability.json
```

The fixture bounds duration and memory by default and writes synthetic
measurements to the requested output. It opens disposable native windows.
It does not run any model requests, use live SSH hosts, or open the user's
normal shell/profile. An overnight soak and actual-user observation under
varied hardware, workloads and configurations are still useful future checks.

## Integrated release checks

- 270 standard regression tests passed: 209 native terminal, four native
  host, two Blood policy and 55 Python. The separately enabled native
  detached-agent reconnect test also passed using inert agents.
- Ten real terminal compatibility checks passed, including SSH on loopback,
  Git, less, Vim, Zsh and installed agent CLI `--help`, without model calls.
- Two ordinary native restart launches restored the five-pane fixture; the
  separate eight-pane abrupt-exit stress passed on build 22 and build 23.
- The local signed ZIP was extracted to a different path containing spaces
  with a fresh isolated home. Bundled policy, supervised synthetic sandbox
  execution, rejected out-of-workspace read, scoped MCP, managed-session
  inventory, CLI link creation and prior synthetic state preservation passed.
- The relocated native AI Command Centre successfully displayed the synthetic
  workspace created by its bundled broker; the app signature remained valid.
- The local release preserves upstream MIT and third-party notices, the
  Unicode licence and bundled font OFL. The icon retains its Content
  Credentials. No remote repository or public release was created.

Before public distribution: confirm the licensing of Cell-specific
modifications and artwork, review the release artefact's contents and
history, obtain the appropriate Developer ID signature and notarise/test
the signed build on a clean device. Ad-hoc signing is sufficient for the
local test bundle, not a public Gatekeeper-ready release. See
[distribution](distribution.md).
