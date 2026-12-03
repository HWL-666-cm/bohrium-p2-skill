#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_deck.py — 把 talk_plan.json 生成可编辑的 PPTX 演示文件

按题面交付要求，产出真正的「可编辑演示文件」：每页含主张、证据、证据强度、讲解备注
（写进备注栏），末尾加证据映射页。可继续编辑、可播放、可复核。

依赖：python-pptx（生成 PPTX）；缺 python-pptx 时降级为 slides.md 并告警。

用法：
    python build_deck.py --plan talk_plan.json --out /app/output --name talk
"""

import argparse
import json
import os
import sys


def build_pptx(plan, out_pptx):
    from pptx import Presentation

    prs = Presentation()

    # 封面页
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = plan.get("goal", "")
    if len(s.placeholders) > 1:
        s.placeholders[1].text = "听众：" + plan.get("audience", "")

    # 内容页
    for slide in plan.get("slides", []):
        sl = prs.slides.add_slide(prs.slide_layouts[1])
        sl.shapes.title.text = slide.get("claim", "")

        body = sl.placeholders[1].text_frame
        body.clear()
        # 证据 + 强度
        para = body.paragraphs[0]
        para.text = "证据：" + slide.get("evidence", "")
        para.level = 0
        p2 = body.add_paragraph()
        p2.text = "证据强度：" + slide.get("strength", "moderate")
        p2.level = 0

        # 备注：讲解
        notes = slide.get("notes", "")
        if notes:
            sl.notes_slide.notes_text_frame.text = notes

    # 证据映射页（每页→证据来源）
    sl = prs.slides.add_slide(prs.slide_layouts[1])
    sl.shapes.title.text = "证据映射（每页 → 来源）"
    body = sl.placeholders[1].text_frame
    body.clear()
    first = True
    for slide in plan.get("slides", []):
        para = body.paragraphs[0] if first else body.add_paragraph()
        first = False
        para.text = "第 %s 页「%s」 → %s" % (slide.get("no"), slide.get("claim", ""), slide.get("evidence", ""))
        para.level = 0

    prs.save(out_pptx)


def build_md(plan, out_md):
    lines = ["# %s" % plan.get("goal", ""), "", "听众：%s" % plan.get("audience", ""), ""]
    for s in plan.get("slides", []):
        lines.append("## %s" % s.get("claim", ""))
        lines.append("- 证据：%s" % s.get("evidence", ""))
        lines.append("")
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="talk")
    args = ap.parse_args()

    plan = json.load(open(args.plan, "r", encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)

    slides = plan.get("slides", [])
    warnings = []
    for s in slides:
        if not s.get("claim"):
            warnings.append("第 %s 页缺少 claim（主张）" % s.get("no"))
        if not s.get("evidence"):
            warnings.append("第 %s 页无 evidence（证据）" % s.get("no"))

    out_pptx = os.path.join(args.out, args.name + ".pptx")
    try:
        build_pptx(plan, out_pptx)
        pptx_ok = True
    except ImportError:
        pptx_ok = False
        out_md = os.path.join(args.out, "slides.md")
        build_md(plan, out_md)
        print("[WARN] 缺 python-pptx，降级为 slides.md")
    except Exception as e:
        pptx_ok = False
        print("[ERROR] PPTX 生成失败：%s" % e)

    result = {
        "case_id": plan.get("case_id", ""),
        "status": "success" if (pptx_ok and not warnings) else "partial",
        "slide_count": len(slides),
        "editable_source": "talk.pptx" if pptx_ok else "slides.md",
        "warnings": warnings,
    }
    out_res = os.path.join(args.out, "result.json")
    json.dump(result, open(out_res, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    if pptx_ok:
        print("已生成可编辑 PPTX：%s" % out_pptx)
    print("结果：%s" % out_res)
    if warnings:
        print("警告：")
        for w in warnings:
            print("  - %s" % w)
        sys.exit(3)


if __name__ == "__main__":
    main()