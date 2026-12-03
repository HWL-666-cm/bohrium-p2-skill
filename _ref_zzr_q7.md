---
name: p2p-ppt
description: 面向「论文转学术 PPT」任务的 Agent Skill：把一篇论文转成主线成立、页序可讲、每页可回溯到论文图/表/章节、可在指定模板中交付的可编辑学术 PPT。当用户要求论文转学术 PPT、需要可编辑源文件与合规导出件、并要求每个关键元素/每页可回溯来源时使用。输出含核心账本、可编辑主产物、导出检查与自检结果。
version: 10.0.0
license: MIT
---

# 论文转学术PPT（P2P）

> **执行铁律**：图中/页中每个科学实体、数值、单位、引用都必须来自 `/input/case.json` 与材料原文；禁止补造。你的工作是**抽取真实内容**，布局/渲染/导出交给随 Skill 提供的确定性构建器。
> **本题焦点**：一页一主张，主张挂论文具体图/表/段落定位；图表编号与正文引用不错位；按模板排版不溢出；每页含讲解备注。

## 1. 执行流程（严格按顺序，预算 64 请求 / 900 秒）

1. **先落盘**：立即在 `/app/output/result.json` 写入 `{"case_id": "<原样回填>", "status": "partial"}`，确保预算耗尽也有文件。
2. **读真实输入 + 检查起始文件（核心得分点）**：用工具打开 `/input/case.json` 与材料文件（PDF 要真解析，不按标签臆测）。若 case.json 有 `output_contract`，`result.json` 逐字保留其每个字段键名并回填 `case_id`。
   **列出 `/input` 下全部文件**：若存在起始 PPT 模板 (.pptx/.potx)或 case.json 指明待编辑的起始文件，把其绝对路径写入 spec.json 的 `source_template` 字段。构建器会**解析该源文件并做真正的 source-preserving edit**：在起始 deck 上就地改写已有页、保留母版/版式/主题，并把原始源文件副本一并交付作为可核验证据；题面明确要求 source-preserving / edit-adapt the starting deck，这是「实际效果」最大得分点，**务必检查、务必填写该字段**。找不到起始文件才留空（构建器会自动从零生成，已验证稳定路径）。
3. **抽取内容**（你唯一需要动脑的事）：从材料抽 逐页标题、要点、主张、来源定位、证据（每条带来源），每条带 `source_anchor`（材料文件+段落/页码/图表号）。**每条都要能在材料里指出来**。
4. **一键构建**：把抽取结果写成 `/app/work/spec.json`（格式见 §2 / `examples/spec_example.json`），运行：
   ```
   python /skills/weekly-skill/scripts/build_artifact.py --spec /app/work/spec.json --out /app/output --name deliverable
   ```
   构建器自动生成 可编辑 PPTX（含备注与证据映射页）+ PDF 预览。**你不需要填写任何 x/y 坐标**——布局自动完成。检查 `/app/output/build_report.json` 的 `missing_source_anchor` 必须为 0；非 0 就补 source_anchor 重跑一次。
5. **完成 result.json**：把 `status` 更新为 `success`（材料缺失/无法完成才写 `partial`/`blocked`），填入 artifacts 路径、evidence_map、export_checks、usage_gain_evidence、uncertainties、change_log；若检测到起始文件，把 build_report.json 的源保留证据（`source_preserved` / `template_inherited` / `in_place_edit` / `source_file` / `source_template`）一句话记入 provenance。每条 evidence 带 `{file,locator,quote}` 指向原文可核验处。字段要求见 §3。
6. **自检一次**：运行 `python /skills/weekly-skill/scripts/verify_result.py /app/output/result.json`，修明显问题即可，不必循环到 PASS。

## 2. spec.json 格式（零坐标，只填科学内容）

**先读 `references/recipe.md` 与 `examples/spec_example.json` 获取完整字段说明。** 下面的结构示意中，尖括号 `<...>` 表示要用材料真实内容替换的占位，真实提交时不得保留占位符：

```json
{
  "mode": "pptx",
  "case_id": "<回填>", "title": "<汇报标题>", "subtitle": "<场景/时长>",
  "slides": [
    {"title":"<页标题>","bullets":["<要点，来自材料>"],
     "claim":"<本页主张>","source_anchor":"<论文/材料定位>","evidence":"<图表/数据>"}
  ]
}
```
构建器自动生成可编辑 PPTX（每页备注写入主张/来源/证据）+ 证据映射页 + PDF 预览。每页必须带 source_anchor。

## 3. result.json 最小补充集（若 case.json 带 output_contract 以其为准并取并集）

```json
{
  "case_id": "<原样回填>",
  "status": "success|partial|blocked",
  "method": "P2P",
  "artifacts": {"editable_source": "<主产物路径>", "export": ["<预览 .pdf/.png>"], "source_map": "<账本/映射表路径>"},
  "evidence_map": {"<元素/页id>": {"claim": "<结论>", "source_anchor": "<材料定位>"}},
  "export_checks": {"format": "<实际格式>", "resolution": "<实测>", "font": "<实测>", "color": "<实测>"},
  "usage_gain_evidence": {"baseline": "不用本方法会怎样", "quality_delta": "实际多做了什么", "verification": "指向产物文件/字段"},
  "uncertainties": [], "human_review_items": [],
  "change_log": [{"step": 1, "action": "<动作>", "reason": "<原因>"}]
}
```
`partial` 必须写 `uncertainties`；增益无真实差异写 `not_observed`，禁止编造量化收益或 benchmark 分数。

## 4. 本题验收焦点
论文→逐页：每页主张/证据/来源可核验；PPTX可编辑+备注+证据映射页+PDF

## 5. 异常处理
材料缺失/无法判断 → 标 `partial`/`blocked` 写明缺什么，不臆测；来源矛盾 → 并列记录各自来源进 `human_review_items`；图表无法提取 → 标不确定；构建器报错 → 看 `build_report.json.warnings`，补 source_anchor 或改用可编辑源兜底；预算将尽 → 保持已落盘的部分结果。

## 6. 生态与资源
`references/`：方法/字段字典/反例/自检清单；`assets/`：可编辑骨架与模板；`examples/`：最小调用示例（已标注示意，非真实案例答案）；`scripts/build_artifact.py`：零坐标构建器（svg/chart/pptx 三模式，依赖缺失自动降级）；`scripts/verify_result.py`：交付前自检。
