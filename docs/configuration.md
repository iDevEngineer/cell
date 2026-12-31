# Cell configuration

Cell is configured natively in `~/.config/cell/config.toml`. The Settings pane edits the same file. Use Cmd+Shift+, to reload it. On systems with `XDG_CONFIG_HOME`, Cell uses `$XDG_CONFIG_HOME/cell/config.toml`. A [starter TOML file](../config.example.toml) provides an annotated example; only override the defaults you need.

## Appearance and typography

| Cell setting | Purpose |
| --- | --- |
| `theme` | Built-in colour theme, including Cell Dark and Cell Light. |
| `font_family`, `font_size` | Terminal typeface and point size. The font must be available on the Mac. |
| `font_features` | OpenType features such as `["calt", "liga"]`; available ligatures depend on the font. |
| `line_height`, `cell_width` | Grid spacing multipliers. |
| `padding_x`, `padding_y`, `padding_balance` | Logical-point padding and balanced fractional space around the PTY grid. |
| `background_opacity`, `glass` | Default background opacity (0.1–1.0) and optional blur; text stays opaque. |
| `unfocused_split_opacity` | Dimming amount for inactive splits. |
| `cursor_shape`, `cursor_blink`, `cursor_width` | Default shape, blinking and thickness. Programs can override the style through standard VT sequences. |

## Terminal behaviour

| Cell setting | Purpose |
| --- | --- |
| `scrollback_lines` | New pane history in lines (default 10,000). |
| `shell_integration` | Prompt and working-directory tracking for supported shells. |
| `copy_on_select`, `clipboard_write` | Optional selection copy and terminal-program clipboard write policy (`ask`, `allow`, `deny`). Safe paste protection remains active. |
| `confirm_close` | Confirm closure of active terminal sessions. |
| `option_as_alt` | macOS Option-key behaviour (`none`, `left`, `right`, `both`). |
| `mouse_hide_while_typing` | Hide pointer during input; restore on motion or focus change. |
| `bell_visual`, `bell_haptic` | Bell feedback. |
| `command_finish_notifications`, `command_finish_after_seconds` | Notifications for integrated shell commands finishing while unfocused. |
| `headless_agent_sessions` | Start managed agent sessions detached by default; no GUI flicker. |
| `quick_terminal_hotkey`, `quick_terminal_position`, `quick_terminal_size` | Optional quick terminal shortcut, screen edge, and fractional size (0.2–0.9). |

Normal launches restore window geometry, tabs, splits, titles, focus and working directories. They open fresh shells rather than replaying commands. Consult [session recovery](restore.md), [managed agent sessions](persistent-agent-sessions.md) and [integrations](integrations.md) for more details.

## Shortcuts and context menu

Cell supports customizable shortcut overrides in the `[keys]` TOML table. Default bindings include Cmd+D / Cmd+Shift+D (splits), Cmd+T (new tab), Cmd+W (close surface), Cmd+Shift+O (rename tab), Cmd+R (read-only), Cmd+K (clear scrollback), Cmd+, (Settings) and Cmd+Shift+, (reload). The Settings Shortcuts tab describes the active actions including any custom overrides.

Right-click or Control-click a pane (Shift-right-click when a TUI captures mouse input) to copy selected text, paste, split in four directions, close a split, reset its terminal emulator, toggle Terminal Inspector, toggle read-only, rename a tab or terminal, and access macOS-provided AutoFill when available. Reset affects the emulator, not the active shell; read-only blocks user input but is not an execution sandbox.

## Migrating from another terminal

See [terminal migration](terminal-imports.md) for supported sources, explicit preview and import limits. The [Ghostty settings mapping](ghostty-mapping.md) remains a technical reference for existing configurations, not a specification of Cell's identity. Optional comparisons are recorded in the [performance notes](performance.md).
