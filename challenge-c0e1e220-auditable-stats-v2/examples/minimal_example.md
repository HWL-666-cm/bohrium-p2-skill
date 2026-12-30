# 最小调用示例（EXAMPLE-NOT-A-OFFICIAL-CASE）

> 输入为合成样例，仅示意接口与流程，不是正式测试案例。

## 输入

`examples/demo_case.json` 定义 `case_id`、`output_contract` 与单位字典；同目录可放 `demo_data.csv` 等真实数据文件。

## 调用

```bash
python3 scripts/stats_engine_v2.py \
  --case examples/demo_case.json --input-dir examples --out /tmp/stats_out --seed 20261202
```

## 输出（示意）

- `result.json`：含 `case_id`、`status`、`rubric_coverage`（七类情形）、`analysis.per_dataset[]`（每张表的描述/推断/解读）、`multiple_comparison_control`、`charts`、`database_field_audit`、`sources`、`method`，无 `null`。
- `cleaned_table_<tag>.csv`：缺失留空、IQR 异常 appended flag。
- `descriptive_statistics_<tag>.json`：每列中心、离散、分位数、t 与 bootstrap 区间。
- `figures/<tag>_<col>_box.svg`：由真实分位数与离群点生成的可编辑箱体图。
- `provenance.json`、`analysis_summary.md`：来源哈希、种子、中文可复核报告。
