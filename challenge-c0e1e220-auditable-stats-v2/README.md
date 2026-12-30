# auditable-statistics-interpreter

可复核统计分析与结果解读 Skill：全数据集覆盖 + 纯标准库推断统计 + 七类情形证据索引 + 数据驱动 SVG 图表。

## 结构

```
SKILL.md                          Skill 本体（失败—对策、强制流程、异常矩阵）
SUBMISSION.md                     好任务 / 好作品 / 好效果
GITHUB_URL.txt                    公开链接
scripts/stats_engine_v2.py        主入口：载入/画像/推断/校正/导出
scripts/audit_ext.py              解读、图表、校正、七类覆盖、SQLite 字段审计
scripts/run_selftest.py           17 项合成自测
references/statistics-rules.md    方法决策树与报告禁忌
references/seven_categories.md    七类情形证据口径
references/interpretation_guide.md 结论表述与不确定性边界
examples/demo_case.json           合成输入
examples/minimal_example.md       最小调用示例（非正式案例）
tests/selftest_cases.json         自测覆盖清单
```

## 快速运行

```bash
python3 scripts/run_selftest.py
python3 scripts/stats_engine_v2.py --case examples/demo_case.json --input-dir examples --out /tmp/stats_out
```

## 限制

不做实验设计、样本量估算或论文写作；缺失与异常只标记不删除、不插补；不依据领域标签补造数据。
