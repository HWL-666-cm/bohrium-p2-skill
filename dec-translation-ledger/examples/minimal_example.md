# 最小调用示例（EXAMPLE-NOT-A-OFFICIAL-CASE）

> 以下输入为人工合成样例，仅示意接口与流程，不是正式测试案例，也不代表正式案例结果。

## 输入

`examples/sample_input.json` 含 4 个段落与一个示意 `output_contract`。

## 调用

```bash
python3 scripts/ledger_build.py ingest  --input examples/sample_input.json --out /app/work/ledger.json
python3 scripts/ledger_build.py lock    --ledger /app/work/ledger.json --glossary /app/work/glossary.json
# 审核 glossary.json：为 LVP 概念填 target="低能见度程序"、forbidden=["低能见度流程"]、locked=true
python3 scripts/ledger_build.py lock    --ledger /app/work/ledger.json --glossary /app/work/glossary.json --verify
python3 scripts/ledger_build.py protect --ledger /app/work/ledger.json --slots /app/work/slots.json --masked /app/work/masked.json
```

## 示意输出（translations.json 片段）

```json
{"items": [
  {"pid": 2, "text": "低能见度程序（⟦S06⟧）在 ⟦S05⟧ 条件下未得到评估。",
   "locator": {"page": 1, "section": "1 Introduction"},
   "note": "保留否定 not；术语按 C01 锁定译名", "uncertain": false}
]}
```

## 回填与落盘

```bash
python3 scripts/ledger_build.py check --ledger /app/work/ledger.json --slots /app/work/slots.json \
  --glossary /app/work/glossary.json --translations /app/work/translations.json \
  --masked /app/work/masked.json --out /app/work/audit.json
python3 scripts/ledger_build.py emit --case-json examples/sample_input.json \
  --ledger /app/work/ledger.json --slots /app/work/slots.json --glossary /app/work/glossary.json \
  --translations /app/work/translations.json --audit /app/work/audit.json --out-dir /app/output
```

`emit` 后 `bilingual.md` 中 pid 2 的译文为：
「低能见度程序（LVP）在 (Chen et al., 2019) 条件下未得到评估。」
数字、单位、引用均由 `slots.json` 原样回填，译者未手抄。
