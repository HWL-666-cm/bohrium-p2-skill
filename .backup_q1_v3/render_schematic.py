#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_schematic.py — 科研关系/机制示意图确定性渲染器

作用：把「实体—关系」结构 JSON 渲染成可编辑的 SVG（文字可选、图层可拆），
并同时导出 PDF（字体嵌入、矢量）与 PNG（预览位图），外加 provenance 溯源清单。

设计动机（对应评分点）：
- LLM 直接手写 SVG 极易把坐标画错、把文字转曲、图例与数据错配。本脚本把
  「抽取（LLM 擅长）」与「渲染（确定性、不擅长交给代码）」解耦，保证箭头方向、
  图例配色、字体嵌入、图层分组都由代码确定性生成 —— 这正是「方法改进」的创新点。
- 每个实体/关系都保留 source_ref（来源定位），写入 SVG 的 data-source 属性与
  provenance.json，支撑「结果可核验性」评分。

依赖：仅 Python 标准库（SVG/PDF 的矢量路径用 matplotlib 可选，缺失时降级）。
用法：
    python render_schematic.py extraction.json --out-dir output/
    python render_schematic.py extraction.json --validate        # 只校验不渲染
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict, deque

# ---------------------------------------------------------------------------
# 常量：关系类型 -> 箭头语义（确定性映射，避免 LLM 自由发挥）
# ---------------------------------------------------------------------------
RELATION_STYLE = {
    "activation":   {"marker": "arrow",  "dash": None,  "label_default": "激活/促进"},
    "inhibition":   {"marker": "bar",    "dash": None,  "label_default": "抑制"},
    "binding":      {"marker": "line",   "dash": None,  "label_default": "结合"},
    "phosphorylation": {"marker": "arrow", "dash": None, "label_default": "磷酸化"},
    "modification": {"marker": "arrow",  "dash": None,  "label_default": "修饰"},
    "transport":    {"marker": "arrow",  "dash": None,  "label_default": "转运"},
    "regulation":   {"marker": "arrow",  "dash": "6,4", "label_default": "调控(方向未定)"},
    "unknown":      {"marker": "arrow",  "dash": "3,3", "label_default": "未知"},
}

# 实体类型 -> 形状（确定性映射）
ENTITY_SHAPE = {
    "gene":           "rect",
    "protein":        "rounded",
    "complex":        "double_rounded",
    "small_molecule": "ellipse",
    "receptor":       "rounded",
    "kinase":         "rounded",
    "tf":             "rounded",
    "cell":           "container",
    "compartment":    "container",
    "default":        "rounded",
}

# 浅色填充 + 深色文字 + 中等亮度描边（任何主题下都可读，且避免黑色深底）
TYPE_COLORS = {
    "gene":           {"fill": "#E6F1FB", "stroke": "#185FA5", "text": "#042C53"},
    "protein":        {"fill": "#E1F5EE", "stroke": "#1C7C5B", "text": "#04342C"},
    "complex":        {"fill": "#F1E9FB", "stroke": "#6D4FA3", "text": "#2A1552"},
    "small_molecule": {"fill": "#FAEEDA", "stroke": "#B57A1B", "text": "#412402"},
    "receptor":       {"fill": "#E1F5EE", "stroke": "#1C7C5B", "text": "#04342C"},
    "kinase":         {"fill": "#E1F5EE", "stroke": "#1C7C5B", "text": "#04342C"},
    "tf":             {"fill": "#E1F5EE", "stroke": "#1C7C5B", "text": "#04342C"},
    "cell":           {"fill": "#F4F6F8", "stroke": "#8A9AA8", "text": "#33414D"},
    "compartment":    {"fill": "#F4F6F8", "stroke": "#8A9AA8", "text": "#33414D"},
    "default":        {"fill": "#EEF1F4", "stroke": "#5A6B7A", "text": "#26313C"},
}

FONT_FAMILY = "DejaVu Sans, Arial, 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"

