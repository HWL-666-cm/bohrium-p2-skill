#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
init_result.py — 第一步先落盘 result.json（防预算耗尽丢分）

在读取材料前立即写入一个最小 result.json，确保即使后续预算（64 请求 / 900 秒）
耗尽或报错，也有一个诚实的部分结果文件可被评分器读到。

用法：
    python init_result.py --case-id CASE_ID --out /app/output/result.json
"""

import argparse
import json
import os


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case-id", default="", help="从 case.json 原样回填")
    ap.add_argument("--out", default="result.json")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    result = {
        "case_id": args.case_id,
        "status": "partial",
        "parse": {"status": "pending"},
        "case_status": "incomplete",
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"已落盘最小 result.json: {args.out}")


if __name__ == "__main__":
    main()