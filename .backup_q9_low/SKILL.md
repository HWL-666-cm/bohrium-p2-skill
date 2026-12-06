---
name: academic-ppt-template-adapter
description: 面向「学术 PPT 模板与格式适配」任务的 Agent Skill：加载组织方给的 .pptx/.potx 模板，用其母版、版式与占位符装论文内容，保留主题字体/主题色/页脚/页码，并留下每页用了哪个版式、哪些占位符的继承证据。当用户要在既定模板里做学术汇报、要求母版版式真实继承、版式不塌、图表引用与正文对得上时使用。输出含可编辑 .pptx 与逐页模板继承证据。
---

# 学术 PPT 模板与格式适配

> 执行铁律：**必须在给定模板上工作，不是在默认模板上新建。** 每页都要走模板自己的版式与占位符——母版主题字体、主题色、页脚、页码才会自然继承。找不到版式或占位符不足时如实记录替代方案，不静默改成默认版式。
> 本题焦点：模板是否被真实套用（母版/版式/占位符继承关系可查）、页内内容与源论文对得上、整册版式与导出可被他人复跑核对。

## 1. 工作流程

### 第 1 步：先看清模板有什么
```bash
python /skills/weekly-skill/scripts/build_from_template.py --template /input/<模板>.pptx --inspect
```
打印模板的**全部版式名 + 每页占位符（idx/类型/名字）**。先读这个再动手，不要凭印象猜版式名。

### 第 2 步：写内容规划 plan.json
```json
{
  "case_id": "<从 case.json 回填>",
  "title": "<汇报标题>",
  "slides": [
    { "layout": "<第1步查到的版式名>", "title": "<页主张>",
      "points": ["要点1", "要点2"], "notes": "<讲解备注>", "source": "<论文第3章/图2>",
      "figures": [ { "ref": "图2", "path": "/input/fig2.png", "caption": "准确率对比", "source": "论文图2" } ] }
  ]
}
```
- `layout` 填第 1 步查到的**真实版式名**（标题页用标题版式，内容页用标题+内容版式）；
- 每页一个主张，标题 ≤40 字，要点 ≤7 条、合计 ≤320 字（脚本会查溢出）；
- `figures` 的 `path` 指向材料里的图/表图片，脚本会**按容器等比缩放插入（绝不拉伸变形）**；有图就必须给，题面把"图表引用/图表适配"列为评分要素；
- `source` 写清这页内容在论文里的位置，供复核。

### 第 3 步：在模板上生成
```bash
python /skills/weekly-skill/scripts/build_from_template.py --template /input/<模板>.pptx --plan /app/work/plan.json --out /app/output --name deck
```
脚本做的事：加载模板 → 清掉模板自带示例页（**保留母版与版式**）→ 每页按指定版式新建 → 标题填标题占位符、要点填正文占位符、图表等比放入、备注写备注栏 → 保存 → **版式复检 + 导出复检** → 写 `result.json`。

### 第 4 步：检查继承证据、版式与导出
读 `result.json`：
- `template_evidence`：每页用了哪个版式（名字+序号）、填了哪些占位符（role/名字/idx）——"母版版式真实继承"的可查证据；
- `figure_placement`：每张图的原始像素、放置尺寸、`aspect_preserved`（是否等比、有没有被拉伸）；
- `layout_check`：逐页元素是否出界、文字是否可能溢出；
- `export`：是否成功导出 PDF、渲染器、字体/图片问题（无渲染器时如实记录）；
- `overflow_warnings`：可能溢出的页，**超了要减字数，不许压小字号硬塞**。

**结果契约字段**（题面点名的结果可核验性，脚本自动产出、不留 null）：

| 契约键 | 内容 |
|-|-|
| `slide_outline` | 逐页大纲：页号、主张、要点、版式、论文定位 |
| `page_evidence_map` | 页级证据：每页版式名、填充的占位符、图（含是否等比）、来源 |
| `page_deviation_log` | **逐页偏差记录**：每页与模板/预期的偏差（未插图表、未等比、溢出、用默认母版），支撑他人独立复跑 |
| `deviation_summary` | 偏差汇总：总页数、无偏差页数、有偏差页数 |
| `method` | 方法说明：读模板→按版式成稿→图表等比插入→母版留证→导出复检→记录偏差 |
| `usage_gain_evidence` | 使用增益对照证据（baseline vs skill、公平对照条件、可核验记录）|
| `content_map` | 每页文字 → 论文定位 |
| `compliance_checks` | 逐项合规（模板继承/母版保留/图片等比/溢出/边界/导出渲染/中文字体），失败保留 fail、工具缺失记 unavailable |
| `export_artifact` | 可编辑源（pptx）+ 导出件（PDF）与是否渲染成功 |
| `render_and_version_log` | 本次渲染记录：模板、页数、图数、渲染器 |
| `exceptions` | 异常与不确定项（模板打不开/缺失、无渲染器、溢出），逐条 kind/item/detail/resolution |

脚本**先落盘骨架 result.json 再补全**：无论渲染成败，结果文件一定存在；模板打不开时降级为默认母版并记入 `exceptions`，不中断交付。

## 2. 硬规则（决定「结果正确性」）

- **不新建默认模板**：一切在给定模板的母版/版式上做。
- **版式名必须来自模板**：从 `--inspect` 的实际输出里取，不臆造。
- 数字、单位、图表编号与论文原文一致，不按印象取整。
- 溢出靠减字数解决，不靠缩小字号（题面明确把"压到不可读"列为失败）。
- 页脚/页码由版式继承，不手写覆盖。

## 3. 异常处理

| 异常 | 处理 |
|-|-|
| 没给模板 | `template_used=false`、`status=partial`，如实说明用了默认母版 |
| 模板无匹配版式 | 脚本按"有标题+正文"特征挑最接近的版式，并在 `layout_used` 记录实际用了哪个 |
| 占位符不足 | 用可行的占位符填，缺的写进 `overflow_warnings` 或备注，不静默丢弃 |
| 文字可能溢出 | 列入 `overflow_warnings`，减字数重跑 |
| 字体缺失 | python-pptx 不替换字体，保存后由 PowerPoint 渲染；如实记录模板字体名 |
| 缺 python-pptx | 明确报错退出，不产假文件 |

## 4. 硬约束

- 交付可编辑 .pptx，且必须是在模板上改出来的。
- 每页保留 `source` 论文定位。
- 结果文件 `result.json` 由脚本产出，含 `template_evidence`。
- 不伪造模板继承关系；没套上就如实写 `master_inherited=false`。