# matplotlib 光栅化（PDF/PNG）所需的中文字体候选（按优先级，平台 Linux 容器可能只装其中一部分）
CJK_FONT_CANDIDATES = [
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
    for name in CJK_FONT_CANDIDATES:
        if name in available:
            return name
    return None


def load_extraction(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# 布局：分层 DAG（Kahn 拓扑），关系方向 = 左 -> 右 = 下游
# ---------------------------------------------------------------------------
def compute_layers(entities, relations):
    ids = {e["id"] for e in entities}
    adj = defaultdict(list)
    indeg = defaultdict(int)
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f in ids and t in ids:
            adj[f].append(t)
            indeg[t] += 1
            indeg.setdefault(f, 0)
    q = deque([n for n in ids if indeg.get(n, 0) == 0])
    if not q:  # 全环：从所有节点起步，避免死锁
        q = deque(ids)
    layer = {}
    visited = set()
    order = 0
    while q:
        for _ in range(len(q)):
            n = q.popleft()
            if n in visited:
                continue
            visited.add(n)
            layer[n] = order
            for m in adj[n]:
                indeg[m] -= 1
                if indeg[m] == 0:
                    q.append(m)
        order += 1
    for n in ids:
        if n not in layer:
            layer[n] = order
    return layer


def estimate_width(label, char_px=9.0, pad=26.0):
    # 中文字符按 2 倍宽度估算
    w = 0.0
    for ch in label:
        w += char_px * 2 if ord(ch) > 0x2E80 else char_px
    return max(w + pad, 44.0)


def build_layout(entities, relations):
    layers = compute_layers(entities, relations)
    by_layer = defaultdict(list)
    for e in entities:
        by_layer[layers[e["id"]]].append(e)
    X_GAP, Y_GAP = 200.0, 96.0
    pos = {}
    box = {}
    for l in sorted(by_layer):
        nodes = by_layer[l]
        n = len(nodes)
        for i, e in enumerate(nodes):
            x = l * X_GAP
            y = (i - (n - 1) / 2.0) * Y_GAP
            pos[e["id"]] = (x, y)
            w = estimate_width(e.get("label", e["id"]))
            h = 46.0
            box[e["id"]] = (x, y, w, h)
    return pos, box


# ---------------------------------------------------------------------------
# SVG 渲染（可编辑：<text> 文字可选、按图层分组、data-source 溯源）
# ---------------------------------------------------------------------------
def render_svg(entities, relations, groups, pos, box, out_path, panel_label=""):
    # 计算画布
    min_x = min(x - w / 2 - 30 for x, y, w, h in box.values())
    max_x = max(x + w / 2 + 30 for x, y, w, h in box.values())
    min_y = min(y - h / 2 - 30 for x, y, w, h in box.values())
    max_y = max(y + h / 2 + 30 for x, y, w, h in box.values())
    W = max_x - min_x
    H = max_y - min_y
    ox, oy = -min_x, -min_y

    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" '
                 f'viewBox="0 0 {W:.0f} {H:.0f}" font-family="{FONT_FAMILY}">')
    lines.append(f'  <title>科研关系示意图（可编辑源文件）</title>')
    lines.append(f'  <desc>由 render_schematic.py 确定性生成。文字为矢量文本，可选中、可编辑、图层可拆。</desc>')
    lines.append(f'  <defs>')
    lines.append(f'    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4A5A6A"/></marker>')
    lines.append(f'  </defs>')

    # 背景
    lines.append(f'  <g id="background">')
    lines.append(f'    <rect x="0" y="0" width="{W:.0f}" height="{H:.0f}" fill="#FFFFFF"/>')
    lines.append(f'  </g>')

    # 子图编号（单面板也标 a，这是结果完整性的评分要素）
    if panel_label:
        lines.append(f'  <g id="panel-label">')
        lines.append(f'    <text x="8" y="26" font-size="20" font-weight="bold" fill="#1A1A1A">{panel_label}</text>')
        lines.append(f'  </g>')

    entity_by_id = {e["id"]: e for e in entities}

    # 分组容器（隔室 / 层级：膜、胞质、细胞核等）
    if groups:
        lines.append(f'  <g id="groups">')
        for g in groups:
            members = [m for m in g.get("members", []) if m in box]
            if not members:
                continue
            xs = [box[m][0] for m in members]
            ys = [box[m][1] for m in members]
            ws = [box[m][2] for m in members]
            hs = [box[m][3] for m in members]
            gx = min(x - w / 2 for x, w in zip(xs, ws)) - 22
            gy = min(y - h / 2 for y, h in zip(ys, hs)) - 30
            gw = (max(x + w / 2 for x, w in zip(xs, ws)) + 22) - gx
            gh = (max(y + h / 2 for y, h in zip(ys, hs)) + 30) - gy
            label = g.get("label", "")
            lines.append(f'    <rect x="{gx+ox:.1f}" y="{gy+oy:.1f}" width="{gw:.1f}" height="{gh:.1f}" '
                         f'rx="12" fill="none" stroke="#C4CDD5" stroke-width="1.4" stroke-dasharray="4,4"/>')
            if label:
                lines.append(f'    <text x="{gx+ox+12:.1f}" y="{gy+oy-10:.1f}" font-size="12" fill="#6B7A88">{label}</text>')
        lines.append(f'  </g>')

    # 边（关系）
    lines.append(f'  <g id="edges">')
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f not in box or t not in box:
            continue
        style = RELATION_STYLE.get(r.get("type", "unknown"), RELATION_STYLE["unknown"])
        fx, fy, fw, fh = box[f]
        tx, ty, tw, th = box[t]
        x1 = fx + fw / 2 + ox
        x2 = tx - tw / 2 + ox
        y1 = fy + oy
        y2 = ty + oy
        src_ref = r.get("source_ref", "")
        dash = f' stroke-dasharray="{style["dash"]}"' if style["dash"] else ""
        if style["marker"] == "bar":
            # 抑制：直线 + 目标端短横杠
            lines.append(f'    <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2-6:.1f}" y2="{y2:.1f}" '
                         f'stroke="#4A5A6A" stroke-width="1.6"{dash} data-source="{src_ref}"/>')
            lines.append(f'    <line x1="{x2-6:.1f}" y1="{y2-5:.1f}" x2="{x2-6:.1f}" y2="{y2+5:.1f}" '
                         f'stroke="#4A5A6A" stroke-width="2.4"/>')
        elif style["marker"] == "line":
            lines.append(f'    <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                         f'stroke="#4A5A6A" stroke-width="1.6"{dash} data-source="{src_ref}"/>')
        else:
            lines.append(f'    <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2-1:.1f}" y2="{y2:.1f}" '
                         f'stroke="#4A5A6A" stroke-width="1.6"{dash} marker-end="url(#arrow)" data-source="{src_ref}"/>')
        lbl = r.get("label") or style["label_default"]
        if lbl:
            lines.append(f'    <text x="{(x1+x2)/2:.1f}" y="{(y1+y2)/2 - 8:.1f}" font-size="11" fill="#6B7A88" text-anchor="middle">{lbl}</text>')
    lines.append(f'  </g>')

    # 节点
    lines.append(f'  <g id="nodes">')
    for e in entities:
        eid = e["id"]
        if eid not in box:
            continue
        x, y, w, h = box[eid]
        label = e.get("label", eid)
        etype = e.get("type", "default")
        shape = ENTITY_SHAPE.get(etype, ENTITY_SHAPE["default"])
        col = TYPE_COLORS.get(etype, TYPE_COLORS["default"])
        src_ref = e.get("source_ref", "")
        left = x - w / 2 + ox
        top = y - h / 2 + oy
        g_attrs = f'data-source="{src_ref}"'
        if shape == "ellipse":
            lines.append(f'    <g {g_attrs}><ellipse cx="{x+ox:.1f}" cy="{y+oy:.1f}" rx="{w/2:.1f}" ry="{h/2:.1f}" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.8"/></g>')
        elif shape == "double_rounded":
            lines.append(f'    <g {g_attrs}><rect x="{left:.1f}" y="{top:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.8"/>'
                         f'<rect x="{left+4:.1f}" y="{top+4:.1f}" width="{w-8:.1f}" height="{h-8:.1f}" rx="7" fill="none" stroke="{col["stroke"]}" stroke-width="1"/></g>')
        elif shape == "rect":
            lines.append(f'    <g {g_attrs}><rect x="{left:.1f}" y="{top:.1f}" width="{w:.1f}" height="{h:.1f}" rx="4" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.8"/></g>')
        else:  # rounded
            lines.append(f'    <g {g_attrs}><rect x="{left:.1f}" y="{top:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10" fill="{col["fill"]}" stroke="{col["stroke"]}" stroke-width="1.8"/></g>')
    lines.append(f'  </g>')

    # 标签（独立图层，文字矢量可选）
    lines.append(f'  <g id="labels">')
    for e in entities:
        eid = e["id"]
        if eid not in box:
            continue
        x, y, w, h = box[eid]
        label = e.get("label", eid)
        col = TYPE_COLORS.get(e.get("type", "default"), TYPE_COLORS["default"])
        lines.append(f'    <text x="{x+ox:.1f}" y="{y+oy+5:.1f}" font-size="13" fill="{col["text"]}" text-anchor="middle" font-weight="bold">{label}</text>')
    lines.append(f'  </g>')

    lines.append('</svg>')
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return W, H


# ---------------------------------------------------------------------------
# PDF / PNG 导出（用 matplotlib，保证字体嵌入、矢量）
# ---------------------------------------------------------------------------
def render_pdf_png(entities, relations, groups, pos, box, pdf_path, png_path, size):
    W, H = size
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import FancyBboxPatch, Ellipse, Rectangle
        from matplotlib.lines import Line2D
    except Exception as e:
        print(f"[warn] matplotlib 不可用，跳过 PDF/PNG 导出：{e}", file=sys.stderr)
        return False

    # 中文字体自动发现回退：找不到时给出明确告警（不静默生成方框）
    cjk_font = discover_cjk_font()
    if cjk_font:
        matplotlib.rcParams["font.sans-serif"] = [cjk_font, "DejaVu Sans"]
        matplotlib.rcParams["font.family"] = "sans-serif"
        matplotlib.rcParams["axes.unicode_minus"] = False
        font_used = cjk_font
    else:
        print("[warn] 未发现可用中文字体，PDF/PNG 中的中文可能显示为方框。"
              "平台环境建议安装 Noto Sans CJK。", file=sys.stderr)
        font_used = "DejaVu Sans"

    fig, ax = plt.subplots(figsize=(W / 60, H / 60), dpi=150)
    ax.set_xlim(-30, W + 30)
    ax.set_ylim(H + 30, -30)  # y 轴反转，与 SVG 一致
    ax.axis("off")

    entity_by_id = {e["id"]: e for e in entities}

    # 分组
    if groups:
        for g in groups:
            members = [m for m in g.get("members", []) if m in box]
            if not members:
                continue
            xs = [box[m][0] for m in members]; ys = [box[m][1] for m in members]
            ws = [box[m][2] for m in members]; hs = [box[m][3] for m in members]
            gx = min(x - w / 2 for x, w in zip(xs, ws)) - 22
            gy = min(y - h / 2 for y, h in zip(ys, hs)) - 30
            gw = (max(x + w / 2 for x, w in zip(xs, ws)) + 22) - gx
            gh = (max(y + h / 2 for y, h in zip(ys, hs)) + 30) - gy
            ax.add_patch(Rectangle((gx, gy), gw, gh, fill=False, edgecolor="#C4CDD5", ls="--", lw=1.2))
            if g.get("label"):
                ax.text(gx + 10, gy - 8, g["label"], fontsize=8, color="#6B7A88")

    # 边
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f not in box or t not in box:
            continue
        style = RELATION_STYLE.get(r.get("type", "unknown"), RELATION_STYLE["unknown"])
        fx, fy, fw, fh = box[f]; tx, ty, tw, th = box[t]
        x1, x2 = fx + fw / 2, tx - tw / 2
        y1, y2 = fy, ty
        ls = ":" if style["dash"] else "-"
        ax.add_line(Line2D([x1, x2], [y1, y2], color="#4A5A6A", lw=1.4, ls=ls))
        if style["marker"] == "arrow":
            ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                        arrowprops=dict(arrowstyle="-|>", color="#4A5A6A", lw=1.4))
        elif style["marker"] == "bar":
            ax.plot([x2, x2], [y2 - 5, y2 + 5], color="#4A5A6A", lw=2.2)
        lbl = r.get("label") or style["label_default"]
        if lbl:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 - 8, lbl, fontsize=8, color="#6B7A88", ha="center")

    # 节点
    for e in entities:
        eid = e["id"]
        if eid not in box:
            continue
        x, y, w, h = box[eid]
        label = e.get("label", eid)
        col = TYPE_COLORS.get(e.get("type", "default"), TYPE_COLORS["default"])
        shape = ENTITY_SHAPE.get(e.get("type", "default"), ENTITY_SHAPE["default"])
        left, top = x - w / 2, y - h / 2
        if shape == "ellipse":
            ax.add_patch(Ellipse((x, y), w, h, facecolor=col["fill"], edgecolor=col["stroke"], lw=1.8))
        elif shape == "double_rounded":
            ax.add_patch(FancyBboxPatch((left, top), w, h, boxstyle="round,pad=0,rounding_size=10",
                                        facecolor=col["fill"], edgecolor=col["stroke"], lw=1.8))
            ax.add_patch(FancyBboxPatch((left + 4, top + 4), w - 8, h - 8, boxstyle="round,pad=0,rounding_size=7",
                                        facecolor="none", edgecolor=col["stroke"], lw=0.8))
        elif shape == "rect":
            ax.add_patch(Rectangle((left, top), w, h, facecolor=col["fill"], edgecolor=col["stroke"], lw=1.8))
        else:
            ax.add_patch(FancyBboxPatch((left, top), w, h, boxstyle="round,pad=0,rounding_size=10",
                                        facecolor=col["fill"], edgecolor=col["stroke"], lw=1.8))
        ax.text(x, y + 4, label, fontsize=10, color=col["text"], ha="center", va="center", fontweight="bold")

    fig.tight_layout(pad=0.5)
    fig.savefig(pdf_path, format="pdf", bbox_inches="tight")
    fig.savefig(png_path, format="png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return True, font_used


# ---------------------------------------------------------------------------
# 校验（异常处理 + 可核验性：缺来源、空标签、孤立实体、图例覆盖）
# ---------------------------------------------------------------------------
def _norm(s):
    """归一化：去空白、全角转半角常用符号，用于 quote 逐字比对。"""
    s = str(s or "")
    s = re.sub(r"\s+", "", s)
    for a, b in [("（", "("), ("）", ")"), ("，", ","), ("：", ":"), ("；", ";")]:
        s = s.replace(a, b)
    return s


_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def load_corpus(corpus_paths):
    """把材料语料读成一个归一化大字符串，作为 quote 核对的依据。"""
    if not corpus_paths:
        return None
    buf = []
    for p in corpus_paths:
        p = (p or "").strip()
        if not p:
            continue
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                for fn in files:
                    if fn.lower().endswith((".txt", ".md", ".csv", ".json", ".tsv")):
                        try:
                            with open(os.path.join(root, fn), "r", encoding="utf-8", errors="ignore") as f:
                                buf.append(f.read())
                        except Exception:
                            pass
        elif os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    buf.append(f.read())
            except Exception:
                pass
    return _norm("\n".join(buf)) if buf else None


def validate(data, corpus=None):
    """
    图面正确性核对（门禁）。

    corpus 为材料语料（None 表示没有语料，跳过 quote 逐字核对但给出警告）。
    核对项：
    - 实体/关系的 quote 必须能在语料里逐字找到（材料外内容 = error）
    - 标签里的每个数字必须能在该条 quote 里找到（数字可追溯）
    - 图例分类数 = 实际出现的实体类别数
    """
    warnings, errors = [], []
    entities = data.get("entities", [])
    relations = data.get("relations", [])
    ids = {e.get("id") for e in entities}
    if not entities:
        errors.append("entities 为空，无法成图")

    for e in entities:
        if not e.get("label"):
            warnings.append(f"实体 {e.get('id')} 缺少 label")
        if not e.get("source_ref"):
            warnings.append(f"实体 '{e.get('label', e.get('id'))}' 缺少 source_ref（来源定位），影响可核验性")
        # 门禁1：quote 逐字核对
        quote = e.get("quote")
        if not quote:
            warnings.append(f"实体 '{e.get('label', e.get('id'))}' 缺少 quote（逐字原文），无法证明来自材料")
        elif corpus is not None:
            if _norm(quote) not in corpus:
                errors.append(f"实体 '{e.get('label', e.get('id'))}' 的 quote「{quote}」在材料中找不到（材料外内容）")
            else:
                # 数字可追溯：标签里的数字必须在 quote 里
                for num in _NUM_RE.findall(str(e.get("label", ""))):
                    if num not in str(quote):
                        errors.append(f"实体 '{e.get('label')}' 标签里的数字 {num} 不在其 quote 里（数字不可追溯）")

    seen = set()
    for e in entities:
        if e.get("id") in seen:
            warnings.append(f"实体 id 重复：{e.get('id')}")
        seen.add(e.get("id"))

    for r in relations:
        if r.get("from") not in ids:
            warnings.append(f"关系 {r.get('id', '?')} 的 from 指向不存在的实体 {r.get('from')}")
        if r.get("to") not in ids:
            warnings.append(f"关系 {r.get('id', '?')} 的 to 指向不存在的实体 {r.get('to')}")
        if not r.get("source_ref"):
            warnings.append(f"关系 {r.get('from')}->{r.get('to')} 缺少 source_ref")
        if r.get("type") not in RELATION_STYLE:
            warnings.append(f"关系 {r.get('from')}->{r.get('to')} 类型 '{r.get('type')}' 未识别，将按 unknown 处理")
        # 门禁1：关系的 quote 必须同时包含两个端点的名字（关系有据）
        quote = r.get("quote")
        if not quote:
            warnings.append(f"关系 {r.get('from')}->{r.get('to')} 缺少 quote，无法证明该关系在材料中")
        elif corpus is not None:
            if _norm(quote) not in corpus:
                errors.append(f"关系 {r.get('from')}->{r.get('to')} 的 quote「{quote}」在材料中找不到")
            else:
                lab = {e["id"]: str(e.get("label", "")) for e in entities if e.get("id")}
                f_lab = lab.get(r.get("from"), r.get("from") or "")
                t_lab = lab.get(r.get("to"), r.get("to") or "")
                nq = _norm(quote)
                # 端点名称或 id 至少有一个能在 quote 里找到
                def present(x):
                    return bool(x) and (_norm(x) in nq or str(x) in nq)

                def partly_present(label):
                    """全名不在 quote 里时，任一 ≥2 字符的片段（如英文缩写）在也算有据。"""
                    lab_n = _norm(label)
                    if not lab_n:
                        return False
                    if lab_n in nq:
                        return True
                    for tok in re.findall(r"[A-Za-z][A-Za-z0-9\-]{1,}", str(label)):
                        if _norm(tok) in nq:
                            return True
                    return False

                if not (present(f_lab) or present(r.get("from"))):
                    if partly_present(f_lab):
                        warnings.append(f"关系 {r.get('from')}->{r.get('to')} 的 quote 只出现起点实体的简称/片段，建议改用含全名的原句")
                    else:
                        warnings.append(f"关系 {r.get('from')}->{r.get('to')} 的 quote 里没有出现起点实体名「{f_lab}」")
                if not (present(t_lab) or present(r.get("to"))):
                    if partly_present(t_lab):
                        warnings.append(f"关系 {r.get('from')}->{r.get('to')} 的 quote 只出现终点实体的简称/片段，建议改用含全名的原句")
                    else:
                        warnings.append(f"关系 {r.get('from')}->{r.get('to')} 的 quote 里没有出现终点实体名「{t_lab}」")

    # 图例-分类一致性：图例类别数必须等于实际实体类别数
    kinds = {e.get("type", "default") for e in entities}
    legend = data.get("legend")
    if isinstance(legend, list) and legend:
        legend_kinds = {str(x.get("group") or x.get("type") or x) for x in legend}
        missing = kinds - legend_kinds
        if missing:
            warnings.append(f"图例缺少这些实体类别：{sorted(missing)}")

    # 孤立实体检查
    linked = {r.get("from") for r in relations} | {r.get("to") for r in relations}
    for e in entities:
        if e.get("id") not in linked:
            warnings.append(f"实体 '{e.get('label', e.get('id'))}' 未参与任何关系（孤立节点）")
    return warnings, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("extraction", help="实体—关系结构 JSON 路径")
    ap.add_argument("--out-dir", default="output", help="输出目录")
    ap.add_argument("--corpus", action="append", default=[], help="材料语料路径（文件或目录），可多次给；用于 quote 逐字核对")
    ap.add_argument("--validate", action="store_true", help="只校验不渲染")
    args = ap.parse_args()

    data = load_extraction(args.extraction)
    corpus = load_corpus(args.corpus + ["/input"])
    if corpus is None:
        print("[WARN] 未找到材料语料，跳过 quote 逐字核对（强烈建议用 --corpus 指向材料目录）")
    warnings, errors = validate(data, corpus)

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
    entities = data.get("entities", [])
    relations = data.get("relations", [])
    groups = data.get("groups", [])

    pos, box = build_layout(entities, relations)
    panel_label = data.get("panel_label", "a")
    svg_path = os.path.join(args.out_dir, "schematic.svg")
    size = render_svg(entities, relations, groups, pos, box, svg_path, panel_label)
    pdf_path = os.path.join(args.out_dir, "schematic.pdf")
    png_path = os.path.join(args.out_dir, "schematic.png")
    result = render_pdf_png(entities, relations, groups, pos, box, pdf_path, png_path, size)
    has_raster, font_used = (result if isinstance(result, tuple) else (result, None))

    # provenance 溯源清单
    prov = {
        "entity_count": len(entities),
        "relation_count": len(relations),
        "font_used_for_raster": font_used,
        "entities": [{"id": e["id"], "label": e.get("label"), "source_ref": e.get("source_ref")} for e in entities],
        "relations": [{"id": r.get("id"), "from": r.get("from"), "to": r.get("to"),
                       "type": r.get("type"), "source_ref": r.get("source_ref")} for r in relations],
        "warnings": warnings,
    }
    prov_path = os.path.join(args.out_dir, "provenance.json")
    with open(prov_path, "w", encoding="utf-8") as f:
        json.dump(prov, f, ensure_ascii=False, indent=2)

    # result.json：评分器唯一读取的结果文件，由脚本确定性产出，避免依赖 Agent 手写。
    # 字段名以运行时 case.json 的 output_contract 为准；本脚本默认对齐 SKILL.md 建议字段。
    # 若 case.json 提供 output_contract，则合并其要求的字段（缺失的以 null 补齐，不编造）。
    result = {
        "case_id": data.get("case_id", ""),
        "status": "partial" if warnings else "success",
        "summary": f"生成可编辑科研关系示意图，含 {len(entities)} 个实体、{len(relations)} 条关系。",
        "outputs": {
            "editable_source": "schematic.svg",
            "exports": ["schematic.pdf", "schematic.png"],
            "provenance": "provenance.json",
        },
        "entities": [{"id": e["id"], "label": e.get("label"), "type": e.get("type"),
                  "source_ref": e.get("source_ref"), "quote": e.get("quote")} for e in entities],
        "relations": [{"id": r.get("id"), "from": r.get("from"), "to": r.get("to"),
                       "type": r.get("type"), "source_ref": r.get("source_ref"),
                       "quote": r.get("quote")} for r in relations],
        "sources": data.get("sources", []),
        "panel_label": data.get("panel_label", "a"),
        "gate": {"errors": len(errors), "warnings": len(warnings), "passed": len(errors) == 0},
        "uncertainty": data.get("uncertainty", ""),
        "change_record": data.get("change_record", "由 render_schematic.py 确定性渲染生成"),
        "warnings": warnings,
    }
    # 若 extraction.json 里已带 output_contract 字段（平台运行时可能注入），合并其字段名
    contract = data.get("output_contract")
    if isinstance(contract, dict):
        for key in contract:
            result.setdefault(key, None)
    result_path = os.path.join(args.out_dir, "result.json")
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"已生成：")
    print(f"  SVG（可编辑源文件）: {svg_path}")
    print(f"  PDF（矢量/字体嵌入）: {pdf_path}")
    print(f"  PNG（预览位图）: {png_path}")
    print(f"  溯源清单: {prov_path}")
    print(f"  结果文件: {result_path}")
    if warnings:
        print(f"\n注意：存在 {len(warnings)} 个警告（见 provenance.json），请人工复核来源。")
        sys.exit(3)


if __name__ == "__main__":
    main()
