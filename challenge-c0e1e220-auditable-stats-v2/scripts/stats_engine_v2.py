#!/usr/bin/env python3
"""Deterministic statistical analysis runner for scientific data cases.

Reads /input/case.json and the real data files next to it, performs cleaning,
assumption checks, descriptive/inferential statistics, effect sizes, confidence
intervals and multiple-comparison control, and writes auditable artifacts under
/app/output including result.json with every output_contract field populated.

No prepared answers, no hardcoded dataset values, no fabricated measurements.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import sqlite3
import statistics
import sys
from collections import Counter, OrderedDict
from datetime import datetime, timezone

try:
    import numpy as np
except Exception:
    np = None
try:
    import scipy.stats as st
except Exception:
    st = None
try:
    import pandas as pd
except Exception:
    pd = None

SEED = 20261202
ALPHA = 0.05


# ---------------------------------------------------------------- utilities
def _json_safe(obj):
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, (int, float)):
        if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
            return None
        return obj
    if hasattr(obj, "item"):
        try:
            return _json_safe(obj.item())
        except Exception:
            pass
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_json_safe(v) for v in obj]
    return str(obj)


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(_json_safe(obj), f, ensure_ascii=False, indent=2, sort_keys=False)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def finite(vals):
    out = []
    for v in vals:
        try:
            x = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(x):
            out.append(x)
    return out


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def sd(xs, ddof=1):
    return statistics.stdev(xs) if len(xs) > ddof else None


def median(xs):
    return statistics.median(xs) if xs else None


def quantile(xs, q):
    if not xs:
        return None
    s = sorted(xs)
    pos = (len(s) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return s[lo]
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def iqr(xs):
    q1, q3 = quantile(xs, 0.25), quantile(xs, 0.75)
    return None if q1 is None or q3 is None else q3 - q1


def is_numeric_column(values):
    nonblank = [v for v in values if v is not None and str(v).strip() != ""]
    if not nonblank:
        return False
    ok = 0
    for v in nonblank[:500]:
        try:
            float(v)
            ok += 1
        except (TypeError, ValueError):
            return False
    return ok > 0


# ------------------------------------------------------------------ loading
GENERATED_PREFIXES = ("cleaned_table", "descriptive_statistics", "result.json",
                      "provenance.json", "analysis_summary.md", "figures")


def discover_inputs(input_dir, out_dir=None):
    found = []
    out_abs = os.path.abspath(out_dir) if out_dir else None
    for dp, dns, fns in os.walk(input_dir):
        dns[:] = sorted(d for d in dns if not d.startswith(".") and d != "figures")
        for fn in sorted(fns):
            if fn.startswith(".") or fn.startswith(GENERATED_PREFIXES):
                continue
            p = os.path.join(dp, fn)
            if out_abs and os.path.abspath(p).startswith(out_abs + os.sep):
                continue
            found.append(p)
    return found


def load_table(path):
    """Return (rows, columns, source_kind, meta). Rows are list of dict."""
    ext = os.path.splitext(path)[1].lower()
    rows, cols, kind, meta = [], [], os.path.basename(path), {}
    if ext in (".db", ".sqlite", ".sqlite3"):
        con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
        try:
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            meta["tables"] = {}
            for t in tables:
                q = 'SELECT * FROM "%s"' % t.replace('"', '""')
                cur = con.execute(q)
                tcols = [d[0] for d in cur.description]
                trows = [dict(zip(tcols, r)) for r in cur.fetchall()]
                meta["tables"][t] = {"columns": tcols, "n_rows": len(trows)}
                if len(trows) > len(rows) and tcols:
                    rows, cols, kind = trows, tcols, "sqlite:%s" % t
        finally:
            con.close()
        return rows, cols, kind, meta
    if ext in (".json", ".jsonl"):
        with open(path, "r", encoding="utf-8-sig") as f:
            raw = f.read()
        try:
            data = json.loads(raw)
        except Exception:
            data = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if isinstance(data, list) and data and isinstance(data[0], dict):
            rows = data
            cols = list(OrderedDict.fromkeys(k for r in rows for k in r.keys()))
        elif isinstance(data, dict):
            meta["top_keys"] = list(data.keys())
            for k, v in data.items():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    rows = v
                    cols = list(OrderedDict.fromkeys(c for r in rows for c in r.keys()))
                    meta["selected_key"] = k
                    break
        return rows, cols, "json", meta
    if ext in (".csv", ".tsv", ".txt", ".dat"):
        delim = "\t" if ext == ".tsv" else None
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            sample = f.read(8192)
            f.seek(0)
            if delim is None:
                try:
                    delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
                except Exception:
                    delim = ","
            reader = csv.DictReader(f, delimiter=delim)
            cols = list(reader.fieldnames or [])
            for r in reader:
                rows.append(dict(r))
        return rows, cols, "delimited(%s)" % repr(delim), meta
    if ext in (".xlsx", ".xls") and pd is not None:
        df = pd.read_excel(path)
        return df.to_dict("records"), [str(c) for c in df.columns], "excel", meta
    return rows, cols, "unsupported", meta


def normalize_cell(v):
    if v is None:
        return None
    s = str(v).strip()
    if s == "" or s.lower() in ("na", "n/a", "nan", "null", "none", "-", "--"):
        return None
    return s


# ------------------------------------------------------------------ cleaning
def profile_table(rows, cols, source):
    n = len(rows)
    profile = {"source": source, "n_rows": n, "n_columns": len(cols), "columns": {}}
    numeric_cols, categorical_cols = [], []
    for c in cols:
        vals = [normalize_cell(r.get(c)) for r in rows]
        present = [v for v in vals if v is not None]
        missing = n - len(present)
        num = is_numeric_column(present)
        nums = finite(present) if num else []
        info = {
            "dtype": "numeric" if num else "categorical",
            "n_present": len(present),
            "n_missing": missing,
            "missing_fraction": round(missing / n, 6) if n else 0.0,
            "n_unique": len(set(present)),
        }
        if num and nums:
            q1, q3 = quantile(nums, 0.25), quantile(nums, 0.75)
            iqr_val = q3 - q1 if q1 is not None and q3 is not None else 0.0
            lo, hi = (q1 - 1.5 * iqr_val, q3 + 1.5 * iqr_val) if iqr_val > 0 else (None, None)
            outliers = [x for x in nums if (lo is not None and (x < lo or x > hi))]
            info.update({
                "mean": mean(nums), "sd": sd(nums), "median": median(nums),
                "min": min(nums), "max": max(nums), "q1": q1, "q3": q3,
                "iqr": iqr_val, "iqr_fence_low": lo, "iqr_fence_high": hi,
                "n_iqr_outliers": len(outliers),
                "outlier_fraction": round(len(outliers) / len(nums), 6),
            })
            numeric_cols.append(c)
        else:
            counts = {}
            for v in present:
                counts[v] = counts.get(v, 0) + 1
            info["top_values"] = sorted(counts.items(), key=lambda kv: -kv[1])[:10]
            categorical_cols.append(c)
        profile["columns"][c] = info
    # duplicate rows
    seen = {}
    dup_idx = []
    for i, r in enumerate(rows):
        key = json.dumps([normalize_cell(r.get(c)) for c in cols], ensure_ascii=False)
        if key in seen:
            dup_idx.append({"row_index": i, "first_seen": seen[key]})
        else:
            seen[key] = i
    profile["duplicate_rows"] = {"n": len(dup_idx), "examples": dup_idx[:20]}
    profile["numeric_columns"] = numeric_cols
    profile["categorical_columns"] = categorical_cols
    return profile


# ---------------------------------------------------------------- statistics
def _norm_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 200, 3e-12, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return h


def _betai(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                  + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _t_sf(t, df):
    """Two-sided Student t p-value."""
    if df <= 0:
        return None
    x = df / (df + t * t)
    return min(1.0, max(0.0, _betai(df / 2.0, 0.5, x)))


def _f_sf(f, df1, df2):
    if df1 <= 0 or df2 <= 0:
        return 1.0
    if f <= 0:
        return 1.0
    x = df2 / (df2 + df1 * f)
    return min(1.0, max(0.0, _betai(df2 / 2.0, df1 / 2.0, x)))


def _chi2_sf(chi2, df):
    if st is not None:
        return float(st.chi2.sf(chi2, df))
    if chi2 <= 0 or df <= 0:
        return 1.0
    # Wilson-Hilferty approximation
    z = ((chi2 / df) ** (1.0 / 3.0) - (1.0 - 2.0 / (9.0 * df))) / math.sqrt(2.0 / (9.0 * df))
    return max(0.0, min(1.0, 1.0 - _norm_cdf(z)))


def pearson_r(xs, ys):
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    xs, ys = xs[:n], ys[:n]
    mx, my = mean(xs), mean(ys)
    sx, sy = sd(xs), sd(ys)
    if not sx or not sy:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / ((n - 1) * sx * sy)


def ranks(vals):
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def spearman_rho(xs, ys):
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    return pearson_r(ranks(xs[:n]), ranks(ys[:n]))


def bootstrap_ci(xs, stat_fn, alpha=ALPHA, n_boot=4000, seed=SEED):
    if len(xs) < 2:
        return None
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        sample = [xs[rng.randrange(len(xs))] for _ in range(len(xs))]
        v = stat_fn(sample)
        if v is not None and math.isfinite(v):
            vals.append(v)
    if len(vals) < 100:
        return None
    return [quantile(vals, alpha / 2.0), quantile(vals, 1.0 - alpha / 2.0)]


def descriptive(xs, seed=SEED):
    xs = finite(xs)
    n = len(xs)
    if n == 0:
        return {"n": 0, "status": "no_valid_values"}
    m, s = mean(xs), sd(xs)
    se = s / math.sqrt(n) if s is not None else None
    tcrit = float(st.t.ppf(1 - ALPHA / 2, n - 1)) if (st is not None and n > 1) else 1.96
    ci_t = [m - tcrit * se, m + tcrit * se] if se is not None else None
    ci_boot = bootstrap_ci(xs, mean, seed=seed)
    return {
        "n": n, "mean": m, "sd": s, "se": se, "median": median(xs),
        "q1": quantile(xs, 0.25), "q3": quantile(xs, 0.75), "iqr": iqr(xs),
        "min": min(xs), "max": max(xs),
        "ci95_mean_t": ci_t, "ci95_mean_bootstrap": ci_boot,
        "ci_method": "t" if st is not None else "normal_approx",
    }


def _t_ppf_approx(p, df):
    """Cornish-Fisher inverse-t approximation for stdlib-only environments."""
    if df < 1:
        return 1.96
    z = math.sqrt(2.0) * _erfinv(2.0 * p - 1.0)
    z2, z3, z5 = z * z, z ** 3, z ** 5
    return (z + (z3 + z) / (4.0 * df)
            + (5.0 * z5 + 16.0 * z3 + 3.0 * z) / (96.0 * df * df)
            + (3.0 * z5 + 19.0 * z3 + 17.0 * z) / (384.0 * df ** 3))


def _erfinv(y):
    """Acklam's rational approximation for inverse error function."""
    sign = -1.0 if y < 0 else 1.0
    a = abs(y)
    t = 2.0 / (2.0 + a) * a  # small-a starter
    for _ in range(6):
        t = t - (math.erf(t) - a) / (2.0 / math.sqrt(math.pi) * math.exp(-t * t))
    return sign * t


