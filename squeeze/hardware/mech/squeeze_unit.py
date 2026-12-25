#!/usr/bin/env python3
"""squeeze: one hand unit (both units are identical), CadQuery.

How it works mechanically (docs/design.md section 4)
  * A soft cast-silicone SKIN (Shore 10A) is the whole outside except the base. It is 2 mm thick front and back, over the
    plates. Its outside is a wide pebble, its inside the narrower room for the mechanism, so the sides are thick and soft.
    Its bottom lip has an inward bead that snaps into a groove in the rigid BASE; a bead of
    RTV makes it airtight. The whole inside is then one sealed air volume.
  * SENSING: squeezing pushes the skin into a 1 mm air gap over the two PLATES; the
    air pressure rises a few kPa; the BMP581 on the main board reads it.
  * ACTUATION: an MG90S servo turns an oval CAM (8 x 5 mm semi-axes) between the two plates'
    bosses. 90 deg of cam pushes each plate out 3 mm into the palm and the fingers. An O-ring band
    pulls the plates back; at rest they sit on stops on the housing, so a hard grip bypasses the
    servo gears. Each boss slides in a tunnel in the CAM HOUSING, so the plates translate (no hinge).
  * POWER: a USB-C socket board (Adafruit 4090) stands upright in the hollow FOOT of the base, below the sealed air, with its mouth
    at the bottom. It is screwed to a bracket on the BOTTOM plate: a pull on the plug loads the plate, a push ends on the base's
    floor. Four wires go up through a slot filled with silicone. The main board (ESP32-C3-MINI-1U,
    hardware/tools/gen_pcb.py) stands on four ledges of the base. A screwed SERVO BAR keeps the servo in its cradle.

Coordinates: X = width (76), Y = thickness (42, palm <-> fingers, the plates move along Y),
Z = up, Z = 0 on the base's floor; the foot goes down to Z = -16.2 (overall height 86.2).

    python3 squeeze/hardware/mech/squeeze_unit.py   ->  out/*.step, *.stl, docs/img/unit_*.png
"""
import functools
import math
import os

import cadquery as cq
import numpy as np
import trimesh
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.Geom import Geom_BSplineSurface
from OCP.gp import gp_Pnt
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal, TColStd_Array2OfReal
from scipy.interpolate import make_interp_spline

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
IMG = os.path.join(HERE, "..", "..", "docs", "img")

# ---------------- outer shape (mm) ----------------
A, B = 26.0, 21.0          # semi-axes of the room for the mechanism (with 2 mm of skin round it): 52 wide x 42 thick
OUT_A, OUT_Z, OUT_LOW = 38.0, 24.0, 59.5   # outside: half width at its widest, the height of that, and how slowly it narrows below
H_CYL = 44.0               # straight part
H_DOME = 26.0              # ellipsoidal top: overall height 70
R_FOOT = 3.0               # fillet where the side meets the flat base

SKIN = 2.0                 # silicone wall
GAP = 1.0                  # air gap between skin and plates at rest (the squeeze-sensing stroke)
PLATE = 2.4                # plate shell
Z_SKIN = 5.0               # skin covers everything above this; the base is exposed below
BASE_WALL = 1.8            # 1.0 left behind the bead groove (SLA minimum 0.8)
BASE_TOP = 9.0
BASE_FLOOR = 1.4
BEAD_Z = (6.5, 8.0)        # skin bead / base groove
BEAD_D = 0.8               # bead depth

# ---------------- mechanism ----------------
CAM_A, CAM_B, CAM_T = 9.0, 6.0, 4.0        # cam semi-axes (lift 6 -> 9 = 3 mm per plate), thickness
SERVO = dict(w=22.8, d=12.2, h=22.7, tab_w=22.8,   # mounting tabs cut off: the cradle holds the body
             tab_t=2.5, tab_z=15.9,
             shaft_off=5.9, hump_r=5.9, hump_h=4.0, spline_r=2.4, spline_h=3.0)
Z_SERVO = 16.0                               # servo body bottom
Z_CAM = Z_SERVO + SERVO["h"] + SERVO["hump_h"] + 0.5   # cam bottom (on the horn, over the spline)
# stock two-arm horn, arms trimmed to HORN_ARM_L overall. Horns vary by maker: the pocket is loose and is filled
# with epoxy; try cam_gauge.stl on the real horn first
HORN_BORE_R, HORN_ARM_L, HORN_ARM_W, HORN_ARM_T = 3.7, 10.4, 6.0, 1.8
CAM_PLAY = 0.15                              # at rest the plates sit on the housing, not on the cam
ROOF = 2.1                                   # housing roof over the cam
HOUSING_Y = 12.0                             # half depth of the cam housing: the plates' stops land here
ANT = (45.2, 7.2)                            # Linx ANT-2.4-FPC-LH100UF: outer face of the +X column
Z_ANT = (11.5, 57.5)
SLIDE = 0.4                                  # play per side of the bosses in their tunnels (prints are +-0.2)
SERVO_PLAY = 0.25                            # per end, servo in its cradle
BOSS_W, BOSS_H = 11.7, 5.0                  # plate boss cross-section (x, z), cam runs in its middle
Z_BOSS = Z_CAM - 0.2
PLATE_Z = (18.0, 58.0)                       # above 58 the dome is too narrow for a 28 mm plate
PLATE_HALF_W = 12.5
PLATE_IN = 12.6                              # flat solid back below the housing (stiff)
HOUSING_W = 26.0                             # cam housing: 3.4 mm of wall beside the cam's bore
STOP_X, STOP_W = 9.25, 4.5                   # plate stops: centre, width
# lower stops: a grip pushes below the housing, so each plate would tip inwards at the bottom. A foot on the plate meets
# a post on the chassis floor. The posts stay below the servo, which slides in over the back one
POST_Y, POST_HW, POST_TOP, POST_ROOT = (11.85, 14.4), 11.5, 15.7, 1.85
FOOT_GAP, FOOT_HW, FOOT_Z0 = 0.15, 8.5, 13.4
PEG_X, PEG_Z, PEG_R, PEG_Y0 = 9.0, 55.0, 1.25, 9.3   # plate return pegs (O-ring band), inner tip at |y| = 9.3

# openings in the chassis floor: x, y, width, depth. Everything above the floor (servo, LED, antenna) is wired to
# the board below it, and the squeezed air reaches the pressure sensor on the board through them
FLOOR_HOLES = [(12.05, -1.85, 5.9, 14.3), (-2.5, -9.7, 11.0, 3.4)]
SERVO_WIRE = (-2.5, 5.5)                     # slot in the cradle's +X wall (the shaft end, where the cable leaves): y from, height

