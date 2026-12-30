"""Editable SVG writer for recovered curves and bars.

Every label is a real <text> element and every data object is a real vector
primitive (<polyline> for curves, <rect> for bars). No <image> element is ever
emitted, so the output cannot be a raster wrapper.
"""
import math


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _fmt(v, sig=6):
    if v is None:
        return "none"
    if isinstance(v, str):
        return v
    if v == 0:
        return "0"
    av = abs(v)
    if av >= 1e5 or av < 1e-3:
        return ("%." + str(max(0, sig - 1)) + "e") % v
    digits = max(0, sig - 1 - int(math.floor(math.log10(av))))
    s = ("%." + str(digits) + "f") % v
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def _nice_step(span, count):
    if span <= 0:
        return 1.0
    raw = span / max(1, count)
    mag = 10.0 ** math.floor(math.log10(raw))
    for m in (1.0, 2.0, 2.5, 5.0, 10.0):
        if raw <= m * mag:
            return m * mag
    return 10.0 * mag


def nice_ticks(lo, hi, count=6):
    if hi <= lo:
        hi = lo + 1.0
    step = _nice_step(hi - lo, count)
    start = math.ceil(lo / step - 1e-9) * step
    ticks = []
    v = start
    guard = 0
    while v <= hi + step * 0.5 and guard < 100:
        ticks.append(round(v, 12))
        v += step
        guard += 1
    if len(ticks) < 2:
        ticks = [lo, hi]
    return ticks


def _log_ticks(lo, hi):
    if lo <= 0:
        lo = 1e-6
    l0 = math.floor(math.log10(lo))
    l1 = math.ceil(math.log10(hi))
    ticks = [10.0 ** e for e in range(l0, l1 + 1)]
    ticks = [t for t in ticks if lo * 0.999 <= t <= hi * 1.001]
    if len(ticks) < 2:
        ticks = [lo, hi]
    return ticks


def _slug(s):
    out = "".join(ch if ch.isalnum() else "-" for ch in str(s).lower())
    out = "-".join(p for p in out.split("-") if p)
    return out or "series"


def _data_ranges(canon, series_out):
    xlo = xhi = ylo = yhi = None
    if canon["x"].get("range"):
        xlo, xhi = canon["x"]["range"]
    if canon["y"].get("range"):
        ylo, yhi = canon["y"]["range"]
    xs = []
    ys = []
    for so in series_out:
        for (x, y) in so["points"]:
            if math.isfinite(x) and math.isfinite(y):
                xs.append(x)
                ys.append(y)
    if xlo is None or xhi is None:
        if xs:
            xlo, xhi = min(xs), max(xs)
            pad = (xhi - xlo) * 0.04 or 1.0
            xlo -= pad
            xhi += pad
        else:
            xlo, xhi = 0.0, 1.0
    if ylo is None or yhi is None:
        if ys:
            ylo, yhi = min(ys), max(ys)
            pad = (yhi - ylo) * 0.08 or 1.0
            ylo -= pad
            yhi += pad
        else:
            ylo, yhi = 0.0, 1.0
    if xhi <= xlo:
        xhi = xlo + 1.0
    if yhi <= ylo:
        yhi = ylo + 1.0
    return (xlo, xhi), (ylo, yhi)


