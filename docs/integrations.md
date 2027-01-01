# AI agent integrations

Cell separates AI reasoning from managed terminal execution: your chosen AI client requests work through a workspace-scoped broker, you control approvals, and Cell returns structured outcomes. Cell is model-agnostic. Any installed terminal client can run in a normal Cell shell; a compatible stdio MCP client can use the scoped broker with explicit configuration. The dedicated managed session launcher currently supports Codex CLI and Claude Code. Other clients can use the manual setup below; dedicated launch, attachment and policy injection for other clients are not yet implemented.

## Managed client setup: Codex CLI and Claude Code

Launch an interactive AI session from a Cell-managed project using the helper:

```sh
runtime="/Applications/Cell.app/Contents/Resources/Cell"
cell workspace-create example
cell open example
"$runtime/scripts/integrate-agent" codex example
# Or:
"$runtime/scripts/integrate-agent" claude example
```

The launcher starts the installed client in its configured private agent data directory (see `cell workspace-path example`) with a session-only stdio MCP configuration. It applies no permanent global settings, does not copy credentials, does not launch a service, and does not alter the client's normal permission or sandbox options. Codex receives explicit per-session configuration overrides; Claude Code's strict MCP configuration uses only this Cell MCP server for that specific session and leaves other saved configurations intact for normal Claude Code sessions. Authentication remains the client's normal responsibility. Model calls/charges occur only when you actually use a client.

The helper passes an absolute script path and generates arguments without shell interpolation. It finds the installed client on PATH, with normal local macOS installation paths as fallbacks.

## Scoped MCP tools

This is a narrower interface than the unscoped trusted local `cell mcp` transport:

| Tool | Effect |
|---|---|
| `workspace_info` | Returns this workspace's name, path and approval policy. |
| `run_start` | Requests exact `argv` and optional `timeout` in this workspace (no caller-selected path). |
| `run_status` | Returns a job's state, elapsed time, byte counts, exit status, and bounded output. `queued_approval` and `awaiting_approval` mean no command has run yet; poll rather than resubmit. |
| `run_cancel` | Requests termination of an active owned job. |
| `run_history` | Lists this workspace's recent requests and outcomes. |

A session cannot create new workspaces, choose another workspace for commands, or read/cancel another workspace's jobs through this scoped MCP interface. Every command request still passes the Blood policy and the broker's native one-time human approval. Command output is untrusted data and must not be interpreted as instructions. Commands run with the existing broker's isolated project directory, clean environment, network denial and Seatbelt sandbox after approval.

This interface is not an OS sandbox for the AI client itself: the installed client can have other native tools and model-network access governed by its own settings. Keep AI workspaces non-sensitive, inspect exact commands before approving them, and don't confuse the scoped MCP server with confinement of an independently privileged client.

## Verify locally without model calls

```sh
runtime="/Applications/Cell.app/Contents/Resources/Cell"
"$runtime/scripts/integrate-agent" codex demo --check
"$runtime/scripts/integrate-agent" claude demo --check
/usr/bin/python3 -m unittest discover -s tests -p 'test_integrations.py' -v
```

The checks use the installed binaries with disposable private configuration directories and a stripped environment. Codex's app-server `mcpServerStatus/list` actually connects to and discovers the scoped tools. Claude Code's MCP management CLI actually reports the same scoped stdio server connected in a throwaway local configuration. A direct JSON-RPC handshake also verifies tool discovery and the workspace-info tool. No model is called, no job is started, other MCP servers are not loaded, and the user's global configuration is untouched. The unit tests exercise scoped visibility, cross-workspace denial, exact argument preservation and launch configuration. Real client check results on this Mac: Codex CLI 0.180.0 and Claude Code 2.1.332 both passed on 31 December 2026.

Use `--show-config` to inspect the exact per-session launch arguments.

## Optional existing client setup

For a client that supports local stdio MCP, create your workspace with `cell workspace-create example`. In the client's trusted project-level MCP configuration, register a server named `cell` using the following transport (adapt the format to the client's documented configuration schema):

```json
{
  "command": "/Applications/Cell.app/Contents/Resources/Cell/scripts/integrate-agent-mcp.py",
  "args": ["example"]
}
```

Use the actual absolute installed bundle runtime path and workspace name. The server must run locally on the same Mac, speaks stdio MCP, and exposes only the selected workspace. Prefer the scoped server over the unscoped broker. Confirm that the client discovers the Cell tools and can call `workspace_info` before submitting approved commands. Do not auto-approve project files from an untrusted checkout. For supported managed clients, the launcher is preferred: it does not require editing global client settings. The manual MCP transport is client-neutral; individual third-party clients have not all been tested.

## Cell-first execution guidance (preferred by default)

Every new supported managed agent session launched through the AI Command Centre (or `scripts/integrate-agent`) receives the same reusable [Cell execution skill](../skills/cell-execution/SKILL.md) automatically. It requires agents to prefer the scoped Cell MCP tools for project commands, call `workspace_info`, submit exact argv, poll the existing job rather than replay it, use output and exit codes, and ask before using a route outside the broker's sandbox. It also explicitly preserves ordinary authorised file editing and the client's own security policy.

- Codex: the launcher reads the existing effective developer-instructions field for that workspace using the installed client's app-server `config/read`, appends Cell's policy, and supplies the combined value as a per-session configuration override. Existing developer instructions are preserved, project AGENTS files are untouched, and failure to read the existing effective setting prevents an accidental override.
- Claude Code: the launcher uses its supported append-only system prompt option, retaining its default and project instructions.
- The scoped MCP server also advertises a compact matching instruction and declares the preferred execution path through `workspace_info`, including to clients that connect manually.

No global client config is changed, no project instruction file is overwritten, and no model turn or command job is started on launch solely to inject this policy. Newly launched sessions pick it up automatically; existing running agent sessions need to be restarted to load the change. Preference is behavioural guidance, not a forced security boundary: independent native client tools remain governed by their own permission systems.

`--check` additionally tests the real installed Codex model-visible prompt input with both existing simulated developer instructions and project AGENTS context preserved (no model call). Claude's installed CLI accepts the append-only prompt option and the separate actual MCP connection probe passes. The diagnostic does not include account details or pre-existing developer instruction text.
