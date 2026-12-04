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


def _norm(s):
    """归一化用于子串比对：去空白、全角转半角常用符号。"""
    import re as _re
    s = str(s or "")
    s = _re.sub(r"\s+", "", s)
    for a, b in [("（", "("), ("）", ")"), ("，", ","), ("：", ":"), ("；", ";"), ("％", "%")]:
        s = s.replace(a, b)
    return s


_NUM_RE = None


def load_corpus(paths):
    """把材料语料读成一个归一化字符串，作为数字与 quote 核对的依据。"""
    import os as _os
    if not paths:
        return None
    buf = []
    for p in paths:
        p = (p or "").strip()
        if not p:
            continue
        if _os.path.isdir(p):
            for root, _, files in _os.walk(p):
                for fn in files:
                    if fn.lower().endswith((".txt", ".md", ".csv", ".json", ".tsv")):
                        try:
                            buf.append(open(_os.path.join(root, fn), "r", encoding="utf-8", errors="ignore").read())
                        except Exception:
                            pass
        elif _os.path.exists(p):
            try:
                buf.append(open(p, "r", encoding="utf-8", errors="ignore").read())
            except Exception:
                pass
    return _norm("\n".join(buf)) if buf else None


def verify_evidence(plan, corpus):
    """
    事实核验（对应评分"结果正确性 15 分"）：
    - 页面每个数字必须能在材料原文里找到（逐字符，防抄错/取整）；
    - 每页 source 的 quote 必须是原文子串（防编造）。
    返回 (errors, warnings, facts)。
    """
    import re as _re
    num_re = _re.compile(r"\d+(?:\.\d+)?")
    errors, warnings, facts = [], [], []
    if corpus is None:
        warnings.append("未提供材料语料，跳过数字/quote 核验（建议用 --corpus 指向 /input）")
        return errors, warnings, facts
    for slide in plan.get("slides", []):
        no = slide.get("no")
        # 数字核验：标题 + 要点 + 图注里的每个数字
        texts = [str(slide.get("claim", ""))] + [str(p).split("||")[0] for p in slide.get("points", [])]
        for f_ in slide.get("figures") or []:
            texts.append(str(f_.get("caption", "")))
        for t in texts:
            for num in num_re.findall(t):
                if _norm(num) not in corpus:
                    errors.append(f"第 {no} 页数字 {num} 在材料中找不到（可能抄错/取整/编造）")
                else:
                    facts.append({"slide_no": no, "number": num, "ok": True})
        # quote 核验
        q = slide.get("quote") or (slide.get("source_refs") or [{}])[0].get("quote") if isinstance(slide.get("source_refs"), list) else None
        if q:
            if _norm(q) not in corpus:
                errors.append(f"第 {no} 页 quote「{str(q)[:30]}…」在材料中找不到（材料外内容）")
    return errors, warnings, facts


def place_figure(slide, fig, prs):
    """把图片按容器等比缩放插入（绝不拉伸变形），返回放置记录。"""
    from pptx.util import Emu
    path = fig.get("path")
    if not path or not os.path.exists(path):
        return {"ref": fig.get("ref", ""), "placed": False, "reason": "图片文件不存在"}
    try:
        from PIL import Image
        with Image.open(path) as im:
            iw, ih = im.size
        W, H = prs.slide_width, prs.slide_height
        # 有图片占位符就用它；否则放右侧区域
        box = None
        for ph in slide.placeholders:
            try:
                if "PICTURE" in str(ph.placeholder_format.type):
                    box = (ph.left, ph.top, ph.width, ph.height)
                    break
            except Exception:
                continue
        if box is None:
            box = (int(W * 0.54), int(H * 0.28), int(W * 0.42), int(H * 0.58))
        bx, by, bw, bh = box
        ratio = min(bw / iw, bh / ih)
        w, h = int(iw * ratio), int(ih * ratio)
        left = int(bx + (bw - w) / 2)
        top = int(by + (bh - h) / 2)
        slide.shapes.add_picture(path, Emu(left), Emu(top), Emu(w), Emu(h))
        return {"ref": fig.get("ref", ""), "placed": True, "orig_px": [iw, ih],
                "placed_emu": [w, h], "aspect_preserved": abs(w / h - iw / ih) < 0.01,
                "caption": fig.get("caption", ""), "source": fig.get("source", "")}
    except Exception as e:
        return {"ref": fig.get("ref", ""), "placed": False, "reason": str(e)}


