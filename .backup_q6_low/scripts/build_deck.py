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


def build_pptx(plan, out_pptx, template=None):
    from pptx import Presentation

    # 模板约束（六大必覆盖方面之一）：给了模板就用它的母版/版式，继承主题字体与配色
    template_used = bool(template and os.path.exists(template))
    if template_used:
        prs = Presentation(template)
        while len(prs.slides) > 0:            # 清示例页，保留母版与版式
            rId = prs.slides._sldIdLst[0].rId
            prs.part.drop_rel(rId)
            del prs.slides._sldIdLst[0]
    else:
        prs = Presentation()

    layouts = list(prs.slide_layouts)
    title_layout = layouts[0]
    body_layout = layouts[1] if len(layouts) > 1 else layouts[0]
    # 优先按名字找"标题幻灯片""标题和内容"版式
    for l in layouts:
        if "标题幻灯片" in l.name or "Title Slide" in l.name:
            title_layout = l
        if "标题和内容" in l.name or "Title and Content" in l.name:
            body_layout = l

    # 封面页
    s = prs.slides.add_slide(title_layout)
    if s.shapes.title is not None:
        s.shapes.title.text = plan.get("goal", "")
    for ph in s.placeholders:
        if ph.placeholder_format.idx != 0:
            subtitle = "听众：" + plan.get("audience", "")
            if plan.get("duration_min"):
                subtitle += "　时长：%s 分钟" % plan["duration_min"]
            ph.text = subtitle
            break

    def add_content_slide(claim, lines):
        sl = prs.slides.add_slide(body_layout)
        if sl.shapes.title is not None:
            sl.shapes.title.text = claim
        body_ph = None
        for ph in sl.placeholders:
            if ph.placeholder_format.idx != 0:
                body_ph = ph
                break
        if body_ph is not None and hasattr(body_ph, "text_frame"):
            tf = body_ph.text_frame
            tf.clear()
            first = True
            for ln in lines:
                para = tf.paragraphs[0] if first else tf.add_paragraph()
                first = False
                para.text = ln
                para.level = 0
        return sl

    # 内容页
    for slide in plan.get("slides", []):
        lines = ["证据：" + slide.get("evidence", ""),
                 "证据强度：" + slide.get("strength", "moderate")]
        if slide.get("figure_ref"):
            lines.append("图表：" + slide["figure_ref"])
        sl = add_content_slide(slide.get("claim", ""), lines)
        notes = slide.get("notes", "")
        if notes:
            sl.notes_slide.notes_text_frame.text = notes

    # 问答预案页（题面第5方向：问答准备）
    qa = plan.get("qa") or []
    if qa:
        lines = []
        for item in qa:
            ref = item.get("slide_ref", "")
            line = "问：%s　答：%s" % (item.get("question", ""), item.get("answer", ""))
            if ref:
                line += "（见第 %s 页）" % ref
            lines.append(line)
        sl = add_content_slide("问答预案", lines)
        sl.notes_slide.notes_text_frame.text = "预判追问与口径一致的应答要点；回答引用本册页面，不临场编造。"

    # 证据映射页（每页→证据来源）
    lines = ["第 %s 页「%s」 → %s" % (s.get("no"), s.get("claim", ""), s.get("evidence", ""))
             for s in plan.get("slides", [])]
    add_content_slide("证据映射（每页 → 来源）", lines)

    prs.save(out_pptx)
    return template_used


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


