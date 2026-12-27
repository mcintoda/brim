"""Layout helpers for the v3 boards. Coordinates: mm from the board's top-left corner, seen from the FRONT.

Board      places the schematic's parts, draws hand copper, zones and vias
Router     finishes the signal nets: 0.1 mm grid, 45-degree steps only, never turns more than 45 degrees and never joins an
           existing track at less than 90, so there are no acute joints. Nets that collide are ripped up and re-routed
           with a rising price on the contested spots.
"""
import heapq  # noqa: F401
import math
import os

import numba as nb
import numpy as np
import pcbnew
import shapely
from scipy.ndimage import distance_transform_cdt
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import sch

OX, OY = 100.0, 50.0
KLIB = "/usr/share/kicad/footprints"
PLIB = os.path.join(sch.HW, "kicad", "BathMonitor.pretty")
F, I1, I2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
mm = pcbnew.FromMM


def P(x, y):
    return pcbnew.VECTOR2I(mm(float(OX + x)), mm(float(OY + y)))


def xy(p):
    return p.x / 1e6 - OX, p.y / 1e6 - OY


def poly_of(ps):
    out = []
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        out.append(Polygon([xy(o.CPoint(k)) for k in range(o.PointCount())],
                           [[xy(ps.Hole(i, h).CPoint(k)) for k in range(ps.Hole(i, h).PointCount())] for h in range(ps.HoleCount(i))]).buffer(0))
    return unary_union(out)


