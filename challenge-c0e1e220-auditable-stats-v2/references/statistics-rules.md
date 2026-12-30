# 方法决策树与报告禁忌

## 决策树

1. 先列画像：dtype、缺失率、IQR 异常、整行重复、唯一值数。
2. 分组因子：`case.json.group_column` → 2..12 水平非 ID 分类列 → 2..8 水平整数码列；无合适因子则不强行分组。
3. 前提检验：Shapiro–Wilk（scipy）或 D'Agostino–Pearson K²（stdlib, n≥20）+ 偏度/峰度；Levene 中位数中心 F 检验。
4. 两组：Welch t（默认，不假设等方差）+ Cohen's d / Hedges' g + t 区间与 bootstrap；同时给 Mann–Whitney U 与秩二列相关。
5. 三组及以上：单因素 ANOVA F + η²/ε² + Kruskal–Wallis H；前提违背以非参数结论为准。
6. 两连续变量：Pearson r + Fisher/t 区间 + Spearman ρ；单调非线性或离群优先 Spearman。
7. 全族检验：Holm 与 Benjamini–Hochberg FDR 校正，校正前后结论并列。

## 报告禁忌

- 不写「证明有效」「显著即重要」；写「在 α=0.05 下拒绝原假设，效应量 d=…（95% CI […]），提示存在…差异」。
- 不把 `p ≥ 0.05` 当作正态性证明，不把缺失填 0，不静默删异常或重复。
- 不把分组列自身当作待检验数值列（会产生 η²=1 的平凡结果）。
- 不依据题面领域标签补造测量值；字段单位不明时保留原值并列入 `uncertainty`。