# ---------------- electronics (placeholders for fit) ----------------
PCB_A, PCB_B, PCB_T = 21.6, 16.6, 1.0       # main board: ellipse 43.2 x 33.2 x 1.0 (hardware/tools/gen_pcb.py)
PCB_FLAT = -13.5                             # straight edge on the cable side
Z_PCB = 3.5                                  # on the ledges
PARTS_H = 2.4                                # the ESP32 module; everything else is lower
UFL = (-9.4 - 4.5, 2.6 + 5.0, 2.6)           # U.FL plug on the module (x, y in CAD frame, height above module)
Z_FLOOR = (9.0, 11.5)                        # chassis floor
SCREWS = [(-19.5, 0.0), (19.5, 0.0)]         # M2 from below through the base into the columns
SCREW_L, SCREW_HEAD_D, SCREW_HEAD_H = 12.0, 4.0, 1.6   # M2 x 12 thread-forming, pan head
# third one, M2 x 10, above the USB-C socket: a plug pushed down pries the base off the chassis there
FRONT_SCREW, FRONT_SCREW_L, FRONT_SCREW_TOP, FRONT_PILOT = (2.6, -16.05), 10.0, 8.95, 12.18
SCREW_CLEAR_R, SCREW_PILOT_R, PILOT_TOP = 1.15, 0.85, 15.5
SEAL_SEAT, SEAL_BORE_R, SEAL_H = 2.6, 2.2, 0.75        # counterbore; 2 x 1 mm O-ring under the head, squeezed to 0.75
BOSS_TOP = 9.95                                        # 0.05 under the chassis (pockets to z = 10): the rim takes the load
# board ledges: ellipse parameter (deg) of each; they carry the outer 1.2 mm of the board, with the feet of the screw posts
LEDGES, LEDGE_W, LEDGE_IN = (35, 145, 215, 325), 4.0, 1.2
# solder pads of the USB wires on the main board (hole centres): D-, D+, 5 V, GND
USB_PADS = [(-12.6, -11.0), (-9.0, -11.0), (-6.0, -11.0), (-3.0, -11.0)]
SOLDER = 1.5                                 # solder and wire ends, proud of either side
# USB-C socket board, Adafruit 4090 rev B, from its EAGLE file: outline, thickness, corner radius; holes and pads from its
# front edge and centre line; the socket's shell (its mouth is level with the front edge)
SOCK = dict(w=20.32, l=13.97, t=1.6, r=2.54, hole=(7.62, 2.54), hole_r=1.25, shell=(8.94, 7.35, 3.2),
            pads=(1.27, 3.81, -6.35, -8.89), pad_l=11.43)            # D-, D+, VBUS, GND, seen from the socket's side, mouth down
FOOT_Z, FOOT_WALL, FOOT_R = -16.2, 2.2, 1.0  # hollow foot under the base: bottom, wall, edge fillet
SOCK_Z = -14.2                               # mouth edge of the upright socket board; its top edge ends 0.23 under the floor
SOCK_BACK = 3.2                              # y of its back; the shell's middle is then on y = 0
MOUTH = (13.4, 7.6)                          # opening for the plug's grip (USB-C: at most 12.35 x 6.5)
PLATE_B = (-16.0, 1.8, 0.25)                 # bottom plate: underside, thickness, play
BRACKET_D, BRACKET_H = 6.2, 8.0              # bracket behind the socket board: depth, height above the plate
SOCK_SCREW_L, SOCK_PILOT = 6.0, 4.8          # 2 x M2 x 6 through the socket board into the bracket; hole depth
FOOT_SCREWS = [(-15.2, -10.2), (15.2, -10.2), (-15.2, 10.2), (15.2, 10.2)]    # M2 x 6 from below
FOOT_SCREW_L, FOOT_PILOT = 6.0, -7.0         # the pilots end far below the floor: no leak
HEAD_SEAT = 1.8                              # recess for an M2 pan head
PLATE_BOSS = 3.8                             # height of the bottom plate's screw bosses: 2 mm under the head, for a levered plug
WIRE_SLOT = (-4.8, -5.0, 7.0, 2.2, -4.4)     # the four wires go up: x, y, width, depth, lower end. Filled with silicone
# bar over the servo's open side, 2 x M2 x 6 into the columns
BAR_SCREW, BAR_Z, BAR_Y, BAR_SEAT = (20.5, 28.6), (23.5, 33.5), (6.3, 8.6), 5.5
# spare holes in the chassis, from an earlier version with a battery: (x, y, w, d) and (x, z). Harmless, kept so that the part keeps its strength tests
SPARE_SLOT, SPARE_PILOT = (19.05, 7.9, 2.7, 3.4), (19.7, 46.6)


def half_width(z):
    """Outside, seen from the front: an egg curve, widest at OUT_Z."""
    return OUT_A * math.sqrt(max(0.0, 1 - ((z - OUT_Z) / (H_CYL + H_DOME - OUT_Z if z > OUT_Z else OUT_LOW)) ** 2))


def half_depth(z):
    """Outside, seen from the side: the same as the mechanism's room, so the skin is 2 mm thick over the plates."""
    return B * math.sqrt(max(0.0, 1 - (max(0.0, z - H_CYL) / H_DOME) ** 2))


@functools.lru_cache(None)
def _outside():
    # one smooth surface: every level is an exact ellipse (rational quadratic round, cubic in height, pole at the top)
    top, h, n = H_CYL + H_DOME, H_CYL + H_DOME - FOOT_Z, 33
    s = np.linspace(0, 1, n)                                # z = top - h s^2, so that the pole comes out round
    f = make_interp_spline(s, np.array([[half_width(top - h * q * q), half_depth(top - h * q * q), top - h * q * q] for q in s]), k=3)
    c = f.c.copy()
    c[0], c[1, 2] = (0, 0, top), top
    ring = [(0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1)]           # starts at +Y: the seam is on X = 0
    poles, wts = TColgp_Array2OfPnt(1, 9, 1, n), TColStd_Array2OfReal(1, 9, 1, n)
    for i, (x, y) in enumerate(ring):
        for j, (a, b, z) in enumerate(c):
            poles.SetValue(i + 1, j + 1, gp_Pnt(x * a, y * b, z))
            wts.SetValue(i + 1, j + 1, 1.0 if i % 2 == 0 else math.sqrt(0.5))
    def knots(v, m):
        kv, km = TColStd_Array1OfReal(1, len(v)), TColStd_Array1OfInteger(1, len(v))
        for i, (q, w) in enumerate(zip(v, m)):
            kv.SetValue(i + 1, float(q)); km.SetValue(i + 1, int(w))
        return kv, km
    ku, mu = knots([0, .25, .5, .75, 1], [3, 2, 2, 2, 3])
    kv, mv = knots(*np.unique(f.t, return_counts=True))
    face = cq.Face(BRepBuilderAPI_MakeFace(Geom_BSplineSurface(poles, wts, ku, kv, mu, mv, 2, 3), 1e-6).Face())
    edge = [e for e in face.Edges() if e.geomType() != "OTHER" and abs(e.Center().z - FOOT_Z) < 1e-3 and e.Length() > 1]
    lid = cq.Face.makeFromWires(cq.Wire.assembleEdges(edge))
    body = cq.Solid.makeSolid(cq.Shell.makeShell([face, lid]))
    if body.Volume() < 0:
        body = cq.Solid(body.wrapped.Reversed())
    assert body.isValid()
    return body


