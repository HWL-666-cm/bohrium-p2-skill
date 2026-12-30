"""Normalize heterogeneous meta.json files into one canonical structure.

The challenge statement only promises that meta.json carries axis ticks,
axis types, axis names, and series names/colors/chart types. Real files may
use different key spellings, nesting, or color formats, so this module accepts
aliases and records every default it had to assume in ``notes``.
"""
import re

NAMED_COLORS = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (214, 39, 40),
    "green": (44, 160, 44), "blue": (31, 119, 180), "orange": (255, 127, 14),
    "purple": (148, 103, 189), "brown": (140, 86, 75), "pink": (227, 119, 194),
    "gray": (127, 127, 127), "grey": (127, 127, 127), "cyan": (23, 190, 207),
    "magenta": (227, 119, 194), "olive": (188, 189, 34), "yellow": (255, 215, 0),
    "navy": (0, 0, 128), "teal": (0, 128, 128), "lime": (0, 255, 0),
    "maroon": (128, 0, 0), "gold": (255, 165, 0), "silver": (192, 192, 192),
    "darkred": (139, 0, 0), "darkblue": (0, 0, 139), "darkgreen": (0, 100, 0),
    "lightblue": (135, 206, 250), "lightgreen": (144, 238, 144),
    "royalblue": (65, 105, 225), "steelblue": (70, 130, 180),
    "firebrick": (178, 34, 34), "forestgreen": (34, 139, 34),
    "crimson": (220, 20, 60), "coral": (255, 127, 80), "indigo": (75, 0, 130),
    "violet": (238, 130, 238), "tomato": (255, 99, 71), "turquoise": (64, 224, 208),
}


