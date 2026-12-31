# Cursor width

Settings → Terminal → Cursor → Cursor width: 1–8 logical points, default 2. Changes are immediately applied to existing and new panes and persisted in the same TOML file as other preferences (`cursor_width = 2.0`). The vertical bar and IME caret use the chosen width bounded by the cell; underline and hollow unfocused block thickness also scale safely. A solid block remains one terminal cell, and the actual VT cursor position, text layout and shape requested by an application do not change. Old configurations retain the original 2pt bar, 2pt underline, 1.5pt hollow block.

The local renderer patch is reapplied from the pristine pinned Blood archive for both builds and tests. `scripts/test-cursor-width.py` uses an isolated native demo specimen and verifies the rendered beam's pixel dimensions and origin with Pillow. On Retina 2×, 2pt rendered as 4 pixels wide and 6pt as 12 pixels wide; both 42 pixels high at the same origin. No user settings changed by the test.