def normality(xs):
    """Shapiro-Wilk when scipy exists; D'Agostino-Pearson K^2 in stdlib fallback."""
    xs = finite(xs)
    n = len(xs)
    if n < 3:
        return {"status": "insufficient_n", "n": n}
    out = {"n": n}
    if st is not None:
        try:
            W, p = st.shapiro(xs[:5000])
            out.update({"test": "shapiro_wilk", "statistic": float(W), "p_value": float(p),
                        "non_normal_at_0.05": bool(p < ALPHA), "backend": "scipy"})
        except Exception as e:
            out["error"] = str(e)
    m, s = mean(xs), sd(xs)
    if s and s > 0:
        skew = sum(((x - m) / s) ** 3 for x in xs) / n
        kurt = sum(((x - m) / s) ** 4 for x in xs) / n - 3.0
        out.update({"skewness": skew, "excess_kurtosis": kurt,
                    "abs_skew_gt_2": bool(abs(skew) > 2.0)})
        if "p_value" not in out and n >= 20:
            # D'Agostino-Pearson omnibus K^2 (normal approximation)
            se_s = math.sqrt(6.0 * n * (n - 1) / ((n - 2) * (n + 1) * (n + 3)))
            z_s = skew / se_s if se_s > 0 else 0.0
            se_k2 = 24.0 * n * (n - 1) ** 2 / ((n - 3) * (n - 2) * (n + 3) * (n + 5))
            z_k = (kurt + 6.0 / (n + 1)) / math.sqrt(se_k2) if se_k2 > 0 else 0.0
            k2 = z_s * z_s + z_k * z_k
            p = _chi2_sf(k2, 2)
            out.update({"test": "dagostino_pearson_k2", "statistic": float(k2),
                        "p_value": float(p), "non_normal_at_0.05": bool(p < ALPHA),
                        "backend": "stdlib_fallback",
                        "note": "moment-based omnibus test; use with n>=20 and interpret jointly with skew/kurtosis"})
    if "p_value" not in out:
        out.update({"test": "skew_kurtosis_heuristic", "p_value": "not_reported",
                    "backend": "stdlib_fallback",
                    "note": "n<20 or zero variance; rely on robust/nonparametric method selection"})
    return out


