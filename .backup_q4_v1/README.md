# 实验装置与技术路线图 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第四题「实验装置与技术路线图」参赛作品。

## 这个 Skill 是什么

把来源材料（装置清单、工艺描述、研究方法段落）抽取成「部件/阶段 + 流向/依赖」结构，再用确定性构建器渲染成可编辑的装置图或技术路线图，保证流向方向、接口对应、阶段推进顺序正确，并保留每个元素的多来源溯源。

支持两种模式：`apparatus`（装置结构图）、`route`（技术路线图，阶段自动编号）。

## 文件结构

| 路径 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体 |
| `scripts/build_artifact.py` | 构建器：spec.json → SVG/PDF/PNG + provenance（含真实导出测量、sha256） |
| `scripts/init_result.py` | 先落盘 result.json |
| `scripts/finalize_result.py` | 组装完整 result.json（实测导出检查 + 多来源溯源） |
| `scripts/verify_result.py` | 自检 result.json |
| `scripts/contract_fields.json` | result.json 必填字段 |
| `examples/spec_example.json` | 最小调用示例（标注为示例） |

## 怎么用

```bash
python scripts/init_result.py --case-id CASE_ID --out output/result.json
python scripts/build_artifact.py --spec spec.json --out output --name deliverable
python scripts/finalize_result.py --spec spec.json --provenance output/provenance.json --export output/export.json --out output/result.json
python scripts/verify_result.py output/result.json
```

依赖：Python 3 标准库；PDF/PNG 导出需要 `matplotlib` + `Pillow`（缺失时降级，导出检查会标注 `rendered: false` 而非编造数值）。

## 交付标准（对应评分）

- **结构正确**：流向方向不反、无断头箭头、部件接口对应、阶段推进顺序清晰。
- **可编辑源文件**：分层 SVG + PDF/PNG 导出件。
- **多来源溯源**：每个节点/边 `source_ref` 为数组，可回溯材料多处位置。
- **可核验复现**：产物带 sha256 哈希，导出参数（dpi/像素尺寸/字体）为真实测量值。

## 适用与不适用

适用：实验装置结构图、工艺流程、技术路线图、研究路线图。
不适用：统计图表数值计算、海报封面版式设计、艺术插画美化。