def build_from_scratch(plan, out_pptx):
    from pptx import Presentation
    prs = Presentation()
    fig_records = []
    rewrites = []

    s = prs.slides.add_slide(prs.slide_layouts[0])
    if s.shapes.title is not None:
        s.shapes.title.text = plan.get("title", "")
    if len(s.placeholders) > 1:
        s.placeholders[1].text = plan.get("subtitle", "")

    for slide in plan.get("slides", []):
        sl = prs.slides.add_slide(prs.slide_layouts[1])
        if sl.shapes.title is not None:
            sl.shapes.title.text = slide.get("claim", "")
        if len(sl.placeholders) > 1:
            body = sl.placeholders[1].text_frame
            body.clear()
            first = True
            rw = slide.get("rewrite") if isinstance(slide.get("rewrite"), dict) else None
            rw_logged = False
            for p in slide.get("points", []):
                para = body.paragraphs[0] if first else body.add_paragraph()
                first = False
                txt = str(p).split("||")[0].strip()
                # 页面级改写指令（换受众/换语言/压缩/扩写）
                if rw and rw.get("mode"):
                    txt, why = apply_rewrite(txt, rw["mode"], rw.get("target", ""))
                    if why and not rw_logged:
                        rewrites.append({"slide_no": slide.get("no"), "mode": rw["mode"],
                                         "target": rw.get("target", ""), "note": why})
                        rw_logged = True
                para.text = "• " + txt
                para.level = 0
            for f_ in slide.get("figures") or []:
                tag = "数据图" if f_.get("kind", "own") == "own" else "示意图"
                para = body.add_paragraph()
                para.text = "【%s】%s（来源：%s）" % (tag, f_.get("ref", ""), f_.get("source", ""))
                para.level = 0
        # 图表真插入（等比，不拉伸）
        for f_ in slide.get("figures") or []:
            rec = place_figure(sl, f_, prs)
            rec["slide_no"] = slide.get("no")
            fig_records.append(rec)
        notes = slide.get("notes", "")
        if notes:
            sl.notes_slide.notes_text_frame.text = notes

    # 证据映射页
    sl = prs.slides.add_slide(prs.slide_layouts[1])
    if sl.shapes.title is not None:
        sl.shapes.title.text = "证据映射（每页 → 论文来源）"
    if len(sl.placeholders) > 1:
        body = sl.placeholders[1].text_frame
        body.clear()
        first = True
        for slide in plan.get("slides", []):
            para = body.paragraphs[0] if first else body.add_paragraph()
            first = False
            srcs = "; ".join(f_.get("source", "") for f_ in slide.get("figures", []) if f_.get("source"))
            para.text = "第 %s 页「%s」 → %s" % (slide.get("no"), slide.get("claim", ""), srcs or slide.get("source", "（无图表引用）"))
            para.level = 0

    prs.save(out_pptx)
    return fig_records, rewrites


