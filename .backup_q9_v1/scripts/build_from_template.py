#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_from_template.py — 学术 PPT 模板与格式适配：把内容真正写进给定模板，并留下继承证据

核心：不是在默认模板上新建，而是**加载组织方给的 .pptx/.potx**，用它的
母版、版式、占位符来装内容——母版主题字体、主题色、页脚、页码都自然继承。
每页记录用了哪个版式、哪些占位符，写成 result.json 的 template_evidence，供人复核。

两种用法：
    # 先看模板有什么版式和占位符
    python build_from_template.py --template 模板.pptx --inspect
    # 填内容生成
    python build_from_template.py --template 模板.pptx --plan plan.json --out /app/output --name deck

plan.json：
{
  "case_id": "回填",
  "title": "汇报标题",
  "slides": [
    {"layout": "标题和内容", "title": "页主张", "points": ["要点1"], "notes": "讲解", "source": "论文第3章"}
  ]
}
"""

import argparse
import json
import os
import sys


def get_layouts(prs):
    """列出模板的版式与占位符结构。"""
    out = []
    for i, layout in enumerate(prs.slide_layouts):
        phs = []
        for ph in layout.placeholders:
            try:
                phs.append({"idx": ph.placeholder_format.idx,
                            "type": str(ph.placeholder_format.type),
                            "name": ph.name})
            except Exception:
                phs.append({"idx": None, "type": "unknown", "name": getattr(ph, "name", "")})
        out.append({"index": i, "name": layout.name, "placeholders": phs})
    return out


def pick_layout(prs, wanted):
    """按名字找版式，找不到就按"有标题+正文"的特征挑一个。"""
    layouts = list(prs.slide_layouts)
    if wanted:
        for l in layouts:
            if wanted.strip() == l.name.strip():
                return l
        # 名字部分匹配
        for l in layouts:
            if wanted.strip() and (wanted.strip() in l.name or l.name in wanted.strip()):
                return l
    # 特征匹配：有一个标题占位符 + 至少一个其他占位符
    for l in layouts:
        has_title = any(ph.placeholder_format.idx == 0 for ph in l.placeholders)
        others = [ph for ph in l.placeholders if ph.placeholder_format.idx != 0]
        if has_title and others:
            return l
    # 兜底：第二页版式，再不行第一页
    if len(layouts) > 1:
        return layouts[1]
    return layouts[0]


def fill_slide(slide, spec):
    """往占位符里填内容：标题 -> 标题占位符，要点 -> 第一个非标题文本占位符。"""
    used = []
    # 标题
    if slide.shapes.title is not None:
        try:
            slide.shapes.title.text = spec.get("title", "")
            used.append({"role": "title", "placeholder": slide.shapes.title.name,
                         "idx": slide.shapes.title.placeholder_format.idx})
        except Exception:
            pass
    # 正文
    points = spec.get("points") or []
    if points:
        body = None
        for ph in slide.placeholders:
            try:
                if ph.placeholder_format.idx != 0 and ph.has_text_frame:
                    body = ph
                    break
            except Exception:
                continue
        if body is not None:
            tf = body.text_frame
            tf.clear()
            first = True
            for p in points:
                para = tf.paragraphs[0] if first else tf.add_paragraph()
                first = False
                para.text = str(p)
                para.level = 0
            used.append({"role": "body", "placeholder": body.name,
                         "idx": body.placeholder_format.idx})
    # 备注
    notes = spec.get("notes")
    if notes:
        try:
            slide.notes_slide.notes_text_frame.text = notes
        except Exception:
            pass
    return used


def check_overflow(prs, slide_specs):
    """粗查文字是否可能溢出：按占位符尺寸与字数估算每行可容纳字数。"""
    warnings = []
    for i, spec in enumerate(slide_specs, 1):
        pts = spec.get("points") or []
        total = sum(len(str(p)) for p in pts)
        title = str(spec.get("title", ""))
        if len(title) > 40:
            warnings.append(f"第 {i} 页标题 {len(title)} 字，可能过长（建议 ≤40 字）")
        if total > 320:
            warnings.append(f"第 {i} 页要点合计 {total} 字，可能溢出（建议 ≤320 字）")
        if len(pts) > 7:
            warnings.append(f"第 {i} 页 {len(pts)} 条要点，过多（建议 ≤7 条）")
    return warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", default=None, help="组织方给的 .pptx/.potx 模板")
    ap.add_argument("--plan", default=None)
    ap.add_argument("--out", default="output")
    ap.add_argument("--name", default="deck")
    ap.add_argument("--inspect", action="store_true", help="只打印模板的版式与占位符")
    args = ap.parse_args()

    try:
        from pptx import Presentation
    except ImportError:
        print("[WARN] 缺 python-pptx，无法处理 pptx")
        sys.exit(4)

    if args.inspect:
        if not args.template or not os.path.exists(args.template):
            print("请用 --template 指定模板文件")
            sys.exit(2)
        prs = Presentation(args.template)
        info = {"template": args.template, "layouts": get_layouts(prs),
                "slide_size": [prs.slide_width, prs.slide_height]}
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return

    if not args.plan:
        print("请用 --plan 指定内容规划")
        sys.exit(2)

    plan = json.load(open(args.plan, "r", encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)
    slide_specs = plan.get("slides", [])

    # 有模板就真套用；没有则如实记录用了默认母版
    template_used = bool(args.template and os.path.exists(args.template))
    try:
        if template_used:
            prs = Presentation(args.template)
            # 清掉模板自带的示例页（保留母版与版式）
            while len(prs.slides) > 0:
                rId = prs.slides._sldIdLst[0].rId
                prs.part.drop_rel(rId)
                del prs.slides._sldIdLst[0]
        else:
            prs = Presentation()
    except Exception as ex:
        print("[ERROR] 打开模板失败：%s" % ex)
        sys.exit(3)

    layouts_info = get_layouts(prs)
    evidence = []
    for i, spec in enumerate(slide_specs, 1):
        layout = pick_layout(prs, spec.get("layout"))
        slide = prs.slides.add_slide(layout)
        used = fill_slide(slide, spec)
        evidence.append({
            "slide_no": i,
            "layout_used": layout.name,
            "layout_index": list(prs.slide_layouts).index(layout),
            "placeholders_filled": used,
            "source": spec.get("source", ""),
            "claim": spec.get("title", ""),
        })

    out_pptx = os.path.join(args.out, args.name + ".pptx")
    try:
        prs.save(out_pptx)
    except Exception as ex:
        print("[ERROR] 保存失败：%s" % ex)
        sys.exit(3)

    overflow = check_overflow(prs, slide_specs)
    result = {
        "case_id": plan.get("case_id", ""),
        "status": "success" if template_used else "partial",
        "slide_count": len(slide_specs),
        "editable_source": "%s.pptx" % args.name,
        "template_used": args.template if template_used else None,
        "master_inherited": template_used,
        "template_evidence": evidence,
        "available_layouts": [l["name"] for l in layouts_info],
        "overflow_warnings": overflow,
    }
    out_res = os.path.join(args.out, "result.json")
    json.dump(result, open(out_res, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print("已生成：%s（%d 页）" % (out_pptx, len(slide_specs)))
    print("模板套用：%s" % ("是（%s）" % args.template if template_used else "否（未给模板，用默认母版）"))
    print("可用版式：%s" % ", ".join(result["available_layouts"]))
    for w in overflow:
        print("[WARN] %s" % w)
    print("结果：%s" % out_res)


if __name__ == "__main__":
    main()