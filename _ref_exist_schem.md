---
name: sci-schematic-ledger
description: "Draw a scientific schematic, concept or relationship diagram (containment, hierarchy, upstream-downstream, flow) from a paper PDF, text or data tables, and deliver it as a layered editable SVG plus PNG and PDF exports. Every entity, relation and label is bound to the sentence or table cell it came from (invented names, numbers and units are refused and left out of the figure), arrow type and direction are checked against the source sentence, container geometry, text fit, overlap, contrast, print size and fonts are checked on the export. Edit the specified SVG in place and compare its elements against the original. Use for figure-from-material tasks: schematic, mechanism overview, concept map, system diagram, relationship graph. English and Chinese."
---

# sci-schematic-ledger

Scientific schematic / relationship diagram with a source ledger. Input: the case's source material (paper PDF, text, data tables, an SVG to edit) and `artifacts/figure-workorder.json`. Output (`/app/output`): `figure.svg` (layered, editable text), `figure.png`, `figure.pdf`, `figure.source.json` (the spec that rebuilds it),
`source_map.md|json` (every element -> the source text it came from), `edit_record.md|json` (versions + element diff), `issues.json`, `result.json` (all `output_contract` fields + `case_id`).
**Containment (a group box) is not the same as flow (an arrow); put things INSIDE a `container` group when the source says A consists of / contains B, and use arrows only for relations the source states.** Nothing here calls a model or the network; every element is checked against the sources by rules, and an element that fails is left out of the figure and listed.


局部换词可用 edit 块的 op: replace_text，提供 target、old、text、reason。跨 tspan 替换时保留周围格式。包含关系若出现闭环，检查 GROUP_CYCLE 的路径，修正 parent 后重建。 专项回归可用 python scripts/verify_print_ports.py . <空的验证目录> --check 复跑，SVG、PNG、PDF 和核对结果都保存在该目录。 指定模块改色时，给 recolor 提供 target、from、to 和 reason。仅在工单要求整图替换该颜色时省略 target。

## Budget: 64 model requests, 900 seconds - plan for about 8-12 requests
| step | requests | what |
|-|-|-|
| 1 | 1 | `prepare`: prints the work order, finds and indexes the sources, lists candidate relations / tables, and **delivers a first figure at once** (flagged DRAFT until you replace it) |
| 2 | 1-3 | `read` the sentences / cells that matter (`read E012 fig:2 D:table`) |
| 3 | 1-3 | `spec` blocks (the whole figure in one or two calls); read the verification printout and fix errors |
| 4 | 1 | `make` (final build, records, `result.json`) |
**After ~600 s run `make` and stop.** `status` shows the time used.

## Quick start (`SK` = directory of this file)
```bash
SK=/skills/weekly-skill
python3 $SK/scripts/figctl.py prepare            # work order, sources (sections / figures / tables / data tables), relation candidates, KIND, export constraints
python3 $SK/scripts/figctl.py read E012 fig:2    # exact source text, by anchor (D:table#r3cValue for data cells)
python3 $SK/scripts/figctl.py spec <<'EOF'       # the figure; verified against the sources and rebuilt + saved at once
=== figure
kind: schematic
title: What the figure shows
=== graph
group g1 | First zone | container | 1
in g1: Name A
Name A -> Name B @E012.1
Name B -| Name C : label on the arrow @E012.3
EOF
python3 $SK/scripts/figctl.py make               # final: exports + source map + edit record + result.json
```
**A complete worked spec** (with its invented source in `examples/input/`) is `examples/spec.txt`: read it before writing yours; `examples/output/` shows the records it produced.
Other commands: `cites 3` / `cites Wnx7` (every sentence that mentions Figure 3 / a name: start here when the work order names a figure), `format` (all block fields), `rels` (relation candidate sentences), `check`, `status`, `versions`, `diff`, `rollback --to v002`, `inventory` + `edit` (SVG that came with the task), `probe`, `mode kind=<kind>`; `python3 $SK/scripts/selftest.py` (about 20 s).
`prepare` prints the **raw work order and case.json**: they fix the kind of figure, formats, size and any constraints. **The work order wins.** Paths: `FIGCTL_INPUT` `/input`, `FIGCTL_WORK` `/app/work/figctl`, `FIGCTL_OUT` `/app/output`.

## Spec blocks (all fields: `figctl.py format` or `references/spec-format.md`)
**`=== graph` is the fast way**: one line per relation, `A -> B @E012.3` (`->` activates, `-|` inhibits, `--` binds, `-P->` phosphorylates, `~>` transports, `=>` flows, `..>` indirect, `-[type]->` any type), `group <id> | <label> | <kind> | <order>`, `in <group>: A, B`, `node <id> | <label> | <kind> | <group> | @anchors | alias: x; y | badge: 3`. Nodes named in relation lines are created with that line's anchors.
Also: `=== figure` (kind, title, width_mm, dpi) | `=== group <id>` | `=== node <id>` | `=== edge <id>` (the long form, one field per line) | `=== chart <id>` | `=== panel <id>` | `=== drop <id>`.
A block with an existing id replaces it. **`source: @anchor` is required** on every node, edge and claim: the label must occur in the cited text, an edge needs both endpoints in the cited sentence with the stated relation word, numbers and units must be the source's.
Your own wording: `generic: yes` (allowed, listed in `exceptions`). A deliberate choice that triggers a warning: `ack: reason`.

