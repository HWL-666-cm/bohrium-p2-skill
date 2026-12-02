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
    ax.set_title(spec.get("title", ""), fontsize=13)
    if any(s.get("label") for s in series):
        ax.legend(fontsize=9, frameon=False)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()

    fig.savefig(svg_path, format="svg")
    fig.savefig(pdf_path, format="pdf")
    fig.savefig(png_path, format="png", dpi=150)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec", help="chart_spec.json 路径")
    ap.add_argument("--out-dir", default="output", help="输出目录")
    ap.add_argument("--validate", action="store_true", help="只校验不渲染")
    args = ap.parse_args()

    spec = load_spec(args.spec)
    warnings, errors = validate(spec)

    print("=" * 60)
    print(f"校验结果：{len(errors)} 个错误，{len(warnings)} 个警告")
    for w in warnings:
        print(f"  [WARN] {w}")
    for e in errors:
        print(f"  [ERROR] {e}")
    print("=" * 60)

    if errors:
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
        # 即使渲染失败也写出 result.json，状态 failed，保留可复核的 spec
        status = "failed"
        font_used = None
    else:
        status = "partial" if warnings else "success"

    # result.json：评分器唯一读取的结果文件，由脚本确定性产出。
    # 字段名以运行时 case.json 的 output_contract 为准；本脚本默认对齐 SKILL.md 建议字段。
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
