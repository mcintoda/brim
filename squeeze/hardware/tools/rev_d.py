#!/usr/bin/env python3
"""Rev C's finished board -> rev D: the LED on the board under a light pipe, no LED tab, no cable sockets.

    git show 4257ee2:squeeze/hardware/kicad/squeeze.kicad_pcb > /tmp/revC.kicad_pcb;  python3 rev_d.py /tmp/revC.kicad_pcb
    stitch.py;  drc.py, check_tracks.py;  jlc_outputs.py;  check_dfm.py

Everything away from the light keeps rev C's checked copper. Places and tracks come from gen_pcb.py, which describes the same board.
"""
import shutil
import sys

import pcbnew

import gen_pcb as G
import parts as PT

LIGHT = ("LED_A", "LED_RK", "LED_GK", "LED_BK")
OLD_5V = {(12.6, 1.5, 13.138, 2.037), (13.138, 2.037, 13.138, 4.25)}          # to D5's old place

# rev C's file goes where its settings file is: without that, KiCad fills the ground areas with its own default clearances
shutil.copy(sys.argv[1], G.OUT)
b = pcbnew.LoadBoard(G.OUT)
rel = lambda p: (round(p.x / 1e6 - 100, 3), round(p.y / 1e6 - 100, 3))  # noqa: E731
for ref in ("J4", "J5", "MB1"):
    b.Delete(b.FindFootprintByReference(ref))
for d in list(b.GetDrawings()):
    if d.GetLayer() == pcbnew.Edge_Cuts or (d.GetClass() in ("PCB_TEXT", "PTEXT") and d.GetText() == "LIGHT"):
        b.Delete(d)
    elif d.GetClass() in ("PCB_TEXT", "PTEXT") and d.GetText() == "rev C":
        d.SetText("rev D")
G.add_outline(b)
for t in list(b.GetTracks()):
    if t.GetNetname() in LIGHT or t.GetNetname().startswith("TAB_") or rel(t.GetStart()) + rel(t.GetEnd()) in OLD_5V or rel(t.GetEnd()) + rel(t.GetStart()) in OLD_5V:
        b.Delete(t)
nets = {n: b.FindNet(n) for n in LIGHT + ("+5V",)}
for ref in ("D1", "D5"):
    f = b.FindFootprintByReference(ref); x, y, r = G.PLACE[ref]
    f.SetPosition(G.V(x, y)); f.SetOrientationDegrees(r)
    for p in f.Pads():
        n = PT.BY_REF[ref]["nets"].get(p.GetName()) if hasattr(PT, "BY_REF") else next(q for q in PT.PARTS if q["ref"] == ref)["nets"].get(p.GetName())
        if n:
            p.SetNet(nets[n])
new = [t for t in G.POWER_TRACKS if t[0] in LIGHT or (t[0] == "+5V" and t[2][0] == (8.5, 0.85) and len(t[2]) == 4)]
assert len(new) == 9
fresh = []
for n, w, pts, *lay in new:
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(G.V(*p)); t.SetEnd(G.V(*q)); t.SetWidth(G.mm(w)); t.SetLayer(*(lay or [pcbnew.F_Cu])); t.SetNet(nets[n]); b.Add(t); fresh.append(t)
for n, p in G.POWER_VIAS:
    if n in LIGHT:
        v = pcbnew.PCB_VIA(b); v.SetPosition(G.V(*p)); v.SetWidth(G.mm(G.VIA_D)); v.SetDrill(G.mm(G.VIA_H)); v.SetNet(nets[n]); b.Add(v); fresh.append(v)
gone = 0
for v in list(b.GetTracks()):                                       # ground vias in the way of the new tracks (stitch.py adds others)
    if v.GetClass() == "PCB_VIA" and v.GetNetname() == "GND" and any(
            v.GetEffectiveShape(l).Collide(t.GetEffectiveShape(l), G.mm(G.CLEAR)) for t in fresh for l in (pcbnew.F_Cu, pcbnew.B_Cu) if t.IsOnLayer(l)):
        b.Delete(v); gone += 1
b.Save(G.OUT)
b = pcbnew.LoadBoard(G.OUT); b.BuildConnectivity()
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(G.OUT)
print("ground vias moved out of the way:", gone)
