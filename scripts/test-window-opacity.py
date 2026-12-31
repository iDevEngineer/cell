#!/usr/bin/env python3
"""Measure real rendered background alpha and opaque text in isolated Cell demos.

Uses optional Pillow, as in test-cursor-width.py. The standard native host
test separately verifies that macOS actually removes the opaque backing.
"""
import argparse
import collections
import json
import os
from pathlib import Path
import subprocess
import tempfile


def capture(app, output):
    from PIL import Image
    executable = Path(app).resolve() / "Contents/MacOS/Cell"
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory(prefix="cell-opacity-") as tmp:
        home = Path(tmp)
        env = {**os.environ, "HOME": tmp, "ZDOTDIR": tmp, "XDG_CONFIG_HOME": tmp,
               "CELL_NO_RESTORE": "1"}
        for opacity in (0.1, 0.5, 1.0):
            config = home / "opacity.toml"
            config.write_text(f'theme = "Cell Dark"\nbackground_opacity = {opacity}\nglass = false\n')
            target = output / f"opacity-{round(opacity * 100)}.png"
            subprocess.run([str(executable), "--demo", "--config", str(config),
                            "--cols", "112", "--rows", "42", "--screenshot", str(target)],
                           env=env, check=True, timeout=15)
            with Image.open(target) as image:
                alpha = image.convert("RGBA").getchannel("A")
                counts = collections.Counter(alpha.getdata())
                blank = alpha.getpixel((image.width - 20, image.height - 20))
            assert abs(blank - round(opacity * 255)) <= 2, (opacity, blank)
            assert counts[255] > 1000, "Text must remain opaque"
            results.append({"opacity": opacity, "background_alpha_255": blank,
                            "fully_opaque_pixels": counts[255]})
    (output / "window-opacity.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results))
    print("PASS native rendered background alpha at all tested settings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    capture(args.app, args.output)
