#!/usr/bin/env python3
"""Redraw the thin tracks as clean paths: straight runs and 45 degree bends only, branches square, no fragments.

Each net's copper on one layer is taken as a set of terminals (pads, vias, wide tracks) that its thin tracks join. Those tracks are
replaced by a new tree over the same terminals, found on a 0.05 mm grid (0.025 where that fails) with the cost of length + bends. Everything else on the
board (other nets, vias, pads, tracks of 0.25 mm and wider) stays where it is and is an obstacle. A group with no clean path keeps
its old tracks and is listed. Groups that are already clean are left alone. Run DRC afterwards.
    redraw45.py board.kicad_pcb [most passes]   (stops when nothing loose is left)
"""
import collections
import heapq
import math
import sys
import time

import numba
import numpy as np
import pcbnew
import shapely
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

import acid_traps

CLR, EDGE, WIDE = 0.151, 0.505, 0.245
LAYERS = (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
DIRS = np.array([(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)])
BEND = 0.4            # mm of length that one 45 degree bend costs
KEEPOUTS = {}         # {layer: shapely geometry} the caller may add


@numba.njit(cache=True)
def search(blocked, cost, smask, tmask, dx, dy, bend):
    """Dijkstra over (cell, direction). smask / tmask: allowed outgoing directions at start / target cells (bits). -> cells"""
    h, w = blocked.shape
    dist = np.full((h, w, 8), np.inf, dtype=np.float64)   # float32 can loop on rounding
    prev = np.full((h, w, 8), -1, dtype=np.int32)
    q = [(0.0, 0, 0, 0)]
    q.pop()
    for y in range(h):
        for x in range(w):
            if smask[y, x]:
                for d in range(8):
                    if smask[y, x] >> d & 1:
                        dist[y, x, d] = 0
                        heapq.heappush(q, (0.0, y, x, d))
    while q:
        c, y, x, d = heapq.heappop(q)
        if c > dist[y, x, d] + 1e-5:
            continue
        if tmask[y, x] >> ((d + 4) % 8) & 1 and prev[y, x, d] >= 0:
            out = [(y, x)]
            while prev[y, x, d] >= 0:
                p = prev[y, x, d]
                y, x, d = p // 8 // w, p // 8 % w, p % 8
                out.append((y, x))
            return out[::-1]
        ny, nx = y + dy[d], x + dx[d]
        if not (0 <= ny < h and 0 <= nx < w) or blocked[ny, nx]:
            continue
        step = (1.41421356 if d % 2 else 1.0) * cost[ny, nx]
        for t in (-1, 0, 1):
            nd = (d + t) % 8
            nc = c + step + (bend if t else 0.0)
            if nc < dist[ny, nx, nd] - 1e-5:
                dist[ny, nx, nd] = nc
                prev[ny, nx, nd] = (y * w + x) * 8 + d
                heapq.heappush(q, (nc, ny, nx, nd))
    return [(-1, -1)]


def xy(p):
    return p.x / 1e6, p.y / 1e6


def seg(t):
    return xy(t.GetStart()), xy(t.GetEnd())


def track_geom(t):
    a, b = seg(t)
    return (LineString([a, b]) if a != b else Point(a)).buffer(t.GetWidth() / 2e6, 16)


def pad_geom(p, layer):
    s = pcbnew.SHAPE_POLY_SET()
    p.TransformShapeToPolygon(s, layer, 0, 2000)
    return unary_union(acid_traps.sps_to_shapely(s))


def ang(u, v):
    k = (u[0] * v[0] + u[1] * v[1]) / math.hypot(*u) / math.hypot(*v)
    return math.degrees(math.acos(max(-1, min(1, k))))


def allowed(rays, limit=89):
    return sum(1 << d for d in range(8) if all(ang(DIRS[d], r) >= limit for r in rays))


def is_clean(ts, term):
    """octilinear, no fragments, no acute joint, no free end"""
    S = [(*seg(t), t.GetWidth()) for t in ts]
    if not S:
        return False
    for a, b, _ in S:
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        if math.hypot(dx, dy) < 0.12 or min(dx, dy, abs(dx - dy)) > 0.002:
            return False
    for i, (a, b, _) in enumerate(S):
        for p, f in ((a, b), (b, a)):
            if not any(t[0].distance(Point(p)) < 0.01 for t in term) and \
               not any(i != j and LineString([q, r]).distance(Point(p)) < 0.02 for j, (q, r, _) in enumerate(S)):
                return False
            for j, (q, r, _) in enumerate(S):
                if i != j and LineString([q, r]).distance(Point(p)) < 0.02:
                    for o in (q, r):
                        if math.dist(o, p) > 0.02 and ang((f[0] - p[0], f[1] - p[1]), (o[0] - p[0], o[1] - p[1])) < 89:
                            return False
    return True


def drop_vias(B):
    """delete vias that join nothing: copper of their net on one layer only, and no pour on that net"""
    pours = {z.GetNetname() for z in B.b.Zones() if not z.GetIsRuleArea() and z.GetZoneName() != "gapfill"}
    n = 0
    for v in [t for t in B.b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() not in pours]:
        g = Point(xy(v.GetPosition())).buffer(v.GetWidth() / 2e6)
        on = {t.GetLayer() for t in B.tracks if t.GetNetname() == v.GetNetname() and track_geom(t).intersects(g)}
        on |= {l for l, na, pg, _ in B.pads if na == v.GetNetname() and pg.intersects(g)}
        if len(on) < 2:
            B.vias = [x for x in B.vias if x[2] != xy(v.GetPosition())]
            B.b.Delete(v); n += 1
    return n


class Board:
    def __init__(self, path):
        self.b = b = pcbnew.LoadBoard(path)
        self.pads, self.vias = [], []
        for f in b.GetFootprints():
            for p in f.Pads():
                for l in LAYERS:
                    if p.IsOnLayer(l):
                        self.pads.append((l, p.GetNetname(), pad_geom(p, l), f"{f.GetReference()}.{p.GetNumber()}"))
        self.tracks = []
        for t in b.GetTracks():
            if t.GetClass() == "PCB_VIA":
                self.vias.append((t.GetNetname(), Point(xy(t.GetPosition())).buffer(t.GetWidth() / 2e6, 16), xy(t.GetPosition())))
            else:
                self.tracks.append(t)
        s = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(s)
        self.inside = unary_union(acid_traps.sps_to_shapely(s))
        self.keep = {l: [] for l in LAYERS}
        for z in b.Zones():
            if z.GetIsRuleArea():
                for l in LAYERS:
                    if z.IsOnLayer(l):
                        self.keep[l].append(unary_union(acid_traps.sps_to_shapely(z.Outline())))

    def groups(self):
        by = collections.defaultdict(list)
        for t in self.tracks:
            if t.GetWidth() / 1e6 < WIDE:
                by[t.GetNetname(), t.GetLayer()].append(t)
        for z in self.b.Zones():                # pads / vias that only a gap fill joins need a track as well
            for l in LAYERS:
                if z.GetZoneName() == "gapfill" and z.IsOnLayer(l):
                    by[z.GetNetname(), l]
        for (n, l), ts in by.items():
            term = [(g, "pad", None) for la, na, g, _ in self.pads if la == l and na == n]
            term += [(g, "via", c) for na, g, c in self.vias if na == n]
            term += [(track_geom(t), "wide", seg(t)) for t in self.tracks if t.GetNetname() == n and t.GetLayer() == l and t.GetWidth() / 1e6 >= WIDE]
            geo = [track_geom(t) for t in ts]
            patch = [unary_union(acid_traps.sps_to_shapely(z.GetFilledPolysList(l))) for z in self.b.Zones()
                     if z.GetZoneName() == "gapfill" and z.GetNetname() == n and z.IsOnLayer(l)]
            nodes = geo + [x[0] for x in term] + [g for g in patch if not g.is_empty]     # a gap fill may be the only link
            up = list(range(len(nodes)))

            def find(i):
                while up[i] != i:
                    up[i] = up[up[i]]; i = up[i]
                return i
            tree = shapely.STRtree(nodes)
            for i, j in zip(*tree.query(nodes, predicate="intersects")):
                up[find(i)] = find(j)
            comp = collections.defaultdict(lambda: ([], []))
            for i in range(len(ts) + len(term)):
                comp[find(i)][i >= len(ts)].append(i)
            for a, c in comp.values():
                if a or len(clusters([term[i - len(ts)] for i in c])) > 1:
                    yield n, l, [ts[i] for i in a], [term[i - len(ts)] for i in c]


def clusters(term):
    """terminals that already touch one another count as one"""
    out = []
    for t in term:
        hit = [c for c in out if any(t[0].intersects(o[0]) for o in c)]
        new = [t] + [o for c in hit for o in c]
        out = [c for c in out if c not in hit] + [new]
    return out


def route(B, n, l, old, term, w, margin, G):
    gone = {id(t) for t in old}
    terms = unary_union([t[0] for t in term])
    allg = unary_union([terms] + [track_geom(t) for t in old])
    x0, y0, x1, y1 = allg.bounds
    x0, y0 = math.floor((x0 - margin) / G) * G, math.floor((y0 - margin) / G) * G
    W, H = int((x1 + margin - x0) / G) + 1, int((y1 + margin - y0) / G) + 1
    win = box(x0, y0, x0 + W * G, y0 + H * G).buffer(1)
    X, Y = np.meshgrid(x0 + np.arange(W) * G, y0 + np.arange(H) * G)
    foreign = [g for la, na, g, _ in B.pads if la == l and na != n] + [g for na, g, _ in B.vias if na != n]
    foreign += [track_geom(t) for t in B.tracks if t.GetLayer() == l and t.GetNetname() != n]
    foreign = [g for g in foreign if g.intersects(win)]
    bad = unary_union([g.buffer(CLR + w / 2, 16) for g in foreign] + [k.buffer(w / 2) for k in B.keep[l]] +
                      ([KEEPOUTS[l]] if l in KEEPOUTS else []))
    shapely.prepare(bad)
    blocked = shapely.contains_xy(bad, X, Y) | ~shapely.contains_xy(B.inside.buffer(-EDGE - w / 2), X, Y)
    # same-net copper that is not part of this group: stay clear of it as well (no hairline gaps, no new loops)
    own = [g for la, na, g, _ in B.pads if la == l and na == n] + [g for na, g, _ in B.vias if na == n]
    own += [track_geom(t) for t in B.tracks if t.GetLayer() == l and t.GetNetname() == n and id(t) not in gone]
    own = [g for g in own if g.intersects(win) and not g.within(terms.buffer(0.01))]
    if own:
        blocked |= shapely.contains_xy(unary_union([g.buffer(CLR + w / 2, 16) for g in own]), X, Y)
    cl = clusters(term)
    cost = np.ones((H, W), np.float32)
    cost[shapely.contains_xy(terms.buffer(w / 2 + CLR), X, Y)] = 2.5
    paths, rays = [], [[] for _ in cl]         # rays: (point, direction) leaving each cluster

    def mask(k):
        m = np.zeros((H, W), np.uint8)
        pads = unary_union([g for g, kind, _ in cl[k] if kind == "pad"] or [Point(0, 0)])
        for g, kind, info in cl[k]:
            if kind == "via":
                core = Point(info).buffer(0.72 * G)
            elif kind == "pad":
                a, b, c, d = g.bounds
                core = g.buffer(-min(w / 2, 0.35 * min(c - a, d - b)))
            else:
                core = g.buffer(-w / 2)
            sel = shapely.contains_xy(core, X, Y) & ~blocked
            m[sel] = 255
            wide = [(g2, o) for g2, k2, o in cl[k] if k2 == "wide"]
            near = np.zeros_like(sel)
            for q, _ in rays[k]:
                near |= sel & (np.hypot(X - q[0], Y - q[1]) < 0.3)
            for g2, _ in wide:
                near |= sel & shapely.contains_xy(g2.difference(pads), X, Y)
            for iy, ix in zip(*np.nonzero(near)):
                p = (X[iy, ix], Y[iy, ix])
                r = [d for q, d in rays[k] if math.dist(p, q) < 0.3]
                for g2, o2 in wide:
                    if g2.distance(Point(p)) < 1e-6 and not pads.contains(Point(p)):
                        r += [(o[0] - p[0], o[1] - p[1]) for o in o2 if math.dist(o, p) > max(0.15, 0.05 * math.dist(*o2))]
                m[iy, ix] = allowed(r, 85)
        return m

    done, todo = [0], set(range(1, len(cl)))
    if not todo:
        return None
    while todo:
        s = np.zeros((H, W), np.uint8)
        for k in done:
            s |= mask(k)
        c2 = cost.copy()
        for p in paths:
            ln = LineString(p)
            c2[shapely.contains_xy(ln.buffer(w + CLR), X, Y)] = 4
            for a, b in zip(p, p[1:]):
                L = math.dist(a, b); k = int(round(max(abs(a[0] - b[0]), abs(a[1] - b[1])) / G))
                v = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
                bits = allowed([v, (-v[0], -v[1])])
                for i in range(1, k):
                    q = (a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k)
                    if min(math.dist(q, a), math.dist(q, b)) >= 0.2:
                        s[int(round((q[1] - y0) / G)), int(round((q[0] - x0) / G))] |= bits
        t, which = np.zeros((H, W), np.uint8), np.full((H, W), -1)
        for k in todo:
            m = mask(k); t |= m; which[m > 0] = k
        cells = search(blocked, c2, s, t, DIRS[:, 0], DIRS[:, 1], BEND / G)
        if cells[0][0] < 0:
            return None
        pts = [(X[c], Y[c]) for c in cells]
        path = [pts[0]] + [p for a, p, c in zip(pts, pts[1:], pts[2:]) if abs((p[0] - a[0]) * (c[1] - p[1]) - (p[1] - a[1]) * (c[0] - p[0])) > 1e-9] + [pts[-1]]
        k = which[cells[-1]]
        rays[k].append((path[-1], (path[-2][0] - path[-1][0], path[-2][1] - path[-1][1])))
        for j in done:
            if any(g.distance(Point(path[0])) < 1e-6 for g, _, _ in cl[j]):
                rays[j].append((path[0], (path[1][0] - path[0][0], path[1][1] - path[0][1])))
        paths.append(path); done.append(k); todo.discard(k)
    return paths


def redraw(path, passes=8, verbose=True):
    B = Board(path)
    t0 = time.time()
    for ps in range(passes):
        n_new, kept, skip = 0, [], 0
        gs = sorted(B.groups(), key=lambda g: sum(t.GetLength() for t in g[2]))
        for z in list(B.b.Zones()):            # gap fills belong to the old shapes; close_gaps.py makes new ones
            if z.GetZoneName() == "gapfill":
                B.b.Delete(z)
        dead = 0
        for n, l, old, term in gs:
            name = f"{n}@{B.b.GetLayerName(l)}"
            if len(clusters(term)) < 2:
                for t in old:                  # joins nothing on this layer: a leftover stub
                    B.tracks.remove(t); B.b.Delete(t)
                dead += 1; continue
            solid = unary_union([track_geom(t) for t in old] + [t[0] for t in term])
            if is_clean(old, term) and solid.geom_type == "Polygon":      # in several pieces: only a gap fill joined them
                skip += 1; continue
            res, t1 = None, time.time()
            for g, w, margin in ((0.05, 0.2, 1.5), (0.05, 0.2, 5.0), (0.025, 0.2, 1.5), (0.05, 0.15, 1.5), (0.025, 0.15, 2.5)):
                res = route(B, n, l, old, term, w, margin, g)
                if res:
                    break
            if verbose and time.time() - t1 > 4:
                print(f"  {name}: {time.time() - t1:.0f} s, {'ok' if res else 'no path'}", flush=True)
            if not res:
                kept.append(name); continue
            net = B.b.FindNet(n)
            for t in old:
                B.tracks.remove(t); B.b.Delete(t)
            for p in res:
                for a, c in zip(p, p[1:]):
                    t = pcbnew.PCB_TRACK(B.b)
                    t.SetStart(pcbnew.VECTOR2I(*(int(round(v * 1e6)) for v in a))); t.SetEnd(pcbnew.VECTOR2I(*(int(round(v * 1e6)) for v in c)))
                    t.SetWidth(int(w * 1e6)); t.SetLayer(l); t.SetNet(net); B.b.Add(t); B.tracks.append(t)
            n_new += 1
        loose = drop_vias(B)
        if verbose:
            print(f"pass {ps + 1}: {n_new} redrawn, {loose} loose vias removed, {skip} already clean, {dead} stubs removed, kept as they were: {kept or 'none'}  ({time.time() - t0:.0f} s)", flush=True)
        if ps and not loose and not dead:
            break
    pcbnew.ZONE_FILLER(B.b).Fill(B.b.Zones())
    B.b.Save(path)


if __name__ == "__main__":
    redraw(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8)
