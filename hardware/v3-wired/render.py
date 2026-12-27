#!/usr/bin/env python3
"""Pictures of v3: out/view_set.png, out/view_open.png, out/in_use.png.   render.py [scratch folder]   (needs libosmesa6)"""
import os
import sys

import numpy as np
import vtk
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
import build as B  # noqa: E402
sys.modules["v3build"] = sys.modules.pop("build")          # render3d.py imports v2's build under the same name
sys.path.insert(0, os.path.join(HERE, "..", "v2-aaa", "tools"))
import render3d as R  # noqa: E402

C = {"probe_tray": "#dfe9ee", "probe_back": "#8fa5b3", "probe_board": "#1d6b3f", "probe_chips": "#26292d", "cable_in_probe": "#33393f", "potting": "#e8d9a8",
     "box_base": "#c3cdd2", "box_lid": "#dfe9ee", "holder": "#33393f", "aa": "#c9a24a", "main_board": "#1d6b3f", "module": "#b9bec3", "main_chips": "#26292d",
     "buzzer": "#d8b24a", "button": "#e6e8ea", "probe_plug": "#f2efe4", "cable_in_box": "#33393f", "grommet": "#111416", "lid_screws": "#5b6670", "gasket": "#4a4f55"}


def board_face(name, side, x, y, z):
    """the board's real copper and lettering as a picture just above its face"""
    sys.path.insert(0, os.path.join(HERE, "tools"))
    import view as V
    im = np.asarray(V.picture(name, side).convert("RGB")); al = np.where((im > 250).all(axis=2), 0, 255).astype(np.uint8)
    px = np.dstack([im, al])[::-1].copy(); w, h = V.CASES[name]
    vi = vtk.vtkImageData(); vi.SetDimensions(px.shape[1], px.shape[0], 1)
    vi.GetPointData().SetScalars(R.numpy_to_vtk(px.reshape(-1, 4), deep=1, array_type=vtk.VTK_UNSIGNED_CHAR))
    t = vtk.vtkTexture(); t.SetInputData(vi); t.InterpolateOn(); t.MipmapOn()
    s = vtk.vtkPlaneSource(); s.SetOrigin(x - w / 2, y - h / 2, z + 0.03); s.SetPoint1(x + w / 2, y - h / 2, z + 0.03); s.SetPoint2(x - w / 2, y + h / 2, z + 0.03)
    m = vtk.vtkPolyDataMapper(); m.SetInputConnection(s.GetOutputPort()); a = vtk.vtkActor(); a.SetMapper(m); a.SetTexture(t); a.GetProperty().LightingOff()
    return [a]


def tube(pts, r, color="#33393f"):
    p = vtk.vtkPoints(); [p.InsertNextPoint(*q) for q in pts]
    s = vtk.vtkParametricSpline(); s.SetPoints(p); f = vtk.vtkParametricFunctionSource(); f.SetParametricFunction(s); f.SetUResolution(400)
    t = vtk.vtkTubeFilter(); t.SetInputConnection(f.GetOutputPort()); t.SetRadius(r); t.SetNumberOfSides(24); t.CappingOn(); t.Update()
    return R.actor(t.GetOutput(), color)[:1]


def place(acts, x=0, y=0, z=0):
    for a in acts:
        p = a.GetPosition(); a.SetPosition(p[0] + x, p[1] + y, p[2] + z)
    return acts


def label(path, crop, items, size=30):
    im = Image.open(path).convert("RGB").crop(crop); d = ImageDraw.Draw(im); f = ImageFont.truetype(R.FONT, size)
    for t, x, y in items:
        d.text((x, y), t, font=f, fill="#24343d", anchor="mm")
    im.save(path)


def view_set():
    probe = {"probe_tray": B.make_tray(), "probe_back": B.make_back()}; bx = {"box_base": B.make_base(), "box_lid": B.make_lid()}
    a = []
    for n, w in probe.items():                                       # turned so its water side faces the viewer
        for x in R.actor(R.poly_of(w, n), C[n]):
            x.RotateY(180); a.append(x)
    place(a, -75, -10, 12)
    for n, w in bx.items():
        a += place(R.actor(R.poly_of(w, n), C[n]), 45, 0, 0)
    top = -10 + B.P_OL / 2
    a += tube([(-75, top + 2, 12 - B.CABLE_Z), (-75, top + 20, 7), (-62, top + 38, 7), (-40, top + 34, 7), (-26, top, 7), (-22, -45, 7), (-5, -72, 7),
               (30, -78, 9), (45 + B.MX, -62, B.GROM_Z), (45 + B.MX, -B.B_OL / 2 + 1, B.GROM_Z)], B.CABLE_D / 2)
    R.shoot(a, os.path.join(OUT, "view_set.png"), (2200, 1500), -16, 20, 1.35)