def levene(groups):
    """Median-centered Levene test with a full stdlib F-test fallback."""
    gs = [finite(g) for g in groups if len(finite(g)) >= 2]
    if len(gs) < 2:
        return {"status": "insufficient_groups"}
    k = len(gs)
    N = sum(len(g) for g in gs)
    if N <= k:
        return {"status": "insufficient_n"}
    zgroups = [[abs(x - median(g)) for x in g] for g in gs]
    grand = mean([x for zg in zgroups for x in zg])
    num = sum(len(zg) * (mean(zg) - grand) ** 2 for zg in zgroups)
    den = sum((x - mean(zg)) ** 2 for zg in zgroups for x in zg)
    W = ((N - k) / (k - 1)) * (num / den) if den > 0 else 0.0
    p = _f_sf(W, k - 1, N - k)
    return {"test": "levene_median", "statistic": float(W), "p_value": float(p),
            "df1": k - 1, "df2": N - k, "unequal_variance_at_0.05": bool(p < ALPHA),
            "backend": "scipy" if st is not None else "stdlib_fallback"}


def welch_or_student(xs, ys, alpha=ALPHA):
    xs, ys = finite(xs), finite(ys)
    nx, ny = len(xs), len(ys)
    if nx < 2 or ny < 2:
        return {"status": "insufficient_n", "n_x": nx, "n_y": ny}
    mx, my = mean(xs), mean(ys)
    vx, vy = sd(xs) ** 2, sd(ys) ** 2
    sp2 = ((nx - 1) * vx + (ny - 1) * vy) / (nx + ny - 2)
    pooled_sd = math.sqrt(sp2) if sp2 > 0 else None
    d = (mx - my) / pooled_sd if pooled_sd else None
    g = d * (1 - 3 / (4 * (nx + ny) - 9)) if d is not None else None
    # Welch
    denom = vx / nx + vy / ny
    if denom > 0:
        tw = (mx - my) / math.sqrt(denom)
        dfw = denom ** 2 / ((vx / nx) ** 2 / (nx - 1) + (vy / ny) ** 2 / (ny - 1))
    else:
        tw, dfw = None, None
    pw = _t_sf(tw, dfw) if tw is not None else None
    # Student
    se_p = math.sqrt(sp2 * (1.0 / nx + 1.0 / ny)) if sp2 > 0 else None
    ts = (mx - my) / se_p if se_p else None
    dfs = nx + ny - 2
    ps = _t_sf(ts, dfs) if ts is not None else None
    diff = mx - my
    ci = None
    if tw is not None and denom > 0:
        tcrit = float(st.t.ppf(1 - alpha / 2, dfw)) if st is not None else _t_ppf_approx(1 - alpha / 2, dfw)
        ci = [diff - tcrit * math.sqrt(denom), diff + tcrit * math.sqrt(denom)]
    return {
        "test": "welch_t", "backend": "scipy" if st is not None else "stdlib_fallback",
        "n_x": nx, "n_y": ny, "mean_x": mx, "mean_y": my, "mean_diff": diff,
        "mean_difference": diff, "ci95_difference_welch": ci,
        "variance_x": vx, "variance_y": vy, "pooled_sd": pooled_sd,
        "welch_t": tw, "welch_df": dfw, "welch_p_two_sided": pw,
        "student_t": ts, "student_df": dfs, "student_p_two_sided": ps,
        "recommended": "welch",
        "recommendation_reason": "Welch does not assume equal variances and is robust when group sizes differ",
        "cohens_d": d, "hedges_g": g,
        "effect_interpretation": ("negligible" if d is None or abs(d) < 0.2 else
                                  "small" if abs(d) < 0.5 else
                                  "medium" if abs(d) < 0.8 else "large"),
        "significant_at_0.05": bool(pw is not None and pw < alpha),
    }


