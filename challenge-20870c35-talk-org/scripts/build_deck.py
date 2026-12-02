#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_deck.py — 把 talk_plan.json 生成可编辑的幻灯片内容清单

只做确定性的事：读规划、校验每页主张与证据齐全、生成结构化的 slides.md（每页
一个主张 + 证据 + 讲解备注），供平台渲染成幻灯片。不越界做美化。

用法：
    python build_deck.py --plan talk_plan.json --out /app/output
"""

import argparse
import json
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    plan = json.load(open(args.plan, "r", encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)

    slides = plan.get("slides", [])
    warnings = []
    for s in slides:
        if not s.get("claim"):
            warnings.append(f"第 {s.get('no')} 页缺少 claim（唯一主张）")
        if not s.get("evidence") and s.get("claim"):
            warnings.append(f"第 {s.get('no')} 页无 evidence（支撑证据）")

    # 生成结构化 slides.md
    lines = ["# 汇报：%s" % plan.get("goal", ""), ""]
    lines.append("## 听众：%s" % plan.get("audience", ""))
    lines.append("")
    for s in slides:
        lines.append("## 第 %s 页：%s" % (s.get("no"), s.get("claim", "")))
        lines.append("- 证据：%s" % s.get("evidence", ""))
        lines.append("- 强度：%s" % s.get("strength", "moderate"))
        if s.get("notes"):
            lines.append("- 讲解：%s" % s["notes"])
        lines.append("")
    lines.append("## 问答预案")
    lines.append("（见备注）")

    out_path = os.path.join(args.out, "slides.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    # result.json（极简，只回填 case_id + status）
    result = {
        "case_id": plan.get("case_id", ""),
        "status": "partial" if warnings else "success",
        "slide_count": len(slides),
        "warnings": warnings,
    }
    rpath = os.path.join(args.out, "result.json")
    json.dump(result, open(rpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(f"已生成：{out_path}")
    print(f"结果：{rpath}")
    if warnings:
        print("警告：")
        for w in warnings:
            print(f"  - {w}")
        sys.exit(3)


if __name__ == "__main__":
    main()