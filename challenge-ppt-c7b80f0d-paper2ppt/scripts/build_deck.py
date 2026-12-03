#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_deck.py — 把 deck_plan.json 生成可编辑的幻灯片内容清单

只做确定性的事：读规划、校验每页主张/图表引用齐全、生成结构化的 slides.md 与
result.json。内容抽取由 SKILL.md 规则约束，脚本不硬编码抽取逻辑。

用法：
    python build_deck.py --plan deck_plan.json --out /app/output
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
        # 图表引用检查：引用了图就必须带编号、图注、来源
        for f_ in (s.get("figures") or []):
            for k in ("ref", "caption", "source"):
                if not f_.get(k):
                    warnings.append(f"第 {s.get('no')} 页图 {f_.get('ref','?')} 缺 {k}")

    # 生成结构化 slides.md（每页一个主张 + 图表引用 + 讲解备注）
    lines = ["# %s" % plan.get("title", ""), ""]
    for s in slides:
        lines.append("## 第 %s 页：%s" % (s.get("no"), s.get("claim", "")))
        for p in s.get("points", []):
            lines.append("- %s" % p)
        for f_ in (s.get("figures") or []):
            tag = "数据图" if f_.get("is_data") else "示意图"
            lines.append("- [%s] %s：%s（单位：%s，来源：%s）" % (
                tag, f_.get("ref", ""), f_.get("caption", ""),
                f_.get("unit", ""), f_.get("source", "")))
        if s.get("notes"):
            lines.append("_讲解：%s_" % s["notes"])
        lines.append("")
    lines.append("## 问答预案")
    for q in plan.get("qa", []):
        lines.append("- 问：%s" % q.get("q", ""))
        lines.append("  答：%s" % q.get("a", ""))

    out_md = os.path.join(args.out, "slides.md")
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    result = {
        "case_id": plan.get("case_id", ""),
        "status": "partial" if warnings else "success",
        "slide_count": len(slides),
        "warnings": warnings,
    }
    out_res = os.path.join(args.out, "result.json")
    json.dump(result, open(out_res, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print("已生成：%s" % out_md)
    print("结果：%s" % out_res)
    if warnings:
        print("警告：")
        for w in warnings:
            print("  - %s" % w)
        sys.exit(3)


if __name__ == "__main__":
    main()