def render_svg(canon, series_out, chart_type, image_info=None, width=760, height=540):
    (xlo, xhi), (ylo, yhi) = _data_ranges(canon, series_out)
    yscale = canon["y"].get("scale", "linear")
    log_y = yscale == "log" and ylo > 0 and yhi > 0
    ML, MR, MT, MB = 86.0, 40.0, 52.0, 70.0
    PW, PH = width - ML - MR, height - MT - MB
    B = MT + PH
    R = ML + PW

    def px(x):
        return ML + (x - xlo) / (xhi - xlo) * PW

    def py(y):
        if log_y:
            if y <= 0:
                y = ylo * 1e-3
            f = (math.log10(y) - math.log10(ylo)) / (math.log10(yhi) - math.log10(ylo))
        else:
            f = (y - ylo) / (yhi - ylo)
        return B - f * PH

    # ticks
    xt = [t["value"] for t in canon["x"].get("ticks", []) if t.get("value") is not None]
    yt = [t["value"] for t in canon["y"].get("ticks", []) if t.get("value") is not None]
    if len(xt) < 2 or any(t < xlo - 1e-9 or t > xhi + 1e-9 for t in xt):
        xt = nice_ticks(xlo, xhi, 6)
    if len(yt) < 2:
        yt = _log_ticks(ylo, yhi) if log_y else nice_ticks(ylo, yhi, 5)

    xlabel = canon["x"].get("label") or "x"
    ylabel = canon["y"].get("label") or "y"
    title = canon.get("title") or "Recovered figure"
    parts = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
                 'font-family="DejaVu Sans, Arial, Helvetica, sans-serif" font-size="13">' % (width, height, width, height))
    parts.append('<title>%s</title>' % _esc(title))
    desc = "Editable raster-to-vector recovery. Every label is a text element; every series is a polyline or rect vector object."
    if image_info:
        desc += " source=%s" % image_info
    parts.append('<desc>%s</desc>' % _esc(desc))
    parts.append('<rect id="background" x="0" y="0" width="%d" height="%d" fill="#ffffff"/>' % (width, height))
    parts.append('<g id="axes">')
    parts.append('<rect id="plot-frame" x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" '
                 'stroke="#222222" stroke-width="1.5"/>' % (ML, MT, PW, PH))
    # x ticks + labels
    parts.append('<g id="x-ticks">')
    for i, v in enumerate(xt):
        X = px(v)
        parts.append('<line id="xtick-line-%d" x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#222222" stroke-width="1"/>' % (i, X, B, X, B + 6))
        parts.append('<text id="xtick-label-%d" x="%.2f" y="%.2f" text-anchor="middle" fill="#222222">%s</text>' % (i, X, B + 22, _esc(_fmt(v))))
    parts.append('</g>')
    parts.append('<g id="y-ticks">')
    for i, v in enumerate(yt):
        Y = py(v)
        parts.append('<line id="ytick-line-%d" x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#222222" stroke-width="1"/>' % (i, ML - 6, Y, ML, Y))
        parts.append('<text id="ytick-label-%d" x="%.2f" y="%.2f" text-anchor="end" fill="#222222">%s</text>' % (i, ML - 10, Y + 4, _esc(_fmt(v))))
    parts.append('</g>')
    parts.append('<text id="x-axis-label" x="%.2f" y="%.2f" text-anchor="middle" font-size="15" fill="#111111">%s</text>' % (ML + PW / 2, height - 18, _esc(xlabel)))
    parts.append('<text id="y-axis-label" x="20.00" y="%.2f" text-anchor="middle" font-size="15" fill="#111111" '
                 'transform="rotate(-90 20.00 %.2f)">%s</text>' % (MT + PH / 2, MT + PH / 2, _esc(ylabel)))
    parts.append('<text id="figure-title" x="%.2f" y="26.00" text-anchor="middle" font-size="16" fill="#111111">%s</text>' % (ML + PW / 2, _esc(title)))
    parts.append('</g>')

    # series
    parts.append('<g id="series">')
    legend_items = []
    for si, so in enumerate(series_out):
        s = so["series"]
        name = s.get("name") or ("series_%d" % (si + 1))
        color = s.get("color") or "#1f77b4"
        pts = so["points"]
        slug = _slug(name)
        ctype = so.get("chart_type") or chart_type
        if ctype == "bar":
            parts.append('<g id="series-%d-%s" data-series="%s" data-chart="bar">' % (si, slug, _esc(name)))
            centers = [p[0] for p in pts]
            if len(centers) >= 2:
                spacings = sorted(centers[i + 1] - centers[i] for i in range(len(centers) - 1))
                spacing = spacings[len(spacings) // 2]
            else:
                spacing = (xhi - xlo) / 6.0
            bw = max(1.0, abs(px(xlo + spacing) - px(xlo)) * 0.62)
            base_y = py(max(ylo, 0.0) if not log_y else ylo)
            for pi, (xv, yv) in enumerate(pts):
                X = px(xv)
                Y = py(yv)
                rect_y = min(Y, base_y)
                rect_h = abs(base_y - Y)
                if rect_h < 0.5:
                    rect_h = 0.5
                parts.append('<rect id="series-%d-bar-%d" x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s" stroke="none"/>'
                             % (si, pi, X - bw / 2.0, rect_y, bw, rect_h, _esc(color)))
            parts.append('</g>')
        else:
            if pts:
                d = " ".join("%.2f,%.2f" % (px(x), py(y)) for x, y in pts)
                parts.append('<polyline id="series-%d-%s" data-series="%s" data-chart="line" fill="none" '
                             'stroke="%s" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="%s"/>'
                             % (si, slug, _esc(name), _esc(color), d))
            else:
                parts.append('<g id="series-%d-%s" data-series="%s" data-chart="line" data-empty="true"></g>'
                             % (si, slug, _esc(name)))
        legend_items.append((name, color, ctype))
    parts.append('</g>')

    # legend
    parts.append('<g id="legend">')
    lx = R - 150.0
    ly = MT + 14.0
    for li, (name, color, ctype) in enumerate(legend_items):
        yy = ly + li * 20.0
        if ctype == "bar":
            parts.append('<rect id="legend-swatch-%d" x="%.2f" y="%.2f" width="22" height="10" fill="%s"/>' % (li, lx, yy - 8, _esc(color)))
        else:
            parts.append('<line id="legend-swatch-%d" x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="2.5"/>' % (li, lx, yy - 3, lx + 22, yy - 3, _esc(color)))
        parts.append('<text id="legend-label-%d" x="%.2f" y="%.2f" font-size="12" fill="#222222">%s</text>' % (li, lx + 28, yy + 1, _esc(name)))
    parts.append('</g>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"
