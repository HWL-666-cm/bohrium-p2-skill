---
name: graphical-abstract-builder
description: 面向「图形摘要」任务的 Agent Skill：依据研究材料生成单页「问题—方法—结果—结论」四要素图形摘要，保证科学实体、箭头方向、数据编码与图例正确，并做生成后的回读核对（箭头几何方向、逐字引文、画布边界）。当用户要为论文/汇报生成单页图形摘要，需要可编辑源文件与合规导出件，并要求每个元素可回溯来源时使用。输出含可编辑 SVG 源文件、PDF/PNG 导出件、逐字引文清单与回读核对报告。
---

# 图形摘要（Graphical Abstract）

> 执行铁律：图中每个科学实体、关系、数值、引文都必须来自 `/input/case.json` 与材料原文，禁止补造。你的工作是**抽取真实内容**，布局/渲染/导出/回读核对交给随 Skill 提供的确定性脚本。
> 本题焦点：四要素「问题→方法→结果→结论」阅读顺序清晰；箭头方向正确；每个元素带逐字引文；生成后回读核对箭头几何方向。

## 1. 执行流程（严格按顺序，预算 64 请求 / 900 秒）

1. **先落盘**：运行 `python /skills/weekly-skill/scripts/init_result.py --case-id <回填> --out /app/output/result.json`。
2. **读真实输入**：打开 `/input/case.json` 与材料。若 case.json 有 `output_contract`，`result.json` 逐字保留其字段键名并回填 `case_id`。
3. **抽取四要素**：从材料抽「问题、方法、结果、结论」四个面板的内容，每个实体/关系带 `source`（`file` + `locator` + `quote` 逐字引文）。逐字引文是硬门槛——引不出来就标不确定，不编造。
4. **一键构建**：写 `/app/work/spec.json`，运行 `python /skills/weekly-skill/scripts/build_figure.py --spec /app/work/spec.json --out /app/output`。该脚本一次产出 SVG/PDF/PNG、`element_map.json`、`export_report.json`，并**自动运行回读核对**写出 `issues.json`（无需另跑，避免流程漏步）。
5. **回读核对（核心得分点）**：脚本已自动生成 `/app/output/issues.json`；如需带源材料逐字核对，可再手动运行 `python /skills/weekly-skill/scripts/verify_figure.py --svg /app/output/graphical_abstract.svg --map /app/output/element_map.json --sources /app/work/sources.json --out /app/output/issues.json`。检查箭头几何方向、实体覆盖、逐字引文、画布边界、字体。`issues.json` 里 `n_errors` 必须为 0，否则修复后重跑。
6. **完成 result.json**：运行 `python /skills/weekly-skill/scripts/finalize_result.py --spec /app/work/spec.json --export /app/output/export_report.json --issues /app/output/issues.json --out /app/output/result.json`。
7. **自检**：运行 `python /skills/weekly-skill/scripts/verify_result.py /app/output/result.json`。

## 2. spec.json 格式

```json
{
  "case_id": "<回填>",
  "title": "<图形摘要标题>",
  "panels": [
    { "id": "question", "title": "问题" },
    { "id": "method", "title": "方法" },
    { "id": "result", "title": "结果" },
    { "id": "conclusion", "title": "结论" }
  ],
  "entities": [
    { "id": "e1", "label": "<实体名>", "panel": "question", "index": 0,
      "source": { "file": "材料文件", "locator": "第2段", "quote": "<原文逐字引用>" } }
  ],
  "relations": [
    { "id": "r1", "from": "e1", "to": "e2",
      "source": { "file": "材料文件", "locator": "第3段", "quote": "<原文逐字引用>" } }
  ],
  "uncertainties": [],
  "human_review_items": [],
  "change_log": []
}
```

- `panels` 固定四要素（问题/方法/结果/结论），阅读顺序从左到右。
- 每个 `entity` 必须带 `source.quote`（原文逐字引用），这是回读核对「quote-not-in-source」检查的依据。
- `relations` 的 `from→to` 是语义方向，构建器据此画箭头，回读核对验证箭头几何终点真的落在目标一侧。
- `data_encoding`（可选，结果面板）：把核心结果显式映射为颜色/色阶，`items` 每类带 `label`+`value`+`unit`+`source`，构建器用**色盲安全色板**（Okabe-Ito）渲染色块与图例，回读核对验证图例颜色与 spec 一一对应、灰度对比度足够。

## 3. 回读核对（本 Skill 的核心差异）

生成图不是终点，**把图读回来验证**才是「结果可核验性」的落地：

| 检查 | 抓什么 |
|-|-|
| arrow-target-miss | 箭头几何终点必须落在目标节点一侧，手改方向/渲染反向都 fail |
| entity-coverage | 图上节点都在 element_map 里，且 map 的实体都画了（无编造/无遗漏） |
| quote-not-in-source | 逐字引文必须能在材料原文里找到 |
| canvas-overflow | 元素不超出画布 |
| font-small | 字号不低于阈值 |
| legend-mismatch | 数据编码的每类颜色都在图例里出现，图例与 spec 数值编码一致 |
| low-contrast-fill | 每个数据编码颜色对白底的对比度足够，灰度打印/色弱下可辨 |

## 4. 异常处理

| 异常 | 处理 |
|-|-|
| 材料缺失/无法读取 | 标 `partial`/`blocked`，写明缺什么，不臆测 |
| 引文无法逐字定位 | 在 `uncertainties` 列出，不编造引文 |
| 箭头方向无法判断 | 不画这条关系，进 `uncertainties` |
| 回读核对有 error | 修复模型或编辑后重跑，不手补 SVG 骗过检查 |
| 中文字体缺失 | 构建器告警；SVG 文字仍可编辑 |
| 预算将尽 | 保持已落盘的部分结果 |

## 5. 硬约束

- 交付物必须同时含可编辑 SVG 源文件 + PDF/PNG 导出件。
- 不提交预制答案、不伪造材料中不存在的实体/引文。
- 每个元素带逐字引文（`source.quote`）。
- `result.json` 由脚本产出，导出检查字段填真实测量值。
- 回读核对 `n_errors` 必须为 0 才写 `success`。