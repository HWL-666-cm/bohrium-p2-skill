#!/usr/bin/env python3
"""Synthetic end-to-end self tests for the curve digitizer.

Each case draws a raster chart with known geometry and known data, runs
digitize.py on it, then checks the recovered CSV and SVG against the truth.
Run:  python scripts/run_selftest.py [--keep DIR]
"""
import csv
import json
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import png_codec  # noqa: E402

W, H = 640, 480
FRAME = (90, 40, 600, 420)  # x0, y0, x1, y1
BLACK = (20, 20, 20)
COLORS = {
    "red": (214, 39, 40),
    "blue": (31, 119, 180),
    "green": (44, 160, 44),
    "orange": (255, 127, 14),
    "purple": (148, 103, 189),
}


class Canvas(object):
    def __init__(self, w=W, h=H, bg=(255, 255, 255)):
        self.w = w
        self.h = h
        self.buf = bytearray(bytes(bg) * (w * h))

    def pixel(self, x, y, col):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i] = col[0]
            self.buf[i + 1] = col[1]
            self.buf[i + 2] = col[2]

    def rect(self, x0, y0, x1, y1, col):
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.pixel(x, y, col)

    def hline(self, x0, x1, y, col, thick=2):
        for t in range(thick):
            for x in range(int(x0), int(x1) + 1):
                self.pixel(x, int(y) + t, col)

    def vline(self, x, y0, y1, col, thick=2):
        for t in range(thick):
            for y in range(int(y0), int(y1) + 1):
                self.pixel(int(x) + t, y, col)

    def line(self, x0, y0, x1, y1, col, thick=2):
        x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            for t in range(thick):
                self.pixel(x0 + t, y0, col)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def save(self, path):
        data = png_codec.encode_png(self.w, self.h, bytes(self.buf))
        with open(path, "wb") as fh:
            fh.write(data)


def frame_box(c, box, sides="trbl"):
    x0, y0, x1, y1 = box
    if "t" in sides:
        c.hline(x0, x1, y0, BLACK)
    if "b" in sides:
        c.hline(x0, x1, y1, BLACK)
    if "l" in sides:
        c.vline(x0, y0, y1, BLACK)
    if "r" in sides:
        c.vline(x1, y0, y1, BLACK)


def make_linear_case(path, meta_path):
    c = Canvas()
    x0, y0, x1, y1 = FRAME
    frame_box(c, FRAME)
    fx = lambda v: x0 + (v - 0.0) / 10.0 * (x1 - x0)
    fy = lambda v: y1 - (v - 0.0) / 100.0 * (y1 - y0)
    for v in (0, 2, 4, 6, 8, 10):
        X = int(round(fx(v)))
        c.vline(X, y1, y1 + 6, BLACK, thick=2)
    for v in (0, 25, 50, 75, 100):
        Y = int(round(fy(v)))
        c.hline(x0 - 6, x0, Y, BLACK, thick=2)
    f1 = lambda x: 80 * math.exp(-0.28 * x) + 5
    f2 = lambda x: 15 + 6.0 * x
    xs = [x0 + 2 + i * 0.25 for i in range(int((x1 - x0 - 4) / 0.25))]
    for (f, name) in ((f1, "red"), (f2, "blue")):
        prev = None
        for px in xs:
            v = f((px - x0) / (x1 - x0) * 10.0)
            py = fy(v)
            if prev:
                c.line(prev[0], prev[1], px, py, COLORS[name], thick=2)
            prev = (px, py)
    c.save(path)
    meta = {
        "title": "Decay and linear trend",
        "chart_type": "line",
        "x_axis": {"label": "Time", "unit": "min", "scale": "linear", "range": [0, 10],
                   "ticks": [0, 2, 4, 6, 8, 10]},
        "y_axis": {"label": "Signal", "unit": "a.u.", "scale": "linear", "range": [0, 100],
                   "ticks": [0, 25, 50, 75, 100]},
        "series": [{"name": "decay", "color": "#d62728"}, {"name": "linear", "color": "#1f77b4"}],
    }
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False)
    return {"f": {"decay": f1, "linear": f2}, "x_range": (0, 10), "y_range": (0, 100)}


