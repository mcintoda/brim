#!/usr/bin/env python3
"""3-D electrostatic model of the level electrodes, built from the real board file (v2 of the pad model).

The 2-D model (electrode_sim.py) solves one vertical slice through the pads. It predicted 0.9 pF dry per pad
(1.5 pF for PAD1), but board A1 read 3.6-6.4 pF on the FDC1004. This model adds what the slice left out:

  * every copper feature from bath_monitor.kicad_pcb: pads, the L1 side strips and the L2 hatch of the driven
    shield (hatch drawn as it is fabricated), GND pours, every track and via. Each pad net includes the copper
    linked to it at the measurement frequency: its touch net through the 1k (TOUCHn) and its FDC1004 input
    through the 0R (FDC_CINn). All other nets (I2C, 3V3, VBAT, the TMP117 lines down the band...) are AC ground.
  * the pads' ends and the board edges (3-D field), the module can, and optionally the battery behind the band,
    the enclosure wall and water.
  * the electrical state during an FDC1004 measurement: measured pad at 1 V, shield driven (SHLD1 follows the
    measured input), the other FDC1004 inputs grounded or driven (option), the touch-only pads (2-4) floating with
    the ESP32-S3 pin capacitance to ground (the touch FSM is stopped: its pins are high impedance, otherwise the
    1k would short the measured pad and the FDC1004 would not read at all).
  * lumped capacitances the field model can't see: the ESP32-S3 touch-pin capacitance on every pad net (fitted to
    the A1 readings) and the FDC1004 input (0: TI calibrates its own parasitics out at production).

Method: finite-volume Laplace on a non-uniform grid. Each conductor is one unknown, so one solve per conductor
gives the full Maxwell capacitance matrix of the geometry; every measurement state (driven / floating / grounded
neighbors, pin capacitances) is then evaluated from that matrix without re-solving. Water is a conductor at the
device ground behind the wall (tap water conducts at 25 kHz; an upper bound on the wet change, as in 2-D).

    python3 hardware/tools/electrode_sim3d.py            # all 9 cases at h = 0.25 mm (~9 min each on 4 cores)
    python3 hardware/tools/electrode_sim3d.py --h 0.5    # quick, coarse
Writes docs/img/electrode3d_dry.png and hardware/logs/electrode_sim3d_h<h>.json (Maxwell matrices per case;
`--report <h>` re-prints the tables from it without solving; hardware/logs is not committed).
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import scipy.sparse as sp
from matplotlib.path import Path

sys.path.insert(0, os.path.dirname(__file__))
from sexp import parse  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
PCB = os.path.join(ROOT, "hardware", "kicad", "bath_monitor.kicad_pcb")
IMG = os.path.join(ROOT, "docs", "img")
LOGS = os.path.join(ROOT, "hardware", "logs")


def out_path(h):
    return os.path.join(LOGS, f"electrode_sim3d_h{h:g}.json")
PF_PER_UNIT = 8.854e-12 * 1e-3 * 1e12        # grid conductances are eps_r * mm -> pF

# stackup JLC04101H-7628, 1.0 mm: L1 / 0.21 prepreg / L2 / 0.47 core / L3 / 0.21 prepreg / L4 (z = 0 at L1)
Z_LAYER = {"F.Cu": 0.0, "In1.Cu": -0.21, "In2.Cu": -0.68, "B.Cu": -0.89}
ER_PREPREG, ER_CORE = 4.4, 4.6
BOARD = (100.0, 138.0, 50.0, 149.8)          # Edge.Cuts bounding box (rectangle)
PAD1_BOTTOM_Y = 149.0                        # level 0 = bottom edge of PAD1 (KiCad y grows downwards)

# conductors (each one unknown). Nets not listed are AC ground.
COND = {
    "SHIELD": ["SHIELD", "FDC_SHLD", "SHIELD_DRV"],
    "PAD1": ["PAD1", "TOUCH1", "FDC_CIN1"],
    "PAD2": ["PAD2", "TOUCH2"],
    "PAD3": ["PAD3", "TOUCH3"],
    "PAD4": ["PAD4", "TOUCH4"],
    "PAD5": ["PAD5", "TOUCH5", "FDC_CIN2"],
    "PAD6": ["PAD6", "TOUCH6", "FDC_CIN3"],
    "REF": ["PAD_REF", "TOUCH7", "FDC_CIN4"],
}
NAMES = list(COND)
NET2C = {n: i + 1 for i, c in enumerate(NAMES) for n in COND[c]}   # 0 = ground
FDC_PADS = ["PAD1", "PAD5", "PAD6", "REF"]                         # CIN1..CIN4
TOUCH_ONLY = ["PAD2", "PAD3", "PAD4"]

# board A1, open board on the bench, battery wired but not behind the band (docs/bring-up-log.md)
A1_DRY = {"PAD1": 6.37, "PAD5": 3.58, "PAD6": 3.75, "REF": 4.24}


# ---------------------------------------------------------------- board geometry
def kids(x, name):
    return [e for e in x if isinstance(e, list) and e and e[0] == name]


def one(x, name):
    k = kids(x, name)
    return k[0] if k else None


def load_board():
    b = parse(open(PCB).read())
    nets = {int(n[1]): n[2] for n in kids(b, "net")}
    g = {"rects": [], "polys": [], "hatch": [], "segs": [], "vias": [], "module": None}
    for fp in kids(b, "footprint"):
        at = one(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        rot = float(at[3]) if len(at) > 3 else 0.0
        ref = next((e[2] for e in fp if isinstance(e, list) and e and e[0] == "property" and e[1] == "Reference"), "")
        if fp[1].startswith("ESP32-S3-MINI-1"):
            g["module"] = (fx, fy)
        for p in kids(fp, "pad"):
            pat, size = one(p, "at"), one(p, "size")
            px, py = float(pat[1]), float(pat[2])
            w, h = float(size[1]), float(size[2])
            prot = (float(pat[3]) if len(pat) > 3 else 0.0)
            t = np.radians(-rot)                       # KiCad: positive angles are counter-clockwise on screen
            cx = fx + px * np.cos(t) - py * np.sin(t)
            cy = fy + px * np.sin(t) + py * np.cos(t)
            if round((prot) / 90) % 2:
                w, h = h, w
            net = (one(p, "net") or [0, 0, ""])[2]
            layers = [str(l) for l in one(p, "layers")[1:]]
            for lay in Z_LAYER:
                if lay in layers or "*.Cu" in layers:
                    g["rects"].append((lay, cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2, net, ref))
    for z in kids(b, "zone"):
        net = (one(z, "net_name") or [0, ""])[1]
        lay = one(z, "layer")[1] if one(z, "layer") else one(z, "layers")[1]
        fill = one(z, "fill") or []
        mode = one(fill, "mode") if isinstance(fill, list) else None
        if mode and mode[1] == "hatch":
            outline = [(float(p[1]), float(p[2])) for p in kids(one(one(z, "polygon"), "pts"), "xy")]
            g["hatch"].append((lay, outline, net, float(one(fill, "hatch_thickness")[1]),
                               float(one(fill, "hatch_gap")[1])))
            continue
        for f in kids(z, "filled_polygon"):
            pts = [(float(p[1]), float(p[2])) for p in kids(one(f, "pts"), "xy")]
            g["polys"].append((one(f, "layer")[1] if one(f, "layer") else lay, pts, net))
    for s in kids(b, "segment"):
        st, en = one(s, "start"), one(s, "end")
        g["segs"].append((one(s, "layer")[1], float(st[1]), float(st[2]), float(en[1]), float(en[2]),
                          float(one(s, "width")[1]), nets[int(one(s, "net")[1])]))
    for v in kids(b, "via"):
        at = one(v, "at")
        g["vias"].append((float(at[1]), float(at[2]), float(one(v, "size")[1]), nets[int(one(v, "net")[1])]))
    return g


# ---------------------------------------------------------------- grid
def graded(a, b, h, n_out, ratio=1.35, margin=25.0):
    """Uniform h on [a, b], then cells growing by `ratio` outwards to `margin` beyond each side."""
    core = list(np.arange(a, b + h / 2, h))
    lo, hi, d = [], [], h
    x = a
    while x > a - margin:
        d *= ratio; x -= d; lo.append(x)
    x, d = b, h
    while x < b + margin:
        d *= ratio; x += d; hi.append(x)
    return np.array(sorted(lo) + core + hi)


def z_axis(h, wall):
    pts = set()
    for lo, hi, d in ((-0.89, -0.68, 0.07), (-0.68, -0.21, 0.12), (-0.21, 0.0, 0.07)):
        pts.update(np.round(np.linspace(lo, hi, int(round((hi - lo) / d)) + 1), 4))
    if wall:
        pts.update(np.round(np.linspace(0.0, wall, max(3, int(round(wall / 0.15))) + 1), 4))
        top = wall
    else:
        top = 0.0
    z, d = top, 0.07
    while z < 25:
        d = min(d * 1.3, 3.0); z += d; pts.add(round(z, 4))
    z, d = -0.89, 0.07
    while z > -25:
        d = min(d * 1.3, 3.0); z -= d; pts.add(round(z, 4))
    return np.array(sorted(pts))


# ---------------------------------------------------------------- model
class Case:
    def __init__(self, geo, h=0.25, wall=None, battery=False, level=None, boundary="ground", pad_tracks=True):
        """wall = (thickness mm, eps_r) in front of L1; level = water height above PAD1's bottom (None = dry)."""
        self.geo, self.wall, self.battery, self.level, self.boundary = geo, wall, battery, level, boundary
        self.pad_tracks = pad_tracks                 # False: drop the pad nets' tracks (what the pads alone give)
        if abs(1.0 / h - round(1.0 / h)) > 1e-6:
            print(f"    warning: h = {h} mm does not divide 1 mm, so pad edges miss grid lines. At 0.35 mm this moved "
                  "readings by up to 1.4 pF; use 0.5, 0.25 or 0.2 (0.25 and 0.2 agree within 0.11 pF)")
        x0, x1, y0, y1 = BOARD
        self.x = graded(x0 - 1.0, x1 + 1.0, h, 0)
        self.y = graded(y0 - 1.0, y1 + 1.0, h, 0)
        self.z = z_axis(h, wall[0] if wall else None)
        self.h = h

    def zi(self, z):
        return int(np.argmin(abs(self.z - z)))

    def build(self):
        x, y, z = self.x, self.y, self.z
        nx, ny, nz = len(x), len(y), len(z)
        cid = np.full((nx, ny, nz), -1, dtype=np.int16)          # -1 free, 0 ground, k conductor k
        X, Y = np.meshgrid(x, y, indexing="ij")
        XY = np.column_stack([X.ravel(), Y.ravel()])

        def paint(lay_z, mask2d, c):
            k = self.zi(lay_z)
            sl = cid[:, :, k]
            sl[mask2d & (sl != 0 if c != 0 else True)] = c if c != 0 else 0
            # a conductor overrides ground only where both land on the same node: rare, keep the conductor
            if c != 0:
                sl[mask2d] = c

        def code(net):
            return NET2C.get(net, 0) if net else None

        g = self.geo
        # ground pours first, then shield, then tracks / pads / vias (conductors win where they overlap)
        for lay, pts, net in g["polys"]:
            c = code(net)
            if c is None:
                continue
            m = Path(pts).contains_points(XY).reshape(nx, ny)
            if c == 0:
                k = self.zi(Z_LAYER[lay]); cid[:, :, k][m] = np.where(cid[:, :, k][m] > 0, cid[:, :, k][m], 0)
            else:
                paint(Z_LAYER[lay], m, c)
        for lay, outline, net, th, gap in g["hatch"]:
            m = Path(outline).contains_points(XY).reshape(nx, ny)
            ox, oy = min(p[0] for p in outline), min(p[1] for p in outline)
            pitch = th + gap
            hx = ((X - ox) % pitch) < max(th, self.h * 0.999)   # a hatch line is at least one grid line wide
            hy = ((Y - oy) % pitch) < max(th, self.h * 0.999)
            paint(Z_LAYER[lay], m & (hx | hy), code(net))
        for lay, xa, ya, xb, yb, w, net in g["segs"]:
            c = code(net)
            if not self.pad_tracks and c and c > 1:   # a pad net's lane (keep the shield and the ground lanes)
                continue
            L = np.hypot(xb - xa, yb - ya)
            n = max(2, int(L / (self.h / 3)) + 1)
            px, py = np.linspace(xa, xb, n), np.linspace(ya, yb, n)
            ii = np.clip(np.searchsorted(x, px), 1, nx - 1); ii -= (px - x[ii - 1]) < (x[ii] - px)
            jj = np.clip(np.searchsorted(y, py), 1, ny - 1); jj -= (py - y[jj - 1]) < (y[jj] - py)
            k = self.zi(Z_LAYER[lay])
            cid[ii, jj, k] = c
            if w > 1.5 * self.h:   # wide tracks: fill their width too
                for dx in np.arange(-w / 2, w / 2 + 1e-9, self.h / 2):
                    t = np.array([-(yb - ya), xb - xa]) / max(L, 1e-9)
                    qx, qy = px + dx * t[0], py + dx * t[1]
                    i2 = np.clip(np.searchsorted(x, qx), 0, nx - 1); j2 = np.clip(np.searchsorted(y, qy), 0, ny - 1)
                    cid[i2, j2, k] = c
        for lay, xa, xb, ya, yb, net, ref in g["rects"]:
            c = code(net)
            if c is None:
                continue
            m = (X >= xa - 1e-9) & (X <= xb + 1e-9) & (Y >= ya - 1e-9) & (Y <= yb + 1e-9)
            if not m.any():   # smaller than a cell: the nearest node
                m = np.zeros_like(m); m[np.argmin(abs(x - (xa + xb) / 2)), np.argmin(abs(y - (ya + yb) / 2))] = True
            k = self.zi(Z_LAYER[lay])
            if c == 0:
                cid[:, :, k][m & (cid[:, :, k] <= 0)] = 0
            else:
                cid[:, :, k][m] = c
        k_top, k_bot = self.zi(0.0), self.zi(-0.89)
        for vx, vy, size, net in g["vias"]:
            c = code(net)
            i, j = np.argmin(abs(x - vx)), np.argmin(abs(y - vy))
            cid[i, j, k_bot:k_top + 1] = c
        # module shield can (GND), 15.4 x 20.5 x 2.4 mm behind B.Cu
        if g["module"]:
            mx, my = g["module"]
            m = (abs(X - mx) <= 7.7) & (abs(Y - my) <= 10.25)
            kk = (z <= -0.89 - 0.1) & (z >= -0.89 - 2.5)
            sel = cid[:, :, kk]; sel[m] = 0; cid[:, :, kk] = sel
        # battery behind the electrode band (AC ground), front face 0.6 mm behind B.Cu
        if self.battery:
            m = (abs(X - 119.0) <= 12.75) & (Y >= 100.0) & (Y <= 136.0)
            kk = (z <= -0.89 - 0.6) & (z >= -0.89 - 4.9)
            sel = cid[:, :, kk]; sel[m] = 0; cid[:, :, kk] = sel
        # water behind the wall below the level (conductor at device ground)
        if self.level is not None and self.wall:
            yw = PAD1_BOTTOM_Y - self.level
            kk = z >= self.wall[0] + 1e-6
            m = Y >= yw
            sel = cid[:, :, kk]; sel[m] = 0; cid[:, :, kk] = sel
        if self.boundary == "ground":
            cid[0, :, :] = cid[-1, :, :] = 0
            cid[:, 0, :] = cid[:, -1, :] = 0
            cid[:, :, 0] = cid[:, :, -1] = 0
        self.cid = cid

        # cell permittivity
        xc, yc, zc = (x[1:] + x[:-1]) / 2, (y[1:] + y[:-1]) / 2, (z[1:] + z[:-1]) / 2
        E = np.ones((nx - 1, ny - 1, nz - 1))
        inb = ((xc[:, None] > BOARD[0]) & (xc[:, None] < BOARD[1]) & (yc[None, :] > BOARD[2]) &
               (yc[None, :] < BOARD[3]))
        for lo, hi, er in ((-0.21, 0.0, ER_PREPREG), (-0.68, -0.21, ER_CORE), (-0.89, -0.68, ER_PREPREG)):
            kk = (zc > lo) & (zc < hi)
            E[:, :, kk] = np.where(inb[:, :, None], er, 1.0)
        if self.wall:
            kk = (zc > 0) & (zc < self.wall[0])
            E[:, :, kk] = self.wall[1]
        self.E = E
        return self

    def laplacian(self):
        x, y, z, E = self.x, self.y, self.z, self.E
        nx, ny, nz = len(x), len(y), len(z)
        dx, dy, dz = np.diff(x), np.diff(y), np.diff(z)
        Ep = np.pad(E, 1)                         # zero permittivity outside the domain
        dxp, dyp, dzp = np.pad(dx, 1), np.pad(dy, 1), np.pad(dz, 1)
        idx = np.arange(nx * ny * nz).reshape(nx, ny, nz)
        rows, cols, vals = [], [], []
        # x-edges: (i,j,k)-(i+1,j,k), cells (i, j-1..j, k-1..k)
        A = sum(Ep[1:-1, a:a + ny, b:b + nz] * (dyp[a:a + ny] / 2)[None, :, None] * (dzp[b:b + nz] / 2)[None, None, :]
                for a in (0, 1) for b in (0, 1))
        gx = A / dx[:, None, None]
        rows.append(idx[:-1].ravel()); cols.append(idx[1:].ravel()); vals.append(gx.ravel())
        A = sum(Ep[a:a + nx, 1:-1, b:b + nz] * (dxp[a:a + nx] / 2)[:, None, None] * (dzp[b:b + nz] / 2)[None, None, :]
                for a in (0, 1) for b in (0, 1))
        gy = A / dy[None, :, None]
        rows.append(idx[:, :-1].ravel()); cols.append(idx[:, 1:].ravel()); vals.append(gy.ravel())
        A = sum(Ep[a:a + nx, b:b + ny, 1:-1] * (dxp[a:a + nx] / 2)[:, None, None] * (dyp[b:b + ny] / 2)[None, :, None]
                for a in (0, 1) for b in (0, 1))
        gz = A / dz[None, None, :]
        rows.append(idx[:, :, :-1].ravel()); cols.append(idx[:, :, 1:].ravel()); vals.append(gz.ravel())
        r, c, v = np.concatenate(rows), np.concatenate(cols), np.concatenate(vals)
        N = nx * ny * nz
        off = sp.coo_matrix((-v, (r, c)), shape=(N, N))
        off = off + off.T
        diag = -np.asarray(off.sum(axis=1)).ravel()
        return (off + sp.diags(diag)).tocsr()

    def maxwell(self, tol=1e-9, log=print):
        """Maxwell capacitance matrix [pF] of the conductors in NAMES (ground is the reference)."""
        import pyamg
        t0 = time.time()
        A = self.laplacian()
        cid = self.cid.ravel()
        free = np.flatnonzero(cid < 0)
        nc = len(NAMES)
        # collapse each conductor's nodes: Kcc[a,b] = sum of A over a's rows and b's columns, Kfc likewise
        Cm = sp.csr_matrix((np.ones(np.count_nonzero(cid > 0)), (np.flatnonzero(cid > 0), cid[cid > 0] - 1)),
                           shape=(len(cid), nc))
        Kff = A[free][:, free].tocsr()
        Kfc = (A[free] @ Cm).toarray()
        Kcc = (Cm.T @ A @ Cm).toarray()
        log(f"    grid {len(self.x)} x {len(self.y)} x {len(self.z)} = {len(cid) / 1e6:.2f} M nodes, "
            f"{len(free) / 1e6:.2f} M free, assembled in {time.time() - t0:.0f} s")
        ml = pyamg.smoothed_aggregation_solver(Kff, symmetry="symmetric", max_coarse=500)
        X = np.zeros((len(free), nc))
        for k in range(nc):
            res = []
            X[:, k] = ml.solve(-Kfc[:, k], tol=tol, accel="cg", maxiter=400, residuals=res)
            if res[-1] / res[0] > 1e-6:
                log(f"    warning: {NAMES[k]} solve reached only {res[-1] / res[0]:.1e}")
        C = Kcc + Kfc.T @ X
        log(f"    {nc} solves done in {time.time() - t0:.0f} s")
        C = (C + C.T) / 2 * PF_PER_UNIT
        return C


