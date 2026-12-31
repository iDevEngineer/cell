# Security policy

Cell is an experimental alpha. Blood, the native macOS integration and
the execution broker are still evolving. Cell is a defence-in-depth tool,
not a production-hardened arbitrary-code sandbox or a VM. The security
model applies to managed broker operations; interactive AI clients retain
their own permission models and remote commands use the remote account's
permissions.

Security fixes are considered for the latest alpha and current `main`.
Earlier alpha builds have no guaranteed ongoing security support or release
schedule. Keep a tested backup and do not rely on Cell as the sole security
boundary for sensitive or production work.

## Report a vulnerability privately

Use [Report a vulnerability](https://github.com/iDevEngineer/cell/security/advisories/new)
to submit a private report to the repository maintainers. You may need to
sign in to GitHub first. Private vulnerability reporting is enabled on the
[Cell security page](https://github.com/iDevEngineer/cell/security); see
[GitHub's reporting guide](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately).

If the private reporting button is not available, open a public issue
requesting a private reporting channel **without any security-sensitive
details**, and wait for a maintainer's response. Do not post exploit details,
secrets or a proof of concept in an ordinary public issue, PR or discussion.

A useful private report includes:

- Cell version/build or source commit, macOS version and architecture.
- The affected boundary and expected versus actual behaviour.
- A minimal, non-destructive reproduction using disposable synthetic data.
- The observed impact and any verified conditions or limitations.

Do not attach real credentials, SSH private keys, unredacted paths,
terminal transcripts, approval history or other people's information.
Only test systems and accounts you own or have explicit authorisation to
test. Do not contact third-party hosts or model providers to demonstrate a
problem when a local fixture will suffice.

Please allow maintainers a reasonable opportunity to investigate and
coordinate a fix before publishing details. No response-time or fix-date
guarantee is promised for this alpha.

## What to investigate

Examples of relevant flaws include bypassing explicit approval, unexpected
access outside a managed workspace, cross-workspace job or host data access,
unsafe execution during terminal settings import, or bypassing SSH host-key
verification. Reports about the limitations of an independently configured
AI client or remote account are not automatically Cell vulnerabilities;
explain the affected Cell-controlled boundary.

See the [security model](README.md#security-model), [agent execution and
recovery](docs/coordination.md) and [remote SSH safety](docs/remote-ssh.md)
for the current intended behaviour and limitations.
