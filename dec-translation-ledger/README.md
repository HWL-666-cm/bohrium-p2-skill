# paragraph-ledger-translation

科研文献段落级双语对照 Skill：段落账本 + 不变量槽位保护 + 术语锁定回归。

## 结构

```
SKILL.md                         Skill 本体（frontmatter + 六步流程 + 异常矩阵）
SUBMISSION.md                    好任务 / 好作品 / 好效果
GITHUB_URL.txt                   公开作品链接
requirements.txt                 依赖说明
scripts/ledger_build.py          单一入口：ingest / protect / lock / check / emit
scripts/run_selftest.py          合成样例自测（6 项）
references/failure_matrix.md     失败—对策与评分映射
references/invariant_spec.md     槽位类型与回填口径
references/output_contract.md    结果字段与降级规则
examples/minimal_example.md      最小调用示例（合成件，非正式案例结果）
examples/sample_input.json       合成输入
tests/selftest_cases.json        自测覆盖清单
```

## 快速运行

```bash
python3 scripts/run_selftest.py
python3 scripts/ledger_build.py ingest  --input examples/sample_input.json --out /tmp/ledger.json
python3 scripts/ledger_build.py lock    --ledger /tmp/ledger.json --glossary /tmp/glossary.json
python3 scripts/ledger_build.py protect --ledger /tmp/ledger.json --slots /tmp/slots.json --masked /tmp/masked.json
# Agent 逐段翻译 masked.json → translations.json（保留 ⟦Snn⟧）
python3 scripts/ledger_build.py check   --ledger /tmp/ledger.json --slots /tmp/slots.json \
  --glossary /tmp/glossary.json --translations /tmp/translations.json --masked /tmp/masked.json \
  --out /tmp/audit.json
python3 scripts/ledger_build.py emit    --case-json examples/sample_input.json \
  --ledger /tmp/ledger.json --slots /tmp/slots.json --glossary /tmp/glossary.json \
  --translations /tmp/translations.json --audit /tmp/audit.json --out-dir /tmp/output
```

## 限制

脚本不生成译文、不判文采、不做 OCR；扫描页与图片公式只标记不臆测。术语译名需 Agent 审核后锁定。
