# Contributing to Cell

Thanks for helping build Cell, an experimental native terminal for humans
and AI agents. Small, focused improvements, useful bug reports and
reproducible compatibility tests are welcome.

## Get started

Cell currently targets Apple Silicon Macs running macOS 15 or later. You will
need Xcode Command Line Tools, the system Python 3.9+ and, for the detached
agent-session tests, Homebrew tmux. The build downloads the checksum-pinned
Blood compiler and source; no AI account, SSH credentials or Apple signing
identity is needed for the standard checks.

Fork this repository on GitHub, clone your fork into a new directory and
create a topic branch from current `main`. Build and test the checkout, not
your installed copy of Cell:

```sh
git switch -c fix/short-description
./scripts/build.sh
./scripts/test.sh
./scripts/package.sh
git status --short
```

See the [clean source build guide](docs/source-release.md) for prerequisites,
test isolation, the optional graphical checks and package verification.
The local build uses ad-hoc signing; external distribution is a maintainer
release task. Do not submit signing certificates or ask contributors to
disable system security protections.

## Make a change

- Read [AGENTS.md](AGENTS.md). Keep changes focused; avoid speculative
  compatibility layers, unrelated formatting and unnecessary dependencies.
- Add a focused regression test for a bug or a new behaviour. Keep native
  terminal/configuration logic in Blood where practical, and keep the
  macOS broker and its approval boundaries intact.
- For terminal or UI changes, include a concise description of how you
  verified the visible behaviour. For performance changes, use repeatable
  workloads and report the comparison conditions rather than claiming a
  speed-up from a single run.
- Test agent features with disposable workspaces, explicit synthetic consent
  fixtures, inert clients and loopback SSH where required. Never weaken
  approval checks to make a test pass, contact a real server with test
  credentials, run paid model calls or use another person's private data.
- Build outputs, toolchains, local configuration, terminal transcripts,
  agent history, SSH keys and credentials must not be committed. Check
  staged changes and redact screenshots, commands and logs before sharing.

## Open a pull request

Push your topic branch to your fork and open a pull request against `main`.
Summarise the intent, what changed, what you tested and any remaining
limitations. State any skipped tests and why; documentation-only changes
can explain why no native rebuild was needed. Keep the CI checks green
and address review feedback before merging. The maintainers decide when
a change is ready for a release.

For ordinary bugs, provide the Cell version/build, macOS version and
architecture, expected versus actual behaviour and a minimal synthetic
reproduction. Report vulnerabilities through [SECURITY.md](SECURITY.md)
instead of a public issue or PR.

## Licence

Contributions to Cell's code, documentation and artwork should be compatible
with its [MIT licence](LICENSE). By submitting a contribution, you confirm
that you have the right to contribute it under that licence. Retain
Anomaly's original MIT notice and the [third-party notices](THIRD-PARTY-NOTICES.md).
The bundled fonts remain under [SIL OFL 1.1](assets/fonts/OFL.txt); do not
relicense them as MIT or remove their copyright notices.
