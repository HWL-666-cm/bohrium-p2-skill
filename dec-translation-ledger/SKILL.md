---
name: paragraph-ledger-translation
description: >-
  面向科研论文的可核验双语对照翻译 Skill。当 Agent 需要把英文或中文科研文献按段落译成
  对照文本、并保证术语一致、段落齐全、数字单位引用与否定限定不走样时使用。采用「段落账本 +
  不变量槽位保护 + 术语锁定回归」：先建稳定 pid 账本，再把数字/单位/引用/图表编号/缩写抽成
  ⟦Snn⟧ 占位符，译者只译散文，最后用脚本原样回填；逐段核验术语漂移、漏段、槽位与语气守恒。
  仅做文献双语对照与译文核验，不做论文写作、摘要改写或图表复刻。
---

# 段落账本式文献翻译（Ledger-Guarded Translation）

## 适用场景与边界

**用**：把真实论文或明确段落区间译成双语对照，要求术语统一、段号一一对应、数字/单位/公式号/引用标记可回原文复核。

**不用**：单句查词、只写摘要、润色改写、文献综述、图表重绘。

**脚本不做什么**：不判断译文是否地道、不调用机器翻译、不代替领域术语定名。脚本负责「锁、遮、查、回填」，Agent 负责「定术语、译散文、写依据」。

## 失败—对策表（对应评分四问）

| 基础 Agent 的典型失败 | 后果 | 本 Skill 的硬对策 | 命中评分点 |
|---|---|---|---|
| 同一术语在标题/摘要/正文/图注换了三种译法 | 术语一致性低 | `glossary.json` 先锁定 `target` + `forbidden`，`check` 逐段判 `term_missing` / `forbidden_term`；首次出现必须写出中文全名 | 术语稳、质量增益 |
| 跨页、双栏、跨章节漏段或段号错位 | 段落完整率低 | `ingest` 按页码+栏号+纵坐标重建阅读顺序，分配全局 `pid`，`check` 做 `missing` / `orphan` 双向覆盖 | 段落全、任务完成度 |
| 数字写成中文、单位被吞、引用年份消失、不等号写反 | 事实准确率低 | `protect` 把所有数值/单位/引用/图表编号/缩写抽成 `⟦Snn⟧`；**译者看不到也抄不到这些字面量**，`emit` 原样回填 | 关系准、结果正确性 |
| 把 `not` / `may` / `under ... conditions` 译丢或升级为确定 | 科学语义走样 | `protect` 记录每段 `negation` / `hedge` 计数，`check` 检 `negation_dropped` / `hedge_weakened` | 关系准 |
| 译文无法指回原文、误译含混带过 | 可核验性低 | 每段 `translator` 必填 `locator`（页码/章节）与 `note`（译法依据）；拿不准的标 `【待核】` 并进 `uncertainties` | 可核验性 |

## 六步执行（顺序不可跳）

全部命令使用同一入口 `scripts/ledger_build.py`（Python 3.10+，仅标准库；PDF 可选 PyMuPDF 或 pdfplumber）。工作目录 `/app/work`，最终产物 `/app/output`。

### 0. 先读输入、先落骨架

读 `/input/case.json` 与 `task.md`，确认：语言方向、翻译范围（全文还是指定段）、`output_contract` 全部字段名、`case_id`。
**立刻在 `/app/output/result.json` 写入只含契约键的骨架**（字符串用 `"not_reported"`、数组用 `[]`、对象用 `{}`，绝不写 `null`），随后逐步补全。

### 1. 建段落账本

```bash
python3 /skills/weekly-skill/scripts/ledger_build.py ingest \
  --input <原文.pdf|txt|md|json> --out /app/work/ledger.json --case-id <case_id> [--scope 3,4,5]
```

检查 `ledger.json` 的 `issues`：双栏检测、页眉剔除、疑似续段、低文本页。若 `kind` 判错（如正文误判标题），直接改 `ledger.json` 对应段的 `kind` 再继续。
**文字层缺失时不得编造正文**：记录 `low_text_page` / `no_pdf_text_layer`，把可译段落标 `partial` 并说明缺页。

### 2. 建并锁定术语表（翻译之前完成）

```bash
python3 /skills/weekly-skill/scripts/ledger_build.py lock \
  --ledger /app/work/ledger.json --glossary /app/work/glossary.json
```

逐条审核候选：填 `target`（中文/英文译名）、填 `forbidden`（常见错译）、`locked=true`。同形异义必须拆成不同 `concept_id`；文献题名/作者/期刊/软件名不译。
锁定后执行回归校验：

```bash
python3 /skills/weekly-skill/scripts/ledger_build.py lock \
  --ledger /app/work/ledger.json --glossary /app/work/glossary.json --verify
```

`locked=true` 但 `target` 为空、缺 `forbidden`、或不同概念共用同一译名都会报错。**术语未锁不得开译**；若确实定不了，保持 `locked=false` 并在 `limitations` 写明。

### 3. 抽不变量槽位

```bash
python3 /skills/weekly-skill/scripts/ledger_build.py protect \
  --ledger /app/work/ledger.json --slots /app/work/slots.json --masked /app/work/masked.json
```

