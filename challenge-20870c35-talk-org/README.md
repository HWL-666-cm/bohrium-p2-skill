# 学术汇报内容组织 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第六题「学术汇报内容组织」参赛作品。

## 这个 Skill 是什么

把一篇论文或研究材料组织成一份能直接上台讲、每页一个主张、主线清晰、问答有备的学术汇报，交付可编辑的幻灯片源文件。

核心：**不是把论文目录搬进 PPT，而是按「问题→方法→结果→结论」主线，一页一个主张，结论强度与证据匹配。**

## 文件结构

| 路径 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体（组织规则） |
| `scripts/build_deck.py` | 把 talk_plan.json 生成可编辑 PPTX |
| `examples/talk_plan_example.json` | 最小调用示例（标注为示例） |

## 怎么用

```bash
# 1. 读材料，写 talk_plan.json（按 SKILL.md 第 2 步）
# 2. 生成可编辑 PPTX
python scripts/build_deck.py --plan talk_plan.json --out output/ --name talk
```

依赖：Python 3 + python-pptx（生成 .pptx；缺 python-pptx 时降级为 slides.md 并告警）。
产物：`talk.pptx`（可编辑、可播放、含每页讲解备注 + 末尾证据映射页）。

## 交付标准（对应评分）

- **汇报目标可检查**、**听众定位**明确、**叙事顺序**有起承转合。
- **一页一个主张**，结论强度与证据匹配。
- **问答预案**：预判追问 + 口径一致的回答。
- 可编辑幻灯片源文件，不是 markdown 大纲。

## 适用与不适用

适用：答辩、组会、学术会议汇报的组织与生成。
不适用：论文正文写作、数据图表数值计算、海报版式设计。