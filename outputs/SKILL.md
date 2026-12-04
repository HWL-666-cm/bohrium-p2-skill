---
name: scientific-data-chart-generator
description: 从科研数据（表格、统计结果、实验记录）生成可编辑的科研数据图表（柱状图、折线图、散点图、箱线图），保证数值到图元映射可解释、误差线与显著性标注正确、图例与系列对应，并保留每个图元到源数据行号/字段的溯源定位，输出可编辑 SVG 源文件与合规导出件。用于把实验数据、统计结果画成可投稿、可核验、可继续编辑的图。不适用：机制/通路示意图、海报封面版式设计、艺术插画美化。
---

# 科研数据图表生成 Skill

## 1. 本 Skill 要解决什么

把一份科研数据（数据表 / 统计结果 / 实验记录）变成一张**数值正确、标注规范、可继续编辑、可逐条溯源**的数据图表。

判对的标准（按平台评分）有三条，与"好看"无关：
1. **数值一致**：图中每个柱高、点位置、误差线、显著性标记都要和源数据逐项一致，轴刻度与单位量级正确，不能有数据里不存在的值。
2. **标注规范**：轴标签与单位、图例与系列对应、误差线含义、显著性标记含义、样本量都要对得上，不能张冠李戴。
3. **可编辑可溯源**：交付可编辑矢量源文件（SVG，文字可选）+ 合规导出件（PDF 字体嵌入 / PNG 预览），且每个图元能回溯到源数据的行号或字段。

## 2. 强制工作流程（必须按顺序，不可跳步）

### 第 1 步：读真实数据，不假设内容
- 从 `/input/case.json` 与 `task.md` 读取案例输入，读取实际提供的数据文件（CSV / JSON / 表格）。
- **禁止**根据标题或领域标签臆测数值。实际输入文件和原论文是事实依据。
- 若数据缺失、列缺失、空值、量级异常，在结果里**如实说明**，不得补造。

### 第 2 步：抽取数据与标注，写 chart_spec.json
从数据中抽取并写入 `chart_spec.json`，结构如下（字段名固定）：

```json
{
  "chart_type": "bar | line | scatter | box",
  "title": "图标题（简短）",
  "x_axis": { "label": "分组", "unit": "" },
  "y_axis": { "label": "表达量", "unit": "AU", "range": [0, 3] },
  "error_bar_type": "SD | SEM | CI",
  "n": 3,
  "series": [
    {
      "id": "ctrl", "label": "对照组", "source_ref": "数据表·列2",
      "data": [ { "x": "A", "y": 1.0, "yerr": 0.2, "source_ref": "数据表·第3行" } ]
    }
  ],
  "significance": [ { "between": ["A", "B"], "level": "*", "source_ref": "统计结果·t检验" } ],
  "sources": ["实际读取的数据文件路径"],
  "case_id": "从 case.json 取"
}
```

**抽取硬规则（决定"结果正确性"15 分）**：
- `chart_type` 只能取 `bar / line / scatter / box`。
- **图上每个 y 值和 yerr 必须与源数据逐字符一致**——门禁会在源数据里逐个查找，找不到就报 error（`2.35` 不能写成 `2.4`）。**先读源数据、再写 spec，不要凭印象填数。**
- 轴 `unit` 必须来自源数据/材料，量级不能写错。可选 `x_axis.range` / `y_axis.range` 指定刻度范围，**范围必须覆盖全部数据点（含误差线），否则报 error**（数据被裁在轴外是常见硬伤）。
- **图元与源数据双向可查**：门禁双向核验——正向查"图上每个值是否都在源数据里"，反向查"源数据里的数值是否都被画上"（漏画会告警）。
- 每个 `series` 和每个数据点必须填 `source_ref`（源数据定位：行号/列名），这是"源数据关联"评分依据。
- **有误差线就必须注明 `error_bar_type`（SD/SEM/CI）和样本量 `n`**——把 SD 当 SEM 是审稿常见硬伤。
- 每个 `series` 必须有 `label`，图例项数 = 系列数。
- 显著性标注 `between` 必须引用真实存在的 x 类别，`level` 用 `*`/`**`/`***`/`ns`，**不臆造显著性**。
- 不存在的数值、类别、单位一律不写入。

