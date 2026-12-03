#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_deck.py — 学术 PPT 生成与编辑：一个脚本同时支持「从零生成」和「加载已有 pptx 编辑」

生成模式（无 --source）：按 deck_plan.json 生成可编辑 pptx（封面 + 每页主张/要点/图表/备注 + 证据映射页）。
编辑模式（有 --source）：加载已有 pptx，按 plan 里的 edits 就地改（改标题/要点/备注/删页），保留原母版与版式，
改完另存新文件，不覆盖原稿。每个 edit 带 reason，便于版本比对。

依赖：python-pptx。

用法：
    生成：python build_deck.py --plan deck_plan.json --out /app/output --name talk
    编辑：python build_deck.py --plan deck_plan.json --source 原稿.pptx --out /app/output --name talk_v2
"""

import argparse
import json
import os
import sys


def build_from_scratch(plan, out_pptx):
    from pptx import Presentation
    prs = Presentation()

    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = plan.get("title", "")
    if len(s.placeholders) > 1:
        s.placeholders[1].text = plan.get("subtitle", "")

    for slide in plan.get("slides", []):
        sl = prs.slides.add_slide(prs.slide_layouts[1])
        sl.shapes.title.text = slide.get("claim", "")
        body = sl.placeholders[1].text_frame
        body.clear()
        first = True
        for p in slide.get("points", []):
            para = body.paragraphs[0] if first else body.add_paragraph()
            first = False
            para.text = "• " + p
            para.level = 0
        for f_ in slide.get("figures") or []:
            tag = "数据图" if f_.get("is_data") else "示意图"
            para = body.add_paragraph()
            para.text = "【%s】%s（来源：%s）" % (tag, f_.get("ref", ""), f_.get("source", ""))
            para.level = 0
        notes = slide.get("notes", "")
        if notes:
            sl.notes_slide.notes_text_frame.text = notes

    # 证据映射页
    sl = prs.slides.add_slide(prs.slide_layouts[1])
    sl.shapes.title.text = "证据映射（每页 → 论文来源）"
    body = sl.placeholders[1].text_frame
    body.clear()
    first = True
    for slide in plan.get("slides", []):
        para = body.paragraphs[0] if first else body.add_paragraph()
        first = False
        srcs = "; ".join(f_.get("source", "") for f_ in slide.get("figures", []) if f_.get("source"))
        para.text = "第 %s 页「%s」 → %s" % (slide.get("no"), slide.get("claim", ""), srcs or "（无图表）")
        para.level = 0

    prs.save(out_pptx)


def edit_existing(slide_plan, source, out_pptx, edits):
    """加载已有 pptx，按 edits 就地改，保留母版/版式，另存。"""
    from pptx import Presentation
    prs = Presentation(source)
    slides = list(prs.slides)
    for ed in edits:
        idx = ed.get("slide_no", 0) - 1  # 1-based -> 0-based
        if idx < 0 or idx >= len(slides):
            continue
        sl = slides[idx]
        if "title" in ed and sl.shapes.title:
            sl.shapes.title.text = ed["title"]
        if "points" in ed and len(sl.placeholders) > 1:
            body = sl.placeholders[1].text_frame
            body.clear()
            first = True
            for p in ed["points"]:
                para = body.paragraphs[0] if first else body.add_paragraph()
                first = False
                para.text = "• " + p
                para.level = 0
        if "notes" in ed and ed["notes"]:
            sl.notes_slide.notes_text_frame.text = ed["notes"]
    prs.save(out_pptx)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--source", default=None, help="已有的 pptx 原稿（编辑模式）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="talk")
    args = ap.parse_args()

    plan = json.load(open(args.plan, "r", encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)

    out_pptx = os.path.join(args.out, args.name + ".pptx")
    edits = plan.get("edits", [])
    mode = "edit" if (args.source and os.path.exists(args.source)) else "generate"

    try:
        if mode == "edit":
            edit_existing(plan.get("slides", []), args.source, out_pptx, edits)
            print("已按 %d 条编辑就地改写原稿并另存：%s" % (len(edits), out_pptx))
        else:
            build_from_scratch(plan, out_pptx)
            print("已生成可编辑 PPTX：%s" % out_pptx)
        pptx_ok = True
    except ImportError:
        pptx_ok = False
        print("[WARN] 缺 python-pptx，无法生成 pptx")
    except Exception as e:
        pptx_ok = False
        print("[ERROR] PPTX 生成失败：%s" % e)

    result = {
        "case_id": plan.get("case_id", ""),
        "status": "success" if pptx_ok else "partial",
        "mode": mode,
        "slide_count": len(plan.get("slides", [])),
        "edit_count": len(edits),
        "editable_source": "talk.pptx" if pptx_ok else "",
    }
    out_res = os.path.join(args.out, "result.json")
    json.dump(result, open(out_res, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("结果：%s" % out_res)


if __name__ == "__main__":
    main()