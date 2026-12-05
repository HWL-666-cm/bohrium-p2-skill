#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_deck.py — 把 talk_plan.json 生成可编辑的 PPTX 演示文件 + 结构化结果

按题面交付要求，产出真正的「可编辑演示文件」：每页含主张、证据、证据强度、讲解备注
（写进备注栏），末尾加证据映射页与问答预案页。可继续编辑、可播放、可复核。

焦点（本题题面五方向）：报告目标、听众、叙事顺序、重点信息、问答准备。

依赖：python-pptx（生成 PPTX）；缺 python-pptx 时降级为 slides.md 并告警。
完整性第一：先落盘骨架 result.json，任何异常都记入 exceptions，绝不空手而归。

用法：
    python build_deck.py --plan talk_plan.json --out /app/output --name talk
"""

import argparse
import json
import os
import sys

# 叙事骨架：背景→问题→方法→结果→结论（题面第3方向"叙事顺序"）
NARRATIVE_ORDER = ["context", "problem", "method", "result", "conclusion", "qa"]
NARRATIVE_CN = {"context": "背景", "problem": "问题", "method": "方法",
                "result": "结果", "conclusion": "结论", "qa": "问答"}


def build_pptx(plan, out_pptx):
    from pptx import Presentation

    prs = Presentation()

    # 封面页
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = plan.get("goal", "")
    if len(s.placeholders) > 1:
        subtitle = "听众：" + plan.get("audience", "")
        if plan.get("duration_min"):
            subtitle += "　时长：%s 分钟" % plan["duration_min"]
        s.placeholders[1].text = subtitle

    # 内容页
    for slide in plan.get("slides", []):
        sl = prs.slides.add_slide(prs.slide_layouts[1])
        sl.shapes.title.text = slide.get("claim", "")

        body = sl.placeholders[1].text_frame
        body.clear()
        para = body.paragraphs[0]
        para.text = "证据：" + slide.get("evidence", "")
        para.level = 0
        p2 = body.add_paragraph()
        p2.text = "证据强度：" + slide.get("strength", "moderate")
        p2.level = 0
        if slide.get("figure_ref"):
            p3 = body.add_paragraph()
            p3.text = "图表：" + slide["figure_ref"]
            p3.level = 0

        # 备注：讲解
        notes = slide.get("notes", "")
        if notes:
            sl.notes_slide.notes_text_frame.text = notes

    # 问答预案页（题面第5方向：问答准备）
    qa = plan.get("qa") or []
    if qa:
        sl = prs.slides.add_slide(prs.slide_layouts[1])
        sl.shapes.title.text = "问答预案"
        body = sl.placeholders[1].text_frame
        body.clear()
        first = True
        for item in qa:
            para = body.paragraphs[0] if first else body.add_paragraph()
            first = False
            q_line = "问：%s" % item.get("question", "")
            a_line = "答：%s" % item.get("answer", "")
            ref = item.get("slide_ref", "")
            line = q_line + "　" + a_line + (("（见第 %s 页）" % ref) if ref else "")
            para.text = line
            para.level = 0
        sl.notes_slide.notes_text_frame.text = "预判追问与口径一致的应答要点；回答引用本册页面，不临场编造。"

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
    if plan.get("qa"):
        lines.append("## 问答预案")
        for item in plan["qa"]:
            lines.append("- 问：%s　答：%s" % (item.get("question", ""), item.get("answer", "")))
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def check_duration(plan):
    """时长↔页数校验：按每分钟约 1 页估算，页数偏离则告警（题面第1方向）。"""
    dur = plan.get("duration_min")
    slides = plan.get("slides", [])
    warns = []
    if isinstance(dur, (int, float)) and dur > 0:
        # 学术汇报经验值：约 0.7–1.6 页/分钟（含封面与问答页的缓冲）
        low, high = dur * 0.6, dur * 1.6
        if len(slides) < low:
            warns.append("页数 %d 少于时长 %s 分钟所需（约 %d–%d 页），内容可能偏薄"
                         % (len(slides), dur, int(low), int(high) + 1))
        elif len(slides) > high:
            warns.append("页数 %d 超过时长 %s 分钟可讲（约 %d–%d 页），可能讲不完"
                         % (len(slides), dur, int(low), int(high) + 1))
    return warns


def check_narrative(plan):
    """叙事顺序检查：页面 role 应符合 背景→问题→方法→结果→结论（题面第3方向）。"""
    warns = []
    order_idx = {r: i for i, r in enumerate(NARRATIVE_ORDER)}
    seq = [s.get("role") for s in plan.get("slides", []) if s.get("role") in order_idx]
    last = -1
    for i, s in enumerate(plan.get("slides", []), 1):
        r = s.get("role")
        if r not in order_idx:
            continue
        if order_idx[r] < last:
            warns.append("第 %d 页 role=%s 出现在叙事顺序中较后的阶段之后，可能破坏起承转合" % (i, r))
        last = max(last, order_idx[r])
    if not seq:
        warns.append("页面未标注 role（背景/问题/方法/结果/结论），无法校验叙事顺序")
    return warns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="talk")
    args = ap.parse_args()

    plan = json.load(open(args.plan, "r", encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)
    slides = plan.get("slides", [])

    # 先落盘骨架 result.json：无论后续成败，结果文件一定存在（完整性第一）
    out_res = os.path.join(args.out, "result.json")
    skeleton = {
        "case_id": plan.get("case_id", ""), "status": "partial",
        "editable_source": "%s.pptx" % args.name, "slide_count": len(slides),
        "goal": plan.get("goal", ""), "audience": plan.get("audience", ""),
        "slide_outline": [], "page_evidence_map": [], "narrative_map": [],
        "qa_preparation": [], "compliance_checks": [], "export_artifact": {},
        "render_and_version_log": [], "exceptions": [],
    }
    try:
        with open(out_res, "w", encoding="utf-8") as f:
            json.dump(skeleton, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    warnings = []
    for s in slides:
        if not s.get("claim"):
            warnings.append("第 %s 页缺少 claim（主张）" % s.get("no"))
        if not s.get("evidence"):
            warnings.append("第 %s 页无 evidence（证据）" % s.get("no"))
    duration_warns = check_duration(plan)
    narrative_warns = check_narrative(plan)
    warnings.extend(duration_warns)
    warnings.extend(narrative_warns)

    out_pptx = os.path.join(args.out, args.name + ".pptx")
    pptx_ok = False
    render_error = None
    try:
        build_pptx(plan, out_pptx)
        pptx_ok = os.path.exists(out_pptx)
    except ImportError:
        build_md(plan, os.path.join(args.out, "slides.md"))
        print("[WARN] 缺 python-pptx，降级为 slides.md")
    except Exception as e:
        render_error = str(e)
        try:
            build_md(plan, os.path.join(args.out, "slides.md"))
        except Exception:
            pass
        print("[WARN] PPTX 生成失败：%s（已降级 slides.md）" % e)

    # 结果契约字段（题面点名的结果可核验性）
    qa = plan.get("qa") or []
    try:
        slide_outline = [
            {"slide_no": s.get("no", i), "claim": s.get("claim", ""), "role": s.get("role", ""),
             "evidence": s.get("evidence", ""), "strength": s.get("strength", ""),
             "figure_ref": s.get("figure_ref", ""), "notes": s.get("notes", "")}
            for i, s in enumerate(slides, 1)
        ]
        page_evidence_map = [
            {"slide_no": s.get("no", i), "claim": s.get("claim", ""),
             "evidence": s.get("evidence", ""), "strength": s.get("strength", "moderate")}
            for i, s in enumerate(slides, 1)
        ]
        narrative_map = [
            {"slide_no": s.get("no", i), "role": s.get("role", ""),
             "role_cn": NARRATIVE_CN.get(s.get("role", ""), "")}
            for i, s in enumerate(slides, 1)
        ]
        qa_preparation = [
            {"question": q.get("question", ""), "answer": q.get("answer", ""),
             "slide_ref": q.get("slide_ref", "")}
            for q in qa
        ]
        content_warns = [w for w in warnings if ("缺" in w or "无 evidence" in w)]
        compliance_checks = [
            {"check": "goal_defined", "expected": "有明确报告目标",
             "actual": plan.get("goal", "") or "未给", "result": "pass" if plan.get("goal") else "fail"},
            {"check": "audience_defined", "expected": "有明确听众定位",
             "actual": plan.get("audience", "") or "未给", "result": "pass" if plan.get("audience") else "fail"},
            {"check": "duration_vs_pages", "expected": "页数与时长匹配",
             "actual": "，".join(duration_warns) or "匹配", "result": "pass" if not duration_warns else "warn"},
            {"check": "narrative_order", "expected": "叙事符合 背景→问题→方法→结果→结论",
             "actual": "，".join(narrative_warns) or "符合", "result": "pass" if not narrative_warns else "warn"},
            {"check": "one_claim_per_slide", "expected": "每页唯一主张且都有证据",
             "actual": "%d 个缺项" % len(content_warns), "result": "pass" if not content_warns else "warn"},
            {"check": "qa_prepared", "expected": "有问答预案",
             "actual": ("已备 %d 条" % len(qa)) if qa else "无问答预案",
             "result": "pass" if qa else "fail"},
            {"check": "editable_source", "expected": "可编辑 PPTX 源文件",
             "actual": ("已生成 " + os.path.basename(out_pptx)) if pptx_ok else (render_error or "未生成，降级 slides.md"),
             "result": "pass" if pptx_ok else "unavailable"},
        ]
        export_artifact = {
            "editable_source": ("%s.pptx" % args.name) if pptx_ok else "slides.md",
            "rendered": pptx_ok, "converted_pdf": None,
        }
        render_and_version_log = [{
            "step": "build_deck", "editable_source": ("%s.pptx" % args.name) if pptx_ok else "slides.md",
            "slides": len(slides), "qa_items": len(qa), "pptx_ok": pptx_ok,
        }]
        exceptions = []
        if not qa:
            exceptions.append({"kind": "qa_missing", "item": "qa", "detail": "未提供问答预案",
                               "resolution": "补 qa 字段（预判追问+回答要点+可引用页）"})
        for w in duration_warns + narrative_warns:
            exceptions.append({"kind": "organization_warning", "item": "plan", "detail": w,
                               "resolution": "调整页数或页面 role"})
        if not pptx_ok:
            exceptions.append({"kind": "render_error", "item": "pptx",
                               "detail": render_error or "缺 python-pptx", "resolution": "已降级 slides.md"})
    except Exception as ex:
        slide_outline = page_evidence_map = narrative_map = qa_preparation = compliance_checks = []
        export_artifact = {}; render_and_version_log = []
        exceptions = [{"kind": "contract_assembly_error", "item": "result",
                       "detail": str(ex), "resolution": "见其他字段"}]

    result = {
        "case_id": plan.get("case_id", ""),
        "status": "success" if (pptx_ok and not warnings) else "partial",
        "goal": plan.get("goal", ""),
        "audience": plan.get("audience", ""),
        "duration_min": plan.get("duration_min"),
        "slide_count": len(slides),
        "editable_source": ("%s.pptx" % args.name) if pptx_ok else "slides.md",
        "warnings": warnings,
        "slide_outline": slide_outline,
        "page_evidence_map": page_evidence_map,
        "narrative_map": narrative_map,
        "qa_preparation": qa_preparation,
        "compliance_checks": compliance_checks,
        "export_artifact": export_artifact,
        "render_and_version_log": render_and_version_log,
        "exceptions": exceptions,
    }
    if render_error:
        result["render_error"] = render_error
    json.dump(result, open(out_res, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    if pptx_ok:
        print("已生成可编辑 PPTX：%s" % out_pptx)
    print("页数：%d　问答预案：%d 条" % (len(slides), len(qa)))
    print("结果：%s" % out_res)
    for w in warnings:
        print("[WARN] %s" % w)


if __name__ == "__main__":
    main()
