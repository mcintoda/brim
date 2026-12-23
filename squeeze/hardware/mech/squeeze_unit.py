#!/usr/bin/env python3
"""squeeze: one hand unit (both units are identical), CadQuery.

How it works mechanically (docs/design.md section 4)
  * A soft cast-silicone SKIN (2 mm, Shore 10A) is the whole outside except the flat base.
    Its bottom lip has an inward bead that snaps into a groove in the rigid BASE; a bead of
    RTV makes it airtight. The whole inside is then one sealed air volume.
  * SENSING: squeezing pushes the skin into a 1 mm air gap over the two PLATES; the
    air pressure rises a few kPa; the BMP581 on the main board reads it.
  * ACTUATION: an MG90S servo turns an oval CAM (8 x 5 mm semi-axes) between the two plates'
    bosses. 90 deg of cam pushes each plate out 3 mm into the palm and the fingers. An O-ring band
    pulls the plates back; at rest they sit on stops on the housing, so a hard grip bypasses the
    servo gears. Each boss slides in a tunnel in the CAM HOUSING, so the plates translate (no hinge).
  * Qi coil (TDK WR303050, as in brim) lies on the base floor; the main board (ESP32-C3-MINI-1U,
    hardware/tools/gen_pcb.py) sits above it on a foam pad; the battery stands beside the servo, behind the
    plate, with a screwed GUARD round each end.

Coordinates: X = width (52), Y = thickness (42, palm <-> fingers, the plates move along Y),
Z = up (70), Z = 0 on the flat base.

    python3 squeeze/hardware/mech/squeeze_unit.py   ->  out/*.step, *.stl, docs/img/unit_*.png
"""
import math
import os

import cadquery as cq
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
IMG = os.path.join(HERE, "..", "..", "docs", "img")

# ---------------- outer shape (mm) ----------------
A, B = 26.0, 21.0          # semi-axes of the cross-section: 52 wide x 42 thick
H_CYL = 44.0               # straight part
H_DOME = 26.0              # ellipsoidal top: overall height 70
R_FOOT = 3.0               # fillet where the side meets the flat base

SKIN = 2.0                 # silicone wall
GAP = 1.0                  # air gap between skin and plates at rest (the squeeze-sensing stroke)
PLATE = 2.4                # plate shell
Z_SKIN = 5.0               # skin covers everything above this; the base is exposed below
BASE_WALL = 1.8            # 1.0 left behind the bead groove (SLA minimum 0.8)
BASE_TOP = 9.0
BASE_FLOOR = 1.2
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
PLATE_IN = 12.6                              # flat solid back below the housing (stiff), 1 mm clear of the battery
HOUSING_W = 26.0                             # cam housing: 3.4 mm of wall beside the cam's bore
STOP_X, STOP_W = 9.25, 4.5                   # plate stops: centre, width
# lower stops: a grip pushes below the housing, so each plate would tip inwards at the bottom (the back one onto the
# battery). A foot on the plate meets a post on the chassis floor. The posts stay below the servo, which slides in over
# the back one; the battery slides in from the side
POST_Y, POST_HW, POST_TOP, POST_ROOT = (11.85, 14.4), 11.5, 15.7, 1.85
FOOT_GAP, FOOT_HW, FOOT_Z0 = 0.15, 8.5, 13.4
PEG_X, PEG_Z, PEG_R, PEG_Y0 = 9.0, 55.0, 1.25, 9.3   # plate return pegs (O-ring band), inner tip at |y| = 9.3

# openings in the chassis floor: x, y, width, depth. Everything above the floor (battery, servo, LED, antenna) is wired to
# the board below it, and the squeezed air reaches the pressure sensor on the board through them
FLOOR_HOLES = [(12.05, -1.85, 5.9, 14.3), (-2.5, -9.7, 11.0, 3.4)]
SERVO_WIRE = (-2.5, 5.5)                     # slot in the cradle's +X wall (the shaft end, where the cable leaves): y from, height

