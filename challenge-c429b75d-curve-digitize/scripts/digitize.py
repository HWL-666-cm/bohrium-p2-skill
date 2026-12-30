#!/usr/bin/env python3
"""Recover data from a curve image and redraw it as an editable SVG.

Usage:
    digitize.py <image> <meta.json> <output_dir>

Outputs written into <output_dir>:
    data.csv    header: series,x,y
    figure.svg  fully editable vector redraw (text + vector data objects)
    result.json structured record of calibration, series, checks, limitations
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import imgio          # noqa: E402
import meta_norm      # noqa: E402
import plot_rules     # noqa: E402
import svg_writer     # noqa: E402


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt_num(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    av = abs(v)
    if av != 0 and (av >= 1e7 or av < 1e-5):
        return "%.6e" % v
    s = "%.6g" % v
    if "e" not in s and "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def _clean(obj):
    """Replace None with an explicit sentinel so result.json never has nulls."""
    if obj is None:
        return "not_available"
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    return obj


def write_outputs(outdir, canon, series_out, chart_type, cal_x, cal_y, frame,
                  image_meta, checks, uncertainties, limitations, status, extra_notes):
    os.makedirs(outdir, exist_ok=True)
    csv_path = os.path.join(outdir, "data.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["series", "x", "y"])
        for so in series_out:
            name = so["series"].get("name") or "series"
            for (x, y) in so["points"]:
                w.writerow([name, fmt_num(x), fmt_num(y)])

    svg = svg_writer.render_svg(
        canon, series_out, chart_type,
        image_info="%s (%dx%d)" % (image_meta.get("image_name", ""), image_meta.get("width", 0), image_meta.get("height", 0)))
    svg_path = os.path.join(outdir, "figure.svg")
    with open(svg_path, "w", encoding="utf-8") as fh:
        fh.write(svg)

    checks = dict(checks)
    checks["svg_contains_image_element"] = ("<image" in svg)
    checks["svg_text_element_count"] = svg.count("<text")
    checks["svg_polyline_count"] = svg.count("<polyline")
    checks["svg_rect_count"] = svg.count("<rect")
    checks["csv_rows"] = sum(len(so["points"]) for so in series_out)
    checks["series_found"] = len([so for so in series_out if so["points"]])

    series_json = []
    for si, so in enumerate(series_out):
        s = so["series"]
        summ = plot_rules.summarize_points(so["points"])
        series_json.append({
            "name": s.get("name") or ("series_%d" % (si + 1)),
            "color": s.get("color") or meta_norm.rgb_to_hex(s.get("rgb")),
            "color_source": s.get("color_source", "meta"),
            "chart_type": so.get("chart_type"),
            "n_points": summ["n_points"],
            "x_range": summ["x_range"],
            "y_range": summ["y_range"],
            "column_coverage": round(float(so.get("coverage", 0.0)), 4),
        })

    result = {
        "status": status,
        "task": "curve_image_data_recovery_and_editable_redraw",
        "inputs": image_meta,
        "chart_type": chart_type,
        "calibration": {
            "frame_px": [round(frame["x0"], 2), round(frame["y0"], 2), round(frame["x1"], 2), round(frame["y1"], 2)] if frame else "not_available",
            "frame_mode": frame.get("mode") if frame else "not_available",
            "x": {k: v for k, v in cal_x.items() if k in ("scale", "mode", "kind", "a", "b", "r2", "n_meta_ticks", "n_detected_tick_pixels", "x_kind", "categories")},
            "y": {k: v for k, v in cal_y.items() if k in ("scale", "mode", "kind", "a", "b", "r2", "n_meta_ticks", "n_detected_tick_pixels", "x_kind", "categories")},
        },
        "series": series_json,
        "outputs": {"data_csv": "data.csv", "figure_svg": "figure.svg"},
        "checks": checks,
        "uncertainties": uncertainties,
        "limitations": limitations,
        "notes": extra_notes,
        "method": {
            "script": "scripts/digitize.py",
            "pipeline": ["decode image", "normalize meta", "detect frame", "match ticks", "calibrate axes",
                         "classify series colors", "sample per column", "simplify polyline", "emit CSV + editable SVG"],
            "vector_output": "text elements plus polyline/rect data objects; no raster embedding",
            "values": "visual estimates read from the raster image, not recovered raw measurements",
        },
    }
    with open(os.path.join(outdir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(_clean(result), fh, ensure_ascii=False, indent=2)
    return result


def run(image_path, meta_path, outdir):
    notes = []
    uncertainties = []
    limitations = []
    os.makedirs(outdir, exist_ok=True)

    meta_raw = {}
    if meta_path and os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8-sig") as fh:
                meta_raw = json.load(fh)
        except Exception as exc:
            notes.append("meta.json could not be parsed: %s" % str(exc)[:160])
            meta_raw = {}
    else:
        notes.append("meta.json missing; meta defaults used")

    canon, mnotes = meta_norm.normalize_meta(meta_raw)
    notes.extend(mnotes)

    image_meta = {"image": os.path.basename(image_path), "meta": os.path.basename(meta_path) if meta_path else "not_provided",
                  "image_sha256": sha256_file(image_path) if os.path.exists(image_path) else "not_available",
                  "meta_sha256": sha256_file(meta_path) if meta_path and os.path.exists(meta_path) else "not_available"}
    try:
        w, h, rgb, decoder_log = imgio.load_image(image_path)
    except Exception as exc:
        limitations.append("image decode failed: %s" % str(exc)[:200])
        image_meta.update({"width": 0, "height": 0, "decoder": "failed"})
        return write_outputs(outdir, canon, [], canon.get("chart_type") or "unknown",
                             {"mode": "failed"}, {"mode": "failed"}, None, image_meta,
                             {}, [], limitations, "partial", notes)
    image_meta.update({"width": w, "height": h, "decoder": ";".join(decoder_log)})
    if not any(l.startswith("decoder=") for l in decoder_log):
        notes.append("image decoded with: %s" % "; ".join(decoder_log))

    bg = plot_rules.estimate_background(rgb, w, h)
    bg_luma = (bg[0] * 299 + bg[1] * 587 + bg[2] * 114) / 1000.0
    dark = plot_rules.build_dark_mask(rgb, w, h, bg_luma)

    try:
        frame = plot_rules.find_frame(dark, w, h, hints=canon.get("pixel_hints"), notes=notes, rgb=rgb, bg=bg)
    except Exception as exc:
        limitations.append("frame detection failed: %s" % str(exc)[:200])
        return write_outputs(outdir, canon, [], canon.get("chart_type") or "unknown",
                             {"mode": "failed"}, {"mode": "failed"}, None, image_meta,
                             {"frame_found": False}, uncertainties, limitations, "partial", notes)

    ticks = plot_rules.detect_tick_marks(dark, w, h, frame)
    nx_meta = len([t for t in canon["x"].get("ticks", []) if t.get("value") is not None])
    ny_meta = len([t for t in canon["y"].get("ticks", []) if t.get("value") is not None])
    x_tick_px = ticks["x_out"] if (not nx_meta or abs(len(ticks["x_out"]) - nx_meta) <= abs(len(ticks["x_in"]) - nx_meta)) else ticks["x_in"]
    y_tick_px = ticks["y_out"] if (not ny_meta or abs(len(ticks["y_out"]) - ny_meta) <= abs(len(ticks["y_in"]) - ny_meta)) else ticks["y_in"]

    cal_x = plot_rules.build_calibration(frame, canon["x"], x_tick_px, "x", notes)
    cal_y = plot_rules.build_calibration(frame, canon["y"], y_tick_px, "y", notes)

    if cal_x["mode"] == "normalized_fallback":
        uncertainties.append("x axis calibration is a normalized pixel fallback; numeric x values are approximate")
    if cal_y["mode"] == "normalized_fallback":
        uncertainties.append("y axis calibration is a normalized pixel fallback; numeric y values are approximate")
    if cal_x["mode"] == "range_frame":
        uncertainties.append("x ticks were not uniquely matched; calibration assumes the declared range spans the frame edges")
    if cal_y["mode"] == "range_frame":
        uncertainties.append("y ticks were not uniquely matched; calibration assumes the declared range spans the frame edges")
    if cal_x.get("x_kind") == "category_index":
        uncertainties.append("x values are 0-based category indices; category labels follow meta tick order")

    merged = plot_rules._quantize(rgb, w, h, frame)
    series = plot_rules._series_rgb_list(canon, merged, notes)
    if not series:
        limitations.append("no series colors found in meta or image")
        return write_outputs(outdir, canon, [], canon.get("chart_type") or "unknown",
                             cal_x, cal_y, frame, image_meta, {"frame_found": True},
                             uncertainties, limitations, "partial", notes)

    series_out, chart_type = plot_rules.extract_series(rgb, w, h, dark, frame, cal_x, cal_y, canon, series, notes)
    canon["chart_type"] = chart_type

    for si, so in enumerate(series_out):
        if not so["points"]:
            uncertainties.append("series '%s' yielded no pixels inside the frame" % (so["series"].get("name") or si))
        elif so.get("coverage", 1.0) < 0.35:
            uncertainties.append("series '%s' covers only %.0f%% of pixel columns; gaps remain" % (
                so["series"].get("name") or si, 100 * so.get("coverage", 0.0)))
    if chart_type not in ("line", "bar"):
        uncertainties.append("chart type could not be determined from meta or heuristic")
    limitations.append("recovered values are visual estimates from the raster image; they are not the original measurements")
    limitations.append("overlapping series of similar color or curves crossing inside a glyph may be partially misassigned")

    checks = {"frame_found": True}
    good_cal = all(c["mode"] in ("tick_matched", "meta_tick_pixels", "range_frame", "categorical_tick_matched")
                   for c in (cal_x, cal_y))
    any_points = any(so["points"] for so in series_out)
    status = "ok" if (good_cal and any_points and chart_type in ("line", "bar")) else "partial"
    if not any_points:
        limitations.append("no data points could be extracted")

    result = write_outputs(outdir, canon, series_out, chart_type, cal_x, cal_y, frame, image_meta,
                           checks, uncertainties, limitations, status, notes)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description="Digitize a curve image into data.csv and figure.svg")
    ap.add_argument("image", help="PNG or JPG path")
    ap.add_argument("meta", help="meta.json path")
    ap.add_argument("outdir", help="output directory")
    args = ap.parse_args(argv)
    try:
        result = run(args.image, args.meta, args.outdir)
    except Exception as exc:
        os.makedirs(args.outdir, exist_ok=True)
        limitation = "unexpected failure: %s" % str(exc)[:200]
        with open(os.path.join(args.outdir, "data.csv"), "w", encoding="utf-8") as fh:
            fh.write("series,x,y\n")
        with open(os.path.join(args.outdir, "figure.svg"), "w", encoding="utf-8") as fh:
            fh.write('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="120">'
                     '<text x="10" y="40">recovery failed: %s</text></svg>\n' % limitation.replace("<", "&lt;"))
        with open(os.path.join(args.outdir, "result.json"), "w", encoding="utf-8") as fh:
            json.dump({"status": "partial", "task": "curve_image_data_recovery_and_editable_redraw",
                       "limitations": [limitation], "trace": traceback.format_exc()[-1500:]}, fh, ensure_ascii=False, indent=2)
        print(json.dumps({"status": "partial", "error": limitation}, ensure_ascii=False))
        return 0
    summary = {"status": result.get("status"), "chart_type": result.get("chart_type"),
               "series": [s["name"] for s in result.get("series", [])],
               "csv_rows": result.get("checks", {}).get("csv_rows")}
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
