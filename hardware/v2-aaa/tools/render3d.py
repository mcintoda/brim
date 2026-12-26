#!/usr/bin/env python3
"""Color pictures of v2 AAA from the real case and board files: out/view_closed.png, out/view_exploded.png.   render3d.py"""
import os
import sys

import numpy as np
import pcbnew
import vtk
from PIL import Image, ImageDraw, ImageFont
from vtk.util.numpy_support import numpy_to_vtk

HERE = os.path.dirname(os.path.abspath(__file__)); V2 = os.path.dirname(HERE); OUT = os.path.join(V2, "out")
sys.path.insert(0, V2)
import build as B  # noqa: E402

E, F = B.E, B.F
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
TMP = sys.argv[1] if len(sys.argv) > 1 else "/tmp"
C = {"cup": "#dfe9ee", "plug": "#8fa5b3", "bracket": "#c3cdd2", "cells": "#c9a24a", "foam": "#4a4f55", "contacts": "#d9dcdf",
     "module": "#b9bec3", "chip": "#26292d", "pcb": "#1d6b3f", "cover": "#9adcf5", "film": "#9adcf5", "piezo": "#d8b24a", "screws": "#5b6670",
     "cap": "#b98f63"}


def actor(poly, color, opacity=1.0, dz=0.0, feature=35):
    n = vtk.vtkPolyDataNormals(); n.SetInputData(poly); n.SetFeatureAngle(feature); n.SplittingOn(); n.Update()
    m = vtk.vtkPolyDataMapper(); m.SetInputData(n.GetOutput()); m.ScalarVisibilityOff()
    a = vtk.vtkActor(); a.SetMapper(m); p = a.GetProperty()
    p.SetColor(*[int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]); p.SetOpacity(opacity)
    p.SetAmbient(.28); p.SetDiffuse(.72); p.SetSpecular(.18); p.SetSpecularPower(25)
    e = vtk.vtkFeatureEdges(); e.SetInputData(poly); e.SetFeatureAngle(38); e.ManifoldEdgesOff(); e.NonManifoldEdgesOff(); e.BoundaryEdgesOff()
    em = vtk.vtkPolyDataMapper(); em.SetInputConnection(e.GetOutputPort()); em.ScalarVisibilityOff()
    ea = vtk.vtkActor(); ea.SetMapper(em); ea.GetProperty().SetColor(.2, .25, .3); ea.GetProperty().SetLineWidth(1.6); ea.GetProperty().SetOpacity(.55)
    for x in (a, ea):
        x.SetPosition(0, 0, dz)
    return [a, ea]


def poly_of(w, name):
    p = os.path.join(TMP, name + ".stl"); B.cq.exporters.export(w, p, tolerance=0.02, angularTolerance=0.15)
    return load(p)


def load(p):
    r = vtk.vtkSTLReader(); r.SetFileName(p); r.Update(); return r.GetOutput()


def board_picture(dz):
    """the back of the board, recolored from board_B.png, on the board's back face"""
    im = np.asarray(Image.open(os.path.join(OUT, "board_B.png")).convert("RGB")).astype(int)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    cu, silk = (b - r) > 60, (r - b) > 25
    px = np.zeros(im.shape, np.uint8); px[:] = (24, 92, 54)
    px[cu] = (38, 122, 74); px[silk] = (238, 240, 236)
    rows, cols = np.nonzero(cu | silk)
    x0, x1, y0, y1 = 92, 668, 227, 1740                       # board edge in the picture: 38 x 99.8 mm
    px = px[y0:y1, x0:x1][::-1].copy()
    vi = vtk.vtkImageData(); vi.SetDimensions(px.shape[1], px.shape[0], 1)
    vi.GetPointData().SetScalars(numpy_to_vtk(px.reshape(-1, 3), deep=1, array_type=vtk.VTK_UNSIGNED_CHAR))
    t = vtk.vtkTexture(); t.SetInputData(vi); t.InterpolateOn()
    # outline with rounded corners so the picture does not stick out
    pts, tc, ids = vtk.vtkPoints(), vtk.vtkFloatArray(), vtk.vtkIdList(); tc.SetNumberOfComponents(2)
    W, H, R = 38.0, 99.8, 5.5
    for cx, cy, a0 in ((W - R, R, -90), (W - R, H - R, 0), (R, H - R, 90), (R, R, 180)):
        for k in range(13):
            a = np.radians(a0 + 90 * k / 12); x, y = cx + R * np.cos(a), cy + R * np.sin(a)
            X, Y = B.back_dev(x, y); ids.InsertNextId(pts.InsertNextPoint(X, Y, F.Z_BACK_PCB + 0.03)); tc.InsertNextTuple2(1 - x / W, 1 - y / H)
    pd, ca = vtk.vtkPolyData(), vtk.vtkCellArray(); ca.InsertNextCell(ids); pd.SetPoints(pts); pd.SetPolys(ca); pd.GetPointData().SetTCoords(tc)
    tri = vtk.vtkTriangleFilter(); tri.SetInputData(pd); tri.Update()
    m = vtk.vtkPolyDataMapper(); m.SetInputData(tri.GetOutput()); a = vtk.vtkActor(); a.SetMapper(m); a.SetTexture(t)
    a.GetProperty().LightingOff(); a.SetPosition(0, 0, dz)
    return [a]