class Board:
    def __init__(self, name, layers, thickness):
        self.name, self.path = name, os.path.join(sch.V3, "kicad", name + ".kicad_pcb")
        self.b = pcbnew.NewBoard(self.path); self.b.SetCopperLayerCount(layers)
        self.b.GetDesignSettings().SetBoardThickness(mm(thickness)); self.fps = {}
        self.cu = [F, I1, I2, B][:4] if layers == 4 else [F, B]

    def net(self, n):
        x = self.b.FindNet(n)
        if x is None or not n:
            x = pcbnew.NETINFO_ITEM(self.b, n); self.b.Add(x)
        return x

    def outline(self, pts):
        for a, c in zip(pts, pts[1:] + pts[:1]):
            s = pcbnew.PCB_SHAPE(self.b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(P(*a)); s.SetEnd(P(*c))
            s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); self.b.Add(s)
        self.edge = Polygon(pts)

    def place(self, ref, x, y, rot=0, back=False):
        p = next(p for p in sch.PARTS if p["ref"] == ref); lib, n = p["fp"].split(":")
        f = pcbnew.FootprintLoad(PLIB if lib == "BathMonitor" else os.path.join(KLIB, lib + ".pretty"), n); assert f, p["fp"]
        f.SetReference(ref); f.SetValue(p["value"]); f.SetFPIDAsString(p["fp"])
        self.b.Add(f); f.SetOrientationDegrees(rot); f.SetPosition(P(x, y))
        if back:
            f.Flip(f.GetPosition(), True)
        for q in f.Pads():
            v = p["nets"].get(q.GetNumber())
            if v is None and ref == "U3" and q.GetNumber() == "7":
                v = "GND"                                 # M117Z thermal pad: no pin on KiCad's symbol
            if v:
                q.SetNet(self.net(v))
        f.Value().SetVisible(False); self.fps[ref] = f
        return f

    def hole(self, x, y, d, ref):
        f = pcbnew.FOOTPRINT(self.b); f.SetReference(ref); f.Reference().SetVisible(False); f.Value().SetVisible(False)
        h = pcbnew.PAD(f); h.SetAttribute(pcbnew.PAD_ATTRIB_NPTH); h.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
        h.SetSize(pcbnew.VECTOR2I(mm(d), mm(d))); h.SetDrillSize(pcbnew.VECTOR2I(mm(d), mm(d))); h.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
        f.Add(h); f.SetAttributes(pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM); self.b.Add(f); f.SetPosition(P(x, y))

    def pad(self, ref, num):
        return xy(next(p for p in self.fps[ref].Pads() if p.GetNumber() == str(num)).GetPosition())

    def track(self, n, pts, w=0.2, lay=B):
        for a, c in zip(pts, pts[1:]):
            if math.dist(a, c) > 1e-6:
                t = pcbnew.PCB_TRACK(self.b); t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetLayer(lay); t.SetWidth(mm(w)); t.SetNet(self.net(n)); self.b.Add(t)

    def via(self, n, *pts, d=0.6, drill=0.3):
        for q in pts:
            v = pcbnew.PCB_VIA(self.b); v.SetPosition(P(*q)); v.SetWidth(mm(d)); v.SetDrill(mm(drill)); v.SetNet(self.net(n)); self.b.Add(v)

    def zone(self, n, lay, pts, prio=0, clr=0.2, min_w=0.2, hatch=None):
        z = pcbnew.ZONE(self.b); z.SetLayer(lay); z.SetNet(self.net(n)); o = z.Outline(); o.NewOutline()
        for x, y in pts:
            o.Append(mm(OX + x), mm(OY + y))
        z.SetLocalClearance(mm(clr)); z.SetMinThickness(mm(min_w)); z.SetAssignedPriority(prio)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); z.SetThermalReliefGap(mm(0.3)); z.SetThermalReliefSpokeWidth(mm(0.6))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        if hatch:
            z.SetFillMode(pcbnew.ZONE_FILL_MODE_HATCH_PATTERN); z.SetHatchThickness(mm(hatch[0])); z.SetHatchGap(mm(hatch[1]))
        self.b.Add(z)
        return z

    def keepout(self, pts):
        z = pcbnew.ZONE(self.b); z.SetIsRuleArea(True); z.SetDoNotAllowCopperPour(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False); ls = pcbnew.LSET(); [ls.AddLayer(x) for x in self.cu]; z.SetLayerSet(ls)
        o = z.Outline(); o.NewOutline(); [o.Append(mm(OX + x), mm(OY + y)) for x, y in pts]; self.b.Add(z)

    def text(self, s, x, y, h=1.0, back=False, rot=0):
        t = pcbnew.PCB_TEXT(self.b); t.SetText(s); t.SetLayer(pcbnew.B_SilkS if back else pcbnew.F_SilkS); t.SetMirrored(back)
        t.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h))); t.SetTextThickness(mm(max(0.12, h * 0.15))); t.SetPosition(P(x, y)); t.SetTextAngleDegrees(rot); self.b.Add(t)

    def save(self):
        self.b.Save(self.path); self.b = pcbnew.LoadBoard(self.path); self.fps = {f.GetReference(): f for f in self.b.GetFootprints()}
        pcbnew.ZONE_FILLER(self.b).Fill(self.b.Zones()); self.b.Save(self.path)

    def shapes(self, zones=()):
        """(net, layer, polygon, is_hole_or_edge) of the copper on the board; zones: also these nets' zone outlines"""
        out = []
        for f in self.b.GetFootprints():
            for p in f.Pads():
                for l in self.cu:
                    if p.IsOnLayer(l) or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                        ps = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(ps, l, 0, mm(0.005)); g = poly_of(ps)
                        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                            out.append(("", l, Point(*xy(p.GetPosition())).buffer(p.GetDrillSize().x / 2e6 + 0.1)))
                        elif not g.is_empty:
                            out.append((p.GetNetname() or f"nc.{f.GetReference()}.{p.GetNumber()}", l, g))
        for t in self.b.GetTracks():
            if t.GetClass() == "PCB_VIA":
                out += [(t.GetNetname(), l, Point(*xy(t.GetPosition())).buffer(t.GetWidth() / 2e6)) for l in self.cu]
            else:
                out.append((t.GetNetname(), t.GetLayer(), LineString([xy(t.GetStart()), xy(t.GetEnd())]).buffer(t.GetWidth() / 2e6)))
        for z in self.b.Zones():
            if z.GetNetname() in zones and not z.GetIsRuleArea():
                out.append((z.GetNetname(), z.GetLayer(), poly_of(z.Outline())))
        return out


D8 = np.array([(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)], dtype=np.int64)
RES = 0.1


