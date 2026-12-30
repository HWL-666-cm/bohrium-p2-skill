# 结果字段与降级规则

## result.json 顶层字段

| 字段 | 内容 | 缺省（不得为 null） |
|---|---|---|
| `case_id` | 从 `/input/case.json` 回填 | `"unknown"` |
| `status` | `ok` / `partial` / `failed` | 由 `audit` 与 `limitations` 推导 |
| `translation` | 逐段 `{pid, source, target, kind, source_locator, translation_note, uncertain}` | `[]` |
| `glossary` | 术语概念列表 | `[]` |
| `audit_report` | `verdict`、`counts`、`coverage`、`issues` | 对象 |
| `source_map` | 账本路径、抽取方式、槽位回执 | 对象 |
| `task_coverage` | 段落与术语覆盖统计 | 对象 |
| `uncertainties` | 待人工确认译法 | `[{"pid":0,"type":"none",...}]` |
| `limitations` | 未译范围、扫描页、未锁术语 | `["none"]` |
| `change_log` | 修订轮次与状态 | `[]` |

若 `case.json` 的 `output_contract` 还有额外字段，`emit` 自动按类型补 `"not_reported"` / `[]` / `{}` / `false` / `0`，最后做一次全树 no-null 清洗。

## status 判定

- `ok`：`check` verdict=`pass`，无未锁术语，无扫描页/文字层问题。
- `partial`：存在 warning 或 error、未锁术语、局部范围翻译、低文本页；必须在 `limitations` 写明缺什么、可人工接管位置。
- `failed`：原文完全不可读（`no_pdf_text_layer`）且无任何可译段落。

## 禁止事项

- 不写 `null`，不把无法判断写成事实。
- 不在 `SUBMISSION.md` 或任何提交文件写账号凭证、API Key。
- 不提交二进制文档（pdf/docx/pptx）；Skill 资源限 50 个 UTF-8 文本文件、单文件 500KB、总计 2MB。
