# 输出契约与产物字段

`make_plot.py` 一次调用写出四个文件到输出目录，文件名固定，均使用 UTF-8 编码。

## 1. 调用方式与退出码

```bash
python -X utf8 make_plot.py <raw.csv> <design.json> <输出目录>
```

| 退出码 | 含义 | 已写出的文件 |
|---|---|---|
| `0` | 正常完成（`result.json` 可能为 `success` 或 `partial`，见 `status`） | 四个文件全部写出 |
| `1` | 输入无法解析，或绘图失败（matplotlib 缺失、渲染异常） | `caption.txt`、`result.json` 已写出；`figure.svg` / `figure.png` 可能缺失 |
| `2` | 参数个数不是 3，或 `design.groups` 为空 | 无 |

单次运行在普通笔记本环境约 2–3 秒，远低于 120 秒限制；脚本不访问网络，不写输出目录以外的文件。

## 2. `figure.svg`

- 画布宽度严格等于 `design.width_cm`（`viewBox` 与 `width` 均按 Matplotlib 的 pt 换算），高度为 `min(7.8, max(4.2, width_cm * 0.72))` cm，始终 ≤ 8 cm。
- `plt.rcParams["svg.fonttype"] = "none"`，所有文字保留为 `<text>` 元素，不出现 `<image>`。
- 字体 `font-family` 列表首位为 `Arial`，后备 `Liberation Sans`、`Nimbus Sans`、`DejaVu Sans`、`sans-serif`。
- 全部文字 6–8 pt：刻度与 `n` 标注 7 pt，纵轴标题 7.5 pt；保存时不写日期元数据（`metadata={"Date": None}`）。
- 横轴刻度按 `design.groups` 顺序显示组名；组名较长（>14 字符）或组数 ≥5 时旋转 28°，`n = <整数>` 自动排在最低刻度文字下方 7 pt。
- 仅在 `paired=true` 时绘制灰色配对连线。

`gid` 前缀与含义（脚本通过 `Artist.set_gid` 写入，SVG 中表现为 `<g id="...">`）：

| 前缀 | 对应图元 | 命名 | 数量 |
|---|---|---|---|
| `pts` | 单个独立生物学个体的数据点（圆点） | `pts-<组序号1起>-<unit>`，unit 中非 `[0-9A-Za-z_.-]` 字符替换为 `_` | 等于全部组 `n` 之和 |
| `mean` | 组中心值标记（黑色方块） | `mean-<组序号1起>` | 每个 `n>0` 的组一个 |
| `err` | 误差线竖线与端帽 | `err-<组序号1起>`（竖线，`LineCollection`）、`err-<组序号1起>-caps`（上下端帽） | 每个 `n≥2` 的组一组 |
| `pair` | 配对个体跨组连线 | `pair-<unit>` | 配对设计等于保留个体数；非配对为 0 |

绘图约定：同一组内的个体点沿 x 方向均匀铺开 ±0.16 个组间距；中心标记、误差线竖线与端帽都定位在组中心 x 整数位置；纵轴在数据范围上下各留 8%（线性）或 6% + 0.06（log10 尺度）的余量；`linear` 使用 `MaxNLocator(nbins=4)`，`log` 使用 `LogLocator` 并隐藏次刻度标签。`log` 口径下纵轴为对数轴，刻度用 `%g` 显示原单位数值。

## 3. `figure.png`

- 与 `figure.svg` 同一次渲染，`dpi=600`，不写日期元数据。
- 宽度像素约 `round(width_cm / 2.54 * 600)`，高度 ≤ `round(8.0 / 2.54 * 600)`。
- PNG 的 `pHYs` 块记录约 600 dpi（23622 px/m）。

## 4. `caption.txt`

单行（以一个换行结尾）英文图注，按以下顺序拼接：

1. **点与个体**：
   - `linear` 无技术重复：`Each point represents one individual biological unit (<unit_name>).`
   - `linear` 有技术重复：`Each point represents one individual biological unit (<unit_name>), averaged across its technical replicates (<technical>).`
   - `log` 无技术重复：`Each point represents one individual biological unit (<unit_name>) plotted on a logarithmic axis.`
   - `log` 有技术重复：`Each point represents one individual biological unit (<unit_name>) and shows the back-transformed geometric mean of its technical replicates (<technical>).`
2. **中心度量**：
   - `linear`：`The square marker in each group indicates the arithmetic mean of the group.`
   - `log`：`The square marker in each group indicates the geometric mean of the group.`
3. **技术重复聚合说明**（仅 `columns.technical` 非空）：
   - `linear`：`Technical replicates (<technical>) were averaged within each biological unit before analysis, so each plotted point is the aggregate of that unit's technical replicates.`
   - `log`：同上，但写明 `averaged within each biological unit on the log10 scale before analysis`，并说明点是 `back-transformed geometric mean`。
4. **误差线（只写一种）**：
   - `SD`：`Error bars represent one sample standard deviation (SD)`（`log` 追加 ` computed on the log10 scale and back-transformed`）。
   - `SEM`：`Error bars represent the standard error of the mean (SEM)`（`log` 同样追加）。
   - `CI95`：`Error bars represent the 95% confidence interval (95% CI) of the mean`（`log` 同样追加）。
5. **n 的含义**：`n indicates the number of biological units (<unit_name>) per group and is written below each group label.`
6. **配对说明**（仅 `paired=true`）：`Thin gray lines connect paired observations from the same biological unit across groups; units with missing data in any group were excluded from all groups before analysis.`

