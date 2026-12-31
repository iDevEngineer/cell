# Synced Sans Mono — local Cell prototype

This is an experimental fixed-advance derivative of Synced Sans 1.2.0, based on the bundled Regular, Bold and Italic static fonts. Each printable ASCII glyph has exactly 1280 units (0.625 em) advance; wider outlines are horizontally compressed to fit and narrower outlines centred. Zero-advance marks are kept zero-advance. The original Synced Sans UI and proportional terminal option are unchanged.

The original font's variable-width positioning and substitutions were removed for this prototype; complex-script shaping and combining-mark placement have not been validated. Bold italic currently uses the Bold face in Cell. This is a locally generated prototype, not a published Synced Sans family release or a professionally redrawn font.

Reproduce from this repository with `python3 scripts/generate-synced-mono.py` in an environment with FontTools installed. The script validates fixed ASCII advances after saving each generated face. The SIL OFL 1.1 licence and original copyright notices are in `../OFL.txt`.
