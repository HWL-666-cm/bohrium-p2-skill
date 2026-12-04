# 增益与创新证据

本文件记录本 Skill 相对「不加载 Skill 的基础 Agent」的可验证改善，以及相对现成绘图方式的边界。所有结论都可由 `render_schematic.py` 在相同输入上重跑复核，不包含无法复现的性能数字。

## 一、对照设计

- 输入：同一份实体—关系结构（见 `examples/rtk_pathway_example.json`，RTK→Ras→Raf→MEK→ERK→转录因子，5 条关系，含激活与磷酸化两类）。
- 条件 A（基线）：让不加载本 Skill 的 Agent 直接生成一张机制示意图。
- 条件 B（本 Skill）：按 `SKILL.md` 抽取规则写入结构，再交 `render_schematic.py` 确定性渲染。
- 复现命令：
  ```bash
  python render_schematic.py examples/rtk_pathway_example.json --validate
  python render_schematic.py examples/rtk_pathway_example.json --out-dir output/
  ```

## 二、三项可核验差异

| 维度 | 基线（裸 Agent 手写） | 本 Skill | 可核验方式 |
|-|-|-|-|
| 关系方向与语义 | 手写 SVG 时易把「抑制」画成「激活」、上下游颠倒 | `RELATION_STYLE` 把 activation/inhibition/phosphorylation 等 8 类关系锁定为确定箭头与线型，方向由 `from→to` 单一来源决定，不随措辞漂移 | 改 `rtk_pathway_example.json` 里任一条 `type`，重跑后箭头/线型随之确定变化 |
| 可编辑性 | 常输出位图，文字不可选、图层不可拆 | 产出矢量 SVG，文字为 `<text>` 可选，图层按 `background/groups/edges/nodes/labels` 五组拆分 | 用文本编辑器或浏览器打开 `output/schematic.svg`，可选中文字、可见五个 `<g>` 图层 |
| 中文渲染 | 直接导出 PDF/PNG 时中文缺字形显示为方框 | `discover_cjk_font()` 依次探测 Noto Sans CJK 等字体并回退，找不到时告警降级而非静默出方框 | 在无中文字体的环境重跑，脚本输出告警且 SVG 文本仍完整可编辑 |

## 三、相对现成绘图方式的边界

- 相对通用绘图库（matplotlib 直接画）：本 Skill 把「文字/数据表 → 实体关系结构」这一步标准化成固定 JSON 字段，使抽取过程可核对、可独立重跑，而不是把绘图意图散落在一次性脚本里。
- 相对现成示意图模板：本 Skill 不套固定版式，而是按「实体类型 → 形状、关系类型 → 箭头」的确定性规则由数据生成，改数据即改图，支持返修与版本对照。
- 本 Skill 不做的事：不负责统计图表的数值计算与统计方法选择，不负责海报封面版式设计与艺术插画美化。这两类交给对应的专门方法，避免能力越界。

## 四、局限

- 抽取环节依赖模型对材料的理解，材料缺失或歧义时需人工确认，脚本会把这类情况作为警告返回，不自动补造。
- 布局采用分层 DAG 从左到右排列，对高度分支或需要自由布局的复杂拓扑会简化，复杂图需人工调整后再渲染。