# ---------------- electronics (placeholders for fit) ----------------
COIL = (30.0, 29.6, 0.9)                     # TDK WR303050-12F5-ID
PCB_A, PCB_B, PCB_T = 21.6, 16.6, 1.0       # main board: ellipse 43.2 x 33.2 x 1.0 (hardware/tools/gen_pcb.py)
Z_PCB = 3.5                                  # on a 1.4 mm foam pad over the coil
PARTS_H = 3.3                                # tallest parts: USB-C 3.26, 1 uH inductor 3.0, module 2.4
UFL = (-9.4 - 4.5, 2.6 + 5.0, 2.6)           # U.FL plug on the module (x, y in CAD frame, height above module)
BATT = (32.5, 5.3, 31.0)                     # largest 503030 pack with its protection board, on its side (wires towards +X)
Z_FLOOR = (9.0, 11.5)                        # chassis floor
SCREWS = [(-19.5, 0.0), (19.5, 0.0)]         # M2 from below through the base into the columns
SCREW_L, SCREW_HEAD_D, SCREW_HEAD_H = 12.0, 4.0, 1.6   # M2 x 12 thread-forming, pan head
SCREW_CLEAR_R, SCREW_PILOT_R, PILOT_TOP = 1.15, 0.85, 15.5
SEAL_SEAT, SEAL_BORE_R, SEAL_H = 2.8, 2.2, 0.75        # counterbore; 2 x 1 mm O-ring under the head, squeezed to 0.75
BOSS_TOP = 9.95                                        # 0.05 under the chassis (pockets to z = 10): the rim takes the load
# battery guards: a solid block round each end of the battery, between it and the skin. A key stands in a slot of the
# chassis floor, the block also leans on the cam housing and on the end of the plate post, the back leans on the column, two M2 x 6 screws hold it there
GUARD_OUT = SKIN + 0.2                                 # inset of the outer face; the inside stays 0.25 off the battery
GUARD_X = 13.2                                         # 0.7 beside the plate
GUARD_KEYS = [(19.05, 7.9, 2.3, 3.0)]                  # x, y, width, depth: beside the column
GUARD_CLEAR_R = 1.05
GUARD_TOP = 46.0                                       # roof over the battery's corner
GUARD_SCREWS = [(19.7, 46.6), (20.5, 28.6)]            # x, z; the lower one keeps a press from turning the guard onto the battery
WIRES_TOP = 25.0                                       # channel for the battery's wires below this
BATT_POS = (0.0, 6.3 + BATT[1] / 2, Z_FLOOR[1])  # against the servo's +Y face (0.2 mm double-sided tape)


