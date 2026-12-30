# 输出契约

`digitize.py <image> <meta.json> <outdir>` 在 `<outdir>` 下写出三个文件。

## data.csv

- 表头固定为 `series,x,y`；
- 每行一个数据点，`series` 为 meta 系列名或 `series_i`；
- x、y 为十进制或科学计数法数值；同一系列按 x 升序；
- 无数据时仍写出表头行。

## figure.svg

- 根元素 `<svg>`，含 `<title>`、`<desc>`、白色背景 `<rect id="background">`；
- `<g id="axes">` 内：`plot-frame`、`x-ticks`/`y-ticks`（`xtick-line-i`、`xtick-label-i` 等）、`x-axis-label`、`y-axis-label`、`figure-title`；
- `<g id="series">` 内每系列一个组：折线为 `<polyline id="series-<i>-<slug>" data-series="...">`，柱为若干 `<rect id="series-<i>-bar-<j>">`；
- `<g id="legend">` 内 `legend-swatch-i` 与 `legend-label-i`；
- 约束：**不得出现 `<image`**；全部文字为 `<text>`；数据对象为 `<polyline>` 或 `<rect>`。

## result.json

必含字段（None 统一写作 `"not_available"`，不含 null）：

| 字段 | 说明 |
|---|---|
| `status` | `ok`：标定非回退、至少一个系列有点、图表类型判定成功；否则 `partial` |
| `task` | 固定 `curve_image_data_recovery_and_editable_redraw` |
| `inputs` | 图片/meta 文件名、sha256、宽高、解码后端列表 |
| `chart_type` | `line` 或 `bar` |
| `calibration` | `frame_px`、`frame_mode`、`x`、`y` 各自的 `mode/kind/a/b/r2` 等 |
| `series` | 每系列：`name`、`color`、`color_source`、`chart_type`、`n_points`、`x_range`、`y_range`、`column_coverage` |
| `outputs` | `data_csv`、`figure_svg` 文件名 |
| `checks` | `svg_contains_image_element`、`svg_text_element_count`、`svg_polyline_count`、`svg_rect_count`、`csv_rows`、`series_found` |
| `uncertainties` / `limitations` / `notes` | 列表；无内容时为 `[]`（不写 null） |
| `method` | 管线步骤与「估读而非原始测量」声明 |

失败降级：图像解码失败、坐标框检测失败、无系列像素时仍写齐三件产出，`status=partial`，`limitations` 给出原因，进程返回码 0。
