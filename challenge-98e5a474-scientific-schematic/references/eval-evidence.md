# 增益与创新证据

本文件记录本 Skill 相对「不加载 Skill 的基础 Agent」的可验证改善。每条都给出**具体命令 + 期望输出**，任何人可重跑复核；不含无法复现的数字。

## 一、对照设计

- 输入：同一份实体—关系结构 `examples/rtk_pathway_example.json`（RTK→Ras→Raf→MEK→ERK→转录因子）。
- 条件 A（基线）：不加载本 Skill 的 Agent 直接手写 SVG 或调用通用绘图库。
- 条件 B（本 Skill）：按 `SKILL.md` 抽取规则写结构，再交 `render_schematic.py` 确定性渲染 + 门禁。
- 复现命令：
  ```bash
  python render_schematic.py examples/rtk_pathway_example.json --corpus examples/input --validate
  python render_schematic.py examples/rtk_pathway_example.json --corpus examples/input --out-dir output/
  ```

## 二、可核验差异（命令 → 期望）

| 维度 | 基线（裸 Agent 手写） | 本 Skill | 怎么自己验证 |
|-|-|-|-|
| 抑制/激活画反 | 手写时常见：抑制画成箭头、上下游颠倒 | 门禁逐词核对：标 `inhibition` 的 quote 必须含抑制词；有向关系起点名须在终点名前 | 把示例 r2 的 `type` 改成 `inhibition` 但保留"激活"的 quote，重跑 → 报 error |
| 编造实体/数字 | 图里出现材料没有的浓度、时间点 | quote 必须是材料逐字子串；标签数字必须在其 quote 里 | 把任一 `quote` 改成材料没有的话，重跑 → 报 error |
| 方向反向 | 无法自查 | quote 里终点名早于起点名即报"方向可能画反" | 把 r1 改成 `from=ras,to=rtk`，重跑 → 报 error |
| 图例与分类不齐 | 图例常缺类或与图不符 | `legend` 必须覆盖全部实体 `type`，缺一类报 error | 删掉 `legend` 里任一类，重跑 → 报 error |
| 可编辑性 | 常输出位图，文字不可选、图层不可拆 | 矢量 SVG，`<text>` 可选中，7 个命名图层 | 打开 `output/schematic.svg`，可选中文字、见 `background/panel-label/groups/edges/nodes/labels/legend` 图层 |
| 导出合规 | 不知道 PNG 分辨率/PDF 字体是否达标 | `export_check`：PNG dpi≥300、PDF 字体嵌入、SVG 文字可编辑、最小线宽 | 看 `result.json` 的 `export_check`，issues 为空即达标 |
| 中文缺字形 | 导出后中文变方框 | `discover_cjk_font()` 探测并回退，找不到时告警不静默 | 在无中文字体环境重跑，看告警且 SVG 文本仍完整 |

## 三、相对现成绘图方式的边界

- 相对通用绘图库：本 Skill 把"文字/数据表 → 实体关系结构"标准化成固定 JSON 字段，抽取过程可核对、可独立重跑，而不是把绘图意图散落在一次性脚本里。
- 相对现成示意图模板：不套固定版式，而是按"实体类型 → 形状、关系类型 → 箭头"的确定性规则由数据生成，改数据即改图。
- 创新点：把"科学正确性"做成**可执行的确定性门禁**（quote 逐字、数字可追溯、关系词与方向、图例全覆盖），而不是靠生成模型自觉——这是相对现有开源方案/商用插件最实质的差别。
- 不做的事：不负责统计图表的数值计算、不负责海报版式与艺术插画，避免能力越界。

## 四、局限

- 抽取环节依赖模型对材料的理解，材料缺失或歧义时需人工确认，脚本把这类情况作为警告返回，不自动补造。
- 布局为分层 DAG 从左到右，对高度分支或需自由布局的复杂拓扑会简化，复杂图需人工调整后再渲染。
- 关系词校验基于中英文常用词表，罕见表述可能需要扩充词表。
