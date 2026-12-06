# 图形摘要 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第五题「Graphical Abstract（图形摘要）」参赛作品。

## 这个 Skill 是什么

把研究材料抽取成「问题—方法—结果—结论」四要素，用确定性构建器渲染成单页多面板图形摘要，并在生成后**回读核对**——验证箭头几何方向、逐字引文、画布边界是否真实正确。

核心差异：**生成图不是终点，把图读回来验证才是「结果可核验性」的落地**。不靠"我画对了"的自述，而是机器自己证明箭头方向对了、引文能找到。

## 文件结构

| 路径 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体 |
| `scripts/build_figure.py` | 构建器：spec.json → SVG/PDF/PNG + element_map + export_report |
| `scripts/verify_figure.py` | **回读核对**：箭头几何方向、实体覆盖、逐字引文、画布边界、字体 |
| `scripts/init_result.py` | 先落盘 result.json |
| `scripts/finalize_result.py` | 组装完整 result.json（含回读核对报告） |
| `scripts/verify_result.py` | 自检 result.json |
| `scripts/contract_fields.json` | result.json 必填字段 |
| `examples/spec_example.json` | 最小调用示例（标注为示例） |

## 怎么用

```bash
python scripts/init_result.py --case-id CASE_ID --out output/result.json
python scripts/build_figure.py --spec spec.json --out output
python scripts/verify_figure.py --svg output/graphical_abstract.svg --map output/element_map.json --sources sources.json --out output/issues.json
python scripts/finalize_result.py --spec spec.json --export output/export_report.json --issues output/issues.json --out output/result.json
python scripts/verify_result.py output/result.json
```

依赖：Python 3 标准库；PDF/PNG 导出需要 `matplotlib` + `Pillow`（缺失时降级）。

## 交付标准（对应评分）

- **四要素完整**：问题→方法→结果→结论单页呈现，阅读顺序清晰。
- **可编辑源文件**：分层 SVG + PDF/PNG 导出件。
- **逐字引文**：每个元素 `source.quote` 原文引用，回读核对验证引文在材料里。
- **回读核对**：箭头几何方向、实体覆盖、画布边界经机器验证，`n_errors=0`。

## 适用与不适用

适用：论文图形摘要、汇报单页图、研究问题-方法-结果-结论概览图。
不适用：统计图表数值计算、海报封面版式设计、艺术插画美化。