def view_open():
    a = []
    dz = {"probe_tray": 0, "probe_board": 24, "probe_chips": 24, "cable_in_probe": 24, "potting": 46, "probe_back": 74}
    for n, w in {"probe_tray": B.make_tray(), "probe_back": B.make_back(), **B.probe_inner()}.items():
        a += R.actor(R.poly_of(w, n), C[n], .55 if n == "potting" else 1, dz[n])
    a += board_face("probe", "B", 0, 0, B.P_FRONT + B.P_RIB + B.P_T + dz["probe_board"])
    b = board_face("box", "F", B.MX, 0, B.B_BACK + B.MB_UP + B.MB_T + 26)
    dz = {"box_base": 0, "holder": 26, "aa": 52, "gasket": 86, "box_lid": 104}
    for n, w in {"box_base": B.make_base(), "box_lid": B.make_lid(), **B.box_inner()}.items():
        if n not in ("buzzer", "lid_screws"):                                 # hidden behind the lid
            b += R.actor(R.poly_of(w, n), C[n], 1, dz.get(n, 26))
    out = []
    for i, (acts, labels) in enumerate(((a, (("Back, holds 2 suction cups", 205, 278), ("Potting fills it solid", 430, 165), ("Sensor board", 650, 108), ("Case, water side", 1040, 1112))),
                                        (b, (("Lid", 330, 1120), ("Gasket", 235, 368), ("2 × AA", 515, 362), ("Holder", 640, 283), ("Wi-Fi board", 930, 940), ("Base", 880, 203))))):
        p = os.path.join(R.TMP, f"open{i}.png"); R.shoot(acts, p, (1300, 1300), 52, 20, (1.15, 0.98)[i]); im = Image.open(p).convert("RGB")
        d = ImageDraw.Draw(im); f = ImageFont.truetype(R.FONT, 28)
        for t, x, y in labels:
            d.text((x, y), t, font=f, fill="#24343d", anchor="mm")
        d.text((650, 45), ("Probe (in the water)", "Box (stays dry)")[i], font=ImageFont.truetype(R.FONT, 40), fill="#24343d", anchor="mm"); out.append(im)
    s = Image.new("RGB", (2640, 1300), "white"); s.paste(out[0], (0, 0)); s.paste(out[1], (1340, 0)); s.save(os.path.join(OUT, "view_open.png"))


def in_use():
    svg = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 600" font-family="DejaVu Sans" font-size="17" fill="#24343d">
<rect width="900" height="600" fill="#fff"/>
<path d="M50 235H470V520H50Z" fill="#aadff7"/><path d="M50 235H470" stroke="#2c8fc4" stroke-width="3"/>
<path d="M50 520H470V120Q470 100 490 100H560Q580 100 580 120V560H560V122H492V545H50Z" fill="#eef1f2" stroke="#7b8a92" stroke-width="2"/>
<path d="M441 196V120Q441 78 485 78H575Q604 78 604 110V410Q604 440 628 440T652 410V360" fill="none" stroke="#33393f" stroke-width="6"/>
<rect x="430" y="196" width="22" height="150" rx="5" fill="#dfe9ee" stroke="#24343d" stroke-width="2"/>
<rect x="452" y="226" width="18" height="26" rx="4" fill="#8fa5b3"/><rect x="452" y="292" width="18" height="26" rx="4" fill="#8fa5b3"/>
<rect x="580" y="250" width="7" height="100" fill="#8fa5b3"/>
<rect x="587" y="232" width="96" height="140" rx="10" fill="#dfe9ee" stroke="#24343d" stroke-width="2"/>
<rect x="600" y="250" width="30" height="104" rx="5" fill="#c9a24a"/><rect x="640" y="250" width="30" height="104" rx="3" fill="#1d6b3f"/>
<g stroke="#24343d" stroke-width="1.2"><path d="M362 292H424"/><path d="M640 58L572 74"/><path d="M712 300H688"/><path d="M690 462L640 442"/></g>
<text x="130" y="286">Sealed probe:</text><text x="130" y="310">sensors only, no battery</text>
<text x="648" y="52">1.5 m cable, 3.3 V,</text><text x="648" y="76">clipped at the rim</text>
<text x="718" y="282">Dry box:</text><text x="718" y="306">2 × AA, Wi-Fi,</text><text x="718" y="330">buzzer, light</text>
<text x="696" y="468">Drip loop below</text><text x="696" y="492">the box</text>
<text x="62" y="226">Full</text><text x="50" y="586" font-size="15" fill="#5b6b74">Not to scale. Put the box where it can't fall into the water.</text></svg>'''
    import cairosvg
    cairosvg.svg2png(bytestring=svg.encode(), write_to=os.path.join(OUT, "in_use.png"), output_width=1800)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        R.TMP = sys.argv[1]
    view_set(); view_open(); in_use()
