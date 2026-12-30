#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_plot.py - biological sample counts and error-bar figure.

Usage:
    python -X utf8 make_plot.py <raw.csv> <design.json> <output_dir>

Outputs written into <output_dir>:
    figure.svg   editable vector figure (Arial, svg.fonttype='none', gid prefixes
                 pts- / mean- / err- / pair-)
    figure.png   600 dpi raster copy of the same figure
    caption.txt  English caption
    result.json  result record following the platform convention
"""

from __future__ import annotations

import csv
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time
from collections import OrderedDict

SKILL_NAME = "bio-sample-errorbar"
SKILL_VERSION = "1.0.0"

PALETTE = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b"]

# two-sided 95% Student t critical values (df -> t)
_T95 = [
    (1, 12.7062047), (2, 4.3026527), (3, 3.1824463), (4, 2.7764451), (5, 2.5705818),
    (6, 2.4469118), (7, 2.3646243), (8, 2.3060041), (9, 2.2621572), (10, 2.2281389),
    (11, 2.2009852), (12, 2.1788128), (13, 2.1603687), (14, 2.1447867), (15, 2.1314495),
    (16, 2.1199053), (17, 2.1098156), (18, 2.1009220), (19, 2.0930241), (20, 2.0859634),
    (21, 2.0796138), (22, 2.0738731), (23, 2.0686576), (24, 2.0638986), (25, 2.0595386),
    (26, 2.0555294), (27, 2.0518305), (28, 2.0484071), (29, 2.0452296), (30, 2.0422725),
    (40, 2.0210754), (60, 2.0002978), (120, 1.9799304), (10 ** 9, 1.9599640),
]

MISSING_TOKENS = {"", "na", "nan", "n/a", "null", "none", "-"}


def _tcrit95(df: int) -> float:
    """Two-sided 95% t critical value for df degrees of freedom."""
    if df <= 0:
        return float("nan")
    for d, v in _T95:
        if df == d:
            return v
    for (d0, v0), (d1, v1) in zip(_T95, _T95[1:]):
        if d0 < df < d1:
            x0, x1, x = 1.0 / d0, 1.0 / d1, 1.0 / df
            t = (x - x0) / (x1 - x0)
            return v0 + t * (v1 - v0)
    return _T95[-1][1]


def _safe_id(s: str) -> str:
    s = re.sub(r"[^0-9A-Za-z_.-]+", "_", str(s)).strip("_")
    return s or "x"


def _is_missing(s) -> bool:
    if s is None:
        return True
    t = str(s).strip()
    return t.lower() in MISSING_TOKENS


def _parse_float(s):
    try:
        v = float(str(s).strip())
    except Exception:
        return None
    if not math.isfinite(v):
        return None
    return v


def read_design(path: str) -> dict:
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("design.json must contain a JSON object")
    return data


def read_raw(csv_path: str, design: dict):
    """Return (observations, stats).

    observations: OrderedDict[(group, unit)] -> list[float] of raw measurements.
    """
    cols = design.get("columns") or {}
    col_g, col_u, col_v = cols.get("group"), cols.get("unit"), cols.get("value")
    groups = [str(g) for g in (design.get("groups") or [])]
    gset = set(groups)

    observations = OrderedDict()
    st = {"rows_total": 0, "rows_used": 0, "rows_missing_value": 0,
          "rows_invalid_value": 0, "rows_group_excluded": 0, "rows_unit_missing": 0}
    if col_g is None or col_v is None:
        raise ValueError("design.columns must provide group and value")

    with open(csv_path, "r", newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.DictReader(f)
        for row_i, row in enumerate(reader, start=1):
            st["rows_total"] += 1
            row = {(k.strip() if isinstance(k, str) else k): (v if v is not None else "")
                   for k, v in row.items()}
            g_raw = row.get(col_g)
            g = g_raw.strip() if isinstance(g_raw, str) else ""
            if g not in gset:
                st["rows_group_excluded"] += 1
                continue
            vraw = row.get(col_v)
            if _is_missing(vraw):
                st["rows_missing_value"] += 1
                continue
            v = _parse_float(vraw)
            if v is None:
                st["rows_invalid_value"] += 1
                continue
            u = row.get(col_u) if col_u else ""
            u = u.strip() if isinstance(u, str) else ""
            if not u:
                st["rows_unit_missing"] += 1
                u = "row%d" % row_i
            observations.setdefault((g, u), []).append(v)
            st["rows_used"] += 1
    return observations, st


def aggregate(observations: dict, scale: str):
    """Aggregate technical replicates to one analysis-scale value per (group, unit).

    linear: arithmetic mean of the raw values.
    log: arithmetic mean of log10(raw values).
    """
    values = OrderedDict()
    n_dropped_log = 0
    for key, vals in observations.items():
        if scale == "log":
            lv = [math.log10(v) for v in vals if v > 0]
            n_dropped_log += sum(1 for v in vals if v <= 0)
            if not lv:
                continue
            values[key] = sum(lv) / len(lv)
        else:
            values[key] = sum(vals) / len(vals)
    return values, n_dropped_log


def apply_paired(values: dict, groups):
    """Drop any unit that lacks a valid value in any target group."""
    unit_groups = {}
    for (g, u) in values:
        unit_groups.setdefault(u, set()).add(g)
    keep = {u for u, gs in unit_groups.items() if all(g in gs for g in groups)}
    filtered = OrderedDict((k, v) for k, v in values.items() if k[1] in keep)
    dropped = sorted(set(unit_groups) - keep)
    return filtered, keep, dropped


def compute_group_stats(values: dict, groups, scale: str, error_bar: str):
    """Compute per-group n, center and error on the analysis scale and display scale."""
    out = []
    for g in groups:
        items = sorted([(u, v) for (gg, u), v in values.items() if gg == g], key=lambda kv: kv[0])
        xs = [v for _, v in items]
        n = len(xs)
        m = sum(xs) / n if n else None
        e = None
        if n >= 2 and m is not None:
            sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
            if error_bar == "SD":
                e = sd
            elif error_bar == "SEM":
                e = sd / math.sqrt(n)
            elif error_bar == "CI95":
                e = _tcrit95(n - 1) * sd / math.sqrt(n)
            else:
                raise ValueError("unsupported error_bar: %r" % (error_bar,))
        rec = {"group": g, "n": n, "units": [u for u, _ in items],
               "analysis_center": m, "analysis_error": e}
        if m is None:
            rec.update(center=None, low=None, high=None, point_values={})
        elif scale == "log":
            rec["center"] = 10.0 ** m
            rec["low"] = 10.0 ** (m - e) if e is not None else None
            rec["high"] = 10.0 ** (m + e) if e is not None else None
            rec["point_values"] = {u: 10.0 ** v for u, v in items}
        else:
            rec["center"] = m
            rec["low"] = m - e if e is not None else None
            rec["high"] = m + e if e is not None else None
            rec["point_values"] = {u: v for u, v in items}
        out.append(rec)
    return out


def _fit_margins(fig, pad_px: float = 3.0):
    """Grow subplot margins until every visible text stays inside the canvas."""
    from matplotlib.text import Text
    for _ in range(5):
        fig.canvas.draw()
        r = fig.canvas.get_renderer()
        W, H = fig.bbox.width, fig.bbox.height
        texts = [t for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip()]
        if not texts:
            return
        boxes = [t.get_window_extent(r) for t in texts]
        x0 = min(b.x0 for b in boxes)
        y0 = min(b.y0 for b in boxes)
        x1 = max(b.x1 for b in boxes)
        y1 = max(b.y1 for b in boxes)
        sp = fig.subplotpars
        dl = (pad_px - x0) / W if x0 < pad_px else 0.0
        db = (pad_px - y0) / H if y0 < pad_px else 0.0
        dr = (x1 - (W - pad_px)) / W if x1 > W - pad_px else 0.0
        dt = (y1 - (H - pad_px)) / H if y1 > H - pad_px else 0.0
        if dl <= 0 and db <= 0 and dr <= 0 and dt <= 0:
            return
        left = min(0.62, sp.left + max(dl, 0.0))
        bottom = min(0.72, sp.bottom + max(db, 0.0))
        right = max(0.40, sp.right - max(dr, 0.0))
        top = max(0.40, sp.top - max(dt, 0.0))
        if left >= right - 0.08:
            left = max(0.05, right - 0.30)
        if bottom >= top - 0.08:
            bottom = max(0.05, top - 0.30)
        fig.subplots_adjust(left=left, right=right, bottom=bottom, top=top)


def make_figure(svg_path: str, png_path: str, groups, stats, scale: str,
                paired: bool, design: dict, kept_units=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, LogLocator, MaxNLocator, NullFormatter, ScalarFormatter

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Liberation Sans", "Nimbus Sans", "DejaVu Sans"],
        "font.size": 7,
        "axes.labelsize": 7.5,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "axes.linewidth": 0.6,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.6,
        "ytick.major.size": 2.6,
        "svg.fonttype": "none",
        "axes.unicode_minus": False,
    })

    width_cm = float(design.get("width_cm", 8.0))
    if not (2.0 <= width_cm <= 30.0):
        raise ValueError("width_cm out of supported range: %r" % (width_cm,))
    height_cm = min(7.8, max(4.2, width_cm * 0.72))
    fig, ax = plt.subplots(figsize=(width_cm / 2.54, height_cm / 2.54))
    fig.subplots_adjust(left=0.18, right=0.97, top=0.94, bottom=0.28)

    n_by_group = {s["group"]: s["n"] for s in stats}

    # --- data elements ------------------------------------------------------
    xpos = {}
    for i, s in enumerate(stats):
        g = s["group"]
        pts = sorted(s["point_values"].items())
        n = len(pts)
        half = 0.16 if n > 1 else 0.0
        offs = [0.0] if n <= 1 else [-half + 2.0 * half * k / (n - 1) for k in range(n)]
        color = PALETTE[i % len(PALETTE)]
        for k, (u, y) in enumerate(pts):
            x = i + offs[k]
            xpos[(g, u)] = x
            ln, = ax.plot([x], [y], linestyle="none", marker="o", markersize=3.0,
                          markerfacecolor=color, markeredgecolor="#1a1a1a",
                          markeredgewidth=0.3, zorder=3)
            ln.set_gid("pts-%d-%s" % (i + 1, _safe_id(u)))

    if paired and kept_units:
        for u in sorted(kept_units):
            xs, ys = [], []
            for i, s in enumerate(stats):
                key = (s["group"], u)
                if key in xpos:
                    xs.append(xpos[key])
                    ys.append(s["point_values"][u])
            if len(xs) >= 2:
                ln, = ax.plot(xs, ys, color="#9a9a9a", linewidth=0.45, zorder=1)
                ln.set_gid("pair-%s" % _safe_id(u))

    for i, s in enumerate(stats):
        if s["center"] is None:
            continue
        ln, = ax.plot([i], [s["center"]], linestyle="none", marker="s", markersize=3.6,
                      markerfacecolor="#111111", markeredgecolor="#111111", zorder=5)
        ln.set_gid("mean-%d" % (i + 1))
        if s["low"] is not None and s["high"] is not None:
            lc = ax.vlines(i, s["low"], s["high"], colors="#111111", linewidth=0.9, zorder=4)
            lc.set_gid("err-%d" % (i + 1))
            hc = ax.hlines([s["low"], s["high"]], i - 0.055, i + 0.055,
                           colors="#111111", linewidth=0.9, zorder=4)
            hc.set_gid("err-%d-caps" % (i + 1))

    # --- axes ---------------------------------------------------------------
    ax.set_xlim(-0.55, len(groups) - 0.45)
    ax.set_xticks(list(range(len(groups))))
    rot = 0
    if len(groups) >= 5 or (groups and max(len(str(x)) for x in groups) > 14):
        rot = 28
    ax.set_xticklabels([str(x) for x in groups], rotation=rot,
                       ha="right" if rot else "center",
                       rotation_mode="anchor" if rot else None)
    ax.set_ylabel(str(design.get("y_label", "")))

    all_y = []
    for s in stats:
        all_y.extend(s["point_values"].values())
        for k in ("center", "low", "high"):
            if s[k] is not None:
                all_y.append(s[k])
    if all_y:
        if scale == "log":
            lys = [math.log10(v) for v in all_y if v > 0]
            if lys:
                lo, hi = min(lys), max(lys)
                pad = 0.06 * (hi - lo) + 0.06 if hi > lo else 0.15
                ax.set_ylim(10 ** (lo - pad), 10 ** (hi + pad))
        else:
            lo, hi = min(all_y), max(all_y)
            if hi > lo:
                pad = 0.08 * (hi - lo)
            else:
                pad = max(0.2 * abs(lo), 0.5)
            ax.set_ylim(lo - pad, hi + pad)

    if scale == "log":
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(LogLocator(base=10, numticks=4))
        ax.yaxis.set_minor_locator(LogLocator(base=10, subs=tuple(range(2, 10)), numticks=60))
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, pos: "%g" % v))
    else:
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
        ax.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))

    ax.tick_params(axis="both", labelsize=7, width=0.6, length=2.6, pad=2)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(0.6)
    ax.spines["bottom"].set_linewidth(0.6)

    # n labels sit below the lowest x tick label (rotation and text length vary)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = [t.get_window_extent(renderer) for t in ax.get_xticklabels()
             if t.get_visible() and t.get_text().strip()]
    if boxes:
        lowest = min(b.y0 for b in boxes)
        y_off = (lowest - ax.bbox.y0) * 72.0 / fig.dpi - 7.0
    else:
        y_off = -17.0
    for i, g in enumerate(groups):
        ax.annotate("n = %d" % n_by_group.get(g, 0), xy=(i, 0),
                    xycoords=ax.get_xaxis_transform(),
                    xytext=(0, y_off), textcoords="offset points",
                    ha="center", va="top", fontsize=7, color="#111111")

    _fit_margins(fig)

    # render into a scratch directory first; only publish complete files
    with tempfile.TemporaryDirectory(prefix="bio_sample_plot_") as tmp_dir:
        tmp_svg = os.path.join(tmp_dir, "figure.svg")
        tmp_png = os.path.join(tmp_dir, "figure.png")
        fig.savefig(tmp_svg, format="svg", metadata={"Date": None})
        fig.savefig(tmp_png, format="png", dpi=600, metadata={"Date": None})
        plt.close(fig)
        if os.path.getsize(tmp_svg) == 0 or os.path.getsize(tmp_png) == 0:
            raise RuntimeError("rendered figure files are empty")
        shutil.copyfile(tmp_svg, svg_path)
        shutil.copyfile(tmp_png, png_path)


def _fmt_value(v):
    if v is None:
        return None
    if abs(v) >= 1e5 or (abs(v) < 1e-3 and v != 0):
        return "%.4g" % v
    return round(float(v), 6)


def build_caption(design, groups, stats, scale, error_bar, paired, has_tech):
    unit_name = str(design.get("unit_name") or "biological units")
    col_t = (design.get("columns") or {}).get("technical")
    tech_name = str(col_t) if col_t else ""
    tech_note = (" (" + tech_name + ")") if tech_name else ""

    parts = []
    if scale == "log":
        if has_tech:
            parts.append(
                "Each point represents one individual biological unit ({unit_name}) and shows the "
                "back-transformed geometric mean of its technical replicates{tn}.".format(
                    unit_name=unit_name, tn=tech_note))
        else:
            parts.append(
                "Each point represents one individual biological unit ({unit_name}) plotted on a "
                "logarithmic axis.".format(unit_name=unit_name))
        parts.append("The square marker in each group indicates the geometric mean of the group.")
    else:
        if has_tech:
            parts.append(
                "Each point represents one individual biological unit ({unit_name}), averaged "
                "across its technical replicates{tn}.".format(unit_name=unit_name, tn=tech_note))
        else:
            parts.append(
                "Each point represents one individual biological unit ({unit_name}).".format(
                    unit_name=unit_name))
        parts.append("The square marker in each group indicates the arithmetic mean of the group.")

    if has_tech:
        if scale == "log":
            parts.append(
                "Technical replicates{tn} were averaged within each biological unit on the log10 "
                "scale before analysis, so each plotted point is the back-transformed geometric "
                "mean of that unit's technical replicates.".format(tn=tech_note))
        else:
            parts.append(
                "Technical replicates{tn} were averaged within each biological unit before "
                "analysis, so each plotted point is the aggregate of that unit's technical "
                "replicates.".format(tn=tech_note))

    if error_bar == "SD":
        err_text = "Error bars represent one sample standard deviation (SD)"
        if scale == "log":
            err_text += " computed on the log10 scale and back-transformed"
        parts.append(err_text + ".")
    elif error_bar == "SEM":
        err_text = "Error bars represent the standard error of the mean (SEM)"
        if scale == "log":
            err_text += " computed on the log10 scale and back-transformed"
        parts.append(err_text + ".")
    else:
        err_text = "Error bars represent the 95% confidence interval (95% CI) of the mean"
        if scale == "log":
            err_text += " computed on the log10 scale and back-transformed"
        parts.append(err_text + ".")

    parts.append(
        "n indicates the number of biological units ({unit_name}) per group and is written "
        "below each group label.".format(unit_name=unit_name))

    if paired:
        parts.append(
            "Thin gray lines connect paired observations from the same biological unit across "
            "groups; units with missing data in any group were excluded from all groups before "
            "analysis.")

    return " ".join(parts) + "\n"


def write_result(out_dir, case_id, raw_path, design_path, groups, stats, scale,
                 error_bar, paired, has_tech, read_stats, n_dropped_log, dropped_units,
                 status, status_reason, limits, uncertainty, elapsed_s):
    result = {
        "case_id": case_id,
        "status": status,
        "status_reason": status_reason,
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION,
                  "engine": "python + matplotlib"},
        "input": {"raw_csv": os.path.basename(raw_path),
                  "design_json": os.path.basename(design_path)},
        "sources": [os.path.basename(raw_path), os.path.basename(design_path)],
        "analysis": {"scale": scale, "error_bar": error_bar, "paired": bool(paired),
                     "technical_replicates": bool(has_tech)},
        "groups": [
            {
                "group": s["group"],
                "n": s["n"],
                "center": _fmt_value(s["center"]),
                "lower": _fmt_value(s["low"]),
                "upper": _fmt_value(s["high"]),
                "center_analysis": _fmt_value(s["analysis_center"]),
                "error_analysis": _fmt_value(s["analysis_error"]),
            }
            for s in stats
        ],
        "inputs": read_stats,
        "outputs": {"figure_svg": "figure.svg", "figure_png": "figure.png",
                    "caption_txt": "caption.txt"},
        "uncertainty": uncertainty,
        "limits": limits,
        "change_records": [],
        "summary": "n per group: " + ", ".join("%s=%d" % (s["group"], s["n"]) for s in stats),
        "elapsed_s": round(elapsed_s, 3),
    }
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def _write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main(argv):
    if len(argv) != 4:
        print("usage: python -X utf8 make_plot.py <raw.csv> <design.json> <output_dir>",
              file=sys.stderr)
        return 2
    t0 = time.time()
    raw_path, design_path, out_dir = argv[1], argv[2], argv[3]
    os.makedirs(out_dir, exist_ok=True)

    design = read_design(design_path)
    groups = [str(g) for g in (design.get("groups") or [])]
    if not groups:
        print("design.groups is empty", file=sys.stderr)
        return 2
    raw_scale = str(design.get("scale", "linear")).lower()
    scale = raw_scale if raw_scale in ("linear", "log") else "linear"
    raw_error_bar = str(design.get("error_bar", "SEM")).upper()
    error_bar = raw_error_bar if raw_error_bar in ("SD", "SEM", "CI95") else "SEM"
    paired = bool(design.get("paired", False))
    cols = design.get("columns") or {}
    has_tech = bool(cols.get("technical"))
    case_id = str(design.get("case_id") or os.path.splitext(os.path.basename(design_path))[0])

    try:
        observations, read_stats = read_raw(raw_path, design)
    except (OSError, ValueError) as exc:
        print("cannot read input: %s" % exc, file=sys.stderr)
        return 1
    values, n_dropped_log = aggregate(observations, scale)
    dropped_units = []
    kept_units = None
    if paired:
        values, kept_units, dropped_units = apply_paired(values, groups)

    stats = compute_group_stats(values, groups, scale, error_bar)

    limits, uncertainty = [], []
    if raw_scale not in ("linear", "log"):
        limits.append("unknown scale %r; fell back to linear" % (raw_scale,))
    if raw_error_bar not in ("SD", "SEM", "CI95"):
        limits.append("unknown error_bar %r; fell back to SEM" % (raw_error_bar,))
    if not str(design.get("unit_name") or "").strip():
        limits.append("design.unit_name missing; caption uses 'biological units'")
    if n_dropped_log:
        uncertainty.append("%d non-positive measurement(s) dropped on the log scale" % n_dropped_log)
    if paired and dropped_units:
        uncertainty.append("%d unit(s) excluded from all groups (missing in at least one group)"
                           % len(dropped_units))
    if read_stats.get("rows_invalid_value"):
        uncertainty.append("%d row(s) with non-numeric values skipped"
                           % read_stats["rows_invalid_value"])
    if read_stats.get("rows_group_excluded"):
        uncertainty.append("%d row(s) outside the target groups were excluded"
                           % read_stats["rows_group_excluded"])
    if read_stats.get("rows_missing_value"):
        uncertainty.append("%d row(s) with missing values skipped"
                           % read_stats["rows_missing_value"])
    for s in stats:
        if s["n"] == 0:
            limits.append("group %r has no valid observations" % s["group"])
        elif s["n"] == 1:
            limits.append("group %r has n=1; no error bar can be computed" % s["group"])

    svg_path = os.path.join(out_dir, "figure.svg")
    png_path = os.path.join(out_dir, "figure.png")
    fig_error = None
    try:
        make_figure(svg_path, png_path, groups, stats, scale, paired, design, kept_units)
        if (not os.path.isfile(svg_path) or os.path.getsize(svg_path) == 0
                or not os.path.isfile(png_path) or os.path.getsize(png_path) == 0):
            fig_error = "figure files were not written"
    except Exception as exc:  # keep caption/result even when plotting is unavailable
        fig_error = "%s: %s" % (type(exc).__name__, exc)

    if fig_error:
        limits.append("figure generation failed: %s" % fig_error)
        uncertainty.append("figure.svg and figure.png are missing; install matplotlib "
                           "(see references/setup-guide.md) and rerun")

    caption = build_caption(design, groups, stats, scale, error_bar, paired, has_tech)
    _write_text(os.path.join(out_dir, "caption.txt"), caption)

    status = "success"
    reasons = []
    if any(s["n"] == 0 for s in stats):
        status = "partial"
        reasons.append("at least one group has no valid observations")
    elif any(s["n"] == 1 for s in stats):
        status = "partial"
        reasons.append("at least one group has n=1 and cannot show an error bar")
    if fig_error:
        status = "partial"
        reasons.append("figure generation failed (%s)" % fig_error)
    if status == "success":
        status_reason = "all requested groups have valid observations and all outputs were written"
    else:
        status_reason = "; ".join(reasons)

    write_result(out_dir, case_id, raw_path, design_path, groups, stats, scale, error_bar,
                 paired, has_tech, read_stats, n_dropped_log, dropped_units, status,
                 status_reason, limits, uncertainty, time.time() - t0)
    if fig_error:
        print("make_plot.py: figure generation failed: %s" % fig_error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
