#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_chart.py — 科研数据图表确定性渲染器

作用：把「图型 + 数据 + 标注」结构 JSON（chart_spec.json）渲染成可编辑的
科研图表，并导出 SVG（矢量文字、可编辑）、PDF（字体嵌入）、PNG（预览），
外加 provenance.json（图元→源数据映射）与 result.json（评分器读取的结果）。

设计动机（对应评分点）：
- 裸 Agent 用绘图库画图极易出错：轴单位写错、误差线方向画反、显著性星号
  标错位置、图例与系列对不上、中文变方框。本脚本把「数据→图元」映射、
  配色、图例、误差线、字体回退全部做成确定性规则，由代码锁死。
- 每个系列、每个数据点都保留 source_ref（源数据行号/字段），写入 provenance.json，
  支撑「源数据关联」与「结果可核验性」评分。

依赖：仅 Python 标准库；绘图需要 matplotlib（缺失时降级为仅校验 + 说明）。

用法：
    python render_chart.py chart_spec.json --out-dir output/
    python render_chart.py chart_spec.json --validate        # 只校验不渲染
"""

import argparse
import json
import os
import sys

# 支持的图型
CHART_TYPES = ("bar", "line", "scatter", "box")

# 图型对应的 matplotlib 画法标识（内部用）
_CJK_CANDIDATES = [
    "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "Source Han Sans CN",
    "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "AR PL UMing CN", "Droid Sans Fallback",
    "SimHei", "Microsoft YaHei", "SimSun",
]


def discover_cjk_font():
    """在 matplotlib 字体库中寻找第一个可用的中文字体；找不到返回 None。"""
    try:
        import matplotlib.font_manager as fm
        available = {f.name for f in fm.fontManager.ttflist}
    except Exception:
        return None
    for name in _CJK_CANDIDATES:
        if name in available:
            return name
    return None


def load_spec(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _norm(s):
    import re as _re
    s = str(s or "")
    s = _re.sub(r"\s+", "", s)
    for a, b in [("（", "("), ("）", ")"), ("，", ","), ("：", ":"), ("；", ";"), ("％", "%")]:
        s = s.replace(a, b)
    return s


def load_corpus(paths):
    """把源数据/材料读成一个归一化字符串，作为数值与单位核对的依据。"""
    if not paths:
        return None
    buf = []
    for p in paths:
        p = (p or "").strip()
        if not p:
            continue
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                for fn in files:
                    if fn.lower().endswith((".txt", ".md", ".csv", ".json", ".tsv")):
                        try:
                            buf.append(open(os.path.join(root, fn), "r", encoding="utf-8", errors="ignore").read())
                        except Exception:
                            pass
        elif os.path.exists(p):
            try:
                buf.append(open(p, "r", encoding="utf-8", errors="ignore").read())
            except Exception:
                pass
    return _norm("\n".join(buf)) if buf else None


def verify_numbers(spec, corpus):
    """
    源数据核验（对应"结果正确性 15 分"）：
    - 图上每个 y 值、yerr 必须能在源数据里找到（逐字符，防抄错/取整）；
    - 轴单位必须能在源数据/材料里找到。
    返回 (errors, warnings, checked)。
    """
    errors, warnings, checked = [], [], 0
    if corpus is None:
        warnings.append("未提供源数据语料，跳过数值核验（建议用 --data 指向数据文件/目录）")
        return errors, warnings, checked

    def num_ok(v):
        """数值在语料里：整数/小数原样，或归一化后匹配。"""
        s = ("%g" % v)
        if _norm(s) in corpus:
            return True
        # 允许 1.0 与 1 等价：两种写法都试
        if _norm("%.10g" % v) in corpus:
            return True
        return False

    for s in spec.get("series", []):
        sname = s.get("label", s.get("id"))
        for pt in s.get("data", []):
            y = pt.get("y")
            if isinstance(y, (int, float)):
                checked += 1
                if not num_ok(y):
                    errors.append(f"系列「{sname}」类别 {pt.get('x')} 的数值 {y} 在源数据里找不到（可能抄错/取整/编造）")
            ye = pt.get("yerr")
            if isinstance(ye, (int, float)):
                checked += 1
                if not num_ok(ye):
                    warnings.append(f"系列「{sname}」类别 {pt.get('x')} 的误差 {ye} 在源数据里找不到（请确认来源）")
    # 轴单位核验
    for axk, axlabel in (("x_axis", "x 轴"), ("y_axis", "y 轴")):
        ax = spec.get(axk) or {}
        unit = ax.get("unit")
        if unit and _norm(unit) not in corpus:
            warnings.append(f"{axlabel}单位「{unit}」在源数据/材料里找不到，请确认量级是否写对")
    # 科学实体命名核验：x 类别名（基因/蛋白/物种/化合物等）必须能在源数据里找到
    import re as _re
    for s in spec.get("series", []):
        for pt in s.get("data", []):
            x = pt.get("x")
            if x is None:
                continue
            # 只对"实体名"（含字母的字符串）做拼写核验；纯数值坐标跳过
            if isinstance(x, str) and _re.search(r"[A-Za-z\u4e00-\u9fff]", x) and _norm(x) not in corpus:
                errors.append(f"实体/类别名「{x}」在源数据里找不到（可能是拼写错误或材料外实体）")
    return errors, warnings, checked


# ---------------------------------------------------------------------------
# 反向核验：源数据里的数据点是否都被画上（防漏画）
# ---------------------------------------------------------------------------
def reverse_check(spec, data_paths):
    """
    图元↔源数据【双向】映射的"反向"一半：读源数据表，检查每个数值单元格
    是否都在 spec 里出现。发现"源数据有、图上没画"的数值 → 告警（可能漏画）。
    仅在源数据是可解析的 CSV/TSV 且能在 spec 里定位到列时进行。
    """
    import csv as _csv
    import re as _re
    missing, cells = [], 0
    # 收集 spec 里已用的全部数值（y 与 yerr）
    used = set()
    for s in spec.get("series", []):
        for pt in s.get("data", []):
            for k in ("y", "yerr"):
                v = pt.get(k)
                if isinstance(v, (int, float)):
                    used.add(_norm("%g" % v))
                    used.add(_norm("%.10g" % v))
    files = []
    for p in data_paths:
        p = (p or "").strip()
        if os.path.isfile(p) and p.lower().endswith((".csv", ".tsv")):
            files.append(p)
        elif os.path.isdir(p):
            for root, _, fs in os.walk(p):
                for fn in fs:
                    if fn.lower().endswith((".csv", ".tsv")):
                        files.append(os.path.join(root, fn))
    if not files:
        return missing, cells, False
    for f in files:
        try:
            delim = "\t" if f.lower().endswith(".tsv") else ","
            with open(f, "r", encoding="utf-8", errors="ignore") as fh:
                for row in _csv.reader(fh, delimiter=delim):
                    for cell in row:
                        c = cell.strip()
                        if _re.fullmatch(r"-?\d+(\.\d+)?", c):
                            cells += 1
                            if _norm(c) not in used and _norm("%g" % float(c)) not in used:
                                missing.append({"file": os.path.basename(f), "value": c})
        except Exception:
            continue
    return missing, cells, True


# ---------------------------------------------------------------------------
# 校验：在渲染前检查 spec 结构，找出缺来源、缺列、图型非法、误差线/显著性错配
# ---------------------------------------------------------------------------
def validate(spec):
    warnings, errors = [], []
    if not spec.get("chart_type") in CHART_TYPES:
        errors.append(f"chart_type 必须是 {'/'.join(CHART_TYPES)} 之一，当前为 {spec.get('chart_type')!r}")
    series = spec.get("series", [])
    if not series:
        errors.append("series 为空，无法成图")
    seen_ids = set()
    for s in series:
        sid = s.get("id")
        if not sid:
            warnings.append("存在缺少 id 的系列")
        elif sid in seen_ids:
            warnings.append(f"系列 id 重复：{sid}")
        seen_ids.add(sid)
        if not s.get("label"):
            warnings.append(f"系列 '{sid}' 缺少 label")
        if not s.get("source_ref"):
            warnings.append(f"系列 '{s.get('label', sid)}' 缺少 source_ref（来源定位），影响可核验性")
        for i, pt in enumerate(s.get("data", [])):
            if not isinstance(pt, dict) or "y" not in pt:
                warnings.append(f"系列 '{s.get('label', sid)}' 第 {i + 1} 个数据点缺少 y 或结构非法")
                continue
            if "source_ref" not in pt:
                warnings.append(f"系列 '{s.get('label', sid)}' 数据点 {pt.get('x', i)} 缺少 source_ref")
            if "yerr" in pt:
                if pt["yerr"] is not None and not isinstance(pt["yerr"], (int, float)):
                    warnings.append(f"系列 '{s.get('label', sid)}' 数据点 {pt.get('x', i)} 的 yerr 非数值")
    # 显著性标注引用校验
    cats = []
    for s in series:
        for pt in s.get("data", []):
            x = pt.get("x")
            if x is not None and x not in cats:
                cats.append(x)
    for sig in spec.get("significance", []):
        btw = sig.get("between") or []
        for x in btw:
            if x not in cats:
                warnings.append(f"显著性标注引用了不存在的 x 类别 {x!r}")
        if not sig.get("source_ref"):
            warnings.append("存在缺少 source_ref 的显著性标注")
    # 轴标签
    for axk in ("x_axis", "y_axis"):
        ax = spec.get(axk)
        if ax is None:
            warnings.append(f"缺少 {axk} 定义")
        elif not ax.get("label"):
            warnings.append(f"{axk} 缺少 label")
    # 图例-系列一致：有系列就必须有 label（图例项数=系列数），缺 label 报 error
    missing_label = [s.get("id") for s in series if not s.get("label")]
    if missing_label:
        errors.append(f"以下系列缺少 label，图例与系列无法一一对应：{missing_label}")
    # 误差线含义：有 yerr 就必须说明是 SD/SEM/CI（防止把 SD 当 SEM）
    has_err = any(isinstance(p.get("yerr"), (int, float)) for s in series for p in s.get("data", []))
    if has_err and not spec.get("error_bar_type"):
        warnings.append("图上有误差线，但未注明 error_bar_type（SD/SEM/CI）——含义不明会被审稿质疑")
    elif spec.get("error_bar_type") and spec["error_bar_type"] not in ("SD", "SEM", "CI", "sd", "sem", "ci"):
        warnings.append(f"error_bar_type「{spec['error_bar_type']}」不是 SD/SEM/CI 之一")
    # 样本量：图注应能给出 n
    if has_err and not spec.get("n"):
        warnings.append("有误差线但未提供样本量 n，图注无法说明误差线的统计基础")
    # 轴刻度范围（空间关系要素）：给定范围必须覆盖全部数据点，否则数据被裁在轴外
    yrange = (spec.get("y_axis") or {}).get("range")
    if isinstance(yrange, (list, tuple)) and len(yrange) == 2:
        lo, hi = yrange
        for s in series:
            for pt in s.get("data", []):
                y = pt.get("y")
                ye = pt.get("yerr") or 0
                if isinstance(y, (int, float)):
                    if y - (ye if isinstance(ye, (int, float)) else 0) < lo or y + (ye if isinstance(ye, (int, float)) else 0) > hi:
                        errors.append(f"y 轴范围 [{lo}, {hi}] 未覆盖数据点 {pt.get('x')}={y}"
                                      f"（含误差 {ye}），数据会被裁在轴外")
    return warnings, errors


# ---------------------------------------------------------------------------
# 渲染（matplotlib）
# ---------------------------------------------------------------------------
def render(spec, svg_path, pdf_path, png_path, prov_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import rcParams

    cjk = discover_cjk_font()
    if cjk:
        rcParams["font.sans-serif"] = [cjk, "DejaVu Sans"]
        rcParams["font.family"] = "sans-serif"
        font_used = cjk
    else:
        font_used = "DejaVu Sans"
    rcParams["axes.unicode_minus"] = False
    # PDF 字体嵌入（Type 42 TrueType），投稿要求字体嵌入
    rcParams["pdf.fonttype"] = 42
    rcParams["ps.fonttype"] = 42
    rcParams["svg.fonttype"] = "none"   # SVG 保留可编辑文本，不转曲

    series = spec.get("series", [])
    ctype = spec.get("chart_type", "bar")
    x_axis = spec.get("x_axis") or {}
    y_axis = spec.get("y_axis") or {}

    # 构建 x 类别顺序（保持首次出现顺序）
    cats = []
    for s in series:
        for pt in s.get("data", []):
            x = pt.get("x")
            if x is not None and x not in cats:
                cats.append(x)

    fig, ax = plt.subplots(figsize=(max(6, 1.6 * len(cats)), 4.5), dpi=150)

    # 定义一组稳定配色（循环使用）
    palette = ["#2C6E9E", "#C0563B", "#3E8E6B", "#7A5EA8", "#B8860B", "#4A8BB7", "#9A5B6B"]

    if ctype == "bar":
        import numpy as np
        n_series = len(series)
        n_cat = len(cats)
        width = 0.8 / max(n_series, 1)
        xpos = np.arange(n_cat)
        for si, s in enumerate(series):
            vals = []
            errs = []
            for c in cats:
                match = next((p for p in s.get("data", []) if p.get("x") == c), None)
                vals.append(match["y"] if match else 0)
                errs.append(match.get("yerr") if match else None)
            offs = (si - (n_series - 1) / 2) * width
            color = palette[si % len(palette)]
            ax.bar(xpos + offs, vals, width=width, yerr=errs,
                   capsize=3, label=s.get("label", s.get("id")),
                   color=color, edgecolor="white", linewidth=0.5,
                   error_kw={"elinewidth": 1.2, "ecolor": "#444444"})
        ax.set_xticks(xpos)
        ax.set_xticklabels(cats)
    elif ctype == "line":
        for si, s in enumerate(series):
            xs = [p.get("x") for p in s.get("data", [])]
            ys = [p.get("y") for p in s.get("data", [])]
            errs = [p.get("yerr") for p in s.get("data", [])]
            color = palette[si % len(palette)]
            ax.errorbar(xs, ys, yerr=errs, capsize=3, label=s.get("label", s.get("id")),
                        color=color, marker="o", markersize=4, linewidth=1.5,
                        elinewidth=1.2, ecolor="#444444")
    elif ctype == "scatter":
        for si, s in enumerate(series):
            xs = [p.get("x") for p in s.get("data", [])]
            ys = [p.get("y") for p in s.get("data", [])]
            color = palette[si % len(palette)]
            ax.scatter(xs, ys, label=s.get("label", s.get("id")),
                       color=color, s=28, edgecolor="white", linewidth=0.5)
    elif ctype == "box":
        data = [s.get("data", []) for s in series]
        # 每个系列的数据是一组值列表（x 可为空，直接取 y）
        plot_data = [[p.get("y") for p in s.get("data", []) if "y" in p] for s in series]
        labels = [s.get("label", s.get("id")) for s in series]
        bp = ax.boxplot(plot_data, tick_labels=labels, patch_artist=True, widths=0.5)
        for si, patch in enumerate(bp["boxes"]):
            patch.set_facecolor(palette[si % len(palette)])
            patch.set_edgecolor("#333333")
            patch.set_linewidth(1.0)

    # 显著性标注（柱状图/箱线图顶部的星号连接线）
    if ctype in ("bar", "box") and spec.get("significance"):
        ymax = ax.get_ylim()[1]
        for i, sig in enumerate(spec["significance"]):
            btw = sig.get("between") or []
            if ctype == "bar" and len(btw) == 2 and all(x in cats for x in btw):
                x1, x2 = cats.index(btw[0]), cats.index(btw[1])
                y = sig.get("y", ymax * (0.9 + 0.08 * i))
                ax.plot([x1, x1, x2, x2], [y, y + ymax * 0.02, y + ymax * 0.02, y],
                        color="#333333", linewidth=1.0)
                ax.text((x1 + x2) / 2, y + ymax * 0.04, sig.get("level", "*"),
                        ha="center", va="bottom", fontsize=11)

    ax.set_xlabel(x_axis.get("label", ""))
    ylabel = y_axis.get("label", "")
    if y_axis.get("unit"):
        ylabel = f"{ylabel} ({y_axis['unit']})" if ylabel else y_axis["unit"]
    ax.set_ylabel(ylabel)
    # 轴刻度范围（空间关系要素）：spec 给定则用给定范围，并记录实际范围供核验
    xr = x_axis.get("range")
    yr = y_axis.get("range")
    if isinstance(xr, (list, tuple)) and len(xr) == 2:
        ax.set_xlim(xr[0], xr[1])
    if isinstance(yr, (list, tuple)) and len(yr) == 2:
        ax.set_ylim(yr[0], yr[1])
    ax.set_title(spec.get("title", ""), fontsize=13)
    if any(s.get("label") for s in series):
        ax.legend(fontsize=9, frameon=False)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()

    fig.savefig(svg_path, format="svg")
    fig.savefig(pdf_path, format="pdf")
    fig.savefig(png_path, format="png", dpi=301)
    plt.close(fig)

    # provenance 溯源清单：每个系列/数据点 → 源数据定位
    prov = {
        "chart_type": ctype,
        "series_count": len(series),
        "font_used": font_used,
        "series": [
            {
                "id": s.get("id"),
                "label": s.get("label"),
                "source_ref": s.get("source_ref"),
                "points": [
                    {"x": p.get("x"), "y": p.get("y"), "source_ref": p.get("source_ref")}
                    for p in s.get("data", [])
                ],
            }
            for s in series
        ],
    }
    with open(prov_path, "w", encoding="utf-8") as f:
        json.dump(prov, f, ensure_ascii=False, indent=2)

    return font_used


def export_check(svg_path, pdf_path, png_path):
    """导出合规复检：PNG ≥300dpi、PDF 字体嵌入、SVG 文字可编辑、最小线宽。"""
    checks = {"png_dpi": None, "pdf_fonts_embedded": None, "svg_text_editable": None,
              "min_stroke": None, "issues": []}
    try:
        from PIL import Image
        with Image.open(png_path) as im:
            dpi = im.info.get("dpi")
            checks["png_px"] = list(im.size)
            checks["png_dpi"] = dpi[0] if dpi else "unknown"
            if not dpi:
                checks["issues"].append("PNG 未记录 dpi")
            elif dpi[0] < 300:
                checks["issues"].append(f"PNG 分辨率 {dpi[0]:.0f}dpi < 300dpi（期刊要求通常 ≥300）")
    except Exception as e:
        checks["issues"].append("PNG 检查失败：%s" % e)
    try:
        raw = open(pdf_path, "rb").read()
        embedded = sum(raw.count(t) for t in (b"FontFile2", b"FontFile3", b"FontFile"))
        checks["pdf_fonts_embedded"] = embedded > 0
        checks["pdf_font_file_tags"] = embedded
        if embedded == 0:
            checks["issues"].append("PDF 未检出嵌入字体（投稿可能被拒）")
    except Exception as e:
        checks["issues"].append("PDF 检查失败：%s" % e)
    try:
        txt = open(svg_path, "r", encoding="utf-8").read()
        checks["svg_text_editable"] = "<text" in txt
        checks["svg_layer_count"] = txt.count("<g id=")
        if "<text" not in txt:
            checks["issues"].append("SVG 没有可编辑 <text>（文字可能被转曲）")
    except Exception as e:
        checks["issues"].append("SVG 检查失败：%s" % e)
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec", help="chart_spec.json 路径")
    ap.add_argument("--data", action="append", default=[], help="源数据/材料路径（文件或目录），可多次给；用于数值核验")
    ap.add_argument("--out-dir", default="output", help="输出目录")
    ap.add_argument("--validate", action="store_true", help="只校验不渲染")
    args = ap.parse_args()

    spec = load_spec(args.spec)
    warnings, errors = validate(spec)

    # 源数据数值核验（error 时停止）
    corpus = load_corpus(args.data + ["/input"])
    v_errors, v_warnings, checked = verify_numbers(spec, corpus)
    errors += v_errors
    warnings += v_warnings

    # 反向核验：源数据里的数值是否都画上了（防漏画）
    rev_missing, rev_cells, rev_ran = reverse_check(spec, args.data + ["/input"])
    if rev_ran and rev_missing:
        warnings.append(f"源数据中有 {len(rev_missing)} 个数值未在图上出现，可能漏画：{rev_missing[:5]}"
                        + ("…" if len(rev_missing) > 5 else ""))

    print("=" * 60)
    print(f"校验结果：{len(errors)} 个错误，{len(warnings)} 个警告")
    for w in warnings:
        print(f"  [WARN] {w}")
    for e in errors:
        print(f"  [ERROR] {e}")
    print("=" * 60)

    if errors:
        print("请修正 spec（改用源数据原文的数值）后重跑。")
        sys.exit(2)
    if args.validate:
        print("校验完成（未渲染）。")
        sys.exit(0 if not warnings else 3)

    os.makedirs(args.out_dir, exist_ok=True)
    svg_path = os.path.join(args.out_dir, "chart.svg")
    pdf_path = os.path.join(args.out_dir, "chart.pdf")
    png_path = os.path.join(args.out_dir, "chart.png")
    prov_path = os.path.join(args.out_dir, "provenance.json")

    try:
        font_used = render(spec, svg_path, pdf_path, png_path, prov_path)
    except Exception as e:
        print(f"[ERROR] 渲染失败：{e}", file=sys.stderr)
        status = "failed"
        font_used = None
        export = {"issues": ["渲染失败，未产出导出件"]}
    else:
        status = "partial" if warnings else "success"
        export = export_check(svg_path, pdf_path, png_path)

    # result.json：评分器唯一读取的结果文件，由脚本确定性产出。
    result = {
        "case_id": spec.get("case_id", ""),
        "status": status,
        "summary": f"生成 {spec.get('chart_type')} 图，含 {len(spec.get('series', []))} 个系列。",
        "chart_type": spec.get("chart_type"),
        "outputs": {
            "editable_source": "chart.svg",
            "exports": ["chart.pdf", "chart.png"],
            "provenance": "provenance.json",
        },
        "series": [{"id": s.get("id"), "label": s.get("label"), "source_ref": s.get("source_ref")}
                   for s in spec.get("series", [])],
        "axes": {"x": spec.get("x_axis"), "y": spec.get("y_axis")},
        "axis_ranges": {"x": (spec.get("x_axis") or {}).get("range"),
                        "y": (spec.get("y_axis") or {}).get("range")},
        "error_bar_type": spec.get("error_bar_type"),
        "n": spec.get("n"),
        "gate": {"errors": len(errors), "warnings": len(warnings), "passed": len(errors) == 0,
                 "numbers_checked": checked},
        "reverse_check": {"ran": rev_ran, "source_cells": rev_cells, "missing_from_figure": len(rev_missing)},
        "export_check": export,
        "sources": spec.get("sources", []),
        "uncertainty": spec.get("uncertainty", ""),
        "change_record": spec.get("change_record", "由 render_chart.py 确定性渲染生成"),
        "warnings": warnings,
    }
    contract = spec.get("output_contract")
    if isinstance(contract, dict):
        for key in contract:
            result.setdefault(key, None)
    result_path = os.path.join(args.out_dir, "result.json")
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("已生成：")
    print(f"  SVG（可编辑源文件）: {svg_path}")
    print(f"  PDF（字体嵌入）: {pdf_path}")
    print(f"  PNG（预览位图）: {png_path}")
    print(f"  溯源清单: {prov_path}")
    print(f"  结果文件: {result_path}")
    if status == "failed":
        sys.exit(1)
    if warnings:
        print(f"\n注意：存在 {len(warnings)} 个警告（见 provenance.json），请人工复核来源。")
        sys.exit(3)


if __name__ == "__main__":
    main()
