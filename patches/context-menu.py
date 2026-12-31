#!/usr/bin/env python3
"""Native AppKit terminal context menu for the pinned Blood host."""
from pathlib import Path
root = Path(".toolchain/blood-0.0.28/pkg/ui")
def insert(path, anchor, before):
    p = root / path
    s = p.read_text()
    assert s.count(anchor) == 1, (path, anchor)
    p.write_text(s.replace(anchor, before + anchor, 1))

insert("host/abi.blood", '    fn clipboard_read(host: u64, mut out: [u8])', '''    // Cell native, synchronous context menu; returns a selected semantic ID or zero.
    fn cell_terminal_menu(host: u64, x: f32, y: f32, flags: u64) -> u64 = "blood_mac_cell_terminal_menu"
''')
insert("ui_host_abi_gen.h", 'extern uint64_t blood_ui_clipboard_read(', '''extern uint64_t blood_mac_cell_terminal_menu(uint64_t host, float x, float y, uint64_t flags);
''')
insert("mac/shell_mac.m", "uint64_t blood_ui_clipboard_read(", r'''
// Native macOS menu, deliberately limited to terminal actions. No command text,
// clipboard contents, or credentials are read while constructing the menu.
@interface CellTerminalMenuTarget : NSObject
@property(nonatomic) NSInteger choice;
- (void)choose:(NSMenuItem *)sender;
@end
@implementation CellTerminalMenuTarget
- (void)choose:(NSMenuItem *)sender { self.choice = sender.tag; }
@end

static NSMenuItem *cell_menu_row(NSMenu *menu, CellTerminalMenuTarget *target,
                              NSString *title, NSString *symbol, NSInteger tag,
                              BOOL enabled, BOOL checked) {
    NSMenuItem *item = [[NSMenuItem alloc] initWithTitle:title action:@selector(choose:) keyEquivalent:@""];
    item.target = target;
    item.tag = tag;
    item.enabled = enabled;
    item.state = checked ? NSControlStateValueOn : NSControlStateValueOff;
    if (@available(macOS 11.0, *)) {
        item.image = [NSImage imageWithSystemSymbolName:symbol accessibilityDescription:nil];
    }
    [menu addItem:item];
    return item;
}

static NSMenu *cell_make_terminal_menu(CellTerminalMenuTarget *target, uint64_t flags, BOOL canPaste) {
    BOOL selected = (flags & 1) != 0;
    BOOL readOnly = (flags & 2) != 0;
    BOOL canSplit = (flags & 4) != 0;
    BOOL inspector = (flags & 8) != 0;
    BOOL running = (flags & 16) != 0;
    NSMenu *menu = [[NSMenu alloc] initWithTitle:@"Terminal"];
    menu.autoenablesItems = NO;
    if (selected) cell_menu_row(menu, target, @"Copy", @"doc.on.doc", 1, YES, NO);
    cell_menu_row(menu, target, @"Paste", @"doc.on.clipboard", 2, running && !readOnly && canPaste, NO);
    [menu addItem:NSMenuItem.separatorItem];
    cell_menu_row(menu, target, @"Split Right", @"rectangle.righthalf.inset.filled", 3, canSplit, NO);
    cell_menu_row(menu, target, @"Split Left", @"rectangle.lefthalf.inset.filled", 4, canSplit, NO);
    cell_menu_row(menu, target, @"Split Down", @"rectangle.bottomhalf.inset.filled", 5, canSplit, NO);
    cell_menu_row(menu, target, @"Split Up", @"rectangle.tophalf.inset.filled", 6, canSplit, NO);
    [menu addItem:NSMenuItem.separatorItem];
    cell_menu_row(menu, target, @"Close Split", @"xmark.rectangle", 7, YES, NO);
    [menu addItem:NSMenuItem.separatorItem];
    cell_menu_row(menu, target, @"Reset Terminal", @"arrow.clockwise", 8, YES, NO);
    cell_menu_row(menu, target, @"Toggle Terminal Inspector", @"scope", 9, YES, inspector);
    cell_menu_row(menu, target, @"Terminal Read-only", @"eye", 10, YES, readOnly);
    [menu addItem:NSMenuItem.separatorItem];
    cell_menu_row(menu, target, @"Change Tab Title…", @"pencil", 11, YES, NO);
    cell_menu_row(menu, target, @"Change Terminal Title…", @"pencil", 12, YES, NO);
    return menu;
}

uint64_t blood_mac_cell_terminal_menu(uint64_t host, float x, float y, uint64_t flags) {
    BORROW_SHELL(s, host);
    if (!s || s->headless || !s->window || !s->metal_view || !NSThread.isMainThread) return 0;
    @autoreleasepool {
        NSView *view = s->metal_view;
        CGFloat scale = s->ui_scale > 0 ? s->ui_scale : 1;
        NSPoint point = NSMakePoint(x * scale, y * scale);
        if (!isfinite(point.x) || !isfinite(point.y) || !NSPointInRect(point, view.bounds)) return 0;
        CellTerminalMenuTarget *target = [CellTerminalMenuTarget new];
        BOOL canPaste = [NSPasteboard.generalPasteboard availableTypeFromArray:@[NSPasteboardTypeString]] != nil;
        NSMenu *menu = cell_make_terminal_menu(target, flags, canPaste);
        // Native menu tracking may process AppKit events. Retain the view and menu
        // for its lifetime; never hold a shell table borrow across native tracking.
        end_shell_borrow(s);
        s = NULL;
        // Use the platform's contextual presentation rather than impersonating
        // system-owned extensions such as AutoFill. AppKit decides eligibility.
        NSEvent *event = [NSEvent mouseEventWithType:NSEventTypeRightMouseDown
            location:[view convertPoint:point toView:nil] modifierFlags:0
            timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:view.window.windowNumber
            context:nil eventNumber:0 clickCount:1 pressure:1.0];
        [NSMenu popUpContextMenu:menu withEvent:event forView:view];
        return (uint64_t)target.choice;
    }
}

''')