def make_log_case(path, meta_path):
    c = Canvas()
    x0, y0, x1, y1 = FRAME
    frame_box(c, FRAME)
    fx = lambda v: x0 + v / 5.0 * (x1 - x0)
    fy = lambda v: y1 - (math.log10(v) - 0.0) / 3.0 * (y1 - y0)
    for v in (0, 1, 2, 3, 4, 5):
        c.vline(int(round(fx(v))), y1, y1 + 6, BLACK, thick=2)
    for v in (1, 10, 100, 1000):
        c.hline(x0 - 6, x0, int(round(fy(v))), BLACK, thick=2)
    f = lambda x: 10 ** (0.15 + 0.55 * x)
    prev = None
    for px in range(x0 + 2, x1 - 1, 2):
        xv = (px - x0) / (x1 - x0) * 5.0
        py = fy(f(xv))
        if prev:
            c.line(prev[0], prev[1], px, py, COLORS["green"], thick=2)
        prev = (px, py)
    c.save(path)
    meta = {
        "title": "Log-scale growth",
        "chart_type": "line",
        "x": {"name": "x", "type": "linear", "limits": [0, 5], "ticks": [0, 1, 2, 3, 4, 5]},
        "y": {"name": "count", "scale": "log10", "range": [1, 1000], "ticks": [1, 10, 100, 1000]},
        "curves": [{"label": "growth", "colour": "green"}],
    }
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False)
    return {"f": {"growth": f}, "x_range": (0, 5), "y_range": (1, 1000)}


def make_bar_case(path, meta_path):
    c = Canvas()
    x0, y0, x1, y1 = FRAME
    frame_box(c, FRAME, sides="bl")
    fx = lambda v: x0 + (v - 0.0) / 4.0 * (x1 - x0)
    fy = lambda v: y1 - (v - 0.0) / 10.0 * (y1 - y0)
    for v in (0, 1, 2, 3, 4):
        c.vline(int(round(fx(v))), y1, y1 + 6, BLACK, thick=2)
    for v in (0, 2, 4, 6, 8, 10):
        c.hline(x0 - 6, x0, int(round(fy(v))), BLACK, thick=2)
    vals = {"A": [3.0, 5.5, 7.0], "B": [4.5, 2.5, 8.0]}
    cats = [1, 2, 3]
    for ci, cat in enumerate(cats):
        for si, (name, col) in enumerate((("A", COLORS["orange"]), ("B", COLORS["purple"]))):
            center = fx(cat) + (-1 if si == 0 else 1) * 22
            top = fy(vals[name][ci])
            c.rect(center - 15, top, center + 15, y1 - 2, col)
    c.save(path)
    meta = {
        "chart_type": "bar",
        "x_axis": {"label": "Group", "scale": "linear", "range": [0, 4], "ticks": [0, 1, 2, 3, 4]},
        "y_axis": {"label": "Score", "scale": "linear", "range": [0, 10], "ticks": [0, 2, 4, 6, 8, 10]},
        "series": [{"name": "A", "color": "#ff7f0e", "type": "bar"}, {"name": "B", "color": "#9467bd", "type": "bar"}],
    }
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False)
    return {"f": None, "bars": vals, "cats": cats}


