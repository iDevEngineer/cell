#!/usr/bin/env python3
"""Experimental fixed-advance derivative of bundled Synced Sans 1.2.0.
Requires FontTools. Original TTFs are never modified.
"""
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.misc.transform import Transform
from unicodedata import east_asian_width
import string

root = Path(__file__).resolve().parents[1] / "assets/fonts"
output = root / "mono"
output.mkdir(exist_ok=True)
for style in ("Regular", "Bold", "Italic"):
    source = root / f"SyncedSans-{style}.ttf"
    font = TTFont(source, recalcTimestamp=False)
    glyphset = font.getGlyphSet()
    glyf = font["glyf"]
    cmap = font.getBestCmap()
    cell = round(font["head"].unitsPerEm * .625)
    inset = round(font["head"].unitsPerEm * .045)
    double_names = {name for code, name in cmap.items() if east_asian_width(chr(code)) in ("W", "F")}
    # Draw original outlines first, before touching any components.
    changed = {}
    new_metrics = {}
    for name in font.getGlyphOrder():
        orig = glyf[name]
        orig.recalcBounds(glyf)
        old_advance, old_lsb = font["hmtx"][name]
        x0 = getattr(orig, "xMin", 0)
        x1 = getattr(orig, "xMax", 0)
        width = x1 - x0
        advance = 0 if old_advance == 0 else (2*cell if name in double_names else cell)
        if old_advance == 0 or width <= 0:
            # Keep zero-width combining marks and the empty space glyph.
            scale, shift = 1.0, 0.0
        else:
            scale = min(1.0, (advance - 2*inset) / width)
            shift = (advance - width * scale) / 2 - x0 * scale
        rec = DecomposingRecordingPen(glyphset)
        glyphset[name].draw(rec)
        pen = TTGlyphPen(None)
        rec.replay(TransformPen(pen, Transform(scale, 0, 0, 1, shift, 0)))
        new_glyph = pen.glyph()
        new_glyph.recalcBounds(glyf)
        changed[name] = new_glyph
        new_metrics[name] = (advance, getattr(new_glyph, "xMin", 0))
    for name, glyph in changed.items():
        glyf[name] = glyph
        font["hmtx"][name] = new_metrics[name]
    # A first terminal-specific prototype: disable proportional kerning and
    # substitutions/mark-anchor layout designed for the unmodified glyph outlines.
    # Precomposed glyphs remain; complex shaping/combining marks are not yet validated.
    for table in ("GPOS", "GSUB", "GDEF", "STAT"):
        if table in font: del font[table]
    font["post"].isFixedPitch = 1
    font["OS/2"].panose.bProportion = 9
    font["OS/2"].xAvgCharWidth = cell
    font["hhea"].advanceWidthMax = max(x[0] for x in new_metrics.values())
    font["head"].fontRevision = 0.100
    names = font["name"]
    values = {
        1: "Synced Sans Mono",
        2: style,
        3: f"0.100;SYNC;SyncedSansMono-{style}",
        4: f"Synced Sans Mono {style}",
        5: "Version 0.100",
        6: f"SyncedSansMono-{style}",
        16: "Synced Sans Mono",
        17: style,
        25: "SyncedSansMono",
    }
    for record in list(names.names):
        if record.nameID in values:
            names.setName(values[record.nameID], record.nameID, record.platformID, record.platEncID, record.langID)
    dest = output / f"SyncedSansMono-{style}.ttf"
    font.save(dest)
    # Re-read generated binary, require fixed printable ASCII width in all three faces.
    check = TTFont(dest)
    cm = check.getBestCmap()
    assert all(check["hmtx"][cm[ord(ch)]][0] == cell for ch in string.printable[:95])
    assert check["post"].isFixedPitch == 1
    print(dest.name, "fixed cell", cell, "units; ASCII advances verified")
