# Approved remote SSH workspaces

Cell now provides a separate remote execution route. Normal local broker jobs remain network-denied. A remote host belongs to exactly one managed workspace; a host entry does not grant permission to execute any command. The signed native app continues to use the local broker with exact approvals, queueing, status, bounded stdout/stderr, cancellation and history. No existing SSH configuration or live servers are changed by installing Cell.

## Human and agent workflow

1. In the AI Command Centre, select a workspace. **Approved SSH hosts** shows the registered alias, literal IP, account, port and public host-key fingerprint. Use **+ SSH Host** to propose a registration. An agent launched from Cell can use `ssh_hosts` and `ssh_host_add` (or `ssh_known_host_keys` to find only a matching pre-existing public key in local known_hosts, without networking). Confirm actual host identity via a trusted source, such as a console's `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`; a pre-existing known_hosts entry is a candidate, not independent verification.
2. Registration displays a native **Add host** consent dialog with the workspace, exact IPv4 endpoint and login, SHA-256 host-key fingerprint and the chosen existing private-key filename under `~/.ssh`. Denying or closing the dialog prevents registration; accepting adds a private local record and makes **no connection**. Existing aliases cannot be silently overwritten. The approved host can be removed with a separate **Remove host** approval and then re-registered if the key, endpoint or local identity changes.
3. Request **SSH Command**, or the scoped `ssh_run_start` tool, with an alias and exact argv. The native **Run once** dialog specifies the remote target, fingerprint, account, argv, time limit and remote permissions. Approve only the action you expect. The AI gets the queued/awaiting result and polls `run_status`; ordinary Cell windows need not open or focus. SSH runs headlessly after approval; status includes exit code, stdout/stderr, and bounded bytes and duration. The user can cancel from the existing Command Centre, and the agent can cancel its own workspace job.

### Native JSON entry examples

**+ SSH Host** (example placeholders only; replace with independently verified information, never paste a private key):

```json
{"alias":"lab","address":"192.0.2.10","port":22,"user":"operator","host_key":"ssh-ed25519 REPLACE_WITH_VERIFIED_PUBLIC_HOST_KEY","identity":"id_ed25519"}
```

**SSH Command:**

```json
{"alias":"lab","argv":["/usr/bin/uptime"],"timeout":30}
```

The `Remove Host` field expects the alias. Host aliases are lowercase letters, digits, `_` and `-`. Scope one independently editing agent to one workspace. Host entry lookup is against that workspace only. Use local CLI equivalents without showing the Cell window:

```sh
cell ssh-host-list demo
cell ssh-host-add-json demo '{"alias":"lab","address":"192.0.2.10","port":22,"user":"operator","host_key":"ssh-ed25519 REPLACE_WITH_VERIFIED_PUBLIC_HOST_KEY","identity":"id_ed25519"}'
cell ssh-start-json demo '{"alias":"lab","argv":["/usr/bin/uptime"],"timeout":30}'
cell ssh-host-remove demo lab
cell status JOB_ID
```

The five added workspace-scoped MCP tools are `ssh_hosts`, `ssh_known_host_keys`, `ssh_host_add`, `ssh_host_remove`, `ssh_run_start`; existing `run_status`, `run_cancel`, and `run_history` handle remote jobs. Open a new managed agent session to refresh the advertised MCP inventory. All host proposals and remote operations require separate exact approvals; no automatic approval is stored. No external model requests are required to verify the registration and approval integration.

## Security boundary and limitations

- Initially literal IPv4 endpoints and normal POSIX remote shells only. Stable friendly aliases are separate from the network endpoint. Host-key types Ed25519, RSA ≥ 2048 bits and named ECDSA curves are supported; RSA/SHA-1 algorithm availability still follows OpenSSH policy. Key changes require explicit removal and re-registration. The host key must be supplied as public OpenSSH type/base64, never a password or private key. No scanning or trust-on-first-use. A matching known_hosts lookup is offline and does not expose unrelated entries or expose private keys; revoked or CA records are not proposed.
- Registry directories and records are private (0700/0600) under the local agent state, outside managed workspace folders. Host records are published without replacement, and validated again for a command after human approval. The identity is a user-owned, regular, mode-private filename in `~/.ssh`, no symlinks or arbitrary paths; only file metadata is inspected, and file changes require re-registration. The broker does not open the private key or hand it to the agent; fixed OpenSSH reads only the approved identity and isolated known_hosts. No password prompts or key/passphrase forwarding. Encrypted identities requiring interactive unlocking are unsupported by this batch-mode route; use the normal human SSH terminal for that task. An explicit `ssh-keygen` read-only lookup is limited to matching public entries of the existing local known_hosts file.
- The fixed SSH process disables global/user SSH configuration, proxy/forwarding, agent authentication/forwarding, interactive authentication, certificate discovery, connection sharing and local commands, and pins the independently verified host key. The macOS Seatbelt profile blocks arbitrary local executable launches, restricts file access to system resources and the selected identity/temporary pinned known_hosts, and allows network outbound only on the approved TCP port (localhost-only for loopback). The literal destination is enforced by fixed argv, not by a per-IP Seatbelt rule. No arbitrary network access is added to local command jobs. Remote command argv is POSIX-quoted once for the remote shell; control characters are disallowed, and user input never becomes local shell syntax. Agent output is untrusted and displayed as plain text.
- This is **not** a remote filesystem sandbox or a guarantee that a same-user interactive client with its own permissions cannot access the network directly. The remote account's own permissions, shell and server policy apply. Prefer least-privilege remotely scoped accounts; do not register administrator credentials for routine work. Remote commands can read/write what that account can read/write. Interactive SSH, terminal prompts, port forwards, SCP/SFTP, local tools that require remote network connectivity beyond SSH commands, and arbitrary SSH options remain intentionally unsupported by this broker path. Human SSH through a normal terminal is unchanged.
- Timeout/cancel terminates the local SSH process; remote completion is unknown and a remote process may continue. Exit 255 or a worker interruption during execution also means SSH transport/command outcome is uncertain. Never blindly retry an ambiguous command. Revocation stops future dispatches but does not stop already dispatched commands. No live infrastructure host is registered or contacted by setup/testing.

## Verification

`tests/test_remote_ssh.py` uses temporary keys and a disposable loopback-only OpenSSH daemon with a constrained fixture command. It verifies denied host creation, approved registration without network access, lookup isolation/revocation, exact remote argv transmission including spaces and shell metacharacters, local identity validation, wrong pinned key refusal, remote exit status, timeout/cancellation uncertainty, interrupted loopback transport without replay, denied command dispatch, removal and workspace isolation. Consent is mocked only in the test fixture; AppleScript is compiled (not executed) separately. The native application and scoped client configurations are tested without model calls. This is a local alpha, not universal server compatibility or a hardened hostile-code sandbox.

### Permission wording

The permission dialog now leads with the action the AI agent would like to take, followed by connection details and what allowing it means. **Don’t allow** remains the default; **Run once**, **Add host** and **Remove host** retain the same explicit, single-action consent. Closing, cancelling or timing out still denies the request. No trust or execution policy was changed.
