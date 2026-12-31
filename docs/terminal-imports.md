# Import settings from another terminal

Cell has its own native TOML configuration. Migration is a one-time action, not a live dependency on the previous terminal. Open **Settings → Behavior → Import from another terminal** and choose a source.

For Alacritty and WezTerm, Cell looks for the first configuration file in the standard user locations, parses only recognised settings, and displays a preview. Select **Apply import** to save the proposed settings or **Cancel** to leave Cell unchanged. Existing known Cell preferences not explicitly imported are retained. If Cell's configuration changes after preview, start a new import. The original Cell config is saved in a new numbered `.import-N.bak` sibling before its canonical TOML is written; this also preserves comments and unknown fields from the old file in the backup. Source files are never modified.

## Supported sources

| Terminal | Configuration | Supported subset |
| --- | --- | --- |
| Alacritty | Modern TOML (`alacritty.toml`) | Normal font family and size; window opacity, blur, padding and balance; Option-as-Alt; scrollback history; selection copy; pointer hiding; cursor shape and default On/Off blink; simple modified keyboard shortcuts for known terminal actions. |
| WezTerm | Static Lua (`wezterm.lua`) | Literal font family/size, line-height, opacity, scrollback lines, default cursor style, symmetric numeric padding, and colour scheme only when it matches a built-in Cell theme exactly. |
| Ghostty | Key-value configuration | Existing [Ghostty mapping reference](ghostty-mapping.md); the existing import action confirms replacement and creates a `.bak` when a Cell config exists. |

### Alacritty

Supported user locations, in order:

- `$XDG_CONFIG_HOME/alacritty/alacritty.toml`
- `$XDG_CONFIG_HOME/alacritty.toml`
- `~/.config/alacritty/alacritty.toml`
- `~/.alacritty.toml`

For example:

```toml
[font]
size = 16
normal = { family = "JetBrains Mono" }

[window]
opacity = 0.95
padding = { x = 12, y = 8 }

[scrolling]
history = 25000
```

The importer does not follow external includes, import custom palettes or font offsets, copy commands, key-generated text, environment variables, shells, or terminal permission settings. Mode-dependent or ambiguous shortcuts are skipped. Cell imports only unconditional, modified shortcuts for supported Copy/Paste, font sizing, new-window/new-tab and tab-navigation actions. Other bindings remain in the existing Alacritty file. Older YAML configs are not supported; users may migrate them in Alacritty first.

See [Alacritty's official configuration reference](https://alacritty.org/config-alacritty.html).

### WezTerm

Supported user locations: `$XDG_CONFIG_HOME/wezterm/wezterm.lua`, `~/.wezterm.lua`, and `~/.config/wezterm/wezterm.lua`. Cell accepts static assignments in a conventional config builder or a simple returned table. For example:

```lua
local wezterm = require 'wezterm'
local config = wezterm.config_builder()
config.font = wezterm.font('JetBrains Mono')
config.font_size = 16
config.window_background_opacity = 0.95
config.scrollback_lines = 25000
config.default_cursor_style = 'SteadyBlock'
return config
```

**Cell does not execute Lua.** The importer recognises the conventional declaration syntax without invoking it. It does not load modules, evaluate computed values, run functions or callbacks, access environment variables, or copy command-based keybindings. Files with dynamic control flow or unsupported top-level declarations may produce no proposal. Literal fields within an otherwise supported static configuration can still be imported. Complex fonts, custom colour palettes, nonnumeric or asymmetric padding axes, and keybinding macros are skipped. Use the preview to confirm the values.

See [WezTerm's official configuration-file reference](https://wezterm.org/config/files.html), [font documentation](https://wezterm.org/config/fonts.html), and [window padding](https://wezterm.org/config/lua/config/window_padding.html).

## Safety and limitations

The importers read a bounded selected configuration file, not profiles, terminal history, environment values, SSH keys, agent state or arbitrary included files. Alacritty and WezTerm input is limited to 256 KiB and import diagnostics are bounded. Unsupported or adjusted fields are indicated in the preview. If there are no compatible changed settings, no file is written. Cell keeps its own security and approval settings. Unsupported options may be set manually in [Cell's native configuration](configuration.md) where a suitable equivalent exists.