完整示例（`log` + `SD` + 配对，无技术重复）：

```text
Each point represents one individual biological unit (patients) plotted on a logarithmic axis. The square marker in each group indicates the geometric mean of the group. Error bars represent one sample standard deviation (SD) computed on the log10 scale and back-transformed. n indicates the number of biological units (patients) per group and is written below each group label. Thin gray lines connect paired observations from the same biological unit across groups; units with missing data in any group were excluded from all groups before analysis.
```

约束：同一条图注中只能出现 `SD`、`SEM`、`95% CI` 三者之一；`log` 必须出现 `geometric mean`；必须出现 `unit_name` 原文；手写图注时保持以上三条，不要额外加入显著性、p 值、离群值剔除等未执行的操作。

## 5. `result.json`

字段说明：

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 取 `design.case_id`，缺失时用 `design.json` 文件名（不含扩展名） |
| `status` | string | `success`：所有组有有效观测且四个文件写出；`partial`：存在 `n≤1` 的组、或图稿生成失败 |
| `status_reason` | string | 状态原因，`partial` 时列出全部触发条件 |
| `skill` | object | `name`、`version`、`engine` |
| `input` | object | 输入文件名：`raw_csv`、`design_json` |
| `sources` | array | 输入文件名列表 |
| `analysis` | object | `scale`、`error_bar`、`paired`、`technical_replicates`，均为脚本实际采用的口径 |
| `groups` | array | 按 `design.groups` 顺序；每组 `group`、`n`、`center`、`lower`、`upper`（显示尺度）、`center_analysis`、`error_analysis`（分析尺度） |
| `inputs` | object | `rows_total`、`rows_used`、`rows_missing_value`、`rows_invalid_value`、`rows_group_excluded`、`rows_unit_missing` |
| `outputs` | object | `figure_svg`、`figure_png`、`caption_txt` 三个文件名 |
| `uncertainty` | array | 被剔除/丢弃数据的说明（非正数取对数、配对剔除、非法值、非目标组、缺值） |
| `limits` | array | 限制与回退说明（`n=0`/`n=1`、未知 `scale`/`error_bar` 回退、缺 `unit_name`、绘图失败） |
| `change_records` | array | 保留字段，当前为空数组；不要手工补写未执行的修改 |
| `summary` | string | 各组的 `n` 摘要 |
| `elapsed_s` | number | 脚本耗时（秒） |

完整示例（`log` + `SD` + 配对）：

```json
{
  "case_id": "caseB_log_paired_sd",
  "status": "success",
  "status_reason": "all requested groups have valid observations and all outputs were written",
  "skill": {"name": "bio-sample-errorbar", "version": "1.0.0", "engine": "python + matplotlib"},
  "input": {"raw_csv": "raw.csv", "design_json": "design.json"},
  "sources": ["raw.csv", "design.json"],
  "analysis": {"scale": "log", "error_bar": "SD", "paired": true, "technical_replicates": false},
  "groups": [
    {"group": "Before", "n": 5, "center": 80.0, "lower": 26.737437, "upper": 239.364754, "center_analysis": 1.90309, "error_analysis": 0.47597},
    {"group": "After", "n": 5, "center": 367.583474, "lower": 148.888407, "upper": 907.509274, "center_analysis": 2.565356, "error_analysis": 0.392495}
  ],
  "inputs": {"rows_total": 12, "rows_used": 11, "rows_missing_value": 1, "rows_invalid_value": 0, "rows_group_excluded": 0, "rows_unit_missing": 0},
  "outputs": {"figure_svg": "figure.svg", "figure_png": "figure.png", "caption_txt": "caption.txt"},
  "uncertainty": ["1 unit(s) excluded from all groups (missing in at least one group)", "1 row(s) with missing values skipped"],
  "limits": [],
  "change_records": [],
  "summary": "n per group: Before=5, After=5",
  "elapsed_s": 2.4
}
```

数值精度：`center`/`lower`/`upper` 保留 6 位小数；绝对值 ≥10^5 或 <10^-3 时改为 4 位有效数字的科学计数法字符串（例如 `2.961e+05`）。`lower`/`upper` 在 `n<2` 时为 `null`。

## 6. 验收检查清单

- 输出目录存在且恰有 `figure.svg`、`figure.png`、`caption.txt`、`result.json` 四个文件。
- 解析 SVG 根节点 `width`/`height`（如 `235.275591pt`）换算为 cm：宽度与 `width_cm` 相差 ≤0.05，高度 ≤8。
- SVG 含 `<text>` 且不含 `<image>`；每个 `<text>` 的 `style` 中 `font-size` 在 6–8 之间，`font-family` 以 `Arial` 开头。
- 带 `id` 的元素按前缀统计：`pts-` 数量 = Σ`n`；`mean-` 数量 = `n>0` 的组数；`err-` 数量 ≥ `n≥2` 的组数；`pair-` 数量在配对时 = 各组共同的 `n`，非配对时为 0。
- SVG 文字包含所有组名（按顺序）、每组对应的 `n = <整数>`、以及 `y_label`。
- PNG 的 `pHYs` 换算为 600 ±2 dpi，宽度像素与 `width_cm / 2.54 * 600` 相差 ≤2。
- `caption.txt` 只出现一种误差线名称；`log` 含 `geometric mean`；含 `unit_name`；有技术重复时含 `Technical replicates`；配对时含 `paired` 与 `excluded`。
- `result.json` 的 `groups[i]` 与 `caption.txt`、图中 `n` 一致，`status` 为 `success` 或 `partial`。
