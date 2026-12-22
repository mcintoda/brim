// Redraws the tracks of a routed board neatly (called by tidy.py; the geometry comes in and goes out as text).
// Parts and what is connected to what on each layer stay. Every group of joined tracks is lifted and drawn again:
//   - segments at multiples of 45 deg, bends of 45 deg, a minimum length between two bends
//   - out of a rectangular pad square to its side, or at 45 deg through its corner
//   - T-junctions at 90 deg; tracks leave a via or round pad at least 90 deg apart where possible
// Search: Dijkstra over (cell, direction) on a 0.025 mm grid; the result is then moved onto the exact pad and via centres
// and checked against the exact shapes.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <map>
#include <queue>
#include <set>
#include <sstream>
#include <string>
#include <tuple>
#include <vector>
using namespace std;
const double G = 0.025, CLR = 0.15, EDGE = 0.26, HOLE = 0.25, EPS = 1e-6, OWN = 0.10;
const int DX[8] = {1, 1, 0, -1, -1, -1, 0, 1}, DY[8] = {0, 1, 1, 1, 0, -1, -1, -1};
struct P { double x, y; };
P operator+(P a, P b) { return {a.x + b.x, a.y + b.y}; }
P operator-(P a, P b) { return {a.x - b.x, a.y - b.y}; }
P operator*(P a, double k) { return {a.x * k, a.y * k}; }
double dot(P a, P b) { return a.x * b.x + a.y * b.y; }
double crs(P a, P b) { return a.x * b.y - a.y * b.x; }
double len(P a) { return hypot(a.x, a.y); }
P unit(int d) { double k = d & 1 ? M_SQRT1_2 : 1; return {DX[d] * k, DY[d] * k}; }
double dps(P p, P a, P b) { P d = b - a; double L = dot(d, d), t = L < 1e-12 ? 0 : max(0., min(1., dot(p - a, d) / L)); return len(p - (a + d * t)); }
double dss(P a, P b, P c, P d) {
    double x = crs(b - a, d - c);
    if (fabs(x) > 1e-12) { double s = crs(c - a, d - c) / x, t = crs(c - a, b - a) / x; if (s >= 0 && s <= 1 && t >= 0 && t <= 1) return 0; }
    return min({dps(a, c, d), dps(b, c, d), dps(c, a, b), dps(d, a, b)});
}
struct Shape { vector<P> v; double r = 0; bool closed = false; };   // point / segment / polygon, grown by r
bool inside(const Shape &s, P p) {
    if (!s.closed) return false;
    bool in = false;
    for (size_t i = 0, j = s.v.size() - 1; i < s.v.size(); j = i++)
        if ((s.v[i].y > p.y) != (s.v[j].y > p.y) && p.x < (s.v[j].x - s.v[i].x) * (p.y - s.v[i].y) / (s.v[j].y - s.v[i].y) + s.v[i].x) in = !in;
    return in;
}
double dist(const Shape &s, P a, P b) {
    if (inside(s, a)) return -1;
    double m = 1e9; size_t n = s.v.size();
    if (n == 1) m = dps(s.v[0], a, b);
    else for (size_t i = 0; i < (s.closed ? n : n - 1); i++) m = min(m, dss(a, b, s.v[i], s.v[(i + 1) % n]));
    return m - s.r;
}
struct Term { bool loose = false; string name; int net, mask; bool rect, via; P c; double w, h; Shape s; };
struct Trk { int net, lay; P a, b; double w; };
struct Fix { int net, mask; double clr; Shape s; bool stubs = false; };        // everything that never moves
vector<Term> T; vector<Trk> K; vector<Fix> F; vector<string> netname;
double BX, BY; int NX, NY;

// a place where a track may leave a terminal or the tree
struct Port { P e; int i, j, dir; double cost; P in; int term; int seg; };   // e: exact start, (i,j): first free cell, dir: outwards (-1 any)
int gi(double x) { return (int)lround((x - BX) / G); } int gj(double y) { return (int)lround((y - BY) / G); }
P gp(int i, int j) { return {BX + i * G, BY + j * G}; }

// cells blocked by things that never move, per layer / width / margin: the net that blocks them (0 none, ANY several or no net)
const int ANY = 1 << 30;
struct Fixed { vector<int> hard, soft; };
map<tuple<int, int, int>, Fixed> fixedCache;
Fixed &fixedMap(int lay, double w, double margin) {
    auto [it, fresh] = fixedCache.try_emplace({lay, (int)lround(w * 1000), (int)lround(margin * 10000)});
    Fixed &m = it->second; if (!fresh) return m;
    m.hard.assign(NX * NY, 0); m.soft.assign(NX * NY, 0);
    auto put = [&](const Shape &s, double c, int net) {
        int id = net < 1 ? ANY : net; double g = c + w / 2 + margin, g2 = g + 0.05, x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (P p : s.v) { x0 = min(x0, p.x); x1 = max(x1, p.x); y0 = min(y0, p.y); y1 = max(y1, p.y); }
        double e = g2 + s.r + G;
        for (int j = max(0, gj(y0 - e)); j <= min(NY - 1, gj(y1 + e)); j++) for (int i = max(0, gi(x0 - e)); i <= min(NX - 1, gi(x1 + e)); i++) {
            P p = gp(i, j); double q = dist(s, p, p); if (q >= g2) continue;
            for (int *z : {&m.soft[j * NX + i], q < g - 1e-4 ? &m.hard[j * NX + i] : nullptr}) if (z) *z = !*z || *z == id ? id : ANY;
        }
    };
    for (auto &f : F) if (f.mask >> lay & 1) put(f.s, f.clr, f.net);
    for (auto &t : T) if (!t.via && !t.loose && t.mask >> lay & 1) put(t.s, CLR, t.net);
    return m;
}

