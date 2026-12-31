# Ghostty settings reference

For native Cell configuration and other import sources, read the [configuration guide](configuration.md) and [migration guide](terminal-imports.md). Cell stores native TOML settings in `~/.config/cell/config.toml`. Settings edits the same file; Cmd+Shift+, reloads it. The [starter configuration](../config.example.toml) is a reference, not a command to overwrite a user's live preferences. Add only overrides that are useful; existing defaults do not need to be repeated. Cell's own field names use underscores. Terminal imports are intentionally partial. See [migration guide](terminal-imports.md) for supported formats and safety limits. Unknown native TOML keys currently have no effect.

## Appearance

| Reference setting (Ghostty) | Cell status |
| --- | --- |
| `theme` | Built-in named themes; use Cell Dark or Cell Light. Synthwave is not currently a built-in theme. |
| `font-family`, `font-size` | `font_family`, `font_size`. The requested font must be installed or bundled. |
| `font-feature` | `font_features = ["calt", "liga"]`. Applies supported OpenType features; ligatures depend on the chosen font. |
| `cursor-style` | `cursor_shape = "block"`, `"bar"` or `"underline"`. Terminal applications can override this fallback using DECSCUSR; clearing/resetting their override returns to the configured default. |
| `cursor-style-blink` | `cursor_blink`; `cursor_width` also controls the thickness of narrow cursor shapes. |
| `background-opacity`, `background-blur` | `background_opacity` (0.1–1.0) and `glass` (optional background blur). |
| `background-opacity-cells` | No switch yet. Default background is transparent at the selected opacity; explicitly coloured cell backgrounds stay opaque. |
| `window-padding-x`, `window-padding-y` | `padding_x`, `padding_y`, in logical points. |
| `window-padding-balance` | `padding_balance`: centres any leftover fractional grid space, keeping the same PTY dimensions. |
| `window-save-state` | Geometry, tabs, splits, working directories, explicit tab and terminal titles, and focus are restored on ordinary launches. Fresh login shells, not live process replay. No separate mode setting. |
| `unfocused-split-opacity` | `unfocused_split_opacity`; dims inactive split panes. |

## Behaviour and macOS

| Reference setting (Ghostty) | Cell status |
| --- | --- |
| `shell-integration = zsh` | `shell_integration = true` detects supported local shells. Prompt boundaries and working-directory markers are provided. |
| `shell-integration-features` | Partial: prompt/directory tracking and terminal escape support; no feature selector or automatic Ghostty-style SSH environment/terminfo installation or sudo hook. Cell uses standard xterm-256color for ordinary local PTYs. |
| `copy-on-select` | `copy_on_select`. Optional, default off. |
| `confirm-close-surface` | `confirm_close`. Keeping confirmation on is safer for running shells. |
| `clipboard-paste-protection` | Built-in safe-paste protection for risky input. Not a configurable bypass. `clipboard_write = "ask"` separately controls terminal-program clipboard writes. |
| `clipboard-trim-trailing-spaces` | No separate preference yet. |
| `mouse-hide-while-typing` | `mouse_hide_while_typing`; pointer hides during input and returns on movement, click, focus loss or opening Settings. |
| `scrollback-limit` | `scrollback_lines` (default 10,000 lines). Ghostty's value is bytes, so do not copy the same integer expecting the same limit. New panes use the configured limit. |
| `image-storage-limit` | Kitty graphics transfer limits exist; no configurable image-storage budget yet. |
| `notify-on-command-finish`, `-action`, `-after` | `command_finish_notifications` and `command_finish_after_seconds` (5–3600 seconds). For integrated shells, notifications show elapsed execution time and exit status only when the pane is unfocused; no command text, no bell, and no duplicate completion alerts. |
| `macos-option-as-alt` | `option_as_alt = "none"`, `"left"`, `"right"` or `"both"`. Option-as-Alt changes the ability to type macOS special characters. |
| `macos-titlebar-style` | Custom tab strip; no titlebar-style selector. |
| `macos-non-native-fullscreen` | No non-native fullscreen/menu visibility setting. |
| `quit-after-last-window-closed` | No explicit setting; Cell stays resident when a global quick-terminal hotkey is registered. Managed detached sessions are separate from ordinary window lifetime. |