`masked.json` 中每段 `masked_text` 含 `⟦S01⟧` 等占位符；`slots.json` 保存每个占位符对应的**精确原文**。
**铁律：译文里只能保留占位符，绝不手抄数字、单位、引用、公式号、图表号、缩写。**

### 4. 逐段翻译（只译散文）

按 `masked.json` 的 `pid` 顺序，把 `masked_text` 译成目标语言，写入 `/app/work/translations.json`：

```json
{"items": [
  {"pid": 3, "text": "⟦S07⟧ 显示平均延误增加了 ⟦S10⟧，这些结果提示……",
   "locator": {"page": 2, "section": "2 Results"},
   "note": "保留 suggest 的推测语气；术语按 C01 锁定译名",
   "uncertain": false}
]}
```

规则：
- 每个 `pid` 一条，占位符原样保留、不增不减不重排错段。
- 首次出现锁定术语必须写出 `target` 全名，后文可用已定义缩写。
- 否定（`not/no/without/cannot`）与限定（`may/suggest/likely/under ... conditions`）必须保留，不得升级为确定。
- 译不准处写 `【待核】` 并置 `uncertain=true`；**不允许留空或跳段**。
- `kind=meta|reference|formula|fragment` 不译，不进入 `translations.json`。

### 5. 核验与修订（≤2 轮）

```bash
python3 /skills/weekly-skill/scripts/ledger_build.py check \
  --ledger /app/work/ledger.json --slots /app/work/slots.json \
  --glossary /app/work/glossary.json --translations /app/work/translations.json \
  --masked /app/work/masked.json --out /app/work/audit.json
```

`verdict=pass` 才继续；`needs_revision` 按 `issues` 逐条修 `translations.json` 或 `glossary.json` 后重跑，最多 2 轮。仍有 `error` 时不得声称完成，必须走 `partial` 并写清未修项。

### 6. 回填并落最终产物

```bash
python3 /skills/weekly-skill/scripts/ledger_build.py emit \
  --case-json /input/case.json --ledger /app/work/ledger.json \
  --slots /app/work/slots.json --glossary /app/work/glossary.json \
  --translations /app/work/translations.json --audit /app/work/audit.json \
  --out-dir /app/output --rounds 2
```

`emit` 用 `slots.json` 把占位符**原样回填**进译文，并从同一账本导出 `result.json`、`bilingual.md`、`glossary.csv`、`change_log.json`。
`result.json` 含 `case_id`、`status`、`translation`、`glossary`、`audit_report`、`source_map`、`task_coverage`、`uncertainties`、`limitations`、`change_log`，并补齐 `output_contract` 的全部键，无 `null`。

## 异常矩阵

| 情形 | 处置 |
|---|---|
| 无文字层 / 扫描页 | 记 `no_pdf_text_layer` 或 `low_text_page`，不编造；输出 `partial` 并列出页码，不假称已译 |
| 双栏阅读顺序错 | 依据 `ledger.json` 的 `page`/`column`/`y0` 手工调整段序后再 `protect` |
| 跨页断段 | `continued_from` 提示合并；合并后重跑 `ingest`/`protect` 保持 pid 同步 |
| 表格/公式为图片 | `fragment`/`formula` 不译，记入 `limitations`，不臆测内容 |
| 术语定名有争议 | 保持 `locked=false`，`status=partial`，写进 `limitations`；不临时换译名 |
| 只要求译指定区间 | `ingest --scope`，`check` 只核范围内段，未译段在 `limitations` 说明 |
| 输入语言混杂 | 逐段判断并按原语言保留专名，不统一强译 |
| 契约字段补不出 | 填 `"not_reported"` 并降 `status=partial`，绝不 `null`、绝不编造实测分数 |

## 预算账（平台硬约束）

64 次模型请求 / 900 秒 / 单次响应 16384 token（含推理）。全部脚本走本地 Python，不占模型请求。
建议分配：输入与账本审阅 4 次、术语审核 3 次、逐段翻译 32–40 次（按段分批）、核验修订 ≤6 次、结果复核 3 次。
长文超出预算时按 `ingest --scope` 优先覆盖标题/摘要/结论/图注 + 正文前段，明确 `partial` 与未译范围，不允许静默截断。

## 最小调用示例

见 `examples/minimal_example.md`（输入为合成样例，输出标注 `EXAMPLE-NOT-A-OFFICIAL-CASE`）。

## 交付自查

- [ ] `SKILL.md` frontmatter 合法，入口脚本路径与 `requirements.txt` 一致
- [ ] `python3 scripts/run_selftest.py` 6/6 PASS
- [ ] 术语表先锁后译，`lock --verify` 通过
- [ ] `translations.json` 占位符与 `slots.json` 一一对应，`check` verdict=`pass` 或已诚实降级
- [ ] `result.json` 含 `case_id` 与 `output_contract` 全字段、无 `null`、`status` 与 `audit_report` 一致
- [ ] `bilingual.md` 与 `result.json` 同源，中文无缺字乱码
- [ ] 提交包仅文本类文件，无凭证/API Key，无预制正式案例答案
