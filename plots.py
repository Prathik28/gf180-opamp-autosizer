#!/usr/bin/env python3
"""Draw the README figures as SVG from results/*.json and one fresh AC simulation (standard library only)."""
import json, math, os, subprocess, tempfile
from sizer.amp import netlist, _read
from sizer.optimize import decode

W, H = 760, 360
C = {"ink": "#1f2328", "grid": "#e4e7eb", "a": "#0b57d0", "b": "#d93025", "c": "#188038", "muted": "#6b7280"}


def svg(body, w=W, h=H):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="Helvetica,Arial,sans-serif" font-size="12" fill="{C["ink"]}">'
            f'<rect width="{w}" height="{h}" fill="#fff"/>{body}</svg>')


def text(x, y, s, size=12, anchor="start", color=None, weight="normal", rot=None):
    t = f' transform="rotate({rot} {x} {y})"' if rot else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}"'
            f'{t} fill="{color or C["ink"]}">{s}</text>')


class Axes:
    def __init__(self, x0, y0, x1, y1, xr, yr, xlog=False):
        self.x0, self.y0, self.x1, self.y1, self.xr, self.yr, self.xlog = x0, y0, x1, y1, xr, yr, xlog

    def px(self, v):
        a, b = self.xr
        f = (math.log10(v) - math.log10(a)) / (math.log10(b) - math.log10(a)) if self.xlog else (v - a) / (b - a)
        return self.x0 + f * (self.x1 - self.x0)

    def py(self, v):
        a, b = self.yr
        return self.y1 - (v - a) / (b - a) * (self.y1 - self.y0)

    def frame(self, xticks, yticks, xlabel, ylabel, xfmt=str, yfmt=str):
        s = ""
        for v in yticks:
            s += f'<line x1="{self.x0}" x2="{self.x1}" y1="{self.py(v):.1f}" y2="{self.py(v):.1f}" stroke="{C["grid"]}"/>'
            s += text(self.x0 - 6, self.py(v) + 4, yfmt(v), anchor="end", color=C["muted"])
        for v in xticks:
            s += f'<line y1="{self.y0}" y2="{self.y1}" x1="{self.px(v):.1f}" x2="{self.px(v):.1f}" stroke="{C["grid"]}"/>'
            s += text(self.px(v), self.y1 + 16, xfmt(v), anchor="middle", color=C["muted"])
        s += f'<rect x="{self.x0}" y="{self.y0}" width="{self.x1 - self.x0}" height="{self.y1 - self.y0}" fill="none" stroke="#9aa0a6"/>'
        s += text((self.x0 + self.x1) / 2, self.y1 + 36, xlabel, anchor="middle")
        s += text(self.x0 - 44, (self.y0 + self.y1) / 2, ylabel, anchor="middle", rot=-90)
        return s

    def line(self, pts, color, width=2, dash=None):
        d = " ".join(f"{self.px(x):.1f},{self.py(y):.1f}" for x, y in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        return f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}"{da}/>'


def legend(items, x, y):
    s = ""
    for i, (label, color) in enumerate(items):
        s += f'<rect x="{x}" y="{y + i * 18 - 9}" width="14" height="4" fill="{color}"/>' + text(x + 20, y + i * 18, label)
    return s


def ac_curve(p, corner, temp, vdd):
    with tempfile.TemporaryDirectory() as d:
        base = os.path.join(d, "r")
        open(base + ".sp", "w").write(netlist(p, corner, temp, vdd, None, out=base))
        subprocess.run(["ngspice", "-b", base + ".sp"], capture_output=True, cwd=d, timeout=60)
        rows = _read(base + ".ac")
    out, prev = [], None
    for f, re, im in ((r[0], r[1], r[2]) for r in rows):
        ph = math.degrees(math.atan2(im, re))
        if prev is not None:
            while ph - prev > 180: ph -= 360
            while ph - prev < -180: ph += 360
        prev = ph
        out.append((f, 20 * math.log10(math.hypot(re, im) + 1e-30), ph - out[0][2] if out else 0.0, ph))
    base_ph = out[0][3]
    return [(f, g, ph - base_ph) for f, g, _, ph in out]


def fig_bode(p):
    a = Axes(70, 20, 730, 300, (1, 1e9), (-40, 100), xlog=True)
    g = a.frame([10 ** i for i in range(0, 10, 1)], range(-40, 101, 20), "Frequency (Hz)", "Gain (dB)",
                lambda v: f"1e{int(math.log10(v))}")
    typ = ac_curve(p, "typical", 27, 3.3)
    worst = ac_curve(p, "ss", 125, 2.97)
    g += f'<line x1="{a.x0}" x2="{a.x1}" y1="{a.py(0):.1f}" y2="{a.py(0):.1f}" stroke="#9aa0a6" stroke-dasharray="4 3"/>'
    g += a.line([(f, m) for f, m, _ in typ], C["a"]) + a.line([(f, m) for f, m, _ in worst], C["b"])
    # phase on the same plot, scaled: -180..0 deg -> -40..100 dB (right-hand axis)
    sc = lambda ph: -40 + (ph + 180) / 180 * 140
    g += a.line([(f, sc(ph)) for f, _, ph in typ], C["a"], 1.5, "5 3") + a.line([(f, sc(ph)) for f, _, ph in worst], C["b"], 1.5, "5 3")
    for ph in (-180, -135, -90, -45, 0):
        g += text(a.x1 + 4, a.py(sc(ph)) + 4, f"{ph}", color=C["muted"])
    g += text(a.x1 + 24, (a.y0 + a.y1) / 2, "Phase (deg), dashed", anchor="middle", rot=90)
    g += legend([("typical, 27 C, 3.3 V", C["a"]), ("slow, 125 C, 2.97 V", C["b"])], 520, 40)
    return svg(g + text(380, 14, "Open-loop gain and phase of the final design", 14, "middle", weight="bold"), W + 20, H)