def outside():
    """The whole unit's outer shape, foot included."""
    return cq.Workplane().add(_outside())


def pebble(t=0.0, foot=True):
    """The mechanism's room with 2 mm of skin round it, shrunk by t on every side (semi-axes minus t: within ~0.1 mm of a true
    offset for these proportions)."""
    a, b = A - t, B - t
    # seams on the X = 0 plane (ellipse drawn rotated, sphere turned 90 deg): the mold parts on Y = 0,
    # and OCC booleans fail silently when a seam lies in the cutting plane
    body = cq.Workplane("XY").workplane(offset=t).ellipse(b, a, rotation_angle=90).extrude(H_CYL - t)
    if foot and t < R_FOOT:
        body = body.faces("<Z").edges().fillet(R_FOOT - t)
    dome = cq.Solid.makeSphere(1.0, angleDegrees1=0, angleDegrees2=90).rotate(
        cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 90).transformGeometry(
        cq.Matrix([[a, 0, 0, 0], [0, b, 0, 0], [0, 0, H_DOME - t, H_CYL]]))
    return body.union(cq.Workplane().add(dome)).clean()


def slab(z0, z1, big=200.0):
    return cq.Workplane("XY").box(big, big, z1 - z0, centered=(True, True, False)).translate((0, 0, z0))


def half_y(sign, big=200.0):
    return cq.Workplane("XY").box(big, big / 2, big, centered=(True, False, True)).translate(
        (0, 0 if sign > 0 else -big / 2, 0))


def box(cx, cy, cz, w, d, h):
    """Box with its bottom face centred at (cx, cy, cz)."""
    return cq.Workplane("XY").box(w, d, h, centered=(True, True, False)).translate((cx, cy, cz))


# ---------------- parts ----------------
def tube(t, z0, z1):
    """The straight part's outline, inset by t, from z0 to z1."""
    return cq.Workplane("XY").workplane(offset=z0).ellipse(B - t, A - t, rotation_angle=90).extrude(z1 - z0)


def skin():
    bead = pebble(SKIN).intersect(slab(*BEAD_Z)).cut(pebble(SKIN + BEAD_D))
    return outside().intersect(slab(Z_SKIN, 100)).cut(pebble(SKIN)).union(bead)


def base():
    outer = outside().intersect(slab(0, Z_SKIN)).union(pebble(SKIN).intersect(slab(Z_SKIN, BASE_TOP)))
    inner = cq.Workplane("XY").ellipse(A - SKIN - BASE_WALL, B - SKIN - BASE_WALL) \
        .extrude(BASE_TOP + 1 - BASE_FLOOR).translate((0, 0, BASE_FLOOR))
    # wider below z = 5, where the wall is thick: room round the board's edge
    inner = inner.union(cq.Workplane("XY").ellipse(22.7, 17.7).extrude(Z_SKIN - BASE_FLOOR).translate((0, 0, BASE_FLOOR)))
    groove = pebble(SKIN).intersect(slab(*BEAD_Z)).cut(pebble(SKIN + BEAD_D))
    b = outer.cut(inner).cut(groove)
    # 2 screw posts, one piece with the floor and the side wall. The screw head sits in a counterbore on an O-ring
    # (the hole opens into the sealed air volume). The board's notches (r 2.9) clear the posts.
    for (x, y) in SCREWS:
        sx = 1 if x > 0 else -1
        post = cq.Workplane("XY").center(x, y).circle(2.4).extrude(BOSS_TOP) \
            .cut(box(sx * 24.0, y, BASE_TOP, 5.0, 10, 5))      # 0.4 play to the chassis rim
        foot = cq.Workplane("XY").center(x, y).circle(5.2).extrude(Z_PCB)          # also carries the board; a pull on the cable bends the base here
        web = box(x + sx * 2.0, y, 0, 4.0, 3.0, BASE_TOP)
        b = b.union(post.union(foot).union(web).intersect(pebble(0).union(box(0, 0, BASE_TOP - 1, 44.4, 6, 2)))
                    .cut(groove))
        b = b.cut(cq.Workplane("XY").center(x, y).circle(SCREW_CLEAR_R).extrude(BASE_TOP + 2))
        b = b.cut(cq.Workplane("XY").center(x, y).circle(SEAL_BORE_R).extrude(SEAL_SEAT))
    ring = cq.Workplane("XY").ellipse(22.8, 17.8).ellipse(PCB_A - LEDGE_IN, PCB_B - LEDGE_IN).extrude(Z_PCB - BASE_FLOOR + 0.2) \
        .translate((0, 0, BASE_FLOOR - 0.2))
    for t in LEDGES:
        x, y = PCB_A * math.cos(math.radians(t)), PCB_B * math.sin(math.radians(t))
        b = b.union(ring.intersect(box(0, 0, 0, 12, LEDGE_W, 10).rotate((0, 0, 0), (0, 0, 1), math.degrees(math.atan2(y / PCB_B ** 2, x / PCB_A ** 2)))
                                   .translate((x, y, 0))))
    return add_foot(b)


