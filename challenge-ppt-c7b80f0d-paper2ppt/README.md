# 论文转学术 PPT Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第七题「论文转学术 PPT」参赛作品。

## 这个 Skill 是什么

把一篇论文转成主线成立、页序可讲、可在目标模板中交付的学术 PPT。核心是**图表引用准确**——每页引用的图/表编号、图注、单位必须与论文原文一致，绝不张冠李戴。

## 怎么用

```bash
# 1. 读论文，切证据写 paper_evidence.json（每句一个锚点 id + 图/表编号）
# 2. 写 deck_plan.json（每页主张，要点带 @锚点，图带 kind）
# 3. 生成可编辑 PPTX + 机器校验
python scripts/build_deck.py --plan deck_plan.json --evidence paper_evidence.json --out output/ --name talk
```

依赖：Python 3 + python-pptx（生成 .pptx；缺 python-pptx 时降级为 slides.md 并告警）。

## 机器校验（规则 = 脚本可执行）

| 校验 | 抓什么 |
|-|-|
| NUMBER_NOT_IN_EVIDENCE | 页面数字/单位必须逐字在锚点原文里 |
| QUOTE_NOT_VERBATIM | 逐字引文必须与原文一致 |
| REF_MISSING | 引用的 fig:N/tab:N 必须真实存在于论文 |
| SCHEMATIC_AS_DATA | result 页不能用示意图/他人图当证据 |
| NOTES_REPEAT_SLIDE | 备注不能重复页面文字 |

产物：`talk.pptx`（可编辑、可播放、含每页讲解备注 + 末尾证据映射页）。

## 做得对的关键（对应评分）

- **主线提取**：问题→做法→证据→结论，页序可讲，不是段落搬家。
- **图表引用准确**：编号 + 图注 + 单位 + 来源定位，示意图≠数据图、他人结果≠本文结果。
- **信息分层**：一页一个主张，长段落改写为短语。
- **讲解备注分离**：备注与页面文字不重复，补过渡与追问证据。

## 文件结构

| 路径 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体（抽取规则） |
| `scripts/build_deck.py` | 生成结构化幻灯片内容清单 + result.json |
| `examples/deck_plan_example.json` | 最小调用示例（标注为示例） |

## 适用与不适用

适用：答辩、组会、学术会议汇报的论文转 PPT。
不适用：论文正文写作、数据图表数值计算、海报版式设计。