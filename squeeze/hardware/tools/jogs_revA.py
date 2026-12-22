#!/usr/bin/env python3
"""Last hand edits on the rev A board, after protect_revA.py, tidy.py and widen.py. Run once, then drc.py and check_tracks.py.

Straightens the five jogs tidy.py leaves (small shifts of C14, R4, R8 and one via), spaces C18 and C21 from their
neighbours, and gives the USB-C ground contact A12 its own via.
"""
import pcbnew
import gen_pcb as G
from hand_fixes_revA import PCB, mm, track, via

b = pcbnew.LoadBoard(PCB)
assert not any(t.GetClass() == "PCB_VIA" and abs(t.GetPosition().x - mm(96.65)) < 9 and abs(t.GetPosition().y - mm(104.65)) < 9
               for t in b.GetTracks()), "already done"
near = lambda p, q: abs(p.x / 1e6 - 100 - q[0]) < 0.02 and abs(p.y / 1e6 - 100 - q[1]) < 0.02  # noqa: E731


def cut(net, *segs, layer=pcbnew.F_Cu):
    for p, q in segs:
        t = [t for t in b.GetTracks() if t.GetNetname() == net and (t.GetClass() == "PCB_VIA" if p == q else t.GetLayer() == layer)
             and (near(t.GetStart(), p) and near(t.GetEnd(), q) or near(t.GetStart(), q) and near(t.GetEnd(), p))]
        assert len(t) == 1, (net, p, q, len(t))
        b.Delete(t[0])


def move(ref, dx, dy):
    f = b.FindFootprintByReference(ref)
    f.SetPosition(f.GetPosition() + pcbnew.VECTOR2I(mm(dx), mm(dy)))


# U4 +3V3: one diagonal (0.2 mm wide: the board edge is near)
cut("+3V3", ((-12.175, -12.975), (-11.675, -13.475)), ((-11.675, -13.475), (-11.25, -13.475)), ((-11.25, -13.475), (-10.825, -13.9)),
    ((-10.825, -13.9), (-7.525, -13.9)), ((-12.175, -11.85), (-12.175, -12.975)),
    ((-7.525, -13.9), (-6.7, -14.725)))
track(b, "+3V3", [(-12.175, -11.85), (-12.175, -12.9)], 0.2)
track(b, "+3V3", [(-12.175, -12.9), (-11.34, -13.735), (-7.69, -13.735), (-6.7, -14.725)], 0.2)
cut("SDA", ((-11.0, -13.1), (-10.65, -13.45)), ((-10.65, -13.45), (-9.175, -13.45)), ((-9.175, -13.45), (-7.3, -11.575)))
track(b, "SDA", [(-11.0, -13.1), (-10.715, -13.385), (-9.11, -13.385), (-7.3, -11.575)], 0.2)
# U3 input: C14 up to the height of the track
move("C14", -0.08, -0.18)
cut("VBAT", ((-3.7, -12.6), (-5.525, -12.6)), ((-5.525, -12.6), (-5.705, -12.42)), ((-5.705, -12.42), (-6.5, -12.42)))
track(b, "VBAT", [(-3.7, -12.6), (-6.58, -12.6)], 0.5)
cut("GND", ((-6.5, -13.38), (-6.5, -14.13)), ((-6.5, -14.13),) * 2)
via(b, "GND", -6.58, -14.06); track(b, "GND", [(-6.58, -13.56), (-6.58, -14.06)], 0.4)
# RECT out of U2
cut("RECT", ((10.25, -5.45), (10.875, -5.45)), ((10.875, -5.45), (11.225, -5.8)), ((11.225, -5.8), (11.225, -6.0)), ((11.225, -6.0), (12.625, -7.4)))
track(b, "RECT", [(10.25, -5.45), (10.675, -5.45), (12.625, -7.4)], 0.4)
# +5V to R8
move("R8", -0.2, 0)
cut("+5V", ((11.37, 6.9), (10.875, 6.405)), ((10.875, 6.405), (10.875, 6.235)), ((10.875, 6.235), (10.24, 5.6)))
track(b, "+5V", [(11.37, 6.9), (10.04, 5.57)], 0.3)
cut("FB", ((10.05, 6.9), (10.05, 6.304)), ((10.05, 6.304),) * 2, ((12.002, 5.599), (11.26, 5.599)))
cut("FB", ((10.05, 6.304), (11.298, 6.304)), layer=pcbnew.In2_Cu)
via(b, "FB", 9.9, 6.304, 0.5, 0.25); track(b, "FB", [(9.9, 6.9), (9.9, 6.304)], 0.2)
track(b, "FB", [(9.9, 6.304), (11.298, 6.304)], 0.2, pcbnew.In2_Cu); track(b, "FB", [(12.002, 5.599), (11.06, 5.599)], 0.2)
# battery sense divider (R4 is 1 M: this track carries microamps)
move("R4", -0.25, 0)
cut("VBAT", ((-1.71, -7.15), (-1.11, -6.55)), ((-1.11, -6.55), (-0.375, -6.55)), ((-0.375, -6.55), (0.2, -7.125)), ((0.2, -7.125), (0.2, -7.451)),
    ((0.2, -7.451), (0.517, -7.767)))
track(b, "VBAT", [(-1.96, -7.15), (-1.36, -6.55), (-0.7, -6.55), (0.517, -7.767)], 0.2)
cut("VBAT_SENSE", ((-0.69, -7.25), (-1.225, -7.785)), ((-1.225, -7.785), (-1.225, -8.85)))
track(b, "VBAT_SENSE", [(-0.94, -7.25), (-1.225, -7.535), (-1.225, -8.85)], 0.2)
# spacing
move("C18", -0.03, 0); move("C21", 0.02, 0)
# USB-C ground contact A12/B1: between the VBUS contact, the peg and the shell only one spoke fits, so a via of its own
via(b, "GND", -3.35, 4.65); track(b, "GND", [(-3.35, 5.805), (-3.35, 4.65)], 0.3)
G.set_reliefs(b)
b.Save(PCB)
b = pcbnew.LoadBoard(PCB); b.BuildConnectivity(); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(PCB)