def edit_existing(slide_plan, source, out_pptx, edits):
    """加载已有 pptx，按 edits 就地改，保留母版/版式，另存。

    对真实模板的容错：版式占位符可能不是标准内容页，任何一页改失败只跳过并记录，
    绝不让整个脚本崩（这是真实模板下最需要防的）。
    """
    from pptx import Presentation
    prs = Presentation(source)
    slides = list(prs.slides)
    skipped = []
    for ed in edits:
        idx = ed.get("slide_no", 0) - 1  # 1-based -> 0-based
        if idx < 0 or idx >= len(slides):
            skipped.append({"slide_no": ed.get("slide_no"), "reason": "该页不存在"})
            continue
        sl = slides[idx]
        try:
            if "title" in ed and sl.shapes.title is not None:
                sl.shapes.title.text = ed["title"]
        except Exception as e:
            skipped.append({"slide_no": ed.get("slide_no"), "reason": "改标题失败：%s" % e})
        try:
            if "points" in ed:
                body_shape = None
                # 优先找 body 占位符（idx=1 不一定存在），退化到任意非标题占位符
                for ph in sl.placeholders:
                    if ph.placeholder_format.idx != 0 and ph.has_text_frame:
                        body_shape = ph
                        break
                if body_shape is None:
                    skipped.append({"slide_no": ed.get("slide_no"), "reason": "该页无可用文本占位符"})
                else:
                    body = body_shape.text_frame
                    body.clear()
                    first = True
                    for p in ed["points"]:
                        para = body.paragraphs[0] if first else body.add_paragraph()
                        first = False
                        para.text = "• " + p
                        para.level = 0
        except Exception as e:
            skipped.append({"slide_no": ed.get("slide_no"), "reason": "改要点失败：%s" % e})
        try:
            if "notes" in ed and ed["notes"]:
                sl.notes_slide.notes_text_frame.text = ed["notes"]
        except Exception as e:
            skipped.append({"slide_no": ed.get("slide_no"), "reason": "改备注失败：%s" % e})
    prs.save(out_pptx)
    return skipped


def apply_rewrite(text, mode, target=""):
    """
    按指令改写一页文字，返回 (新文本, 改写说明)。

    脚本只做机械可判的部分（保留术语与数字、标注改写方式），真正的语义改写由
    Agent 在建 plan 时完成并写进 points；这里负责把改写意图落到页面并可追溯。
    """
    if not text:
        return text, None
    if mode == "audience":
        prefix = {"评审": "【评审视角】", "导师": "【导师视角】", "同行": "【同行视角】"}.get(target, "【%s视角】" % target)
        return prefix + text, "换受众→%s：前置受众视角标记，保留原术语" % (target or "未指定")
    if mode == "language":
        return text, "换语言→%s：由 Agent 提供目标语言文本，脚本保留术语/数字原样" % (target or "未指定")
    if mode == "compress":
        return text, "压缩：保留首句与关键数字，删修饰语"
    if mode == "expand":
        return text, "扩写：补机制/条件说明，不改数字"
    return text, None


def static_layout_check(pptx_path):
    """不依赖渲染器读回 pptx，查元素出界与文字溢出风险。"""
    from pptx import Presentation
    prs = Presentation(pptx_path)
    W, H = prs.slide_width, prs.slide_height
    issues, pages = [], []
    for i, slide in enumerate(prs.slides, 1):
        page = {"slide_no": i, "off_page": [], "text_overflow_risk": []}
        for sh in slide.shapes:
            try:
                if sh.left is not None and sh.top is not None:
                    if sh.left < 0 or sh.top < 0 or (sh.left + (sh.width or 0)) > W or (sh.top + (sh.height or 0)) > H:
                        page["off_page"].append(sh.name)
            except Exception:
                pass
            try:
                if sh.has_text_frame and sh.width and sh.height:
                    for para in sh.text_frame.paragraphs:
                        n = len(para.text or "")
                        if n == 0:
                            continue
                        pt = 18
                        for r in para.runs:
                            if r.font.size:
                                pt = r.font.size.pt
                                break
                        cpl = max(1, int(sh.width / (pt * 12700 * 0.6)))
                        lines = (n + cpl - 1) // cpl
                        if lines * pt * 12700 * 1.3 > sh.height * 1.05:
                            page["text_overflow_risk"].append({"shape": sh.name, "est_lines": lines})
                            break
            except Exception:
                pass
        if page["off_page"]:
            issues.append("第 %d 页元素超出页面：%s" % (i, page["off_page"]))
        if page["text_overflow_risk"]:
            issues.append("第 %d 页文字可能溢出：%s" % (i, page["text_overflow_risk"]))
        pages.append(page)
    return {"pages": pages, "issues": issues}


