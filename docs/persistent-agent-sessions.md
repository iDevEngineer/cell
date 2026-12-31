# Persistent managed agent sessions

Explicitly open the AI Command Centre, select a managed workspace, then choose
the **Start** button for an available managed client. With headless mode enabled (default), the button starts the existing scoped integration launcher in a detached PTY, opening no tab. Repeat starts are idempotent. Select the corresponding **Attach** button to view that same running process. Turn off Settings → Terminal → AI agent sessions → Headless agent sessions for the previous visible start/reconnect behaviour. One live session per workspace/client is allowed;
different workspaces and different clients run concurrently. Use a separate
managed workspace for independently editing agents; two clients in one workspace
share that directory and can conflict.

- Close the terminal tab, window or Cell to detach. Alternatively, use Ctrl+B,
  then D (lowercase d) inside the session. The CLI keeps running; closing Cell
  is not a "stop work" instruction.
- Reopen Cell and select the same workspace and its Attach button to reconnect (or the client button when headless is off). A new
  terminal takes over from the previous attachment, preventing multiple
  competing input streams. Use the agent's own quit/exit command to end the live
  process. Closing terminal chrome alone does not end it.
- An ordinary restored terminal layout has no agent command replay. Reattach
  via the panel; restored shell tabs do not automatically start agents.
- Host restart, logout (depending on macOS process lifetime), tmux server
  termination, or an agent exiting ends live persistence. This is not crash
  recovery of a model's internal state. Do not rely on it for unattended remote
  or production work.
- Requires the local Homebrew tmux binary at `/opt/homebrew/bin/tmux`. No
  installation or changes are made to normal tmux or client settings.
  The server uses its own strictly private socket in `.agent-session/` under the private agent data root, its own
  committed configuration and no transcript files. It uses standard home-directory
  client authentication/configuration, not inherited workspace-specific token,
  credential, SSH socket or profile variables. The live terminal buffer
  remains in server memory. The usual workspace and native approval broker
  continue to apply; no approvals are carried over to a new execution request.
  The official client itself retains its usual permissions; this is not an OS
  sandbox for the interactive client.
- Session list is bounded and contains only identifiers and attachment state
  (not commands or terminal output). From the Cell repository:
  `cell session list`, `cell session start codex WORKSPACE` (detached),
  `cell session attach codex WORKSPACE` (existing only),
  `cell session detach codex WORKSPACE` (the client argument selects a supported launcher).
  The explicit CLI start is always detached; the setting changes the GUI launch preference only. The ordinary command broker already runs in the background and still requires native approval or a matching user-saved SSH operation or exact-command permission.

## Verification

Run `/usr/bin/python3 tests/test_persistent_sessions.py`. The test uses a
disposable directory and an inert stand-in for the integration launcher, starts
two independent PTYs, verifies workspace scope and the precise same process
survives abrupt attachment termination then accepts input after reconnection.
The test checks no input or command is replayed, mode 0700/0600 socket controls,
and rejection of unsafe workspace names/symlinks and shared state directories.
It does not contact a model provider or use the user's active sessions.

For an optional real candidate GUI restart (two independent launches using a
temporary home and inert CLI), run
`/usr/bin/python3 tests/test_persistent_sessions.py --native /path/to/built/cell-native`.
Do not use the installed app or run alongside performance measurements.

### Headless verification (build 9)

The 179 native app tests include a deterministic UI-dispatch test: pressing the headless Start action sends the exact detached-session request, shows the returned detached state and leaves the tab, pane and window counts unchanged. The graphical panel was also rendered from the signed candidate with a synthetic attached/detached workspace fixture. The real local tmux integration launches two inert, independent sessions from noninteractive processes (no attached client), rejects unsafe names, confirms duplicate starts are idempotent, attaches to the same original PID, and verifies that requesting an attach to a non-existent session cannot create one. Actual native attach, app restart, and compatibility tests also passed. The native action test uses a deterministic process fixture rather than a live model or simulated desktop mouse; no model request was submitted.