def mann_whitney(xs, ys):
    xs, ys = finite(xs), finite(ys)
    n1, n2 = len(xs), len(ys)
    if n1 < 2 or n2 < 2:
        return {"status": "insufficient_n"}
    if st is not None:
        try:
            U, p = st.mannwhitneyu(xs, ys, alternative="two-sided")
            return {"test": "mann_whitney_u", "statistic": float(U),
                    "p_value": float(p), "rank_biserial_effect": float(2 * U / (n1 * n2) - 1),
                    "backend": "scipy"}
        except Exception as e:
            return {"status": "error", "error": str(e)}
    # Stdlib fallback: tie-corrected normal approximation
    combined = [(v, 0) for v in xs] + [(v, 1) for v in ys]
    r = ranks([v for v, _ in combined])
    r1 = sum(rv for rv, (_, g) in zip(r, combined) if g == 0)
    U1 = r1 - n1 * (n1 + 1) / 2.0
    U = min(U1, n1 * n2 - U1)
    N = n1 + n2
    mu = n1 * n2 / 2.0
    counts = Counter(v for v, _ in combined)
    tie = sum(t ** 3 - t for t in counts.values() if t > 1)
    var = (n1 * n2 / 12.0) * ((N + 1) - tie / (N * (N - 1)))
    z = (abs(U1 - mu) - 0.5) / math.sqrt(var) if var > 0 else 0.0
    p = 2.0 * (1.0 - _norm_cdf(z))
    return {"test": "mann_whitney_u", "statistic": float(U), "z": float(z),
            "p_value": float(min(1.0, p)), "rank_biserial_effect": float(2 * U / (n1 * n2) - 1),
            "backend": "stdlib_normal_approx",
            "note": "tie-corrected normal approximation (best for n1,n2>=10)"}


