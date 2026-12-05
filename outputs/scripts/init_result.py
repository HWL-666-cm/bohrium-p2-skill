#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""init_result.py — 第一步先落盘 result.json（防预算耗尽丢分）。"""

import argparse
import json
import os


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case-id", default="")
    ap.add_argument("--out", default="result.json")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    result = {"case_id": args.case_id, "status": "partial", "parse": {"status": "pending"}, "case_status": "incomplete"}
    json.dump(result, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"已落盘最小 result.json: {args.out}")


if __name__ == "__main__":
    main()