# ---------------------------------------------------------------- measurement states
def fdc_reading(C, pad, c_esp, others="ground", alpha=1.0, c_fdc=0.0):
    """What the FDC1004 reads on `pad` (single-ended, CAPDAC on, SHLD1 = shield, driven at alpha x the input).
    others: the other three FDC inputs 'ground' or 'driven'. Touch-only pads float with c_esp to ground."""
    ix = {n: i for i, n in enumerate(NAMES)}
    V = np.full(len(NAMES), np.nan)
    V[ix[pad]] = 1.0
    V[ix["SHIELD"]] = alpha
    for p in FDC_PADS:
        if p != pad:
            V[ix[p]] = 0.0 if others == "ground" else alpha
    fl = [ix[p] for p in TOUCH_ONLY]
    kn = [i for i in range(len(NAMES)) if i not in fl]
    Cff = C[np.ix_(fl, fl)] + np.eye(len(fl)) * c_esp
    V[fl] = np.linalg.solve(Cff, -C[np.ix_(fl, kn)] @ V[kn])
    return float(C[ix[pad]] @ V) + c_esp + c_fdc


def fit_c_esp(C, others):
    """Least-squares ESP32-S3 pin capacitance (shared by all pad nets) against the A1 readings."""
    geo = {p: fdc_reading(C, p, 0.0, others) for p in A1_DRY}
    # reading is linear in c_esp only for the measured net; the floating pads move a little: iterate
    c = 0.0
    for _ in range(20):
        r = {p: fdc_reading(C, p, c, others) for p in A1_DRY}
        c = max(0.0, c + float(np.mean([A1_DRY[p] - r[p] for p in A1_DRY])))
    r = {p: fdc_reading(C, p, c, others) for p in A1_DRY}
    return c, geo, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--h", type=float, default=0.25, help="in-plane grid step over the board, mm")
    ap.add_argument("--cases", default="all",
                    help="comma list: bench,bench_open,bench_pads,pp_dry,pp_pad1,pp_wet,pp_full,encl_dry,encl_wet")
    a = ap.parse_args()
    geo = load_board()
    cases = {
        "bench": dict(),                                                  # as A1 was measured
        "bench_open": dict(boundary="open"),                             # far boundary insulating (sensitivity)
        "bench_pads": dict(pad_tracks=False),                            # pads without their lanes
        "pp_dry": dict(wall=(1.0, 2.2)),                                 # bench test: board on a 1 mm PP box
        "pp_pad1": dict(wall=(1.0, 2.2), level=12.0),                    # water over PAD1 only
        "pp_wet": dict(wall=(1.0, 2.2), level=60.0),                     # water over PAD1..PAD6
        "pp_full": dict(wall=(1.0, 2.2), level=75.0),                    # REF under water too
        "encl_dry": dict(wall=(1.2, 2.9), battery=True),                 # in the case, PC wall, battery behind
        "encl_wet": dict(wall=(1.2, 2.9), battery=True, level=60.0),
    }
    want = list(cases) if a.cases == "all" else a.cases.split(",")
    OUT = out_path(a.h)
    res = {"h_mm": a.h, "names": NAMES, "maxwell_pF": {}}
    if os.path.exists(OUT):
        res["maxwell_pF"].update(json.load(open(OUT)).get("maxwell_pF", {}))
    for name in want:
        print(f"case {name}: {cases[name]}")
        C = Case(geo, h=a.h, **cases[name]).build().maxwell()
        res["maxwell_pF"][name] = C.tolist()
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump(res, open(OUT, "w"), indent=1)
    report(res)


