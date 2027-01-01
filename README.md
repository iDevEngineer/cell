# Cell

<img src="assets/icon.png" alt="Cell app icon: a red blood cell with a terminal prompt" width="112">

**A native terminal for humans and AI agents.**

*Let your AI agents work. Stay in control of what they can do.*

**v0.1.3 Alpha · Apple Silicon · Blood v0.0.28**

[Releases](https://github.com/iDevEngineer/cell/releases) · [Homebrew install](#install-with-homebrew) · [Build from source](#build-and-launch) · [AI integrations](docs/integrations.md) · [Performance](docs/performance.md)

Cell is a native macOS terminal from Synced, built on the [Blood programming language](https://github.com/anomalyco/blood) and its MIT-licensed [Blood Terminal](https://github.com/anomalyco/blood/tree/v0.0.28/apps/bterm). It combines everyday terminal productivity with a dedicated execution environment for AI-assisted development and infrastructure work.

Your AI agent decides what work to request; Cell provides the model-agnostic execution environment. Agents can work in the background through workspace-scoped MCP tools, request specific commands, and receive structured results rather than driving your visible terminal. Use Cell as your everyday terminal, reconnect to a managed session when you need it, or review a request without interrupting your desktop.

### Guardrails you control

- **Know what will run.** Managed local commands require an explicit approval of the exact argument vector and workspace. Declining, cancelling before dispatch or letting approval expire prevents execution.
- **Keep work scoped.** The workspace-scoped MCP interface limits commands, results and job controls to its assigned workspace. Managed local jobs use a clean environment, restricted access via macOS Seatbelt and network denial.
- **Control remote access.** Approve each SSH host registration with a verified host-key fingerprint and selected identity. Choose one-time approvals or save narrowly scoped recurring permissions; review or revoke saved grants whenever needed.
- **See the outcome.** Inspect command status, exit codes, output and approval history in the AI Command Centre. Your chosen AI client remains responsible for its own model access and other tools.

These guardrails apply to **Cell-managed execution**, not every command an independently privileged AI client or your personal shell can run. Cell is an experimental alpha, not a hardened sandbox. Remote commands run with the selected remote account’s permissions. See the [security model](#security-model), [agent integration](docs/integrations.md) and [managed SSH](docs/remote-ssh.md) for the exact boundaries.

![Cell native tabs and split panes showing a synthetic development workspace](docs/screenshots/terminal.png)

## Why Cell?

| Feature | What it means for you |
| --- | --- |
| **Native Blood terminal** | A compiled Apple Silicon terminal with native UI, PTY handling, tabs and split panes. No Electron or embedded web terminal. |
| **AI Command Centre** | A single view of agent sessions, workspaces, permission requests, running jobs, output and results. |
| **Headless by default** | Run managed AI sessions in the background without terminal windows repeatedly appearing. |
| **Persistent agent sessions** | Detach and reconnect to the same running managed AI agent process. |
| **Human-in-the-loop approvals** | Review the exact requested command, workspace and consequences. Allow that action once or decline it. |
| **Scoped MCP integration** | Give AI clients a consistent interface for requesting commands, checking results, cancelling jobs and accessing approved remote hosts. |
| **Managed SSH** | Let agents propose hosts and request individual remote commands using a pinned server identity and a selected local SSH key. |
| **Local-first execution** | Keep Cell's workspaces, execution history, host registrations and configuration on your Mac. Model providers retain their own data and authentication policies. |

## Everyday terminal

- Native windows, named tabs and terminal panes, nested splits, read-only panes, scrollback, search and command palette.
- Native macOS terminal context menu: Copy (when selected), Paste, split in all four directions, close, reset emulator, live Terminal Inspector, read-only and independent tab/terminal titles with a compact, prefilled editable field. macOS supplies its own AutoFill submenu when available; Cell does not access stored credentials. Right-click or Control-click; hold Shift when a full-screen terminal application captures mouse input.
- **Cell Dark** (default) and **Cell Light** signature themes: burgundy and warm ivory surfaces, crimson accents and coordinated ANSI colours. Choose either in Settings → Appearance; all existing themes remain available.
- Configurable clipboard policy, fonts, default cursor shape, blink and width, balanced padding and text spacing; terminal programs can override cursor shape. Window background opacity controls transparency independently of optional background blur; terminal text and controls remain at full opacity.
- Docked Settings beneath the terminal, with larger readable controls and independent scrolling. Drag the top divider to resize the pane; the chosen height is retained when reopening Settings in the same window. Open or close with the settings button or keyboard shortcut; click the terminal to return typing focus while Settings stays visible.
- **Synced Sans** as the interface typeface, with a bundled fixed-width Synced Sans derivative available for the terminal grid.
- Configurable quick-terminal edge and size, global shortcut, optional pointer hiding while typing and long-command completion notifications.
- Window geometry, tabs, split layouts, focus and working directory recovery on normal launches. Layout recovery opens fresh shells; it does not replay previous commands.
- Ordinary interactive shells and SSH, subject to your usual user permissions. Cell's managed execution policy does not change the behaviour of your personal shell.
- One-time settings migration from Alacritty, WezTerm and Ghostty, without modifying their source configurations.

![Cell Dark appearance and resizable bottom Settings pane in the native demo](docs/screenshots/settings.png)

See [Cell configuration and migration reference](docs/configuration.md) and the [native TOML example](config.example.toml).

## AI-first development

The AI Command Centre is available from the sparkles button beside the new-tab control. It opens as a non-modal bottom pane: drag the divider to resize it, click the visible terminal to keep working, or use the sparkles button again to close. Wide windows show workspaces and jobs side by side. Create or select a dedicated workspace, then choose an agent client. Cell is model-agnostic: use any installed terminal client in a normal shell, or connect a compatible MCP client to the workspace-scoped command broker. The built-in managed session launchers have a specific set of supported clients; see [client setup](docs/integrations.md).

![AI Command Centre with a disposable example project; no live agents are running](docs/screenshots/agent-jobs.png)

Screenshots use the native headless demo with synthetic workspaces, terminal output and example job states. No actual build, agent, remote host or approval request ran.

```mermaid
flowchart LR
    A["AI agent"] --> B["Workspace-scoped MCP"]
    B --> C["Cell permission request"]
    C -->|"Run once"| D["Local execution or approved SSH"]
    C -->|"Don't allow / timeout"| E["Nothing runs"]
    D --> F["Status, exit code and output"]
    F --> A
```

### Agent sessions

Choose **Start** for an available managed client to launch a detached PTY by default. Choose **Attach** for the same client and workspace to reconnect to the existing process without starting a duplicate. Independent workspaces can run concurrently. Close a terminal tab to detach, or use Ctrl+B then D (lowercase d) inside the session. Quit the AI client itself to stop it.

Headless mode can be changed in **Settings → Terminal → AI agent sessions**. Sessions can survive a closed terminal window; they are not guaranteed to survive logout, reboot or server termination.

Cell automatically supplies a shared [execution skill](skills/cell-execution/SKILL.md) to newly launched managed clients. The session-specific configuration keeps existing project instructions and each client's own permissions intact. It prefers the Cell broker rather than replacing the client's security model.

### Permission requests

> **An AI agent would like to run a command on this server. Is that OK?**
>
> - Workspace: example
> - Server: lab
> - Command and arguments: `["/usr/bin/uptime"]`
>
> **Don't allow** · **Always allow** · **Run once**

The real dialogue additionally shows the exact endpoint, account, pinned fingerprint, selected SSH identity, time limit and execution conditions. Local requests show the workspace, exact argv and local execution conditions.

Approval is required for every new managed command unless a matching recurring SSH permission was explicitly saved. Local commands still require individual approval. Declining, closing, cancelling before dispatch or letting the dialogue expire prevents execution. Multiple requests queue rather than opening numerous dialogues at once; separately approved jobs may run concurrently. Notifications are informational, not an approval mechanism.

### Remote work with SSH

Agents can propose a new server for a workspace, but a human must explicitly approve its registration after verifying its public host-key fingerprint. Registering a host does not connect to it or grant permission to run commands.

Once registered, an agent can request a specific remote command, such as checking uptime or running an authorised maintenance task. The results appear through the same asynchronous job interface as local execution.

- Host registrations are workspace-scoped; pinning protects against unexpected server identity changes.
- The broker uses fixed OpenSSH options and a selected existing local private-key filename. Agents do not receive private-key contents through the broker.
- Host registration and removal always require their own approvals. **Always allow** can remember a strictly validated read-only operation type (such as Docker container status), or an exact SSH command when no category matches. Permission is scoped to the workspace, host registration, SSH identity, privilege level and time limit. Review or revoke it in the Command Centre.
- Local agent jobs remain network-denied. Managed SSH is a separate, narrowly scoped path.
- Remote commands run with the assigned remote account's permissions. Use least-privilege accounts. Cancellation or timeout closes the SSH connection, but remote work may continue.

See [remote SSH workspaces](docs/remote-ssh.md) for the exact configuration, public host-key verification and CLI examples. The current managed SSH route supports literal IPv4 endpoints, batch-mode key authentication and POSIX remote shells; interactive passwords/passphrases, forwarding and SCP/SFTP are not supported. Normal human SSH is unaffected.

## Get started

### Install with Homebrew

On Apple Silicon macOS 15+, install the official project-maintained, signed and notarised build from the [independent Cell tap](https://github.com/iDevEngineer/homebrew-cell):

```sh
brew install --cask idevengineer/cell/cell
```

This installs Cell.app only. If a manually installed copy exists, quit and back it up first; do not force an overwrite. For other installation paths or the optional agent CLI, see [distribution](docs/distribution.md). Upgrade with `brew update` followed by `brew upgrade --cask idevengineer/cell/cell`. The tap is independent of Homebrew's official cask catalogue. Ordinary uninstall retains your local Cell data.

### Build requirements

- Apple Silicon Mac, with macOS 15 or later declared in the app bundle. Compatibility is currently verified on the development Mac, not across every macOS release.
- Build tools: Xcode command-line tools (including Swift), system Python 3 and the pinned Blood toolchain, fetched and checksum-verified by the build script.
- For managed interactive agent sessions: Homebrew tmux at `/opt/homebrew/bin/tmux`, plus an installed and authenticated client supported by the [managed launchers](docs/integrations.md).
- The built app is relocatable and does not need a source checkout. Managed agent features use Apple's system Python 3.9+ (`/usr/bin/python3`, available with Command Line Tools); detached agent sessions additionally require Homebrew tmux and the installed client. Normal terminal use does not need those agent dependencies.

### Build and launch

From the checkout:

```sh
./scripts/build.sh
open dist/Cell.app
```

The [clean source build and CI verification guide](docs/source-release.md) explains prerequisites, reproducibility and the public release checklist. The build produces an ad-hoc-signed ARM64 app containing the native Blood policy executable, broker, session launchers and font assets. The build script retrieves the pinned archives if missing, verifies their checksums, and builds offline after that.

For local installation, verify the bundle with `codesign --verify --deep --strict dist/Cell.app`. Quit the existing installed app when convenient, back it up, and copy the new bundle to Applications. Configuration remains in `~/.config/cell/`; new agent data lives in `~/Library/Application Support/Cell/`. See [distribution and local installation](docs/distribution.md) for the verified archive and preserving existing private agent data.

### First managed command

Use the GUI or the bundled CLI. To install the short `cell` command in `~/.local/bin`, run `/Applications/Cell.app/Contents/Resources/Cell/scripts/install-cli.py` and ensure that directory is on your PATH. Adjust the bundle path if installed elsewhere. The installer refuses to overwrite an existing unrelated `cell` command.

```sh
cell workspace-create example
cell start example -- /bin/echo "Hello from Cell"
# Review the native permission request. Copy the returned job ID:
cell status JOB_ID
cell history example
```

For a headless AI session, for example using the Codex launcher:

```sh
cell session start codex example
cell session list
cell session attach codex example
# Replace codex with claude for Claude Code.
```

## MCP tools

The preferred integration is a **workspace-scoped local stdio MCP server**, launched automatically for supported managed sessions. Other stdio MCP clients can use the same scoped interface through [manual configuration](docs/integrations.md#optional-existing-client-setup). No public network listener or global MCP configuration is required.

| Tool | Purpose |
| --- | --- |
| `workspace_info` | Discover the current workspace and its execution policy. |
| `run_start` | Request an exact local command. |
| `run_status` | Poll the existing job for approval, progress, exit status and bounded output. |
| `run_cancel` | Cancel an owned job. |
| `run_history` | Review the current workspace's recent requests and results. |
| `ssh_hosts` | List the workspace's saved remote hosts. |
| `ssh_known_host_keys` | Look up matching previously recorded public host keys locally. |
| `ssh_host_add` / `ssh_host_remove` | Request explicit approval to add or remove a host. |
| `ssh_run_start` | Request an exact command on a registered remote host. |

Results include lifecycle state, exit code, elapsed time and stdout/stderr, with a retained output limit of 1 MiB per stream. Poll rather than submit the same request again. A scoped client cannot access another workspace's jobs or arbitrarily select another workspace through this interface.

[Agent integration and verification](docs/integrations.md) · [Coordination](docs/coordination.md) · [Managed sessions](docs/persistent-agent-sessions.md)

## Under the hood

Cell's core is written in **Blood v0.0.28**. The terminal engine, native interface, PTY handling, layout and request-validation policy are compiled from Blood. A small Python macOS host adapter handles process management, permission dialogues, sandbox profiles, SSH, structured logs and the MCP transport. tmux provides detached live agent PTYs; OpenSSH handles approved remote connections. The adapter remains separate while Blood matures.

| Directory | Responsibility |
| --- | --- |
| [`src/terminal/`](src/terminal/) | Native Blood terminal, branded interface and AI Command Centre; [package.blood](src/terminal/package.blood), [entry point](src/terminal/main.blood) (`bterm.main`) |
| [`src/agent-policy/`](src/agent-policy/) | Blood command request validation; [package.blood](src/agent-policy/package.blood), [entry point](src/agent-policy/main.blood) (`cell_policy.main`) |
| `bin/` | Local CLI, permission broker and SSH adapter |
| `scripts/` | Build, verification, agent launch and session management |
| `skills/` | Shared AI execution guidance |
| `tests/` | Broker, sandbox, integration, session and SSH regression tests |
| `docs/` | Architecture, benchmarks, verification and usage |

### Blood components and working examples

Cell contains two Blood packages, not a single root package. The terminal is built against the checksum-pinned upstream Blood v0.0.28 workspace and its native UI/PTY dependencies; the separate policy package validates structured command requests. The build script prepares that workspace before compiling the two entry points. Use the supported source build rather than attempting to install Cell as a Blood library.

```sh
./scripts/build.sh
./scripts/test.sh
open dist/Cell.app
```

The terminal's [argument parsing implementation](src/terminal/args.blood) and [tests](src/terminal/args_tests.blood) cover startup flags without launching a window. For example, this excerpt from the existing Blood regression test checks default terminal dimensions:

```blood
test "dm_parse_args default dimensions" {
    let def: DmArgs = dm_parse_args(Vec.new<str>())
    assert def.cols == 100u64 && def.rows == 30u64
}
```

Run this test in the prepared terminal workspace using the repository test script; `DmArgs` and `dm_parse_args` belong to the `bterm` namespace.

The [policy implementation and its tests](src/agent-policy/main.blood) verify that workspace names cannot be paths or traversal strings. This is an excerpt of the existing policy regression test:

```blood
test "workspace rejects paths and traversal" {
    assert valid_workspace("demo-1")
    assert !valid_workspace("../other")
    assert !valid_workspace("/tmp")
    assert !valid_workspace("-unsafe")
}
```

After building, run the policy's actual VM tests independently with the pinned compiler:

```sh
(cd src/agent-policy && BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 ../../.toolchain/blood --db ../../dist/policy-store test --engine vm)
```

### Security model

Managed local commands use macOS Seatbelt with a deny-by-default profile, a clean environment and named project folders. Workspace writes are allowed, outside file content is restricted, system resources and limited tool locations are readable, and local job networking is denied. Command arguments, output and job history remain local to Cell unless a client reads or shares them. Treat command output as untrusted data and avoid placing secrets in arguments or logs.

**Important:** Cell is a defence-in-depth prototype, not a hardened arbitrary-code sandbox, a VM, or an operating-system restriction on every AI tool. Interactive agent clients retain their independently configured tools and permissions. Remote execution is not sandboxed on the server. Approval scopes an individual request; it cannot guarantee what every authorised script or remote process will do.

## Performance and verification

Cell aims to combine native responsiveness with reliable AI workflows, rather than trade safety or terminal correctness for benchmark numbers.

Measure performance on your own Mac using the repeatable benchmark harness. It uses disposable terminal instances and comparable PTY workloads; it does not measure physical input-to-screen latency. Optional cross-terminal benchmark comparisons require the comparison terminal to be installed.

```sh
/usr/bin/python3 scripts/benchmark-terminal.py --rounds 3 --cell-app "$PWD/dist/Cell.app"
```

See [terminal compatibility tests](docs/terminal-compatibility.md) for the native verification procedure and [performance evidence](docs/performance.md) for measured comparison and profiling limitations. No unmeasured speed improvement is claimed.

**v0.1.3 Alpha, build 27:** The AI Command Centre is a resizable non-modal bottom pane, so the terminal remains usable while reviewing workspaces, jobs and saved permissions. Wide windows show workspaces and job output side by side; compact windows use a single scrollable view. The headless showcase uses deterministic synthetic projects and results.

**v0.1.2 Alpha, build 26:** Adds optional recurring SSH permissions for narrow read-only operation types and exact commands, scoped to the existing workspace, host registration, identity, privilege level and time limit. Permissions can be reviewed and revoked from the Command Centre; host registration, host removal, unrelated commands and local jobs still require individual approval. See [remote SSH safety](docs/remote-ssh.md#recurring-ssh-permissions).

**v0.1.1 Alpha, build 25:** Adds reviewed Alacritty and static WezTerm configuration migration. The native import workflow preserves existing Cell approval settings, uses an explicit preview and numbered backup, and never evaluates Lua or follows external includes. The import PR passed 291 local regression checks, ten terminal compatibility checks, optional native session restart, and a clean Apple Silicon GitHub build and package verification. See [migration documentation](docs/terminal-imports.md) and [verification evidence](docs/release-stability.md) for the earlier release-quality pass. Performance measurements and limitations are recorded separately in the [technical performance notes](docs/performance.md).

To reproduce the standard suite and the client-specific integration checks, build first, then run from a normal macOS terminal (the sandbox tests cannot be nested inside another restrictive sandbox):

```sh
./scripts/test.sh
./scripts/integrate-agent codex example --check
./scripts/integrate-agent claude example --check
```

## Current status

Cell is an experimental **alpha**, exploring what an AI-native terminal can be. It is not production-hardened or cross-platform. Public binary distribution is tracked separately on the release page, with verification and platform limitations. Broader terminal compatibility and remaining sustained-output bottlenecks are future work. Blood itself is an early-stage language; the source and compiler versions are pinned for reproducibility.

Further documentation: [Session recovery](docs/restore.md) · [Cursor settings](docs/cursor-width.md) · [Remote SSH safety](docs/remote-ssh.md).

## Contributing

See [contribution guidelines](CONTRIBUTING.md) for development and pull requests, and the [security policy](SECURITY.md) for private vulnerability reporting.

## Credits

Built by Synced on Anomaly's [Blood Terminal](https://github.com/anomalyco/blood/tree/v0.0.28/apps/bterm).

Cell's original code, documentation and artwork are released under the [MIT licence](LICENSE), retaining Anomaly's original MIT copyright notice for the Blood-derived work. Blood's [third-party notices](THIRD-PARTY-NOTICES.md) and [Unicode licence](UNICODE-LICENSE.txt) remain in force for the components they cover. The bundled Synced Sans and Synced Sans Mono font software remains separately licensed under [SIL OFL 1.1](assets/fonts/OFL.txt); it is not relicensed under MIT. tmux, OpenSSH, system Python and optional managed AI clients are installed separately under their own terms.

**Cell — your terminal, with AI working alongside you.**
