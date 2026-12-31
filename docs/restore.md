# Native session restoration

Cell restores standard windows (logical width, height and native desktop position), tab order and active tabs, nested split orientation/ratios, focused panes and each pane's last valid local working directory. It always starts a fresh shell in the restored directory; if that directory is unavailable it falls back to the ordinary shell default. No terminal text, shell history, commands, environment variables, application titles, running jobs or credentials are persisted or replayed.

The private JSON sidecar is next to the default config (`config.toml.session.json`, mode 0600 for new files). Changed layouts are durably/atomically saved every two seconds and before the clean application quit. Closing all windows intentionally clears the saved layout but retains the last closed window’s position and size. A new window uses that geometry without resurrecting any closed tabs or commands. A saved frame is fitted to the current usable screen (including changed or missing displays); old v1 files without origins still restore normal layouts. The format has a version, a 256 KiB size bound and 12-window/96-pane cap. Invalid, corrupt, cyclic, excessively large or non-private snapshots are ignored; an ordinary blank session starts. Explicit `--dir`, `--cmd`, `--config`, headless screenshots/demos, and `CELL_NO_RESTORE=1` bypass both restoration and saving.

## Verification

The native Blood tests in `src/terminal/session_restore_tests.blood` cover round-trip layout/CWD, bounded graph validation, malformed input, and durable private file IO. The opt-in restart integration smoke test opens two disposable native launches with a temporary home/config and five inert shell processes; it verifies two windows, three tabs, nested horizontal/vertical splits, split ratios, focus, working directories, private permissions and no command replay. It terminates only the process group of its own candidate and tests the next startup against the resulting saved snapshot.

On macOS with WindowServer access, from the Cell checkout:

```sh
/usr/bin/python3 scripts/test-session-restore.py --binary dist/cell-native
# or: /usr/bin/python3 scripts/test-session-restore.py --cell-app dist/Cell.app
```

A candidate from the build directory (not an installed app or the user's current sessions) is required.

The separate real native position/size smoke test requires macOS Accessibility permission for the testing process and moves only its own disposable candidate windows:

`/usr/bin/python3 scripts/test-window-placement.py --binary dist/cell-native`