def report(res):
    M = {k: np.array(v) for k, v in res["maxwell_pF"].items()}
    out = {}
    if "bench" in M:
        C = M["bench"]
        print("\nSelf capacitance of each conductor to ground (all others grounded), bench [pF]:",
              {n: round(C[i, i], 2) for i, n in enumerate(NAMES)})
        for others in ("ground", "driven"):
            c, geo_only, r = fit_c_esp(C, others)
            out[others] = (c, geo_only, r)
            print(f"\nFDC1004 reading, bench, other FDC inputs {others}:  fitted ESP32-S3 pin capacitance {c:.2f} pF")
            print(f"  {'pad':5s} {'field only':>10s} {'+ pins':>8s} {'A1':>6s} {'error':>7s}")
            for p in A1_DRY:
                print(f"  {p:5s} {geo_only[p]:10.2f} {r[p]:8.2f} {A1_DRY[p]:6.2f} {r[p] - A1_DRY[p]:+7.2f}")
            rms = np.sqrt(np.mean([(r[p] - A1_DRY[p]) ** 2 for p in A1_DRY]))
            print(f"  rms error {rms:.2f} pF")
    best = min(out, key=lambda k: np.mean([(out[k][2][p] - A1_DRY[p]) ** 2 for p in A1_DRY])) if out else "ground"
    c_esp = out[best][0] if out else 2.0
    if "bench_pads" in M and "bench" in M:
        print("\nField-only reading split, bench (other FDC inputs %s): pad copper alone / its lane and links [pF]:" % best)
        for p in A1_DRY:
            a_, b_ = fdc_reading(M["bench_pads"], p, 0.0, best), fdc_reading(M["bench"], p, 0.0, best)
            print(f"  {p:5s} pad {a_:5.2f}  lane {b_ - a_:5.2f}  total {b_:5.2f}")
    if "bench_open" in M and "bench" in M:
        print("\nFar boundary insulating instead of grounded (field-only reading, other FDC inputs %s):" % best,
              {p: round(fdc_reading(M["bench_open"], p, c_esp, best) - fdc_reading(M["bench"], p, c_esp, best), 2)
               for p in A1_DRY}, "pF difference")
    for dry, wet, label in (("pp_dry", "pp_wet", "bench test, 1.0 mm PP wall, water to 60 mm"),
                            ("pp_dry", "pp_pad1", "bench test, 1.0 mm PP wall, water to 12 mm (PAD1 only)"),
                            ("pp_dry", "pp_full", "bench test, 1.0 mm PP wall, water to 75 mm (REF covered too)"),
                            ("encl_dry", "encl_wet", "enclosure, 1.2 mm PC wall + battery, water to 60 mm")):
        if dry in M and wet in M:
            print(f"\n{label} (other FDC inputs {best}, ESP pin {c_esp:.2f} pF):")
            for p in FDC_PADS:
                d0, d1 = fdc_reading(M[dry], p, c_esp, best), fdc_reading(M[wet], p, c_esp, best)
                print(f"  {p:5s} dry {d0:6.2f}  wet {d1:6.2f}  change {d1 - d0:+6.2f} pF")
    if "pp_dry" in M and "pp_wet" in M:
        d = {p: fdc_reading(M["pp_wet"], p, c_esp, best) - fdc_reading(M["pp_dry"], p, c_esp, best) for p in FDC_PADS}
        line = f"\nFirmware constants (fdclevel.c): g5 = dPAD5/dPAD1 = {d['PAD5'] / d['PAD1']:.2f}, " \
               f"g6 = {d['PAD6'] / d['PAD1']:.2f}"
        if "pp_full" in M:
            r = fdc_reading(M["pp_full"], "REF", c_esp, best) - fdc_reading(M["pp_dry"], "REF", c_esp, best)
            line += f", REF full-wet / PAD1 = {r / d['PAD1']:.2f}"
        print(line)
    if out:
        plot(out, best)


