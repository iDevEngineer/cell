# Local Cell distribution

Cell 0.1 currently targets Apple Silicon macOS 15+. It is an alpha. The
standalone bundle includes the native terminal, Blood policy executable, the
local Python host adapter and scoped MCP, managed-session launchers, the
execution skill, icon and fonts. It does not include any user data, git
checkout, compiler, client authentication, SSH key, or agent registry.

## Homebrew distribution

The project-maintained [Cell tap](https://github.com/iDevEngineer/homebrew-cell) pins the exact signed and notarised release archive and SHA-256. It is a third-party Homebrew cask for Apple Silicon macOS 15 or later:

```sh
brew install --cask idevengineer/cell/cell
```

Use the fully qualified cask name; do not disable trust or macOS security protections. The cask installs only Cell.app (no privileged installer, Homebrew CLI shim or destructive removal). Quit and retain a rollback copy of any manually installed Cell.app before installing the cask. Use `brew update` and `brew upgrade --cask idevengineer/cell/cell` for future versions; ordinary uninstall leaves Cell settings, workflows and private agent state intact. The optional CLI uses the app's own installer below.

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

## Developer ID signing and notarisation

The local build and test archive are ad-hoc signed. A distributable release
requires a valid **Developer ID Application** identity, a separately configured
notarytool Keychain profile, and access to Apple's timestamp and notary services.
The release workflow does not create certificates, export credentials, prompt
for passwords, install or publish anything. Keep the certificate private key and
notary credentials in Keychain, not in source control or environment variables.
Create a profile interactively with `xcrun notarytool store-credentials PROFILE`
only if one is not already configured.

After building and passing the release regression suite:

```sh
export CELL_SIGN_IDENTITY='Developer ID Application: Your Organisation (TEAMID1234)'
export CELL_NOTARY_PROFILE='your-keychain-profile'
./scripts/release-macos.py preflight dist/Cell.app
./scripts/release-macos.py sign dist/Cell.app dist/signed/Cell.app
./scripts/release-macos.py notarise dist/signed/Cell.app dist/Cell-notarised-macos-arm64.zip
```

Preflight validates the code inventory, the existing signature, the Apple
Silicon architecture and the selected local identity without signing or
uploading. Signing copies the app to a fresh path, signs the nested policy
helper first and the enclosing app last, enables the hardened runtime and
adds a secure timestamp to both, using no extra entitlements. The signed
copy is strictly verified and its standalone behaviour is tested.

The explicit notarise stage sends a ZIP of the signed public app to Apple,
requires an accepted submission, staples the app in a separate staging area,
verifies with stapler, Gatekeeper (`spctl`) and `syspolicy_check` when available,
then produces and re-extracts a final archive to validate the ticket,
signature and standalone tests. It prints a SHA-256 checksum. The original
built or signed app remains untouched; no incomplete archive replaces an
existing output. Review a rejected submission using its ID and
`xcrun notarytool log ID --keychain-profile PROFILE`. Test the finished ZIP on
a clean supported Mac before announcing it.

No signing credentials are used by the local build. Retain the upstream and
Cell MIT notices, Unicode licence, third-party notices and separate font OFL
attribution in every public software release.
See the [clean-source release checklist](source-release.md). The pinned prerelease
Blood compiler and macOS agent sandbox remain experimental; documentation
must not imply production-grade security or complete compatibility without
further testing. No public artifact is published by these scripts.