def add_foot(b):
    """Adds the front screw's post and the hollow foot with the USB-C socket's place."""
    x, y = FRONT_SCREW
    at = cq.Workplane("XY").center(x, y)
    post = at.circle(2.4).extrude(FRONT_SCREW_TOP).cut(slab(-1, 0.5)).intersect(tube(SKIN + BEAD_D, 0, 20))
    b = b.union(post.cut(box(x, -8.95, Z_PCB, 9, 10, 20))).cut(at.circle(SCREW_CLEAR_R).extrude(FRONT_SCREW_TOP + 1)) \
        .union(box(x, -16.05, 0.5, 9.0, 6.0, Z_PCB - 0.5).edges("|Z and >Y").fillet(0.8)
               .intersect(cq.Workplane("XY").ellipse(22.9, 17.9).extrude(20)))       # solid up to the wall
    # foot: a ring under the floor
    h = -FOOT_Z
    ring = outside().intersect(slab(FOOT_Z - 1, 0)).faces("<Z").edges().fillet(FOOT_R)
    ring = ring.cut(foot_room(FOOT_Z, h))
    for (x, y) in FOOT_SCREWS:                             # posts for the bottom plate, each with a web to the wall
        zb, a = PLATE_B[0] + PLATE_BOSS + 0.1, math.degrees(math.atan2(y, x))
        web = box(4.0, 0, 0, 8.0, 3.0, 0.2 - zb).rotate((0, 0, 0), (0, 0, 1), a).translate((x, y, zb))
        ring = ring.union(cq.Workplane("XY").center(x, y).circle(2.4).extrude(0.2 - zb).translate((0, 0, zb))) \
            .union(web.intersect(cq.Workplane("XY").ellipse(A - 1, B - 1).extrude(40, both=True)))
    ring = ring.union(box(0, SOCK_BACK + 2.8, -5.0, 30, 2.0, 5.2))      # stiffens the floor where a pushed plug ends
    x, y, w, d, z = WIRE_SLOT
    ring = ring.union(box(x, y, z, w + 2.4, d + 2.4, 0.2 - z).edges("|Z").fillet(1.0))
    b = b.union(ring)
    b = b.cut(box(x, y, z, w, d, BASE_FLOOR + 1 - z).edges("|Z").fillet(0.6))
    for (x, y) in FOOT_SCREWS:
        b = b.cut(cq.Workplane("XY").center(x, y).circle(SCREW_PILOT_R).extrude(FOOT_PILOT - FOOT_Z).translate((0, 0, FOOT_Z)))
    for (x, y) in SCREWS + [FRONT_SCREW]:                  # their counterbores open into the foot
        b = b.cut(cq.Workplane("XY").center(x, y).circle(SEAL_BORE_R + 0.3).extrude(-FOOT_Z).translate((0, 0, FOOT_Z))) \
            .cut(cq.Workplane("XY").center(x, y).circle(SEAL_BORE_R).extrude(SEAL_SEAT)) \
            .cut(cq.Workplane("XY").center(x, y).circle(SCREW_CLEAR_R).extrude(9.0))
    return b


def foot_room(z, h, inset=0.0):
    """The foot's inside."""
    return cq.Workplane("XY").ellipse(B - FOOT_WALL - inset, A - FOOT_WALL - inset, rotation_angle=90).extrude(h).translate((0, 0, z))


def upright(w):
    """From the socket board's own frame (x, distance from the mouth, height) to its place in the foot."""
    return w.rotate((0, 0, 0), (1, 0, 0), 90).translate((0, SOCK_BACK, SOCK_Z))


def socket():
    """Placeholder for the Adafruit 4090 in its place: board, USB-C shell, solder under the shield pins."""
    s = SOCK
    w, l, h = s["shell"]
    c = box(0, s["l"] / 2, 0, s["w"], s["l"], s["t"]).edges("|Z").fillet(s["r"])
    for sx in (-1, 1):
        c = c.cut(cq.Workplane("XY").center(sx * s["hole"][0], s["hole"][1]).circle(s["hole_r"]).extrude(s["t"]))
    c = c.union(box(0, l / 2, s["t"], w, l, h).edges("|Y").fillet(1.4).cut(box(0, 3.0, s["t"] + 0.3, w - 0.6, 6.0, h - 0.6).edges("|Y").fillet(1.1)))
    c = c.union(box(0, 3.6, s["t"] + h / 2 - 0.35, 6.7, 5.6, 0.7))                                        # tongue
    for x in (-4.32, 4.32):
        for y in (2.6, 6.78):
            c = c.union(cq.Workplane("XY").center(x, y).circle(0.5).extrude(0.8).translate((0, 0, -0.8)))
    return upright(c)


def bottom():
    """Plate that closes the foot, with the opening for the plug and the bracket that carries the socket board."""
    z, t, p = PLATE_B
    room, zi, s = foot_room(z, PLATE_BOSS, p), z + t, SOCK
    c = foot_room(z, t, p)
    for (x, y) in FOOT_SCREWS:
        c = c.union(cq.Workplane("XY").center(x, y).circle(2.6).extrude(PLATE_BOSS)
                    .union(cq.Workplane("XY").center(x, y).circle(3.2).extrude(HEAD_SEAT)).translate((0, 0, z)).intersect(room))
    y0, d = SOCK_BACK + 0.05, BRACKET_D
    for sx in (-1, 1):                                     # behind the board, and round its lower corners
        c = c.union(box(sx * 8.25, y0 + d / 2, zi - 0.5, 5.5, d, BRACKET_H + 0.5))
        c = c.union(box(sx * 11.25, y0 - 0.6, zi - 0.5, 2.5, 3.2, 5.5))
        c = c.union(box(sx * 9.6, y0 - 0.8, zi - 0.5, 3.0, 1.6, 1.8))
    c = c.union(box(0, y0 + d - 1.5, zi - 0.5, 14, 3.0, BRACKET_H + 0.5))
    for sx in (-1, 1):                                     # ties the bracket to the two screws beside it: a levered plug bends the plate there
        c = c.union(box(sx * 13.6, 9.7, z, 5.2, 5.4, PLATE_BOSS).edges("|Z").fillet(1.0).intersect(room))
        zb = z + PLATE_BOSS                                # sloped, no sharp corner: beside the bracket, and a gusset behind it
        c = c.union(cq.Workplane("XZ").polyline([(sx * 10.5, zi - 0.5), (sx * 12.5, zi - 0.5), (sx * 12.5, zb - 0.2), (sx * 11.0, zb + 3.0), (sx * 10.5, zb + 3.0)])
                    .close().extrude(-9.0).translate((0, y0, 0)).intersect(foot_room(z, 20, p)))
        c = c.union(cq.Workplane("YZ").polyline([(y0 + 1, zi - 0.5), (16.4, zi - 0.5), (16.4, zi + 0.6), (y0 + d, zi + BRACKET_H), (y0 + 1, zi + BRACKET_H)])
                    .close().extrude(2.25, both=True).translate((sx * 8.75, 0, 0)).intersect(foot_room(z, 20, p)))
    seat = box(0, s["l"] / 2 + 0.0, -0.15, s["w"] + 0.4, s["l"] + 0.04, s["t"] + 1.0).edges("|Z").fillet(s["r"])
    c = c.cut(upright(seat).intersect(box(0, 0, -100, 100, 2 * y0, 200)))
    for sx in (-1, 1):
        c = c.cut(cq.Workplane("XZ").center(sx * s["hole"][0], SOCK_Z + s["hole"][1]).circle(SCREW_PILOT_R).extrude(-SOCK_PILOT).translate((0, y0, 0)))
    c = c.cut(box(0, 0, z, MOUTH[0], MOUTH[1], t).edges("|Z").fillet(3.0))
    for (x, y) in FOOT_SCREWS:
        c = c.cut(cq.Workplane("XY").center(x, y).circle(1.15).extrude(4).translate((0, 0, z))) \
            .cut(cq.Workplane("XY").center(x, y).circle(SCREW_HEAD_D / 2 + 0.15).extrude(HEAD_SEAT).translate((0, 0, z)))
    return c


