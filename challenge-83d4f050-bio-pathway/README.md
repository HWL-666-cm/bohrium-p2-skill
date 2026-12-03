# 生物机制图与通路图 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第三题「生物机制图与通路图」参赛作品。

## 这个 Skill 是什么

把生物学来源材料（论文段落）抽取成「实体—关系—分组」结构，再用确定性构建器渲染成可编辑的机制图/通路图，保证分子实体、修饰类型、上下游方向、跨膜与区室定位科学正确，并保留每个元素的来源定位。

核心思路：**抽取（LLM 擅长）与渲染（LLM 手写 SVG 极易画错方向、跨膜位置、中文方框）解耦**，构建器把关系类型→箭头、实体类型→形状配色、分组→容器布局做成确定性映射。

## 文件结构

| 路径 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体（平台据此加载执行） |
| `scripts/build_artifact.py` | 构建器：spec.json → SVG/PDF/PNG + result.json（一键产出全部） |
| `examples/spec_example.json` | 最小调用示例输入（标注为示例） |

## 怎么用

```bash
# 1. 抽取内容写 spec.json（按 SKILL.md 第 2 节）
# 2. 一键构建（自动出 SVG/PDF/PNG + result.json）
python scripts/build_artifact.py --spec spec.json --out output --name deliverable
```

依赖：Python 3 标准库；PDF/PNG 导出额外需要 `matplotlib`（缺失时降级为仅 SVG 并告警）。

## 交付标准（对应评分）

- **科学正确**：激活/抑制/结合/修饰/转运可区分，方向正确，跨膜受体在膜上，区室定位无误。
- **可编辑源文件**：分层 SVG（文字可选、图层可拆）+ PDF/PNG 导出件。
- **溯源**：每个元素/关系带 `source_anchor`，写入 `build_report.json` 的 `evidence_map`。
- **source-preserving**：若输入含起始 SVG，做增量编辑并保留原图副本。

## 适用与不适用

适用：信号通路图、生物机制链、通路示意图。
不适用：统计图表的数值计算、海报封面版式设计、艺术插画美化。