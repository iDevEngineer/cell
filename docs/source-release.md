# Clean source builds and release checks

Cell is an experimental native terminal for Apple Silicon macOS 15+. The
source build is pinned to Blood v0.0.28. This is reproducible in the sense
that the same compiler/source archives and tracked patches are used; it is
not a claim that signed app archives are bit-for-bit identical across Macs
or macOS SDK versions. The compiler and native tests are macOS/ARM64 only.

## Build from a separate clean checkout

Clone the Cell repository into a new directory, rather than building over
existing working copies, and confirm that `.toolchain/` and `dist/` do not
exist. On an Apple Silicon Mac:

```sh
uname -m                       # arm64
xcode-select -p                 # Xcode or Command Line Tools
/usr/bin/python3 --version       # 3.9 or newer

# Install Command Line Tools, if absent: xcode-select --install
# For the managed-session integration tests, install Homebrew tmux if absent.
# Use the official Homebrew installation instructions (https://brew.sh/).
brew install tmux
/opt/homebrew/bin/tmux -V

./scripts/build.sh
codesign --verify --deep --strict dist/Cell.app
./scripts/test.sh
./scripts/package.sh
git status --short
```

Build and test without elevated privileges in a normal macOS terminal (the
local Seatbelt tests cannot be nested inside a restrictive sandbox).
A first build downloads the official, checksum-pinned compiler and source
archives from the Blood GitHub repository; once those archives are available,
the build runs Blood with offline mode enabled. The toolchain and build
outputs remain ignored; no authenticated AI client, API key, SSH host,
signing identity or user database is required to run the regression suite.
The tracked font binaries are included in the checkout; only developers
regenerating the experimental mono fonts need FontTools (see
[font documentation](../assets/fonts/mono/README.md)).

The normal suite exercises native terminal and policy code, private state,
approval lifecycle, command output, disposable loopback SSH and detached
tmux sessions with inert fixtures. It deliberately does not submit AI model
requests or approve live commands. The native GUI restart test is an optional
separate test requiring a graphical login; the standard suite reports that
case as skipped. See [native terminal compatibility](terminal-compatibility.md)
and [release stability](release-stability.md) for the additional GUI and
fault-injection checks appropriate for a candidate release.

The validated archive remains local in `dist/Cell-macos-arm64.zip`; its SHA-256
checksum is printed by `scripts/package.sh`. Follow
[local distribution](distribution.md) for installation and the distinction
between local ad-hoc signing and a Developer ID/notarised release.

## Continuous integration

The [verification workflow](../.github/workflows/verify.yml) runs the same
clean build, standard tests and standalone archive verification on GitHub's
[macOS 15 Apple Silicon runner](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).
It uses the immutable commit for the official
[checkout action](https://github.com/actions/checkout/releases/tag/v7.0.1),
read-only repository permissions, no persistent checkout credentials, and no
cache of previous compiler/build outputs. It does not publish releases,
upload binaries, use signing secrets or contact real SSH/model services.
A separate graphical smoke test and clean-device launch remain release
checks; a CI recipe alone does not establish their results.

## Licence and publication checklist

- Cell contributions and artwork: MIT, with the Cell contributors notice.
  Retain Anomaly's original MIT notice for the Blood-derived software.
- Keep [third-party notices](../THIRD-PARTY-NOTICES.md) and the
  [Unicode licence](../UNICODE-LICENSE.txt) with the source and built app.
  They identify upstream dependency and derivative-code terms.
- Retain the [SIL OFL licence and attribution](../assets/fonts/OFL.txt)
  with both Synced Sans font families; the MIT software licence does not
  change their terms. Keep generated icon provenance embedded.
- Before publishing, review the tracked tree **and reachable Git history** for
  any personal information, private hostnames, credentials, job/session data
  or secrets. Review commit author identity as well. Never force-add ignored
  local state, toolchains or generated binaries. A pattern scan is a useful
  preliminary check, not proof that all sensitive data is absent.
- Build and verify from the exact commit to be shared. Confirm CI results,
  distinguish skipped optional cases from passed tests, and record any remaining
  limitations. The local-alpha security caveats must remain prominent.
- Publish source separately from binary distribution; public signed binaries
  need the applicable release checks described in [distribution](distribution.md).

Do not include or request real SSH keys, AI credentials, approval history,
private workspace files or terminal transcripts in bug reports. Reproduce
using disposable fixtures and the smallest redacted example possible.
