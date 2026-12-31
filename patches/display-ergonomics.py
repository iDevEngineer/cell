"""Patch the pinned Blood UI for balanced cell padding and a window-local transparent pointer."""
from pathlib import Path

root = Path(__file__).resolve().parents[1] / '.toolchain/blood-0.0.28/pkg/ui'


def modify(name, replacements):
    path = root / name
    text = path.read_text()
    for old, new in replacements:
        if text.count(old) != 1:
            raise SystemExit(f'{name}: expected one pinned source pattern {old!r}')
        text = text.replace(old, new)
    path.write_text(text)


modify('terminal/session.blood', [
    ('    pub bg_alpha: f32 = 1.0,', '    pub bg_alpha: f32 = 1.0,\n    pub padding_balance: bool = false,'),
    ('priv fn scrollbar_geometry_for_pane(state: PaneState)', '''// The base metrics remain authoritative for grid counts and PTY pixel size.
priv fn balance_padding(view_pt: f32, cells: u64, cell_pt: f32, padding: f32) -> f32 {
    let extra = view_pt - cells.to_f32() * cell_pt - 2.0 * padding
    // Do not center a temporarily stale grid during a pending multi-cell resize.
    if std.f32.is_finite(extra) && extra > 0.0 && extra < cell_pt {
        padding + extra * 0.5
    } else {
        padding
    }
}

pub fn PaneState.display_metrics(state: PaneState) -> CellMetrics {
    if !state.padding_balance { return state.metrics }
    let pad_x = balance_padding(state.view_width_pt, state.snap.size.cols, state.metrics.cell_w, state.metrics.pad_x)
    let pad_y = balance_padding(state.view_h_pt, state.snap.size.rows, state.metrics.cell_h, state.metrics.pad_y)
    CellMetrics { pad_x, pad_y, ..state.metrics }
}

priv fn scrollbar_geometry_for_pane(state: PaneState)'''),
    ('    let padding_y = rn_safe_nonneg(state.metrics.pad_y)', '    let padding_y = rn_safe_nonneg(state.display_metrics().pad_y)'),
    ('    let pad_x: f32 = if std.f32.is_finite(state.metrics.pad_x) && state.metrics.pad_x > 0.0 { state.metrics.pad_x } else { 0.0 }\n    let pad_y: f32 = if std.f32.is_finite(state.metrics.pad_y) && state.metrics.pad_y > 0.0 { state.metrics.pad_y } else { 0.0 }',
     '    let display = state.display_metrics()\n    let pad_x: f32 = if std.f32.is_finite(display.pad_x) && display.pad_x > 0.0 { display.pad_x } else { 0.0 }\n    let pad_y: f32 = if std.f32.is_finite(display.pad_y) && display.pad_y > 0.0 { display.pad_y } else { 0.0 }'),
    ('    let (raw_col, _) = state.metrics.hit_cell(state.drag_last_x_pt, edge_y, state.term.size())', '    let (raw_col, _) = state.display_metrics().hit_cell(state.drag_last_x_pt, edge_y, state.term.size())'),
    ('    se_clear_overlay_pointer(mut state)\n    state.view_width_pt = ', '    se_clear_overlay_pointer(mut state)\n    if state.padding_balance && (width_pt != state.view_width_pt || height_pt != state.view_h_pt) { state.dirty = true }\n    state.view_width_pt = '),
])
modify('terminal/render.blood', [
    ('    let pad_x: f32 = rn_safe_nonneg(state.metrics.pad_x)\n    let pad_y: f32 = rn_safe_nonneg(state.metrics.pad_y)',
     '    let display = state.display_metrics()\n    let pad_x: f32 = rn_safe_nonneg(display.pad_x)\n    let pad_y: f32 = rn_safe_nonneg(display.pad_y)'),
])
modify('host/abi.blood', [
    ('    ResizeNS\n}', '    ResizeNS\n    /// Transparent cursor, scoped to the window cursor rect.\n    Hidden\n}'),
    ('        ui.PointerCursor.ResizeNS => 4u32', '        ui.PointerCursor.ResizeNS => 4u32\n        ui.PointerCursor.Hidden => 5u32'),
    ('        4u32 => Option.Some(ui.PointerCursor.ResizeNS)', '        4u32 => Option.Some(ui.PointerCursor.ResizeNS)\n        5u32 => Option.Some(ui.PointerCursor.Hidden)'),
])
modify('host/pointer_cursor_tests.blood', [
    ('    assert ui.PointerCursor.from_raw(5u32) is Option.None', '    assert ui.PointerCursor.from_raw(5u32) == Option.Some(ui.PointerCursor.Hidden)\n    assert ui.PointerCursor.Hidden.raw() == 5u32\n    assert ui.PointerCursor.from_raw(6u32) is Option.None'),
    ('assert ui.WindowHost.set_cursor(h, 5u32) == 0u64', 'assert ui.WindowHost.set_cursor(h, 6u32) == 0u64'),
    ('            assert sh.cursor == ui.PointerCursor.ResizeNS\n            assert std.perf.heap_allocs() == a0', '            assert sh.cursor == ui.PointerCursor.ResizeNS\n            if std.os.target_os() == 1u8 {\n                assert sh.set_cursor(ui.PointerCursor.Hidden)\n                assert sh.cursor == ui.PointerCursor.Hidden\n                assert sh.set_cursor(ui.PointerCursor.Text)\n                assert sh.cursor == ui.PointerCursor.Text\n            }\n            assert std.perf.heap_allocs() == a0'),
])
modify('ui_host_abi.h', [
    ('#define UI_CURSOR_RESIZE_NS 4u', '#define UI_CURSOR_RESIZE_NS 4u\n#define UI_CURSOR_HIDDEN 5u'),
])
modify('mac/shell_mac.m', [
    ('        case UI_CURSOR_RESIZE_NS: return [NSCursor resizeUpDownCursor];', '''        case UI_CURSOR_RESIZE_NS: return [NSCursor resizeUpDownCursor];
        case UI_CURSOR_HIDDEN: {
            // No process-global NSCursor.hide/unhide counter. AppKit restores the
            // appropriate cursor when the pointer leaves this view/window.
            static NSCursor *blankCursor = nil;
            if (!blankCursor) {
                NSImage *image = [NSImage imageWithSize:NSMakeSize(1, 1) flipped:NO drawingHandler:^BOOL(NSRect rect) {
                    [[NSColor clearColor] setFill];
                    NSRectFillUsingOperation(rect, NSCompositingOperationCopy);
                    return YES;
                }];
                blankCursor = [[NSCursor alloc] initWithImage:image hotSpot:NSZeroPoint];
            }
            return blankCursor;
        }'''),
    ('    if (kind > UI_CURSOR_RESIZE_NS) return 0u;', '    if (kind > UI_CURSOR_HIDDEN) return 0u;'),
    ('    NSView *ov = nil;\n    bool wake = false;\n    {\n        BORROW_SHELL(s, host);\n        if (!s) return;\n        uint32_t kind = atomic_load_explicit(&s->cursor_kind, memory_order_acquire);',
     '    NSView *ov = nil;\n    bool wake = false;\n    uint32_t kind = UI_CURSOR_DEFAULT;\n    {\n        BORROW_SHELL(s, host);\n        if (!s) return;\n        kind = atomic_load_explicit(&s->cursor_kind, memory_order_acquire);'),
    ('        if (mv) [win invalidateCursorRectsForView:mv];\n        if (ov) [win invalidateCursorRectsForView:ov];',
     '        if (mv) [win invalidateCursorRectsForView:mv];\n        if (ov) [win invalidateCursorRectsForView:ov];\n        // Hide immediately when typing without moving the mouse, only in this key window.\n        if ([win respondsToSelector:@selector(isKeyWindow)] && win.isKeyWindow && mv && (kind == UI_CURSOR_HIDDEN || [NSCursor currentCursor] == ns_cursor_for(UI_CURSOR_HIDDEN))) {\n            NSPoint point = [mv convertPoint:win.mouseLocationOutsideOfEventStream fromView:nil];\n            if (NSPointInRect(point, mv.bounds)) [ns_cursor_for(kind) set];\n        }'),
])

modify('mac/smoke_mac.m', [
    ('blood_ui_set_cursor(h, 5u) == 0uLL', 'blood_ui_set_cursor(h, 6u) == 0uLL'),
])
