"""Schematic drawing helpers for the v3 boards (from hardware/v2-aaa/tools/gen_schematic.py, which draws at import).
probe_sch.py and box_sch.py draw with these and call finish(name, title, paper): it writes the KiCad schematic, a PDF and PNG,
looks for open pins and one-pin nets (KiCad 7's command line has no rule check for schematics), and compares the drawn netlist with the intended pin->net map of every part."""
import os
import subprocess
import sys
import tempfile
import uuid

V3 = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
HW = os.path.normpath(os.path.join(V3, ".."))
sys.path.insert(1, os.path.join(HW, "tools"))
from sexp import Sym, dump, find, parse  # noqa: E402

SYMDIR = os.environ.get("KICAD_SYMBOL_DIR", "/usr/share/kicad/symbols")
NS = uuid.UUID("6f1d3c1e-0b5a-4d8e-9a57-6a3b8f2e1c00")


def uid(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


ROOT = uid("root")
R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
TPFP = "TestPoint:TestPoint_Pad_D1.5mm"

# Canonical part values: every resistor/capacitor in the design is one of these,
# so the JLC BOM has as few unique lines as possible.
C100N = ("100nF", "50V X7R", C0603)
C22N = ("22nF", "50V X7R", C0402)
C10N = ("10nF", "50V X7R", C0402)
C470N = ("470nF", "25V X7R", C0603)
C3N3 = ("3.3nF", "50V C0G", C0603)
C1U = ("1uF", "25V X5R", C0402)
C10U = ("10uF", "25V X5R", C0805)
R1K, R10K, R1M, R196, R0 = "1k 1%", "10k 1%", "1M 1%", "196R 1%", "0R"
R2K = "2k 1%"

# ---------------------------------------------------------------------------
# symbol library helpers
# ---------------------------------------------------------------------------
_libcache = {}


def load_symbol(lib_id):
    lib, name = lib_id.split(":")
    if lib not in _libcache:
        path = os.path.join(HW, "kicad", "BathMonitor.kicad_sym") if lib == "BathMonitor" else \
            os.path.join(SYMDIR, lib + ".kicad_sym")
        _libcache[lib] = parse(open(path).read())
    syms = {s[1]: s for s in find(_libcache[lib], "symbol")}
    s = syms[name]
    ext = find(s, "extends")
    if ext:  # flatten derived symbol
        parent = syms[ext[0][1]]
        props = {p[1]: p for p in find(s, "property")}
        body = []
        for e in parent[2:]:
            if isinstance(e, list) and e[0] == "property" and e[1] in props:
                body.append(props.pop(e[1]))
            elif isinstance(e, list) and e[0] == "symbol":
                body.append([e[0], e[1].replace(parent[1], name, 1)] + e[2:])
            else:
                body.append(e)
        s = [Sym("symbol"), name] + body + list(props.values())
    return [Sym("symbol"), lib_id] + list(s[2:])


def pins_of(sym):
    out = {}
    for u in find(sym, "symbol"):
        for p in find(u, "pin"):
            at = find(p, "at")[0]
            out.setdefault(find(p, "number")[0][1], (float(at[1]), float(at[2])))
    return out


def rot(dx, dy, r):
    """Library offset (y up) -> sheet offset (y down) for symbol rotation r (CCW)."""
    x, y = dx, -dy
    return {0: (x, y), 90: (y, -x), 180: (-x, -y), 270: (-y, x)}[r]


def q(v):
    return round(v, 2)


# ---------------------------------------------------------------------------
# drawing primitives
# ---------------------------------------------------------------------------
PARTS, WIRES, LABELS, NCS, TEXTS = [], [], [], [], []
_pwr = [0]


def P(ref, lib, value, fp, x, y, r=0, nets=None, text="r", **fields):
    p = dict(ref=ref, lib=lib, value=value, fp=fp, x=x, y=y, r=r, nets=nets or {}, text=text, fields=fields)
    PARTS.append(p)
    return p


def pin(ref, num):
    p = next(p for p in PARTS if p["ref"] == ref)
    dx, dy = pins_of(load_symbol(p["lib"]))[num]
    ox, oy = rot(dx, dy, p["r"])
    return (q(p["x"] + ox), q(p["y"] + oy))


def W(*pts):
    pts = [tuple(map(q, p)) for p in pts]
    for a, b in zip(pts, pts[1:]):
        assert a[0] == b[0] or a[1] == b[1], ("non-orthogonal wire", a, b)
        if a != b:
            WIRES.append((a, b))


def R(ref, value, x, y, r, a, b, fp=R0402, text=None, **f):
    return P(ref, "Device:R", value, fp, x, y, r, {"1": a, "2": b}, text or ("r" if r == 0 else "h"), **f)


def C(ref, value, x, y, r, a, b, fp=None, text=None, **f):
    value, rating, fp = value if isinstance(value, tuple) else (value, "", fp or C0402)
    if rating:
        f["Rating"] = rating
    return P(ref, "Device:C", value, fp, x, y, r, {"1": a, "2": b}, text or ("r" if r == 0 else "h"), **f)


def PWR(kind, x, y, r=0, value=None):
    _pwr[0] += 1
    lib = {"GND": "power:GND", "+3V3": "power:+3V3", "VBAT": "power:+BATT", "FLAG": "power:PWR_FLAG"}[kind]
    val = value or {"VBAT": "VBAT", "FLAG": "PWR_FLAG"}.get(kind, kind)
    P(f"#PWR{_pwr[0]:03d}" if kind != "FLAG" else f"#FLG{_pwr[0]:03d}", lib, val, "", x, y, r, text="pwr")


def GND(x, y, r=0):
    PWR("GND", x, y, r)


def LBL(name, x, y, angle):
    LABELS.append((name, q(x), q(y), angle))


def NC(ref, *nums):
    for n in nums:
        NCS.append(pin(ref, n))


def TP(ref, net, x, y, r, text="tp"):
    """Test pad. r=0 body up, 90 body left, 180 body down, 270 body right."""
    P(ref, "Connector:TestPoint", net, TPFP, x, y, r, {"1": net}, text=text)


G = 2.54

BOXES = []


def BOX(title, x0, y0, x1, y1, note=None):
    BOXES.append((x0, y0, x1, y1))
    TEXTS.append((title, x0 + 2.54, y0 + 5.08, 2.5))
    if note:
        TEXTS.append((note, x0 + 2.54, y0 + 8.89, 1.27))


def NOTE(t, x, y):
    TEXTS.append((t, x, y, 1.27))


def stub(ref, num, net, n=1):
    """Short wire out of a pin, ending in a label or power symbol."""
    p = next(p for p in PARTS if p["ref"] == ref)
    x, y = pin(ref, num)
    dx, dy = x - p["x"], y - p["y"]
    pts = [pin(ref, k) for k in pins_of(load_symbol(p["lib"]))]
    if len(pts) > 2 and abs(dy) < max(abs(q_[1] - p["y"]) for q_ in pts) and dx:
        ux, uy = (1 if dx > 0 else -1), 0
    else:
        ux, uy = (1 if dx > 0 else -1, 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
    ex, ey = x + ux * G * n, y + uy * G * n
    W((x, y), (ex, ey))
    if net in ("GND", "+3V3", "VBAT"):
        PWR(net, ex, ey, {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[(ux, uy)] if net == "GND" else
            {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[(ux, uy)])
    else:
        LBL(net, ex, ey, {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(ux, uy)])


def shunt(ref, val, x, y, net):
    """Capacitor from the rail at y down to ground."""
    C(ref, val, x, y + 3.81, 0, net, "GND"); GND(x, y + 7.62)


# ===========================================================================
# writer
# ===========================================================================
ABOVE = ((0, -2.54, None), (0, 0, None))                 # reference above, value hidden (written beside it)


def eff(size=1.27, justify=None, hide=False):
    e = [Sym("effects"), [Sym("font"), [Sym("size"), size, size]]]
    if justify:
        e.append([Sym("justify")] + [Sym(j) for j in justify.split()])
    if hide:
        e.append(Sym("hide"))
    return e


def field_layout(p, sym):
    """Return ((rx, ry, just), (vx, vy, just), hide_ref, hide_val)."""
    x, y, r, t = p["x"], p["y"], p["r"], p["text"]
    if isinstance(t, tuple):
        (rdx, rdy, rj), (vdx, vdy, vj) = t
        return (x + rdx, y + rdy, rj), (x + vdx, y + vdy, vj), False, (vdx, vdy) == (0, 0)
    if t == "l":
        return (x - 2.54, y - 1.27, "right"), (x - 2.54, y + 1.27, "right"), False, False
    if t == "r":
        return (x + 2.54, y - 1.27, "left"), (x + 2.54, y + 1.27, "left"), False, False
    if t == "h":
        return (x, y - 2.54, None), (x, y + 2.54, None), False, False
    if t == "hh":
        return (x, y - 4.45, None), (x, y - 2.54, None), False, False
    if t == "tp":
        if r in (90, 270):
            return (x - 3 if r == 90 else x + 3, y - 2.54, "right" if r == 90 else "left"), (0, 0, None), False, True
        return (x + 1.5, y - 4.5, "left"), (0, 0, None), False, True
    if t == "pwr":
        dx, dy = rot(0, -3.6 if "GND" in p["lib"] else 3.6, r)
        just = None if dx == 0 else ("left" if dx > 0 else "right")
        flag = "FLAG" in p["lib"]
        return (x, y, None), (x + dx, y + dy + (0 if not flag else -1), just), True, flag
    # ic: reference above top-left, value below
    ys = [rot(px, py, r)[1] for px, py in pins_of(sym).values()]
    return (x, y + min(ys) - 3.2, None), (x, y + max(ys) + 3.2, None), False, False


def finish(name, title, paper):
    OUT = os.path.join(V3, "kicad", name + ".kicad_sch")
    lib_symbols, items, pts = {}, [], []
    for p in PARTS:
        if p["lib"] not in lib_symbols:
            lib_symbols[p["lib"]] = load_symbol(p["lib"])
        sym = lib_symbols[p["lib"]]
        allpins = pins_of(sym)
        assert not set(p["nets"]) - set(allpins), (p["ref"], set(p["nets"]) - set(allpins))
        for n in allpins:
            pts.append(pin(p["ref"], n))
        (rx, ry, rj), (vx, vy, vj), hr, hv = field_layout(p, sym)
        virtual = p["ref"].startswith("#")
        # KiCad shows field text rotated with the symbol; give rotated symbols a
        # compensating field angle so all text reads horizontally.
        fa = p["r"] if p["r"] in (90, 270) else 0
        flip = {"left": "right", "right": "left"}
        fj = lambda j: (flip.get(j, j) if p["r"] else j)  # noqa: E731
        props = [
            [Sym("property"), "Reference", p["ref"], [Sym("at"), q(rx), q(ry), fa], eff(justify=fj(rj), hide=hr)],
            [Sym("property"), "Value", p["value"], [Sym("at"), q(vx), q(vy), fa], eff(justify=fj(vj), hide=hv)],
            [Sym("property"), "Footprint", p["fp"], [Sym("at"), p["x"], p["y"], 0], eff(hide=True)],
            [Sym("property"), "Datasheet", "~", [Sym("at"), p["x"], p["y"], 0], eff(hide=True)],
        ] + [[Sym("property"), k, v, [Sym("at"), p["x"], p["y"], 0], eff(hide=True)] for k, v in p["fields"].items()]
        items.append([Sym("symbol"), [Sym("lib_id"), p["lib"]], [Sym("at"), q(p["x"]), q(p["y"]), p["r"]], [Sym("unit"), 1],
                      [Sym("in_bom"), Sym("no" if virtual else "yes")], [Sym("on_board"), Sym("no" if virtual else "yes")],
                      [Sym("dnp"), Sym("yes" if p["fields"].get("DNP") else "no")], [Sym("uuid"), uid(p["ref"])]] + props +
                     [[Sym("pin"), n, [Sym("uuid"), uid(p["ref"], n)]] for n in sorted(allpins)] +
                     [[Sym("instances"), [Sym("project"), name,
                                          [Sym("path"), "/" + ROOT, [Sym("reference"), p["ref"]], [Sym("unit"), 1]]]]])

    # split wires wherever another connection point lands on them, then add junctions
    conn = set(pts) | {(lx, ly) for _, lx, ly, _ in LABELS} | {e for w in WIRES for e in w}
    segs = []
    for a, b in WIRES:
        cuts = sorted([c for c in conn if c not in (a, b) and
                       ((a[0] == b[0] == c[0] and min(a[1], b[1]) < c[1] < max(a[1], b[1])) or
                        (a[1] == b[1] == c[1] and min(a[0], b[0]) < c[0] < max(a[0], b[0])))],
                      key=lambda c: abs(c[0] - a[0]) + abs(c[1] - a[1]))
        chain = [a] + cuts + [b]
        segs += list(zip(chain, chain[1:]))
    count = {}
    for a, b in segs:
        for e in (a, b):
            count[e] = count.get(e, 0) + 1
    for pt in set(pts):
        if pt in count:
            count[pt] += pts.count(pt)
    junctions = sorted(pt for pt, c in count.items() if c >= 3)

    for i, (a, b) in enumerate(segs):
        items.append([Sym("wire"), [Sym("pts"), [Sym("xy"), *a], [Sym("xy"), *b]],
                      [Sym("stroke"), [Sym("width"), 0], [Sym("type"), Sym("default")]], [Sym("uuid"), uid("w", a, b, i)]])
    for j in junctions:
        items.append([Sym("junction"), [Sym("at"), *j], [Sym("diameter"), 0], [Sym("color"), 0, 0, 0, 0], [Sym("uuid"), uid("j", j)]])
    for lab, x, y, a in LABELS:
        items.append([Sym("label"), lab, [Sym("at"), x, y, a], [Sym("fields_autoplaced")],
                      eff(justify="right bottom" if a in (180, 270) else "left bottom"), [Sym("uuid"), uid("l", lab, x, y)]])
    for x, y in NCS:
        items.append([Sym("no_connect"), [Sym("at"), x, y], [Sym("uuid"), uid("nc", x, y)]])
    for t, x, y, size in TEXTS:
        items.append([Sym("text"), t, [Sym("at"), x, y, 0], eff(size=size, justify="left bottom"), [Sym("uuid"), uid("t", t, x, y)]])
    for x0, y0, x1, y1 in BOXES:
        items.append([Sym("rectangle"), [Sym("start"), x0, y0], [Sym("end"), x1, y1],
                      [Sym("stroke"), [Sym("width"), 0.2], [Sym("type"), Sym("default")]], [Sym("fill"), [Sym("type"), Sym("none")]],
                      [Sym("uuid"), uid("box", x0, y0)]])

    sch = [Sym("kicad_sch"), [Sym("version"), 20230121], [Sym("generator"), Sym("eeschema")],
           [Sym("uuid"), ROOT], [Sym("paper"), paper],
           [Sym("title_block"), [Sym("title"), title], [Sym("date"), "2026-12-27"], [Sym("rev"), "V3-A"],
            [Sym("comment"), 1, f"Generated by hardware/v3-wired/tools/{name[5:]}_sch.py - edit the script, not this file"]],
           [Sym("lib_symbols")] + list(lib_symbols.values())] + items + \
          [[Sym("sheet_instances"), [Sym("path"), "/", [Sym("page"), "1"]]]]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write(dump(sch) + "\n")

    print(f"wrote {os.path.relpath(OUT, HW)}: {len(PARTS)} symbols, {len(segs)} wires, {len(junctions)} junctions, {len(LABELS)} labels")
    pdf = os.path.join(V3, "out", name + "_schematic.pdf")
    subprocess.run(["kicad-cli", "sch", "export", "pdf", "-o", pdf, OUT], check=True, capture_output=True)
    subprocess.run(["pdftoppm", "-r", "150", "-png", "-singlefile", pdf, pdf[:-4]], check=True)
    open_pins = [(p["ref"], n) for p in PARTS for n in pins_of(load_symbol(p["lib"])) if not p["nets"].get(n) and p["nets"] and pin(p["ref"], n) not in NCS]
    nets = [v for p in PARTS if not p["ref"].startswith("#") for v in p["nets"].values()]
    single = sorted({v for v in nets if nets.count(v) == 1})
    print("open pins without a no-connect mark:", open_pins or "none", "| nets with one pin:", single or "none")
    bad = compare(netlist(OUT))
    print("netlist vs intended:", bad or f"identical ({sum(len(p['nets']) for p in PARTS)} pins)")
    return not (bad or open_pins or single)


def netlist(sch):
    """{(ref, pin): net} exported by KiCad from the schematic file"""
    out = tempfile.mktemp()
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", out, sch], check=True, capture_output=True)
    return {(find(x, "ref")[0][1], find(x, "pin")[0][1]): find(n, "name")[0][1].lstrip("/").replace("+BATT", "VBAT")
            for n in find(find(parse(open(out).read()), "nets")[0], "net") for x in find(n, "node")}


def compare(got):
    want = {(p["ref"], n): net for p in PARTS if not p["ref"].startswith("#") for n, net in p["nets"].items() if net}
    bad = [(k, v, got.get(k)) for k, v in want.items() if got.get(k) != v]
    return bad + [(k, None, v) for k, v in got.items() if k not in want and not v.startswith("unconnected-")]