def servo_bar():
    """Closes the open side of the servo's cradle; screwed to the front of both columns."""
    x, z = BAR_SCREW
    h = BAR_Z[1] - BAR_Z[0]
    b = box(0, sum(BAR_Y) / 2, BAR_Z[0], 46, BAR_Y[1] - BAR_Y[0], h)
    for sx in (-1, 1):
        b = b.union(box(sx * 20.75, (4.3 + BAR_Y[1]) / 2, 25.8, 4.7, BAR_Y[1] - 4.3, BAR_Z[1] - 25.8))
    b = b.intersect(tube(SKIN + 0.4, 0, 60)).edges("|Y").fillet(0.8)
    for sx in (-1, 1):
        b = b.cut(cq.Workplane("XZ").center(sx * x, z).circle(1.1).extrude(20, both=True)) \
            .cut(box(sx * (x + 5 - 2.2), BAR_SEAT + 10, z - 12.2, 10, 20, 14.4))
    return b


def column(x, w, top):
    """Side column of the chassis. Wide at the root: a sideways push on the housing bends it there."""
    return cq.Workplane("YZ").polyline([(-10.5, Z_FLOOR[1]), (5.0, Z_FLOOR[1]), (4.2, 24.0), (4.2, top), (-4.2, top),
                                        (-4.2, 40.0)]).close().extrude(w / 2, both=True).translate((x, 0, 0))


def servo_body():
    s = SERVO
    cx = -s["shaft_off"]                      # shaft on the Z axis
    body = box(cx, 0, Z_SERVO, s["w"], s["d"], s["h"])
    tabs = box(cx, 0, Z_SERVO + s["tab_z"], s["tab_w"], s["d"], s["tab_t"])
    hump = cq.Workplane("XY").circle(s["hump_r"]).extrude(s["hump_h"]).translate((0, 0, Z_SERVO + s["h"]))
    spline = cq.Workplane("XY").circle(s["spline_r"]).extrude(s["spline_h"]).translate(
        (0, 0, Z_SERVO + s["h"] + s["hump_h"]))
    return body.union(tabs).union(hump).union(spline)


def cam(angle_deg=0.0):
    """angle 0 = rest: minor axis along Y (on the plates). Drops over the servo horn: hub through the bore, the two
    trimmed arms in the slot on top (they carry the torque; epoxy fills the play)."""
    c = cq.Workplane("XY").ellipse(CAM_A, CAM_B).extrude(CAM_T) \
        .cut(cq.Workplane("XY").circle(HORN_BORE_R).extrude(CAM_T)) \
        .cut(box(0, 0, CAM_T - HORN_ARM_T, HORN_ARM_L, HORN_ARM_W, HORN_ARM_T).edges("|Z").fillet(1.2)).translate((0, 0, Z_CAM))
    return c.rotate((0, 0, 0), (0, 0, 1), angle_deg)


def horn(angle_deg=0.0):
    """Placeholder for the trimmed stock horn and its screw head."""
    z = Z_CAM + CAM_T
    h = cq.Workplane("XY").circle(3.5).extrude(z - (Z_CAM - 0.2)).translate((0, 0, Z_CAM - 0.2)) \
        .union(box(0, 0, z - 1.6, 10.0, 5.6, 1.6).edges("|Z").fillet(1.2)) \
        .union(cq.Workplane("XY").circle(2.0).extrude(1.6).translate((0, 0, z))) \
        .cut(cq.Workplane("XY").circle(SERVO["spline_r"]).extrude(Z_SERVO + SERVO["h"] + SERVO["hump_h"] + SERVO["spline_h"]))
    return h.rotate((0, 0, 0), (0, 0, 1), angle_deg)


def cam_gauge():
    """2 mm slice of the cam's horn pocket at 3 widths: print first, check the real horn drops into one."""
    g = box(0, 0, 0, 48, 14, 3)
    for i, d in enumerate((-0.4, 0.0, 0.4)):
        x = (i - 1) * 15
        g = g.cut(cq.Workplane("XY").center(x, 0).circle(HORN_BORE_R + d / 2).extrude(3)) \
            .cut(box(x, 0, 3 - HORN_ARM_T, HORN_ARM_L, HORN_ARM_W + d, HORN_ARM_T).edges("|Z").fillet(1.2))
        for k in range(i + 1):
            g = g.cut(box(x - 2 + 2 * k, 6.2, 2.2, 1, 1.6, 0.8))   # 1, 2, 3 notches: -0.4, nominal, +0.4 mm
    return g


