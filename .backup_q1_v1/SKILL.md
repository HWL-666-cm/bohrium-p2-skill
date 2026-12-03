---
name: scientific-schematic-generator
description: 从科研材料（论文文字/数据表/草图描述）抽取实体与关系，生成可编辑的科研关系/机制示意图（SVG 矢量源文件 + PDF/PNG 导出件），并保留每个元素的来源定位。用于把实验流程、结构关系、机制链条画成可追溯、可继续编辑、可投稿的图。适用场景：机制图、信号通路图、结构关系图、概念示意图；不适用：统计图表数值计算、海报封面版式设计、艺术插画美化。
---

# 科研关系/机制示意图生成 Skill

## 1. 本 Skill 要解决什么

把一段科研材料（论文段落、数据表、草图描述）变成一张**科学上正确、可继续编辑、可逐条溯源**的关系示意图。

判对的标准（按平台评分）只有三条，与"好看"无关：
1. **正确**：图中每个实体、每条关系、每个数值与单位都能追溯回来源材料，不能有材料里不存在的基因名/浓度/时间点/单位。
2. **一致**：箭头方向、图例、颜色映射与来源逐项一致；改了数据图能同步重绘。
3. **可编辑可投稿**：交付**可编辑矢量源文件**（SVG，文字可选、图层可拆）+ 合规导出件（PDF 字体嵌入 / PNG 预览），不能只给位图。

## 2. 强制工作流程（必须按顺序，不可跳步）

### 第 1 步：读真实输入，不假设内容
- 从 `/input/case.json` 与 `task.md` 读取案例输入，读取实际提供的材料文件（PDF/文本/数据表）。
- **禁止**根据标题或领域标签臆测内容。PDF 解析拿到的是原始 PDF，不是已抽取好的答案层，必须真正读文件。
- 若材料缺失、无法读取、或关键信息无法判断，在结果里**如实说明**，不得补造。

### 第 2 步：抽取实体、关系、分组，写结构 JSON
从材料中抽取并写入 `extraction.json`，结构如下（字段名固定）：

```json
{
  "title": "图标题（简短，来自材料主题）",
  "groups": [
    { "label": "细胞膜", "members": ["rtk"] }
  ],
  "entities": [
    { "id": "rtk", "label": "受体酪氨酸激酶 RTK", "type": "receptor", "source_ref": "材料·图1" }
  ],
  "relations": [
    { "id": "r1", "from": "rtk", "to": "ras", "type": "activation", "label": "激活", "source_ref": "材料·第2段" }
  ]
}
```

**抽取硬规则（决定"结果正确性"15 分）**：
- `entity.type` 只能取：`gene / protein / complex / small_molecule / receptor / kinase / tf / cell / compartment`（其他统一 `default`）。
- `relation.type` 只能取：`activation / inhibition / binding / phosphorylation / modification / transport / regulation / unknown`。**方向必须与材料一致**：抑制是抑制、激活是激活，上下游不可颠倒；拿不准方向时用 `regulation` 或 `unknown`，并在 `label` 里注明"方向未定"，**绝不臆测方向**。
- 每个 `entity` 和 `relation` 必须填 `source_ref`（来源定位：段落号/图号/表号），这是可核验性评分依据。
- **不存在的实体/关系不得写入**。材料没提到的基因名、浓度、时间点、单位一律不出现。
- 若材料里的关系既有激活又有抑制，务必分别建模，不要把"抑制"画成"激活"。

### 第 3 步：确定性渲染（交给脚本，不要手写 SVG）
- 运行 `python render_schematic.py extraction.json --out-dir /app/output/<case_id>/`
- 脚本会确定性生成：`schematic.svg`（可编辑源文件）、`schematic.pdf`（矢量/字体嵌入）、`schematic.png`（预览）、`provenance.json`（溯源清单）。
- **为什么交给脚本**：LLM 手写 SVG 极易画错坐标、把文字转曲、图例错配。脚本把箭头方向、图例配色、字体嵌入、图层分组都做成确定性映射，这是本 Skill 的核心方法改进。不要绕开脚本手写 SVG。

### 第 4 步：校验与如实汇报
- 运行 `python render_schematic.py extraction.json --validate`，检查是否有"缺来源/孤立实体/关系指向不存在实体"等警告。
- 把渲染结果、警告、字体使用情况写入 `/app/output/<case_id>/result.json`（见下）。
- 输出必须诚实：成功/部分成功/失败要区分；部分成功要写清局限（哪些实体/关系未能确定、为什么）。

## 3. 输出契约（result.json）

每个案例在 `/app/output/<case_id>/result.json` 中返回结构化结果。**result.json 由渲染脚本自动生成（`render_schematic.py` 运行时会写出），不要手写。** 正式字段名以运行时 `case.json` 里的 `output_contract` 为准；若平台未提供，脚本默认采用以下字段（脚本会读取并合并 `output_contract` 要求的字段，缺失的补 null，不编造）：

```json
{
  "case_id": "从 case.json 取",
  "status": "success | partial | failed",
  "summary": "一句话说明产出了什么",
  "outputs": {
    "editable_source": "schematic.svg",
    "exports": ["schematic.pdf", "schematic.png"],
    "provenance": "provenance.json"
  },
  "entities": [ { "id": "...", "label": "...", "source_ref": "..." } ],
  "relations": [ { "id": "...", "from": "...", "to": "...", "type": "...", "source_ref": "..." } ],
  "sources": "列出实际读取的材料文件路径",
  "uncertainty": "未能确定或存疑之处，逐条说明",
  "change_record": "本次运行做了什么修改/取舍",
  "warnings": [ "渲染脚本返回的警告，逐条" ]
}
```

## 4. 异常处理（可靠体验 10 分的关键）

| 异常情形 | 处理方式 |
|-|-|
| 材料缺失/无法读取 | `status=partial`，说明缺什么，不补造 |
| 关系方向无法判断 | 用 `regulation`/`unknown` 类型并在 label 注明，不臆测 |
| 材料描述互相矛盾 | 在 `uncertainty` 里列出矛盾点，按更明确的一处建模并说明 |
| 中文字体缺失 | 脚本会告警；在 result.json 的 warnings 里转述，说明 PDF/PNG 中文可能受影响，但 SVG 仍可编辑 |
| 渲染脚本报错 | 保留 `extraction.json`（至少交付结构化抽取结果），`status=failed` 并写明错误 |

## 5. 硬约束（务必遵守）

- 交付物必须同时含**可编辑 SVG 源文件 + PDF/PNG 导出件**，不能只给位图。
- 不提交预制答案、不伪造材料中不存在的数据。
- 每个元素保留 `source_ref` 来源定位。
- 预算内（64 次模型请求 / 900 秒）尽早保存诚实的部分交付物，逐步改进。

## 6. 最小调用示例

输入材料（示意）："RTK 激活后激活 Ras，Ras 激活 Raf，Raf 磷酸化 MEK，MEK 磷酸化 ERK，ERK 进入细胞核激活转录因子。"

输出：`examples/output/schematic.svg`（可编辑）、`schematic.pdf`、`schematic.png`、`provenance.json`，以及 `result.json`。完整示例见 `examples/rtk_pathway_example.json` 与 `examples/output/`。

## 7. 补充说明

- 配色、形状、图例与导出规范见 `references/style-guide.md`。
- 相对基础 Agent 与现成绘图方式的增益、创新边界与局限见 `references/eval-evidence.md`。