def hist(vals, lo, hi, n):
    step = (hi - lo) / n
    bins = [0] * n
    for v in vals:
        if lo <= v < hi: bins[int((v - lo) / step)] += 1
    return bins


def fig_yield():
    d = json.load(open("results/yield_design.json"))
    before = [r["sr_vus"] for r in d["corner_design_same_seeds"]["samples"]]
    after = [r["sr_vus"] for r in d["mc_fresh_seeds"]["samples"]]
    lo, hi, n = 12.0, 22.0, 40
    hb, ha = hist(before, lo, hi, n), hist(after, lo, hi, n)
    top = max(hb + ha) * 1.15
    a = Axes(70, 40, 730, 300, (lo, hi), (0, top))
    g = a.frame(range(12, 23, 2), range(0, int(top) + 1, 10), "Slew rate (V/us), 500 Monte Carlo runs", "Runs")
    bw = (a.x1 - a.x0) / n
    for i in range(n):
        for h, col, off in ((hb, C["b"], 0), (ha, C["a"], bw / 2)):
            if h[i]:
                g += (f'<rect x="{a.x0 + i * bw + off:.1f}" y="{a.py(h[i]):.1f}" width="{bw / 2 - 0.5:.1f}" '
                      f'height="{a.y1 - a.py(h[i]):.1f}" fill="{col}" opacity="0.85"/>')
    g += f'<line x1="{a.px(15):.1f}" x2="{a.px(15):.1f}" y1="{a.y0}" y2="{a.y1}" stroke="{C["ink"]}" stroke-dasharray="5 3"/>'
    g += text(a.px(15) + 5, a.y0 + 14, "spec: 15 V/us")
    yb, ya = d["corner_design_same_seeds"]["yield_pct"], d["mc_fresh_seeds"]["yield_pct"]
    g += legend([(f"corner-aware design: yield {yb:.0f} %", C["b"]), (f"yield-aware design: yield {ya:.0f} %", C["a"])], 515, 70)
    return svg(g + text(380, 22, "Adding margin to slew rate fixes the Monte Carlo yield", 14, "middle", weight="bold"), W, H)


def fig_pvt():
    nom, fin = (json.load(open(f"results/{n}_design.json"))["pvt"] for n in ("nominal", "yield"))
    rows = [(c, t) for c in ("typical", "ff", "ss", "fs", "sf") for t in (-40, 27, 125)]
    vdds = (2.97, 3.3, 3.63)
    g = text(380, 22, "PVT points that meet every spec (45 per design)", 14, "middle", weight="bold")
    for k, (tab, title, ox) in enumerate(((nom, "sized at typical only: 23 / 45", 40), (fin, "final design: 45 / 45", 420))):
        g += text(ox + 150, 52, title, anchor="middle", weight="bold")
        for j, v in enumerate(vdds):
            g += text(ox + 110 + j * 70, 72, f"{v} V", anchor="middle", color=C["muted"])
        for i, (c, t) in enumerate(rows):
            y = 80 + i * 17
            g += text(ox + 4, y + 12, f"{c} {t:>4} C", color=C["muted"], size=11)
            for j, v in enumerate(vdds):
                r = next(x for x in tab if x["corner"] == c and x["temp"] == t and abs(x["vdd"] - v) < 1e-6)
                g += (f'<rect x="{ox + 110 + j * 70 - 30}" y="{y}" width="60" height="14" rx="2" '
                      f'fill="{C["c"] if r["pass"] else C["b"]}" opacity="0.85"/>')
    return svg(g, W, 350)


def fig_tradeoff():
    cc = json.load(open("results/cc_sweep.json"))
    tr = json.load(open("results/tradeoff.json"))
    g = text(190, 22, "Compensation capacitor sweep", 13, "middle", weight="bold")
    a = Axes(60, 40, 330, 280, (0.1, 1.2), (0, 110))
    g += a.frame([0.2, 0.5, 0.8, 1.1], range(0, 111, 20), "Cc (pF)", "deg / MHz", lambda v: f"{v:g}")
    g += a.line([(r["cc_pf"], r["pm_deg"]) for r in cc], C["a"]) + a.line([(r["cc_pf"], r["gbw_mhz"]) for r in cc], C["b"])
    g += legend([("phase margin (deg)", C["a"]), ("bandwidth (MHz)", C["b"])], 150, 256)
    g += text(570, 22, "Minimum power for a bandwidth target", 13, "middle", weight="bold")
    b = Axes(430, 40, 730, 280, (0, 65), (0, 1.2))
    g += b.frame(range(0, 61, 10), [0, 0.3, 0.6, 0.9, 1.2], "Bandwidth target (MHz)", "Power (mW)")
    g += b.line([(r["gbw_target_mhz"], r["power_mw"]) for r in tr], C["c"])
    for r in tr:
        g += f'<circle cx="{b.px(r["gbw_target_mhz"]):.1f}" cy="{b.py(r["power_mw"]):.1f}" r="4" fill="{C["c"]}"/>'
    return svg(g, W, 320)


if __name__ == "__main__":
    p = decode(json.load(open("results/yield_design.json"))["x"])
    for name, fn in (("bode", lambda: fig_bode(p)), ("yield", fig_yield), ("pvt", fig_pvt), ("tradeoff", fig_tradeoff)):
        open(f"figures/{name}.svg", "w").write(fn())
        print("wrote", name)
