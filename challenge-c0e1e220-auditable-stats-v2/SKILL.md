---
name: auditable-statistics-interpreter
description: >-
  面向真实科研数据的可复核统计分析与结果解读 Skill。用于对 CSV/TSV/JSON/JSONL/XLSX/SQLite
  数据做清洗留痕、列画像、前提检验、组间与相关推断、效应量与置信区间、多重比较校正、图表选择
  和中文结论解读；在缺少 scipy/numpy/pandas 的纯标准库环境下仍输出完整、可复算的推断统计。
  适用于描述统计、推断统计、效应量、置信区间与结果解释；不做实验设计、样本量估算或论文写作。
---

# 可复核统计分析与结果解读（全数据集 · 纯标准库可用）

## 为什么基础 Agent 与常规统计脚本会失分

| 典型失败 | 后果 | 本 Skill 对策 | 对应评分 |
|---|---|---|---|
| 依赖 scipy，容器无包时 ANOVA / Levene / 相关 p 值全空 | 推断统计缺失、结果正确性低 | 全套纯标准库实现：Welch t、Levene F、单因素 ANOVA F、Kruskal–Wallis H、Mann–Whitney U、Pearson/Spearman t、D'Agostino–Pearson K²、bootstrap/t 区间 | 结果正确性 15 |
| 只分析最大的一张表，忽略其余数据集与 SQLite 表 | 多案例覆盖不全 | 对 `/input` 中每张表独立产出清洗表、描述统计、推断统计与图表 | 任务完成度 15、完整性 5 |
| 分组列靠猜，三组数据套两样本 t，整数类别码当连续变量 | 方法误用 | `detect_group_column`：显式提示 → 低基数分类列 → 小基数整数码；先 Shapiro/D'Agostino + Levene 再选 Welch / ANOVA / Kruskal–Wallis，并把选择理由落盘 | 结果正确性 15、创新增益 |
| 只报 p 值、不报效应量与区间，或写「证明有效」 | 解读质量低 | 每项检验绑定 `interpretation` 对象：方法、前提证据、方向、效应量分级、95% CI、多重比较校正后结论、中文可读句与三条禁忌 | 结果解释、质量增益 |
| 缺失当 0、异常静默删、重复不报告 | 数据口径失真 | 全列 `n_missing` / `missing_fraction`、IQR 1.5× 栅栏、整行哈希重复；**只标记不删除、不插补**，变更写 `change_records` | 七类情形之三 |
| 无图表或图表与数据脱节 | 图表选择项失分 | 按数值列与 n 自动选箱体图，从真实分位数/IQR 离群点生成可编辑 SVG，写入 `figures/` 并记录选择依据 | 图表选择 |
| 契约字段填 `null`、状态虚报 `completed` | 完整性/可靠性扣分 | 全树 `no_null` 清洗，未知字段显式 `not_reported` / `not_applicable`；有加载失败或缺失证据时诚实 `partial` | 完整性 5、可靠体验 |

## 强制流程（不交预制答案，全部从真实输入计算）

### 0. 读契约与输入

先读 `/input/case.json` 与 `task.md`，确认 `case_id`（或 `id`/`caseId`）、`output_contract` 全部字段名、变量字典/单位/分组字段。立刻在 `/app/output/result.json` 落一份无 `null` 的骨架，再增量补全。

### 1. 一键运行确定性引擎

```bash
python3 /skills/weekly-skill/scripts/stats_engine_v2.py \
  --case /input/case.json --input-dir /input --out /app/output --seed 20261202
```

引擎自动完成：
- 载入 CSV/TSV/JSON/JSONL/XLSX/SQLite（SQLite 只读 URI，枚举全部表并做 `PRAGMA table_info` 字段审计）；
- 逐列画像（dtype、缺失、唯一值、均值/SD/中位数/四分位/IQR 栅栏与异常点、整行重复）；
- 每张表独立清洗留痕（`cleaned_table_<tag>.csv`，缺失留空、异常 appended flag，不删不改）；
- 分组因子识别 → 前提检验 → 推断统计 → 效应量 + 95% CI（t 区间 + 4000 次 bootstrap）；
- 全族检验的 Holm 与 Benjamini–Hochberg FDR 校正；
- 真实分位数驱动的 SVG 箱体图（`figures/*_box.svg`）；
- `result.json`、`provenance.json`、`descriptive_statistics_*.json`、`analysis_summary.md`。

