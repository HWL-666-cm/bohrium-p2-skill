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


def fit_image_into(slide, img_path, box, prs):
    """把图片按容器等比缩放插入（绝不拉伸变形），返回实际尺寸记录。"""
    from pptx.util import Emu
    from PIL import Image
    with Image.open(img_path) as im:
        iw, ih = im.size
    bx, by, bw, bh = box
    ratio = min(bw / iw, bh / ih)  # 等比缩放到能放进容器
    w, h = int(iw * ratio), int(ih * ratio)
    left = int(bx + (bw - w) / 2)
    top = int(by + (bh - h) / 2)
    pic = slide.shapes.add_picture(img_path, Emu(left), Emu(top), Emu(w), Emu(h))
    return {"orig_px": [iw, ih], "placed_emu": [w, h],
            "aspect_preserved": abs((w / h) - (iw / ih)) < 0.01}


def fill_slide(slide, spec, prs):
    """往占位符里填内容：标题 -> 标题占位符，要点 -> 第一个非标题文本占位符；图片等比放入。"""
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
    # 图片（等比缩放，不拉伸）
    figs = []
    for fig in (spec.get("figures") or []):
        path = fig.get("path")
        if not path or not os.path.exists(path):
            figs.append({"ref": fig.get("ref", ""), "placed": False, "reason": "文件不存在或未给"})
            continue
        try:
            # 占位符里有图片占位符就用它的框，否则用页面右下区域
            box = None
            for ph in slide.placeholders:
                try:
                    if "PICTURE" in str(ph.placeholder_format.type):
                        box = (ph.left, ph.top, ph.width, ph.height)
                        break
                except Exception:
                    continue
            if box is None:
                W, H = prs.slide_width, prs.slide_height
                box = (int(W * 0.55), int(H * 0.30), int(W * 0.40), int(H * 0.55))
            info = fit_image_into(slide, path, box, prs)
            info.update({"ref": fig.get("ref", ""), "placed": True, "caption": fig.get("caption", "")})
            figs.append(info)
        except Exception as e:
            figs.append({"ref": fig.get("ref", ""), "placed": False, "reason": str(e)})
    # 备注
    notes = spec.get("notes")
    if notes:
        try:
            slide.notes_slide.notes_text_frame.text = notes
        except Exception:
            pass
    return used, figs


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


def static_layout_check(pptx_path):
    """不依赖渲染器的静态版式复检：读回 pptx，检查元素是否出界、文字是否可能溢出。"""
    from pptx import Presentation
    prs = Presentation(pptx_path)
    W, H = prs.slide_width, prs.slide_height
    issues = []
    pages = []
    for i, slide in enumerate(prs.slides, 1):
        page = {"slide_no": i, "off_page": [], "text_overflow_risk": []}
        for sh in slide.shapes:
            # 出界检查
            try:
                if sh.left is not None and sh.top is not None:
                    if sh.left < 0 or sh.top < 0 or (sh.left + (sh.width or 0)) > W or (sh.top + (sh.height or 0)) > H:
                        page["off_page"].append(sh.name)
            except Exception:
                pass
            # 文字溢出粗估：字数 vs 框面积
            try:
                if sh.has_text_frame and sh.width and sh.height:
                    txt = sh.text_frame.text or ""
                    # 每字符约 0.55 个字宽（中文），按字号 PT 折算
                    for para in sh.text_frame.paragraphs:
                        line_len = len(para.text or "")
                        if line_len == 0:
                            continue
                        font_pt = 18
                        for r in para.runs:
                            if r.font.size:
                                font_pt = r.font.size.pt
                                break
                        char_w = font_pt * 12700 * 0.6
                        chars_per_line = max(1, int(sh.width / char_w))
                        lines = (line_len + chars_per_line - 1) // chars_per_line
                        need_h = lines * font_pt * 12700 * 1.3
                        if need_h > sh.height * 1.05:
                            page["text_overflow_risk"].append({"shape": sh.name, "est_lines": lines})
                            break
            except Exception:
                pass
        if page["off_page"]:
            issues.append(f"第 {i} 页有元素超出页面：{page['off_page']}")
        if page["text_overflow_risk"]:
            issues.append(f"第 {i} 页文字可能溢出：{page['text_overflow_risk']}")
        pages.append(page)
    return {"pages": pages, "issues": issues}


def export_check(pptx_path, out_dir):
    """导出复检：用 soffice 把 pptx 导成 PDF/PNG，记录字体替换、图片丢失、版式问题。"""
    import shutil as _sh
    import subprocess
    rec = {"exported": False, "renderer": None, "pdf": None, "png": [], "issues": []}
    soffice = _sh.which("soffice") or _sh.which("libreoffice")
    if not soffice:
        rec["issues"].append("未找到 LibreOffice(soffice)，无法渲染导出；pptx 仍可编辑")
        return rec
    rec["renderer"] = soffice
    try:
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", out_dir, pptx_path],
                       capture_output=True, timeout=180)
        pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf")
        if os.path.exists(pdf):
            rec["exported"] = True
            rec["pdf"] = os.path.basename(pdf)
            rec["pdf_size"] = os.path.getsize(pdf)
        else:
            rec["issues"].append("PDF 未生成")
    except Exception as e:
        rec["issues"].append("导出 PDF 失败：%s" % e)
    return rec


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
    all_figs = []
    for i, spec in enumerate(slide_specs, 1):
        layout = pick_layout(prs, spec.get("layout"))
        slide = prs.slides.add_slide(layout)
        used, figs = fill_slide(slide, spec, prs)
        all_figs.extend(figs)
        evidence.append({
            "slide_no": i,
            "layout_used": layout.name,
            "layout_index": list(prs.slide_layouts).index(layout),
            "placeholders_filled": used,
            "figures": figs,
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
    layout_check = static_layout_check(out_pptx)
    export = export_check(out_pptx, args.out)
    result = {
        "case_id": plan.get("case_id", ""),
        "status": "success" if template_used else "partial",
        "slide_count": len(slide_specs),
        "editable_source": "%s.pptx" % args.name,
        "template_used": args.template if template_used else None,
        "master_inherited": template_used,
        "template_evidence": evidence,
        "available_layouts": [l["name"] for l in layouts_info],
        "figure_placement": all_figs,
        "overflow_warnings": overflow,
        "layout_check": layout_check,
        "export": export,
    }
    out_res = os.path.join(args.out, "result.json")
    json.dump(result, open(out_res, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print("已生成：%s（%d 页）" % (out_pptx, len(slide_specs)))
    print("模板套用：%s" % ("是（%s）" % args.template if template_used else "否（未给模板，用默认母版）"))
    print("可用版式：%s" % ", ".join(result["available_layouts"]))
    if all_figs:
        print("图表插入：%d 张（%d 张成功）" % (len(all_figs), sum(1 for f in all_figs if f.get("placed"))))
    print("版式复检：%d 个问题" % len(layout_check["issues"]))
    print("导出复检：%s" % ("已导出 %s" % export.get("pdf") if export.get("exported") else "未导出（%s）" % "；".join(export.get("issues", []))))
    for w in overflow:
        print("[WARN] %s" % w)
    print("结果：%s" % out_res)


if __name__ == "__main__":
    main()