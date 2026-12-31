"""Forward OSC 133 semantic marks directly from the pinned parser.

A typed live event avoids scanning scrollback, replaying restored text, or
inferring command completion from a title/output string.
"""
from pathlib import Path

path = Path(__file__).resolve().parents[1] / ".toolchain/blood-0.0.28/pkg/ui/terminal/session.blood"
text = path.read_text()
for old, new in [
    ("    TmuxControl(vt.TmuxCcEvent),", "    TmuxControl(vt.TmuxCcEvent),\n    PromptMark(vt.PromptEvent),"),
    ("            .PromptMark(_) => {\n                state.snap_dirty = true\n            }",
     "            .PromptMark(mark) => {\n                state.snap_dirty = true\n                actions.push(PaneAction.PromptMark(mark))\n            }"),
]:
    if text.count(old) != 1:
        raise SystemExit(f"{path.name}: expected exactly one pinned pattern {old!r}")
    text = text.replace(old, new)
path.write_text(text)