### 2. 按七类情形逐项复核

`result.json` 的 `rubric_coverage` 给出七类证据索引，逐项确认：

1. **缺失值**：`dataset_profiles[].columns[].n_missing`、`missing_fraction`，无插补；
2. **异常值**：`iqr_fence_low/high`、`n_iqr_outliers`，只标记；
3. **重复记录**：`duplicate_rows.n` 与首次行号，只标记；
4. **统计假设**：`normality`（Shapiro 或 D'Agostino–Pearson K²）、`variance_homogeneity`（Levene F）、`multiple_comparison_control`；
5. **图表选择**：`charts[].chart_type` / `reason` / `svg_file`；
6. **代码运行**：`method`（引擎、种子、α、backend）、`sources`（每个输入 SHA-256）、`provenance.json`；
7. **数据库字段**：`database_field_audit`（表名、声明类型、缺失、唯一值、单位提示）。

### 3. 复核结论表述

`analysis_summary.md` 由 `result.json` 同源生成，逐数据集给出前提证据、方法理由、效应量方向与分级、置信区间、多重比较校正后结论。人工/Agent 复核时禁止把 `p < 0.05` 写成「证明有效」，必须区分统计显著与实际意义，并写明样本量与前提限制。

## 方法与口径要点

| 设计 | 判断结构 | 替代/边界 |
|---|---|---|
| 两组独立 | Welch t（不假设等方差）+ Mann–Whitney U | 报告 Cohen's d / Hedges' g 与 95% CI |
| 三组及以上 | 单因素 ANOVA F + η²/ε² + Kruskal–Wallis H | 前提违背时以非参数结论为准 |
| 两连续变量 | Pearson r + Fisher/t 区间 + Spearman ρ | 单调非线性或离群优先 Spearman |
| 正态性 | Shapiro–Wilk（scipy）或 D'Agostino–Pearson K²（stdlib, n≥20） | 不以「p≥0.05」单独证明正态；结合偏度/峰度 |
| 方差齐性 | Levene（中位数中心，F 检验） | 不齐时 Welch / 非参数 |
| 多重比较 | 全族 Holm + BH FDR | 校正前后结论并列 |

## 异常矩阵

| 情况 | 处置 |
|---|---|
| 样本量 < 2 或组内方差为 0 | 标 `insufficient_n` / 零方差，不出伪 p 值 |
| scipy/numpy/pandas 缺失 | 纯标准库分支输出完整推断统计，`method.backend` 标明 `stdlib_fallback`，绝不返回空 p 值 |
| 缺失率 > 30% | 报告缺失模式与影响范围，不插补、不据此下结论 |
| 字段单位不明 | 保留原始单位，`database_field_audit[].unit_hint` 标 `not_reported`，列入 `uncertainty` |
| SQLite 只读失败或空表 | 记 `partial_read_error` 与过程，尝试其他数据源，不编造表内容 |
| 输入目录混入输出文件 | `discover_inputs` 排除输出目录与生成文件前缀，保证两次运行字节一致 |
| 超时或预算接近上限 | 先写合法 `result.json` 与 `provenance.json`，再增量改进 |

## 预算账

64 模型请求 / 900 秒 / 16384 token 每响应。引擎为本地 Python，不占模型额度。建议：契约与字典审阅 4 次、运行与首轮复核 6 次、异常/前提解释 10 次、最终核对 4 次；其余留作增量修正。

## 最小示例与自查

见 `examples/minimal_example.md`（合成件，标注 `EXAMPLE-NOT-A-OFFICIAL-CASE`）。

- [ ] `python3 scripts/run_selftest.py` 17/17 PASS（含多表、SQLite、缺失/异常/重复、无 null、确定性）
- [ ] `result.json` 含 `case_id` 与 `output_contract` 全字段、无 `null`
- [ ] 每张输入表都有描述统计与推断结论，`rubric_coverage` 七类齐全
- [ ] 所有 `interpretation.p_value` 为数值或明确 `not_reported`，`p_holm`/`p_bh_fdr` 已填
- [ ] `figures/*.svg` 与 `charts[]` 一一对应，数值来自真实分位数
- [ ] 提交包仅文本类文件、无凭证、无正式案例答案