def plate(sign, lift=0.0):
    """sign +1: +Y plate. lift = 0 (rest) .. 3 mm (full)."""
    shell = pebble(SKIN + GAP).cut(pebble(SKIN + GAP + PLATE)).intersect(half_y(sign)) \
        .intersect(slab(*PLATE_Z)).intersect(box(0, 0, -100, 2 * PLATE_HALF_W, 200, 300))
    y0 = sign * (CAM_B + CAM_PLAY)
    boss_len = (B - SKIN - GAP - PLATE / 2) - CAM_B - CAM_PLAY
    boss = box(0, y0 + sign * boss_len / 2, Z_BOSS, BOSS_W, boss_len, BOSS_H - 0.1)
    # stops: retracted, the plate rests on the cam housing, so a hard grip never loads the cam or the servo gears
    for sx in (-1, 1):
        st = box(sx * STOP_X, sign * (HOUSING_Y + 10), Z_BOSS + 0.5, STOP_W, 20, BOSS_H - 1.0)
        shell = shell.union(st.intersect(pebble(SKIN + GAP + 0.5)))
    shell = shell.cut(box(0, sign * (PLATE_IN - 10), 0, 60, 20, 42.0))
    # flat back, up to the stops: stiffens the shell. It ends in a foot, which meets the chassis post when a grip tips the
    # plate (its front is 1 mm further in than the shell: the skin is anchored just below)
    y1 = POST_Y[1] + FOOT_GAP
    foot = cq.Workplane("YZ").polyline([(y1, FOOT_Z0), (y1, POST_TOP + 0.4), (PLATE_IN, POST_TOP + 1.8), (PLATE_IN, 42.0), (B, 47.0),
                                        (B, FOOT_Z0)]).close() \
        .extrude(PLATE_HALF_W, both=True).intersect(pebble(SKIN + GAP + 1.0))
    shell = shell.union(foot if sign > 0 else foot.mirror("XZ"))
    for sx in (-1, 1):                                     # lower corners sloped: the foot's load spreads into the shell
        shell = shell.cut(cq.Workplane("XZ").polyline([(sx * FOOT_HW, 0), (sx * FOOT_HW, 14.6), (sx * 30, 14.6 + 2.2 * (30 - FOOT_HW)),
                                                       (sx * 30, 0)]).close().extrude(40, both=True))
    # return pegs: an O-ring (10 mm ID x 1.5) stretched across to the other plate's peg at each x keeps
    # both plates on the cam (above the cam housing, clear of the LED post)
    for px in (-PEG_X, PEG_X):
        peg = cq.Workplane("XZ").center(px, PEG_Z).circle(PEG_R).extrude(-20 * sign if sign > 0 else 20) \
            .translate((0, sign * PEG_Y0, 0)).intersect(pebble(SKIN + GAP + 0.5))
        head = cq.Workplane("XZ").center(px, PEG_Z).circle(PEG_R + 0.6).extrude(1.0 if sign > 0 else -1.0) \
            .translate((0, sign * PEG_Y0, 0))
        shell = shell.union(peg).union(head)
    return shell.union(boss).translate((0, sign * lift, 0))


def chassis():
    fl = pebble(SKIN + BASE_WALL + 0.3, foot=False).intersect(slab(*Z_FLOOR))
    # flange: the chassis stands on the base rim all the way round (z = BASE_TOP)
    rim = pebble(SKIN + 0.35, foot=False).intersect(slab(BASE_TOP, Z_FLOOR[1])) \
        .cut(cq.Workplane("XY").ellipse(A - SKIN - BASE_WALL - 0.3, B - SKIN - BASE_WALL - 0.3).extrude(Z_FLOOR[0]))
    fl = fl.union(rim)
    s = SERVO
    cx = -s["shaft_off"]
    pedestal = box(cx, 0, Z_FLOOR[1], s["w"], s["d"], Z_SERVO - Z_FLOOR[1])
    # cradle: walls on -Y and both ends (the servo bar closes the +Y side)
    e = s["w"] / 2 + SERVO_PLAY + 0.6
    cradle = box(cx, -s["d"] / 2 - 0.7, Z_FLOOR[1], 2 * e + 1.2, 1.2, 14) \
        .union(box(cx - e, -0.65, Z_FLOOR[1], 1.2, s["d"] + 1.2, 14)) \
        .union(box(cx + e, -0.65, Z_FLOOR[1], 1.2, s["d"] + 1.2, 14))
    # fillet at the root of the +X end wall, next to the opening in the floor
    cradle = cradle.union(cq.Workplane("XZ").polyline([(cx + e, Z_FLOOR[1] - 1), (cx + e, Z_FLOOR[1] + 3), (cx + e + 0.6, Z_FLOOR[1] + 3),
                                                       (cx + e + 2.6, Z_FLOOR[1]), (cx + e + 2.6, Z_FLOOR[1] - 1)])
                          .close().extrude(6.05 + 7.4).translate((0, 6.05, 0)))
    # columns carrying the cam housing
    cols = column(-20.0, 4.9, Z_BOSS + BOSS_H + ROOF + 0.3).union(column(19.75, 5.0, Z_ANT[1]))   # +X: carries the antenna
    cols = cols.union(box(17.5, -3.0, Z_FLOOR[1], 2.6, 12, 8.5).edges(">Z and <X").chamfer(2.0))    # thicker around its screw
    cols = cols.cut(cq.Workplane("XY").polyline([(16.0, 1.5), (17.25, 1.8), (20.5, 5.2), (20.5, 9.0), (16.0, 9.0)]).close()
                    .extrude(25.5))                                           # blunt corner
    # lower stops for the plates, with a small fillet under the foot
    ym = sum(POST_Y) / 2
    posts = box(0, ym, Z_FLOOR[1], 2 * POST_HW, POST_Y[1] - POST_Y[0], POST_TOP - Z_FLOOR[1]) \
        .edges("|Z and >Y").fillet(1.2) \
        .union(box(0, POST_Y[0] + 2.5, Z_FLOOR[1] - 2, 2 * POST_HW + 8, 5.0, 2))
    posts = posts.edges(cq.selectors.BoxSelector((-50, POST_Y[0] + 0.1, Z_FLOOR[1] - 0.1), (50, POST_Y[1] + 0.1, Z_FLOOR[1] + 0.1))) \
        .fillet(POST_ROOT)
    # thicker floor under the root, 0.4 clear of the board's parts
    posts = posts.union(box(1.2, POST_Y[0] + 0.1, Z_FLOOR[0] - 0.8, 21.6, 6.8, 1.8).intersect(pebble(SKIN + BASE_WALL + 0.5, foot=False)))
    posts = posts.union(posts.mirror("XZ"))
    blunt = cq.Workplane("XY").polyline([(-17.4, 3.4), (-20.5, 6.4), (-20.5, 9.0), (-17.4, 9.0)]).close().extrude(16.0)
    cradle, cols = cradle.cut(blunt), cols.cut(blunt)                          # no sharp corner on the floor at the other end
    # cam housing: a plate over the cam, side walls, arms to the columns, tunnels for the bosses
    zb, zt = Z_BOSS - 0.25, Z_BOSS + BOSS_H + ROOF + 0.3   # tunnels open at the bottom (no thin sliver)
    housing = box(0, 0, zb, HOUSING_W, 2 * HOUSING_Y, zt - zb)
    housing = housing.cut(cq.Workplane("XY").circle(CAM_A + 0.6).extrude(zt - zb - ROOF).translate((0, 0, zb)))
    housing = housing.cut(box(0, 0, Z_BOSS - 0.25, BOSS_W + 2 * SLIDE, 30, BOSS_H + 0.55))      # tunnels
    housing = housing.cut(cq.Workplane("XY").circle(SERVO["hump_r"] + 0.6).extrude(3).translate((0, 0, zb - 1)))
    housing = housing.intersect(pebble(SKIN + GAP + PLATE + 0.5, foot=False))       # its corners clear the plates
    arms = box(-15, 0, zt - 3, 12, 8, 3).union(box(15, 0, zt - 3, 12, 8, 3))
    # LED post to the dome (the LED tab and the FPC antenna live up here)
    post = box(0, 0, zt, 6, 6, 63.5 - zt).union(box(0, 0, zt, 9, 9, 3))
    fl = fl.cut(cq.Workplane("XY").center(UFL[0], UFL[1]).circle(2.6).extrude(10.0))                 # room for the antenna plug and its cable
    for (x, y, w, d) in FLOOR_HOLES:
        fl = fl.cut(box(x, y, Z_FLOOR[0] - 2, w, d, 6).edges("|Z").fillet(1.5))
    cradle = cradle.cut(box(cx + e, SERVO_WIRE[0] + 10, Z_SERVO, 1.4, 20, SERVO_WIRE[1]))   # open to +Y: the servo slides in
    c = fl.union(pedestal).union(cradle).union(cols).union(housing).union(arms).union(post).union(posts)
    # channel in the roof for the horn screw's head, open towards +Y (the servo slides in from there)
    c = c.cut(box(0, 0, zt - ROOF - 0.1, 5.0, 5.0, 1.0)).cut(box(0, 10, zt - ROOF - 0.1, 5.0, 20, 1.0))
    for (x, y) in SCREWS:
        c = c.cut(cq.Workplane("XY").center(x, y).circle(SCREW_PILOT_R).extrude(PILOT_TOP)
                  .faces(">Z").workplane().circle(SCREW_PILOT_R).workplane(offset=0.6).circle(0.2).loft()) \
            .cut(cq.Workplane("XY").center(x, y).circle(2.8).extrude(10.0))        # room for the base's screw post
    at = cq.Workplane("XY").center(*FRONT_SCREW)            # third base screw: a low boss under the plate's foot, and its hole
    c = c.union(at.circle(2.6).extrude(13.0).cut(slab(-1, 10.0))).cut(at.circle(2.8).extrude(9.0)).cut(at.circle(SCREW_PILOT_R).extrude(FRONT_PILOT))
    for sx in (-1, 1):                                     # servo bar screws and spare holes
        x, y, w, d = SPARE_SLOT
        c = c.cut(box(sx * x, y, 10.2, w, d, 2.6).edges("|Z").fillet(0.7).intersect(tube(SKIN + 1.2, 9.0, 14.0)))
        for (x, z) in (BAR_SCREW, SPARE_PILOT):
            c = c.cut(cq.Workplane("XZ").center(sx * x, z).circle(SCREW_PILOT_R).extrude(5.3).translate((0, 4.3, 0)))
    body = pebble(SKIN + GAP + 0.2, foot=False).union(pebble(SKIN + 0.35, foot=False).intersect(slab(0, Z_FLOOR[1])))
    return c.intersect(body)


