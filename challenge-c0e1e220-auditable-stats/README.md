# scientific-statistics-auditable

面向 `challenge-c0e1e220`（统计分析与结果解读）的可复核科研统计分析 Skill。

## 结构

- `SKILL.md`：五步强制流程、方法选择决策树、异常处理矩阵、交付清单
- `scripts/stats_engine.py`：纯文本确定性统计引擎（CSV/TSV/JSON/JSONL/SQLite/XLSX 读取、列画像、清洗留痕、描述统计、正态性/方差齐性、Welch/Student t、Mann–Whitney U、ANOVA/Kruskal–Wallis、Pearson/Spearman、卡方、效应量、95% CI、Holm/BH 多重校正）
- `references/statistics-rules.md`：口径与方法速查
- `examples/demo_case.json`：示意输入（非真实案例）
- `SUBMISSION.md`：好任务 / 好作品 / 好效果

## 运行

```bash
python3 scripts/stats_engine.py --case /input/case.json --input-dir /input --out /app/output --seed 20261202
```

输出 `result.json`（动态填充 `output_contract` 全部字段与 `case_id`）、`provenance.json`、`descriptive_statistics.json`、`cleaned_table.csv`、`analysis_summary.md`。

## 依赖

优先使用 numpy/scipy/pandas；缺失时纯标准库回退仍可完成描述统计与 t/F/卡方近似检验，并在 `method` 中如实标注。
