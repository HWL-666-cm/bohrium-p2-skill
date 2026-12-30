---
name: academic-deck-generator-editor
description: 面向学术演示稿的生成与就地修订任务。既可从论文新建可编辑 PPT，也能按指令对已有汇报稿做压缩、扩写、换受众、换语言与图表插入；保留原母版与版式，每次改动附原因并可回退。输出可编辑 PPTX 与结构化核验结果。不适用：论文正文写作、海报设计与数据计算。
---

# 学术演示稿生成与修订

> 基本准则：页面中的数值、单位、术语与图表出处必须来自输入材料，不得凭印象补全或取整。对既有稿件做修订时沿用其母版与版式，结果另存新文件，并逐条写明改动理由。
> 覆盖范围：既能从零生成逐页汇报稿，也能按指令就地调整已有稿件（压缩、扩写、换受众、换语言、插入图表），且保证版本可回退。

## 一、两种运行模式

### 模式 A：新建（输入中无起始稿）
1. 读取 `/input/case.json` 与论文材料，按「问题 → 做法 → 证据 → 结论」抽取主线；
2. 编写 `deck_plan.json`，每页包含 `claim`（主张）、`points`（要点）、`figures`（图表引用，**需带图片路径**）、`notes`（讲者备注）、可选 `rewrite`（改写指令）与 `source`（论文定位）；
3. 执行 `python /skills/weekly-skill/scripts/build_deck.py --plan deck_plan.json --out /app/output --name talk`，得到可编辑 pptx 及版式与导出复检。

**单页示例**：
```json
{
  "no": 4, "claim": "准确率较基线显著提升",
  "points": ["TS 从 72.1% 提升到 85.6%", "n=120 个雾样本"],
  "figures": [ { "ref": "表2", "path": "/input/tab2.png", "caption": "准确率对比",
                 "kind": "own", "source": "论文结果·表2" } ],
  "rewrite": { "mode": "audience|language|compress|expand", "target": "评审|英文" },
  "notes": "强调数值来自原表", "source": "论文结果·第8页"
}
```

- `figures[].path` 指向材料中的图/表图片，构建器按**等比缩放插入（禁止拉伸）**，并在 `result.json` 的 `figure_placement` 记录原始像素、放置尺寸与 `aspect_preserved`；有图就必须提供路径。
- `rewrite` 给出内容编辑意图：`audience`（换受众，如评审/导师/同行）、`language`（换语言）、`compress`（压缩）、`expand`（扩写）。**改写后的文本由 Agent 按指令写入 `points`**，脚本负责落页、保持术语与数字原样，并在 `rewrites` 中记录变更。

### 模式 B：修订已有稿（`/input` 存在起始 pptx 或明确要求改稿）
1. 读取起始稿，确认原母版与版式；
2. 在 `deck_plan.json` 的 `edits` 数组中逐条写明改哪页、改成什么、为何改：

```json
{
  "case_id": "<回填>",
  "title": "<标题>",
  "source": "</input 下的起始 pptx 路径>",
  "edits": [
    { "slide_no": 2, "title": "改后的主张", "points": ["压缩后的要点"], "notes": "新的讲解", "reason": "按评审反馈压缩" }
  ]
}
```

3. 执行 `python /skills/weekly-skill/scripts/build_deck.py --plan deck_plan.json --source 原稿.pptx --out /app/output --name talk_v2`，脚本就地改写并**另存新文件**，母版保持不变。

### 产出后的三项复检（`result.json`）
- `layout_check`：逐页元素是否出界、文字有无溢出风险；
- `figure_placement`：图片是否保持等比（`aspect_preserved`）、有无拉伸；
- `export`：PDF 是否导出、所用渲染器、字体与图片问题（无渲染器时如实记录）。

### 事实与证据核验（必做）
调用脚本时以 `--corpus /input` 指向原始材料，构建器**先核验再生成**：
- **页面每个数字必须逐字符出现在原文里**（防抄错、防按印象取整，`0.847` 不可写成 `0.85`）；
- 每页 `quote` 必须是原文**逐字子串**，杜绝编造。
出现 error 时**停止生成**并定位到具体页与数字；修正 plan 后重跑。核验结论写入 `result.json` 的 `fact_check`。

**操作顺序：先建事实表，再写页面。** 先从材料抽出关键数字、结论与图注及其出处（页/节/图号），再据此编写 `plan.json`，确保页面上每个数字都能在事实表中指到来源。

## 二、正确性红线

- 数字、单位、术语、图表编号与论文原文一致，不四舍五入、不按印象取整。
- 修订仅作用于内容层，保留原母版、字号、配色与页脚，不重排版式。
- 每条改动附 `reason`，原稿始终保留以便回退。
- 示意图不等于数据图：`figures` 中 `kind != "own"` 的图不得作为结果证据。
- 图表等比插入、绝不拉伸；页面溢出靠精简文字解决，不靠缩小字号。

## 三、异常情况处置

| 异常 | 处理 |
|-|-|
| 论文缺图 / 图是位图无法取数 | 页面标注"图未提取"，不编造图内容 |
| 模板槽位不足 | 按主线优先保留必需页，多余内容进备注 |
| 字体缺失 | 构建器告警；文字仍可编辑 |
| 页数超限 | 合并支撑性细节，保住主线页 |
| 编辑的页不存在 | 脚本跳过该条并在 result.json 记录 |

## 四、交付约束

- 交付可编辑 `.pptx`，不是 Markdown 大纲。
- 修订不覆盖原稿，另存新文件。
- 不伪造论文中不存在的数字或图表。
- 结果文件由脚本产出。
