"""Plot-structure recovery: frame detection, axis calibration, series extraction.

Pure standard library. All geometry is expressed in the original image's pixel
coordinates (origin at the top-left, y pointing down).
"""
import math
import re


# ---------------------------------------------------------------------------
# dark mask and geometry helpers
# ---------------------------------------------------------------------------

def build_dark_mask(rgb, w, h, bg_luma):
    """Dark, low-saturation pixels: candidate axes, ticks, and text."""
    thr = int(max(55, min(165, bg_luma * 0.62)))
    dark = bytearray(w * h)
    for i in range(w * h):
        r = rgb[i * 3]
        g = rgb[i * 3 + 1]
        b = rgb[i * 3 + 2]
        mx = r if r > g else g
        if b > mx:
            mx = b
        mn = r if r < g else g
        if b < mn:
            mn = b
        if mx - mn <= 70:
            luma = (r * 299 + g * 587 + b * 114) // 1000
            if luma <= thr:
                dark[i] = 1
    return dark


def estimate_background(rgb, w, h):
    """Most common quantized color along the image border."""
    counts = {}
    step = max(1, (w + h) // 400)
    coords = []
    for x in range(0, w, step):
        coords.append((x, 0))
        coords.append((x, h - 1))
    for y in range(0, h, step):
        coords.append((0, y))
        coords.append((w - 1, y))
    for (x, y) in coords:
        i = (y * w + x) * 3
        key = (rgb[i] >> 3, rgb[i + 1] >> 3, rgb[i + 2] >> 3)
        counts[key] = counts.get(key, 0) + 1
    best = max(counts.items(), key=lambda kv: kv[1])[0]
    # refine with mean of matching pixels
    sr = sg = sb = n = 0
    for (x, y) in coords:
        i = (y * w + x) * 3
        if (rgb[i] >> 3, rgb[i + 1] >> 3, rgb[i + 2] >> 3) == best:
            sr += rgb[i]
            sg += rgb[i + 1]
            sb += rgb[i + 2]
            n += 1
    if n == 0:
        return (255, 255, 255)
    return (sr // n, sg // n, sb // n)


def _longest_run(flags, n):
    best_len = 0
    best_start = 0
    best_end = 0
    cur_len = 0
    cur_start = 0
    for i in range(n):
        if flags[i]:
            if cur_len == 0:
                cur_start = i
            cur_len += 1
            if cur_len > best_len:
                best_len = cur_len
                best_start = cur_start
                best_end = i
        else:
            cur_len = 0
    return best_len, best_start, best_end


def find_straight_lines(dark, w, h, min_frac=0.28):
    """Detect long horizontal/vertical dark runs and merge adjacent rows/cols."""
    raw_h = []
    for y in range(h):
        base = y * w
        row = dark[base:base + w]
        ln, s, e = _longest_run(row, w)
        if ln >= min_frac * w:
            raw_h.append((y, s, e, ln))
    raw_v = []
    for x in range(w):
        col = dark[x::w]
        ln, s, e = _longest_run(col, h)
        if ln >= min_frac * h:
            raw_v.append((x, s, e, ln))

    def merge(raw):
        lines = []
        for pos, s, e, ln in raw:
            joined = False
            if lines and pos - lines[-1]["last"] <= 2:
                L = lines[-1]
                prev_s = sum(L["ss"]) / len(L["ss"])
                prev_e = sum(L["ee"]) / len(L["ee"])
                if not (e < prev_s - 4 or s > prev_e + 4):
                    L["last"] = pos
                    L["ys"].append(pos)
                    L["ss"].append(s)
                    L["ee"].append(e)
                    L["lens"].append(ln)
                    joined = True
            if not joined:
                lines.append({"last": pos, "ys": [pos], "ss": [s], "ee": [e], "lens": [ln]})
        out = []
        for L in lines:
            ys = sorted(L["ys"])
            ss = sorted(L["ss"])
            ee = sorted(L["ee"])
            out.append({
                "pos": sum(ys) / len(ys),
                "pos_start": ys[0],
                "pos_end": ys[-1],
                "s": sum(ss) / len(ss),
                "e": sum(ee) / len(ee),
                "len": sum(L["lens"]) / len(L["lens"]),
                "thickness": len(ys),
            })
        return out

    return merge(raw_h), merge(raw_v)


def _frame_from_lines(hlines, vlines, w, h, notes):
    if not hlines or not vlines:
        raise ValueError("no axis-like long lines found (h=%d v=%d)" % (len(hlines), len(vlines)))
    bottom_cands = [L for L in hlines if L["pos"] > 0.30 * h]
    bottom = max(bottom_cands or hlines, key=lambda L: L["len"])
    top_cands = [L for L in hlines if L["pos"] < bottom["pos"] - 0.05 * h]
    top = min(top_cands, key=lambda L: L["pos"]) if top_cands else None
    left_cands = [L for L in vlines if L["pos"] < 0.6 * w]
    left = min(left_cands or vlines, key=lambda L: L["pos"])
    right_cands = [L for L in vlines if L["pos"] > left["pos"] + 0.05 * w]
    right = max(right_cands, key=lambda L: L["pos"]) if right_cands else None

    x0 = left["pos"]
    x1 = right["pos"] if right is not None else max(bottom["e"], left["pos"] + 0.1 * w)
    y1 = bottom["pos"]
    y0 = top["pos"] if top is not None else left["s"]
    if top is None:
        notes.append("no top frame line found; using left axis top end")
    if right is None:
        notes.append("no right frame line found; using bottom axis right end")
    x0, x1, y0, y1 = float(x0), float(x1), float(y0), float(y1)
    if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
        raise ValueError("detected frame is invalid: %s" % str((x0, y0, x1, y1)))
    if (x1 - x0) < 0.12 * w or (y1 - y0) < 0.12 * h:
        raise ValueError("detected frame too small: %s" % str((x0, y0, x1, y1)))
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1,
            "has_top": top is not None, "has_right": right is not None,
            "bottom_span": [bottom["s"], bottom["e"]], "left_span": [left["s"], left["e"]]}


def _nonbg_mask(rgb, w, h, bg, tol=26):
    mask = bytearray(w * h)
    br, bgc, bb = bg
    for i in range(w * h):
        r = rgb[i * 3]
        g = rgb[i * 3 + 1]
        b = rgb[i * 3 + 2]
        if abs(r - br) + abs(g - bgc) + abs(b - bb) > tol:
            mask[i] = 1
    return mask


def find_frame(dark, w, h, hints=None, notes=None, rgb=None, bg=None):
    """Locate the plotting rectangle; tolerant to L-shaped and light-framed axes."""
    notes = notes if notes is not None else []
    if hints and hints.get("frame"):
        x0, y0, x1, y1 = [float(v) for v in hints["frame"][:4]]
        if 0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h:
            notes.append("frame taken from meta pixel hints")
            return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "mode": "meta_hint"}
    hlines, vlines = find_straight_lines(dark, w, h)
    try:
        frame = _frame_from_lines(hlines, vlines, w, h, notes)
        frame["mode"] = "detected_dark"
        return frame
    except ValueError:
        pass
    if rgb is not None and bg is not None:
        nonbg = _nonbg_mask(rgb, w, h, bg)
        hlines2, vlines2 = find_straight_lines(nonbg, w, h, min_frac=0.22)
        if hlines2 and vlines2:
            notes.append("no dark frame lines; using non-background grid/axis lines instead")
            frame = _frame_from_lines(hlines2, vlines2, w, h, notes)
            frame["mode"] = "detected_light"
            return frame
    raise ValueError("no frame could be detected (dark lines h=%d v=%d)" % (len(hlines), len(vlines)))