def plot(out, best):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pads = list(A1_DRY)
    xs = np.arange(len(pads))
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    ax.bar(xs - 0.3, [{"PAD1": 1.5}.get(p, 0.9 if p != "REF" else 0.6) for p in pads], 0.2, label="2-D model (v1)",
           color="#bbb")
    ax.bar(xs - 0.1, [out[best][1][p] for p in pads], 0.2, label="3-D model, field only", color="#9ab")
    ax.bar(xs + 0.1, [out[best][2][p] for p in pads], 0.2, label=f"3-D + pins ({out[best][0]:.1f} pF fitted)",
           color="#468")
    ax.bar(xs + 0.3, [A1_DRY[p] for p in pads], 0.2, label="board A1, measured", color="#d84")
    ax.set_xticks(xs, pads)
    ax.set_ylabel("FDC1004 reading, dry [pF]")
    ax.set_title(f"Dry pad capacitance: models vs board A1 (other FDC inputs {best})", fontsize=10)
    ax.legend(fontsize=8, frameon=False, ncol=2)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    os.makedirs(IMG, exist_ok=True)
    fig.savefig(os.path.join(IMG, "electrode3d_dry.png"), dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--report":
        report(json.load(open(out_path(float(sys.argv[2]) if len(sys.argv) > 2 else 0.25))))
    else:
        main()