@nb.njit(cache=True)
def _search(cost, vcost, goal, start, lcost, via_price, h):
    """A* over (layer, i, j, heading). cost <0 = blocked. goal[l,i,j] = bitmask of headings that may arrive (bit 8 = by via).
    h[i,j] = lower bound of the cost still to go."""
    nl, nx, ny = cost.shape
    N = nl * nx * ny * 9
    dist = np.full(N, np.inf); prev = np.full(N, -1, np.int64)
    heap = [(0.0, 0.0, 0)]; heap.pop()
    for k in range(start.shape[0]):
        s = ((start[k, 0] * nx + start[k, 1]) * ny + start[k, 2]) * 9 + 8
        dist[s] = 0; heapq.heappush(heap, (0.0, 0.0, s))
    while heap:
        f, g, s = heapq.heappop(heap)
        if g > dist[s] + 1e-6:
            continue
        d = s % 9; c = s // 9; j = c % ny; i = (c // ny) % nx; l = c // ny // nx
        if goal[l, i, j] >> d & 1 and prev[s] >= 0:
            out = [s]
            while prev[out[-1]] >= 0:
                out.append(prev[out[-1]])
            return out
        for e in range(8):
            t = abs(d - e) if d < 8 else 0
            t = min(t, 8 - t)
            if t > 1:
                continue
            a, b = i + D8[e, 0], j + D8[e, 1]
            if a < 0 or b < 0 or a >= nx or b >= ny or cost[l, a, b] < 0:
                continue
            if goal[l, a, b] and not goal[l, a, b] >> e & 1:
                continue
            step = (1.4142 if e % 2 else 1.0) * cost[l, a, b] * lcost[l] + 0.6 * t
            ns = ((l * nx + a) * ny + b) * 9 + e; ng = g + step
            if ng < dist[ns] - 1e-6:
                dist[ns] = ng; prev[ns] = s
                heapq.heappush(heap, (ng + h[a, b], ng, ns))
        if vcost[i, j] >= 0:
            for m in range(nl):
                if m != l and cost[m, i, j] >= 0:
                    ns = ((m * nx + i) * ny + j) * 9 + 8; ng = g + via_price * vcost[i, j]
                    if ng < dist[ns] - 1e-6:
                        dist[ns] = ng; prev[ns] = s; heapq.heappush(heap, (ng + h[i, j], ng, ns))
    return [-1]


