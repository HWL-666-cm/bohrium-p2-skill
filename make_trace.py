#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_trace.py — 生成「按题最小 trace」

每次提交时，只为这一道题生成一个最精简的 conversation-record JSONL：
- 只含 system + 本题需求 + 助手做了啥 + 工具命令
- 不含任何与做题无关的聊天（情绪、分数策略、私下讨论）

用法：
    python make_trace.py --qid <题目代号> --task "<本题需求一句话>" \
        --out traces/trace_<qid>.jsonl
"""

import argparse
import json

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qid", required=True, help="题目代号，如 q7")
    ap.add_argument("--task", required=True, help="本题要做的需求，一句话")
    ap.add_argument("--assistant", default="", help="助手做了什么，一句话")
    ap.add_argument("--tool", default="", help="执行的关键命令")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    events = [
        {"role": "system", "content": "You are an agent creating a skill for a Bohrium Playground challenge."},
        {"role": "user", "content": args.task},
    ]
    if args.assistant:
        events.append({"role": "assistant", "content": args.assistant})
    if args.tool:
        events.append({"role": "tool", "content": args.tool})

    with open(args.out, "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("已生成最小 trace：%s（%d 条）" % (args.out, len(events)))


if __name__ == "__main__":
    main()