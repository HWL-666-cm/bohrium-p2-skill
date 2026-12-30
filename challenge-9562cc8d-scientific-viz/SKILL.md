---
name: scientific-data-visualization-pipeline
description: 从科研原始数据（CSV/TSV/JSON/SQLite 数据库/统计结果）完成清洗、统计、图表选择、编码、标注与发表级导出，交付可复跑的绘图代码、可编辑 SVG 源文件、PDF/PNG 合规导出件、图注和逐元素溯源记录。保证图上每个数值、坐标轴、单位、误差线、图例与源数据严格一致，并按 case.json 的 output_contract 输出 result.json。用于把实验/观测/公开数据集做成可投稿、可核验的图件；不适用：机制通路示意图、海报版式设计、艺术插画美化。
---

# 科研数据可视化 Skill（从原始数据到可投稿图件）

## 1. 本 Skill 要解决什么

把一份真实科研数据表或数据库，变成**数值正确、标注规范、可编辑、可逐条溯源、可独立复跑**的图件与分析结果。

判对的标准与"好看"无关：
1. **数据口径正确**：先读数据字典、字段语义与约束，再定缺失值/异常值/重复记录规则；原始值与规则都留痕。
2. **数值一致**：图上每个点、柱高、误差线、显著性标记、色标范围与源数据逐项一致，轴刻度与单位量级正确。
3. **图型与编码正确**：按数据类型（连续/分类/时间序列/多变量/分组比较）和分析目的（分布/比较/相关/趋势/构成）选择图型，避免饼图夸大无序分类、截断基线、双轴误导、类别过多硬塞一图。
4. **标注与可读性**：坐标轴标目与单位、图例与系列一一对应、误差线定义（SD/SEM/CI）与样本量、色盲友好与灰度可辨配色、面板编号与单栏缩放可读。
5. **发表级导出与可复跑**：可编辑矢量源文件（SVG，文字可编辑）+ 字体嵌入 PDF + ≥300 dpi PNG；绘图代码、图注、原始快照、规则表与日志齐全，他人按记录重跑得到同一结果。

## 2. 强制工作流程（按顺序，不可跳步）

### 第 1 步：读真实输入，不假设内容
- 读取 `/input/case.json`、`task.md`、`environment/resources.yaml` 与所有实际数据文件（CSV / TSV / JSON / SQLite）。
- **禁止**根据题目标题、数据集名称或领域标签臆测数值、列名、单位或统计结论。SQLite 必须先查 `sqlite_master` 与 `PRAGMA table_info`，实际执行查询取数。
- 记录数据字典、字段类型、缺失/异常/重复情况。若缺失、列缺失或量级异常，如实写入 `uncertainty` / `warnings`，**不得补造或静默修改**。

### 第 2 步：定清洗与统计规则，保留计算依据
- 明确保留原始快照；每一条清洗规则（缺失处理、异常判定、去重、单位换算、筛选条件）写明依据与影响行数。
- 描述统计（n、均值、SD/SEM、分位数、置信区间）与统计检验均注明方法与样本量；统计假设不成立时改用稳健/非参数方案并说明。
- 所有数字必须能从原始值按记录复算，报告数字与结果一致。

### 第 3 步：选图型与编码，写 `chart_spec.json`
对可映射到 `bar / line / scatter / box` 的图表，抽取并写出 `chart_spec.json`：

```json
{
  "chart_type": "bar | line | scatter | box",
  "title": "图标题（简短）",
  "x_axis": { "label": "分组", "unit": "" },
  "y_axis": { "label": "指标", "unit": "实际单位", "range": [0, 100] },
  "error_bar_type": "SD | SEM | CI",
  "n": 3,
  "series": [
    { "id": "s1", "label": "系列名", "source_ref": "文件名·列名",
      "data": [ { "x": "A", "y": 1.0, "yerr": 0.2, "source_ref": "文件名·第3行" } ] }
  ],
  "significance": [ { "between": ["A", "B"], "level": "*", "source_ref": "统计结果·检验名" } ],
  "sources": ["实际读取的数据文件路径"],
  "case_id": "从 case.json 取",
  "output_contract": "从 case.json 原样复制 output_contract 对象（如有）"
}
```

**抽取硬规则**：
- 图上每个 `y`、`yerr` 必须能在源数据里逐字符找到（禁止四舍五入后抄写）；轴 `unit` 必须来自源数据/材料。
- `x_axis.range` / `y_axis.range` 必须覆盖全部数据点（含误差线），不得裁掉数据。
- 每个系列与数据点填 `source_ref`（行号/列名/SQL 查询条件），保证图元↔源数据双向可查。
- 有误差线必须注明 `error_bar_type`（SD/SEM/CI）与 `n`；显著性 `between` 必须引用真实类别，不臆造显著性。
- 图例项数 = 系列数，不存在的值、类别、单位一律不写。

