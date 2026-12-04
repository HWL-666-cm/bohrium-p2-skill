# 学术 PPT 模板与格式适配 Skill（玻尔高校挑战赛 · 地大分站赛 · 第二期）

第九题「学术 PPT 模板与格式适配」参赛作品。

## 这个 Skill 是什么

加载组织方给的 .pptx/.potx 模板，用它的母版、版式与占位符装论文内容——主题字体、主题色、页脚、页码自然继承。每页记录用了哪个版式、哪些占位符，作为"模板真实套用"的可查证据。

## 怎么用

```bash
# 1. 先看模板有哪些版式和占位符
python scripts/build_from_template.py --template 模板.pptx --inspect
# 2. 写 plan.json（layout 填真实版式名）
# 3. 在模板上生成
python scripts/build_from_template.py --template 模板.pptx --plan plan.json --paper /input --out output --name deck
```

依赖：Python 3 + python-pptx。

## 做得对的关键（对应题面六要素）

- **内容核验**：页面每个数字必须能在论文里逐字符找到（`85.6%` 不能写成 `86%`），引文必须逐字子串；不过线不生成。
- **真套模板**：加载模板、清示例页但保留母版/版式，每页按指定版式新建。
- **继承可查**：`result.json` 的 `template_evidence` 记录每页版式名+序号+填充的占位符。
- **图表引用**：`figures` 按容器**等比缩放插入，绝不拉伸**，多图自动横向并排分格；`figure_placement` 记录原始像素/放置尺寸/`aspect_preserved`/`slot`。
- **版式复检**：`layout_check` 逐页查元素出界与文字溢出。
- **导出渲染**：用 LibreOffice 导出 PDF 并记录字体/图片问题；无渲染器时如实记录。
- **每页带论文定位**（`source`）；溢出靠减字数，不靠压小字号。

## 文件结构

| 路径 | 作用 |
|-|-|
| `SKILL.md` | Skill 主体 |
| `scripts/build_from_template.py` | 模板套用 + 继承证据 + 溢出检查 |
| `examples/plan_example.json` | 最小调用示例（标注为示例） |

## 适用与不适用

适用：在既定模板里做学术汇报、母版版式继承、版式约束与一致性。
不适用：论文正文写作、数据图表数值计算、原创模板设计。