class Router:
    def __init__(self, bd, layers, widths, clr=0.15, edge=0.5, via_d=0.6, hub_zones=(), no_via=None, no_track=None, lcost=None, via_price=25.0):
        """widths {net: mm}; others 0.2. hub_zones: nets whose zone outline counts as copper. no_via / no_track[layer]: polygons."""
        self.bd, self.layers, self.widths, self.clr, self.via_d, self.via_price = bd, layers, widths, clr + 0.01, via_d, via_price
        self.lcost = np.array(lcost or [1.0] * len(layers))
        x0, y0, x1, y1 = bd.edge.bounds
        self.nx, self.ny = int(round((x1 - x0) / RES)) + 1, int(round((y1 - y0) / RES)) + 1
        self.X, self.Y = np.meshgrid(np.arange(self.nx) * RES, np.arange(self.ny) * RES, indexing="ij")
        self.cls = sorted({0.2, *widths.values()})
        self.shapes = bd.shapes(hub_zones)
        inner = {w: self.inside(bd.edge.buffer(-(edge + w / 2))) for w in self.cls + [via_d]}
        self.ok = {}
        ban = lambda g: self.inside(g) if g is not None else np.zeros((self.nx, self.ny), bool)
        self.free = {(w, k): inner[w] & ~ban((no_track or {}).get(l)) for w in self.cls for k, l in enumerate(layers)}
        solder = unary_union([poly_of(p.GetEffectivePolygon()) for f in bd.b.GetFootprints() for p in f.Pads() if not f.GetReference().startswith("E")])
        self.vfree = inner[via_d] & ~ban(no_via) & ~self.inside(solder.buffer(via_d / 2 + 0.1))   # no vias in solder pads
        self.static = [(n, l, g) for n, l, g in self.shapes]

    def inside(self, g):
        """grid mask of the points inside g, part by part and only within each part's bounding box"""
        out = np.zeros((self.nx, self.ny), bool)
        for q in getattr(g, "geoms", [g]):
            if q.is_empty:
                continue
            x0, y0, x1, y1 = q.bounds
            i0, i1 = max(0, int(x0 / RES)), min(self.nx, int(x1 / RES) + 2); j0, j1 = max(0, int(y0 / RES)), min(self.ny, int(y1 / RES) + 2)
            if i0 < i1 and j0 < j1:
                shapely.prepare(q); out[i0:i1, j0:j1] |= shapely.contains_xy(q, self.X[i0:i1, j0:j1], self.Y[i0:i1, j0:j1])
        return out

    def blocked(self, net, r, lay):
        gs = [g.buffer(r + self.clr) for n, l, g in self.static if n != net and l == lay]
        return self.inside(unary_union(gs)) if gs else np.zeros((self.nx, self.ny), bool)

    def ij(self, p):
        return int(round(p[0] / RES)), int(round(p[1] / RES))

    def snap(self, p, n, k):
        """the grid point inside the pad, nearest its centre, where a track end keeps clear of the neighbors"""
        c = xy(p.GetPosition()); i, j = self.ij(c); w = self.widths.get(n, 0.2)
        if (n, k) not in self.ok:
            self.ok[n, k] = self.free[w, k] & ~self.blocked(n, w / 2, self.layers[k])
        ps = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(ps, self.layers[k], 0, mm(0.005)); g = poly_of(ps)
        q = [(math.dist((a * RES, b * RES), c), a, b) for a in range(max(0, i - 4), i + 5) for b in range(max(0, j - 4), j + 5)
             if a < self.nx and b < self.ny and self.ok[n, k][a, b] and g.contains(Point(a * RES, b * RES))]
        return min(q)[1:] if q else (i, j)

    def run(self, nets, skip_groups=None, rounds=30, log=print):
        """nets: names to finish. skip_groups {net: [(ref, pad), ...]}: terminals already joined by hand copper."""
        skip_groups = skip_groups or {}
        T = {}
        for n in nets:
            joined = {tuple(map(str, q)) for q in skip_groups.get(n, ())}
            terms, hub = [], []
            for f in self.bd.b.GetFootprints():
                for p in f.Pads():
                    if p.GetNetname() == n and p.GetNumber():
                        ls = [k for k, l in enumerate(self.layers) if p.IsOnLayer(l)]
                        c = [(k, *self.snap(p, n, k)) for k in ls]
                        if c:
                            (hub if (f.GetReference(), p.GetNumber()) in joined else terms).append(c)
            T[n] = ([c for h in hub for c in h], terms)
        W = {n: self.widths.get(n, 0.2) for n in nets}
        S = {}
        for n in nets:                                    # static maps
            S[n] = ([self.free[W[n], k] & ~self.blocked(n, W[n] / 2, l) for k, l in enumerate(self.layers)],
                    self.vfree & ~np.any([self.blocked(n, self.via_d / 2, l) for l in self.bd.cu], axis=0))
            for c in [c for t in T[n][1] for c in t] + T[n][0]:
                S[n][0][c[0]][c[1], c[2]] = True
        shape = (len(self.layers), self.nx, self.ny)
        hist = np.zeros(shape, np.float32); routes = {}
        lastconf = None

        def grown(n, r):                                  # copper of a routed net grown so a track / via centre of radius r must stay out
            g = [np.zeros((self.nx, self.ny), bool) for _ in self.layers]
            segs, vias = routes[n]
            for k in range(len(self.layers)):
                q = [LineString([(a[0] * RES, a[1] * RES), (b[0] * RES, b[1] * RES)]).buffer(W[n] / 2 + r + self.clr - 1e-6) for l, a, b in segs if l == k]
                q += [Point(v[0] * RES, v[1] * RES).buffer(self.via_d / 2 + r + self.clr - 1e-6) for v in vias]
                if q:
                    g[k] = self.inside(unary_union(q))
            return g

        G = {}
        todo = list(nets); pres = 1.0
        for it in range(rounds):
            for n in todo:
                routes.pop(n, None); [G.pop(k, None) for k in list(G) if k[0] == n]
                others = [m for m in routes]
                occ = np.zeros(shape, np.float32); vocc = np.zeros(shape[1:], np.float32)
                for m in others:
                    for r, tgt in ((W[n] / 2, "t"), (self.via_d / 2, "v")):
                        if (m, r) not in G:
                            G[m, r] = grown(m, r)
                    for k in range(shape[0]):
                        occ[k] += G[m, W[n] / 2][k]; vocc += G[m, self.via_d / 2][k]
                cost = np.where(np.array(S[n][0]), 1 + pres * occ + hist, -1).astype(np.float32)
                vc = np.where(S[n][1], 1 + pres * 0.3 * vocc + hist.sum(0) * 0.1, -1).astype(np.float32)
                routes[n] = self.route_net(n, T[n], cost, vc, log)
            conf = set(); where = []
            for n in nets:
                for m in nets:
                    if n < m:
                        r = W[n] / 2
                        if (m, r) not in G:
                            G[m, r] = grown(m, r)
                        for k in range(shape[0]):
                            own = np.zeros((self.nx, self.ny), bool)
                            for l, a, b in routes[n][0]:
                                if l == k:
                                    s = max(abs(a[0] - b[0]), abs(a[1] - b[1]))
                                    own[np.linspace(a[0], b[0], s + 1).round().astype(int), np.linspace(a[1], b[1], s + 1).round().astype(int)] = True
                            hit = own & G[m, r][k]
                            for v in routes[n][1]:        # vias against the other net
                                key = (m, self.via_d / 2)
                                if key not in G:
                                    G[key] = grown(m, self.via_d / 2)
                                hit[v] |= G[key][k][v]
                            if hit.any():
                                conf |= {n, m}; w_ = np.argwhere(hit); where.append((n, m, k, *(w_.min(0) * RES).round(1).tolist(), *(w_.max(0) * RES).round(1).tolist())); hist[k] += hit * 2.0
            if it > 5:
                log(f"  round {it + 1}: {where}")
            if not conf:
                log(f"routed {len(nets)} nets in {it + 1} rounds"); break
            pres = min(pres * 1.6, 150.0); lastconf = conf
            todo = [n for n in nets if n in conf or it % 3 == 2]; k = it % max(1, len(todo)); todo = todo[k:] + todo[:k]
        else:
            log("NOT ROUTED, still colliding: " + ", ".join(sorted(lastconf)))
        for n, (segs, vias) in routes.items():
            for l, a, b in segs:
                self.bd.track(n, [(a[0] * RES, a[1] * RES), (b[0] * RES, b[1] * RES)], W[n], self.layers[l])
            self.bd.via(n, *[(v[0] * RES, v[1] * RES) for v in vias], d=self.via_d)
        return routes

    def route_net(self, n, T, cost, vc, log):
        hub, terms = T
        terms = list(terms)
        if hub:
            tree = {c: set() for c in hub}
        else:
            tree = {c: set() for c in terms.pop(0)}
        segs, vias = [], []
        cen = lambda c: np.array(c[0][1:])
        while terms:
            pts = np.array([c[1:] for c in tree])
            terms.sort(key=lambda t: np.abs(pts - cen(t)).max(1).min())
            t = terms.pop(0)
            if any(c in tree for c in t):                 # an earlier track already runs through this pad
                for c in t:
                    tree.setdefault(c, set())
                continue
            goal = np.zeros(cost.shape, np.int64)
            for c, br in tree.items():
                m = 0
                for d in range(8):
                    if all(min((d + 4 - b) % 8, (b - d - 4) % 8) >= 2 for b in br):
                        m |= 1 << d
                goal[c] = m | (256 if (c[1], c[2]) in {tuple(v) for v in vias} or vc[c[1], c[2]] >= 0 else 0) | 1 << 9   # bit 9: marks the tree
            near = np.ones(cost.shape[1:], bool)
            for c in tree:
                near[c[1], c[2]] = False
            h = distance_transform_cdt(near, metric="chessboard") * float(self.lcost.min())
            r = _search(cost, vc, goal, np.array(t, dtype=np.int64), self.lcost, self.via_price, h)
            if r[0] == -1:
                log(f"  no way through for {n}"); return segs, vias
            path = []
            for s in r:
                c = s // 9; path.append((c // self.ny // self.nx, (c // self.ny) % self.nx, c % self.ny))
            for a, b in zip(path, path[1:]):
                tree.setdefault(a, set()); tree.setdefault(b, set())
                if a[0] != b[0]:
                    vias.append((a[1], a[2]))
                else:
                    d = [tuple(q) for q in D8.tolist()].index((b[1] - a[1], b[2] - a[2]))
                    tree[a].add(d); tree[b].add((d + 4) % 8)
            for c in t:
                tree.setdefault(c, set())
            i = 0                                         # merge straight runs
            while i < len(path) - 1:
                if path[i][0] != path[i + 1][0]:
                    i += 1; continue
                d = (path[i + 1][1] - path[i][1], path[i + 1][2] - path[i][2]); j = i + 1
                while j < len(path) - 1 and path[j][0] == path[j + 1][0] and (path[j + 1][1] - path[j][1], path[j + 1][2] - path[j][2]) == d:
                    j += 1
                segs.append((path[i][0], path[i][1:], path[j][1:])); i = j
        return segs, sorted(set(vias))


