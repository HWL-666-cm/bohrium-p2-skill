---
name: bio-mechanism-pathway
description: 面向「生物机制图与通路图」任务的 Agent Skill：依据生物学来源材料绘制信号通路与机制链条，保证分子实体、修饰类型、上下游方向、跨膜/区室定位科学正确且可编辑导出。当用户要画生物机制图、信号通路图、通路示意图，需要可编辑源文件与合规导出件，并要求每个关键元素可回溯来源时使用。输出含分层 SVG 源文件、PDF/PNG 导出件、溯源清单与结构化结果。
---

# 生物机制图与通路图

> 执行铁律：图中每个科学实体、关系、数值、单位都必须来自 `/input/case.json` 与材料原文，禁止补造。你的工作是**抽取真实内容**，布局/渲染/导出交给随 Skill 提供的确定性构建器。
> 本题焦点：区分激活/抑制/结合/修饰/转运；通路上下游方向正确、跨膜受体在膜上、区室定位无误；颜色/线宽编码有据。

## 1. 执行流程（严格按顺序，预算 64 请求 / 900 秒）

1. **读真实输入 + 检查起始文件**：打开 `/input/case.json` 与材料文件（PDF 要真解析，不按标签臆测）。列出 `/input` 下全部文件；若存在 `.svg` 源图或 case.json 指明待编辑的起始文件，把其绝对路径写入 spec.json 的 `source_svg` 字段，构建器会做 source-preserving edit（保留原图副本作为证据）。
2. **抽取内容**（唯一需要动脑的步骤）：从材料抽实体、关系类型与方向、分组、图例项，每条带 `source_anchor`（材料文件 + 段落/页码/图表号）。
3. **一键构建**：把抽取结果写成 `/app/work/spec.json`（格式见下），运行：
   ```
   python /skills/weekly-skill/scripts/build_artifact.py --spec /app/work/spec.json --out /app/output --name deliverable
   ```
   构建器自动生成分层可编辑 SVG + PDF + PNG，并直接写出 `result.json`（含 case_id、状态、产物路径、逐条来源证据、不确定性）。无需再跑别的脚本。

## 2. spec.json 格式（零坐标，只填科学内容）

```json
{
  "case_id": "<回填>",
  "title": "<图标题，来自材料>",
  "source_svg": "</input 下的起始 SVG 绝对路径，没有则省略>",
  "elements": [
    { "id": "e1", "label": "<实体名>", "kind": "receptor|gene|protein|complex|small_molecule|compartment|process", "group": "<分组>", "source_anchor": "材料文件 第2段" }
  ],
  "relations": [
    { "from": "e1", "to": "e2", "type": "activate|inhibit|bind|phosphorylate|ubiquitinate|modify|recruit|transport|unknown", "label": "<关系词>", "source_anchor": "材料文件 第3段" }
  ],
  "groups": [ { "label": "<区室/层级名>", "members": ["e1", "e2"] } ],
  "legend": [ { "label": "<组说明>", "group": "<分组>" } ],
  "uncertainties": ["<未能确定之处>"],
  "human_review_items": ["<需人工复核之处>"],
  "change_log": [ { "step": 1, "action": "<动作>", "reason": "<原因>" } ]
}
```

- `elements` / `relations` 不写坐标，构建器按依赖深度自动分层布局。
- `kind` 决定形状（受体画在膜上、区室是容器、小分子是椭圆、复合物是双层框）。
- `type` 决定箭头（激活/磷酸化=箭头，抑制=T 形端点，结合=无箭头线）。
- 每条 `source_anchor` 都要能在材料里指出来。

## 3. 实体与关系语义硬规则（决定「结果正确性」）

- **基因斜体、蛋白正体**：`gene` 类实体标签按基因命名规范书写；蛋白/复合物用正体。
- **命名规范**：同义名/旧名要统一，避免同一实体现两个名字导致重画。
- **方向不臆测**：关系方向拿不准时用 `unknown` 并在 label 注明"方向未定"，绝不把抑制画成激活。
- **跨膜受体在膜上**：`receptor` 类实体自动画成跨膜样式。
- **区室定位**：`compartment` 类实体作为容器，成员放进去。
- **反馈环**：A→B→C→A 这类回环，主链仍按上下游分层排布，只有造成环的那条边（DFS 回溯边）画成左侧外弧，标注在弧线外侧；不要把环上节点堆成一列，也不要让弧线穿过节点。
- **图例自洽**：构建器自动在 SVG 底部生成 `legend` 图层，把实体类型（形状+配色+计数）与关系类型（箭头/T形/无箭头）逐项列出，与图面一一对应；图例、配色、线宽三者必须自洽。

## 4. 结果契约字段（评审据此复核，必须全产出）

`result.json` 的以下字段一次到位、不留 null：

| 契约键 | 内容 |
|-|-|
| `case_id` / `status` | 案例标识与运行状态 |
| `method` | 方法说明（实体—关系—方向 IR → 分层 SVG → 导出）|
| `artifacts` | 可编辑源（SVG）+ 导出件（PDF/PNG）+ 来源映射 |
| `evidence_map` | 每个实体 → 标签 + source_anchor |
| `export_checks` | PNG dpi / PDF 字体嵌入 / SVG 可编辑与图层清单，失败的保留 fail |
| `usage_gain_evidence` | 相对基础 Agent 的改善点 |
| `change_log` | 本次改动记录 |

脚本**先落盘骨架 result.json 再补全**：无论渲染是否成功，结果文件一定存在；缺 `source_anchor` 只记入 `uncertainties`，不中断交付。

## 5. 异常处理

| 异常 | 处理 |
|-|-|
| 材料缺失/无法读取 | 标 `partial`/`blocked`，写明缺什么，不臆测 |
| 来源矛盾 | 并列记录各自来源进 `human_review_items` |
| 关系方向无法判断 | 用 `unknown` 类型并注明 |
| 中文字体缺失 | 构建器告警；SVG 文字仍可编辑，PDF/PNG 中文可能受影响 |
| 构建器报错 | 看 `build_report.json`，补 source_anchor 或改用可编辑源兜底 |
| 预算将尽 | 保持已落盘的部分结果，不反复自检 |

## 6. 硬约束

- 交付物必须同时含可编辑 SVG 源文件 + PDF/PNG 导出件，不能只给位图。
- 不提交预制答案、不伪造材料中不存在的实体/关系。
- 每个元素保留 `source_anchor` 来源定位。
- 结果文件 `result.json` 由构建脚本自动产出，不要手写。