def screws():
    """The three base screws with their sealing rings, two for the servo bar, four for the bottom plate, two for the socket board (placeholders)."""
    out = None
    zh = SEAL_SEAT - SEAL_H                                # underside of the head
    for (x, y), l in [(q, SCREW_L) for q in SCREWS] + [(FRONT_SCREW, FRONT_SCREW_L)]:
        w = cq.Workplane("XY").center(x, y)
        one = w.circle(SCREW_PILOT_R).extrude(l).translate((0, 0, zh)) \
            .union(cq.Workplane("XY").center(x, y).circle(SCREW_HEAD_D / 2).extrude(SCREW_HEAD_H)
                   .translate((0, 0, zh - SCREW_HEAD_H)))
        out = one if out is None else out.union(one)
    def m2(w, s, l=6.0):                                      # head at the plane, thread along s
        return w.circle(SCREW_PILOT_R).extrude(l * s).union(w.circle(SCREW_HEAD_D / 2).extrude(-SCREW_HEAD_H * s))
    for sx in (-1, 1):
        out = out.union(m2(cq.Workplane("XZ", origin=(0, BAR_SEAT, 0)).center(sx * BAR_SCREW[0], BAR_SCREW[1]), 1))
    for (x, y) in FOOT_SCREWS:
        out = out.union(m2(cq.Workplane("XY", origin=(0, 0, PLATE_B[0] + HEAD_SEAT)).center(x, y), 1, FOOT_SCREW_L))
    for sx in (-1, 1):
        out = out.union(m2(cq.Workplane("XZ", origin=(0, SOCK_BACK - SOCK["t"], 0)).center(sx * SOCK["hole"][0], SOCK_Z + SOCK["hole"][1]), -1, SOCK_SCREW_L))
    return out


def wire(pts, r):
    w = None
    for a, b in zip(pts, pts[1:]):
        a, b = cq.Vector(*a), cq.Vector(*b)
        c = cq.Workplane().add(cq.Solid.makeCylinder(r, (b - a).Length, a, b - a)).union(cq.Workplane("XY").sphere(r).translate(b.toTuple()))
        w = c if w is None else w.union(c)
    return w


def usb_wires():
    """The four wires: from the socket board's pads up through the slot, under the main board and up through its pads."""
    wires, yf, zp = None, SOCK_BACK - SOCK["t"], SOCK_Z + SOCK["pad_l"]
    x0, ys, _, _, z0 = WIRE_SLOT
    for i, (x, y) in enumerate(USB_PADS):
        r, px = (0.45, 0.6)[i > 1], SOCK["pads"][i]
        xs, zc = x0 + (-2.7, -1.5, 0.2, 2.1)[i], z0 - (0.7, 1.9, 0.9, 2.3)[i]
        yc = (-1.4, -1.4, -2.9, -2.9)[i]                                                                         # they cross under the slot
        w = wire([(px, yf + 1.0, zp), (px, yf - 0.8, zp)], 0.4).union(
            wire([(px, yf - 0.8, zp), (px, yc if i < 2 else -0.6, zc), (xs, yc, zc), (xs, ys, z0 - 0.6), (xs, ys, 2.2), (x, y + 1.0, 2.2), (x, y, 2.4)], r)) \
            .union(wire([(x, y, 2.4), (x, y, Z_PCB + PCB_T + 1.0)], 0.35))
        wires = w if wires is None else wires.union(w)
    return wires.cut(socket())


