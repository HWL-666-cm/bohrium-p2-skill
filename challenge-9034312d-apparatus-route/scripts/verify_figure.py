#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_figure.py — 回读核对（装置/路线图版）

生成图后，把 SVG 读回来，逐项验证科学正确性：
1. 每个流向的箭头终点几何上落在目标节点上（方向正确性的机器证明）
2. 图上节点与 spec 节点一一对应（无编造、无遗漏）
3. 每个节点/边带 source_ref 来源

用法：
    python verify_figure.py --spec spec.json --svg figure.svg --out verify.json
"""

import argparse
import json
import re
import sys


def issue(sev, code, detail):
    return {"severity": sev, "code": code, "detail": detail}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--svg", required=True)
    ap.add_argument("--out", default="verify.json")
    args = ap.parse_args()

    spec = json.load(open(args.spec, "r", encoding="utf-8"))
    svg = open(args.svg, "r", encoding="utf-8").read()

    issues = []

    # 提取节点几何
    node_boxes = {}
    for m in re.finditer(r'<g id="node-([^"]+)"[^>]*>(?:<ellipse cx="([\d.]+)" cy="([\d.]+)" rx="([\d.]+)" ry="([\d.]+)"|<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"|<polygon points="([^"]+)")', svg):
        nid = m.group(1)
        if m.group(2):  # ellipse
            cx, cy, rx, ry = map(float, m.group(2, 3, 4, 5))
            node_boxes[nid] = (cx - rx, cy - ry, cx + rx, cy + ry)
        elif m.group(6):  # rect
            x, y, w, h = map(float, m.group(6, 7, 8, 9))
            node_boxes[nid] = (x, y, x + w, y + h)
        else:  # polygon（含 parallelogram/diamond/hex）
            pts = [float(v) for v in m.group(10).replace(",", " ").split()]
            xs = pts[0::2]
            ys = pts[1::2]
            node_boxes[nid] = (min(xs), min(ys), max(xs), max(ys))

    # 节点覆盖检查
    spec_nodes = {n["id"] for n in spec.get("nodes", [])}
    drawn = set(node_boxes.keys())
    for nid in drawn:
        if nid not in spec_nodes:
            issues.append(issue("error", "extra-node", f"图上出现 spec 之外的节点 {nid}（可能编造）"))
    for nid in spec_nodes:
        if nid not in drawn:
            issues.append(issue("error", "missing-node", f"spec 节点 {nid} 未画出"))

    # 流向方向检查：箭头终点落在目标节点范围内
    edge_tips = {}
    for m in re.finditer(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"[^>]*data-from="([^"]+)" data-to="([^"]+)"', svg):
        x2, y2 = float(m.group(3)), float(m.group(4))
        f, t = m.group(5), m.group(6)
        edge_tips[(f, t)] = (x2, y2)

    for e in spec.get("edges", []):
        f, t = e.get("from"), e.get("to")
        if t not in node_boxes:
            continue
        key = (f, t)
        if key not in edge_tips:
            issues.append(issue("error", "missing-edge", f"流向 {f}->{t} 未画出箭头"))
            continue
        ex, ey = edge_tips[key]
        x0, y0, x1, y1 = node_boxes[t]
        if not (y0 - 3 <= ey <= y1 + 3) or not (x0 - 3 <= ex <= x1 + 3):
            issues.append(issue("error", "arrow-target-miss",
                                f"流向 {f}->{t} 箭头终点 ({ex:.0f},{ey:.0f}) 不在目标节点范围 [{x0:.0f},{x1:.0f}]x[{y0:.0f},{y1:.0f}]"))

    # 来源检查（source_ref 是数组）
    for n in spec.get("nodes", []):
        if not n.get("source_ref"):
            issues.append(issue("warning", "no-source", f"节点 {n['id']} 缺 source_ref"))
    for e in spec.get("edges", []):
        if not e.get("source_ref"):
            issues.append(issue("warning", "no-source", f"流向 {e.get('from')}->{e.get('to')} 缺 source_ref"))

    errs = [i for i in issues if i["severity"] == "error"]
    warns = [i for i in issues if i["severity"] == "warning"]
    result = {"n_errors": len(errs), "n_warnings": len(warns), "pass": len(errs) == 0, "issues": issues}
    json.dump(result, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    for i in issues:
        tag = "ERROR" if i["severity"] == "error" else "WARN "
        print(f"[check] {tag} {i['code']}: {i['detail']}")
    print(f"[check] {len(errs)} errors, {len(warns)} warnings -> {args.out}")
    print(f"[check] PASS={result['pass']}")
    sys.exit(0 if result["pass"] else 1)


if __name__ == "__main__":
    main()