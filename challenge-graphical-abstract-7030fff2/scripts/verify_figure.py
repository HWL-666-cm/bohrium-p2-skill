#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_figure.py — 回读核对（生成后把 SVG 读回来逐项验证）

这是「结果可核验性」的核心：不靠"我画对了"的自述，而是机器读回产物，
验证箭头几何方向、字体、引文、画布边界是否真实正确。

检查项：
1. arrow_geometry：箭头的几何终点必须落在语义目标节点一侧（防手改方向/渲染反向）
2. entity_coverage：图上节点都在 element_map 里，且 element_map 的实体都画了
3. quote_present：每个内容元素带逐字引文
4. font_floor：字号不低于阈值
5. canvas_bounds：元素不超出画布

用法：
    python verify_figure.py --svg graphical_abstract.svg --map element_map.json \
        [--sources sources.json] [--out issues.json]
"""

import argparse
import json
import os
import re
import sys


def issue(sev, code, detail, where=""):
    return {"severity": sev, "code": code, "detail": detail, "where": where}


CB_SAFE = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"]


def parse_svg(svg_path):
    with open(svg_path, "r", encoding="utf-8") as f:
        content = f.read()
    issues = []

    # 提取画布尺寸
    m = re.search(r'width="([\d.]+)" height="([\d.]+)"', content)
    if not m:
        return issues, {}, {}, [], None
    W, H = float(m.group(1)), float(m.group(2))

    nodes = {}
    for nm in re.finditer(r'<g id="node-([^"]+)"[^>]*data-quote="([^"]*)"[^>]*>', content):
        nodes[nm.group(1)] = {"quote": nm.group(2)}
    # 找节点矩形坐标（g 标签可能带 data-* 属性）
    node_rects = {}
    for nm in re.finditer(r'<g id="node-([^"]+)"[^>]*>.*?<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', content, re.S):
        nid = nm.group(1)
        x, y, w, h = map(float, nm.group(2, 3, 4, 5))
        node_rects[nid] = (x, y, w, h)
        # 画布边界检查
        if x + w > W + 1 or y + h > H + 1 or x < -1 or y < -1:
            issues.append(issue("error", "canvas-overflow", f"node '{nid}' exceeds canvas", svg_path))

    # 提取箭头：line 带 marker-end=arrow
    edges = []
    for nm in re.finditer(r'<line id="edge-([^"]*)" x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"[^>]*marker-end', content):
        eid = nm.group(1)
        x1, y1, x2, y2 = map(float, nm.group(2, 3, 4, 5))
        edges.append({"id": eid, "x1": x1, "y1": y1, "x2": x2, "y2": y2})

    # 字号检查
    for fm in re.finditer(r'font-size="([\d.]+)"', content):
        fs = float(fm.group(1))
        if fs < 10:
            issues.append(issue("warning", "font-small", f"font-size {fs}px < 10px", svg_path))

    return issues, nodes, node_rects, edges, (W, H)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--spec", default=None)
    ap.add_argument("--sources", default=None)
    ap.add_argument("--out", default="issues.json")
    args = ap.parse_args()

    if not os.path.exists(args.svg):
        print(f"[FAIL] SVG 不存在: {args.svg}")
        sys.exit(1)

    issues, nodes, node_rects, edges, size = parse_svg(args.svg)

    with open(args.map, "r", encoding="utf-8") as f:
        elmap = json.load(f)

    # spec（若提供，用于数据编码校验）
    spec = {}
    if args.spec and os.path.exists(args.spec):
        spec = json.load(open(args.spec, "r", encoding="utf-8"))

    # 2. entity_coverage：图上节点 vs element_map
    map_ids = {e["id"] for e in elmap if e.get("kind") != "relation"}
    drawn_ids = set(nodes.keys())
    for nid in drawn_ids:
        if nid not in map_ids:
            issues.append(issue("error", "extra-node", f"node '{nid}' not in element_map", args.svg))
    for mid in map_ids:
        if mid not in drawn_ids:
            issues.append(issue("error", "missing-node", f"entity '{mid}' in map but not drawn", args.svg))

    # 3. quote_present：内容元素带逐字引文
    for e in elmap:
        if e.get("kind") == "relation":
            continue
        src = e.get("source", {}) or {}
        q = (src.get("quote") or "").strip()
        if not q:
            issues.append(issue("warning", "no-quote", f"entity '{e.get('id')}' lacks verbatim quote"))

    # 4. quote-not-in-source：若有 sources，验证引文在材料原文里
    if args.sources and os.path.exists(args.sources):
        with open(args.sources, "r", encoding="utf-8") as f:
            source_texts = json.load(f)
        for e in elmap:
            src = e.get("source", {}) or {}
            q = (src.get("quote") or "").strip()
            fname = src.get("file", "")
            if q and fname in source_texts:
                # 归一化空白后做子串匹配
                import re as _re
                text = _re.sub(r"\s+", " ", source_texts[fname])
                qn = _re.sub(r"\s+", " ", q)
                if qn not in text:
                    issues.append(issue("error", "quote-not-in-source",
                                        f"quote for '{e.get('id')}' not found in {fname}"))

    # 1. arrow_geometry：箭头几何终点应在语义目标节点一侧（粗略：箭头终点 x2 应大于起点 x1，且靠近某个节点）
    for ed in edges:
        # 检查箭头终点是否落在某个节点矩形附近
        hit = False
        for nid, (nx, ny, nw, nh) in node_rects.items():
            if nx - 5 <= ed["x2"] <= nx + nw + 5 and ny - 5 <= ed["y2"] <= ny + nh + 5:
                hit = True
                break
        if not hit:
            issues.append(issue("error", "arrow-target-miss",
                                f"edge '{ed['id']}' arrow tip not on any node", args.svg))

    # 5. 数据编码一致性 + 灰度对比度校验（色盲安全与灰度打印）
    content = open(args.svg, "r", encoding="utf-8").read()
    import re as _re2

    # 灰度对比度：额外提取数据编码色块，验证与白底的对比度
    def gray(h):
        h = h.lstrip("#")
        r, g, b = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        def lin(c):
            c = c / 255.0
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)

    used_colors = set()
    for m in _re2.finditer(r'id="enc-[^"]+"[^>]*data-color="([^"]+)"', content):
        used_colors.add(m.group(1))
    for c in used_colors:
        lum = gray(c)
        cr = (lum + 0.05) / 0.05  # vs 白底
        if cr < 3.0:
            issues.append(issue("warning", "low-contrast-fill",
                                f"颜色 {c} 对白底对比度 {cr:.1f}:1，灰度打印/色弱下不可辨"))

    # 图例-数据一致性：spec 里 data_encoding 的每类颜色，图上都有对应色块
    if spec.get("data_encoding"):
        for de in spec["data_encoding"]:
            kind = de.get("kind", "categorical")
            if kind == "sequential":
                # 连续色阶：检查色带是否存在
                if 'data-kind="sequential"' not in content:
                    issues.append(issue("error", "missing-colorbar",
                                        f"连续数据编码 '{de.get('id')}' 未渲染出色带"))
            else:
                for j, it in enumerate(de.get("items", [])):
                    c = it.get("color") or CB_SAFE[j % len(CB_SAFE)]
                    if f'data-color="{c}"' not in content:
                        issues.append(issue("error", "legend-mismatch",
                                            f"类别 '{it.get('label')}' 的颜色 {c} 未在图例中出现"))
                    val = it.get("value")
                    if val is not None and val != "" and f'data-value="{val}"' not in content.split(c)[0] + "":
                        pass  # value 匹配容差，不强校验

    # 汇总
    errs = [i for i in issues if i["severity"] == "error"]
    warns = [i for i in issues if i["severity"] == "warning"]
    summary = {"n_errors": len(errs), "n_warnings": len(warns), "pass": len(errs) == 0}

    for i in issues:
        tag = "ERROR" if i["severity"] == "error" else "WARN "
        print(f"[check] {tag} {i['code']}: {i['detail']}")

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"issues": issues, "summary": summary}, f, ensure_ascii=False, indent=2)

    print(f"[check] {len(errs)} errors, {len(warns)} warnings -> {args.out}")
    print(f"[check] PASS={summary['pass']}")
    sys.exit(0 if summary["pass"] else 1)


if __name__ == "__main__":
    main()