def electronics():
    pcb = cq.Workplane("XY").ellipse(PCB_A, PCB_B).extrude(PCB_T).translate((0, 0, Z_PCB)) \
        .cut(box(0, PCB_FLAT - 10, 0, 80, 20, 20))
    for i, (x, y) in enumerate(USB_PADS):
        pcb = pcb.cut(cq.Workplane("XY").center(x, y).circle((0.4, 0.6)[i > 1]).extrude(20))
    for (x, y) in SCREWS:                                  # notches for the base screw bosses (r 2.4 + 0.5)
        pcb = pcb.cut(cq.Workplane("XY").center(x, y).circle(2.9).extrude(20))
    # component envelope: everything within 2 mm of the edge stays lower (the base wall), U.FL plug on top
    comps = cq.Workplane("XY").ellipse(PCB_A - 2.0, PCB_B - 2.0).extrude(PARTS_H).translate((0, 0, Z_PCB + PCB_T)) \
        .cut(box(0, PCB_FLAT - 9, 0, 80, 20, 20))
    for (x, y) in USB_PADS:
        comps = comps.cut(cq.Workplane("XY").center(x, y).circle(1.4).extrude(20))
    ufl = box(UFL[0], UFL[1], Z_PCB + PCB_T + 2.4, 3.2, 3.2, UFL[2])
    for (x, y) in SCREWS:                                  # no parts beside the bosses (gen_pcb.py placement)
        comps = comps.cut(cq.Workplane("XY").center(x, y).circle(3.4).extrude(20))
    parts_env = comps.union(ufl)
    led = box(0, 0, 63.5, 8.0, 6.0, 1.0).union(box(0, 0, 64.5, 1.6, 1.5, 0.6))   # break-off LED tab on the post
    return dict(pcb=pcb, parts=parts_env, socket=socket(), wires=usb_wires(), servo=servo_body(), led=led)


def mold():
    """Skin mold: two outer halves split on Y = 0 plus a core plug (3D-print in resin for a
    smooth skin). Fill the outer mold dome-down, lower the core in, and the excess leaves through
    the vent holes over the base ring."""
    cavity = outside().intersect(slab(Z_SKIN, 100))
    blk = box(0, 0, Z_SKIN, 2 * OUT_A + 12, 2 * B + 12, H_CYL + H_DOME - Z_SKIN + 6)
    outer = blk.cut(cavity)
    keys = [cq.Workplane("XY").sphere(1.9).translate((sx * (OUT_A + 3), 0, z)) for sx in (-1, 1) for z in (20, 50)]
    a, b = outer.intersect(half_y(+1)), outer.intersect(half_y(-1))
    for k in keys:
        c = k.val().Center()
        a, b = a.union(k), b.cut(cq.Workplane("XY").sphere(2.1).translate((c.x, c.y, c.z)))   # 0.2 play
    core = pebble(SKIN, foot=False).intersect(slab(Z_SKIN, 100)) \
        .cut(pebble(SKIN).intersect(slab(*BEAD_Z)).cut(pebble(SKIN + BEAD_D)))
    core = core.cut(pebble(SKIN + 4, foot=False))         # hollow, open at the lid: less resin
    lid = box(0, 0, Z_SKIN - 4, 2 * OUT_A + 12, 2 * B + 12, 4)
    # 4 tapered pins centre the core: they set the 2 mm wall and clamp the halves in line
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (OUT_A + 1.5), sy * (B + 1.0)
            lid = lid.union(cq.Workplane("XY").center(x, y).circle(2.5).workplane(offset=6).circle(2.0).loft()
                            .translate((0, 0, Z_SKIN)))
            hole = cq.Workplane("XY").center(x, y).circle(2.7).workplane(offset=6.5).circle(2.16).loft() \
                .translate((0, 0, Z_SKIN))
            a, b = a.cut(hole), b.cut(hole)
    for i in range(8):
        t = 2 * math.pi * (i + 0.5) / 8
        lid = lid.cut(cq.Workplane("XY").center((A - SKIN + half_width(Z_SKIN)) / 2 * math.cos(t), (B - SKIN / 2) * math.sin(t))
                      .circle(1.6).extrude(5).translate((0, 0, Z_SKIN - 4.5)))
    # the hollow must be open through the lid, or the printer seals liquid resin inside
    drain = cq.Workplane("XY").ellipse(A - SKIN - 4, B - SKIN - 4).extrude(Z_SKIN + 5)
    return a, b, core.union(lid).cut(drain)


def all_parts(lift=0.0):
    p = dict(skin=skin(), base=base(), chassis=chassis(), bottom=bottom(), servo_bar=servo_bar(),
             plate_pos=plate(+1, lift), plate_neg=plate(-1, lift),
             cam=cam(90.0 * (lift / (CAM_A - CAM_B)) if lift else 0.0))
    p["horn"] = horn(90.0 * (lift / (CAM_A - CAM_B)) if lift else 0.0)
    p["screws"] = screws()
    p.update(electronics())
    return p


def write_stl(shape, name, tol=0.05, ang=0.1):
    """STL without the zero-area triangles OCC leaves at seams and poles (printers' checkers reject those)."""
    path = os.path.join(OUT, f"{name}.stl")
    cq.exporters.export(shape, path, tolerance=tol, angularTolerance=ang)
    m = trimesh.load(path)
    m.update_faces(m.nondegenerate_faces(height=1e-6))
    m.remove_unreferenced_vertices()
    m.export(path)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    parts = all_parts()
    for name in ("skin", "base", "chassis", "bottom", "servo_bar", "plate_pos", "plate_neg", "cam"):
        cq.exporters.export(parts[name], os.path.join(OUT, f"{name}.step"))
        write_stl(parts[name], name)
    write_stl(cam_gauge(), "cam_gauge")
    m1, m2, core = mold()
    for name, w in (("mold_half_a", m1), ("mold_half_b", m2), ("mold_core", core)):
        write_stl(w, name, 0.02, 0.05)      # finer: its facets show on the skin
        cq.exporters.export(w, os.path.join(OUT, f"{name}.step"))
    asm = cq.Assembly()
    for name, w in parts.items():
        asm.add(w, name=name)
    asm.export(os.path.join(OUT, "assembly.step"))
    print("exported to", OUT)
