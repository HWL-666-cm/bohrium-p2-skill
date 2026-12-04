# 科研数据图表生成 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第二题「科研数据图表生成与编辑」参赛作品。

## 这个 Skill 是什么

把一个科研数据（表格 / 统计结果 / 实验记录）抽取成「图型 + 数据 + 标注」结构，再用**确定性脚本**渲染成可编辑的科研数据图表，并保留每个图元到源数据行号/字段的溯源定位。

核心思路：**把"数据抽取（LLM 擅长）"和"绘图渲染（LLM 手写 matplotlib 极易画错轴单位、误差线、显著性位置、图例对应、中文方框）"解耦**——SKILL.md 提供抽取 SOP，`render_chart.py` 提供确定性渲染。

## 文件结构

| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体（平台据此加载执行） |
| `render_chart.py` | 确定性渲染器：chart_spec.json → SVG/PDF/PNG + provenance + result.json |
| `examples/demo_spec.json` | 最小调用示例的输入结构（标注为示例） |
| `examples/output/` | 示例输出（chart.svg、provenance.json；PDF/PNG 由脚本运行时生成） |

## 怎么用

```bash
# 1. 从数据抽取，写 chart_spec.json（按 SKILL.md 第 2 步的 schema）
# 2. 校验
python render_chart.py chart_spec.json --validate
# 3. 渲染
python render_chart.py chart_spec.json --out-dir output/
```

依赖：Python 3 标准库；绘图需要 `matplotlib` + `numpy`（缺失时降级为仅校验并说明）。

## 交付标准（对应评分）

- **可编辑源文件**：`chart.svg`，文字矢量、可继续编辑。
- **导出件**：`chart.pdf`（矢量、字体嵌入）+ `chart.png`（预览位图）。
- **溯源清单**：`provenance.json`，逐条列出系列/数据点的来源定位。
- **标注校验**：轴单位、刻度范围、图例与系列对应、误差线含义、显著性标记含义、样本量一致性。
- **异常处理**：数据缺列、空值、量级异常、字体缺失、图型不支持、渲染失败等均有明确处置。

## 适用与不适用

适用：柱状图、折线图、散点图、箱线图，以及带误差线、显著性标注的科研数据图表。
不适用：机制/通路示意图、海报封面版式设计、艺术插画与图像美化。