# ---------------------------------------------------------------------------
# tick marks
# ---------------------------------------------------------------------------

def _run_centers(flags, offset=0, min_len=1):
    centers = []
    n = len(flags)
    i = 0
    while i < n:
        if flags[i]:
            j = i
            while j + 1 < n and flags[j + 1]:
                j += 1
            if j - i + 1 >= min_len:
                centers.append(offset + (i + j) / 2.0)
            i = j + 1
        else:
            i += 1
    return centers


def detect_tick_marks(dark, w, h, frame):
    """Return candidate tick pixel centers for the x and y axes (both sides)."""
    x0, y0, x1, y1 = frame["x0"], frame["y0"], frame["x1"], frame["y1"]
    xi0, xi1 = int(round(x0)), int(round(x1))
    yi0, yi1 = int(round(y0)), int(round(y1))
    res = {"x_out": [], "x_in": [], "y_out": [], "y_in": []}

    def band_columns(y_from, y_to):
        y_from = max(0, int(y_from))
        y_to = min(h - 1, int(y_to))
        if y_to < y_from:
            return []
        flags = []
        for x in range(max(0, xi0 - 2), min(w, xi1 + 3)):
            c = 0
            for y in range(y_from, y_to + 1):
                if dark[y * w + x]:
                    c += 1
            flags.append(c >= max(1, (y_to - y_from + 1) // 2))
        return _run_centers(flags, offset=max(0, xi0 - 2) + 0.5, min_len=1)

    def band_rows(x_from, x_to):
        x_from = max(0, int(x_from))
        x_to = min(w - 1, int(x_to))
        if x_to < x_from:
            return []
        flags = []
        for y in range(max(0, yi0 - 2), min(h, yi1 + 3)):
            c = 0
            for x in range(x_from, x_to + 1):
                if dark[y * w + x]:
                    c += 1
            flags.append(c >= max(1, (x_to - x_from + 1) // 2))
        return _run_centers(flags, offset=max(0, yi0 - 2) + 0.5, min_len=1)

    res["x_out"] = band_columns(yi1 + 2, yi1 + 6)
    res["x_in"] = band_columns(yi0 + 2, yi0 + 6)
    res["y_out"] = band_rows(xi0 - 6, xi0 - 2)
    res["y_in"] = band_rows(xi1 + 2, xi1 + 6)
    return res


def choose_ticks(ticks, expected_count):
    """Pick the tick set (outward/inward) closest to the expected count."""
    out_c = len(ticks.get("x_out", []))
    in_c = len(ticks.get("x_in", []))
    if expected_count:
        if out_c == expected_count:
            x = ticks["x_out"]
        elif in_c == expected_count:
            x = ticks["x_in"]
        else:
            x = ticks["x_out"] if abs(out_c - expected_count) <= abs(in_c - expected_count) else ticks["x_in"]
        out_y = len(ticks.get("y_out", []))
        in_y = len(ticks.get("y_in", []))
        if out_y == expected_count:
            y = ticks["y_out"]
        elif in_y == expected_count:
            y = ticks["y_in"]
        else:
            y = ticks["y_out"] if abs(out_y - expected_count) <= abs(in_y - expected_count) else ticks["y_in"]
        return x, y
    x = ticks["x_out"] if out_c >= in_c else ticks["x_in"]
    y = ticks["y_out"] if len(ticks["y_out"]) >= len(ticks["y_in"]) else ticks["y_in"]
    return x, y


# ---------------------------------------------------------------------------
# calibration
# ---------------------------------------------------------------------------

def _linfit(xs, ys):
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    a = sxy / sxx
    b = my - a * mx
    pred = [a * x + b for x in xs]
    ss_res = sum((y - p) ** 2 for y, p in zip(ys, pred))
    ss_tot = sum((y - my) ** 2 for y in ys)
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    max_res = max(abs(y - p) for y, p in zip(ys, pred)) if n else 0.0
    return a, b, r2, max_res


def build_calibration(frame, axis, axis_pixels_from_ticks, axis_name, notes):
    """Return dict with mapping kind/params and diagnostics.

    Mapping kinds:
      linear  -> value = a * pixel + b
      log10   -> log10(value) = a * pixel + b
      fraction-> value = a * pixel + b   (axis-normalised height fraction)
    """
    ticks_meta = list(axis.get("ticks") or [])
    with_vals = [t for t in ticks_meta if t.get("value") is not None]
    scale = axis.get("scale", "linear")
    rng = axis.get("range")
    diag = {"axis": axis_name, "scale": scale, "mode": "uninitialized",
            "n_meta_ticks": len(ticks_meta), "n_detected_tick_pixels": len(axis_pixels_from_ticks or [])}

    # 1) meta already provides tick pixel positions
    px_pairs = [(t["pixel"], t["value"]) for t in with_vals if t.get("pixel") is not None]
    if len(px_pairs) >= 2:
        px = [p for p, _ in px_pairs]
        if scale == "log":
            if all(v > 0 for _, v in px_pairs):
                fit = _linfit(px, [math.log10(v) for _, v in px_pairs])
                if fit:
                    a, b, r2, mr = fit
                    diag.update(mode="meta_tick_pixels", a=a, b=b, r2=r2, max_residual=mr)
                    return diag
        else:
            fit = _linfit(px, [v for _, v in px_pairs])
            if fit:
                a, b, r2, mr = fit
                diag.update(mode="meta_tick_pixels", a=a, b=b, r2=r2, max_residual=mr)
                return diag

    # 2) detected tick marks matched to meta tick values by position order
    det = sorted(axis_pixels_from_ticks or [])
    vals_sorted = sorted(with_vals, key=lambda t: t["value"])
    matched = False
    if len(det) >= 2 and len(det) == len(vals_sorted):
        # y axis pixel order is top->bottom so values are reversed when the axis ascends upward
        pairs = list(zip(det, [t["value"] for t in vals_sorted]))
        if axis_name == "y":
            # y values normally grow upward (pixel row decreases). Evaluate both
            # pairings and prefer the one with a negative slope and best fit.
            candidates = []
            for cand in (pairs, list(zip(det, [t["value"] for t in reversed(vals_sorted)]))):
                xs = [p for p, _ in cand]
                if scale == "log" and not all(v > 0 for _, v in cand):
                    continue
                fit = _linfit(xs, [math.log10(v) if scale == "log" else v for _, v in cand])
                if fit:
                    a, b, r2, mr = fit
                    if r2 >= 0.999:
                        candidates.append((a, b, r2, mr))
            if candidates:
                negatives = [c for c in candidates if c[0] < 0]
                chosen = negatives[0] if negatives else candidates[0]
                a, b, r2, mr = chosen
                diag.update(mode="tick_matched", kind="log10" if scale == "log" else "linear",
                            a=a, b=b, r2=r2, max_residual=mr)
                return diag
        else:
            xs = [p for p, _ in pairs]
            if scale == "log":
                if all(v > 0 for _, v in pairs):
                    fit = _linfit(xs, [math.log10(v) for _, v in pairs])
                    kind = "log10"
                else:
                    fit = None
                    kind = "linear"
            else:
                fit = _linfit(xs, [v for _, v in pairs])
                kind = "linear"
            if fit:
                a, b, r2, mr = fit
                if r2 >= 0.999:
                    diag.update(mode="tick_matched", kind=kind, a=a, b=b, r2=r2, max_residual=mr)
                    return diag

    # 2b) categorical x ticks: ordinal index mapped across matched tick marks
    if (axis_name == "x" and len(ticks_meta) >= 2 and all(t.get("value") is None for t in ticks_meta)
            and len(det) == len(ticks_meta) and len(det) >= 2):
        a = (len(ticks_meta) - 1.0) / (det[-1] - det[0])
        b = -a * det[0]
        diag.update(mode="categorical_tick_matched", kind="linear", a=a, b=b, r2=1.0, max_residual=0.0,
                    x_kind="category_index", categories=[t.get("label") or str(i) for i, t in enumerate(ticks_meta)])
        return diag

    # 3) frame edges mapped to the declared axis range
    if rng and len(rng) == 2 and rng[0] != rng[1]:
        px0, px1 = ((frame["y0"], frame["y1"]) if axis_name == "y" else (frame["x0"], frame["x1"]))
        v0, v1 = rng[0], rng[1]
        if axis_name == "y":
            # range[0] is the bottom value of the y axis, range[1] is the top value
            v_bottom, v_top = rng[0], rng[1]
            if scale == "log" and v_bottom > 0 and v_top > 0:
                a = (math.log10(v_top) - math.log10(v_bottom)) / (px0 - px1)
                b = math.log10(v_top) - a * px0
                diag.update(mode="range_frame", kind="log10", a=a, b=b, r2=None, max_residual=None)
                return diag
            a = (v_top - v_bottom) / (px0 - px1)
            b = v_top - a * px0
            diag.update(mode="range_frame", kind="linear", a=a, b=b, r2=None, max_residual=None)
            return diag
        if scale == "log" and v0 > 0 and v1 > 0:
            a = (math.log10(v1) - math.log10(v0)) / (px1 - px0)
            b = math.log10(v0) - a * px0
            diag.update(mode="range_frame", kind="log10", a=a, b=b, r2=None, max_residual=None)
            return diag
        a = (v1 - v0) / (px1 - px0)
        b = v0 - a * px0
        diag.update(mode="range_frame", kind="linear", a=a, b=b, r2=None, max_residual=None)
        return diag

    # 4) fallback: normalised pixel coordinate, flagged as low confidence
    notes.append("%s axis has neither usable ticks nor range; values are normalised pixel fractions" % axis_name)
    px0, px1 = ((frame["y0"], frame["y1"]) if axis_name == "y" else (frame["x0"], frame["x1"]))
    if axis_name == "y":
        a = -1.0 / (px1 - px0)
        b = px1 / (px1 - px0)
    else:
        a = 1.0 / (px1 - px0)
        b = -px0 / (px1 - px0)
    diag.update(mode="normalized_fallback", kind="linear", a=a, b=b, r2=None, max_residual=None)
    return diag


def apply_calibration(cal, pixel):
    kind = cal.get("kind")
    raw = cal["a"] * pixel + cal["b"]
    if kind == "log10":
        return 10.0 ** raw
    return raw


# ---------------------------------------------------------------------------
# palette discovery and series extraction
# ---------------------------------------------------------------------------

def _quantize(rgb, w, h, frame):
    x0, y0, x1, y1 = [int(round(v)) for v in (frame["x0"], frame["y0"], frame["x1"], frame["y1"])]
    counts = {}
    step = 1
    for y in range(y0 + 1, y1, step):
        base = y * w
        for x in range(x0 + 1, x1, step):
            i = (base + x) * 3
            r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
            mx = max(r, g, b)
            mn = min(r, g, b)
            if mx - mn < 42:  # skip neutral background/grid/axes
                continue
            key = (r >> 4, g >> 4, b >> 4)
            c = counts.get(key)
            if c is None:
                counts[key] = [1, r, g, b]
            else:
                c[0] += 1
                c[1] += r
                c[2] += g
                c[3] += b
    if not counts:
        return []
    clusters = []
    for key, (n, sr, sg, sb) in counts.items():
        clusters.append({"n": n, "rgb": (sr // n, sg // n, sb // n)})
    clusters.sort(key=lambda c: -c["n"])
    # merge close clusters (JPEG artifacts split one series across bins)
    merged = []
    for c in clusters:
        for m in merged:
            d = math.sqrt(sum((a - b) ** 2 for a, b in zip(c["rgb"], m["rgb"])))
            if d < 48:
                tot = m["n"] + c["n"]
                m["rgb"] = tuple(int((m["rgb"][k] * m["n"] + c["rgb"][k] * c["n"]) / tot) for k in range(3))
                m["n"] = tot
                break
        else:
            merged.append(dict(c))
    return merged


def _color_dist(rgb, i, col):
    dr = rgb[i] - col[0]
    dg = rgb[i + 1] - col[1]
    db = rgb[i + 2] - col[2]
    return dr * dr + dg * dg + db * db


def _series_rgb_list(canon, merged, notes):
    series = []
    for s in canon.get("series") or []:
        rgb = s.get("rgb")
        if rgb is not None:
            series.append({"name": s.get("name") or "series", "rgb": tuple(rgb),
                           "chart_type": s.get("chart_type") or canon.get("chart_type") or "unknown",
                           "color_source": "meta"})
    if series:
        return series
    # color discovery when meta lacks usable colors
    for i, c in enumerate(merged[:8]):
        series.append({"name": "series_%d" % (i + 1), "rgb": c["rgb"],
                       "chart_type": canon.get("chart_type") or "unknown", "color_source": "detected"})
    if series:
        notes.append("series colors were discovered from image pixels (meta had none)")
    return series


def _adaptive_tolerance(series, bg):
    tols = []
    for s in series:
        col = s["rgb"]
        sep = 255.0
        for o in series:
            if o is s:
                continue
            d = math.sqrt(sum((a - b) ** 2 for a, b in zip(col, o["rgb"])))
            sep = min(sep, d)
        d_bg = math.sqrt(sum((a - b) ** 2 for a, b in zip(col, bg)))
        sep = min(sep, d_bg)
        tol = max(22.0, min(96.0, sep * 0.42))
        tols.append(tol)
    return tols


def extract_series(rgb, w, h, dark, frame, xcal, ycal, canon, series, notes):
    """Classify pixels per series and return dict name -> list of (x, y) points."""
    x0, y0, x1, y1 = frame["x0"], frame["y0"], frame["x1"], frame["y1"]
    ix0, ix1 = int(round(x0)) + 1, int(round(x1)) - 1
    iy0, iy1 = int(round(y0)) + 1, int(round(y1)) - 1
    bg = estimate_background(rgb, w, h)
    tols = _adaptive_tolerance(series, bg)
    cols = list(range(ix0, ix1 + 1))
    classified = {}
    for si, s in enumerate(series):
        classified[si] = {}

    # single pass: assign pixels to the closest series color within tolerance
    for y in range(iy0, iy1 + 1):
        base = y * w
        for x in cols:
            idx = base + x
            if dark[idx]:
                continue
            i = idx * 3
            best = -1
            best_d = None
            for si, s in enumerate(series):
                col = s["rgb"]
                dr = rgb[i] - col[0]
                dg = rgb[i + 1] - col[1]
                db = rgb[i + 2] - col[2]
                d2 = dr * dr + dg * dg + db * db
                if d2 <= tols[si] * tols[si] and (best_d is None or d2 < best_d):
                    best = si
                    best_d = d2
            if best >= 0:
                classified[best].setdefault(x, []).append(y)

    chart_type = canon.get("chart_type") or "unknown"
    # heuristic when the statement leaves chart type ambiguous
    if chart_type == "unknown":
        fills = []
        for si in range(len(series)):
            per_col = classified[si]
            if not per_col:
                fills.append(0.0)
                continue
            thick = [len(v) for v in per_col.values()]
            fills.append(sum(1 for t in thick if t >= 4) / max(1, len(thick)))
        chart_type = "bar" if fills and sum(fills) / len(fills) > 0.55 else "line"
        notes.append("chart type inferred from pixel coverage: %s" % chart_type)

    out = []
    for si, s in enumerate(series):
        st = s.get("chart_type")
        if st in ("line", "bar"):
            ctype = st
        else:
            ctype = chart_type
        per_col = classified[si]
        if not per_col:
            out.append({"series": s, "chart_type": ctype, "points": [], "n_columns": 0, "coverage": 0.0})
            continue
        if ctype == "bar":
            points = _bars_from_columns(per_col, xcal, ycal, x0, x1, y1)
        else:
            points = _lines_from_columns(per_col, xcal, ycal)
        out.append({"series": s, "chart_type": ctype, "points": points,
                    "n_columns": len(per_col), "coverage": len(per_col) / max(1, len(cols))})
    return out, chart_type


def _group_runs(ys, gap=2):
    runs = []
    cur = [ys[0]]
    for y in ys[1:]:
        if y - cur[-1] <= gap:
            cur.append(y)
        else:
            runs.append(cur)
            cur = [y]
    runs.append(cur)
    return runs


def _lines_from_columns(per_col, xcal, ycal):
    cols = sorted(per_col)
    pts = []
    prev = None
    for x in cols:
        runs = _group_runs(sorted(per_col[x]))
        chosen = None
        if prev is None:
            chosen = max(runs, key=len)
        else:
            def dist(r):
                return abs(sum(r) / len(r) - prev) + 0.05 * (1.0 / len(r))
            chosen = min(runs, key=dist)
        yc = sum(chosen) / len(chosen)
        prev = yc
        xv = apply_calibration(xcal, x)
        yv = apply_calibration(ycal, yc)
        pts.append((xv, yv, x, yc))
    # Ramer-Douglas-Peucker simplification in pixel space
    dense = pts
    simple = _rdp(pts, 0.75) if len(pts) > 2 else pts
    # keep a readable, still shape-faithful sampling density for near-straight curves
    target = min(24, len(dense))
    if len(simple) < target and len(dense) >= target:
        sampled = []
        for i in range(target):
            sampled.append(dense[int(round(i * (len(dense) - 1) / float(target - 1)))])
        simple = sampled
    return [(p[0], p[1]) for p in simple]


def _rdp(pts, eps):
    # iterative RDP on index range
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        ax, ay = pts[a][2], pts[a][3]
        bx, by = pts[b][2], pts[b][3]
        dx, dy = bx - ax, by - ay
        den = math.hypot(dx, dy)
        best_i = -1
        best_d = -1.0
        for i in range(a + 1, b):
            px, py = pts[i][2], pts[i][3]
            if den == 0:
                d = math.hypot(px - ax, py - ay)
            else:
                d = abs(dy * (px - ax) - dx * (py - ay)) / den
            if d > best_d:
                best_d = d
                best_i = i
        if best_d > eps and best_i > 0:
            keep[best_i] = True
            stack.append((a, best_i))
            stack.append((best_i, b))
    return [p for p, k in zip(pts, keep) if k]


def _bars_from_columns(per_col, xcal, ycal, x0, x1, y1):
    cols = sorted(per_col)
    if not cols:
        return []
    clusters = []
    cur = [cols[0]]
    for x in cols[1:]:
        if x - cur[-1] <= 2:
            cur.append(x)
        else:
            clusters.append(cur)
            cur = [x]
    clusters.append(cur)
    pts = []
    for cl in clusters:
        if len(cl) < 2:
            continue
        top = min(min(per_col[x]) for x in cl)
        bottom = max(max(per_col[x]) for x in cl)
        xc = (cl[0] + cl[-1]) / 2.0
        xv = apply_calibration(xcal, xc)
        yv = apply_calibration(ycal, top)
        pts.append((xv, yv, cl[0], cl[-1], top, bottom))
    # dedupe overlapping clusters (adjacent series are separated already by color)
    return [(p[0], p[1]) for p in pts]


def summarize_points(points):
    if not points:
        return {"n_points": 0, "x_range": "not_available", "y_range": "not_available"}
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return {"n_points": len(points),
            "x_range": [round(min(xs), 6), round(max(xs), 6)],
            "y_range": [round(min(ys), 6), round(max(ys), 6)]}
