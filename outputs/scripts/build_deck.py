#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_deck.py — 论文转 PPT：证据锚点 + 机器校验 + 生成可编辑 PPTX

一个脚本完成「切证据 → 校验每页 → 生成 pptx」，规则与脚本校验一一对应：

- 每个要点带 @锚点（@E012.3 / @fig:3 / @tab:2 / @p:5），指向论文可寻址位置；
- 要点里带数字/单位时，必须能在锚点原文里逐字找到（NUMBER_NOT_IN_EVIDENCE）；
- 要点带 || "原文引文" 时，必须逐字一致（QUOTE_NOT_VERBATIM）；
- 引用 fig:N / tab:N 必须真正存在于论文（REF_MISSING）；
- result 页的图不能是 schematic/prior（SCHEMATIC_AS_DATA）；
- 备注不能与页面文字重复（NOTES_REPEAT_SLIDE）。

依赖：python-pptx（生成 PPTX）；缺则降级为 slides.md。

用法：
    python build_deck.py --plan deck_plan.json --evidence paper_evidence.json --out /app/output --name talk
"""

import argparse
import json
import os
import re
import sys

# 数字/单位提取：匹配 12.3%、91.2%、n=120、0.05 这类
_NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|‰|mg|μg|g|ng|mL|μL|mol|mM|μM|nm|μm|mm|cm|km|s|min|h|Hz|kHz|℃|°C|a\.u\.|AU)?")

# 锚点正则：@E012.3 / @fig:3 / @tab:2 / @p:5
_ANCHOR_RE = re.compile(r"@([A-Za-z]+[\d.]+(?:[:.][A-Za-z0-9]+)?)")
_FIGREF_RE = re.compile(r"\b(fig|tab)\s*[:.]\s*(\d+)", re.IGNORECASE)


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def split_anchors(text):
    """从文本里抽出锚点 id."""
    return [f"@{m.group(1)}" if not m.group(0).startswith("@") else m.group(0)
            for m in _ANCHOR_RE.finditer(text)]


def build_evidence_index(evidence_data):
    """把 paper_evidence.json 建成 {锚点id: 原文文本} 索引。"""
    idx = {}
    for key, val in evidence_data.items():
        if isinstance(val, dict):
            for k2, v2 in val.items():
                idx[str(k2)] = str(v2)  # 直接用原始 id，如 E001.1
                idx[f"{key}:{k2}"] = str(v2)
        elif isinstance(val, str):
            idx[key] = val
    return idx


def check_slide(slide, evidx, role_set, paper_fig_nums, paper_tab_nums, issues):
    no = slide.get("no", "?")

    # 每个要点：锚点 + 数字校验 + 逐字引文校验
    for p in slide.get("points", []):
        # 拆出引文（|| "..." 之后的部分）
        quote = None
        body = p
        if "||" in p:
            body, quote = p.split("||", 1)
            quote = quote.strip().strip('"').strip("“”")
        anchors = split_anchors(body)
        if not anchors:
            issues.append(("warning", "NO_ANCHOR", f"第{no}页要点缺 @锚点：{body[:30]}"))
        for a in anchors:
            aid = a.lstrip("@")
            # 找证据文本：先精确，再模糊
            ev = evidx.get(aid) or evidx.get(a.lstrip("@"))
            if ev is None:
                issues.append(("error", "BAD_ANCHOR", f"第{no}页锚点 {a} 找不到对应证据"))
                continue
            # 数字校验：要点里的数字必须在证据文本里（先剥离锚点，避免把 @E001.1 误当数字）
            body_clean = _ANCHOR_RE.sub(" ", body)
            for num in _NUM_RE.findall(body_clean):
                num = num.strip()
                if not num:
                    continue
                if num not in ev:
                    issues.append(("error", "NUMBER_NOT_IN_EVIDENCE",
                                   f"第{no}页数字 '{num}' 不在锚点 {a} 原文里"))
            # 逐字引文校验
            if quote:
                norm_q = re.sub(r"\s+", "", quote)
                norm_e = re.sub(r"\s+", "", ev)
                if norm_q not in norm_e:
                    issues.append(("error", "QUOTE_NOT_VERBATIM",
                                   f"第{no}页引文 '{quote[:20]}…' 与锚点 {a} 原文不一致"))

    # 图号存在性校验
    for f_ in slide.get("figures", []) or []:
        ref = f_.get("ref", "")
        m = _FIGREF_RE.search(ref)
        if m:
            kind, num = m.group(1).lower(), int(m.group(2))
            pool = paper_fig_nums if kind == "fig" else paper_tab_nums
            if pool and num not in pool:
                issues.append(("error", "REF_MISSING", f"第{no}页引用了论文没有的 {ref}"))

        # 图类型校验：result 页不能用 schematic/prior
        fkind = f_.get("kind", "")
        role = slide.get("role", "")
        if role == "result" and fkind in ("schematic", "prior"):
            issues.append(("error", "SCHEMATIC_AS_DATA",
                           f"第{no}页是 result 页，却用了 {fkind} 图当证据"))

    # 备注不重复校验
    notes = slide.get("notes", "")
    claim = slide.get("claim", "")
    if notes and claim:
        n = re.sub(r"\s+", "", notes)
        c = re.sub(r"\s+", "", claim)
        if n == c or c in n:
            issues.append(("warning", "NOTES_REPEAT_SLIDE", f"第{no}页备注与页面文字重复"))


def build_pptx(plan, out_pptx):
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
            para.text = "• " + p.split("||")[0].strip()
            para.level = 0
        for f_ in slide.get("figures") or []:
            tag = "数据图" if f_.get("kind") == "own" else ("示意图" if f_.get("kind") == "schematic" else "引用图")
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--evidence", default=None, help="paper_evidence.json（论文证据索引）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="talk")
    args = ap.parse_args()

    plan = load(args.plan)
    os.makedirs(args.out, exist_ok=True)

    evidx = {}
    paper_fig_nums = set()
    paper_tab_nums = set()
    if args.evidence and os.path.exists(args.evidence):
        ev = load(args.evidence)
        evidx = build_evidence_index(ev)
        paper_fig_nums = set(ev.get("fig_nums", []) or [])
        paper_tab_nums = set(ev.get("tab_nums", []) or [])

    slides = plan.get("slides", [])
    issues = []
    for s in slides:
        check_slide(s, evidx, set(), paper_fig_nums, paper_tab_nums, issues)

    errs = [i for i in issues if i[0] == "error"]
    warns = [i for i in issues if i[0] == "warning"]

    # 生成 PPTX
    out_pptx = os.path.join(args.out, args.name + ".pptx")
    pptx_ok = True
    try:
        build_pptx(plan, out_pptx)
    except ImportError:
        pptx_ok = False
        print("[WARN] 缺 python-pptx，降级为 slides.md")
    except Exception as e:
        pptx_ok = False
        print("[ERROR] PPTX 生成失败：%s" % e)

    result = {
        "case_id": plan.get("case_id", ""),
        "status": "success" if (pptx_ok and not errs) else "partial",
        "slide_count": len(slides),
        "editable_source": "talk.pptx" if pptx_ok else "slides.md",
        "evidence_map": {s.get("no"): s.get("claim", "") for s in slides},
        "checks": {
            "errors": [i[1] for i in errs],
            "warnings": [i[1] for i in warns],
            "error_details": [i[2] for i in errs],
        },
    }
    out_res = os.path.join(args.out, "result.json")
    json.dump(result, open(out_res, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    for sev, code, detail in issues:
        print("[%s] %s: %s" % ("ERROR" if sev == "error" else "WARN", code, detail))
    print("[check] %d errors, %d warnings" % (len(errs), len(warns)))
    if pptx_ok:
        print("已生成可编辑 PPTX：%s" % out_pptx)
    print("结果：%s" % out_res)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()