def pebble(t=0.0, foot=True):
    """The outer shape shrunk by t on every side (semi-axes minus t: within ~0.1 mm of a true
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
    return pebble(0).cut(pebble(SKIN)).intersect(slab(Z_SKIN, 100)).union(bead)


def base():
    outer = pebble(0).intersect(slab(0, Z_SKIN)).union(pebble(SKIN).intersect(slab(Z_SKIN, BASE_TOP)))
    inner = cq.Workplane("XY").ellipse(A - SKIN - BASE_WALL, B - SKIN - BASE_WALL) \
        .extrude(BASE_TOP + 1 - BASE_FLOOR).translate((0, 0, BASE_FLOOR))
    # wider below z = 5, where the wall is thick: room for the coil's corners (tilt the coil in)
    inner = inner.union(cq.Workplane("XY").ellipse(22.7, 17.7).extrude(Z_SKIN - BASE_FLOOR).translate((0, 0, BASE_FLOOR)))
    groove = pebble(SKIN).intersect(slab(*BEAD_Z)).cut(pebble(SKIN + BEAD_D))
    b = outer.cut(inner).cut(groove)
    # 2 screw posts, one piece with the floor and the side wall. The screw head sits in a counterbore on an O-ring
    # (the hole opens into the sealed air volume). The board's notches (r 2.9) clear the posts.
    for (x, y) in SCREWS:
        sx = 1 if x > 0 else -1
        post = cq.Workplane("XY").center(x, y).circle(2.4).extrude(BOSS_TOP) \
            .cut(box(sx * 24.0, y, BASE_TOP, 5.0, 10, 5))      # 0.4 play to the chassis rim
        foot = cq.Workplane("XY").center(x, y).circle(3.4).extrude(3.3)
        web = box(x + sx * 2.0, y, 0, 4.0, 3.0, BASE_TOP)
        b = b.union(post.union(foot).union(web).intersect(pebble(0).union(box(0, 0, BASE_TOP - 1, 44.4, 6, 2)))
                    .cut(groove))
        b = b.cut(cq.Workplane("XY").center(x, y).circle(SCREW_CLEAR_R).extrude(BASE_TOP + 2))
        b = b.cut(cq.Workplane("XY").center(x, y).circle(SEAL_BORE_R).extrude(SEAL_SEAT))
    return b


def column(x, w, top):
    """Side column of the chassis. Wide at the root: a sideways push on the housing bends it there. The battery passes at
    y > 6.3, and its wires between its end and the +X column."""
    return cq.Workplane("YZ").polyline([(-10.5, Z_FLOOR[1]), (5.0, Z_FLOOR[1]), (4.2, 24.0), (4.2, top), (-4.2, top),
                                        (-4.2, 40.0)]).close().extrude(w / 2, both=True).translate((x, 0, 0))


def guard(sx, grow=0.0):
    """Rigid cover round one end of the battery (sx = +1: the end with the wires), as solid as the room allows: a thin shell
    bends onto the battery. Its back leans on the column over its whole height, a key stands in the floor, and it
    leans on the side of the cam housing and on the end of the plate post. grow: the slot for the key."""
    key = None
    for (x, y, w, d) in GUARD_KEYS:
        k = box(sx * x, y, 10.4 - grow, w + 2 * grow, d + 2 * grow, 2.6).edges("|Z").fillet(0.5 + grow)
        key = k if key is None else key.union(k)
    key = key.intersect(tube(SKIN + 1.4 - grow, 9.0, 14.0))
    if grow:
        return key
    z0 = Z_FLOOR[1] + 0.1
    room = box(0, BATT_POS[1], Z_FLOOR[1] - 0.1, BATT[0] + 0.5, BATT[1] + 0.5, BATT[2] + 0.4) \
        .edges("(|Z or |X) and >Y").edges("not <Z").fillet(0.6) \
        .union(box(0, BATT_POS[1] - 3, Z_FLOOR[1] - 0.1, BATT[0] + 0.5, BATT[1] + 0.5, BATT[2] + 0.4))
    if sx > 0:                                             # channel for the wires, down to the opening in the floor
        room = room.union(box(17.2, 5.5, z0 - 0.2, 2.2, 8.0, WIRES_TOP - z0 + 0.2).edges("|Z and >X and >Y").fillet(1.0))
    g = pebble(GUARD_OUT, foot=False).intersect(slab(z0, GUARD_TOP)).intersect(box(sx * 20, 14.2, z0, 40, 20.0, 60))
    # edge beside the plate: follows the plate's sloped lower corner, above the post
    edge = cq.Workplane("XZ").polyline([(sx * GUARD_X, 0), (sx * GUARD_X, 16.2), (sx * 10.1, 16.2), (sx * GUARD_X, 23.0),
                                        (sx * GUARD_X, 60), (sx * 40, 60), (sx * 40, 0)]).close().extrude(40, both=True)
    x, z = sx * GUARD_SCREWS[0][0], GUARD_SCREWS[0][1]
    tab = box(x, 5.0, 42.8, 4.6, 1.5, z + 2.4 - 42.8)
    g = g.union(tab.intersect(tube(GUARD_OUT + 0.3, 0, 60))).intersect(edge).union(key) \
        .union(box(sx * (POST_HW + 1.2), 12.95, 13.4, 2.0, 2.1, 2.3)).cut(room)      # toe: leans on the end of the plate post
    # 0.1 off the front of the column, over its full width
    front = cq.Workplane("YZ").polyline([(-20, 0), (5.1, 0), (5.1, Z_FLOOR[1]), (4.3, 24.0), (4.3, 43.0), (4.25, 43.0),
                                         (4.25, 60), (-20, 60)]).close().extrude(40, both=True)
    g = g.cut(front)
    if sx < 0:                                             # room for the servo and the end wall of its cradle
        g = g.cut(box(-17.6, 0, z0 - 1, 2.7, 12.4, 15.2)).cut(box(-16.8, 0, z0, 1.3, 12.5, 28.0))
    for (x, z) in GUARD_SCREWS:                            # head on a 1.5 mm seat, in a pocket open to the outside
        g = g.cut(cq.Workplane("XZ").center(sx * x, z).circle(GUARD_CLEAR_R).extrude(20, both=True))
        g = g.cut(cq.Workplane("XZ").center(sx * x, z).circle(2.2).extrude(-20).translate((0, 5.75, 0))) \
            .cut(box(sx * (x + 5), 15.75, z - 2.2, 10, 20, 4.4))
    return g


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
    # cradle: walls on -Y and both ends (the battery is the +Y wall)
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
                    .extrude(25.5))                                           # blunt towards the battery: room for its wires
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
    # channel in the roof for the horn screw's head, open towards the battery side (the servo slides in from there)
    c = c.cut(box(0, 0, zt - ROOF - 0.1, 5.0, 5.0, 1.0)).cut(box(0, 10, zt - ROOF - 0.1, 5.0, 20, 1.0))
    for (x, y) in SCREWS:
        c = c.cut(cq.Workplane("XY").center(x, y).circle(SCREW_PILOT_R).extrude(PILOT_TOP)
                  .faces(">Z").workplane().circle(SCREW_PILOT_R).workplane(offset=0.6).circle(0.2).loft()) \
            .cut(cq.Workplane("XY").center(x, y).circle(2.8).extrude(10.0))        # room for the base's screw post
    for sx in (-1, 1):                                     # battery guards: tongue slot and screw
        c = c.cut(guard(sx, 0.2))
        for (x, z) in GUARD_SCREWS:
            c = c.cut(cq.Workplane("XZ").center(sx * x, z).circle(SCREW_PILOT_R).extrude(5.3).translate((0, 4.3, 0)))
    body = pebble(SKIN + GAP + 0.2, foot=False).union(pebble(SKIN + 0.35, foot=False).intersect(slab(0, Z_FLOOR[1])))
    return c.intersect(body)


def screws():
    """The two base screws with their sealing rings, and the two guard screws (placeholders)."""
    out = None
    zh = SEAL_SEAT - SEAL_H                                # underside of the head
    for (x, y) in SCREWS:
        w = cq.Workplane("XY").center(x, y)
        one = w.circle(SCREW_PILOT_R).extrude(SCREW_L).translate((0, 0, zh)) \
            .union(cq.Workplane("XY").center(x, y).circle(SCREW_HEAD_D / 2).extrude(SCREW_HEAD_H)
                   .translate((0, 0, zh - SCREW_HEAD_H)))
        out = one if out is None else out.union(one)
    for sx in (-1, 1):                                     # 2 x M2 x 6 through each battery guard, from +Y
        for (x, z) in GUARD_SCREWS:
            w = cq.Workplane("XZ").center(sx * x, z)
            out = out.union(w.circle(SCREW_PILOT_R).extrude(6.0).translate((0, 5.75, 0))) \
                .union(w.circle(SCREW_HEAD_D / 2).extrude(SCREW_HEAD_H).translate((0, 5.75 + SCREW_HEAD_H, 0)))
    return out


def electronics():
    coil = box(0, 0, BASE_FLOOR, COIL[0], COIL[1], COIL[2]).edges("|Z").fillet(4)
    pcb = cq.Workplane("XY").ellipse(PCB_A, PCB_B).extrude(PCB_T).translate((0, 0, Z_PCB))
    for (x, y) in SCREWS:                                  # notches for the base screw bosses (r 2.4 + 0.5)
        pcb = pcb.cut(cq.Workplane("XY").center(x, y).circle(2.9).extrude(20))
    # component envelope: everything within 2 mm of the edge stays lower (the base wall), U.FL plug on top
    comps = cq.Workplane("XY").ellipse(PCB_A - 2.0, PCB_B - 2.0).extrude(PARTS_H).translate((0, 0, Z_PCB + PCB_T))
    ufl = box(UFL[0], UFL[1], Z_PCB + PCB_T + 2.4, 3.2, 3.2, UFL[2])
    for (x, y) in SCREWS:                                  # no parts beside the bosses (gen_pcb.py placement)
        comps = comps.cut(cq.Workplane("XY").center(x, y).circle(3.4).extrude(20))
    parts_env = comps.union(ufl)
    batt = box(*BATT_POS, *BATT)
    led = box(0, 0, 63.5, 8.0, 6.0, 1.0).union(box(0, 0, 64.5, 1.6, 1.5, 0.6))   # break-off LED tab on the post
    return dict(coil=coil, pcb=pcb, parts=parts_env, battery=batt, servo=servo_body(), led=led)


def mold():
    """Skin mold: two outer halves split on Y = 0 plus a core plug (3D-print in resin for a
    smooth skin). Fill the outer mold dome-down, lower the core in, and the excess leaves through
    the vent holes over the base ring."""
    cavity = pebble(0).intersect(slab(Z_SKIN, 100))
    blk = box(0, 0, Z_SKIN, 2 * A + 12, 2 * B + 12, H_CYL + H_DOME - Z_SKIN + 6)
    outer = blk.cut(cavity)
    keys = [cq.Workplane("XY").sphere(1.9).translate((sx * (A + 3), 0, z)) for sx in (-1, 1) for z in (20, 50)]
    a, b = outer.intersect(half_y(+1)), outer.intersect(half_y(-1))
    for k in keys:
        c = k.val().Center()
        a, b = a.union(k), b.cut(cq.Workplane("XY").sphere(2.1).translate((c.x, c.y, c.z)))   # 0.2 play
    core = pebble(SKIN, foot=False).intersect(slab(Z_SKIN, 100)) \
        .cut(pebble(SKIN).intersect(slab(*BEAD_Z)).cut(pebble(SKIN + BEAD_D)))
    core = core.cut(pebble(SKIN + 4, foot=False))         # hollow, open at the lid: less resin
    lid = box(0, 0, Z_SKIN - 4, 2 * A + 12, 2 * B + 12, 4)
    # 4 tapered pins centre the core: they set the 2 mm wall and clamp the halves in line
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (A + 1.5), sy * (B + 1.0)
            lid = lid.union(cq.Workplane("XY").center(x, y).circle(2.5).workplane(offset=6).circle(2.0).loft()
                            .translate((0, 0, Z_SKIN)))
            hole = cq.Workplane("XY").center(x, y).circle(2.7).workplane(offset=6.5).circle(2.16).loft() \
                .translate((0, 0, Z_SKIN))
            a, b = a.cut(hole), b.cut(hole)
    for i in range(8):
        t = 2 * math.pi * (i + 0.5) / 8
        lid = lid.cut(cq.Workplane("XY").center((A - SKIN / 2) * math.cos(t), (B - SKIN / 2) * math.sin(t))
                      .circle(1.6).extrude(5).translate((0, 0, Z_SKIN - 4.5)))
    # the hollow must be open through the lid, or the printer seals liquid resin inside
    drain = cq.Workplane("XY").ellipse(A - SKIN - 4, B - SKIN - 4).extrude(Z_SKIN + 5)
    return a, b, core.union(lid).cut(drain)


def all_parts(lift=0.0):
    p = dict(skin=skin(), base=base(), chassis=chassis(), guard_a=guard(-1), guard_b=guard(1),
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
    for name in ("skin", "base", "chassis", "guard_a", "guard_b", "plate_pos", "plate_neg", "cam"):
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