def stitch(bd, n, spots, lay_need, d=0.6, clr=0.2, hole_gap=0.25, near=None, limit=10 ** 6):
    """Vias of net n at the given spots, wherever they clear all other copper and every hole; returns how many."""
    sh = bd.shapes(); bad = {l: unary_union([g for m, k, g in sh if k == l and m != n]) for l in bd.cu}
    pads = unary_union([g for m, k, g in sh if m == n and k in (F, B) for _ in [0]] or [Point(-99, -99)])
    holes = [(xy(t.GetPosition()), t.GetDrill() / 2e6) for t in bd.b.GetTracks() if t.GetClass() == "PCB_VIA"]
    made = 0
    fpads = unary_union([poly_of(p.GetEffectivePolygon()) for f in bd.b.GetFootprints() for p in f.Pads() if not f.GetReference().startswith("E")])
    for q in spots:
        if made >= limit:
            break
        p = Point(*q)
        if not bd.edge.buffer(-0.5 - d / 2).contains(p) or fpads.distance(p) < d / 2 + 0.1:
            continue
        if any(not bad[l].is_empty and bad[l].distance(p) < d / 2 + clr for l in bd.cu):
            continue
        if any(math.dist(q, h) < r + 0.15 + hole_gap + 0.2 for h, r in holes):
            continue
        if near is not None and not near(p):
            continue
        bd.via(n, q, d=d); holes.append((q, 0.15)); made += 1
    return made


