#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Paragraph-ledger translation pipeline.

Subcommands:
  ingest   Build a stable paragraph ledger from PDF / TXT / MD / JSON.
  protect  Extract invariant slots (numbers+units, citations, figure/table/eq refs,
           abbreviations, modality markers) and mask them as ⟦Snn⟧ placeholders.
  lock     Propose glossary candidates and verify locked entries.
  check    Validate a paragraph-by-paragraph translation against ledger+slots+glossary.
  emit     Restore slots, assemble result.json / bilingual.md / glossary.csv / change_log.json.

Design rule: the translating model never retypes numeric, unit, citation or equation
tokens. Those tokens are masked before translation and restored verbatim by `emit`.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SLOT_OPEN = "⟦S"
SLOT_CLOSE = "⟧"
SLOT_RE = re.compile(r"⟦S(\d{2,4})⟧")

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def load_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path: str | Path, data: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def norm_ws(text: str) -> str:
    return re.sub(r"[ \t ]+", " ", text.replace("\r", " ")).strip()


def dehyphen(text: str) -> str:
    return re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", text)


def punct_norm(text: str) -> str:
    """Normalize fullwidth/halfwidth punctuation for parity comparison only."""
    table = str.maketrans({
        "（": "(", "）": ")", "，": ",", "；": ";", "：": ":",
        "［": "[", "］": "]", "－": "-", "–": "-", "—": "-",
        "＝": "=", "＜": "<", "＞": ">", "＋": "+",
    })
    return re.sub(r"\s+", "", text.translate(table))


TERMINAL = ".!?:;。！？；："
STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "in", "on", "to", "for", "with", "by",
    "from", "at", "as", "is", "are", "was", "were", "be", "been", "that", "this",
    "these", "those", "it", "its", "we", "our", "their", "they", "which", "who",
    "not", "no", "but", "can", "may", "might", "more", "than", "between", "also",
    "using", "used", "use", "based", "under", "over", "during", "through", "into",
    "such", "each", "all", "one", "two", "three", "how", "what", "when", "where",
    "due", "however", "therefore", "thus", "while", "although", "study", "studies",
}


# ---------------------------------------------------------------------------
# ingest
# ---------------------------------------------------------------------------

def _blocks_from_pdf(pdf_path: Path) -> tuple[list[dict], int, str]:
    """Return raw blocks with page/x0/y0/text, page count, backend name."""
    try:
        import fitz  # type: ignore
    except ImportError:
        fitz = None
    if fitz is not None:
        doc = fitz.open(str(pdf_path))
        blocks: list[dict] = []
        for pno, page in enumerate(doc, 1):
            pw, ph = page.rect.width, page.rect.height
            for b in page.get_text("blocks"):
                if len(b) < 5:
                    continue
                x0, y0, x1, y1, text = b[0], b[1], b[2], b[3], b[4]
                text = norm_ws(dehyphen(str(text)))
                if text:
                    blocks.append({"page": pno, "x0": x0, "y0": y0, "x1": x1,
                                   "y1": y1, "pw": pw, "ph": ph, "text": text})
        return blocks, len(doc), "pymupdf-block"

    try:
        import pdfplumber  # type: ignore
    except ImportError:
        pdfplumber = None
    if pdfplumber is not None:
        blocks = []
        with pdfplumber.open(str(pdf_path)) as pdf:
            for pno, page in enumerate(pdf.pages, 1):
                pw, ph = float(page.width), float(page.height)
                for w in page.extract_words():
                    blocks.append({"page": pno, "x0": float(w["x0"]),
                                   "y0": float(w["top"]), "x1": float(w["x1"]),
                                   "y1": float(w["bottom"]), "pw": pw, "ph": ph,
                                   "text": w["text"], "_word": True})
        # Group words into lines by y proximity
        grouped: dict[tuple[int, int], list[dict]] = defaultdict(list)
        for b in blocks:
            grouped[(b["page"], round(b["y0"] / 3))].append(b)
        lines = []
        for key in sorted(grouped):
            ws = sorted(grouped[key], key=lambda w: w["x0"])
            lines.append({"page": key[0], "x0": ws[0]["x0"], "y0": ws[0]["y0"],
                          "x1": ws[-1]["x1"], "y1": max(w["y1"] for w in ws),
                          "pw": ws[0]["pw"], "ph": ws[0]["ph"],
                          "text": " ".join(w["text"] for w in ws)})
        return lines, len({b["page"] for b in blocks}), "pdfplumber-word"
    return [], 0, "unavailable"


