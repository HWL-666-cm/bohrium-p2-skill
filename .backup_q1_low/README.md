# 科研关系/机制示意图生成 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第一题「科研示意图生成与编辑」参赛作品。

## 这个 Skill 是什么

把一个科研材料（论文段落 / 数据表 / 草图描述）抽取成「实体—关系」结构，再用**确定性脚本**渲染成可编辑的科研示意图，并保留每个元素的来源定位。

核心思路：**把"抽取"（LLM 擅长）和"渲染 + 门禁校验"（脚本确定性）解耦**——SKILL.md 提供抽取 SOP 与反向清点方法，`render_schematic.py` 提供确定性渲染和逐字溯源门禁，保证箭头方向、图例配色、字体嵌入、图层分组、子图编号都由代码确定。

## 文件结构

| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体（平台据此加载执行） |
| `render_schematic.py` | 确定性渲染器 + 门禁校验：结构 JSON → SVG/PDF/PNG + provenance + result |
| `examples/rtk_pathway_example.json` | 最小调用示例的输入结构（每条带逐字 quote） |
| `examples/input/` | 示例材料语料（供 quote 核对） |
| `examples/output/` | 示例输出（schematic.svg、provenance.json、result.json） |

## 怎么用

```bash
# 1. 从材料抽取，写 extraction.json（每条实体/关系必须带逐字 quote）
# 2. 门禁校验（quote 逐字核对 + 数字可追溯 + 图例=分类数）
python render_schematic.py extraction.json --corpus /input --validate
# 3. 通过后渲染
python render_schematic.py extraction.json --corpus /input --out-dir output/
```

依赖：Python 3 标准库；PDF/PNG 导出额外需要 `matplotlib`（缺失时自动降级为仅 SVG，并在告警中说明）。

## 门禁校验（规则 = 脚本可执行）

| 检查 | 说明 |
|-|-|
| 实体/关系 quote 逐字核对 | quote 在材料里找不到 = 材料外编造，报 error |
| 数字可追溯 | 标签里的每个数字必须能在其 quote 里找到 |
| **关系词校验** | 标 inhibition 的 quote 必须含抑制词、activation 必须含激活词——抑制画成激活会被拦 |
| **方向序校验** | 有向关系起点名必须出现在终点名之前——上下游颠倒会被拦 |
| 图例全覆盖 | `legend` 必须覆盖全部实体类别，缺一类报 error |
| 端点存在 / 无孤立节点 | 结构完整性 |

## 导出合规复检（`result.json` 的 `export_check`）

| 检查 | 门槛 |
|-|-|
| PNG 分辨率 | ≥300 dpi |
| PDF 字体嵌入 | 检出 FontFile（Type 42）|
| SVG 文字可编辑 | 含真实 `<text>`、命名图层可拆 |
| 最小线宽 | ≥0.5pt |

## 交付标准（对应评分）

- **可编辑源文件**：`schematic.svg`，文字为矢量 `<text>`（可选、可编辑）、图层按 `background/panel-label/groups/edges/nodes/labels/legend` 命名分组、含子图编号。
- **导出件**：`schematic.pdf`（矢量、字体嵌入）+ `schematic.png`（≥300dpi 预览）。
- **溯源清单**：`provenance.json` 与 `result.json`，逐条列出实体/关系的逐字 quote、门禁结果与导出检查。
- **异常处理**：缺来源、孤立实体、关系指向不存在实体、中文字体缺失、渲染失败等均有明确处置（见 SKILL.md 异常处理节）。

## 适用与不适用

适用：机制图、信号通路图、结构关系图、概念示意图。
不适用：统计图表的数值计算与统计方法选择、海报封面版式设计、艺术插画与图像美化。
