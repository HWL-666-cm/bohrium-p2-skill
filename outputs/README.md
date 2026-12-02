# 科研关系/机制示意图生成 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第一题「科研示意图生成与编辑」参赛作品。

## 这个 Skill 是什么

把一个科研材料（论文段落 / 数据表 / 草图描述）抽取成「实体—关系」结构，再用**确定性脚本**渲染成可编辑的科研示意图，并保留每个元素的来源定位。

核心思路：**把"抽取"（LLM 擅长）和"渲染"（LLM 手写 SVG 极易画错坐标、文字转曲）解耦**——SKILL.md 提供抽取 SOP，`render_schematic.py` 提供确定性渲染，保证箭头方向、图例配色、字体嵌入、图层分组都由代码确定。

## 文件结构

| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体（平台据此加载执行） |
| `render_schematic.py` | 确定性渲染器：结构 JSON → SVG/PDF/PNG + provenance |
| `examples/rtk_pathway_example.json` | 最小调用示例的输入结构（标注为示例） |
| `examples/output/` | 示例输出（schematic.svg/pdf/png、provenance.json） |

## 怎么用

```bash
# 1. 从材料抽取，写 extraction.json（按 SKILL.md 第 2 步的 schema）
# 2. 校验
python render_schematic.py extraction.json --validate
# 3. 渲染
python render_schematic.py extraction.json --out-dir output/
```

依赖：Python 3 标准库；PDF/PNG 导出额外需要 `matplotlib`（缺失时自动降级为仅 SVG，并在告警中说明）。

## 交付标准（对应评分）

- **可编辑源文件**：`schematic.svg`，文字为矢量 `<text>`（可选、可编辑）、图层按 `background/groups/edges/nodes/labels` 分组、每个元素带 `data-source` 溯源属性。
- **导出件**：`schematic.pdf`（矢量、字体嵌入）+ `schematic.png`（预览位图）。
- **溯源清单**：`provenance.json`，逐条列出实体/关系的来源定位与警告。
- **异常处理**：缺来源、孤立实体、关系指向不存在实体、中文字体缺失、渲染失败等均有明确处置（见 SKILL.md 第 4 节）。

## 适用与不适用

适用：机制图、信号通路图、结构关系图、概念示意图。
不适用：统计图表的数值计算与统计方法选择、海报封面版式设计、艺术插画与图像美化。