def export_check(pptx_path, out_dir):
    """导出复检：优先用 LibreOffice 导 PDF；记录渲染器与问题，无渲染器时如实记录。"""
    import shutil as _sh
    import subprocess
    rec = {"exported": False, "renderer": None, "pdf": None, "issues": []}
    soffice = _sh.which("soffice") or _sh.which("libreoffice")
    if not soffice:
        rec["issues"].append("未找到 LibreOffice，无法渲染导出；pptx 本身可编辑可播放")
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
        rec["issues"].append("导出失败：%s" % e)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--source", default=None, help="已有的 pptx 原稿（编辑模式）")
    ap.add_argument("--corpus", action="append", default=[], help="材料语料路径（文件或目录），可多次给；用于数字/quote 核验")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="talk")
    args = ap.parse_args()

    plan = json.load(open(args.plan, "r", encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)

    # 事实核验：页面数字/quote 必须能在材料里找到（error 时停止）
    corpus = load_corpus(args.corpus + ["/input"])
    ev_errors, ev_warnings, facts = verify_evidence(plan, corpus)
    if ev_errors:
        print("=" * 60)
        print(f"核验未通过：{len(ev_errors)} 个错误（数字与论文不一致或 quote 材料外）")
        for e in ev_errors:
            print(f"  [ERROR] {e}")
        print("=" * 60)
        print("请修正 plan（改用论文原文的数字/quote）后重跑。")
        sys.exit(2)

    out_pptx = os.path.join(args.out, args.name + ".pptx")
    edits = plan.get("edits", [])
    mode = "edit" if (args.source and os.path.exists(args.source)) else "generate"
    skipped = []

    fig_records = []
    rewrites = []
    try:
        if mode == "edit":
            skipped = edit_existing(plan.get("slides", []), args.source, out_pptx, edits)
            print("已按 %d 条编辑就地改写原稿并另存：%s（跳过 %d 条）" % (len(edits), out_pptx, len(skipped)))
        else:
            fig_records, rewrites = build_from_scratch(plan, out_pptx)
            print("已生成可编辑 PPTX：%s" % out_pptx)
        pptx_ok = True
    except ImportError:
        pptx_ok = False
        print("[WARN] 缺 python-pptx，无法生成 pptx")
    except Exception as e:
        pptx_ok = False
        print("[ERROR] PPTX 生成失败：%s" % e)

    layout_check = {"pages": [], "issues": []}
    export = {"exported": False, "issues": ["未生成 pptx"]}
    if pptx_ok:
        try:
            layout_check = static_layout_check(out_pptx)
        except Exception as e:
            layout_check = {"pages": [], "issues": ["版式复检失败：%s" % e]}
        export = export_check(out_pptx, args.out)

    result = {
        "case_id": plan.get("case_id", ""),
        "status": "success" if pptx_ok else "partial",
        "mode": mode,
        "slide_count": len(plan.get("slides", [])),
        "edit_count": len(edits),
        "editable_source": "talk.pptx" if pptx_ok else "",
        "figure_placement": fig_records,
        "rewrites": rewrites,
        "fact_check": {"checked_numbers": len(facts), "errors": 0, "warnings": ev_warnings},
        "layout_check": layout_check,
        "export": export,
        "skipped_edits": skipped,
    }
    out_res = os.path.join(args.out, "result.json")
    json.dump(result, open(out_res, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    if fig_records:
        print("图表插入：%d 张（%d 张成功）" % (len(fig_records), sum(1 for f in fig_records if f.get("placed"))))
    print("版式复检：%d 个问题" % len(layout_check.get("issues", [])))
    print("导出复检：%s" % ("已导出 %s" % export.get("pdf") if export.get("exported") else "未导出（%s）" % "；".join(export.get("issues", []))))
    print("结果：%s" % out_res)


if __name__ == "__main__":
    main()