def parse_color(value):
    """Return (r, g, b) or None for hex strings, rgb lists, or named colors."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            vals = [int(round(float(v))) for v in value[:3]]
            if all(0 <= v <= 255 for v in vals):
                return tuple(vals)
        except Exception:
            return None
    if isinstance(value, dict):
        for k in ("hex", "value", "color", "rgb", "rgba"):
            if k in value:
                return parse_color(value[k])
        return None
    if not isinstance(value, str):
        return None
    s = value.strip().lower()
    if not s:
        return None
    if s in NAMED_COLORS:
        return NAMED_COLORS[s]
    m = re.match(r"^#?([0-9a-f]{3})$", s)
    if m:
        h = m.group(1)
        return tuple(int(c * 2, 16) for c in h)
    m = re.match(r"^#?([0-9a-f]{6})$", s)
    if m:
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    m = re.match(r"^rgba?\(([^)]+)\)$", s)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        if len(parts) >= 3:
            try:
                return tuple(int(round(float(p))) for p in parts[:3])
            except Exception:
                return None
    m = re.match(r"^([a-z]+)\s*\(?\)$", s)
    return None


def rgb_to_hex(rgb):
    if not rgb:
        return "not_reported"
    return "#%02x%02x%02x" % (int(rgb[0]) & 255, int(rgb[1]) & 255, int(rgb[2]) & 255)


def _pick(d, keys, default=None):
    if not isinstance(d, dict):
        return default
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    # case-insensitive fallback
    low = {str(k).lower(): v for k, v in d.items()}
    for k in keys:
        kl = str(k).lower()
        if kl in low and low[kl] is not None:
            return low[kl]
    return default


def _to_float(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace(",", "").replace("−", "-").replace("–", "-")
        if s.endswith("%"):
            try:
                return float(s[:-1]) / 100.0
            except Exception:
                return None
        try:
            return float(s)
        except Exception:
            return None
    return None


def _parse_range(d, notes, tag):
    rng = _pick(d, ["range", "limits", "lim", "domain", "min_max", "bounds", "extent", "interval"])
    if isinstance(rng, dict):
        lo = _to_float(_pick(rng, ["min", "lo", "lower", "start", "from", "left"]))
        hi = _to_float(_pick(rng, ["max", "hi", "upper", "end", "to", "right"]))
        if lo is not None and hi is not None:
            return [lo, hi]
    if isinstance(rng, (list, tuple)) and len(rng) >= 2:
        lo, hi = _to_float(rng[0]), _to_float(rng[1])
        if lo is not None and hi is not None:
            return [lo, hi]
    lo = _to_float(_pick(d, ["min", "vmin", "lower", "start", "lo"]))
    hi = _to_float(_pick(d, ["max", "vmax", "upper", "end", "hi"]))
    if lo is not None and hi is not None:
        return [lo, hi]
    return None


def _parse_ticks(d, notes, tag):
    raw = _pick(d, ["ticks", "tick_values", "major_ticks", "tick_labels", "labels",
                    "categories", "tick", "ticktext", "tickvals", "xticks", "yticks"])
    if raw is None:
        return []
    out = []
    if isinstance(raw, dict):
        # parallel arrays, e.g. {"values": [...], "labels": [...]}
        vals = _pick(raw, ["values", "value", "ticks", "positions", "pos", "x", "v"])
        labs = _pick(raw, ["labels", "label", "text", "names", "texts"])
        pxs = _pick(raw, ["pixels", "px", "positions_px", "pixel", "pos_px"])
        if isinstance(vals, (list, tuple)):
            for i, v in enumerate(vals):
                label = str(labs[i]) if isinstance(labs, (list, tuple)) and i < len(labs) else None
                px = _to_float(pxs[i]) if isinstance(pxs, (list, tuple)) and i < len(pxs) else None
                fv = _to_float(v)
                out.append({"value": fv, "label": label if label is not None else (str(v) if fv is None else None),
                            "pixel": px})
        return out
    if not isinstance(raw, (list, tuple)):
        return []
    for item in raw:
        if isinstance(item, dict):
            fv = _to_float(_pick(item, ["value", "v", "tick", "val", "x", "num", "number", "at"]))
            lab = _pick(item, ["label", "text", "name", "title", "str", "category"])
            px = _to_float(_pick(item, ["pixel", "px", "position_px", "position", "pos", "coord", "p"]))
            out.append({"value": fv, "label": str(lab) if lab is not None else (str(fv) if fv is not None else None),
                        "pixel": px})
        else:
            fv = _to_float(item)
            out.append({"value": fv, "label": str(item) if fv is None else None, "pixel": None})
    return out


def _parse_scale(d, notes, tag):
    raw = _pick(d, ["scale", "axis_scale", "transform", "mode", "type", "axis_type", "log", "is_log", "log_scale"])
    is_log = _pick(d, ["is_log", "log", "log_scale"])
    if isinstance(is_log, bool) and is_log:
        return "log"
    if isinstance(raw, bool):
        return "log" if raw else "linear"
    if raw is None:
        return "linear"
    s = str(raw).strip().lower()
    if any(w in s for w in ("log", "对数", "log10", "ln")):
        return "log"
    if any(w in s for w in ("fraction", "ratio", "normal", "relative", "proportion", "比例", "归一", "相对高度")):
        return "fraction"
    return "linear"


def _parse_axis(obj, notes, tag):
    axis = {"label": "", "unit": "", "scale": "linear", "range": None, "ticks": []}
    if obj is None:
        notes.append("%s axis missing; assuming linear with no ticks" % tag)
        return axis
    if isinstance(obj, str):
        axis["label"] = obj
        return axis
    if isinstance(obj, (list, tuple)):
        axis["ticks"] = _parse_ticks({"ticks": obj}, notes, tag)
        return axis
    if not isinstance(obj, dict):
        notes.append("%s axis has unexpected type %s" % (tag, type(obj).__name__))
        return axis
    label = _pick(obj, ["label", "name", "title", "axis_label", "label_en", "label_zh", "text", "caption"])
    unit = _pick(obj, ["unit", "units", "unit_label", "quantity_unit"])
    if label is not None:
        axis["label"] = str(label)
    if unit is not None:
        axis["unit"] = str(unit)
        if axis["unit"] and axis["unit"] not in axis["label"]:
            axis["label"] = ("%s (%s)" % (axis["label"], axis["unit"])).strip() if axis["label"] else axis["unit"]
    axis["scale"] = _parse_scale(obj, notes, tag)
    axis["range"] = _parse_range(obj, notes, tag)
    axis["ticks"] = _parse_ticks(obj, notes, tag)
    px = _pick(obj, ["pixel_range", "px_range", "frame_px", "pixel_span", "pixel_limits"])
    if isinstance(px, (list, tuple)) and len(px) >= 2:
        a, b = _to_float(px[0]), _to_float(px[1])
        if a is not None and b is not None:
            axis["pixel_range"] = [a, b]
    # If only tick values exist, they may define the range ends.
    if axis["range"] is None:
        vals = [t["value"] for t in axis["ticks"] if t["value"] is not None]
        if len(vals) >= 2:
            axis["range"] = [min(vals), max(vals)]
            notes.append("%s range inferred from tick values extremes" % tag)
    return axis


def _normalize_type(v):
    if v is None:
        return "unknown"
    s = str(v).strip().lower()
    if any(w in s for w in ("bar", "column", "竖棒", "柱")):
        return "bar"
    if any(w in s for w in ("line", "curve", "折线", "曲线", "polyline", "plot")):
        return "line"
    return "unknown"


def normalize_meta(meta):
    """Return (canonical_dict, notes_list)."""
    notes = []
    if not isinstance(meta, dict):
        notes.append("meta.json is not an object; using empty defaults")
        meta = {}
    blank = {"label": "", "unit": "", "scale": "linear", "range": None, "ticks": []}
    canon = {"title": "", "chart_type": "unknown", "x": dict(blank), "y": dict(blank),
             "series": [], "pixel_hints": {}, "notes": notes}

    title = _pick(meta, ["title", "figure_title", "caption", "chart_title", "name"])
    if title is not None:
        canon["title"] = str(title)
    ctype = _normalize_type(_pick(meta, ["chart_type", "plot_type", "figure_type", "chart", "diagram", "kind", "type"]))
    canon["chart_type"] = ctype

    xobj = _pick(meta, ["x_axis", "xaxis", "x", "horizontal_axis", "xAxis", "x_axis_info"])
    yobj = _pick(meta, ["y_axis", "yaxis", "y", "vertical_axis", "yAxis", "y_axis_info"])
    if isinstance(meta.get("axes"), dict):
        xobj = xobj if xobj is not None else _pick(meta["axes"], ["x", "x_axis", "horizontal"])
        yobj = yobj if yobj is not None else _pick(meta["axes"], ["y", "y_axis", "vertical"])
    canon["x"] = _parse_axis(xobj, notes, "x")
    canon["y"] = _parse_axis(yobj, notes, "y")

    # pixel hints at root
    hints = {}
    frame = _pick(meta, ["frame", "plot_area", "plot_box", "bbox", "axes_box", "axis_box", "plot_region"])
    if isinstance(frame, dict):
        x0 = _to_float(_pick(frame, ["left", "x0", "x_min", "xmin"]))
        y0 = _to_float(_pick(frame, ["top", "y0", "y_min", "ymin"]))
        x1 = _to_float(_pick(frame, ["right", "x1", "x_max", "xmax"]))
        y1 = _to_float(_pick(frame, ["bottom", "y1", "y_max", "ymax"]))
        if None not in (x0, y0, x1, y1):
            hints["frame"] = [x0, y0, x1, y1]
    elif isinstance(frame, (list, tuple)) and len(frame) >= 4:
        vals = [_to_float(v) for v in frame[:4]]
        if all(v is not None for v in vals):
            hints["frame"] = vals
    cal = _pick(meta, ["calibration", "pixel_calibration", "pixel_map"])
    if isinstance(cal, dict):
        for axname in ("x", "y"):
            sub = cal.get(axname)
            if isinstance(sub, dict):
                a = _to_float(_pick(sub, ["pixel_start", "px0", "pixel_min", "start_px"]))
                b = _to_float(_pick(sub, ["pixel_end", "px1", "pixel_max", "end_px"]))
                if a is not None and b is not None:
                    hints[axname + "_pixel_range"] = [a, b]
    canon["pixel_hints"] = hints

    series_raw = _pick(meta, ["series", "data_series", "curves", "lines", "bars", "datasets", "items", "groups"])
    color_map = _pick(meta, ["series_colors", "colors", "colour_map", "palette_map", "color_map"])
    series = []
    if isinstance(series_raw, dict):
        series_raw = [{"name": k, "color": v} for k, v in series_raw.items()]
    if isinstance(series_raw, list):
        for i, item in enumerate(series_raw):
            entry = {"name": "", "color": None, "rgb": None, "chart_type": "unknown"}
            if isinstance(item, str):
                entry["name"] = item
            elif isinstance(item, dict):
                name = _pick(item, ["name", "label", "label_zh", "id", "series", "title", "key", "legend"])
                entry["name"] = str(name) if name is not None else ("series_%d" % (i + 1))
                col = _pick(item, ["color", "colour", "hex", "stroke", "fill", "line_color", "marker_color", "c"])
                entry["rgb"] = parse_color(col)
                entry["chart_type"] = _normalize_type(
                    _pick(item, ["chart_type", "type", "kind", "style", "shape", "geometry", "form"]))
                entry["points"] = item.get("data") or item.get("points") or item.get("values")
            else:
                entry["name"] = "series_%d" % (i + 1)
            if entry["rgb"] is None and isinstance(color_map, dict):
                for key in (entry["name"], str(i)):
                    if key in color_map:
                        entry["rgb"] = parse_color(color_map[key])
                        break
            if entry["rgb"] is not None:
                entry["color"] = rgb_to_hex(entry["rgb"])
            series.append(entry)
    if not series:
        notes.append("no series list found in meta; series colors will be discovered from pixels")
    canon["series"] = series

    # Chart type fallback: any explicit series type decides; else unknown
    if canon["chart_type"] == "unknown":
        stypes = {s["chart_type"] for s in series if s["chart_type"] != "unknown"}
        if len(stypes) == 1:
            canon["chart_type"] = stypes.pop()
    # drop bulky raw point arrays from the canonical structure (not needed for drawing)
    for s in series:
        s.pop("points", None)
    return canon, notes