## What is verified (full list: `references/checks.md`)
| check | meaning |
|-|-|
| source_grounding | every node / edge / group / card has an anchor that exists; label (or alias) occurs in the cited text; endpoints of an edge occur in the cited text; quotes are verbatim |
| relation_type_and_direction | the edge type matches the relation word of the sentence (activates / inhibits / binds / ...), direction vs active / passive voice, location cues, step order, flow start / end |
| numbers_units_provenance | numbers, units, error-bar kind in labels / callouts / charts are in the cited text or the table |
| data_mapping_readback | charts: each mark read back through the axis equals its table cell; zero-based bars, clipped axes, duplicates, legend = series |
| layout_and_text_fit | nothing overlaps, text fits its box and the canvas, containers do not interleave, edges avoid nodes |
| contrast_and_print_size | text contrast >= 4.5:1, smallest text in pt at the print width |
| png / pdf / svg export, fonts | pixels not blank / clipped; PDF vector, text selectable, fonts embedded; SVG valid, layered, unique ids, text editable; CJK font present when needed |
| deterministic_rebuild, edit_record | the saved spec rebuilds the identical SVG; every version has an element-level diff |
**An element with an error is NOT drawn** (it stays in `figure.source.json`): fix it and resend the block. The figure never shows what the sources do not support.

## Schematic: specifics
* For source-preserving changes, name the original SVG in the workorder or run `prepare --source-svg figures/original.svg`. Other supplied SVGs may be reference art. An editable output request alone starts a build. Re-run make after source text changes to refresh its citations.
* **A figure named by the work order** (e.g. `figure03`): `figctl.py cites 3` lists every sentence that discusses Figure 3 (panels such as `Figure 3b` included) and its caption; draw the entities and relations those sentences state, in one `=== graph` block, citing those sentences.
* **Containment vs parallel vs flow.** `consists of / contains / is part of` -> a `container` group (nested groups via `parent:`); `A sends X to B` -> an edge `flows` with a `label:`; `A is next to / associated with B` -> `association` (dotted).
* **Hierarchy depth.** Keep at most 3 container levels; deeper nesting makes boxes narrow and the text small (the print-size check will say so).
* **One meaning per glyph.** The legend is built from what is really drawn (node kinds and edge types used), never from a template.
* **Labels** are the source's words (aliases cover synonyms); a label of your own must be marked `generic: yes` and is then listed in `exceptions`.
* **Numbers / units** inside a label (`50 mL/min`, `n = 3`) must occur in the cited text.

## Editing
* **Own figure**: resend the blocks that change (`=== node a` ... or `=== drop a`); add `reason:` to the block. `figctl.py diff` shows the element ids added / removed / changed; unchanged elements keep geometry, text and source anchors.
* **An SVG that came with the task** is the source: `figctl.py inventory` lists elements, `figctl.py edit` applies `=== edit` blocks (set_text, set_attr, recolor, move, delete, add_text) **in place**, refuses an edit that invents a number, and `make` proves the rest is byte-identical (`edit_record.md`: leaf elements untouched).

## Outputs
`figure.svg` `figure.png` `figure.pdf` (+ `figure.tiff` / `.eps` only when the work order asks) `figure.source.json` `source_map.json|md` `datamap.csv|json` (charts) `edit_record.json|md` `issues.json` `change_log.md` `result.json`.
`status`: `success` only if nothing failed and the figure is not a draft; `partial` (reasons in `exceptions`); `failed` (no figure); `cannot_determine` (no readable source).

## Exceptions to report, never hide
a draft not yet replaced - elements left out because verification failed - generic labels - warnings not acknowledged - values computed (mean of listed rows) - cells not drawn (empty / non-numeric) - fonts missing or substituted - EPS / CMYK limits - print size too small - parser warnings. All land in `result.json` -> `exceptions`.

## Dependencies
Python 3.9+, `pymupdf`, `Pillow`, `lxml`, `numpy` (optional: `openpyxl` for XLSX, OCR for scanned PDFs, LibreOffice / rsvg-convert / inkscape only to export an SVG that came with the task). `figctl.py probe` reports what exists. A Latin font file (Arial, Liberation Sans or DejaVu) is needed; a CJK font for Chinese labels.

## Examples and honesty notes
`examples/` has an invented source, the spec, the failure-path spec, and the real outputs of that run (an example, not an organiser case, not a score). `README.md` lists what was tested and what was not.
