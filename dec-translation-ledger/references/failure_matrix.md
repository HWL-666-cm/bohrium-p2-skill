# 失败—对策与评分映射

| 评分关注 | 基础 Agent 常见失败 | 本 Skill 对策 | 可机器验证的证据 |
|---|---|---|---|
| 任务完成度 15 | 只给大意或改写，非逐段对照 | `ledger.json` 全段 `pid` + `translations.json` 逐段对应 | `task_coverage.translated_pids / requested_pids` |
| 结果正确性 15 | 数字/单位/引用/否定/限定走样 | `protect` 遮罩 + `emit` 原样回填 + `check` 否定/限定计数 | `slot_receipts`、`audit_report.issues` |
| 结果完整性 5 | 漏图表题注、表头、术语表 | `kind` 区分正文/标题/题注，范围内全覆盖 | `coverage.missing / orphan` |
| 结果可核验性 5 | 段译文不能指回原文、无译法依据 | 每段 `locator` + `note`，`source_map` 记录账本与槽位 | `translation[].source_locator`、`translation_note` |
| 质量增益 15 | 术语一致性低 | `lock --verify` + `term_missing` / `forbidden_term` 硬判 | `glossary.csv`、`audit_report` |
| 效率增益 5 | 反复查术语、手工对齐排版 | 一次账本导出 `bilingual.md` 与 `glossary.csv` | 同源导出文件 |
| 可靠体验 10 | 扫描件/双栏/残页导致崩溃或臆造 | `low_text_page` / `no_pdf_text_layer` → `partial` | `limitations`、`status` |
| 生态贡献 10 | 换学科不可复用 | 纯标准库脚本 + 术语表 schema + 自测 | `run_selftest.py`、`examples/` |

## 不做什么（避免无效加权）

- 不堆「自检门禁」替代真实译文；脚本只判可判定项。
- 不预置正式案例答案、不编造基准分数或对照结果。
- 不对 `meta` / `reference` / `formula` / `fragment` 擅自翻译或补图。
