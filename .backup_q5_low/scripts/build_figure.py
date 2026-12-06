#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_figure.py — 图形摘要（Graphical Abstract）确定性构建器

作用：把「问题—方法—结果—结论」四要素 + 实体关系 + 数据编码（spec.json）
渲染成单页多面板图形摘要，产出可编辑分层 SVG + PDF/PNG。

关键设计：
- 四要素固定四个面板（Question/Method/Result/Conclusion），阅读顺序从左到右。
- 每个实体/关系/数据点带 source（file + locator + quote 逐字引文），这是回读
  核对「quote-not-in-source」检查的依据。
- 布局由脚本自动计算，抽取方不填坐标。

依赖：仅 Python 标准库（SVG 手写）；PDF/PNG 依赖 matplotlib（缺失时降级）。

用法：
    python build_figure.py --spec spec.json --out /app/output
"""

import argparse
import json
import os
import sys

FONT_FAMILY = "DejaVu Sans, Arial, 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"
CJK_CANDIDATES = [
    "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "Source Han Sans CN",
    "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "AR PL UMing CN", "Droid Sans Fallback",
    "SimHei", "Microsoft YaHei", "SimSun",
]

# 色盲安全分类色板（Okabe-Ito，8 色，色盲/灰度下仍可区分）
# 不只用色相区分，还允许形状/线型双编码，这里只提供颜色基准。
CB_SAFE = [
    "#0072B2",  # 蓝（色盲友好）
    "#E69F00",  # 橙黄
    "#009E73",  # 蓝绿
    "#D55E00",  # 朱红
    "#CC79A7",  # 品红
    "#56B4E9",  # 天蓝
    "#F0E442",  # 黄
    "#000000",  # 黑
]

# 连续色阶（色盲安全的蓝→黄，灰度单调递减，色盲可辨）
CB_SEQUENTIAL = ["#023858", "#045a8d", "#0570b0", "#3690c0", "#74a9cf", "#a6bddb", "#d0d1e6", "#ecda9f", "#fff7bc"]


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def gray_luminance(h):
    """WCAG 相对亮度，用于灰度打印/对比度校验。"""
    r, g, b = hex_to_rgb(h)
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(c1, c2):
    l1, l2 = gray_luminance(c1), gray_luminance(c2)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)

PANEL_TITLES = {
    "question": "问题",
    "method": "方法",
    "result": "结果",
    "conclusion": "结论",
}

PANEL_COLORS = {
    "question":   {"fill": "#E6F1FB", "stroke": "#185FA5", "text": "#042C53"},
    "method":     {"fill": "#E1F5EE", "stroke": "#1C7C5B", "text": "#04342C"},
    "result":     {"fill": "#FAEEDA", "stroke": "#B57A1B", "text": "#412402"},
    "conclusion": {"fill": "#F1E9FB", "stroke": "#6D4FA3", "text": "#2A1552"},
}


def load_spec(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def render_svg(spec, out_svg):
    panels = spec.get("panels", [])
    entities = spec.get("entities", [])
    relations = spec.get("relations", [])
    title = spec.get("title", "Graphical Abstract")

    # 面板顺序固定为 问题-方法-结果-结论（只画 spec 里有的）
    order = ["question", "method", "result", "conclusion"]
    panel_map = {p["id"]: p for p in panels}

    PW, PH = 300, 260  # 每个面板宽高
    GAP = 20
    margin = 40
    n = len(order)
    W = margin * 2 + n * PW + (n - 1) * GAP
    H = PH + 2 * margin

    # 每个面板内元素位置（面板内部简单纵向排列实体）
    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT_FAMILY}">')
    lines.append(f'  <title>{title}</title>')
    lines.append('  <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4A5A6A"/></marker></defs>')
    lines.append(f'  <g id="background"><rect x="0" y="0" width="{W}" height="{H}" fill="#FFFFFF"/></g>')

    # 各面板
    lines.append('  <g id="panels">')
    for i, pid in enumerate(order):
        if pid not in panel_map:
            continue
        px = margin + i * (PW + GAP)
        py = margin
        col = PANEL_COLORS[pid]
        lines.append(f'    <g id="panel-{pid}"><rect x="{px}" y="{py}" width="{PW}" height="{PH}" rx="10" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.6"/><text x="{px+PW/2}" y="{py+28}" font-size="15" fill="{col["text"]}" text-anchor="middle" font-weight="bold">{PANEL_TITLES[pid]}</text></g>')
    lines.append('  </g>')

    # 实体节点（按面板分组）
    entity_map = {e["id"]: e for e in entities}
    lines.append('  <g id="nodes">')
    pos = {}
    for e in entities:
        pid = e.get("panel")
        if pid not in panel_map:
            continue
        # 面板内按 index 排列
        idx = e.get("index", 0)
        px = margin + order.index(pid) * (PW + GAP)
        py = margin + 60 + idx * 44
        # 存位置供 relations 用
        pos[e["id"]] = (px + PW / 2, py + 16)
        src = e.get("source", {})
        quote = (src.get("quote") or "").replace('"', '&quot;')
        lines.append(f'    <g id="node-{e["id"]}" data-quote="{quote}" data-file="{src.get("file","")}" data-locator="{src.get("locator","")}"><rect x="{px+30}" y="{py}" width="{PW-60}" height="32" rx="6" fill="#FFFFFF" stroke="#5A6B7A" stroke-width="1.2"/></g>')
    lines.append('  </g>')

    # 数据编码图元（结果面板：核心结果 → 颜色/色阶映射，色盲安全配色 + 图例）
    data_enc = spec.get("data_encoding", [])
    if data_enc:
        lines.append('  <g id="data-encoding">')
        for de in data_enc:
            pid = de.get("panel", "result")
            if pid not in panel_map:
                continue
            px = margin + order.index(pid) * (PW + GAP)
            py = margin + PH - 90  # 面板底部
            kind = de.get("kind", "categorical")  # categorical | sequential
            cats = de.get("items", [])  # [{label, value, color?}]
            unit = de.get("unit", "")
            if kind == "categorical":
                for j, it in enumerate(cats):
                    color = it.get("color") or CB_SAFE[j % len(CB_SAFE)]
                    val = it.get("value")
                    lbl = it.get("label")
                    lines.append(f'    <g id="enc-{pid}-{de.get("id",j)}" data-kind="categorical" data-color="{color}" data-value="{val}" data-unit="{unit}" data-label="{lbl}">')
                    lines.append(f'      <rect x="{px+30}" y="{py+j*22}" width="16" height="16" fill="{color}" stroke="#888888" stroke-width="0.8"/>')
                    lines.append(f'      <text x="{px+52}" y="{py+j*22+13}" font-size="11" fill="#333333">{lbl}{(" "+str(val)+unit) if val is not None and val != "" else ""}</text>')
                    lines.append(f'    </g>')
            else:  # sequential：连续色阶，画色带 + 端点刻标注
                colors = it and de.get("colors") or CB_SEQUENTIAL
                n = len(colors)
                band_w = 180 / n
                for j, c in enumerate(colors):
                    lines.append(f'    <rect x="{px+50+j*band_w:.0f}" y="{py}" width="{band_w:.0f}" height="16" fill="{c}" stroke="#888888" stroke-width="0.5"/>')
                lo = de.get("min")
                hi = de.get("max")
                lines.append(f'    <text x="{px+50}" y="{py+32}" font-size="10" fill="#333333">{lo}{unit}</text>')
                lines.append(f'    <text x="{px+230}" y="{py+32}" font-size="10" fill="#333333" text-anchor="end">{hi}{unit}</text>')
                lines.append(f'    <g id="enc-{pid}-seq" data-kind="sequential" data-min="{lo}" data-max="{hi}" data-unit="{unit}" data-colors="{",".join(colors)}"></g>')
        lines.append('  </g>')

    # 标签
    lines.append('  <g id="labels">')
    for e in entities:
        if e["id"] not in pos:
            continue
        x, y = pos[e["id"]]
        col = PANEL_COLORS.get(e.get("panel", "question"), PANEL_COLORS["question"])
        lines.append(f'    <text x="{x}" y="{y+4}" font-size="12" fill="{col["text"]}" text-anchor="middle">{e.get("label", e["id"])}</text>')
    lines.append('  </g>')

    # 关系（箭头，方向 from->to）
    # 面板从左到右排列，箭头从源节点右边缘指向目标节点左边缘（几何方向=语义方向）
    lines.append('  <g id="edges">')
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f not in pos or t not in pos:
            continue
        x1, y1 = pos[f]
        x2, y2 = pos[t]
        # 源节点右边缘 -> 目标节点左边缘（水平箭头，节点半宽 120）
        x_start = x1 + 120
        x_end = x2 - 120
        lines.append(f'    <line id="edge-{r.get("id","")}" x1="{x_start:.0f}" y1="{y1:.0f}" x2="{x_end:.0f}" y2="{y2:.0f}" stroke="#4A5A6A" stroke-width="1.5" marker-end="url(#arrow)"/>')
    lines.append('  </g>')

    lines.append('</svg>')
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return W, H


def render_raster(spec, out_svg, out_pdf, out_png):
    """真实测量导出参数，不写虚构值。"""
    result = {"rendered": False}
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
    except Exception:
        result["raster_error"] = "matplotlib 不可用"
        return result
    available = {f.name for f in font_manager.fontManager.ttflist}
    cjk = next((n for n in CJK_CANDIDATES if n in available), None)
    if cjk:
        plt.rcParams["font.sans-serif"] = [cjk, "DejaVu Sans"]
        plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["axes.unicode_minus"] = False

    panels = spec.get("panels", [])
    entities = spec.get("entities", [])
    order = ["question", "method", "result", "conclusion"]
    panel_map = {p["id"]: p for p in panels}
    PW, PH, GAP, margin = 300, 260, 20, 40
    n = len(order)
    W = margin * 2 + n * PW + (n - 1) * GAP
    H = PH + 2 * margin
    dpi = 300

    fig, ax = plt.subplots(figsize=(W / 60, H / 60), dpi=dpi)
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    from matplotlib.patches import FancyBboxPatch, Rectangle
    for i, pid in enumerate(order):
        if pid not in panel_map:
            continue
        px, py = margin + i * (PW + GAP), margin
        col = PANEL_COLORS[pid]
        ax.add_patch(FancyBboxPatch((px, py), PW, PH, boxstyle="round,pad=0,rounding_size=10",
                                    linewidth=1.6, edgecolor=col["stroke"], facecolor=col["fill"]))
        ax.text(px + PW/2, py + 28, PANEL_TITLES[pid], ha="center", va="center", fontsize=15, color=col["text"], weight="bold")
    pos = {}
    for e in entities:
        pid = e.get("panel")
        if pid not in panel_map:
            continue
        idx = e.get("index", 0)
        px = margin + order.index(pid) * (PW + GAP)
        py = margin + 60 + idx * 44
        ax.add_patch(FancyBboxPatch((px+30, py), PW-60, 32, boxstyle="round,pad=0,rounding_size=6",
                                    linewidth=1.2, edgecolor="#5A6B7A", facecolor="#FFFFFF"))
        col = PANEL_COLORS.get(pid, PANEL_COLORS["question"])
        ax.text(px + PW/2, py + 16, e.get("label", e["id"]), ha="center", va="center", fontsize=10, color=col["text"])
        pos[e["id"]] = (px + PW/2, py + 16)
    from matplotlib.lines import Line2D
    for r in spec.get("relations", []):
        f, t = r.get("from"), r.get("to")
        if f not in pos or t not in pos:
            continue
        x1, y1 = pos[f]; x2, y2 = pos[t]
        ax.add_line(Line2D([x1, x2], [y1, y2-14], color="#4A5A6A", lw=1.4))
        ax.annotate("", xy=(x2, y2-14), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color="#4A5A6A", lw=1.4))
    fig.tight_layout()
    fig.savefig(out_pdf, format="pdf")
    fig.savefig(out_png, format="png", dpi=dpi)
    plt.close(fig)

    from PIL import Image
    with Image.open(out_png) as im:
        pw, ph = im.size
        mode = im.mode
    result.update({
        "rendered": True,
        "dpi": dpi,
        "png_size_px": [pw, ph],
        "png_mode": mode,
        "font_used": cjk or "DejaVu Sans",
        "print_width_mm": round(W / 60 * 25.4, 1),
        "print_height_mm": round(H / 60 * 25.4, 1),
        "canvas_px": [int(W), int(H)],
    })
    return result


def build_element_map(spec, out_dir):
    """生成 element_map.json：每个实体/关系带 source（file+locator+quote），供回读核对。"""
    elmap = []
    for e in spec.get("entities", []):
        src = e.get("source", {})
        elmap.append({
            "id": e["id"],
            "label": e.get("label"),
            "panel": e.get("panel"),
            "source": src,
        })
    for r in spec.get("relations", []):
        src = r.get("source", {})
        elmap.append({
            "id": r.get("id", ""),
            "kind": "relation",
            "from": r.get("from"),
            "to": r.get("to"),
            "source": src,
        })
    path = os.path.join(out_dir, "element_map.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(elmap, f, ensure_ascii=False, indent=2)
    return elmap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    spec = load_spec(args.spec)
    os.makedirs(args.out, exist_ok=True)

    out_svg = os.path.join(args.out, "graphical_abstract.svg")
    out_pdf = os.path.join(args.out, "graphical_abstract.pdf")
    out_png = os.path.join(args.out, "graphical_abstract.png")

    render_svg(spec, out_svg)
    export = render_raster(spec, out_svg, out_pdf, out_png)
    elmap = build_element_map(spec, args.out)

    export_path = os.path.join(args.out, "export_report.json")
    with open(export_path, "w", encoding="utf-8") as f:
        json.dump(export, f, ensure_ascii=False, indent=2)

    # 自动回读核对并落盘 issues.json（避免流程漏步导致 verification_report.pass 永远为 false）
    issues_path = os.path.join(args.out, "issues.json")
    verified = False
    try:
        import subprocess
        import sys as _sys
        here = os.path.dirname(os.path.abspath(__file__))
        r = subprocess.run([_sys.executable, os.path.join(here, "verify_figure.py"),
                            "--svg", out_svg, "--map", os.path.join(args.out, "element_map.json"),
                            "--out", issues_path],
                           capture_output=True, timeout=120)
        verified = os.path.exists(issues_path)
    except Exception as ex:
        print("[WARN] 自动回读核对失败：%s" % ex)
    if not verified:
        # 兜底：如实记录"核对未执行"，不伪造 pass
        with open(issues_path, "w", encoding="utf-8") as f:
            json.dump({"issues": [{"sev": "warn", "code": "verify_not_run",
                                   "detail": "自动回读核对未执行，pass 无法确认"}],
                       "summary": {"n_errors": 0, "n_warnings": 1, "pass": False}},
                      f, ensure_ascii=False, indent=2)

    print("已生成：")
    print(f"  SVG: {out_svg}")
    print(f"  PDF: {out_pdf}")
    print(f"  PNG: {out_png}")
    print(f"  element_map: {len(elmap)} 个元素")
    print(f"  issues(回读核对): {issues_path}")
    print(f"  导出测量: {json.dumps(export, ensure_ascii=False)}")


if __name__ == "__main__":
    main()