def make_nocolor_case(path, meta_path):
    c = Canvas()
    x0, y0, x1, y1 = FRAME
    frame_box(c, FRAME)
    fx = lambda v: x0 + v / 4.0 * (x1 - x0)
    fy = lambda v: y1 - v / 10.0 * (y1 - y0)
    for v in (0, 1, 2, 3, 4):
        c.vline(int(round(fx(v))), y1, y1 + 6, BLACK, thick=2)
    for v in (0, 5, 10):
        c.hline(x0 - 6, x0, int(round(fy(v))), BLACK, thick=2)
    f1 = lambda x: 2 + 1.5 * x
    f2 = lambda x: 9 - 1.2 * x
    for (f, name) in ((f1, "orange"), (f2, "purple")):
        prev = None
        for px in range(x0 + 2, x1 - 1, 2):
            xv = (px - x0) / (x1 - x0) * 4.0
            py = fy(f(xv))
            if prev:
                c.line(prev[0], prev[1], px, py, COLORS[name], thick=2)
            prev = (px, py)
    c.save(path)
    meta = {"chart_type": "line",
            "x_axis": {"label": "x", "scale": "linear", "range": [0, 4], "ticks": [0, 1, 2, 3, 4]},
            "y_axis": {"label": "y", "scale": "linear", "range": [0, 10], "ticks": [0, 5, 10]},
            "series": [{"name": "up"}, {"name": "down"}]}
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False)
    return {"f": {"up": f1, "down": f2}, "x_range": (0, 4), "y_range": (0, 10)}


def make_categorical_bar_case(path, meta_path):
    c = Canvas()
    x0, y0, x1, y1 = FRAME
    frame_box(c, FRAME)
    # category centres sit inside the frame; ticks land at the five category slots
    centers = [x0 + (i + 0.5) / 5.0 * (x1 - x0) for i in range(5)]
    fx = lambda idx: centers[idx]
    fy = lambda v: y1 - v / 10.0 * (y1 - y0)
    for px in centers:
        c.vline(int(round(px)), y1, y1 + 6, BLACK, thick=2)
    for v in (0, 2, 4, 6, 8, 10):
        c.hline(x0 - 6, x0, int(round(fy(v))), BLACK, thick=2)
    vals = [2.0, 6.0, 4.0]
    for i, v in enumerate(vals):
        cx = fx(1 + i)
        c.rect(cx - 14, fy(v), cx + 14, y1 - 2, COLORS["red"])
    c.save(path)
    meta = {
        "chart_type": "bar",
        "x_axis": {"label": "Category", "scale": "linear",
                   "ticks": [{"label": "A"}, {"label": "B"}, {"label": "C"}, {"label": "D"}, {"label": "E"}]},
        "y_axis": {"label": "Value", "scale": "linear", "range": [0, 10], "ticks": [0, 2, 4, 6, 8, 10]},
        "series": [{"name": "only", "color": "#d62728", "type": "bar"}],
    }
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False)
    return {"vals": vals, "centers_idx": [1, 2, 3]}


def run_digitize(img, meta, outdir):
    cmd = [sys.executable, os.path.join(HERE, "digitize.py"), img, meta, outdir]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("digitize failed: %s\n%s" % (proc.stdout, proc.stderr))
    return json.load(open(os.path.join(outdir, "result.json"), encoding="utf-8"))


