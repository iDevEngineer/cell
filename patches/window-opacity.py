"""Explicit native transparent-backdrop mode for Cell's pinned macOS host.

An alpha-blended Metal render cannot reveal the desktop through an opaque
NSWindow and opaque content backing. Make the backdrop independent of blur,
and restore the native opaque window when the opacity returns to 100%.
"""
from pathlib import Path

root = Path(__file__).resolve().parents[1] / ".toolchain/blood-0.0.28/pkg/ui"

def patch(name, replacements):
    p = root / name
    text = p.read_text()
    for old, new in replacements:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one pinned pattern {old!r}")
        text = text.replace(old, new)
    p.write_text(text)

patch("abi.blood", [
    ("/// The two looks of the native glass behind a window (`NSGlassEffectView.style`).",
     "/// Native glass styles, plus a clear macOS window backing with optional regular glass."),
    ("pub enum GlassStyle { Regular, Clear }", "pub enum GlassStyle { Regular, Clear, Transparent }"),
    ("/// and the window's own theme; on macOS, a positive finite `corner_radius` still clips the",
     "/// and the window's own theme unless style is Transparent. On macOS, a positive finite `corner_radius` still clips the"),
])
patch("mac/ui_types.h", [
    ("enum { GlassStyle_Regular = 0, GlassStyle_Clear = 1 };",
     "enum { GlassStyle_Regular = 0, GlassStyle_Clear = 1, GlassStyle_Transparent = 2 };"),
])
patch("gpu_abi_tests.blood", [
    ("enum { GlassStyle_Regular = 0, GlassStyle_Clear = 1 };",
     "enum { GlassStyle_Regular = 0, GlassStyle_Clear = 1, GlassStyle_Transparent = 2 };"),
])
patch("mac/shell_mac.m", [
    ("    bool               glass_was_active;","    bool               glass_was_active;\n    bool               transparent_backing;"),
    ("s->vibrancy.hidden = side <= 0.0;","s->vibrancy.hidden = s->transparent_backing || s->glass_was_active || side <= 0.0;"),
    ("    if (!want && !s->glass_view && !s->frost_view && radius <= 0.0 && !had_radius) return;", """    bool transparent = k->style == GlassStyle_Transparent;
    bool backing_changed = transparent != s->transparent_backing;
    if (backing_changed) {
        s->transparent_backing = transparent;
        // Keep the NSWindow itself at full alpha so glyphs and controls stay sharp.
        // Only remove the backing beneath Metal's per-pixel alpha.
        if (!s->is_panel) {
            s->window.opaque = !transparent;
            s->window.backgroundColor = transparent ? [NSColor clearColor] : [NSColor windowBackgroundColor];
        }
    }
    if (!want && !transparent && !backing_changed && !s->glass_view && !s->frost_view && radius <= 0.0 && !had_radius) return;"""),
    ("    if (s->vibrancy) s->vibrancy.hidden = want || s->side_w <= 0.0f;\n    if (s->content_bg) s->content_bg.hidden = want;\n    if (s->is_panel || ap_changed) [s->window invalidateShadow];",
     """    if (s->vibrancy) s->vibrancy.hidden = want || transparent || s->side_w <= 0.0f;
    if (s->content_bg) s->content_bg.hidden = want || transparent;
    if (s->is_panel || ap_changed || backing_changed) [s->window invalidateShadow];"""),
])
patch("mac_shell_tests.blood", [
    ("if (!want && !s->glass_view && !s->frost_view && radius <= 0.0 && !had_radius) return;",
     "if (!want && !transparent && !backing_changed && !s->glass_view && !s->frost_view && radius <= 0.0 && !had_radius) return;"),
    ("if (s->is_panel || ap_changed) [s->window invalidateShadow];",
     "if (s->is_panel || ap_changed || backing_changed) [s->window invalidateShadow];"),
    ("        // Live hidden activating FloatingPanel created by blood_ui_open (no test view injection).", """        // Real standard NSWindow: no opaque AppKit backing or glass material is
        // left underneath a plain transparent Metal surface. Theme and resize
        // must not reintroduce the backing, and restoring opacity must be reversible.
        if ([NSScreen screens].count > 0u) {
            uint64_t ls = blood_ui_open(240u, 160u, (const uint8_t *)"opacity-probe", 13u, UI_WINDOW_START_HIDDEN);
            if (!ls) return 110;
            NSWindow *swin = (__bridge NSWindow *)blood_mac_nswindow(ls);
            NSView *sroot = swin.contentView;
            if (!swin || !sroot || !swin.opaque || sroot.subviews.count != 3u) return 111;
            NSView *backing = sroot.subviews[1];
            if (backing.hidden) return 112;
            GlassKnobs plain = off;
            plain.style = GlassStyle_Transparent;
            if (blood_ui_set_glass(ls, &plain, 1uLL) != 1uLL) return 113;
            if (swin.opaque || CGColorGetAlpha(swin.backgroundColor.CGColor) != 0.0 || !backing.hidden || swin.alphaValue != 1.0 || sroot.subviews.count != 3u) return 114;
            blood_ui_set_logical_size(ls, 260u, 180u);
            if (blood_ui_set_theme(ls, 1uLL) != 1uLL || !backing.hidden || swin.opaque) return 115;
            GlassKnobs blurred = plain;
            blurred.glass_opacity = 1.0f;
            if (blood_ui_set_glass(ls, &blurred, 1uLL) != 1uLL || !backing.hidden || swin.opaque || sroot.subviews.count != 4u) return 116;
            if (blood_ui_set_glass(ls, &plain, 1uLL) != 1uLL || !backing.hidden || swin.opaque) return 117;
            if (blood_ui_set_glass(ls, &off, 1uLL) != 1uLL || backing.hidden || !swin.opaque) return 118;
            if (blood_ui_set_glass(ls, &plain, 1uLL) != 1uLL || !backing.hidden || swin.opaque) return 119;
            if (blood_ui_set_glass(ls, &off, 1uLL) != 1uLL || backing.hidden || !swin.opaque) return 120;
            blood_ui_close(ls);
        }

        // Live hidden activating FloatingPanel created by blood_ui_open (no test view injection)."""),
])
