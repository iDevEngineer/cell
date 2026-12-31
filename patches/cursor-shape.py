"""Default cursor shape for pinned Blood VT and pane snapshots.

A user preference sets the VT's default; explicit DECSCUSR 1–6 takes
precedence until a reset. Preserve application state across config reloads,
alternate screen transitions and live rendering.
"""
from pathlib import Path

root = Path(__file__).resolve().parents[1] / '.toolchain/blood-0.0.28/pkg'


def modify(name, replacements):
    path = root / name
    text = path.read_text()
    for old, new in replacements:
        if text.count(old) != 1:
            raise SystemExit(f'{name}: expected exactly one pinned pattern {old!r}')
        text = text.replace(old, new)
    path.write_text(text)


modify('vt/screen.blood', [
    ('    pub shape: CursorShape,', '    pub shape: CursorShape,\n    pub shape_explicit: bool = false,'),
    ('    pub cursor: Cursor,', '    pub cursor: Cursor,\n    pub default_cursor_shape: CursorShape = .Block,'),
])
modify('vt/terminal.blood', [
    ('/// Replace the terminal\'s active palette (both base theme and any dynamic overrides).',
     '''/// Change the default only; never erase an application's DECSCUSR override.
pub fn Terminal.set_default_cursor_shape(mut t: Terminal, shape: CursorShape) {
    t.primary.default_cursor_shape = shape
    t.alt.default_cursor_shape = shape
    if !t.primary.cursor.shape_explicit { t.primary.cursor.shape = shape }
    if !t.alt.cursor.shape_explicit { t.alt.cursor.shape = shape }
}

/// Replace the terminal's active palette (both base theme and any dynamic overrides).'''),
])
modify('vt/ops.blood', [
    ('    s.cursor.shape = .Block\n    modes.insert_mode = false',
     '    s.cursor.shape = s.default_cursor_shape\n    s.cursor.shape_explicit = false\n    modes.insert_mode = false'),
    ('                0u64 | 1u64 => { s.cursor.shape = .Block; s.cursor.blink = ps == 1u64 },',
     '''                0u64 => { s.cursor.shape = s.default_cursor_shape; s.cursor.shape_explicit = false; s.cursor.blink = false },
                1u64 => { s.cursor.shape = .Block; s.cursor.blink = true },'''),
    ('            modes.cursor_blink = s.cursor.blink\n        } else if inter ==',
     '''            if ps >= 1u64 && ps <= 6u64 { s.cursor.shape_explicit = true }
            modes.cursor_blink = s.cursor.blink
        } else if inter =='''),
    ('            let alt_shape: CursorShape = t.alt.cursor.shape',
     '            let alt_shape: CursorShape = t.alt.cursor.shape\n            let alt_shape_explicit: bool = t.alt.cursor.shape_explicit'),
    ('            t.primary.cursor.shape = alt_shape',
     '            t.primary.cursor.shape = alt_shape\n            t.primary.cursor.shape_explicit = alt_shape_explicit'),
    ('    t.primary = Screen.new(r, c, mb, mb > 0u64, next_pri_id)',
     '    let default_shape: CursorShape = t.primary.default_cursor_shape\n    t.primary = Screen.new(r, c, mb, mb > 0u64, next_pri_id)'),
    ('    t.alt = Screen.new(r, c, 0u64, false, next_alt_id)',
     '    t.alt = Screen.new(r, c, 0u64, false, next_alt_id)\n    t.set_default_cursor_shape(default_shape)'),
])
modify('ui/terminal/session.blood', [
    ('pub fn PaneState.set_option_as_alt(mut state: PaneState, mode: vt.OptionAsAlt) {',
     '''/// Update the fallback in the emulator and publish its effective cursor.
pub fn PaneState.set_default_cursor_shape(mut state: PaneState, shape: vt.CursorShape) {
    let before: vt.CursorShape = state.term.cursor().shape
    state.term.set_default_cursor_shape(shape)
    if state.term.cursor().shape != before {
        se_request_snapshot(mut state)
    }
}

pub fn PaneState.set_option_as_alt(mut state: PaneState, mode: vt.OptionAsAlt) {'''),
])
modify('ui/terminal/workspaces.blood', [
    ('    pub cursor_width_pt: f32 = 2.0,', '    pub cursor_width_pt: f32 = 2.0,\n    pub default_cursor_shape: vt.CursorShape = .Block,'),
    ('        cursor_width_pt: pane.cursor_width_pt,', '        cursor_width_pt: pane.cursor_width_pt,\n        default_cursor_shape: pane.term.primary.default_cursor_shape,'),
    ('    pane.cursor_width_pt = tab.profile.cursor_width_pt', '    pane.cursor_width_pt = tab.profile.cursor_width_pt\n    pane.set_default_cursor_shape(tab.profile.default_cursor_shape)'),
])