def _column_of(block: dict, split_x: float | None) -> int:
    if split_x is None:
        return 0
    return 0 if (block["x0"] + block["x1"]) / 2 < split_x else 1


def _detect_split_x(blocks: list[dict]) -> float | None:
    """Detect two-column layout from a page's left-margin bimodality."""
    xs = sorted(b["x0"] for b in blocks if b["y0"] > 0.08 * b["ph"] and b["y0"] < 0.92 * b["ph"])
    if len(xs) < 8:
        return None
    pw = blocks[0]["pw"]
    mid = pw / 2
    left = [x for x in xs if x < mid * 0.92]
    right = [x for x in xs if x > mid * 1.08]
    if len(left) < 3 or len(right) < 3:
        return None
    gap = min(right) - max(left)
    return mid if gap > 0.04 * pw else None


def _remove_running_headers(blocks: list[dict]) -> tuple[list[dict], int]:
    by_page: dict[int, list[dict]] = defaultdict(list)
    for b in blocks:
        by_page[b["page"]].append(b)
    normalized = Counter()
    for pno, bs in by_page.items():
        for b in bs:
            if (b["y0"] < 0.09 * b["ph"] or b["y1"] > 0.92 * b["ph"]) and len(b["text"]) < 90:
                normalized[re.sub(r"\d+", "#", b["text"].lower())] += 1
    repeated = {k for k, v in normalized.items() if v >= 2}
    kept = [b for b in blocks
            if not ((b["y0"] < 0.09 * b["ph"] or b["y1"] > 0.92 * b["ph"])
                    and len(b["text"]) < 90
                    and re.sub(r"\d+", "#", b["text"].lower()) in repeated)]
    return kept, sum(1 for b in blocks if b not in kept)


def _classify(text: str) -> str:
    t = text.strip()
    if re.match(r"^(?:Fig\.?|Figure|Table|Tab\.?|Chart|Scheme|Note|Box)\s*\d", t, re.I):
        return "caption"
    if re.match(r"^(?:\[\d+\]|\d+\.\s+[A-Z][A-Za-z ,\-]+$)", t) and len(t) < 160:
        return "heading" if not t.startswith("[") else "reference"
    if len(t) < 120 and not t.endswith(tuple(TERMINAL)) and not re.search(r"\b(?:we|the|this|and|that)\b", t, re.I):
        return "heading"
    if re.match(r"^(?:Eq\.?|Equation)\s*\(?\d+\)?", t, re.I) or (
            len(t) < 120 and len(re.findall(r"[=+\-*/∑∫√αβγδμλσπ]", t)) >= 3):
        return "formula"
    if re.match(r"^\[\d+\]", t):
        return "reference"
    return "para"


