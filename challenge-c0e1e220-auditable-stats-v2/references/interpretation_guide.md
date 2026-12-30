# 结论表述与不确定性边界

每条 `interpretation` 包含：`method`（检验名与 backend）、`assumption_evidence`（Shapiro/K² 与 Levene 的 p 值）、`p_value`、`significance`、`effect_name`、`effect_value`、`effect_magnitude`、`direction`、`ci95`、`p_holm`、`p_bh_fdr`、`significant_after_holm`、`significant_after_bh_fdr`、`interpretation_zh`、`caveats`。

## 效应量分级

- Cohen's d / Hedges' g：|d| < 0.2 negligible，< 0.5 small，< 0.8 medium，≥ 0.8 large。
- η² / ε²：0.01 / 0.06 / 0.14 为 small / medium / large 阈值。
- 相关系数与 Cramér's V：0.1 / 0.3 / 0.5 为 small / medium / large 阈值。

## 表述模板

「对 `value` 按 `group` 采用 `one_way_anova`；前提检查 Shapiro p=…、Levene p=…。p=…，在 α=0.05 下拒绝原假设；效应量 η²=…（medium），95% 置信区间 …。Holm p=…、BH-FDR p=…，校正后仍显著。统计显著不等于实际重要；需结合测量单位、样本量与多重比较校正后结论判断，不表述为「证明有效」。」

## 必须列入 uncertainty / limitations

- 高缺失率、IQR 异常或重复行未删除的影响范围；
- 单位或字段字典缺失；
- 小样本（n<20）时矩法正态性检验不可靠，优先非参数；
- SQLite 只读失败或表为空；
- 无某类输入导致七类覆盖中该项为 false。