## Quick terminal and keyboard shortcuts

Optional `quick_terminal_hotkey = "ctrl+grave"` registers a global toggle. `quick_terminal_position` selects top, bottom, left or right; `quick_terminal_size` sets the fraction of available screen space in the opening direction (0.2–0.9), default 0.45. The panel stays inside the selected display work area. Animation duration is not currently configurable. Use a shortcut that does not conflict with macOS window cycling or another terminal.

| Ghostty shortcuts | Cell support |
| --- | --- |
| Cmd+D / Cmd+Shift+D, Cmd+W / Cmd+Shift+W | Built in: split right/down, close pane/window. |
| Cmd+Alt+arrows | Built in: navigate splits. |
| Cmd+Ctrl+arrows and Cmd+Ctrl+= | Built in: resize by five percentage points per press and equalise. The Ghostty numeric resize suffixes are not supported. |
| Cmd+T | Built in: new tab. |
| Cmd+Shift+left/right | Supported via `[keys]` overrides in the sample; Cell's defaults are Cmd+Shift+[ / ] and Ctrl+Tab / Ctrl+Shift+Tab. |
| Cmd+Shift+O (`prompt_tab_title`) | Opens a compact, focused title field with the current title selected. Empty or Automatic restores the default. Native action: `rename_tab`. |
| Global Cmd+grave | Use `quick_terminal_hotkey` with a valid chord, such as `"ctrl+grave"`; a `global:` keybind is not the registration mechanism. |
| Cmd+plus/minus/zero | Built in: font increase/decrease/reset by one point; use canonical actions without numeric suffixes. |
| Cmd+K / Cmd+, / Cmd+Shift+, / Cmd+Shift+P | Built in: clear scrollback (not necessarily the current application screen), open Settings pane, reload TOML, command palette. |
| Cmd+R (`toggle_readonly`) | Toggles the active pane read-only. Prevents user input to the PTY while preserving output, selection, searching and scrolling. Not an agent execution sandbox. Native action: `toggle_read_only`. |

## Terminal context menu (macOS)

Right-click or Control-click a terminal pane to access the native menu. In mouse-aware programs, Shift-right-click requests Cell's menu instead of the application's mouse action. Context actions apply to the pane clicked, not an unrelated focused pane.

| Action | Behaviour / configurable action |
| --- | --- |
| Copy / Paste | Copy appears when text is selected. Paste respects the existing safe-paste and read-only guards and is unavailable if no text is on the clipboard. |
| Split Right / Left / Down / Up | Focuses the new pane in the chosen direction: `new_split:right`, `new_split:left`, `new_split:down`, `new_split:up`. |
| Close Split | Uses the existing close and confirmation policy (`close_surface`). |
| Reset Terminal | Resets the local emulator, clears its screen and scrollback and restores terminal modes; does not restart the running shell or send a reset command to a remote host (`reset_terminal`). |
| Toggle Terminal Inspector | Displays the live pane's grid, scrollback, terminal modes, cursor, palette and graphics information (`toggle_terminal_inspector`). |
| Terminal Read-only | Toggles that pane's input guard (`toggle_read_only`). |
| Change Tab Title / Change Terminal Title | Independent names, retained in the private session snapshot. The current title is prefilled and selected, so typing replaces it; standard text-field editing is available. Choose Automatic or leave blank to clear the override (`rename_tab`, `rename_terminal`). |
| AutoFill | Native macOS system-provided submenu when available. Cell does not retrieve or store passwords or contact/card details. |

## Remaining configuration gaps

Optional clipboard trimming, explicit coloured-cell opacity, configurable split resizing increments, image-cache accounting/limits, non-native fullscreen and a separate resident-app policy are still potential future enhancements. Preserve the standard terminal type rather than adding Ghostty-specific SSH workarounds.

Keep configuration native to Cell: do not add knobs that are not actually used by the renderer, terminal host, or command dispatcher.