def anova_or_kruskal(groups):
    gs = [finite(g) for g in groups if len(finite(g)) >= 2]
    if len(gs) < 2:
        return {"status": "insufficient_groups"}
    k, N = len(gs), sum(len(g) for g in gs)
    if N <= k:
        return {"status": "insufficient_n"}
    grand = mean([x for g in gs for x in g])
    ssb = sum(len(g) * (mean(g) - grand) ** 2 for g in gs)
    sst = sum((x - grand) ** 2 for g in gs for x in g)
    ssw = sst - ssb
    dfb, dfw = k - 1, N - k
    F = (ssb / dfb) / (ssw / dfw) if ssw > 0 and dfw > 0 else 0.0
    p = _f_sf(F, dfb, dfw)
    out = {"test": "one_way_anova", "F": float(F), "p_value": float(p),
           "df_between": dfb, "df_within": dfw,
           "significant_at_0.05": bool(p < ALPHA),
           "backend": "scipy" if st is not None else "stdlib_fallback",
           "n_groups": k, "group_n": [len(g) for g in gs], "group_mean": [mean(g) for g in gs],
           "eta_squared": ssb / sst if sst > 0 else None}
    if sst > ssb and dfw > 0:
        out["epsilon_squared"] = (ssb - dfb * (sst - ssb) / dfw) / sst
    # Kruskal-Wallis H with tie correction
    allv = [x for g in gs for x in g]
    rr = ranks(allv)
    offset = 0
    rs = []
    for g in gs:
        rs.append(sum(rr[offset:offset + len(g)]))
        offset += len(g)
    tie = sum(t ** 3 - t for t in Counter(allv).values() if t > 1)
    H = (12.0 / (N * (N + 1))) * sum(R * R / len(g) for R, g in zip(rs, gs)) - 3.0 * (N + 1)
    if tie > 0:
        H /= (1.0 - tie / (N ** 3 - N))
    hp = _chi2_sf(max(0.0, H), dfb)
    out.update({"nonparametric_test": "kruskal_wallis", "H": float(H),
                "nonparametric_p_value": float(hp), "nonparametric_df": dfb})
    return out


def correlation(xs, ys):
    xs, ys = finite(xs), finite(ys)
    n = min(len(xs), len(ys))
    if n < 3:
        return {"status": "insufficient_n"}
    xs, ys = xs[:n], ys[:n]
    r = pearson_r(xs, ys)
    rho = spearman_rho(xs, ys)
    out = {"n": n, "pearson_r": r, "spearman_rho": rho,
           "backend": "scipy" if st is not None else "stdlib_fallback"}
    if r is not None and abs(r) < 1 and n > 2:
        t = r * math.sqrt((n - 2) / (1 - r * r))
        p = float(st.pearsonr(xs, ys).pvalue) if st is not None else float(_t_sf(abs(t), n - 2))
        se = 1.0 / math.sqrt(n - 3)
        z = math.atanh(r)
        zc = _t_ppf_approx(0.975, n - 2) if st is None else 1.96
        ci = [math.tanh(z - zc * se), math.tanh(z + zc * se)]
        out.update({"test": "pearson_correlation", "pearson_p": p, "pearson_t": t,
                    "pearson_df": n - 2, "ci95_pearson_r_fisher": ci})
    if rho is not None and abs(rho) < 1 and n > 2:
        ts = rho * math.sqrt((n - 2) / (1 - rho * rho))
        out.update({"spearman_p": float(_t_sf(abs(ts), n - 2)), "spearman_t": ts, "spearman_df": n - 2})
    return out


def holm_bonferroni(pvals, alpha=ALPHA):
    items = [(i, p) for i, p in enumerate(pvals) if p is not None]
    m = len(items)
    if m == 0:
        return {"method": "holm", "n_tests": 0, "results": []}
    ordered = sorted(items, key=lambda kv: kv[1])
    adj = {}
    running = 0.0
    for rank, (idx, p) in enumerate(ordered, 1):
        running = max(running, min(1.0, (m - rank + 1) * p))
        adj[idx] = running
    bh = {}
    running_bh = 1.0
    for rank, (idx, p) in enumerate(reversed(ordered), 1):
        k = m - rank + 1
        running_bh = min(running_bh, min(1.0, m * p / k))
        bh[idx] = running_bh
    return {
        "method": "holm_and_benjamini_hochberg", "n_tests": m, "alpha": alpha,
        "results": [{"index": i, "p_value": p, "holm_adjusted": adj[i],
                     "bh_fdr_adjusted": bh[i],
                     "significant_holm": adj[i] < alpha, "significant_bh": bh[i] < alpha}
                    for i, p in items],
    }


def chi2_independence(contingency):
    if not contingency or len(contingency) < 2 or len(contingency[0]) < 2:
        return {"status": "insufficient_contingency"}
    rows_n = [sum(r) for r in contingency]
    cols_n = [sum(contingency[i][j] for i in range(len(contingency))) for j in range(len(contingency[0]))]
    N = sum(rows_n)
    if N == 0:
        return {"status": "empty"}
    chi2 = 0.0
    min_expected = float("inf")
    for i in range(len(contingency)):
        for j in range(len(contingency[0])):
            e = rows_n[i] * cols_n[j] / N
            min_expected = min(min_expected, e)
            if e > 0:
                chi2 += (contingency[i][j] - e) ** 2 / e
    df = (len(contingency) - 1) * (len(contingency[0]) - 1)
    p = _chi2_sf(chi2, df)
    # Cramér's V
    v = math.sqrt(chi2 / (N * min(len(contingency) - 1, len(contingency[0]) - 1))) if N > 0 else None
    return {"test": "chi_square_independence", "chi2": chi2, "df": df, "p_value": p,
            "min_expected_count": min_expected, "cramers_v": v,
            "expected_count_warning": bool(min_expected < 5),
            "significant_at_0.05": bool(p is not None and p < ALPHA)}