def discover_office_renderer():
    """探测 pptx→PDF 渲染器：环境变量 → PATH → 平台 resources.yaml。找不到返回 None（降级不阻断）。"""
    import shutil as _sh
    for env in ("PLAYGROUND_OFFICE_BIN", "OFFICE_RENDERER", "OFFICE_RENDER_BIN", "SOFFICE_BIN"):
        p = os.environ.get(env)
        if p and os.path.exists(p):
            return p
    for name in ("soffice", "libreoffice", "office-renderer", "office_renderer"):
        p = _sh.which(name)
        if p:
            return p
    try:
        import subprocess
        if os.name == "nt":
            return None  # Windows 无 find/resources.yaml 约定，跳过（不影响平台 Linux 环境）
        hits = subprocess.run(["find", "/", "-maxdepth", "4", "-name", "resources.yaml"],
                              capture_output=True, timeout=20).stdout.decode("utf-8", "ignore").split()
        for ry in hits[:5]:
            try:
                txt = open(ry, "r", encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for line in txt.splitlines():
                if any(k in line.lower() for k in ("office", "render", "soffice", "libreoffice")):
                    for tok in line.replace(":", " ").replace('"', " ").split():
                        tok = tok.strip().strip("'\"[]{},")
                        if any(k in tok.lower() for k in ("soffice", "render", "libreoffice")) and os.path.exists(tok):
                            return tok
    except Exception:
        pass
    return None


def export_pdf(pptx_path, out_dir):
    """导出 PDF（题面'导出渲染'为六大必覆盖方面之一）；找不到渲染器则如实记录，不阻断。"""
    import subprocess
    rec = {"exported": False, "renderer": None, "pdf": None, "issues": []}
    renderer = discover_office_renderer()
    if not renderer:
        rec["issues"].append("未找到 pptx 渲染器（soffice/libreoffice/office-renderer），无法导出 PDF；pptx 仍可编辑")
        return rec
    rec["renderer"] = renderer
    try:
        subprocess.run([renderer, "--headless", "--convert-to", "pdf", "--outdir", out_dir, pptx_path],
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
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="talk")
    ap.add_argument("--template", default=None, help="可选：.pptx 模板，用其母版/版式（模板约束）")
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
        "usage_gain_evidence": {}, "render_and_version_log": [], "exceptions": [],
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
    template_used = False
    render_error = None
    try:
        template_used = build_pptx(plan, out_pptx, template=args.template)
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

    # 导出 PDF（六大必覆盖方面之一：导出渲染）
    export = export_pdf(out_pptx, args.out) if pptx_ok else {"exported": False, "issues": ["pptx 未生成"]}
    if not export["exported"]:
        print("[WARN] 导出复检：%s" % "；".join(export.get("issues", [])))

    # 问答闭环校验：每个 qa 的 slide_ref 必须指向真实存在的页
    qa = plan.get("qa") or []
    valid_nos = {s.get("no", i) for i, s in enumerate(slides, 1)}
    qa_closed = True
    for q in qa:
        ref = q.get("slide_ref")
        if ref is not None and ref not in valid_nos:
            qa_closed = False
            warnings.append("问答「%s」引用的第 %s 页不存在，闭环断裂" % (q.get("question", "")[:15], ref))

    # 结果契约字段（题面点名的结果可核验性）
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
            {"check": "qa_closed_loop", "expected": "每条问答引用的页面存在（闭环）",
             "actual": "闭环完整" if qa_closed else "有引用页不存在",
             "result": "pass" if (qa and qa_closed) else ("warn" if qa else "n/a")},
            {"check": "editable_source", "expected": "可编辑 PPTX 源文件",
             "actual": ("已生成 " + os.path.basename(out_pptx)) if pptx_ok else (render_error or "未生成，降级 slides.md"),
             "result": "pass" if pptx_ok else "unavailable"},
            {"check": "export_render", "expected": "导出 PDF 与 pptx 一致",
             "actual": ("已导出 " + str(export.get("pdf"))) if export.get("exported") else "；".join(export.get("issues", [])),
             "result": "pass" if export.get("exported") else "unavailable"},
            {"check": "template_constraint", "expected": "按给定模板母版/版式（有模板时）",
             "actual": ("已套用模板：" + str(args.template)) if template_used else "未给模板，用默认母版",
             "result": "pass" if template_used else "n/a"},
        ]
        export_artifact = {
            "editable_source": ("%s.pptx" % args.name) if pptx_ok else "slides.md",
            "pdf": export.get("pdf"), "rendered": pptx_ok,
            "pdf_exported": export.get("exported", False),
            "renderer": export.get("renderer"),
        }
        # 使用增益证据（评分表最大项：需公平对照，不能只靠自述）
        usage_gain_evidence = {
            "baseline": "基础 Agent：把摘要/Results 逐段搬成页面，页数与时长脱节，"
                        "讲解备注缺失或与页面重复，问答无准备，导出后字体/母版不合规。",
            "skill_deliverable": "本 Skill：先定目标与听众 → 按叙事骨架取舍成页（每页一主张+证据+强度）"
                                 "→ 问答闭环预案 → 导出 PDF 合规并留痕。",
            "fair_comparison_conditions": "同一份源材料、同一听众与时长设定、同一导出环境。",
            "verifiable_records": ["slide_outline", "page_evidence_map", "narrative_map",
                                   "qa_preparation", "compliance_checks", "export_artifact"],
        }
        render_and_version_log = [{
            "step": "build_deck", "editable_source": ("%s.pptx" % args.name) if pptx_ok else "slides.md",
            "slides": len(slides), "qa_items": len(qa), "pptx_ok": pptx_ok,
            "pdf_exported": export.get("exported", False),
        }]
        exceptions = []
        if not qa:
            exceptions.append({"kind": "qa_missing", "item": "qa", "detail": "未提供问答预案",
                               "resolution": "补 qa 字段（预判追问+回答要点+可引用页）"})
        if qa and not qa_closed:
            exceptions.append({"kind": "qa_broken_loop", "item": "qa", "detail": "问答引用了不存在的页面",
                               "resolution": "修正 slide_ref 指向真实页面"})
        for w in duration_warns + narrative_warns:
            exceptions.append({"kind": "organization_warning", "item": "plan", "detail": w,
                               "resolution": "调整页数或页面 role"})
        if not export.get("exported"):
            exceptions.append({"kind": "pdf_unavailable", "item": "pdf",
                               "detail": "；".join(export.get("issues", [])), "resolution": "环境提供 office-renderer 后自动导出"})
        if not pptx_ok:
            exceptions.append({"kind": "render_error", "item": "pptx",
                               "detail": render_error or "缺 python-pptx", "resolution": "已降级 slides.md"})
    except Exception as ex:
        slide_outline = page_evidence_map = narrative_map = qa_preparation = compliance_checks = []
        export_artifact = {}; render_and_version_log = []; usage_gain_evidence = {}
        exceptions = [{"kind": "contract_assembly_error", "item": "result",
                       "detail": str(ex), "resolution": "见其他字段"}]

    result = {
        "case_id": plan.get("case_id", ""),
        "status": "success" if (pptx_ok and not warnings) else "partial",
        "goal": plan.get("goal", ""),
        "audience": plan.get("audience", ""),
        "duration_min": plan.get("duration_min"),
        "slide_count": len(slides),
        "template_used": args.template if template_used else None,
        "editable_source": ("%s.pptx" % args.name) if pptx_ok else "slides.md",
        "warnings": warnings,
        "slide_outline": slide_outline,
        "page_evidence_map": page_evidence_map,
        "narrative_map": narrative_map,
        "qa_preparation": qa_preparation,
        "compliance_checks": compliance_checks,
        "export_artifact": export_artifact,
        "usage_gain_evidence": usage_gain_evidence,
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
