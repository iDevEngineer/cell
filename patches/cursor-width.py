"""Apply the local cursor-thickness addition to the pristine pinned Blood source.

The style is still owned by the terminal program; this adjusts paint thickness,
never character advance, cursor position, selection or width calculations.
"""
from pathlib import Path

root = Path(__file__).resolve().parents[1] / '.toolchain/blood-0.0.28/pkg/ui/terminal'


def modify(name, replacements):
    path = root / name
    text = path.read_text()
    for old, new in replacements:
        if text.count(old) != 1:
            raise SystemExit(f'{name}: expected exactly one pinned pattern {old!r}')
        text = text.replace(old, new)
    path.write_text(text)


modify('session.blood', [
    ('    pub cursor_blink_enabled: bool = true,', '    pub cursor_blink_enabled: bool = true,\n    pub cursor_width_pt: f32 = 2.0,'),
])
modify('workspaces.blood', [
    ('    pub cursor_blink_enabled: bool = true,', '    pub cursor_blink_enabled: bool = true,\n    pub cursor_width_pt: f32 = 2.0,'),
    ('        cursor_blink_enabled: pane.cursor_blink_enabled,', '        cursor_blink_enabled: pane.cursor_blink_enabled,\n        cursor_width_pt: pane.cursor_width_pt,'),
    ('    pane.cursor_blink_enabled = tab.profile.cursor_blink_enabled', '    pane.cursor_blink_enabled = tab.profile.cursor_blink_enabled\n    pane.cursor_width_pt = tab.profile.cursor_width_pt'),
])
modify('render.blood', [
    ('priv const rn_UNDERLINE_THICKNESS: f32 = 2.0\npriv const rn_HOLLOW_BORDER_W: f32 = 1.5\n', ''),
    ('priv fn rn_safe_pos(v: f32, fallback: f32) -> f32 {', '''// Preserve the 2pt default and cap thickness within the actual cell.  The hollow
// block is 0.75x so default 1.5pt matches upstream and stays visibly hollow.
priv fn rn_cursor_thickness(state: PaneState, limit: f32) -> f32 {
    let requested = if std.f32.is_finite(state.cursor_width_pt) { state.cursor_width_pt } else { rn_BAR_WIDTH }
    std.f32.min(limit, std.f32.max(1.0, std.f32.min(8.0, requested)))
}

priv fn rn_safe_pos(v: f32, fallback: f32) -> f32 {'''),
    ('border_w: rn_HOLLOW_BORDER_W,', 'border_w: std.f32.min(std.f32.min(step_cw, ch) * 0.45, rn_cursor_thickness(state, 8.0) * 0.75),'),
    ('at: ui.Rect.new(cx, if ch > rn_UNDERLINE_THICKNESS { ch - rn_UNDERLINE_THICKNESS } else { 0.0 }, step_cw, rn_UNDERLINE_THICKNESS),', 'at: ui.Rect.new(cx, ch - rn_cursor_thickness(state, ch), step_cw, rn_cursor_thickness(state, ch)),'),
    ('at: ui.Rect.new(cx, 0.0, rn_BAR_WIDTH, ch),', 'at: ui.Rect.new(cx, 0.0, rn_cursor_thickness(state, step_cw), ch),'),
    ('at: ui.Rect.new(caret_x, 0.0, rn_BAR_WIDTH, ch),', 'at: ui.Rect.new(caret_x, 0.0, rn_cursor_thickness(state, step_cw), ch),'),
])
