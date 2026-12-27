#!/usr/bin/env python3
"""Color pictures of a board as it would look made.   view.py probe|box  ->  out/board_<name>.png (front | back)"""
import io
import os
import subprocess
import sys
import tempfile

import cairosvg
import numpy as np
from PIL import Image

import sch

PX = 30                                                   # pixels per mm
CASES = {"probe": (38.0, 75.8), "box": (34.0, 62.0)}


def plot(src, layer, d, w, h):
    f = os.path.join(d, layer + ".svg")
    subprocess.run(["kicad-cli", "pcb", "export", "svg", "-l", layer, "--black-and-white", "--page-size-mode", "0", "--exclude-drawing-sheet", "-o", f, src], check=True, capture_output=True)
    import re
    s = open(f).read(); s = re.sub(r'width="[\d.]+mm" height="[\d.]+mm" viewBox="[^"]+"', f'width="{w}mm" height="{h}mm" viewBox="100 50 {w} {h}"', s, count=1)
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=s.encode(), output_width=int(w * PX), output_height=int(h * PX), background_color="white"))).convert("L")) / 255.0


def picture(name, side):
    w, h = CASES[name]; src = os.path.join(sch.V3, "kicad", f"brim_{name}.kicad_pcb"); d = tempfile.mkdtemp()
    cu, mask, silk = (1 - plot(src, f"{side}.{x}", d, w, h) for x in ("Cu", "Mask", "SilkS"))
    im = np.zeros(cu.shape + (3,)); im[:] = (20, 78, 46)
    mix = lambda im, a, c: im * (1 - a[..., None]) + np.array(c) * a[..., None]
    im = mix(im, cu, (32, 112, 66)); im = mix(im, mask, (196, 178, 120)); im = mix(im, mask * cu, (222, 186, 84)); im = mix(im, silk * (1 - mask), (240, 242, 238))
    r = 5.5 if name == "probe" else 2.0; y, x = np.mgrid[0:cu.shape[0], 0:cu.shape[1]] / PX
    dx = np.maximum(np.maximum(r - x, x - (w - r)), 0); dy = np.maximum(np.maximum(r - y, y - (h - r)), 0); im[np.hypot(dx, dy) > r] = 255
    import pcbnew
    for f in pcbnew.LoadBoard(src).GetFootprints():
        for p in f.Pads():
            if p.GetDrillSize().x:
                c = p.GetPosition(); im[np.hypot(x - c.x / 1e6 + 100, y - c.y / 1e6 + 50) < p.GetDrillSize().x / 2e6] = 255
    out = Image.fromarray(im.clip(0, 255).astype(np.uint8))
    return out.transpose(Image.FLIP_LEFT_RIGHT) if side == "B" else out


if __name__ == "__main__":
    n = sys.argv[1]; a = picture(n, "F"); b = picture(n, "B"); g = 60
    o = Image.new("RGB", (2 * a.width + 3 * g, a.height + 2 * g), "white"); o.paste(a, (g, g)); o.paste(b, (a.width + 2 * g, g))
    o.save(os.path.join(sch.V3, "out", f"board_{n}.png"))
