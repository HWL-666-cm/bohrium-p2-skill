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
# 1. 从数据抽取，写 chart_spec.json（每条带 source_ref、error_bar_type、n）
# 2. 门禁校验（图上每个 y/yerr 必须能在源数据里找到）
python render_chart.py chart_spec.json --data <源数据> --validate
# 3. 渲染 + 导出复检
python render_chart.py chart_spec.json --data <源数据> --out-dir output/
```

依赖：Python 3 标准库；绘图需要 `matplotlib` + `numpy`（缺失时降级为仅校验并说明）。

## 门禁校验（规则 = 脚本可执行）

| 检查 | 说明 |
|-|-|
| 数值与源数据一致 | 图上每个 y/yerr 必须在源数据里逐字符找到，抄错/取整报 error |
| 图例与系列一致 | 每个系列必须有 label，缺则报 error |
| 误差线含义 | 有误差线必须注明 SD/SEM/CI 与样本量 n，否则告警 |
| 轴单位量级 | 轴 unit 必须来自源数据/材料 |

## 导出合规复检（`result.json` 的 `export_check`）

PNG ≥300dpi、PDF 字体嵌入（Type42）、SVG 文字可编辑、命名图层可拆。

## 交付标准（对应评分）

- **可编辑源文件**：`chart.svg`，文字矢量、可继续编辑（`svg.fonttype=none`）。
- **导出件**：`chart.pdf`（矢量、字体嵌入）+ `chart.png`（≥300dpi 预览）。
- **溯源清单**：`provenance.json` 与 `result.json`，逐条列出系列/数据点的来源、门禁结果与导出检查。
- **异常处理**：数据缺列、空值、量级异常、字体缺失、图型不支持、渲染失败等均有明确处置。

## 适用与不适用

适用：柱状图、折线图、散点图、箱线图，以及带误差线、显著性标注的科研数据图表。
不适用：机制/通路示意图、海报封面版式设计、艺术插画与图像美化。
