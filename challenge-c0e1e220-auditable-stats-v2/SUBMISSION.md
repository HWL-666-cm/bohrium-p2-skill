# 作品说明：可复核统计分析与结果解读 Skill（改进版）

## 好任务

科研人员拿到的数据通常带缺失、异常、重复、整数类别码与多种文件形态（CSV/JSON/SQLite）。真正的难点不是算出数字，而是让数字站得住：方法是否匹配分布与设计、前提是否检验、效应量与置信区间是否绑定结论、多重比较是否校正、换一台没有 scipy 的机器能否跑出同一组数字、每一类质量问题有没有证据索引。本作品把这些要求做成可复跑的最小工作流。

## 好作品

单个纯标准库入口 `scripts/stats_engine_v2.py` + `scripts/audit_ext.py`，按真实输入生成完整可复核产物：

1. **全数据集覆盖**：不再只取最大表；对每张输入表（含 SQLite 内多表）独立输出清洗表、列画像、描述统计、推断统计与图表，并做 `PRAGMA table_info` 数据库字段审计。
2. **纯标准库推断统计**：没有 scipy/numpy/pandas 时仍给出 Welch t、Levene F、单因素 ANOVA F、Kruskal–Wallis H、Mann–Whitney U、Pearson/Spearman t、D'Agostino–Pearson K²、t 区间与 4000 次 bootstrap；`method.backend` 如实标注，杜绝空 p 值。
3. **分组与前提驱动**：显式提示 → 低基数分类列 → 小基数整数码（如 Wine `class` 1/2/3）自动识别为分组因子；先正态性/方差齐性检验再决定参数或非参数方法，理由落盘。
4. **结论与证据绑定**：每项检验附 `interpretation`（前提证据、方向、效应量分级、95% CI、Holm 与 BH-FDR 校正后显著性、中文解读句与禁忌）；`rubric_coverage` 对题目要求的七类情形逐项给出证据字段。
5. **图表与解释器同源**：由真实分位数与 IQR 离群点生成可编辑 SVG 箱体图，并记录图表选择依据；`analysis_summary.md` 与 `result.json` 同源导出。
6. **契约不留 null、确定性可复跑**：全树 `no_null` 清洗，未知项显式 `not_reported` / `not_applicable`，异常诚实降级 `partial`；输入发现排除生成产物，固定种子两次运行字节一致。

## 好效果

合成自测（17 项，覆盖多数据集、SQLite、缺失/异常/重复、七类情形、无 null、图表渲染、字节级确定性）全部通过。另在本地 UCI Iris(150) 与 Wine(178) 快照上验证：分组识别为 `species` / `class`，ANOVA 与 η² 数值可复算（如 Iris sepal_length p≈1.67e-31，η²≈0.619），且全程不依赖第三方统计包。

与上版相比，修复的是可客观定位的缺口：无 scipy 环境下 ANOVA/Levene/相关 p 值为空、仅分析单表、图表选择项无实证、七类情形无证据索引、契约字段可能出现 null。正式案例增益以平台在相同固定案例下的基础 Agent / Skill Agent 对照为准，本说明不预设评测分数。
