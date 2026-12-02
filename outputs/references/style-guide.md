# 图面规范与可复用资产

本文件沉淀本 Skill 的配色、形状、图例与导出规范，供他人直接复用于同类科研示意图，也与 `render_schematic.py` 中的确定性映射保持一致。

## 一、实体类型 → 形状

| 实体类型 | 形状 |
|-|-|
| gene | 矩形 |
| protein / receptor / kinase / tf | 圆角矩形 |
| complex | 双层圆角矩形 |
| small_molecule | 椭圆 |
| cell / compartment | 容器 |
| 其他 | 圆角矩形 |

## 二、实体类型 → 配色（浅色填充 + 深色文字 + 中等亮度描边）

| 实体类型 | 填充 | 描边 | 文字 |
|-|-|-|-|
| gene | #E6F1FB | #185FA5 | #042C53 |
| protein / receptor / kinase / tf | #E1F5EE | #1C7C5B | #04342C |
| complex | #F1E9FB | #6D4FA3 | #2A1552 |
| small_molecule | #FAEEDA | #B57A1B | #412402 |
| cell / compartment | #F4F6F8 | #8A9AA8 | #33414D |
| 其他 | #EEF1F4 | #5A6B7A | #26313C |

原则：所有方框使用浅色填充配深色文字，箭头与连接线使用中等亮度品牌色，不用黑色或深色填充，保证任意主题下文字可读。

## 三、关系类型 → 箭头与线型

| 关系类型 | 箭头 | 线型 | 默认标注 |
|-|-|-|-|
| activation | 实线箭头 | 实线 | 激活/促进 |
| inhibition | 横杠（抑制符） | 实线 | 抑制 |
| binding | 无箭头线 | 实线 | 结合 |
| phosphorylation | 实线箭头 | 实线 | 磷酸化 |
| modification | 实线箭头 | 实线 | 修饰 |
| transport | 实线箭头 | 实线 | 转运 |
| regulation | 实线箭头 | 虚线 | 调控（方向未定） |
| unknown | 实线箭头 | 短虚线 | 未知 |

## 四、字体与回退

- 矢量 SVG 字体栈：`DejaVu Sans, Arial, 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif`。
- 光栅导出（PDF/PNG）中文字体候选，按优先级：Noto Sans CJK SC → Noto Sans SC → Source Han Sans SC → Source Han Sans CN → WenQuanYi Micro Hei → WenQuanYi Zen Hei → AR PL UMing CN → Droid Sans Fallback → SimHei → Microsoft YaHei → SimSun。
- 找不到中文字体时告警降级，不静默生成方框。

## 五、导出预设

- SVG：矢量源文件，文字可选、图层可拆，作为可编辑主交付物。
- PDF：矢量、字体嵌入，用于投稿与打印。
- PNG：dpi=150 预览位图，仅作快速查看，不作为编辑源。

## 六、图层命名

按 `background / groups / edges / nodes / labels` 五组组织，便于按层选择、隐藏与复用。
