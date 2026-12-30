# 七类情形证据口径

题面要求成果至少覆盖七类具体情形。`result.json.rubric_coverage` 逐项给出 `covered`、`evidence` 与 `fields`：

| 类别 | 证据来源 | 处置原则 |
|---|---|---|
| 缺失值 | `dataset_profiles[].columns[].n_missing` / `missing_fraction` | 保留为空，不插补、不当 0 |
| 异常值 | `iqr_fence_low/high`、`n_iqr_outliers`、`cleaned_table*.csv` 的 `_iqr_outlier_flags` | 只标记不删除 |
| 重复记录 | `duplicate_rows.n` 与 `examples[].row_index / first_seen` | 只标记不擅自合并 |
| 统计假设 | `normality`、`variance_homogeneity`、`multiple_comparison_control` | 先检验再选方法 |
| 图表选择 | `charts[]` 与 `figures/*.svg` | 按数值列与分位数生成，附选择理由 |
| 代码运行 | `method`、`sources`、`provenance.json` | 固定种子，输入 SHA-256 可核 |
| 数据库字段 | `database_field_audit[].tables[].columns[]` | 声明类型、缺失、唯一值、单位提示 |

若某类在本案例输入中不存在（如无 SQLite 文件），`covered=false` 且 `status` 降为 `partial`，不得伪称已覆盖。