struct Cluster { int net, lay; vector<int> terms; vector<Trk> old; double wmax, wmin; };

struct Router {
    int net, lay; double w; const vector<Trk> &others; const vector<int> &terms;
    int i0, j0, W, H; vector<unsigned char> base, blk; double margin; int K0; double own;
    vector<Trk> tree; map<int, vector<int>> used; vector<char> in; double total = 0; double limit = 1e9, corner = 0.12; bool push;   // push: may cross other tracks, which are then redrawn
    Router(int n, int l, double w_, const vector<Trk> &o, const vector<int> &t, double m, int k, double pad, double ow, bool push_ = false)
        : net(n), lay(l), w(w_), others(o), terms(t), margin(m), K0(k), own(ow), push(push_) {
        double x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (int q : t) { x0 = min(x0, T[q].c.x); x1 = max(x1, T[q].c.x); y0 = min(y0, T[q].c.y); y1 = max(y1, T[q].c.y); }
        i0 = max(0, gi(x0 - pad)); j0 = max(0, gj(y0 - pad)); W = min(NX, gi(x1 + pad)) - i0; H = min(NY, gj(y1 + pad)) - j0;
        base.assign(W * H, 0);
        Fixed &fx = fixedMap(lay, w, margin);
        for (int j = 0; j < H; j++) for (int i = 0; i < W; i++) {
            int c = (j + j0) * NX + i + i0, a = fx.hard[c], b = fx.soft[c];
            base[j * W + i] = (a && a != net ? 1 : 0) | (b && b != net ? 2 : 0);
        }
        for (int q = 0; q < (int)T.size(); q++) if (T[q].mask >> lay & 1) {
            if (T[q].net != net) { if (T[q].via || T[q].loose) ras(base, T[q].s, CLR); }
            else if (find(t.begin(), t.end(), q) == t.end()) ras(base, T[q].s, own, false);
        }
        for (auto &k : o) if (k.lay == lay) ras(base, cap(k), k.net == net ? own : CLR, k.net != net, k.net != net && push);
    }
    static Shape cap(const Trk &k) { Shape s; s.v = {k.a, k.b}; s.r = k.w / 2; return s; }
    void ras(vector<unsigned char> &m, const Shape &s, double c, bool soft = true, bool cross = false) {
        double g = c + w / 2 + margin, g2 = g + (soft ? 0.05 : 0), x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (P p : s.v) { x0 = min(x0, p.x); x1 = max(x1, p.x); y0 = min(y0, p.y); y1 = max(y1, p.y); }
        double e = g2 + s.r + G;
        int a = max(0, gi(x0 - e) - i0), b = min(W - 1, gi(x1 + e) - i0), c0 = max(0, gj(y0 - e) - j0), d = min(H - 1, gj(y1 + e) - j0);
        for (int j = c0; j <= d; j++) for (int i = a; i <= b; i++) {
            unsigned char &z = m[j * W + i]; if (z & 1) continue;
            P p = gp(i + i0, j + j0); double q = s.closed ? dist(s, p, p) : dps(p, s.v[0], s.v.back()) - s.r;
            if (q < g - 1e-4) z |= cross ? 4 : 1; else if (q < g2) z |= 2;
        }
    }
    bool clear(P a, P b, double ww, bool stub = true) const {   // exact check against other nets
        for (auto &f : F) if (!(f.stubs && stub) && f.mask >> lay & 1 && f.net != net && dist(f.s, a, b) < f.clr + ww / 2 - 1e-4) return false;
        for (auto &t : T) if (t.net != net && t.mask >> lay & 1 && dist(t.s, a, b) < CLR + ww / 2 - 1e-4) return false;
        if (!push) for (auto &k : others) if (k.lay == lay && k.net != net && dss(a, b, k.a, k.b) < CLR + ww / 2 + k.w / 2 - 1e-4) return false;
        return true;
    }
    void ports(int q, vector<Port> &out) {
        Term &t = T[q];
        if (!t.rect) {
            for (int d = 0; d < 8; d++) {
                double c = 0;
                for (int u : used[q]) { int k = abs(u - d); k = min(k, 8 - k); if (k < 2) c += 3; }
                out.push_back({t.c, gi(t.c.x), gj(t.c.y), d, c, t.c, q, -1});
            }
            return;
        }
        double D = w / 2 + own + margin + 0.015;
        for (int d = 0; d < 8; d += 2) {
            double half = (d % 4 == 0 ? t.w : t.h) / 2, span = (d % 4 == 0 ? t.h : t.w) / 2 - w / 2;
            int m = max(0, (int)floor(span / G + 1e-6));
            for (int o = -m; o <= m; o++) {
                P e = t.c + P{d % 4 == 0 ? 0 : o * G, d % 4 == 0 ? o * G : 0}, x = e + unit(d) * (half + D);
                out.push_back({e, gi(x.x) + 0, gj(x.y) + 0, d, 0.25 * fabs(o * G) + (o ? 0.05 : 0) + (span < -0.03 ? 0.5 : 0), t.c, q, -1});
            }
        }
        for (int d = 1; d < 8; d += 2) {
            P cor = t.c + P{DX[d] * t.w / 2, DY[d] * t.h / 2}; double k = min(t.w, t.h) / 2;
            P e = cor - P{DX[d] * k, DY[d] * k}, x = cor + unit(d) * (D + 0.01);
            int gx = gi(x.x), gy = gj(x.y);
            // the 45 deg line through the corner must hit a grid cell closely: slide y to match
            gy = gj(cor.y + DY[d] * (gp(gx, gy).x - cor.x) * DX[d]);
            out.push_back({e, gx, gy, d, corner, t.c, q, -1});
        }
    }
    void treePorts(vector<Port> &out) {
        for (int s = 0; s < (int)tree.size(); s++) {
            Trk &k = tree[s]; P d = k.b - k.a; double L = len(d); if (L < 0.25) continue;
            int dir = ((int)lround(atan2(d.y, d.x) / (M_PI / 4)) + 8) % 8; P u = unit(dir);
            double D = k.w / 2 + w / 2 + own + margin + 0.02;
            for (double q = 0.1; q < L - 0.1; q += G) {
                P e = k.a + u * q; bool hid = false;
                for (int t : terms) if (T[t].mask >> lay & 1 && dist(T[t].s, e, e) < w / 2 + 0.05) hid = true;
                if (hid) continue;
                for (int side : {2, 6}) { int dd = (dir + side) % 8; P x = e + unit(dd) * D; out.push_back({e, gi(x.x), gj(x.y), dd, 0.35, e, -1, s}); }
            }
        }
    }
    // straight link between two facing things that are too close for the grid search
    bool direct(int q, vector<Trk> &best, double &bc, int &from) {
        Term &t = T[q]; bool ok = false;
        auto tryit = [&](P a, P b, double c, int f) {
            double L = len(b - a);
            if (L > 1e-3 && L + c < bc && clear(a, b, w, false)) { bc = L + c; best = {{net, lay, a, b, w}}; from = f; ok = true; }
        };
        auto lim = [&](const Term &z, bool alongx) { return z.rect ? max(0., (alongx ? z.w : z.h) / 2 - w / 2) : z.via ? 0.05 : 0.012; };
        for (int o : terms) if (in[idx(o)]) {
            Term &z = T[o];
            for (int ax = 0; ax < 2; ax++) {               // ax 0: vertical link (shared x)
                double c1 = ax ? t.c.y : t.c.x, c2 = ax ? z.c.y : z.c.x, l1 = lim(t, !ax), l2 = lim(z, !ax);
                double lo = max(c1 - l1, c2 - l2), hi = min(c1 + l1, c2 + l2); if (lo > hi + 1e-9) continue;
                double m = max(lo, min(hi, !t.rect ? c1 : !z.rect ? c2 : fabs(c1 - c2) < 0.05 ? c1 : (lo + hi) / 2));
                if (ax) tryit({z.c.x, m}, {t.c.x, m}, 0, o); else tryit({m, z.c.y}, {m, t.c.y}, 0, o);
            }
            if (!t.rect && !z.rect && fabs(fabs(t.c.x - z.c.x) - fabs(t.c.y - z.c.y)) < 0.017) tryit(z.c, t.c, 0, o);
        }
        for (auto &k : tree) {
            P d = k.b - k.a; double L = len(d), s = dot(t.c - k.a, d) / L; if (s < 0.1 || s > L - 0.1) continue;
            P f = k.a + d * (s / L), v = f - t.c; bool ax = fabs(v.x) < 1e-3 || fabs(v.y) < 1e-3;
            if (!t.rect || ax) tryit(f, t.c, 0.35, -1);
        }
        return ok;
    }
    int idx(int q) { return find(terms.begin(), terms.end(), q) - terms.begin(); }
    bool step(double BEND) {                               // join the cheapest unconnected terminal to the tree
        vector<Port> S, E; for (int q : terms) ports(q, in[idx(q)] ? S : E);
        if (tree.size()) treePorts(S);
        blk = base;
        for (int q : terms) if (T[q].rect) ras(blk, T[q].s, own, false);
        for (auto &k : tree) ras(blk, cap(k), own, false);
        for (int q : terms) if (!T[q].rect) {              // round: only along the 8 rays from its centre
            int ci = gi(T[q].c.x) - i0, cj = gj(T[q].c.y) - j0, R = (int)ceil((T[q].w / 2 + w / 2 + 0.03) / G);
            for (int y = -R; y <= R; y++) for (int x = -R; x <= R; x++) {
                int i = ci + x, j = cj + y; if (i < 0 || j < 0 || i >= W || j >= H || x * x + y * y > R * R) continue;
                bool ray = !x || !y || abs(x) == abs(y); unsigned char &z = blk[j * W + i];
                if (!ray) z |= 1; else if (!(base[j * W + i] & 1)) z &= ~1;
            }
        }
        vector<Trk> best; double bc = 1e9; int bq = -1, bfrom = -1;
        for (int q : terms) if (!in[idx(q)]) { int f = -1; if (direct(q, best, bc, f)) { bq = q; bfrom = f; } }
        int N = W * H * 8; static thread_local vector<float> D; static thread_local vector<int> prev, touched;
        for (int n : touched) if (n < (int)D.size()) D[n] = 1e9f;
        touched.clear(); if ((int)D.size() < N) D.assign(N, 1e9f), prev.assign(N, -1);
        map<int, int> srcOf, goal; double gx0 = 1e9, gy0 = 1e9, gx1 = -1e9, gy1 = -1e9;
        auto h = [&](int c) {                              // distance still to go at least: to the box round all goals
            double x = c % W, y = c / W, dx = max({0., gx0 - x, x - gx1}), dy = max({0., gy0 - y, y - gy1});
            return (float)(G * (max(dx, dy) + (M_SQRT2 - 1) * min(dx, dy)));
        };
        typedef pair<float, int> Q; priority_queue<Q, vector<Q>, greater<Q>> pq;
        auto cell = [&](int i, int j) { return i < i0 || j < j0 || i >= i0 + W || j >= j0 + H ? -1 : (j - j0) * W + i - i0; };
        auto run = [&](const Port &p) { return len(gp(p.i, p.j) - p.e); };
        auto good = [&](const Port &p) { int c = cell(p.i, p.j); return c >= 0 && !(blk[c] & 1) && clear(p.e, gp(p.i, p.j), min(w, w)); };
        for (int e = 0; e < (int)E.size(); e++) if (good(E[e])) {
            int n = cell(E[e].i, E[e].j) * 8 + (E[e].dir + 4) % 8;
            int gc = n / 8; blk[gc] |= 8; gx0 = min(gx0, gc % W * 1.); gx1 = max(gx1, gc % W * 1.); gy0 = min(gy0, gc / W * 1.); gy1 = max(gy1, gc / W * 1.);
            if (!goal.count(n) || E[e].cost + run(E[e]) < E[goal[n]].cost + run(E[goal[n]])) goal[n] = e;
        }
        for (int s = 0; s < (int)S.size(); s++) if (good(S[s])) {
            int n = cell(S[s].i, S[s].j) * 8 + S[s].dir; float c = S[s].cost + run(S[s]);
            if (c < D[n]) { D[n] = c; touched.push_back(n); srcOf[n] = s; prev[n] = -1; pq.push({c + h(n / 8), n}); }
        }
        int end = -1; 
        while (!pq.empty()) {
            auto [fc, n] = pq.top(); pq.pop(); float c = D[n]; if (fc > c + h(n / 8) + 1e-4) continue; if (fc >= bc || total + fc > limit) break;
            if (blk[n / 8] & 8 && goal.count(n)) { Port &g = E[goal[n]]; float t = c + g.cost + run(g); if (t < bc) { bc = t; end = n; } }
            int d = n % 8, q = n / 8, i = q % W, j = q / W;
            for (int td = -1; td <= 1; td++) {
                int nd = (d + td + 8) % 8, k = td ? K0 : 1; double L = (nd & 1 ? M_SQRT2 : 1) * G, cc = td ? BEND : 0;
                int x = i, y = j; bool ok = true;
                for (int s = 0; s < k; s++) {
                    x += DX[nd]; y += DY[nd]; if (x < 0 || y < 0 || x >= W || y >= H || blk[y * W + x] & 1) { ok = false; break; }
                    cc += L * (blk[y * W + x] & 2 ? 1.25 : 1) + (blk[y * W + x] & 4 ? 0.1 : 0);
                }
                if (!ok) continue;
                int m = (y * W + x) * 8 + nd; float v = c + cc;
                if (v < D[m] - 1e-6) { if (D[m] > 1e8) touched.push_back(m); D[m] = v; prev[m] = n; pq.push({v + h(m / 8), m}); }
            }
        }
        if (end >= 0) {
            Port &g = E[goal[end]]; vector<int> ns; for (int n = end; n >= 0; n = prev[n]) ns.push_back(n);
            reverse(ns.begin(), ns.end()); Port &s = S[srcOf[ns[0]]];
            vector<pair<P, int>> ln;                       // lines: point + direction
            for (int n : ns) { int d = n % 8; if (ln.empty() || ln.back().second != d) ln.push_back({gp(n / 8 % W + i0, n / 8 / W + j0), d}); }
            ln.front().first = s.e; vector<P> pt{s.e};
            if (ln.size() > 1) ln.back().first = g.e;
            for (size_t k = 0; k + 1 < ln.size(); k++) {
                P a = ln[k].first, u = unit(ln[k].second), b = ln[k + 1].first, v = unit(ln[k + 1].second);
                pt.push_back(a + u * (crs(b - a, v) / crs(u, v)));
            }
            if (ln.size() == 1) { P u = unit(ln[0].second); pt.push_back(s.e + u * dot(g.e - s.e, u)); } else pt.push_back(g.e);
            best.clear();
            for (size_t k = 0; k + 1 < pt.size(); k++) {
                P v = pt[k + 1] - pt[k]; if (dot(v, unit(ln[k].second)) < 0.01 || !clear(pt[k], pt[k + 1], w)) { return false; }
                best.push_back({net, lay, pt[k], pt[k + 1], w});
            }
            bq = g.term; bfrom = s.term;
            if (s.seg >= 0) { Trk a = tree[s.seg], b = a; a.b = s.e; b.a = s.e; tree[s.seg] = a; tree.push_back(b); }
        }
        if (bq < 0) return false;
        auto dirof = [](P d) { return ((int)lround(atan2(d.y, d.x) / (M_PI / 4)) + 8) % 8; };
        if (bfrom >= 0) used[bfrom].push_back(dirof(best[0].b - best[0].a));
        used[bq].push_back(dirof(best.back().a - best.back().b));
        for (auto &k : best) tree.push_back(k);
        in[idx(bq)] = 1; total += bc; return true;
    }
    bool route(int start, double BEND) {
        tree.clear(); used.clear(); total = 0; in.assign(terms.size(), 0); in[start] = 1;
        for (size_t k = 1; k < terms.size(); k++) if (!step(BEND)) return false;
        return true;
    }
};

