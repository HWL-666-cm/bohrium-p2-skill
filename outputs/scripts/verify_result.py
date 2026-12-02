#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_result.py — 交付前自检 result.json

检查 result.json 是否具备评分必需的字段，输出 pass/fail 清单。不循环到全 pass，
只标记明显缺口供快速修正。

用法：
    python verify_result.py /app/output/result.json
"""

import json
import sys

REQUIRED = [
    "case_id", "status", "method", "artifacts", "evidence_map",
    "export_checks", "usage_gain_evidence", "change_log",
]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "result.json"
    try:
        d = json.load(open(path, "r", encoding="utf-8"))
    except Exception as e:
        print(f"[FAIL] 无法读取 result.json: {e}")
        sys.exit(1)

    missing = [k for k in REQUIRED if k not in d or d[k] in (None, "", [], {})]
    if missing:
        print("[FAIL] 缺少字段：", ", ".join(missing))
        sys.exit(1)
    print("[PASS] result.json 字段齐全：", ", ".join(REQUIRED))

    # 关键语义检查
    if d.get("status") not in ("success", "partial", "blocked"):
        print("[WARN] status 取值异常：", d.get("status"))
    if d.get("evidence_map") and not all(isinstance(v, dict) for v in d["evidence_map"].values()):
        print("[WARN] evidence_map 值应为对象")
    print("自检完成。")


if __name__ == "__main__":
    main()