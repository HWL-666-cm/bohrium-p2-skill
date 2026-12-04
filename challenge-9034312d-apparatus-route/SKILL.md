---
name: apparatus-technical-route
description: 面向「实验装置图与技术路线图」任务的 Agent Skill：依据来源材料绘制实验装置结构图或技术路线图，保证部件名称与接口对应、流向方向正确、阶段推进顺序清晰且可编辑导出。当用户要画实验装置图、工艺流程、技术路线图、研究路线图，需要可编辑源文件与合规导出件，并要求每个部件/阶段可回溯来源时使用。输出含分层 SVG 源文件、PDF/PNG 导出件、溯源清单与结构化结果。
---

# 实验装置图与技术路线图

> 执行铁律：图中每个部件、阶段、流向、编号、数值都必须来自 `/input/case.json` 与材料原文，禁止补造。你的工作是**抽取真实内容**，布局/渲染/导出交给随 Skill 提供的确定性构建器。
> 本题焦点：流向方向不反、无断头箭头、部件接口对应、阶段是推进而非并列、编号与正文可逐条对照。

## 1. 执行流程（严格按顺序，预算 64 请求 / 900 秒）

1. **读真实输入 + 检查起始文件**：打开 `/input/case.json` 与材料（PDF 要真解析）。列出 `/input` 下全部文件；若存在 `.svg` 源图或待编辑起始文件，把绝对路径写入 spec.json 的 `source_svg` 字段，构建器做 source-preserving edit（保留原图副本作为证据）。
2. **抽取内容**：抽部件/阶段、流向/依赖关系、类型与方向，**每个节点和边都必须带 `quote`——从材料原文逐字摘的句子**。
3. **门禁校验（必须先过）**：运行
   ```
   python /skills/weekly-skill/scripts/build_artifact.py --spec /app/work/spec.json --corpus /input --out /app/output --name deliverable
   ```
   脚本会先做门禁，`error` 时**停止渲染**并报出问题；修好 spec 再重跑。门禁核对：
   - 节点/边的 `quote` 必须能在材料里**逐字找到**（找不到 = 材料外内容 → error）；
   - 节点标签里的每个数字必须能在其 quote 里找到（数字不可追溯 → error）；
   - 边 quote 里应出现起点/终点节点名（否则告警）；
   - **图例必须覆盖全部节点类别与边类型**（给了 `legend` 时，缺一类报 error）；
   - **技术路线图的 `step_no` 必须从 1 连续**（断号会告警，正文对照不上）。
4. **一键构建**：门禁通过后，脚本自动生成分层可编辑 SVG（含 `legend` 图例图层与命名图层）+ PDF（字体嵌入）+ PNG（≥300dpi），并直接写出 `result.json`（含 case_id、状态、产物路径、逐条 quote 证据、门禁结果、`export_check` 导出合规复检）。无需再跑别的脚本。

**导出合规复检**（写进 `result.json` 的 `export_check`）：PNG 分辨率 ≥300dpi、PDF 检出嵌入字体、SVG 含可编辑 `<text>` 与命名图层。issues 为空即达标。

**反向清点（漏部件/漏阶段是最常见的失分点，务必做）**：清单写完后倒过来查一遍——通读材料时看到的每个部件、每个阶段、每个流向、每个编号，逐一确认在清单里有一行。**材料里出现但决定不入图的，也要在 `uncertainties` 里登记"不入图+原因"，不得静默遗漏。**

## 2. spec.json 格式

```json
{
  "mode": "apparatus | route",
  "case_id": "<回填>",
  "title": "<图标题>",
  "panel_label": "a",
  "source_svg": "</input 下的起始 SVG，没有则省略>",
  "nodes": [
    { "id": "p1", "label": "<部件/阶段名>", "kind": "device|vessel|sensor|process|stage|milestone|input|output|decision", "step_no": 1, "source_ref": ["材料文件 第2段"], "quote": "材料里逐字的一句原文" }
  ],
  "edges": [
    { "from": "p1", "to": "p2", "type": "flow|material|energy|signal|dependency|recycle|waste|unknown", "label": "<流向词>", "source_ref": ["材料文件 第3段"], "quote": "材料里逐字的一句原文（含两端点名）" }
  ],
  "uncertainties": [],
  "human_review_items": [],
  "change_log": []
}
```

- `quote` 是本 Skill 最重要的一条：每个节点/边都要有从材料原文逐字摘的句子，门禁会核对它是否真的在材料里——**找不到就是材料外编造，直接报 error**。
- 节点标签里的数字（编号、年份、数值）必须能在它自己的 quote 里找到。
- `mode=apparatus`：装置结构图，节点是部件，边是流向/装配。
- `mode=route`：技术路线图，节点是阶段（带 `step_no` 自动编号），边是推进/依赖。
- `kind` 决定形状（里程碑是六边形、决策是菱形、输入输出是平行四边形、传感器是椭圆）。
- `type` 决定箭头线型（回流是虚线、依赖是长短虚线）。

## 3. 科学语义硬规则（决定「结果正确性」）

- **流向方向不反**：`from→to` 是单一方向来源，绝不臆测反向。
- **无断头箭头**：每条边两端必须指向存在的节点，构建器会忽略并告警。
- **部件接口对应**：同名称部件用同一 id，避免重画两个一样的部件。
- **编号与正文对照**：`route` 模式下阶段编号 `step_no` 自动生成，保证与正文顺序一致。
- **多来源溯源**：`source_ref` 是数组，一个部件在材料里多处出现要全部列出。

## 4. 异常处理

| 异常 | 处理 |
|-|-|
| 材料缺失/无法读取 | 标 `partial`/`blocked`，写明缺什么，不臆测 |
| 流向方向无法判断 | 用 `unknown` 类型并注明 |
| 部件参数缺失 | 在 `uncertainties` 列出，不猜数值 |
| 中文字体缺失 | 构建器告警；SVG 文字仍可编辑 |
| 构建器报错 | 看 provenance.json 的 `missing_source_ref`，补齐重跑 |
| 预算将尽 | 保持已落盘的部分结果 |

## 5. 硬约束

- 交付物必须同时含可编辑 SVG 源文件 + PDF/PNG 导出件。
- 不提交预制答案、不伪造材料中不存在的部件/流向。
- 每个节点/边保留 `source_ref` 来源定位（可多来源）。
- `result.json` 由脚本产出，导出检查字段填真实测量值，禁止编造 dpi/像素/字体。
- 增益无真实差异写 `not_observed`。