int main(int argc, char **argv) {
    int passes = argc > 1 ? atoi(argv[1]) : 3; string line; double mx = -1e9, my = -1e9; BX = BY = 1e9;
    auto nid = [&](const string &s) { for (size_t i = 0; i < netname.size(); i++) if (netname[i] == s) return (int)i; netname.push_back(s); return (int)netname.size() - 1; };
    nid("-");
    while (getline(cin, line)) {
        stringstream s(line); string k, n; s >> k;
        if (k == "PAD") {                                  // name net mask kind cx cy w h r
            Term t; string kind; double r; s >> t.name >> n >> t.mask >> kind >> t.c.x >> t.c.y >> t.w >> t.h >> r; t.net = nid(n); t.via = false; t.loose = (t.name[0] == 'R' || t.name[0] == 'C') && isdigit(t.name[1]); t.rect = kind != "round";
            if (kind == "round") t.s.v = {t.c}, t.s.r = t.w / 2;
            else { double a = t.w / 2 - r, b = t.h / 2 - r; t.s.r = r; if (a < 1e-6 && b < 1e-6) t.s.v = {t.c}; else { t.s.v = {t.c + P{-a, -b}, t.c + P{a, -b}, t.c + P{a, b}, t.c + P{-a, b}}; t.s.closed = true; } }
            T.push_back(t);
        } else if (k == "VIA") { Term t; s >> t.name >> n >> t.c.x >> t.c.y >> t.w; t.h = t.w; t.net = nid(n); t.mask = 15; t.rect = false; t.via = true; t.s.v = {t.c}; t.s.r = t.w / 2; T.push_back(t); }
        else if (k == "TRK") { Trk t; s >> n >> t.lay >> t.a.x >> t.a.y >> t.b.x >> t.b.y >> t.w; t.net = nid(n); K.push_back(t); }
        else if (k == "SHAPE") {                           // net mask clearance closed r n points
            Fix f; int c, m; s >> n >> f.mask >> f.clr >> c >> f.s.r >> m; f.net = n == "-" ? -1 : nid(n); f.s.closed = c; f.s.v.resize(m); for (P &p : f.s.v) s >> p.x >> p.y;
            if (f.clr < -1.5) f.clr = 0, f.stubs = true; else if (f.clr < 0) f.clr = EDGE, f.mask = 15;
            for (P p : f.s.v) BX = min(BX, p.x), BY = min(BY, p.y), mx = max(mx, p.x), my = max(my, p.y);
            F.push_back(f);
        }
    }
    NX = (int)((mx - BX) / G) + 2; NY = (int)((my - BY) / G) + 2;
    // groups of joined tracks, per layer
    int n = K.size(), m = T.size(); vector<int> u(n + m); for (int i = 0; i < n + m; i++) u[i] = i;
    auto root = [&](int a) { while (u[a] != a) a = u[a] = u[u[a]]; return a; };
    vector<Cluster> C;
    for (int lay = 0; lay < 4; lay++) {
        for (int i = 0; i < n + m; i++) u[i] = i;
        for (int i = 0; i < n; i++) if (K[i].lay == lay) {
            for (int j = 0; j < i; j++) if (K[j].lay == lay && K[j].net == K[i].net && dss(K[i].a, K[i].b, K[j].a, K[j].b) < 0.02) u[root(i)] = root(j);
            for (int j = 0; j < m; j++) if (T[j].net == K[i].net && T[j].mask >> lay & 1 && min(dist(T[j].s, K[i].a, K[i].a), dist(T[j].s, K[i].b, K[i].b)) < K[i].w / 2 - 0.01) u[root(i)] = root(n + j);
            for (int j = 0; j < m; j++) if (T[j].via && T[j].net == K[i].net && dps(T[j].c, K[i].a, K[i].b) < 0.1) u[root(i)] = root(n + j);
        }
        map<int, Cluster> g;
        for (int i = 0; i < n; i++) if (K[i].lay == lay) { auto &c = g[root(i)]; if (c.old.empty()) c.wmax = 0, c.wmin = 9; c.net = K[i].net; c.lay = lay; c.old.push_back(K[i]); c.wmax = max(c.wmax, K[i].w); c.wmin = min(c.wmin, K[i].w); }
        for (int j = 0; j < m; j++) if (g.count(root(n + j))) g[root(n + j)].terms.push_back(j);
        for (auto &x : g) C.push_back(x.second);
    }
    vector<vector<Trk>> cur; for (auto &c : C) cur.push_back(c.old); vector<int> state(C.size(), 0);
    if (const char *only = getenv("TIDY_ONLY")) {                    // redraw these nets; 3 = leave as it is
        string o = string(",") + only + ","; for (size_t c = 0; c < C.size(); c++) if (o.find("," + netname[C[c].net] + ",") == string::npos) state[c] = 3;
    }
    vector<int> ord(C.size()); for (size_t i = 0; i < ord.size(); i++) ord[i] = i;
    auto L = [](const vector<Trk> &v) { double s = 0; for (auto &k : v) s += len(k.b - k.a); return s; };
    sort(ord.begin(), ord.end(), [&](int a, int b) { return L(C[a].old) < L(C[b].old); });
    vector<double> cost(C.size(), 1e6); map<string, P> moves;
    struct Res { bool ok = false; vector<Trk> v; double c = 1e9; };
    auto jogs = [&](const vector<Trk> &v) {
        int n = 0;
        for (auto &m : v) if (len(m.b - m.a) < 0.6) {
            auto far = [&](P p, P &o) { int k = 0; for (auto &t : v) if (&t != &m) { if (len(t.a - p) < 0.02) o = t.b - p, k++; else if (len(t.b - p) < 0.02) o = t.a - p, k++; } return k == 1; };
            P u, w; if (far(m.a, u) && far(m.b, w) && dot(u, w) < -0.999 * len(u) * len(w) && fabs(crs(u, m.b - m.a)) > 1e-3) n++;
        }
        return n;
    };
    auto draw = [&](int ci, const vector<vector<Trk>> &now, bool push, double limit = 1e9) {
        Cluster &c = C[ci]; Res best; vector<Trk> others;
        for (size_t i = 0; i < C.size(); i++) if ((int)i != ci) for (auto &k : now[i]) others.push_back(k);
        for (double w : {0.5, 0.4, 0.3, 0.25, 0.2}) {
            if (w > c.wmax + EPS || (w < c.wmin - EPS && w > 0.2 + EPS)) continue;
            for (int att = -1; att < 4; att++) for (double corner : {0.12, 0.9}) {      // a jog often goes away with other pad exits
                if (corner > 0.5 && (!best.ok || !jogs(best.v))) { if (att > 0 && (best.ok || limit < 1e8)) return best; continue; }
                Router r0(c.net, c.lay, w, others, c.terms, att < 2 ? 0.013 : 0, att < 0 ? 26 : att < 1 ? 16 : att < 3 ? 6 : 2, 2 + 0.5 * max(0, att), att < 3 ? OWN : 0.02, push);
                int nt = c.terms.size(), tries = nt > 4 ? 3 : nt; vector<Res> t(tries);
                #pragma omp parallel for schedule(dynamic)
                for (int s = 0; s < tries; s++) { Router r = r0; r.limit = limit; r.corner = corner; if (r.route(s * nt / tries, 0.6)) { t[s].ok = true; t[s].v = r.tree; t[s].c = r.total + 2 * jogs(r.tree) + max(0, att - 1) + (c.wmax - w) * 5; } }
                for (auto &x : t) if (x.c < best.c - 1e-6) best = x;
                if (corner > 0.5 && att > 0) return best;
            }
        }
        return best;
    };
    for (int pass = 0; pass < passes; pass++) {
        int ok = 0, bad = 0, moved = 0;
        auto t0 = chrono::steady_clock::now(); auto lap = [&](const char *w) { cerr << "  " << w << " " << chrono::duration<double>(chrono::steady_clock::now() - t0).count() << " s\n"; };
        for (int ci : ord) {
            if (state[ci] == 3) continue;
            if (C[ci].terms.size() < 2) { state[ci] = 2; continue; }
            Res r = draw(ci, cur, false);
            if (r.ok) { cur[ci] = r.v; cost[ci] = r.c; state[ci] = 1; ok++; } else bad++;
        }
        lap("drawn");
        for (int ci : ord) if (state[ci] == 0 || (state[ci] == 1 && pass + 1 == passes && jogs(cur[ci]))) {        // move the neighbours aside
            auto now = cur; auto nc = cost; auto ns = state; Res r = draw(ci, now, true); if (!r.ok) continue;
            now[ci] = r.v; ns[ci] = 1; bool good = true; vector<int> hit;
            for (size_t i = 0; i < C.size(); i++) if (C[i].lay == C[ci].lay && C[i].net != C[ci].net) {
                bool h = false; for (auto &a : now[i]) for (auto &b : r.v) if (dss(a.a, a.b, b.a, b.b) < CLR + a.w / 2 + b.w / 2 - 1e-4) h = true;
                if (h) hit.push_back(i);
            }
            if (any_of(hit.begin(), hit.end(), [&](int h) { return state[h] == 3; })) continue;
            if (hit.empty() && ns[ci] == state[ci]) continue;
            for (int h : hit) now[h].clear();
            double before = cost[ci], after = 0;
            for (int h : hit) {
                before += cost[h]; Res q = draw(h, now, false); if (!q.ok) { good = false; break; }
                now[h] = q.v; nc[h] = q.c; ns[h] = 1; after += q.c;
            }
            if (!good) continue;
            Res f = draw(ci, now, false); if (f.ok) now[ci] = f.v, nc[ci] = f.c; else { continue; }
            after += f.c;
            if (after < before - 1e-3) { cur = now; cost = nc; state = ns; moved++; }
        }
        lap("neighbours");
        int shifted = 0;
        if (pass + 1 < passes) for (int v = 0; v < (int)T.size(); v++) if (T[v].via) {
            vector<int> cs; double before = 0, wire = 0;
            for (size_t c = 0; c < C.size(); c++) if (state[c] != 2 && find(C[c].terms.begin(), C[c].terms.end(), v) != C[c].terms.end()) cs.push_back(c), before += cost[c], wire += L(cur[c]);
            if (cs.empty() || before - wire < 0.55) continue;
            if (any_of(cs.begin(), cs.end(), [&](int c) { return C[c].terms.size() > 9 || !state[c] || state[c] == 3; })) continue;
            const P home = T[v].c; P bestp = home; bool inpad = false; vector<vector<Trk>> bv; vector<double> bcst;
            for (auto &t : T) if (!t.via && t.net == T[v].net && dist(t.s, home, home) < 0) inpad = true;
            if (inpad) continue;
            set<pair<int, int>> cand; auto add = [&](double x, double y) { if (hypot(x - home.x, y - home.y) < 1.5) cand.insert({gi(x), gj(y)}); };
            for (int c : cs) for (int q : C[c].terms) if (q != v && len(T[q].c - home) < 2.5) {
                P z = T[q].c; double e = fabs(home.x - z.x), f = fabs(home.y - z.y); add(z.x, home.y); add(home.x, z.y);
                if (e < 1.5 && f < 1.5) for (int g : {-1, 1}) for (double k : {0.4, 0.6}) { add(z.x + g * (T[q].w / 2 + k), z.y); add(z.x, z.y + g * (T[q].h / 2 + k)); }
                for (int g : {-1, 1}) { add(home.x, z.y + g * e); add(z.x + g * f, home.y); }
            }
            for (int d = 0; d < 8; d++) for (double k : {0.2, 0.4}) add(home.x + unit(d).x * k, home.y + unit(d).y * k);
            vector<Trk> rest; for (size_t i = 0; i < C.size(); i++) if (find(cs.begin(), cs.end(), (int)i) == cs.end()) for (auto &k : cur[i]) rest.push_back(k);
            for (auto [gx, gy] : cand) {
                P p = gp(gx, gy); double rad = T[v].w / 2; bool ok = true;
                for (auto &f : F) if (dist(f.s, p, p) < max(f.clr, 0.1) + rad) { ok = false; break; }
                for (int q = 0; ok && q < (int)T.size(); q++) if (q != v) {
                    double d = dist(T[q].s, p, p) - rad;
                    if (d < (T[q].via ? 0.2 : T[q].net == T[v].net ? 0.05 : CLR + 0.01)) ok = false;
                }
                for (auto &k : rest) if (ok && k.net != T[v].net && dps(p, k.a, k.b) < CLR + 0.01 + rad + k.w / 2) ok = false;
                if (!ok) continue;
                T[v].c = p; T[v].s.v = {p}; auto now = cur; double sum = 0; vector<double> cc;
                for (int c : cs) { Res x = draw(c, now, false, before - 0.3 - sum); if (!x.ok) { sum = 1e9; break; } now[c] = x.v; cc.push_back(x.c); sum += x.c; }
                if (sum < before - 0.3) { before = sum; bestp = p; bv.clear(); for (int c : cs) bv.push_back(now[c]); bcst = cc; }
            }
            T[v].c = bestp; T[v].s.v = {bestp};
            if (bv.size()) { shifted++; for (size_t i = 0; i < cs.size(); i++) cur[cs[i]] = bv[i], cost[cs[i]] = bcst[i], state[cs[i]] = 1; }
        }
        lap("vias"); int nudged = 0; auto began = chrono::steady_clock::now();
        if (pass + 1 < passes) for (int ci : ord) if (state[ci] == 1 && jogs(cur[ci])) {       // a small part may move up to 0.4 mm
            set<string> parts; for (int q : C[ci].terms) if (T[q].loose) parts.insert(T[q].name.substr(0, T[q].name.find('.')));
            for (auto &part : parts) {
                if (!jogs(cur[ci]) || chrono::steady_clock::now() - began > chrono::seconds(150)) break;
                vector<int> mv, cs, stubs; double before = 0;
                for (int q = 0; q < (int)T.size(); q++) if (!T[q].via && T[q].name.substr(0, T[q].name.find('.')) == part) mv.push_back(q);
                for (size_t c = 0; c < C.size(); c++) {
                    bool on = false; int via = -1; for (int q : C[c].terms) { if (find(mv.begin(), mv.end(), q) != mv.end()) on = true; if (T[q].via) via = q; }
                    if (!on || state[c] == 2) continue;
                    if (netname[C[c].net] == "GND" && C[c].terms.size() == 2 && via >= 0) stubs.push_back(c), mv.push_back(via); else cs.push_back(c), before += cost[c];
                }
                if (any_of(cs.begin(), cs.end(), [&](int c) { return !state[c] || state[c] == 3 || C[c].terms.size() > 11; })) continue;
                auto shift = [&](P d) { for (int q : mv) { T[q].c = T[q].c + d; for (P &p : T[q].s.v) p = p + d; } };
                P bestd{0, 0}; vector<vector<Trk>> bcur; vector<double> bcost;
                for (double k : {0.15, 0.3}) for (int dir = 0; dir < 8; dir++) {
                    P d{DX[dir] * k, DY[dir] * k}; if (len(d) > 0.45) continue;
                    shift(d); bool ok = true; auto now = cur;
                    for (int c : stubs) for (auto &t : now[c]) t.a = t.a + d, t.b = t.b + d;
                    auto d2 = [&](const Shape &x, const Shape &y) {       // gap between two outlines
                        double g = 1e9; size_t n = x.v.size(); for (size_t i = 0; i < max<size_t>(1, x.closed ? n : n - 1); i++) g = min(g, dist(y, x.v[i], x.v[(i + 1) % n])); return g - x.r; };
                    for (int q : mv) {
                        for (auto &f : F) if (ok && f.mask & T[q].mask && f.net != T[q].net && d2(T[q].s, f.s) < f.clr + 0.01) ok = false;
                        for (int o = 0; ok && o < (int)T.size(); o++) if (find(mv.begin(), mv.end(), o) == mv.end() && T[o].mask & T[q].mask) {
                            double g = d2(T[q].s, T[o].s); bool vv = T[o].via || T[q].via;
                            if (g < (T[o].via && T[q].via ? 0.2 : vv ? (T[o].net == T[q].net ? 0.05 : CLR + 0.01) : 0.3)) ok = false;
                        }
                        for (size_t c = 0; ok && c < C.size(); c++) if (find(cs.begin(), cs.end(), (int)c) == cs.end())
                            for (auto &t : now[c]) if (t.net != T[q].net && T[q].mask >> t.lay & 1 && dist(T[q].s, t.a, t.b) < CLR + 0.005 + t.w / 2) { ok = false; break; }
                    }
                    double sum = 0; vector<double> cc;
                    if (ok) for (int c : cs) { Res x = draw(c, now, false, before - 0.3 - sum); if (!x.ok) { sum = 1e9; break; } now[c] = x.v; cc.push_back(x.c); sum += x.c; }
                    if (ok && sum < before - 0.3) { before = sum; bestd = d; bcur = now; bcost = cc; }
                    shift(d * -1);
                }
                if (bcur.size()) { shift(bestd); cur = bcur; for (size_t i = 0; i < cs.size(); i++) cost[cs[i]] = bcost[i]; moves[part] = moves.count(part) ? moves[part] + bestd : bestd; nudged++; }
            }
        }
        lap("parts"); cerr << "parts nudged " << nudged << ", vias shifted " << shifted << "; pass " << pass + 1 << ": redrawn " << ok << ", stuck " << bad << ", neighbours moved aside for " << moved << "\n";
    }
    for (auto &m : moves) printf("PART %s %.6f %.6f\n", m.first.c_str(), m.second.x, m.second.y);
    for (auto &t : T) if (t.via) printf("%s %.6f %.6f\n", t.name.c_str(), t.c.x, t.c.y);
    for (size_t i = 0; i < C.size(); i++) {
        if (state[i] == 0) { cerr << "KEPT " << netname[C[i].net] << " layer " << C[i].lay << ":"; for (int q : C[i].terms) cerr << " " << T[q].name; cerr << "\n"; }
        if (state[i] == 2) { cerr << "DROPPED stub " << netname[C[i].net] << " layer " << C[i].lay << " len " << L(C[i].old) << "\n"; continue; }
        for (auto &k : cur[i]) printf("%s %d %.6f %.6f %.6f %.6f %.3f\n", netname[k.net].c_str(), k.lay, k.a.x, k.a.y, k.b.x, k.b.y, k.w);
    }
}
