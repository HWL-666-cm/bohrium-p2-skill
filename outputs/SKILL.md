---
name: academic-ppt-genedit
description: 面向「学术 PPT 生成与编辑」任务的 Agent Skill：从论文生成可编辑学术 PPT，或按指令就地编辑已有 PPT（改内容、换受众/语言、插入图表、保留母版），每条修改带原因、可回退。当用户要生成学术逐页演示稿、按指令改已有汇报稿、压缩扩写页面、换听众或换语言改写时使用。输出含可编辑 .pptx 源文件与结构化结果。
---

# 学术 PPT 生成与编辑

> 执行铁律：页面上的每个数字、单位、方法名、结论、图表引用都必须来自论文原文，禁止编造。编辑已有稿时，保留原母版/版式，改完另存，不覆盖原稿，每条修改记录原因。
> 本题焦点：既要能从论文生成，又要能按指令改已有稿（压缩/扩写/换受众/换语言/插图表），且版本可回退。

## 1. 工作流程

### 生成模式（没有起始稿时）
1. 读 `/input/case.json` 与论文，提取主线（问题→做法→证据→结论）；
2. 写 `deck_plan.json`：每页一个 `claim`（主张）+ `points`（要点）+ `figures`（图/表引用**含图片路径**）+ `notes`（讲解备注）+ 可选 `rewrite`（改写指令）+ `source`（论文定位）；
3. 运行 `python /skills/weekly-skill/scripts/build_deck.py --plan deck_plan.json --out /app/output --name talk`，生成可编辑 pptx + 版式复检 + 导出复检。

**单页结构示例**：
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

- `figures[].path` 指向材料里的图/表图片，脚本会**等比缩放插入（绝不拉伸）**，并在 `result.json` 的 `figure_placement` 记录原始像素/放置尺寸/`aspect_preserved`；题面把"图表插入"列为评分要素，有图就必须给。
- `rewrite` 是内容编辑指令：`audience`（换受众，如评审/导师/同行）、`language`（换语言）、`compress`（压缩）、`expand`（扩写）。**实际改写文本由你按指令写进 `points`**，脚本负责落页、保留术语数字原样，并在 `rewrites` 里记录改了什么。

### 编辑模式（`/input` 有起始 pptx 或要求改已有稿）
1. 读起始稿，确认原母版/版式；
2. 写 `deck_plan.json` 的 `edits` 数组，每条指定改哪页、改什么、为什么改：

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

3. 运行 `python /skills/weekly-skill/scripts/build_deck.py --plan deck_plan.json --source 原稿.pptx --out /app/output --name talk_v2`，脚本就地改写并**另存新文件**，保留母版。

### 生成后必看的三项复检（`result.json`）
- `layout_check`：逐页元素是否出界、文字是否可能溢出；
- `figure_placement`：每张图是否等比（`aspect_preserved`）、有没有被拉伸；
- `export`：是否导出 PDF、渲染器是什么、字体/图片问题（无渲染器时如实记录）。

## 2. 硬规则（决定「结果正确性」）

- 数字、单位、术语、图表编号与论文原文一致，不四舍五入、不按印象取整。
- 编辑保留原母版/字号/配色/页脚，只在内容层改，不重排版。
- 每条编辑带 `reason`，改坏可回退（原稿始终保留）。
- 示意图≠数据图：`figures` 里 `kind != "own"` 的图不能当结果证据。
- 图表必须**等比缩放**插入，绝不拉伸变形；溢出靠减字数，不靠压小字号。

## 3. 异常处理

| 异常 | 处理 |
|-|-|
| 论文缺图 / 图是位图无法取数 | 页面标注"图未提取"，不编造图内容 |
| 模板槽位不足 | 按主线优先保留必需页，多余内容进备注 |
| 字体缺失 | 构建器告警；文字仍可编辑 |
| 页数超限 | 合并支撑性细节，保住主线页 |
| 编辑的页不存在 | 脚本跳过该条并在 result.json 记录 |

## 4. 硬约束

- 交付可编辑 .pptx，不是 markdown 大纲。
- 编辑不覆盖原稿，另存新文件。
- 不伪造论文中不存在的数字/图表。
- 结果文件由脚本产出。