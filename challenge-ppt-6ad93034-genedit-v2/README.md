# 学术演示稿生成与修订 Skill

## 用途

一套构建器同时覆盖两类需求：从科研论文新建可编辑学术 PPT，以及按具体指令修订已有汇报稿（调整内容、切换受众或语言、插入图表、沿用原母版）。所有改动附理由、另存输出，便于版本比对与回退。

## 调用方式

```bash
# 新建模式（从论文或提纲）
python scripts/build_deck.py --plan deck_plan.json --corpus /input --out output/ --name talk

# 修订模式（基于已有稿，输出另存）
python scripts/build_deck.py --plan deck_plan.json --source 原稿.pptx --corpus /input --out output/ --name talk_v2
```

运行环境：Python 3 + `python-pptx`。

## 关键机制

- **双模式复用**：同一脚本支持新建与就地修订，修订继承母版并另存。
- **数字与引文门禁**：页面数字需逐字符命中原文、quote 为逐字子串；未通过则不生成，核验结果记入 `fact_check`。
- **图表等比插入**：`figures[].path` 指定的图片等比缩放，绝不拉伸，`figure_placement` 记录尺寸与等比标志。
- **内容改写**：`rewrite` 支持换受众、换语言、压缩、扩写，变更记入 `rewrites`。
- **版式与导出复检**：`layout_check` 查出界与溢出，`export` 记录 PDF 导出与渲染器状态。
- **可回退**：每条编辑带 `reason`，原稿不覆盖。

## 文件清单

| 路径 | 说明 |
|-|-|
| `SKILL.md` | Skill 主体与规则 |
| `scripts/build_deck.py` | 新建 + 修订构建器 |
| `examples/deck_plan_example.json` | 最小调用示例（示意） |

## 适用范围

适用：学术逐页演示稿生成、按指令修订汇报稿、页面压缩扩写、换受众/语言改写。
不适用：论文正文写作、数据图表数值计算、海报版式设计。
