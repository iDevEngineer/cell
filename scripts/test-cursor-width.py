#!/usr/bin/env python3
"""Capture the candidate's actual visible beam at two configured widths.

This native headless specimen sets a distinct cursor colour, a steady bar shape,
and a fixed cursor position. Snapshots preserve the user's real configuration.
Optional Pillow (already used for Cell font tooling) measures pixel coverage;
the native settings/config regression tests do not require Pillow.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve()


def capture(app, output):
    from PIL import Image
    exe = Path(app).resolve() / 'Contents/MacOS/Cell'
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory(prefix='cell-cursor-',dir='/tmp') as tmp:
        home = Path(tmp)
        for width in (2, 6):
            config = home / f'cursor-{width}.toml'
            config.write_text(f'font_family = "Menlo"\nfont_size = 16.0\ncursor_blink = false\ncursor_width = {width}.0\npadding_x = 8.0\npadding_y = 6.0\nglass = false\nshell_integration = false\n')
            target = output / f'cursor-{width}pt.png'
            env = {**os.environ, 'HOME':tmp, 'ZDOTDIR':tmp, 'XDG_CONFIG_HOME':tmp, 'CELL_NO_RESTORE':'1', 'SHELL':'/bin/zsh'}
            subprocess.run([str(exe),'--demo','--headless-mode','cursor','--config',str(config),'--cols','50','--rows','12','--screenshot',str(target)],env=env,check=True,timeout=10)
            im=Image.open(target).convert('RGB')
            pts=[(x,y) for y in range(im.height) for x in range(im.width)
                 if (lambda c:c[0]>195 and c[1]<60 and c[2]>195)(im.getpixel((x,y)))]
            assert pts, f'No visible magenta cursor in {target.name}'
            x0,y0=min(x for x,y in pts),min(y for x,y in pts)
            x1,y1=max(x for x,y in pts),max(y for x,y in pts)
            results.append({'setting_pt':width,'pixels':[x1-x0+1,y1-y0+1],'corner':[x0,y0]})
        a,b=results
        assert a['corner']==b['corner'], results
        assert a['pixels'][1]==b['pixels'][1], results
        assert b['pixels'][0]>=a['pixels'][0]*2.5, results
        (output/'cursor-width.json').write_text(json.dumps(results,indent=2)+'\n')
        print(json.dumps(results)); print('PASS visible beam grows without moving or changing height')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--app',required=True);p.add_argument('--output',required=True)
    a=p.parse_args()
    capture(a.app,a.output)
