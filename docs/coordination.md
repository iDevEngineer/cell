# Agent coordination

Use the AI Command Centre to monitor local workspaces. Choose a project, then
start a supported managed AI client in a detached session by default and attach only when desired. Each client's own permissions still
apply; Cell's broker is scoped to the selected project and has no network
access.

- Project rows show running broker jobs, jobs needing your approval, and
  queued approval requests. The recent job list also prioritises active jobs, including older requests.
  A persistent active-job index is backfilled once on upgrade; subsequent
  refreshes read active status plus at most 100 recent records (metadata-only
  sorting of the history directory; the panel displays at most 40 jobs).
- The live session list shows attached and detached managed agent sessions.
  Closing their tab detaches; selecting the project and corresponding client
  reconnects. No model session is created merely by listing active sessions.
- Each broker command enters a queue. Only one native macOS approval dialog
  appears at once across all projects. When its turn arrives, a one-time
  system notification identifies the project and prompts you to review the
  exact command in the dialog. If notifications are suppressed by macOS,
  the dialog remains authoritative. Banner contents never include command
  arguments or output and the banner cannot approve the request.
- The exact command, workspace and timeout must still be approved in the
  dialog. Denying, closing, cancelling or allowing the dialog to expire
  never starts the command. Requests waiting more than five minutes in the
  queue expire without execution. Approval is not reused for later requests.
- Only the approval dialog is serialised; after individual approvals,
  commands can execute concurrently in isolated workspaces.
- Running jobs report elapsed time and bytes of output at approximately
  0.75-second intervals. The native panel refreshes about every 1.2 seconds
  when open; no fake percentage is shown. Job output is bounded and the panel
  sanitises terminal escape sequences. Non-zero exit codes are marked failed
  rather than completed. Cancelling a queued job stops it before approval,
  and cancelling a running job terminates its process group.
- Each new job carries a worker lease transferred atomically from submission
  to the worker. A status/history refresh detects a lost lease, records the
  interrupted job as failed, and never replays it. A separate command
  guardian monitors the worker's lifetime and stops the dedicated local
  command group if the worker dies unexpectedly. If execution had started,
  check what work occurred before requesting it again; interruptions do not
  roll back effects. Existing pre-lease jobs are not guessed at or signalled
  by PID. A process that deliberately creates a separate process group or
  session is outside the guardian's guarantee.
- Broker state, jobs and workspace roots must be user-owned directories
  with mode 0700. Unsafe roots are rejected rather than silently changing
  their permissions. Keep the data root in a trusted private location.
- This is not an unattended scheduler or a blanket approval. Local AI CLI
  sessions can still use their own tools subject to their respective
  sandbox/approval settings.

## Verification

Run `/usr/bin/python3 -m unittest discover -s tests -p 'test_coordination.py' -v`
in a normal terminal (not inside an existing restrictive sandbox). Disposable
fixtures test real macOS sandboxed command execution in two separate project
directories, with explicit mocked native consent; the test asserts both jobs
are running simultaneously, live output separation/progress, pending
cancellation, failed exit codes, queued expiry and the absence of duplicate
notifications. It does **not** submit a model request or click a real native
approval dialog. The standard agent tests still prove denied requests cannot
execute and verify the sandbox's read/write/network boundaries.

The focused release stability suite, `tests/test_release_stability.py`, adds a
twelve-job concurrent isolation check, duplicate-dispatch checks, abandoned
submission and real worker-crash tests (including cessation of a running
sandboxed command's heartbeat). It also verifies rejection of unsafe
storage-root modes and verifies the command guardian cannot import a
workspace-controlled Python user-site hook. Native human consent remains
mocked only in these fixtures. A pending consent window left by an interrupted worker
cannot dispatch its request, and can remain visible until its own timeout.

This release pass covers these specific broker and lifecycle behaviors, not
an exhaustive hostile-code or enterprise security audit. The broker is not
a security boundary against an independent program already running under
the same macOS account. The Blood toolchain remains experimental; do not
treat this local alpha as a production-grade hardened isolation platform.
