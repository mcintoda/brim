#!/usr/bin/env python3
"""Rev A board: real notches at the case's two screw posts (the outline bulged out there instead), and bigger holes and
pads for the hand-soldered wires (brim's 0.6 mm battery holes were too small). Run once, then drc.py.
"""
import pcbnew
import gen_pcb as G
import parts as PT
from hand_fixes_revA import PCB, V, mm, track

b = pcbnew.LoadBoard(PCB)
assert b.FindFootprintByReference("J1").GetFPID().GetLibItemName() != "Wire_1x02_P3.0mm_D1.2mm", "already done"
for ref in ("J1", "J2", "J4", "J5", "L1"):
    part = next(p for p in PT.PARTS if p["ref"] == ref); old = b.FindFootprintByReference(ref)
    f = G.load(part["fp"]); f.SetReference(ref); f.SetValue(part["value"]); f.SetAttributes(old.GetAttributes())
    b.Add(f)
    x, y, r = G.PLACE[ref]
    f.SetPosition(V(x, y)); f.SetOrientationDegrees(r); f.Reference().SetVisible(False); f.Value().SetVisible(False)
    for p in f.Pads():
        p.SetNet(b.FindNet(part["nets"][p.GetNumber()]))
    b.Delete(old)
for ref in ("TP2", "TP5", "TP6"):
    b.FindFootprintByReference(ref).SetPosition(V(*G.PLACE[ref][:2]))
near = lambda p, q: abs(p.x / 1e6 - 100 - q[0]) < 0.03 and abs(p.y / 1e6 - 100 - q[1]) < 0.03  # noqa: E731
F, IN2 = pcbnew.F_Cu, pcbnew.In2_Cu
SWAP = [  # net, layer, the old path, the new one
    ("USB_DP", F, [(-15.7, 2.9), (-18.6, 0.0), (-18.6, -3.67), (-16.58, -5.7)],              # round the notch and TP2
     [(-15.7, 2.9), (-16.05, 2.55), (-16.05, -1.27), (-18.4, -3.62), (-18.4, -3.88), (-16.58, -5.7)]),
    ("TXD", F, [(-15.5, -2.5), (-16.4, -3.4), (-17.8, -3.4)], [(-15.5, -2.5), (-16.8, -3.8), (-17.4, -3.8)]),
    ("+3V3", F, [(-16.45, -6.95), (-17.8, -5.6)], [(-16.45, -6.95), (-17.6, -5.8)]),
    ("VBAT", IN2, [(17.6, 6.0), (12.72, 6.0)], [(17.1, 6.0), (12.72, 6.0)]),
    ("+5V", F, [(14.825, 9.575), (16.2, 8.2)], [(14.825, 9.575), (16.25, 9.575)]),
    ("+5V", F, [(6.6, 11.33), (4.88, 13.05), (1.45, 13.05), (0.4, 12.0)], [(6.775, 11.325), (5.05, 13.05), (1.25, 13.05), (0.2, 12.0)]),
    ("SERVO_SIG", F, [(2.45, 8.89), (4.4, 10.84), (4.4, 12.0)], [(2.45, 8.89), (4.6, 11.04), (4.6, 12.0)]),
]
for net, lay, old, new in SWAP:
    w, ends = 0, [None, None]
    for p, q in zip(old, old[1:]):
        t = [t for t in b.GetTracks() if t.GetNetname() == net and t.GetLayer() == lay and t.GetClass() != "PCB_VIA"
             and (near(t.GetStart(), p) and near(t.GetEnd(), q) or near(t.GetStart(), q) and near(t.GetEnd(), p))]
        assert len(t) == 1, (net, p, q, len(t))
        w = t[0].GetWidth() / 1e6
        for k, (e, m) in enumerate(((old[0], new[0]), (old[-1], new[-1]))):                    # keep the exact joints
            for g in (t[0].GetStart(), t[0].GetEnd()):
                if near(g, e) and near(g, m):
                    ends[k] = (g.x / 1e6 - 100, g.y / 1e6 - 100)
        b.Delete(t[0])
    new = [ends[0] or new[0]] + new[1:-1] + [ends[1] or new[-1]]
    track(b, net, new, w, lay)
for t in b.GetTracks():
    if t.GetNetname() == "+5V" and t.GetWidth() == mm(0.5) and near(t.GetEnd(), (6.6, 11.33)):
        t.SetEnd(V(6.775, 11.325))
    elif t.GetNetname() == "+5V" and t.GetWidth() == mm(0.5) and near(t.GetStart(), (6.6, 11.33)):
        t.SetStart(V(6.775, 11.325))
for d in list(b.GetDrawings()):
    if d.GetLayer() == pcbnew.Edge_Cuts or d.GetClass() in ("PCB_TEXT", "PTEXT"):
        b.Delete(d)
b.Delete(b.FindFootprintByReference("MB1"))
G.add_outline(b); G.add_mouse_bites(b)
for t, x, y, s in G.SILK:
    tx = pcbnew.PCB_TEXT(b)
    tx.SetText(t); tx.SetPosition(V(x, y)); tx.SetLayer(pcbnew.F_SilkS)
    tx.SetTextSize(pcbnew.VECTOR2I(mm(s), mm(s))); tx.SetTextThickness(mm(0.15)); b.Add(tx)
G.set_reliefs(b)
b.Save(PCB)
b = pcbnew.LoadBoard(PCB); b.BuildConnectivity(); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(PCB)