def finish_copper(bd):
    """round off copper notches under 90 degrees where a track meets a pad (hardware/tools/fill_notches.py)"""
    import subprocess
    import sys
    r = subprocess.run([sys.executable, os.path.join(sch.HW, "tools", "fill_notches.py"), bd.path], capture_output=True, text=True)
    print((r.stdout + r.stderr[-800:]).strip())


def label_parts(bd, h=0.8, hide=()):
    """put every reference beside its part, clear of pads, other labels, silkscreen and the board edge; hide what finds no room"""
    taken = {F: [], B: []}
    for f in bd.b.GetFootprints():
        for p in f.Pads():
            for l in (F, B):
                if p.IsOnLayer(l) and not f.GetReference().startswith("E"):
                    ps = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(ps, l, mm(0.15), mm(0.02)); taken[l].append(poly_of(ps))
        for g in f.GraphicalItems():
            if g.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                q = g.GetBoundingBox(); taken[F if g.GetLayer() == pcbnew.F_SilkS else B].append(box(*xy(q.GetOrigin()), *xy(q.GetEnd())).buffer(0.1))
    for g in bd.b.GetDrawings():
        if g.GetClass() == "PCB_TEXT":
            q = g.GetBoundingBox(); taken[F if g.GetLayer() == pcbnew.F_SilkS else B].append(box(*xy(q.GetOrigin()), *xy(q.GetEnd())).buffer(0.1))
    hidden = []
    for f in sorted(bd.b.GetFootprints(), key=lambda f: -f.GetArea()):
        t, ref = f.Reference(), f.GetReference(); lay = B if f.IsFlipped() else F
        if ref.startswith(("E", "#", "H")) or ref in hide:
            t.SetVisible(False); continue
        q = f.GetBoundingBox(False, False); x0, y0 = xy(q.GetOrigin()); x1, y1 = xy(q.GetEnd()); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        w = len(ref) * h * 0.95; t.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h))); t.SetTextThickness(mm(0.12)); done = False
        spots = [(cx + dx, y0 - h / 2 - g, 0) for g in (0.2, 0.6, 1.2) for dx in (0, -1, 1, -2, 2)] + [(cx + dx, y1 + h / 2 + g, 0) for g in (0.2, 0.6, 1.2) for dx in (0, -1, 1, -2, 2)] + \
                [(x0 - w / 2 - g, cy + dy, 0) for g in (0.2, 0.7) for dy in (0, -1, 1)] + [(x1 + w / 2 + g, cy + dy, 0) for g in (0.2, 0.7) for dy in (0, -1, 1)] + \
                [(x0 - h / 2 - g, cy + dy, 90) for g in (0.2, 0.7) for dy in (0, -1, 1)] + [(x1 + h / 2 + g, cy + dy, 90) for g in (0.2, 0.7) for dy in (0, -1, 1)]
        for x, y, rot in spots:
            g = box(x - w / 2, y - h / 2 - 0.05, x + w / 2, y + h / 2 + 0.05) if not rot else box(x - h / 2 - 0.05, y - w / 2, x + h / 2 + 0.05, y + w / 2)
            if bd.edge.buffer(-0.3).contains(g) and not any(g.intersects(o) for o in taken[lay]):
                t.SetVisible(True); t.SetPosition(P(x, y)); t.SetTextAngleDegrees(rot - f.GetOrientationDegrees()); t.SetKeepUpright(True); taken[lay].append(g); done = True; break
        if not done:
            t.SetVisible(False); hidden.append(ref)
    print("part labels with no room (hidden):", hidden or "none")