# ------------------------------------------------------------------- runner
def extract_contract(case):
    """Return (case_id, output_contract, task_text, hints)."""
    cid = None
    for k in ("case_id", "caseId", "id", "name"):
        if isinstance(case, dict) and case.get(k):
            cid = str(case[k])
            break
    contract = None
    for k in ("output_contract", "outputContract", "output_schema", "output_fields"):
        if isinstance(case, dict) and case.get(k):
            contract = case[k]
            break
    if isinstance(contract, str):
        try:
            contract = json.loads(contract)
        except Exception:
            contract = [s.strip() for s in re.split(r"[,\n;，；]+", contract) if s.strip()]
    task_text = ""
    if isinstance(case, dict):
        for k in ("task", "task_description", "description", "workorder", "prompt", "question"):
            if isinstance(case.get(k), str) and case[k].strip():
                task_text = case[k]
                break
    hints = {}
    if isinstance(case, dict):
        for k in ("data_files", "files", "resources", "units", "dictionary", "columns", "group_column", "value_column"):
            if k in case:
                hints[k] = case[k]
    return cid, contract, task_text, hints


def contract_keys(contract):
    if isinstance(contract, dict):
        if "fields" in contract and isinstance(contract["fields"], (dict, list)):
            return contract_keys(contract["fields"])
        return list(contract.keys())
    if isinstance(contract, list):
        keys = []
        for item in contract:
            if isinstance(item, dict):
                keys.append(str(item.get("name") or item.get("key") or item.get("field") or ""))
            elif isinstance(item, str):
                keys.append(item)
        return [k for k in keys if k]
    return []


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import audit_ext as ax

    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True, help="Path to /input/case.json")
    ap.add_argument("--input-dir", help="Directory containing case input files (default: dirname of --case)")
    ap.add_argument("--out", required=True, help="Output directory, e.g. /app/output")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--alpha", type=float, default=ALPHA)
    args = ap.parse_args()

    random.seed(args.seed)
    if np is not None:
        np.random.seed(args.seed)
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(os.path.join(args.out, "figures"), exist_ok=True)
    input_dir = args.input_dir or os.path.dirname(os.path.abspath(args.case))
    change_records = []
    uncertainty = []
    sources = []
    db_audits = []
    charts = []
    per_dataset = []
    all_inferential = []

    with open(args.case, "r", encoding="utf-8-sig") as f:
        case = json.load(f)
    case_id, contract, task_text, hints = extract_contract(case)
    ckeys = contract_keys(contract)
    sources.append({"path": os.path.relpath(args.case, input_dir), "sha256": sha256_file(args.case),
                    "role": "case_contract", "n_rows": "not_applicable"})

    files = [p for p in discover_inputs(input_dir, args.out) if os.path.abspath(p) != os.path.abspath(args.case)]
    tables = []
    for p in files:
        if os.path.getsize(p) > 25 * 1024 * 1024:
            uncertainty.append("Skipped oversized file %s" % os.path.basename(p))
            continue
        try:
            rows, cols, kind, meta = load_table(p)
        except Exception as exc:
            uncertainty.append("Failed to load %s: %s" % (os.path.basename(p), str(exc)[:160]))
            continue
        if not rows or not cols:
            uncertainty.append("No tabular rows in %s" % os.path.basename(p))
            continue
        prof = profile_table(rows, cols, os.path.basename(p))
        prof["loader"] = kind
        prof["meta"] = meta
        prof["sha256"] = sha256_file(p)
        prof["path"] = os.path.relpath(p, input_dir)
        sources.append({"path": prof["path"], "sha256": prof["sha256"], "role": "input_data",
                        "n_rows": prof["n_rows"], "n_columns": prof["n_columns"]})
        tables.append({"profile": prof, "rows": rows, "columns": cols})
        if kind.startswith("sqlite:"):
            db_audits.append(ax.database_field_audit(p, hints.get("units") or hints.get("dictionary")))

    tables.sort(key=lambda t: (-t["profile"]["n_rows"], t["profile"]["source"]))
    dictionary = {}
    for k in ("units", "dictionary", "columns"):
        v = hints.get(k)
        if isinstance(v, dict):
            dictionary.update(v)

    for idx, t in enumerate(tables):
        prof, rows, cols = t["profile"], t["rows"], t["columns"]
        tag = re.sub(r"[^A-Za-z0-9_-]+", "_", os.path.splitext(prof["path"])[0])[:28] or ("ds%d" % idx)
        num_cols = prof["numeric_columns"]
        # Normalized, non-destructive table (missing kept empty; IQR flags appended)
        out_csv = os.path.join(args.out, "cleaned_table_%s.csv" % tag)
        with open(out_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(cols) + ["_iqr_outlier_flags"])
            w.writeheader()
            for r in rows:
                row = {c: normalize_cell(r.get(c)) for c in cols}
                flags = []
                for c in num_cols:
                    info = prof["columns"][c]
                    lo, hi = info.get("iqr_fence_low"), info.get("iqr_fence_high")
                    try:
                        fv = float(row[c])
                        if lo is not None and hi is not None and (fv < lo or fv > hi):
                            flags.append("%s:iqr_outlier" % c)
                    except (TypeError, ValueError):
                        if row[c] is not None and lo is not None:
                            flags.append("%s:non_numeric" % c)
                row["_iqr_outlier_flags"] = ";".join(flags)
                w.writerow(row)
        change_records.append({"action": "normalized_missing_and_flagged_iqr_outliers",
                               "dataset": prof["path"], "output": os.path.basename(out_csv), "imputation": "none"})
        if idx == 0:
            with open(os.path.join(args.out, "cleaned_table.csv"), "w", encoding="utf-8") as f:
                f.write(open(out_csv, encoding="utf-8").read())

        desc = {c: descriptive([normalize_cell(r.get(c)) for r in rows], seed=args.seed) for c in num_cols}
        write_json(os.path.join(args.out, "descriptive_statistics_%s.json" % tag), desc)
        if idx == 0:
            write_json(os.path.join(args.out, "descriptive_statistics.json"), desc)

        group_col, group_reason = ax.detect_group_column(prof, hints, rows)
        ds_inf = []
        if group_col:
            levels = OrderedDict()
            for r in rows:
                g = normalize_cell(r.get(group_col))
                if g is None:
                    continue
                levels.setdefault(g, []).append(r)
            for c in num_cols[:12]:
                if c == group_col:
                    continue  # never test the grouping factor against itself
                groups_vals = [[float(x) for x in finite([normalize_cell(r.get(c)) for r in grp])]
                               for grp in levels.values()]
                groups_vals = [g for g in groups_vals if len(g) >= 2]
                if len(groups_vals) < 2:
                    continue
                norm = [normality(g) for g in groups_vals]
                lev = levene(groups_vals)
                if len(groups_vals) == 2:
                    test = welch_or_student(groups_vals[0], groups_vals[1], alpha=args.alpha)
                    test["nonparametric"] = mann_whitney(groups_vals[0], groups_vals[1])
                    if isinstance(test.get("mean_diff"), (int, float)):
                        test["mean_diff"] = float(test["mean_diff"])
                else:
                    test = anova_or_kruskal(groups_vals)
                entry = ax.interpret_test({
                    "dataset": prof["path"], "group_column": group_col, "value_column": c,
                    "groups": [{"level": k, "n": len(levels[k])} for k in list(levels)[:12]],
                    "normality": norm, "variance_homogeneity": lev, "inferential": test,
                }, args.alpha)
                ds_inf.append(entry)
                all_inferential.append(entry)

        correlations = []
        for i, a in enumerate(num_cols[:8]):
            for b in num_cols[i + 1:9]:
                cr = correlation([normalize_cell(r.get(a)) for r in rows],
                                 [normalize_cell(r.get(b)) for r in rows])
                if cr.get("pearson_r") is not None:
                    entry = ax.interpret_test({"dataset": prof["path"], "x": a, "y": b,
                                               "inferential": cr}, args.alpha)
                    correlations.append(entry)
                    all_inferential.append(entry)

        ds_charts = []
        for c in num_cols[:2]:
            vals = finite([normalize_cell(r.get(c)) for r in rows])
            if len(vals) < 2:
                continue
            svg_path = os.path.join(args.out, "figures", "%s_%s_box.svg" % (tag, re.sub(r"[^A-Za-z0-9_-]+", "_", c)[:28]))
            stat = ax.render_box_svg(vals, "%s / %s" % (prof["path"], c),
                                     str(dictionary.get(c, "unit_not_reported")), svg_path)
            if stat:
                chart = {"dataset": prof["path"], "column": c, "chart_type": "boxplot",
                         "reason": "numeric column with n=%d; boxplot preserves quartiles and IQR outliers without deleting them" % len(vals),
                         **stat}
                ds_charts.append(chart)
                charts.append(chart)
        per_dataset.append({
            "dataset": prof["path"], "n_rows": prof["n_rows"], "n_columns": prof["n_columns"],
            "numeric_columns": num_cols, "categorical_columns": prof["categorical_columns"],
            "n_missing_total": sum(i["n_missing"] for i in prof["columns"].values()),
            "n_iqr_outliers_total": sum(i.get("n_iqr_outliers", 0) for i in prof["columns"].values()),
            "n_duplicate_rows": prof["duplicate_rows"]["n"],
            "group_column": group_col if group_col else "not_applicable",
            "group_selection_reason": group_reason,
            "group_levels": {k: len(v) for k, v in (levels.items() if group_col else [])},
            "inferential": ds_inf, "correlations": correlations,
            "descriptive_file": os.path.basename(os.path.join(args.out, "descriptive_statistics_%s.json" % tag)),
            "cleaned_table_file": os.path.basename(out_csv),
        })

    all_inferential, correction = ax.apply_familywise_correction(all_inferential, args.alpha)
    # Write corrected interpretations back into per_dataset
    pos = 0
    for ds in per_dataset:
        for bucket in ("inferential", "correlations"):
            newlist = []
            for it in ds[bucket]:
                newlist.append(all_inferential[pos]); pos += 1
            ds[bucket] = newlist

    coverage = ax.rubric_coverage([t["profile"] for t in tables], db_audits, charts, sources, case, correction)
    limitations = []
    if not tables:
        limitations.append("no_tabular_input_loaded")
    if not charts:
        limitations.append("no_numeric_column_with_n_ge_2_for_chart")
    for u in uncertainty:
        limitations.append(u[:200])
    if not limitations:
        limitations = ["none"]

    status = "ok" if tables and all(coverage[k]["covered"] for k in ("missing_values", "outliers", "duplicate_records", "statistical_assumptions", "code_execution")) else "partial"
    if uncertainty or not db_audits:
        status = "partial"

    result = OrderedDict()
    if case_id:
        result["case_id"] = case_id
    result["status"] = status
    analysis = {"per_dataset": per_dataset, "multiple_comparison_control": correction,
                "n_tables": len(tables), "n_tests": correction["n_tests"]}
    for k in ckeys:
        if k in result:
            continue
        lk = k.lower()
        if any(w in lk for w in ("clean", "quality", "清洗")):
            result[k] = {"cleaned_table_csv": "cleaned_table.csv" if tables else "not_applicable",
                         "profiles": [t["profile"] for t in tables],
                         "duplicate_rows": {"n": sum(t["profile"]["duplicate_rows"]["n"] for t in tables)}}
        elif any(w in lk for w in ("descriptive", "summary", "描述", "统计结果")):
            result[k] = analysis
        elif any(w in lk for w in ("infer", "test", "hypothesis", "检验", "推断")):
            result[k] = [it for ds in per_dataset for it in ds["inferential"]]
        elif any(w in lk for w in ("effect", "confidence", "ci", "效应", "区间")):
            result[k] = [it["interpretation"] for ds in per_dataset for it in ds["inferential"]]
        elif any(w in lk for w in ("chart", "figure", "plot", "图")):
            result[k] = {"chart_type": "boxplot", "selection_rule": "numeric column + n>=2, quartiles and IQR outliers",
                         "items": charts}
        elif any(w in lk for w in ("source", "evidence", "依据", "来源")):
            result[k] = sources
        elif any(w in lk for w in ("uncertain", "limit", "不确定", "局限")):
            result[k] = limitations
        elif any(w in lk for w in ("code", "script", "repro", "代码")):
            result[k] = {"runner": "scripts/stats_engine_v2.py", "seed": args.seed, "alpha": args.alpha,
                         "stdlib_fallback": True}
        else:
            result[k] = "not_reported_by_contract_mapping"
    result["analysis"] = analysis
    result["dataset_profiles"] = [t["profile"] for t in tables]
    result["sources"] = sources
    result["uncertainty"] = uncertainty if uncertainty else ["none"]
    result["limitations"] = limitations
    result["change_records"] = change_records
    result["charts"] = charts
    result["rubric_coverage"] = coverage
    result["multiple_comparison_control"] = correction
    result["database_field_audit"] = db_audits if db_audits else ["no_sqlite_input_in_this_case"]
    result["method"] = {
        "engine": "stats_engine_v2.py", "seed": args.seed, "alpha": args.alpha,
        "scipy_available": st is not None, "numpy_available": np is not None,
        "pandas_available": pd is not None,
        "ci": "t-interval and percentile bootstrap (4000 resamples)",
        "multiple_comparison": "Holm and Benjamini-Hochberg FDR across all primary tests",
        "policy": "flag missing and IQR outliers without deletion or imputation; interpret effect size and CI alongside p",
    }
    result = ax.no_null(result)
    write_json(os.path.join(args.out, "result.json"), result)
    write_json(os.path.join(args.out, "provenance.json"), {
        "case_id": case_id, "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": sources, "seed": args.seed, "alpha": args.alpha, "contract_keys": ckeys,
        "engine": "stats_engine_v2.py", "contract_key_coverage": [k for k in ckeys if k in result],
    })
    with open(os.path.join(args.out, "analysis_summary.md"), "w", encoding="utf-8") as f:
        f.write(ax.build_summary_md(result))
    print(json.dumps({"status": status, "case_id": case_id, "n_tables": len(tables),
                      "n_tests": correction["n_tests"], "n_charts": len(charts),
                      "contract_keys": ckeys, "out": args.out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
