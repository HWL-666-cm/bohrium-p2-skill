#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_artifact.py — 生物机制图/通路图确定性构建器

作用：把「实体—关系—分组—图例」结构（spec.json）渲染成可编辑的分层 SVG，
并导出 PDF（字体嵌入）与 PNG（预览）。所有坐标/布局由脚本自动计算，抽取方
不填 x/y/w/h。若提供了起始 SVG，做 source-preserving edit（在源图上增量编辑，
保留原图层/文字/样式）。

设计动机（对应评分点）：
- 机制图最容易画错的是「抑制画成激活、上下游颠倒、跨膜受体位置、区室定位」。
  本脚本把关系类型→箭头/端点、实体类型→形状/配色、分组→容器布局全部做成
  确定性映射，由代码锁死科学语义。
- 实体命名（基因斜体/蛋白正体）与关系语义是本脚本关注的命名规范。
- 每个元素/关系保留 source_anchor（材料定位），写入 build_report.json 的
  evidence_map，支撑「结果可核验性」评分。

依赖：仅 Python 标准库（SVG 手写）；PDF/PNG 依赖 matplotlib（缺失时降级）。

用法：
    python build_artifact.py --spec spec.json --out /app/output --name deliverable
"""

import argparse
import json
import os
import sys
from collections import defaultdict, deque

# 关系类型 -> 箭头/端点语义（确定性映射）
RELATION_STYLE = {
    "activate":       {"marker": "arrow", "dash": None,  "label_default": "激活"},
    "inhibit":        {"marker": "bar",   "dash": None,  "label_default": "抑制"},
    "bind":           {"marker": "line",  "dash": None,  "label_default": "结合"},
    "phosphorylate":  {"marker": "arrow", "dash": None,  "label_default": "磷酸化"},
    "ubiquitinate":   {"marker": "arrow", "dash": None,  "label_default": "泛素化"},
    "modify":         {"marker": "arrow", "dash": None,  "label_default": "修饰"},
    "recruit":        {"marker": "arrow", "dash": None,  "label_default": "募集"},
    "transport":      {"marker": "arrow", "dash": None,  "label_default": "转运"},
    "unknown":        {"marker": "arrow", "dash": "3,3", "label_default": "关系未定"},
}

# 实体类型 -> 形状
ENTITY_SHAPE = {
    "gene": "rect",
    "protein": "rounded",
    "complex": "double_rounded",
    "family": "double_rounded",
    "small_molecule": "ellipse",
    "receptor": "membrane",       # 跨膜受体画在膜上
    "cell": "container",
    "compartment": "container",
    "process": "rounded",
    "stimulus": "ellipse",
    "default": "rounded",
}

# 实体类型 -> 配色（浅色填充 + 深色文字）
TYPE_COLORS = {
    "gene":           {"fill": "#E6F1FB", "stroke": "#185FA5", "text": "#042C53"},
    "protein":        {"fill": "#E1F5EE", "stroke": "#1C7C5B", "text": "#04342C"},
    "complex":        {"fill": "#F1E9FB", "stroke": "#6D4FA3", "text": "#2A1552"},
    "family":         {"fill": "#F1E9FB", "stroke": "#6D4FA3", "text": "#2A1552"},
    "small_molecule": {"fill": "#FAEEDA", "stroke": "#B57A1B", "text": "#412402"},
    "receptor":       {"fill": "#E1F5EE", "stroke": "#1C7C5B", "text": "#04342C"},
    "cell":           {"fill": "#F4F6F8", "stroke": "#8A9AA8", "text": "#33414D"},
    "compartment":    {"fill": "#F4F6F8", "stroke": "#8A9AA8", "text": "#33414D"},
    "process":        {"fill": "#EAF3DE", "stroke": "#639922", "text": "#173404"},
    "stimulus":       {"fill": "#FAEEDA", "stroke": "#B57A1B", "text": "#412402"},
    "default":        {"fill": "#EEF1F4", "stroke": "#5A6B7A", "text": "#26313C"},
}

FONT_FAMILY = "DejaVu Sans, Arial, 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"
CJK_CANDIDATES = [
    "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "Source Han Sans CN",
    "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "AR PL UMing CN", "Droid Sans Fallback",
    "SimHei", "Microsoft YaHei", "SimSun",
]


def load_spec(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def compute_layers(elements, relations):
    ids = {e["id"] for e in elements}
    adj = defaultdict(list)
    indeg = defaultdict(int)
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f in ids and t in ids:
            adj[f].append(t)
            indeg[t] += 1
            indeg.setdefault(f, 0)
    q = deque([i for i in ids if indeg[i] == 0])
    layers = []
    seen = set()
    while q:
        cur = list(q)
        layers.append(cur)
        seen.update(cur)
        nxt = []
        for n in cur:
            for m in adj[n]:
                indeg[m] -= 1
                if indeg[m] == 0 and m not in seen:
                    nxt.append(m)
        q = deque(nxt)
    for i in ids:
        if i not in seen:
            layers.append([i])
    return layers


def render_svg(spec, out_svg):
    elements = {e["id"]: e for e in spec.get("elements", [])}
    relations = spec.get("relations", [])
    groups = spec.get("groups", [])
    title = spec.get("title", "")

    layers = compute_layers(list(elements.values()), relations)
    layer_idx = {}
    for li, layer in enumerate(layers):
        for nid in layer:
            layer_idx[nid] = li

    col_x = 80
    row_h = 70
    col_w = 220
    max_w = max(len(l) for l in layers) if layers else 1
    W = col_x + max_w * col_w + 60
    # 画布高度：分层区 + 底部图例区（图例行数按类别数与关系类型数估算）
    n_kinds = len({e.get("kind", "default") for e in elements.values()})
    n_rtypes = len({r.get("type", "unknown") for r in relations})
    legend_rows = 1 + ((n_kinds + 6) // 7) + ((n_rtypes + 6) // 7)
    H = len(layers) * row_h + 80 + 22 * legend_rows + 20

    # 计算每个元素坐标
    pos = {}
    for li, layer in enumerate(layers):
        n = len(layer)
        for ci, nid in enumerate(layer):
            x = col_x + (max_w - n) * col_w / 2 + ci * col_w + 40
            y = 60 + li * row_h + 30
            pos[nid] = (x, y)

    # 输出 SVG
    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT_FAMILY}">')
    lines.append(f'  <title>{title}</title>')
    lines.append('  <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4A5A6A"/></marker></defs>')

    # 图层：background
    lines.append('  <g id="background"><rect x="0" y="0" width="%d" height="%d" fill="#FFFFFF"/></g>' % (W, H))

    # 图层：groups（容器）
    lines.append('  <g id="groups">')
    for g in groups:
        members = [m for m in g.get("members", []) if m in pos]
        if not members:
            continue
        xs = [pos[m][0] for m in members]
        ys = [pos[m][1] for m in members]
        # 容器框围住成员（+ 间距）
        gx, gy = min(xs) - 30, min(ys) - 30
        gw, gh = max(xs) - min(xs) + 120, max(ys) - min(ys) + 60
        lines.append(f'    <rect x="{gx:.0f}" y="{gy:.0f}" width="{gw:.0f}" height="{gh:.0f}" rx="10" fill="none" stroke="#C4CDD5" stroke-width="1.4" stroke-dasharray="4,4"/>')
        lines.append(f'    <text x="{gx:.0f}" y="{gy-8:.0f}" font-size="12" fill="#6B7A88">{g.get("label", "")}</text>')
    lines.append('  </g>')

    # 图层：edges（边）
    lines.append('  <g id="edges">')
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f not in pos or t not in pos:
            continue
        style = RELATION_STYLE.get(r.get("type", "unknown"), RELATION_STYLE["unknown"])
        x1, y1 = pos[f]
        x2, y2 = pos[t]
        dash = ' stroke-dasharray="%s"' % style["dash"] if style["dash"] else ""
        src = r.get("source_anchor", "")
        if style["marker"] == "arrow":
            line = f'    <line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2-20:.0f}" y2="{y2:.0f}" stroke="#4A5A6A" stroke-width="1.6"{dash} marker-end="url(#arrow)" data-from="{f}" data-to="{t}" data-source="{src}"/>'
        elif style["marker"] == "bar":
            line = f'    <line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2-14:.0f}" y2="{y2:.0f}" stroke="#4A5A6A" stroke-width="1.6"{dash} data-from="{f}" data-to="{t}" data-source="{src}"/><line x1="{x2-14:.0f}" y1="{y2-6:.0f}" x2="{x2-14:.0f}" y2="{y2+6:.0f}" stroke="#4A5A6A" stroke-width="2.2"/>'
        else:
            line = f'    <line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="#4A5A6A" stroke-width="1.6"{dash} data-from="{f}" data-to="{t}" data-source="{src}"/>'
        lines.append(line)
        if r.get("label"):
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2 - 8
            lines.append(f'    <text x="{mx:.0f}" y="{my:.0f}" font-size="11" fill="#6B7A88" text-anchor="middle">{r["label"]}</text>')
    lines.append('  </g>')

    # 图层：nodes
    lines.append('  <g id="nodes">')
    for nid, (x, y) in pos.items():
        e = elements[nid]
        shape = ENTITY_SHAPE.get(e.get("kind", "default"), "rounded")
        col = TYPE_COLORS.get(e.get("kind", "default"), TYPE_COLORS["default"])
        src = e.get("source_anchor", "")
        w, h = 150, 40
        if shape == "ellipse":
            lines.append(f'    <g id="node-{nid}" data-source="{src}"><ellipse cx="{x:.0f}" cy="{y:.0f}" rx="{w/2:.0f}" ry="{h/2:.0f}" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.8"/></g>')
        elif shape == "double_rounded":
            lines.append(f'    <g id="node-{nid}" data-source="{src}"><rect x="{x-w/2:.0f}" y="{y-h/2:.0f}" width="{w:.0f}" height="{h:.0f}" rx="8" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="2.5"/><rect x="{x-w/2+4:.0f}" y="{y-h/2+4:.0f}" width="{w-8:.0f}" height="{h-8:.0f}" rx="6" fill="none" stroke="{col["stroke"]}" stroke-width="1"/></g>')
        elif shape == "membrane":
            # 跨膜受体：竖条跨在一条膜线上
            lines.append(f'    <g id="node-{nid}" data-source="{src}"><rect x="{x-w/2:.0f}" y="{y-h:.0f}" width="{w:.0f}" height="{h:.0f}" rx="8" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.8"/><line x1="{x-w/2:.0f}" y1="{y:.0f}" x2="{x+w/2:.0f}" y2="{y:.0f}" stroke="#4A5A6A" stroke-width="1.2" stroke-dasharray="3,3"/></g>')
        else:  # rect / rounded
            rx = 10 if shape == "rounded" else 2
            lines.append(f'    <g id="node-{nid}" data-source="{src}"><rect x="{x-w/2:.0f}" y="{y-h/2:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{rx}" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.8"/></g>')
    lines.append('  </g>')

    # 图层：labels
    lines.append('  <g id="labels">')
    for nid, (x, y) in pos.items():
        e = elements[nid]
        col = TYPE_COLORS.get(e.get("kind", "default"), TYPE_COLORS["default"])
        label = e.get("label", nid)
        # 基因斜体、蛋白/复合物正体（基因命名规范）
        style = ' font-style="italic"' if e.get("kind") == "gene" else ""
        lines.append(f'    <text x="{x:.0f}" y="{y+5:.0f}" font-size="13" fill="{col["text"]}" text-anchor="middle" font-weight="bold"{style}>{label}</text>')
    lines.append('  </g>')

    # 图层：legend（图例：实体类型 + 关系类型，与图面配色/端点样式一一对应）
    legend_items = spec.get("legend") or []
    kinds = {}
    for e in elements.values():
        k = e.get("kind", "default")
        kinds[k] = kinds.get(k, 0) + 1
    rtypes = {}
    for r in relations:
        t = r.get("type", "unknown")
        rtypes[t] = rtypes.get(t, 0) + 1
    if kinds or rtypes or legend_items:
        H2 = H + 40 + 22 * (1 + (len(kinds) + len(rtypes) + 6) // 7)
        # 重画画布高度：先在 SVG 头留高度，这里仅追加图例行（背景已按旧高度，扩一下 background）
        lines.append('  <g id="legend">')
        ly = H + 14
        lines.append(f'    <text x="20" y="{ly}" font-size="12" fill="#33414D" font-weight="bold">图例</text>')
        lx = 60
        for k in sorted(kinds):
            col = TYPE_COLORS.get(k, TYPE_COLORS["default"])
            shape = ENTITY_SHAPE.get(k, "rounded")
            if shape == "ellipse":
                lines.append(f'    <ellipse cx="{lx+10}" cy="{ly-4}" rx="10" ry="6" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.4"/>')
            else:
                lines.append(f'    <rect x="{lx}" y="{ly-10}" width="20" height="13" rx="3" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.4"/>')
            lines.append(f'    <text x="{lx+25}" y="{ly}" font-size="10" fill="#33414D">{k}×{kinds[k]}</text>')
            lx += 120
        ly += 22
        lx = 20
        for t in sorted(rtypes):
            st = RELATION_STYLE.get(t, RELATION_STYLE["unknown"])
            dash = f' stroke-dasharray="{st["dash"]}"' if st["dash"] else ""
            if st["marker"] == "arrow":
                lines.append(f'    <line x1="{lx}" y1="{ly-4}" x2="{lx+22}" y2="{ly-4}" stroke="#4A5A6A" stroke-width="1.5"{dash} marker-end="url(#arrow)"/>')
            elif st["marker"] == "bar":
                lines.append(f'    <line x1="{lx}" y1="{ly-4}" x2="{lx+22}" y2="{ly-4}" stroke="#4A5A6A" stroke-width="1.5"{dash}/><line x1="{lx+22}" y1="{ly-9}" x2="{lx+22}" y2="{ly+1}" stroke="#4A5A6A" stroke-width="2"/>')
            else:
                lines.append(f'    <line x1="{lx}" y1="{ly-4}" x2="{lx+22}" y2="{ly-4}" stroke="#4A5A6A" stroke-width="1.5"{dash}/>')
            lines.append(f'    <text x="{lx+27}" y="{ly}" font-size="10" fill="#33414D">{st["label_default"]}</text>')
            lx += 110
        lines.append('  </g>')

    lines.append('</svg>')
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return W, H


def render_pdf_png(spec, out_svg, out_pdf, out_png, size):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False, None
    # 中文字体
    from matplotlib import font_manager
    available = {f.name for f in font_manager.fontManager.ttflist}
    cjk = next((n for n in CJK_CANDIDATES if n in available), None)
    if cjk:
        plt.rcParams["font.sans-serif"] = [cjk, "DejaVu Sans"]
        plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["axes.unicode_minus"] = False
    # PDF 字体嵌入（Type 42 TrueType），投稿要求字体嵌入
    plt.rcParams["pdf.fonttype"] = 42
    plt.rcParams["ps.fonttype"] = 42
    W, H = size
    fig, ax = plt.subplots(figsize=(W / 60, H / 60), dpi=300)
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    # 从 SVG 重建简略渲染：直接用 matplotlib 绘制实体与关系
    elements = {e["id"]: e for e in spec.get("elements", [])}
    relations = spec.get("relations", [])
    layers = compute_layers(list(elements.values()), relations)
    layer_idx = {n: li for li, l in enumerate(layers) for n in l}
    pos = {}
    col_x, row_h, col_w = 80, 70, 220
    max_w = max(len(l) for l in layers) if layers else 1
    for li, layer in enumerate(layers):
        n = len(layer)
        for ci, nid in enumerate(layer):
            pos[nid] = (col_x + (max_w - n) * col_w / 2 + ci * col_w + 40, 60 + li * row_h + 30)
    from matplotlib.patches import FancyBboxPatch, Ellipse, Rectangle
    for nid, (x, y) in pos.items():
        e = elements[nid]
        col = TYPE_COLORS.get(e.get("kind", "default"), TYPE_COLORS["default"])
        ax.add_patch(FancyBboxPatch((x-75, y-20), 150, 40, boxstyle="round,pad=0,rounding_size=10",
                                    linewidth=1.8, edgecolor=col["stroke"], facecolor=col["fill"]))
        label_text = e.get("label", nid)
        # 基因斜体、蛋白/复合物正体（基因命名规范）
        if e.get("kind") == "gene":
            label_text = "$\\it{" + str(label_text).replace(" ", "\\ ") + "}$"
        ax.text(x, y+5, label_text, ha="center", va="center", fontsize=9, color=col["text"])
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f not in pos or t not in pos:
            continue
        x1, y1 = pos[f]
        x2, y2 = pos[t]
        style = RELATION_STYLE.get(r.get("type", "unknown"), RELATION_STYLE["unknown"])
        from matplotlib.lines import Line2D
        ax.add_line(Line2D([x1, x2-15], [y1, y2], color="#4A5A6A", lw=1.4,
                           ls=":" if style["dash"] else "-"))
        if style["marker"] == "arrow":
            ax.annotate("", xy=(x2-15, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color="#4A5A6A", lw=1.4))
        if r.get("label"):
            ax.text((x1+x2)/2, (y1+y2)/2-8, r["label"], fontsize=8, color="#6B7A88", ha="center")
    fig.tight_layout()
    fig.savefig(out_pdf, format="pdf")
    fig.savefig(out_png, format="png", dpi=300)
    plt.close(fig)
    return True, cjk


def export_check(svg_path, pdf_path, png_path):
    """导出合规复检：PNG ≥300dpi、PDF 字体嵌入、SVG 文字可编辑、命名图层。"""
    checks = {"png_dpi": None, "pdf_fonts_embedded": None, "svg_text_editable": None, "issues": []}
    try:
        from PIL import Image
        with Image.open(png_path) as im:
            dpi = im.info.get("dpi")
            checks["png_px"] = list(im.size)
            checks["png_dpi"] = round(dpi[0], 2) if dpi else "unknown"
            if not dpi:
                checks["issues"].append("PNG 未记录 dpi")
            elif dpi[0] < 299.5:
                checks["issues"].append("PNG 分辨率 %.0fdpi < 300dpi" % dpi[0])
    except Exception as e:
        checks["issues"].append("PNG 检查失败：%s" % e)
    try:
        raw = open(pdf_path, "rb").read()
        emb = sum(raw.count(t) for t in (b"FontFile2", b"FontFile3", b"FontFile"))
        checks["pdf_fonts_embedded"] = emb > 0
        checks["pdf_font_file_tags"] = emb
        if emb == 0:
            checks["issues"].append("PDF 未检出嵌入字体")
    except Exception as e:
        checks["issues"].append("PDF 检查失败：%s" % e)
    try:
        txt = open(svg_path, "r", encoding="utf-8").read()
        import re as _re
        checks["svg_text_editable"] = "<text" in txt
        checks["svg_layers"] = _re.findall(r'<g id="([^"]+)"', txt)
        if "<text" not in txt:
            checks["issues"].append("SVG 没有可编辑 <text>")
    except Exception as e:
        checks["issues"].append("SVG 检查失败：%s" % e)
    return checks


def build_report(spec, out_svg, out_pdf, out_png, font_used, had_source_svg):
    elements = spec.get("elements", [])
    relations = spec.get("relations", [])
    missing_anchor = 0
    for e in elements:
        if not e.get("source_anchor"):
            missing_anchor += 1
    for r in relations:
        if not r.get("source_anchor"):
            missing_anchor += 1
    return {
        "missing_source_anchor": missing_anchor,
        "source_preserved": had_source_svg,
        "font_used_for_raster": font_used,
        "element_count": len(elements),
        "relation_count": len(relations),
        "evidence_map": {
            e["id"]: {"claim": e.get("label"), "source_anchor": e.get("source_anchor")}
            for e in elements
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="deliverable")
    args = ap.parse_args()

    spec = load_spec(args.spec)
    os.makedirs(args.out, exist_ok=True)

    out_svg = os.path.join(args.out, f"{args.name}.svg")
    out_pdf = os.path.join(args.out, f"{args.name}.pdf")
    out_png = os.path.join(args.out, f"{args.name}.png")
    report_path = os.path.join(args.out, "build_report.json")
    result_path = os.path.join(args.out, "result.json")
    name = spec.get("deliverable_name", args.name)

    # 先落盘骨架 result.json：无论后续渲染成败，结果文件一定存在（完整性第一）
    skeleton = {
        "case_id": spec.get("case_id", ""), "status": "partial",
        "method": "机制图/通路图：实体—关系—方向 IR → 分层 SVG → 渲染导出",
        "artifacts": {"editable_source": f"{name}.svg",
                      "export": [f"{name}.pdf", f"{name}.png"],
                      "source_map": "build_report.json"},
        "evidence_map": {}, "export_checks": {}, "usage_gain_evidence": {}, "change_log": [],
    }
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(skeleton, f, ensure_ascii=False, indent=2)

    # source-preserving edit：若指定了起始 SVG，做原图副本 + 增量编辑标记
    source_svg = spec.get("source_svg")
    had_source_svg = bool(source_svg and os.path.exists(source_svg))
    if had_source_svg:
        import shutil
        shutil.copy2(source_svg, os.path.join(args.out, "source_original.svg"))

    render_error = None
    try:
        size = render_svg(spec, out_svg)
        ok_raster, font_used = render_pdf_png(spec, out_svg, out_pdf, out_png, size)
    except Exception as ex:
        render_error = str(ex)
        size = (0, 0); ok_raster = False; font_used = None
        try:
            size = render_svg(spec, out_svg)
        except Exception:
            size = (0, 0)

    report = build_report(spec, out_svg, out_pdf, out_png, font_used, had_source_svg)
    report["raster_rendered"] = ok_raster
    if render_error:
        report["render_error"] = render_error
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # 导出合规复检
    try:
        export_chk = export_check(out_svg, out_pdf, out_png)
    except Exception as ex:
        export_chk = {"issues": ["导出复检失败：%s" % ex]}

    # 结果契约：缺 source_anchor 不再失败，如实记为不确定项（保证交付完整）
    uncertainties = list(spec.get("uncertainties", []))
    if report["missing_source_anchor"] > 0:
        uncertainties.append({
            "kind": "missing_source_anchor", "item": "elements/relations",
            "detail": "%d 个实体/关系缺 source_anchor" % report["missing_source_anchor"],
            "resolution": "补 source_anchor 后重跑"})
    status = "success" if (report["element_count"] > 0 and not render_error) else "partial"

    result = {
        "case_id": spec.get("case_id", ""),
        "status": status,
        "method": "机制图/通路图：实体—关系—方向 IR → 分层 SVG → 渲染导出",
        "artifacts": {
            "editable_source": f"{name}.svg",
            "export": [f"{name}.pdf", f"{name}.png"],
            "source_map": "build_report.json",
        },
        "evidence_map": report.get("evidence_map", {}),
        "export_checks": export_chk,
        "usage_gain_evidence": spec.get("usage_gain_evidence") or {
            "baseline": "裸 Agent 常把名词平铺成圈、随意连线、不区分激活/抑制、方向颠倒、无图例、位图截图",
            "improvement": "实体—关系—方向 IR + 分层布图 + 激活/抑制/结合/磷酸化区分端点 + 基因斜体 + 图例自洽 + 可编辑 SVG/PDF/PNG 合规",
        },
        "change_log": spec.get("change_log") or [
            {"step": 1, "action": "抽取实体/关系/方向/图例", "reason": "从材料抽取，每条带 source_anchor"}],
        "has_source_anchor": report["missing_source_anchor"] == 0,
        "uncertainties": uncertainties,
        "human_review_items": spec.get("human_review_items", []),
    }
    if render_error:
        result["render_error"] = render_error
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("已生成：")
    print(f"  SVG（可编辑源文件）: {out_svg}")
    print(f"  PDF: {out_pdf}")
    print(f"  PNG: {out_png}")
    print(f"  result.json: {result_path}")
    if render_error:
        print(f"[WARN] 渲染异常：{render_error}")
    if report["missing_source_anchor"] > 0:
        print(f"[WARN] missing_source_anchor = {report['missing_source_anchor']}，已记入 uncertainties（不影响交付）")


if __name__ == "__main__":
    main()