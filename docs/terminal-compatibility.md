# Native terminal compatibility checks

Run the full native release in separate scratch windows, with a private home and temporary config. Nothing is copied from the real user's shell, Git, SSH or agent credentials. For the SSH check an ephemeral local-only OpenSSH daemon uses temporary key pairs, strict host-key verification, a fixed remote command and forwarding disabled. No external host is contacted. It is shut down when the test completes. Native WindowServer access and loopback networking are required.

```sh
/usr/bin/python3 scripts/test-terminal-compat.py --app dist/Cell.app --output dist/terminal-compatibility.json
```

Checks include:
- a real 100 × 30 `xterm-256color` PTY and system terminfo;
- VT cursor responses across colour sequences, double-width text and alternate screen entry/exit;
- real curses drawing, Vim full-screen editing and Git with the system less pager;
- scratch Zsh command output and non-zero exit;
- authenticated local SSH with the expected remote PTY dimensions;
- version/help commands for the installed managed agent clients without credentials or model requests;
- a final VT query after all the applications, proving the terminal remains responsive.

The test captures pass/fail in a local JSON report. It is not a claim of full terminal protocol parity, keyboard/clipboard/IME correctness, remote-server compatibility, completed AI turns or visual parity with Ghostty. Interactive agent launch/configuration and persistent-session tests are separate. In particular, the test does not use a live AI model or touch existing shell sessions.