若案例要求直方图、核密度、热图、分面等 `bar/line/scatter/box` 之外的图型：自行编写可复跑绘图脚本，但**同样必须遵守第 1、2、4、5 步的溯源、标注、导出与校验规则**，并不得强行套用 `chart_spec.json`。

### 第 4 步：门禁校验与确定性渲染
```bash
python render_chart.py chart_spec.json --data /input --validate
python render_chart.py chart_spec.json --data /input --out-dir /app/output/<case_id>/
```
门禁（有 error 时退出码非 0，**必须修 spec 重跑，不得渲染未通过的 spec**）：
- 正向：图上每个 y/yerr 在源数据里逐字符存在；
- 反向：源数据中的数值是否漏画；
- 系列 label、图型合法性、误差线含义、样本量、单位告警。

`render_chart.py` 确定性生成 `chart.svg`（可编辑文字）、`chart.pdf`（字体嵌入）、`chart.png`（≥300 dpi）、`provenance.json`、`result.json`。**不要绕开脚本手写 matplotlib 出图**——裸 Agent 手写极易画错轴单位、误差线方向、显著性位置、图例对应与中文字体。

### 第 5 步：对齐 `result.json` 与图注，诚实汇报
- 正式字段名以运行时 `case.json` 的 `output_contract` 为准。`render_chart.py` 会把 `output_contract` 要求的键补进 `result.json`（缺失先置 null），**Agent 必须基于第 2 步的真实统计/查询结果逐字段填入实际值，不得留 null 顶替或编造**。
- `result.json` 必含 `case_id` 与 `status`（`success | partial | failed`）、`summary`、`sources`、`uncertainty`、`change_record`、`warnings`。
- 图注必须独立于正文可读：图型含义、样本量、误差线定义、统计方法、单位、色标范围与数据来源。
- 读 `export_check` 核实 PNG ≥300 dpi、PDF 字体嵌入、SVG 文字可编辑；检查失败如实降级为 `partial` 并写明原因。

更细的数据口径、图型选择、可读性与导出检查清单见 `references/analysis-workflow.md`；同框架前作的实际对照证据见 `references/eval-evidence.md`。

## 3. 异常处理（可靠体验）

| 异常情形 | 处理方式 |
|-|-|
| 数据文件缺失/无法读取、SQLite 查询失败 | `status=partial`，写明缺什么，不补造 |
| 空值、重复记录、量级异常、字段类型混杂、中文列名 | 在 `warnings` 逐条列出，规则可复算；不猜值 |
| 图型不在 `bar/line/scatter/box` 范围 | 不套 `chart_spec.json`，改用自写可复跑脚本并保留同等溯源与导出标准 |
| 中文字体缺失 | 记录到 `warnings`，说明 PDF/PNG 可能受影响，SVG 仍可编辑 |
| 渲染脚本报错 | 保留 `chart_spec.json` 与原始数据快照，`status=failed` 并写明错误 |
| 误差线含义/单位不明 | 不臆测，写入 `uncertainty` 与 `warnings` |
| `output_contract` 字段无法从数据确定 | 置 null 并在 `uncertainty` 说明，不伪造 |

## 4. 硬约束

- 资源上限：≤50 个 UTF-8 文本文件，单文件 ≤500 KB，总计 ≤2 MB，无符号链接；提交包只收文本类文件。
- 不提交预制答案、不写死正式案例数值、不伪造轨迹或评测分数。
- 预算内（64 次模型请求 / 900 秒 / 16384 tokens 每次响应）尽早保存诚实的部分交付物，再增量改进。
- 每个图元保留 `source_ref` 来源定位；交付物同时含可编辑 SVG 与 PDF/PNG 导出件。

## 5. 最小调用示例（示意，非正式案例结果）

```bash
# 1) 读取 /input/case.json 与实际数据，按 source_ref 抽取并写 chart_spec.json
python render_chart.py examples/demo_spec.json --validate
# 2) 门禁通过后渲染，得到 chart.svg / chart.pdf / chart.png / provenance.json / result.json
python render_chart.py examples/demo_spec.json --out-dir output/
# 3) 按 case.json 的 output_contract 补齐 result.json 中的统计/查询字段，并写图注
```
完整输入结构见 `examples/demo_spec.json`（已标注为示例）。
