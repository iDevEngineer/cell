# Local Cell distribution

Cell 0.1 currently targets Apple Silicon macOS 15+. It is an alpha. The
standalone bundle includes the native terminal, Blood policy executable, the
local Python host adapter and scoped MCP, managed-session launchers, the
execution skill, icon and fonts. It does not include any user data, git
checkout, compiler, client authentication, SSH key, or agent registry.

## Build a local test archive

From a clean source checkout, with Xcode Command Line Tools installed:

```sh
./scripts/build.sh
./scripts/package.sh
```

The build verifies the pinned Blood compiler and source archive checksums,
generates the icon from tracked art and stages a fresh app from an explicit
resource allowlist. The policy helper and app receive ad-hoc signatures.
The packaging script creates `dist/Cell-macos-arm64.zip`, verifies the app
signature, extracts it into a disposable path with spaces and checks fresh
private state, workspace lookup, policy, scoped MCP, managed-session inventory,
the CLI installer, and preservation of synthetic existing state. It prints a
SHA-256 checksum; the archive will not overwrite an existing file.

To revalidate an archive (or a built app):

```sh
/usr/bin/python3 scripts/test-standalone-package.py dist/Cell-macos-arm64.zip
```

Quit the old app before replacing it, retain a rollback copy and install
Cell.app in Applications. The core terminal needs no separate development
environment. The agent command centre and CLI require Apple's system Python
3.9+ (`/usr/bin/python3`, supplied by Command Line Tools). Detached agent
sessions require Homebrew tmux at `/opt/homebrew/bin/tmux`; launching managed
interactive sessions also requires an installed, authenticated supported client.
Cell does not bundle client credentials or start a model just to validate an
archive. The existing approval and execution restrictions continue to apply.

```sh
/Applications/Cell.app/Contents/Resources/Cell/scripts/install-cli.py
```

The installer only creates the user-local `~/.local/bin/cell` link, does not
modify PATH and refuses unrelated or conflicting commands. Use the actual
bundle path if installed elsewhere.

## Preserve existing local agent data

New installations use `~/Library/Application Support/Cell/` for workspaces,
job history, SSH host registry and managed session socket. Terminal settings
remain in `~/.config/cell/`. For an existing local alpha installation whose
agent data live in the old source directory, preserve the existing paths rather
than copying private state or breaking running sessions:

```sh
/Applications/Cell.app/Contents/Resources/Cell/scripts/install-cli.py \
  --data-root /absolute/path/to/existing/cell-data \
  --replace-owned /absolute/path/to/existing/cell-data/bin/cell
```

These are explicit paths, not defaults. Use only the verified old data directory
and old CLI symlink target. The installer records the canonical directory path
in a private `~/.config/cell/agent-data-root` file (0600), refusing a different
existing pointer. Agent state, job and workspace roots must be owned by the
user with mode 0700. It only replaces the local symlink when it resolves to the
specified old executable. The app and new CLI then read the same data; no
files or running tmux sockets are moved. Keep their original data location
intact. A running agent's existing MCP connection may still use its old code
path until restarted; do not remove that code while its sessions are active.
Future sessions use the bundled launchers. This procedure does not grant SSH
or command approval or modify credentials.

## Before a public release

The local archive is ad-hoc signed, not Developer ID signed or notarised.
A Gatekeeper-ready distribution requires the appropriate Developer ID
certificate, hardened runtime assessment, notarisation, stapling where
applicable, clean-device launch checks and release-specific checksum.
No signing credentials are used by the local build. Retain the upstream and
Cell MIT notices, Unicode licence, third-party notices and separate font OFL
attribution in every public software release.
See the [clean-source release checklist](source-release.md). The pinned prerelease
Blood compiler and macOS agent sandbox remain experimental; documentation
must not imply production-grade security or complete compatibility without
further testing. No public artifact is published by these scripts.