def ingest(args: argparse.Namespace) -> int:
    src = Path(args.input)
    issues: list[dict] = []
    paragraphs: list[dict] = []
    extraction = ""

    if src.suffix.lower() == ".pdf":
        blocks, page_count, extraction = _blocks_from_pdf(src)
        if not blocks:
            save_json(args.out, {
                "source": str(src), "page_count": page_count, "extraction": extraction,
                "paragraphs": [], "issues": [{"type": "no_pdf_text_layer",
                    "detail": "无法提取文字层；不要编造正文，按异常处理输出 partial 并提示人工/OCR。"}],
            })
            print(json.dumps({"paragraphs": 0, "extraction": extraction, "status": "blocked"}, ensure_ascii=False))
            return 0
        blocks, removed = _remove_running_headers(blocks)
        if removed:
            issues.append({"type": "running_headers_removed", "count": removed})
        by_page: dict[int, list[dict]] = defaultdict(list)
        for b in blocks:
            by_page[b["page"]].append(b)
        ordered = []
        for pno in sorted(by_page):
            split = _detect_split_x(by_page[pno])
            if split:
                issues.append({"type": "two_column_detected", "page": pno, "split_x": round(split, 1)})
            for b in sorted(by_page[pno], key=lambda x: (_column_of(x, split), x["y0"])):
                ordered.append(b)
        # Merge consecutive blocks inside same column into paragraphs
        buf: dict[str, Any] | None = None
        for b in ordered:
            col = _column_of(b, _detect_split_x(by_page[b["page"]]))
            same_flow = (buf is not None and buf["page"] == b["page"]
                         and buf["column"] == col and not b["text"][0].isupper()
                         and not buf["text"].endswith(tuple(TERMINAL)))
            if same_flow:
                buf["text"] = buf["text"].rstrip() + " " + b["text"]
                continue
            if buf is not None:
                paragraphs.append(buf)
            buf = {"page": b["page"], "column": col, "section": "", "kind": _classify(b["text"]),
                   "text": norm_ws(b["text"])}
        if buf is not None:
            paragraphs.append(buf)
        low_text = [p for p in range(1, page_count + 1)
                    if sum(len(b["text"]) for b in blocks if b["page"] == p) < 40]
        for p in low_text:
            issues.append({"type": "low_text_page", "page": p,
                           "detail": "文字层过少，可能是扫描页或纯图页；不得臆测正文。"})
    elif src.suffix.lower() == ".json":
        raw = load_json(src)
        extraction = "json-input"
        if isinstance(raw, dict):
            items = raw.get("paragraphs") or raw.get("items") or []
            if not items and isinstance(raw.get("text"), str):
                items = [{"text": c} for c in re.split(r"\n\s*\n", raw["text"]) if c.strip()]
        else:
            items = raw
        for idx, item in enumerate(items, 1):
            if isinstance(item, str):
                item = {"text": item}
            paragraphs.append({"page": int(item.get("page", 1)),
                               "column": int(item.get("column", 0)),
                               "section": str(item.get("section", "")),
                               "kind": str(item.get("kind") or _classify(str(item.get("text", "")))),
                               "text": norm_ws(str(item.get("text", "")))})
    else:
        extraction = "text-split"
        text = dehyphen(src.read_text(encoding="utf-8", errors="replace"))
        chunks = re.split(r"\n\s*\n|(?=\f)", text)
        page = 1
        section = ""
        for chunk in chunks:
            chunk = norm_ws(chunk.replace("\f", ""))
            if not chunk:
                page += 1
                continue
            kind = _classify(chunk)
            if kind == "heading":
                section = chunk
            paragraphs.append({"page": page, "column": 0, "section": section,
                               "kind": kind, "text": chunk})

    # Assign global pid, section propagation, continuation detection
    prev_translatable = None
    for idx, p in enumerate(paragraphs, 1):
        p["pid"] = idx
        p["continued_from"] = None
        if p["kind"] == "heading" or not p["section"]:
            p["section"] = p["section"] or ""
        if p["kind"] in ("para", "caption") and prev_translatable is not None:
            if (not prev_translatable["text"].endswith(tuple(TERMINAL))
                    and p["text"] and p["text"][0].islower()):
                p["continued_from"] = prev_translatable["pid"]
                issues.append({"type": "paragraph_continuation", "pid": idx,
                               "detail": f"疑似续接 pid {prev_translatable['pid']}，请确认是否合并。"})
        if p["kind"] in ("para", "caption", "heading"):
            prev_translatable = p

    scope = None
    if args.scope:
        scope = sorted({int(x) for x in re.split(r"[,\s]+", args.scope) if x.strip()})
        missing = [i for i in scope if i not in {p["pid"] for p in paragraphs}]
        if missing:
            issues.append({"type": "scope_pid_not_found", "pids": missing})

    ledger = {
        "schema_version": "1.0",
        "source": str(src),
        "case_id": args.case_id or "",
        "extraction": extraction,
        "page_count": locals().get("page_count", 1),
        "scope": scope,
        "paragraphs": paragraphs,
        "issues": issues,
    }
    save_json(args.out, ledger)
    print(json.dumps({"paragraphs": len(paragraphs),
                      "translatable": sum(1 for p in paragraphs if p["kind"] in ("para", "heading", "caption")),
                      "extraction": extraction, "issues": len(issues), "out": args.out}, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# protect
# ---------------------------------------------------------------------------

NUM_UNIT = re.compile(
    r"(?<![\w])(?:[+\-−±≤≥<>]?\s*\d+(?:[.,]\d+)?(?:\s*[×x]\s*\d+(?:[.,]\d+)?)?"
    r"\s*(?:%|percent|°\s?C|°\s?F|K|kPa|MPa|GPa|Pa|Hz|kHz|MHz|GHz|eV|MeV|GeV|"
    r"km|cm|mm|μm|um|nm|m|h|hr|min|s|d|days?|weeks?|months?|years?|yr|yrs|"
    r"kg|mg|g|mL|ml|L|n\s*=|N\s*=|p\s*[<>≤≥=]|SD|SEM|CI|fold|bp|kb|Mb|Da|kDa))"
    r"(?![\w])", re.I)
CITE_PAREN = re.compile(r"\((?:[A-Z][A-Za-z\-]+(?:\s+(?:and|&|et\s+al\.?))?(?:\s+et\s+al\.?)?,?\s+)?\d{4}[a-z]?\)")
CITE_BRACKET = re.compile(r"\[\d+(?:\s*[–\-,\s]\s*\d+)*\]")
FIG_TAB_EQ = re.compile(r"\b(?:Fig\.?|Figure|Table|Tab\.?|Eq\.?|Equation|Sect\.?|Section|Scheme|Box)\s*\d+(?:\.\d+)?(?:\([a-z]\))?", re.I)
ABBR = re.compile(r"\b[A-Z]{2,8}\b")
NEGATION = re.compile(r"\b(?:not|no|never|without|none|neither|nor|cannot|unable|unresolved|absence|fail(?:ed|s|ure)?)\b", re.I)
HEDGE = re.compile(r"\b(?:may|might|could|suggest(?:s|ed)?|indicate(?:s|d)?|likely|probably|possible|preliminary|to our knowledge|under .{0,40}conditions?)\b", re.I)


def _overlaps(a: tuple[int, int], spans: list[tuple[int, int]]) -> bool:
    return any(not (a[1] <= s or a[0] >= e) for s, e in spans)


def protect(args: argparse.Namespace) -> int:
    ledger = load_json(args.ledger)
    patterns: list[tuple[str, re.Pattern]] = [
        ("cite_paren", CITE_PAREN), ("cite_bracket", CITE_BRACKET),
        ("fig_tab_eq", FIG_TAB_EQ), ("num_unit", NUM_UNIT), ("abbr", ABBR),
        ("bare_num", re.compile(r"(?<![\w])[+\-−±]?\d+(?:[.,]\d+)?(?![\w])")),
    ]
    slots: list[dict] = []
    masked: list[dict] = []
    for p in ledger["paragraphs"]:
        pid = p["pid"]
        text = p["text"]
        if p["kind"] in ("meta", "reference", "formula", "fragment"):
            masked.append({"pid": pid, "kind": p["kind"], "masked_text": "", "slot_ids": []})
            continue
        spans: list[tuple[int, int]] = []
        local: list[dict] = []
        for kind, pat in patterns:
            if p["kind"] == "heading" and kind == "bare_num":
                continue  # 章节编号由标题本身保留，不进入槽位
            for m in pat.finditer(text):
                s, e = m.span()
                if _overlaps((s, e), spans):
                    continue
                spans.append((s, e))
                local.append({"pos": s, "end": e, "kind": kind, "raw": m.group(0)})
        local.sort(key=lambda x: x["pos"])
        local = local[:40]
        out_text = text
        pid_slots = []
        for item in reversed(local):
            sid = f"S{len(slots) + 1:02d}"
            out_text = out_text[:item["pos"]] + SLOT_OPEN + sid + SLOT_CLOSE + out_text[item["end"]:]
            slots.append({
                "slot_id": sid, "pid": pid, "kind": item["kind"], "raw": item["raw"],
                "context_before": norm_ws(text[max(0, item["pos"] - 24):item["pos"]]),
                "context_after": norm_ws(text[item["end"]:item["end"] + 24]),
            })
            pid_slots.append(sid)
        masked.append({"pid": pid, "kind": p["kind"], "masked_text": out_text,
                       "slot_ids": list(reversed(pid_slots)),
                       "modality": {"negation": len(NEGATION.findall(text)),
                                    "hedge": len(HEDGE.findall(text))}})
    save_json(args.slots, {"schema_version": "1.0", "case_id": ledger.get("case_id", ""),
                           "slots": slots, "rule": "emit 阶段用 raw 严格回填，译者不得手抄"})
    save_json(args.masked, {"schema_version": "1.0", "case_id": ledger.get("case_id", ""),
                            "paragraphs": masked})
    print(json.dumps({"slots": len(slots), "masked_paragraphs": len(masked),
                      "by_kind": dict(Counter(s["kind"] for s in slots))}, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# lock
# ---------------------------------------------------------------------------

DEF_ABBR = re.compile(r"\(([A-Z]{2,8})\)")
PHRASE = re.compile(r"\b([A-Z][a-z\-]+(?:\s+[A-Za-z\-]+){1,3})\b")


def lock(args: argparse.Namespace) -> int:
    ledger = load_json(args.ledger)
    existing = load_json(args.glossary) if Path(args.glossary).exists() else {"concepts": []}
    concepts = list(existing.get("concepts", []))
    known = {c["source"].lower() for c in concepts}
    occ: dict[str, list[int]] = defaultdict(list)
    abbr_count: Counter = Counter()
    phrase_count: Counter = Counter()
    for p in ledger["paragraphs"]:
        if p["kind"] not in ("para", "heading", "caption"):
            continue
        pid, text = p["pid"], p["text"]
        for m in DEF_ABBR.finditer(text):
            abbr_count[m.group(1)] += 1
        for m in PHRASE.finditer(text):
            phrase = m.group(1).strip()
            words = [w.lower() for w in phrase.split()]
            if any(w in STOPWORDS for w in words[:1]):
                continue
            phrase_count[phrase] += 1
            occ[phrase.lower()].append(pid)
        for m in ABBR.finditer(text):
            occ[m.group(0).lower()].append(pid)

    # Link abbreviation to its immediate left definition phrase
    defs = {}
    for p in ledger["paragraphs"]:
        for m in DEF_ABBR.finditer(p["text"]):
            left = norm_ws(p["text"][max(0, m.start() - 70):m.start()]).rstrip(" ,;:-–")
            cand = re.split(r"[,;:–\-]\s*|\band\b", left)[-1].strip()
            if 2 <= len(cand.split()) <= 6:
                defs[m.group(1)] = cand
    next_id = len(concepts) + 1
    if args.verify:
        problems = []
        targets = Counter()
        for c in concepts:
            if not c.get("locked"):
                continue
            t = norm_ws(str(c.get("target", "")))
            if not t:
                problems.append(f"{c['concept_id']} locked 但 target 为空")
            targets[t] += 1
            if not c.get("forbidden"):
                problems.append(f"{c['concept_id']} 缺少 forbidden 禁用译名")
        for t, n in targets.items():
            if n > 1:
                problems.append(f"译名「{t}」被 {n} 个概念共用，违反一概念一译名")
        if problems:
            print(json.dumps({"verified": False, "problems": problems}, ensure_ascii=False, indent=2))
            return 2
        print(json.dumps({"verified": True, "locked": sum(1 for c in concepts if c.get("locked"))}, ensure_ascii=False))
        return 0

    for abbr, cand in defs.items():
        if cand.lower() in known:
            continue
        known.add(cand.lower())
        concepts.append({
            "concept_id": f"C{next_id:02d}", "source": cand, "abbr": abbr,
            "target": "", "forbidden": [], "evidence": "abbreviation-definition",
            "occurrences": sorted(set(occ.get(abbr.lower(), []))), "locked": False,
        })
        next_id += 1
    for phrase, count in phrase_count.most_common(24):
        if count < 2 or phrase.lower() in known or len(phrase.split()) > 4:
            continue
        known.add(phrase.lower())
        concepts.append({
            "concept_id": f"C{next_id:02d}", "source": phrase, "abbr": "",
            "target": "", "forbidden": [], "evidence": f"repeated-phrase({count})",
            "occurrences": sorted(set(occ.get(phrase.lower(), []))), "locked": False,
        })
        next_id += 1
    save_json(args.glossary, {"schema_version": "1.0", "case_id": ledger.get("case_id", ""),
                              "concepts": concepts})
    print(json.dumps({"concepts": len(concepts), "unlocked": sum(1 for c in concepts if not c.get("locked"))},
                     ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

def check(args: argparse.Namespace) -> int:
    ledger = load_json(args.ledger)
    slots_data = load_json(args.slots)
    glossary = load_json(args.glossary)
    trans = load_json(args.translations)
    items = {int(it["pid"]): it for it in trans.get("items", [])}
    scope = ledger.get("scope")
    target_pids = set(scope) if scope else {
        p["pid"] for p in ledger["paragraphs"] if p["kind"] in ("para", "heading", "caption")
    }
    issues: list[dict] = []
    seq = 0

    def add(severity: str, kind: str, pid: int, detail: str, evidence: str = "") -> None:
        nonlocal seq
        seq += 1
        issues.append({"id": f"I{seq:03d}", "severity": severity, "type": kind,
                       "pid": pid, "detail": detail, "evidence": evidence})

    for pid in sorted(target_pids):
        it = items.get(pid)
        if it is None:
            add("error", "missing_paragraph", pid, "原文该段没有译文")
            continue
        text = str(it.get("text", "")).strip()
        if not text:
            add("error", "empty_translation", pid, "译文为空")
            continue
        loc = it.get("locator") or {}
        if not loc.get("page") and not loc.get("section"):
            add("warning", "locator_missing", pid, "译文未提供页码或章节定位")
        found = SLOT_RE.findall(text)
        expected = [s["slot_id"][1:] for s in slots_data["slots"] if s["pid"] == pid]
        for sid in expected:
            n = found.count(sid)
            if n == 0:
                add("error", "slot_placeholder_missing", pid,
                    f"占位符 ⟦S{sid}⟧ 未保留在译文中，落盘回填将失败", f"expected={sid}")
            elif n > 1:
                add("error", "slot_placeholder_duplicated", pid,
                    f"占位符 ⟦S{sid}⟧ 出现 {n} 次", f"expected={sid}")
        for sid in found:
            if sid not in expected:
                add("error", "slot_placeholder_orphan", pid, f"出现不属于本段的占位符 ⟦S{sid}⟧")
        src_mod = next((m["modality"] for m in load_json(args.masked)["paragraphs"] if m["pid"] == pid), None) if args.masked else None
        if src_mod:
            if src_mod["negation"] > 0 and len(NEGATION.findall(text)) + len(re.findall(r"不|无|未|非|没有|不能|无法", text)) == 0:
                add("error", "negation_dropped", pid, "原文含否定，译文未检出否定词",
                    f"source_negation={src_mod['negation']}")
            if src_mod["hedge"] >= 2 and len(re.findall(r"可能|或许|提示|表明|表明|初步|据我们所知|在一定条件下|倾向于", text)) == 0:
                add("warning", "hedge_weakened", pid, "原文有多处限定/推测，译文未检出对应限定词",
                    f"source_hedge={src_mod['hedge']}")

    for pid in items:
        if pid not in target_pids:
            add("error", "orphan_paragraph", pid, "译文段号不在要求范围内")

    # Term enforcement on slot-restored text (first occurrence must spell out target;
    # later occurrences may use the source abbreviation if one is defined).
    slot_map = {s["slot_id"][1:]: s["raw"] for s in slots_data["slots"]}
    restore = lambda text: SLOT_RE.sub(lambda m: slot_map.get(m.group(1), ""), text)
    src_by_pid = {p["pid"]: p["text"] for p in ledger["paragraphs"]}
    for c in glossary.get("concepts", []):
        if not c.get("locked"):
            continue
        target_term = norm_ws(c["target"])
        badges = [norm_ws(b) for b in c.get("forbidden", []) if norm_ws(b)]
        occ = [int(x) for x in c.get("occurrences", []) if str(x).isdigit()]
        first_pid = min(occ) if occ else -1
        abbr = c.get("abbr") or ""
        for pid in sorted(target_pids):
            it = items.get(pid)
            if not it or not str(it.get("text", "")).strip():
                continue
            src = src_by_pid.get(pid, "")
            tgt = restore(str(it["text"]))
            src_hit = c["source"].lower() in src.lower() or (
                abbr and re.search(r"\b" + re.escape(abbr) + r"\b", src))
            for bad in badges:
                if bad and bad in tgt:
                    add("error", "forbidden_term", pid,
                        f"使用禁用译名「{bad}」，应统一为「{target_term}」", f"concept={c['concept_id']}")
            if src_hit and target_term and target_term not in tgt:
                abbr_ok = (pid != first_pid and abbr
                           and re.search(r"\b" + re.escape(abbr) + r"\b", tgt))
                if not abbr_ok:
                    add("error", "term_missing", pid,
                        f"原文出现「{c['source']}」，译文未用锁定译名「{target_term}」", f"concept={c['concept_id']}")

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    verdict = "needs_revision" if errors else ("needs_review" if warnings else "pass")
    report = {
        "schema_version": "1.0", "verdict": verdict,
        "counts": {"target_paragraphs": len(target_pids), "translated": len(items),
                   "errors": errors, "warnings": warnings, "issues_total": len(issues)},
        "coverage": {"missing": sorted(target_pids - set(items)),
                     "orphan": sorted(set(items) - target_pids)},
        "issues": issues,
    }
    save_json(args.out, report)
    print(json.dumps({"verdict": verdict, "errors": errors, "warnings": warnings,
                      "coverage": report["coverage"]}, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# emit
# ---------------------------------------------------------------------------

def _placeholder_default(contract: Any, key: str) -> Any:
    if isinstance(contract, dict) and key in contract:
        spec = contract[key]
        if isinstance(spec, dict):
            t = str(spec.get("type", "")).lower()
            if "array" in t or "list" in t:
                return []
            if "object" in t or "dict" in t:
                return {}
            if "bool" in t:
                return False
            if "number" in t or "integer" in t or "float" in t:
                return 0
            return "not_reported"
        if isinstance(spec, list):
            return []
        if isinstance(spec, str):
            return "not_reported"
    return "not_reported"


def emit(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger = load_json(args.ledger)
    slots_data = load_json(args.slots)
    glossary = load_json(args.glossary)
    trans = load_json(args.translations)
    audit = load_json(args.audit)
    slot_map = {s["slot_id"][1:]: s["raw"] for s in slots_data["slots"]}
    src_by_pid = {p["pid"]: p for p in ledger["paragraphs"]}
    restored: dict[int, str] = {}
    receipts: list[dict] = []
    for it in trans.get("items", []):
        pid = int(it["pid"])
        text = str(it.get("text", ""))
        used = SLOT_RE.findall(text)
        full = SLOT_RE.sub(lambda m: slot_map.get(m.group(1), m.group(0)), text)
        restored[pid] = full
        receipts.append({"pid": pid, "restored_slots": used,
                         "locator": it.get("locator", {}),
                         "note": str(it.get("note", "")),
                         "uncertain": bool(it.get("uncertain", False))})

    unanswered = [c["concept_id"] for c in glossary.get("concepts", []) if c.get("locked") and not norm_ws(c.get("target", ""))]
    status = args.status
    if status == "auto":
        if audit["counts"]["errors"] > 0 or unanswered:
            status = "partial"
        elif audit["counts"]["warnings"] > 0:
            status = "partial"
        else:
            status = "ok"
    limitations = [x for x in ([args.limitations] if args.limitations else []) if x]
    for iss in ledger.get("issues", []):
        if iss.get("type") in ("no_pdf_text_layer", "low_text_page"):
            limitations.append(f"{iss['type']}: page={iss.get('page', 'all')}")
    if unanswered:
        limitations.append(f"未锁定术语概念: {', '.join(unanswered)}")
    if not limitations:
        limitations = ["none"]
    uncertainties = [{"pid": r["pid"], "type": "manual_review",
                      "detail": r["note"]} for r in receipts if r["uncertain"]]
    if not uncertainties:
        uncertainties = [{"pid": 0, "type": "none", "detail": "无未决译法"}]

    case_json = load_json(args.case_json) if args.case_json and Path(args.case_json).exists() else {}
    case_id = str(case_json.get("case_id") or case_json.get("id") or ledger.get("case_id") or "unknown")
    contract = case_json.get("output_contract") or {}
    result = {
        "case_id": case_id,
        "status": status,
        "translation": [{"pid": p["pid"], "source": p["text"], "target": restored.get(p["pid"], "【未译】"),
                         "kind": p["kind"], "source_locator": {"page": p["page"],
                         "section": p["section"], "column": p.get("column", 0)},
                         "translation_note": next((r["note"] for r in receipts if r["pid"] == p["pid"]), ""),
                         "uncertain": any(r["uncertain"] for r in receipts if r["pid"] == p["pid"])}
                        for p in ledger["paragraphs"] if p["kind"] in ("para", "heading", "caption")],
        "glossary": glossary.get("concepts", []),
        "audit_report": audit,
        "source_map": {"ledger": ledger["source"], "extraction": ledger["extraction"],
                       "paragraph_count": len(ledger["paragraphs"]), "slot_count": len(slot_map),
                       "slot_receipts": receipts},
        "task_coverage": {"requested_pids": audit["counts"]["target_paragraphs"],
                          "translated_pids": audit["counts"]["translated"],
                          "locked_terms": sum(1 for c in glossary.get("concepts", []) if c.get("locked")),
                          "verdict": audit["verdict"]},
        "uncertainties": uncertainties,
        "limitations": limitations,
        "change_log": [{"step": "ledger_build", "action": "ingest/protect/lock/check/emit",
                        "rounds": args.rounds, "status": status}],
    }
    # Fill any additional output_contract keys without introducing null
    if isinstance(contract, dict):
        for key, spec in contract.items():
            if key not in result:
                result[key] = _placeholder_default(contract, key)
    # Final no-null sweep
    def scrub(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: (scrub(v) if v is not None else "not_reported") for k, v in obj.items()}
        if isinstance(obj, list):
            return [scrub(v) if v is not None else "not_reported" for v in obj]
        return obj
    result = scrub(result)
    save_json(out_dir / "result.json", result)

    md = ["# 段落级双语对照（由同一 ledger 与 slots 导出）", "",
          f"- case_id: `{case_id}`", f"- status: `{status}`",
          f"- 段落: {len(result['translation'])}；回填槽位: {len(slot_map)}",
          ""]
    for row in result["translation"]:
        loc = row["source_locator"]
        md.append(f"## pid {row['pid']} · {row['kind']} · p.{loc['page']} · {loc['section'] or '未标章节'}")
        md.append("")
        md.append("**原文**：" + row["source"])
        md.append("")
        md.append("**译文**：" + (row["target"] + (" 【待核】" if row["uncertain"] else "")))
        if row["translation_note"]:
            md.append("")
            md.append("**译法依据**：" + row["translation_note"])
        md.append("")
    (out_dir / "bilingual.md").write_text("\n".join(md), encoding="utf-8")

    with (out_dir / "glossary.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["concept_id", "source", "abbr", "target", "forbidden", "evidence", "occurrences", "locked"])
        for c in glossary.get("concepts", []):
            w.writerow([c.get("concept_id", ""), c.get("source", ""), c.get("abbr", ""),
                        c.get("target", ""), "|".join(c.get("forbidden", [])),
                        c.get("evidence", ""), ";".join(str(x) for x in c.get("occurrences", [])),
                        "true" if c.get("locked") else "false"])
    save_json(out_dir / "change_log.json", {
        "case_id": case_id, "status": status, "rounds": args.rounds,
        "audit_verdict": audit["verdict"],
        "contract_keys_present": sorted(result.keys()),
    })
    print(json.dumps({"status": status, "result": str(out_dir / "result.json"),
                      "paragraphs": len(result["translation"]), "contract_keys": len(result)},
                     ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Paragraph-ledger translation pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("ingest")
    x.add_argument("--input", required=True); x.add_argument("--out", required=True)
    x.add_argument("--case-id", default=""); x.add_argument("--scope", default="")
    x.set_defaults(func=ingest)
    x = sub.add_parser("protect")
    x.add_argument("--ledger", required=True); x.add_argument("--slots", required=True)
    x.add_argument("--masked", required=True)
    x.set_defaults(func=protect)
    x = sub.add_parser("lock")
    x.add_argument("--ledger", required=True); x.add_argument("--glossary", required=True)
    x.add_argument("--verify", action="store_true")
    x.set_defaults(func=lock)
    x = sub.add_parser("check")
    x.add_argument("--ledger", required=True); x.add_argument("--slots", required=True)
    x.add_argument("--glossary", required=True); x.add_argument("--translations", required=True)
    x.add_argument("--masked", default=""); x.add_argument("--out", required=True)
    x.set_defaults(func=check)
    x = sub.add_parser("emit")
    x.add_argument("--case-json", default=""); x.add_argument("--ledger", required=True)
    x.add_argument("--slots", required=True); x.add_argument("--glossary", required=True)
    x.add_argument("--translations", required=True); x.add_argument("--audit", required=True)
    x.add_argument("--out-dir", required=True); x.add_argument("--status", default="auto")
    x.add_argument("--limitations", default=""); x.add_argument("--rounds", type=int, default=1)
    x.set_defaults(func=emit)
    return p


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
