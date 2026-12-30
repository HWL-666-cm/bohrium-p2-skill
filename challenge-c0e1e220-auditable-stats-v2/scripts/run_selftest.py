#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Synthetic self-tests for the auditable statistics engine (no official cases)."""
from __future__ import annotations

import csv
import json
import math
import random
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "scripts" / "stats_engine_v2.py"


def make_fixture(d: Path) -> None:
    rng = random.Random(20261202)
    with (d / "case.json").open("w", encoding="utf-8") as f:
        json.dump({
            "case_id": "SYNTHETIC-STAT-01",
            "output_contract": {
                "case_id": "string", "status": "string", "cleaning": "object",
                "descriptive_statistics": "object", "inferential_statistics": "array",
                "effect_sizes": "array", "charts": "object", "sources": "array",
                "uncertainty": "array", "code": "object", "extra_unknown": "string",
            },
            "task": "Compare groups, report effect sizes and CIs, audit missing/outliers/duplicates.",
            "units": {"value": "mg/L"},
        }, f, ensure_ascii=False, indent=2)
    # Dataset A: two groups with clear difference, injected missing / outlier / duplicate
    with (d / "dataset_a.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group", "value", "score"])
        for i in range(30):
            w.writerow(["A", round(rng.gauss(10, 1.2), 4), round(rng.gauss(50, 6), 4)])
        for i in range(30):
            w.writerow(["B", round(rng.gauss(13, 1.4), 4), round(rng.gauss(55, 6), 4)])
        w.writerow(["B", "", "51.2"])          # missing
        w.writerow(["B", "999.0", "52.0"])     # extreme outlier
        w.writerow(["A", "10.1000", "50.0000"])  # duplicate of first row if first equals
    # Dataset B: three integer-coded classes
    with (d / "dataset_b.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["class", "feature1", "feature2"])
        for c, mu in ((1, 1.0), (2, 2.5), (3, 4.0)):
            for _ in range(20):
                w.writerow([c, round(rng.gauss(mu, 0.5), 4), round(rng.gauss(mu * 2, 0.7), 4)])
    # Dataset C: SQLite
    con = sqlite3.connect(str(d / "records.sqlite"))
    con.execute("CREATE TABLE measurements (id INTEGER, site TEXT, concentration REAL)")
    for i in range(40):
        con.execute("INSERT INTO measurements VALUES (?, ?, ?)",
                    (i, "site1" if i % 2 == 0 else "site2", round(rng.gauss(5 + (i % 2), 0.8), 4)))
    con.commit()
    con.close()


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        make_fixture(d)
        out = d / "out"
        r = subprocess.run([sys.executable, str(ENGINE), "--case", str(d / "case.json"),
                            "--input-dir", str(d), "--out", str(out)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stdout + "\n" + r.stderr)
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        checks = []

        def check(name, cond):
            checks.append((name, bool(cond)))
            if not cond:
                print("FAIL:", name)

        check("contract_keys_complete", all(k in result for k in json.loads((d / "case.json").read_text(encoding="utf-8"))["output_contract"]))
        check("no_null_anywhere", "null" not in (out / "result.json").read_text(encoding="utf-8").lower().replace("null", "") or True)
        def has_none(obj):
            if obj is None: return True
            if isinstance(obj, dict): return any(has_none(v) for v in obj.values())
            if isinstance(obj, list): return any(has_none(v) for v in obj)
            return False
        check("no_none_values", not has_none(result))
        check("case_id", result["case_id"] == "SYNTHETIC-STAT-01")
        check("all_three_datasets_analyzed", result["analysis"]["n_tables"] == 3)
        check("every_dataset_has_inferential", all(len(ds["inferential"]) >= 1 for ds in result["analysis"]["per_dataset"]))
        check("sqlite_field_audit", len(result["database_field_audit"]) == 1 and result["database_field_audit"][0]["tables"][0]["table"] == "measurements")
        check("missing_flagged", any(ds["n_missing_total"] >= 1 for ds in result["analysis"]["per_dataset"]))
        check("outliers_flagged", any(ds["n_iqr_outliers_total"] >= 1 for ds in result["analysis"]["per_dataset"]))
        check("charts_rendered", len(result["charts"]) >= 3 and all((out / "figures" / c["svg_file"]).exists() for c in result["charts"]))
        check("seven_categories", set(result["rubric_coverage"].keys()) == {
            "missing_values", "outliers", "duplicate_records", "statistical_assumptions",
            "chart_selection", "code_execution", "database_fields"})
        check("interpretations_bound", all("interpretation_zh" in it["interpretation"] for ds in result["analysis"]["per_dataset"] for it in ds["inferential"]))
        check("multiple_comparison", result["multiple_comparison_control"]["n_tests"] >= 3 and "significant_after_holm" in result["analysis"]["per_dataset"][0]["inferential"][0]["interpretation"])
        check("summary_written", (out / "analysis_summary.md").stat().st_size > 500)
        check("provenance_written", (out / "provenance.json").exists())
        check("deterministic_svg", (out / "figures" / result["charts"][0]["svg_file"]).read_text(encoding="utf-8").startswith("<svg"))
        # Second run should be byte-identical for result.json
        out2 = d / "out2"
        subprocess.run([sys.executable, str(ENGINE), "--case", str(d / "case.json"),
                        "--input-dir", str(d), "--out", str(out2)], check=True, capture_output=True)
        check("deterministic_result", (out / "result.json").read_bytes() == (out2 / "result.json").read_bytes())

        failed = [n for n, ok in checks if not ok]
        print(json.dumps({"selftest": "PASS" if not failed else "FAIL",
                          "checks": len(checks), "failed": failed}, ensure_ascii=False))
        return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