### 第 3 步：门禁校验（必须先过，再渲染）
```bash
python render_chart.py chart_spec.json --data /input --validate
```
门禁核对（有 error 时退出码非 0，**必须修 spec 重跑，不得渲染未通过的 spec**）：
- **图上每个 y 值、yerr 必须能在源数据里逐字符找到**（找不到 = 抄错/取整/编造 → error）；
- 每个系列必须有 `label`（图例项数 = 系列数，缺 label → error）；
- 无系列、图型非法 → error；
- 误差线未注明 SD/SEM/CI、缺样本量 n、轴单位不在材料里 → 告警。

### 第 4 步：确定性渲染（交给脚本，不要手写绘图代码）
```bash
python render_chart.py chart_spec.json --data /input --out-dir /app/output/<case_id>/
```
脚本确定性生成：`chart.svg`（可编辑源文件，文字 `svg.fonttype=none` 保留可编辑）、`chart.pdf`（字体嵌入 Type42）、`chart.png`（≥300dpi）、`provenance.json`（图元→源数据映射）、`result.json`（含门禁结果与导出检查）。

**为什么交给脚本**：裸 Agent 手写 matplotlib 极易画错轴单位、误差线方向、显著性位置、图例对应、中文方框。脚本把配色、图例、误差线、字体回退、图元溯源全部做成确定性映射，**改数据改 spec 重跑即可同步更新**。不要绕开脚本手写绘图代码。

### 第 5 步：校验导出件与如实汇报
读 `result.json`：
- `gate`：数值核验了几个、有没有错；
- `export_check`：PNG 是否 ≥300dpi、PDF 字体是否嵌入、SVG 文字是否可编辑；
- `warnings`：误差线含义、样本量、单位等需人工确认的项。
输出必须诚实：成功 / 部分成功 / 失败区分；部分成功写清哪些数据点、标注未确定。

## 3. 输出契约（result.json）

每个案例在 `/app/output/<case_id>/result.json` 返回结构化结果。**result.json 由脚本自动生成，不要手写。** 正式字段名以运行时 `case.json` 的 `output_contract` 为准；平台未提供时脚本默认采用以下字段（脚本会读取并合并 output_contract 要求的字段，缺失补 null，不编造）：

```json
{
  "case_id": "从 case.json 取",
  "status": "success | partial | failed",
  "summary": "一句话说明产出了什么",
  "chart_type": "bar | line | scatter | box",
  "outputs": {
    "editable_source": "chart.svg",
    "exports": ["chart.pdf", "chart.png"],
    "provenance": "provenance.json"
  },
  "sources": "实际读取的数据文件路径",
  "uncertainty": "未能确定或存疑之处",
  "change_record": "本次运行做了什么修改/取舍",
  "warnings": ["脚本返回的警告，逐条"]
}
```

## 4. 异常处理（可靠体验 10 分的关键）

| 异常情形 | 处理方式 |
|-|-|
| 数据文件缺失/无法读取 | `status=partial`，说明缺什么，不补造 |
| 数据列缺失、空值、量级异常 | 在 `warnings` 列出，能画则画、缺列的系列标注缺失，不猜值 |
| 图型不在支持范围（bar/line/scatter/box 之外） | 提示改用支持的类型，`status=failed` |
| 中文字体缺失 | 脚本告警；result.json 的 warnings 转述，说明 PDF/PNG 中文可能受影响，但 SVG 仍可编辑 |
| 渲染脚本报错 | 保留 `chart_spec.json`，`status=failed` 并写明错误 |
| 误差线含义不明 | 不臆测是 SD 还是 SEM，在 uncertainty 里说明 |

## 5. 硬约束（务必遵守）

- 交付物必须同时含**可编辑 SVG 源文件 + PDF/PNG 导出件**，不能只给位图。
- 不提交预制答案、不伪造数据中不存在的数值。
- 每个图元保留 `source_ref` 来源定位。
- 预算内（64 次模型请求 / 900 秒）尽早保存诚实的部分交付物，逐步改进。

## 6. 最小调用示例

输入 `chart_spec.json`（示意）：柱状图，两个系列（对照组/处理组），3 个类别，带误差线和显著性。完整示例见 `examples/demo_spec.json` 与 `examples/output/`。

```bash
python render_chart.py examples/demo_spec.json --out-dir output/
python render_chart.py examples/demo_spec.json --validate
```
