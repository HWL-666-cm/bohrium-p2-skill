# 实验装置与技术路线图 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第四题「实验装置与技术路线图」参赛作品。

## 这个 Skill 是什么

把来源材料（装置清单、工艺描述、研究方法段落）抽取成「部件/阶段 + 流向/依赖」结构，再用确定性构建器渲染成可编辑的装置图或技术路线图，保证流向方向、接口对应、阶段推进顺序正确，并保留每个元素的多来源溯源。

支持两种模式：`apparatus`（装置结构图）、`route`（技术路线图，阶段自动编号）。

## 文件结构

| 路径 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体 |
| `scripts/build_artifact.py` | 构建器：spec.json → SVG/PDF/PNG + result.json（一键产出全部） |
| `examples/spec_example.json` | 最小调用示例（标注为示例） |

## 怎么用

```bash
# 1. 抽取内容写 spec.json（每个节点/边带逐字 quote）
# 2. 门禁校验 + 一键构建（门禁不过会停止渲染）
python scripts/build_artifact.py --spec spec.json --corpus /input --out output --name deliverable
```

依赖：Python 3 标准库；PDF/PNG 导出需要 `matplotlib` + `Pillow`（缺失时降级为仅 SVG 并告警）。

## 门禁校验（规则 = 脚本可执行）

| 检查 | 说明 |
|-|-|
| 节点/边 quote 逐字核对 | quote 在材料里找不到 = 材料外编造，报 error 并停止渲染 |
| 数字可追溯 | 节点标签里的每个数字必须能在其 quote 里找到 |
| 边有据 | 边 quote 里应出现起点/终点节点名 |
| 图例全覆盖 | `legend` 必须覆盖全部节点类别与边类型，缺一类报 error |
| 步骤编号连续 | 技术路线图 step_no 必须从 1 连续，断号告警 |
| 端点存在 / 无孤立节点 | 结构完整性 |

## 交付标准（对应评分）

- **结构正确**：流向方向不反、无断头箭头、部件接口对应、阶段推进顺序清晰。
- **可编辑源文件**：分层 SVG（含 `panel-label` 子图编号、`legend` 图例、命名图层）+ PDF（字体嵌入）/PNG（≥300dpi）。
- **导出合规复检**：`result.json` 的 `export_check` 记录 PNG dpi、PDF 字体嵌入、SVG 可编辑图层，issues 为空即达标。
- **逐条溯源**：每个节点/边带 `quote`（逐字原文）与 `source_ref`，写进 `result.json` 的 `evidence_map` 与门禁结果。
- **异常不崩**：渲染失败时也写出 `result.json` 并如实标 `failed`；缺 matplotlib 降级为仅 SVG。

## 适用与不适用

适用：实验装置结构图、工艺流程、技术路线图、研究路线图。
不适用：统计图表数值计算、海报封面版式设计、艺术插画美化。