def read_csv(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        r = csv.DictReader(fh)
        for row in r:
            rows.append((row["series"], float(row["x"]), float(row["y"])))
    return rows


def check_line_fit(rows, truth, tol_rel=0.06, tol_abs=0.5):
    errs = []
    by_series = {}
    for s, x, y in rows:
        by_series.setdefault(s, []).append((x, y))
    for name, f in truth["f"].items():
        pts = by_series.get(name) or []
        assert len(pts) >= 5, "series %s has too few points (%d)" % (name, len(pts))
        for x, y in pts[:: max(1, len(pts) // 40)]:
            exp = f(x)
            errs.append(abs(y - exp) / max(tol_abs, abs(exp)) if tol_rel else abs(y - exp))
    worst = max(errs) if errs else 999
    return worst


def main():
    keep = None
    if "--keep" in sys.argv:
        keep = sys.argv[sys.argv.index("--keep") + 1]
    td = keep or tempfile.mkdtemp(prefix="digitize_selftest_")
    os.makedirs(td, exist_ok=True)
    results = []

    def case(name, builder, checker):
        d = os.path.join(td, name)
        os.makedirs(d, exist_ok=True)
        img = os.path.join(d, "chart.png")
        meta = os.path.join(d, "meta.json")
        truth = builder(img, meta)
        out = os.path.join(d, "out")
        res = run_digitize(img, meta, out)
        rows = read_csv(os.path.join(out, "data.csv"))
        svg = open(os.path.join(out, "figure.svg"), encoding="utf-8").read()
        msg = checker(res, rows, svg, truth)
        results.append((name, res.get("status"), msg))

    def c_linear(res, rows, svg, truth):
        worst = check_line_fit(rows, truth)
        assert res["calibration"]["x"]["mode"] in ("tick_matched", "range_frame"), res["calibration"]["x"]
        assert res["calibration"]["y"]["mode"] in ("tick_matched", "range_frame"), res["calibration"]["y"]
        assert worst < 0.08, "worst relative error %.3f" % worst
        assert "<image" not in svg and svg.count("<polyline") == 2, "svg primitives wrong"
        assert res["status"] == "ok", res.get("notes")
        return "worst_rel_err=%.3f cal=%s/%s" % (worst, res["calibration"]["x"]["mode"], res["calibration"]["y"]["mode"])

    def c_log(res, rows, svg, truth):
        worst = check_line_fit(rows, truth, tol_rel=0.10)
        assert res["calibration"]["y"]["kind"] == "log10", res["calibration"]["y"]
        assert worst < 0.12, "worst relative error %.3f" % worst
        assert res["status"] == "ok"
        return "worst_rel_err=%.3f y_mode=%s" % (worst, res["calibration"]["y"]["mode"])

    def c_bar(res, rows, svg, truth):
        assert res["chart_type"] == "bar", res["chart_type"]
        by = {}
        for s, x, y in rows:
            by.setdefault(s, []).append((x, y))
        worst = 0.0
        for name, vals in truth["bars"].items():
            pts = sorted(by.get(name) or [])
            assert len(pts) == 3, "expected 3 bars for %s got %d" % (name, len(pts))
            for (x, y), v in zip(pts, vals):
                worst = max(worst, abs(y - v))
        assert worst < 0.25, "worst bar abs err %.2f" % worst
        assert res["status"] == "ok", (res.get("notes"), res.get("limitations"))
        return "worst_abs_err=%.3f" % worst

    def c_nocolor(res, rows, svg, truth):
        names = {s for s, _, _ in rows}
        assert len(names) >= 2, "expected discovered series, got %s" % names
        # discovered names are series_1/series_2 in cluster order; verify both trends exist
        pts = {}
        for s, x, y in rows:
            pts.setdefault(s, []).append((x, y))
        slopes = []
        for s, arr in pts.items():
            arr.sort()
            slopes.append((arr[-1][1] - arr[0][1]) / max(1e-9, arr[-1][0] - arr[0][0]))
        assert any(sl > 0.5 for sl in slopes) and any(sl < -0.5 for sl in slopes), slopes
        assert res["status"] in ("ok", "partial")
        return "series=%s slopes=%s" % (sorted(names), [round(v, 2) for v in slopes])

    def c_catbar(res, rows, svg, truth):
        xcal = res["calibration"]["x"]
        assert xcal.get("x_kind") == "category_index", xcal
        pts = sorted((x, y) for s, x, y in rows)
        assert len(pts) == 3, "expected 3 bars, got %d" % len(pts)
        for (x, y), idx, v in zip(pts, truth["centers_idx"], truth["vals"]):
            assert abs(x - idx) < 0.2, "bar x %.2f vs index %d" % (x, idx)
            assert abs(y - v) < 0.3, "bar y %.2f vs %.2f" % (y, v)
        assert res["status"] == "ok", (res.get("notes"), res.get("limitations"))
        return "categories=%s" % (xcal.get("categories"),)

    case("linear_two_series", make_linear_case, c_linear)
    case("log_y_axis", make_log_case, c_log)
    case("bar_l_shape", make_bar_case, c_bar)
    case("categorical_bar", make_categorical_bar_case, c_catbar)
    case("colors_from_pixels", make_nocolor_case, c_nocolor)

    ok = 0
    for name, status, msg in results:
        print("PASS %-22s status=%-7s %s" % (name, status, msg))
        ok += 1
    print("SELFTEST %d/%d passed" % (ok, len(results)))
    if keep:
        print("artifacts kept in", keep)
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