def components(dz):
    b = pcbnew.LoadBoard(os.path.join(V2, "kicad", "brim_aaa.kicad_pcb")); out = []
    box = b.GetBoardEdgesBoundingBox(); w = pcbnew.FromMM(0.05)
    ox, oy = box.GetX() + w, box.GetY() + w
    H = {"U": .9, "Q": 1.1, "D": .8, "L": 1.2, "C": .8, "R": .35}
    for f in b.GetFootprints():
        ref = f.GetReference(); k = ref[0]
        if k not in H or ref == "U1" or ref.startswith(("BT", "BZ", "TP")):
            continue
        bb = None
        for p in f.Pads():
            q = p.GetBoundingBox(); bb = q if bb is None else bb; bb.Merge(q)
        c = bb.GetCenter(); x, y = (c.x - ox) / 1e6, (c.y - oy) / 1e6
        X, Y = B.back_dev(x, y)
        s = F.box(X, Y, max(bb.GetWidth() / 1e6 - .1, .5), max(bb.GetHeight() / 1e6 - .1, .5), F.Z_BACK_PCB, H[k])
        out += actor(poly_of(s, "c"), C["cap"] if k == "C" else "#eef0f0" if k == "D" else C["chip"], dz=dz)
    return out


def shoot(actors, path, size, azim, elev, zoom=1.0, up=(0, 1, 0)):
    ren = vtk.vtkRenderer(); ren.SetBackground(1, 1, 1); ren.SetUseDepthPeeling(1); ren.SetMaximumNumberOfPeels(12)
    for a in actors:
        ren.AddActor(a)
    w = vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetAlphaBitPlanes(1); w.SetMultiSamples(0); w.SetSize(*size); w.AddRenderer(ren)
    ren.UseFXAAOn()
    cam = ren.GetActiveCamera(); cam.ParallelProjectionOn(); cam.SetFocalPoint(0, 0, 0)
    a, e = np.radians(azim), np.radians(elev)
    cam.SetPosition(300 * np.sin(a) * np.cos(e), 300 * np.sin(e), 300 * np.cos(a) * np.cos(e)); cam.SetViewUp(*up)
    ren.ResetCamera(); cam.Zoom(zoom); ren.ResetCameraClippingRange(); w.Render()
    g = vtk.vtkWindowToImageFilter(); g.SetInput(w); g.SetScale(1); g.ReadFrontBufferOff()
    p = vtk.vtkPNGWriter(); p.SetFileName(path); p.SetInputConnection(g.GetOutputPort()); p.Write()


def main():
    case = {n: load(os.path.join(OUT, n + ".stl")) for n in ("cup", "plug", "bracket")}
    inner = B.inner_parts(); inner = {n: poly_of(w, n) for n, w in inner.items() if n not in ("parts", "tape", "film")}
    z = {"cup": 0, "pcb": 34, "module": 34, "contacts": 34, "cover": 50, "cells": 66, "foam": 84, "piezo": 84, "plug": 112, "bracket": 160, "screws": 0}
    ex = []
    for n, p in {**case, **inner}.items():
        if n in ("screws", "foam", "piezo"):
            continue                                          # hidden or too small to read here
        ex += actor(p, C[n], .35 if n == "cover" else 1, z[n])
    ex += board_picture(z["pcb"]) + components(z["pcb"])
    shoot(ex, os.path.join(OUT, "view_exploded.png"), (2600, 1500), 58, 22, 1.12)
    p = os.path.join(OUT, "view_exploded.png"); im = Image.open(p).convert("RGB").crop((560, 60, 2060, 1370))   # labels fit this view only
    d, f = ImageDraw.Draw(im), ImageFont.truetype(FONT, 30)
    for t, x, y in (("Bracket", 235, 545), ("Back cover", 520, 255), ("2 × AAA lithium", 850, 540), ("Clear film", 965, 180),
                    ("Board", 1095, 150), ("Case, water side", 1290, 65)):
        d.text((x, y), t, font=f, fill="#24343d", anchor="mm")
    im.save(p)
    closed = lambda br: sum((actor(p, C[n]) for n, p in case.items() if br or n != "bracket"), []) + actor(inner["screws"], C["screws"])
    for i, (br, az) in enumerate(((False, 180 + 32), (False, 32), (True, 180 + 32))):
        shoot(closed(br), os.path.join(TMP, f"v{i}.png"), (860, 1300), az, 18, 1.25)
    ims = [Image.open(os.path.join(TMP, f"v{i}.png")) for i in range(3)]
    s = Image.new("RGB", (860 * 3, 1300), "white")
    for i, im in enumerate(ims):
        s.paste(im, (860 * i, 0))
    s.save(os.path.join(OUT, "view_closed.png"))


if __name__ == "__main__":
    main()
