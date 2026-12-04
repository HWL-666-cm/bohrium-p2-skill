# 学术 PPT 生成与编辑 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第八题「学术 PPT 生成与编辑」参赛作品。

## 这个 Skill 是什么

从论文生成可编辑学术 PPT，或按指令就地编辑已有 PPT（改内容、换受众/语言、插入图表、保留母版），每条修改带原因、可回退。一个脚本同时支持生成和编辑两种模式。

## 怎么用

```bash
# 生成模式（从论文/提纲）
python scripts/build_deck.py --plan deck_plan.json --corpus /input --out output/ --name talk

# 编辑模式（改已有稿，另存不覆盖）
python scripts/build_deck.py --plan deck_plan.json --source 原稿.pptx --corpus /input --out output/ --name talk_v2
```

依赖：Python 3 + python-pptx。

## 做得对的关键（对应题面六要素）

- **能生成也能编辑**：一个脚本两种模式，编辑保留母版、另存不覆盖。
- **数字/证据核验**：页面每个数字必须能在材料原文找到（防抄错/取整），quote 必须逐字子串；不过线不生成。
- **图表插入**：`figures[].path` 的图**等比缩放插入，绝不拉伸**；`figure_placement` 记录原始像素/放置尺寸/是否等比。
- **内容编辑**：`rewrite` 支持换受众/换语言/压缩/扩写，改写记录见 `rewrites`。
- **版式复检**：`layout_check` 逐页查元素出界与文字溢出。
- **导出渲染**：导出 PDF 并记录渲染器与字体/图片问题；无渲染器时如实记录。
- **每条编辑带原因**：可版本比对、可回退；数字/图表引用与论文一致。

## 文件结构

| 路径 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体 |
| `scripts/build_deck.py` | 生成 + 编辑两种模式 |
| `examples/deck_plan_example.json` | 最小调用示例（标注为示例） |

## 适用与不适用

适用：生成学术逐页演示稿、按指令改汇报稿、压缩/扩写页面、换受众/语言改写。
不适用：论文正文写作、数据图表数值计算、海报版式设计。