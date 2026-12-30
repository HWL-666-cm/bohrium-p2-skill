#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Synthetic self-tests for the paragraph-ledger translation pipeline.

Never uses official contest cases. Run: python3 scripts/run_selftest.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "scripts" / "ledger_build.py"

SAMPLE = {
    "case_id": "SYNTHETIC-EXAMPLE-01",
    "output_contract": {
        "case_id": "string", "status": "string", "translation": "array",
        "glossary": "array", "audit_report": "object", "source_map": "object",
        "task_coverage": "object", "uncertainties": "array", "limitations": "array",
        "change_log": "array", "extra_field": "string",
    },
    "paragraphs": [
        {"page": 1, "section": "1 Introduction", "kind": "heading",
         "text": "1 Introduction"},
        {"page": 1, "section": "1 Introduction", "kind": "para",
         "text": "The low-visibility procedure (LVP) was not evaluated under heavy rain (Chen et al., 2019). "
                 "Visibility remained below 800 m in 12 of 40 trials."},
        {"page": 2, "section": "2 Results", "kind": "para",
         "text": "Figure 2 shows that the mean delay increased by +12 min (SD 3.4) relative to [3]. "
                 "These results suggest a possible interaction with runway occupancy."},
        {"page": 2, "section": "2 Results", "kind": "caption",
         "text": "Table 1. Summary of LVP trials."},
    ],
}


def run(*args: str) -> str:
    r = subprocess.run([sys.executable, str(PIPE), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"pipeline failed: {args}\n{r.stdout}\n{r.stderr}")
    return r.stdout.strip()


def main() -> int:
    passed = 0
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        src = d / "input.json"
        src.write_text(json.dumps(SAMPLE, ensure_ascii=False), encoding="utf-8")
        ledger, slots, masked, gloss, trans, audit, outdir = (
            d / "ledger.json", d / "slots.json", d / "masked.json", d / "glossary.json",
            d / "translations.json", d / "audit.json", d / "out")

        run("ingest", "--input", str(src), "--out", str(ledger), "--case-id", "SYNTHETIC-EXAMPLE-01")
        assert len(json.loads(ledger.read_text(encoding="utf-8"))["paragraphs"]) == 4
        passed += 1

        run("protect", "--ledger", str(ledger), "--slots", str(slots), "--masked", str(masked))
        slots_data = json.loads(slots.read_text(encoding="utf-8"))
        raws = [s["raw"] for s in slots_data["slots"]]
        assert "800 m" in raws and "(Chen et al., 2019)" in raws and "Figure 2" in raws, raws
        passed += 1

        run("lock", "--ledger", str(ledger), "--glossary", str(gloss))
        g = json.loads(gloss.read_text(encoding="utf-8"))
        c = next(x for x in g["concepts"] if x["abbr"] == "LVP")
        c["target"] = "低能见度程序"
        c["forbidden"] = ["低能见度流程"]
        c["locked"] = True
        gloss.write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")
        run("lock", "--ledger", str(ledger), "--glossary", str(gloss), "--verify")
        passed += 1

        masked_data = json.loads(masked.read_text(encoding="utf-8"))
        # Simulate a faithful translation using placeholders only
        good = {"items": [
            {"pid": 1, "text": "1 引言", "locator": {"page": 1, "section": "1 Introduction"},
             "note": "章节标题直译"},
            {"pid": 2, "text": "⟦S01⟧（LVP）在 ⟦S02⟧ 条件下未得到评估。能见度在 ⟦S03⟧ 次试验中有 ⟦S04⟧ 低于 ⟦S05⟧。",
             "locator": {"page": 1, "section": "1 Introduction"},
             "note": "保留否定与术语锁定译名"},
            {"pid": 3, "text": "⟦S06⟧ 显示平均延误相对 ⟦S07⟧ 增加了 ⟦S08⟧（⟦S09⟧）。这些结果提示可能与 ⟦S10⟧ 存在相互作用。",
             "locator": {"page": 2, "section": "2 Results"}, "note": "保留限定词提示"},
            {"pid": 4, "text": "⟦S11⟧：⟦S12⟧ 试验汇总。",
             "locator": {"page": 2, "section": "2 Results"}, "note": "表题保留编号"},
        ]}
        # Rebuild text by mapping actual slot ids to positions, so test is robust to regex order
        slot_by_pid = {}
        for s in slots_data["slots"]:
            slot_by_pid.setdefault(s["pid"], []).append(s["slot_id"])
        trans.write_text(json.dumps({"items": [
            {"pid": 1, "text": "1 引言", "locator": {"page": 1, "section": "1 Introduction"}, "note": "标题直译"},
            {"pid": 2, "text": "低能见度程序" + " ".join(f"⟦{s}⟧" for s in slot_by_pid[2])
                               + " 中未得到评估。", "locator": {"page": 1}, "note": "否定保留"},
            {"pid": 3, "text": " ".join(f"⟦{s}⟧" for s in slot_by_pid[3]) + "。这些结果提示可能存在相互作用。",
             "locator": {"page": 2}, "note": "限定保留"},
            {"pid": 4, "text": " ".join(f"⟦{s}⟧" for s in slot_by_pid[4]) + " 试验汇总。",
             "locator": {"page": 2}, "note": "表题"},
        ]}, ensure_ascii=False), encoding="utf-8")
        out = run("check", "--ledger", str(ledger), "--slots", str(slots),
                  "--glossary", str(gloss), "--translations", str(trans),
                  "--masked", str(masked), "--out", str(audit))
        assert json.loads(out)["errors"] == 0, out
        passed += 1

        run("emit", "--case-json", str(src), "--ledger", str(ledger), "--slots", str(slots),
            "--glossary", str(gloss), "--translations", str(trans), "--audit", str(audit),
            "--out-dir", str(outdir))
        result = json.loads((outdir / "result.json").read_text(encoding="utf-8"))
        assert result["case_id"] == "SYNTHETIC-EXAMPLE-01"
        assert result["extra_field"] == "not_reported"
        assert "not evaluated" in result["translation"][1]["target"] or "未" in result["translation"][1]["target"]
        assert "(Chen et al., 2019)" in result["translation"][1]["target"]
        assert "Figure 2" in result["translation"][2]["target"]
        assert (outdir / "bilingual.md").exists() and (outdir / "glossary.csv").exists()
        passed += 1

        # Negative test: forbidden term + missing placeholder + dropped negation
        t = json.loads(trans.read_text(encoding="utf-8"))
        t["items"][1]["text"] = "低能见度流程得到了评估。"
        t["items"][2]["text"] = "延误增加了。"
        trans.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
        out = run("check", "--ledger", str(ledger), "--slots", str(slots),
                  "--glossary", str(gloss), "--translations", str(trans),
                  "--masked", str(masked), "--out", str(audit))
        rep = json.loads(audit.read_text(encoding="utf-8"))
        types = {i["type"] for i in rep["issues"]}
        assert {"forbidden_term", "slot_placeholder_missing", "term_missing"}.issubset(types), types
        assert rep["verdict"] == "needs_revision"
        passed += 1

    print(json.dumps({"selftest": "PASS", "checks": passed}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
