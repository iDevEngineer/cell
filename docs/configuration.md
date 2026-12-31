# Cell configuration and Ghostty comparison

Cell stores native TOML settings in `~/.config/cell/config.toml`. Settings edits the same file; Cmd+Shift+, reloads it. The [starter configuration](../config.example.toml) is a reference, not a command to overwrite a user's live preferences. Add only overrides that are useful; existing defaults do not need to be repeated. Cell's own field names use underscores. The optional Ghostty import is intentionally partial and reports ignored Ghostty options. Unknown native TOML keys currently have no effect.

## Appearance

| Ghostty setting | Cell status |
| --- | --- |
| `theme` | Built-in named themes; use Cell Dark or Cell Light. Synthwave is not currently a built-in theme. |
| `font-family`, `font-size` | `font_family`, `font_size`. The requested font must be installed or bundled. |
| `font-feature` | `font_features = ["calt", "liga"]`. Applies supported OpenType features; ligatures depend on the chosen font. |
| `cursor-style` | Terminal programs can select block, bar or underline via the terminal protocol. No persisted default shape preference yet. |
| `cursor-style-blink` | `cursor_blink`; `cursor_width` also controls the thickness of narrow cursor shapes. |
| `background-opacity`, `background-blur` | `background_opacity` (0.1–1.0) and `glass` (optional background blur). |
| `background-opacity-cells` | No switch yet. Default background is transparent at the selected opacity; explicitly coloured cell backgrounds stay opaque. |
| `window-padding-x`, `window-padding-y` | `padding_x`, `padding_y`, in logical points. |
| `window-padding-balance` | No balancing preference yet. |
| `window-save-state` | Geometry, tabs, splits, working directories and focus are restored on ordinary launches. Fresh login shells, not live process replay. No separate mode setting. |
| `unfocused-split-opacity` | `unfocused_split_opacity`; dims inactive split panes. |

## Behaviour and macOS

| Ghostty setting | Cell status |
| --- | --- |
| `shell-integration = zsh` | `shell_integration = true` detects supported local shells. Prompt boundaries and working-directory markers are provided. |
| `shell-integration-features` | Partial: prompt/directory tracking and terminal escape support; no feature selector or automatic Ghostty-style SSH environment/terminfo installation or sudo hook. Cell uses standard xterm-256color for ordinary local PTYs. |
| `copy-on-select` | `copy_on_select`. Optional, default off. |
| `confirm-close-surface` | `confirm_close`. Keeping confirmation on is safer for running shells. |
| `clipboard-paste-protection` | Built-in safe-paste protection for risky input. Not a configurable bypass. `clipboard_write = "ask"` separately controls terminal-program clipboard writes. |
| `clipboard-trim-trailing-spaces` | No separate preference yet. |
| `mouse-hide-while-typing` | No preference yet. |
| `scrollback-limit` | `scrollback_lines` (default 10,000 lines). Ghostty's value is bytes, so do not copy the same integer expecting the same limit. New panes use the configured limit. |
| `image-storage-limit` | Kitty graphics transfer limits exist; no configurable image-storage budget yet. |
| `notify-on-command-finish`, `-action`, `-after` | Terminal-requested notifications and managed agent job status exist. No general elapsed-shell-command notification policy yet. |
| `macos-option-as-alt` | `option_as_alt = "none"`, `"left"`, `"right"` or `"both"`. Option-as-Alt changes the ability to type macOS special characters. |
| `macos-titlebar-style` | Custom tab strip; no titlebar-style selector. |
| `macos-non-native-fullscreen` | No non-native fullscreen/menu visibility setting. |
| `quit-after-last-window-closed` | No explicit setting; Cell stays resident when a global quick-terminal hotkey is registered. Managed detached sessions are separate from ordinary window lifetime. |

## Quick terminal and keyboard shortcuts

Optional `quick_terminal_hotkey = "ctrl+grave"` registers a global toggle. The built-in panel is top-centred and targets 45% of the visible screen height (bounded to fit); position, size, and animation duration are not currently configurable. Use a shortcut that does not conflict with macOS window cycling or another terminal.

| Ghostty shortcuts | Cell support |
| --- | --- |
| Cmd+D / Cmd+Shift+D, Cmd+W / Cmd+Shift+W | Built in: split right/down, close pane/window. |
| Cmd+Alt+arrows | Built in: navigate splits. |
| Cmd+Ctrl+arrows and Cmd+Ctrl+= | Built in: resize by five percentage points per press and equalise. The Ghostty numeric resize suffixes are not supported. |
| Cmd+T | Built in: new tab. |
| Cmd+Shift+left/right | Supported via `[keys]` overrides in the sample; Cell's defaults are Cmd+Shift+[ / ] and Ctrl+Tab / Ctrl+Shift+Tab. |
| Cmd+Shift+O (`prompt_tab_title`) | Not implemented. |
| Global Cmd+grave | Use `quick_terminal_hotkey` with a valid chord, such as `"ctrl+grave"`; a `global:` keybind is not the registration mechanism. |
| Cmd+plus/minus/zero | Built in: font increase/decrease/reset by one point; use canonical actions without numeric suffixes. |
| Cmd+K / Cmd+, / Cmd+Shift+, / Cmd+Shift+P | Built in: clear scrollback (not necessarily the current application screen), open Settings pane, reload TOML, command palette. |
| Cmd+R (`toggle_readonly`) | Not implemented. |

## Priorities for future development

1. Default cursor shape, paste visibility/trim controls (without weakening safe-paste approval), and command completion notifications with time threshold, focus awareness, and exit status.
2. Rename tabs and read-only panes, useful for separate human/agent workspaces.
3. Configurable quick-terminal layout, explicit resident-app behaviour and split resize increments.
4. Optional coloured-cell opacity and balanced padding. Add an image cap only with verified memory accounting and eviction; preserve the default standard terminal type rather than adding Ghostty-specific SSH workarounds.

Keep configuration native to Cell: do not add knobs that are not actually used by the renderer, terminal host, or command dispatcher.
