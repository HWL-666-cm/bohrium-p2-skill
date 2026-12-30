# curve-image-data-recovery-redraw

从 PNG/JPG 曲线图片恢复可辨认数据并重绘为可编辑 SVG 的 Skill 包。

## 快速开始

```bash
python3 digitize.py <image.png|jpg> <meta.json> <output_dir>
# 输出：output_dir/data.csv, output_dir/figure.svg, output_dir/result.json
```

- 仅依赖 Python 3 标准库；有 Pillow 时会自动用于读取图像。
- 所有运行脚本位于包根目录，与 `SKILL.md` 同级；入口为 `digitize.py`。
- 自测：`python3 run_selftest.py`（期望 `SELFTEST 5/5 passed`）。
- `data.csv` 表头固定 `series,x,y`；`figure.svg` 的文本是 `<text>`、数据对象是 `<polyline>`/`<rect>`，不含 `<image>`。

## meta.json

```json
{
  "title": "Decay and linear trend",
  "chart_type": "line",
  "x_axis": {"label": "Time", "unit": "min", "scale": "linear", "range": [0, 10], "ticks": [0, 2, 4, 6, 8, 10]},
  "y_axis": {"label": "Signal", "scale": "linear", "range": [0, 100], "ticks": [0, 25, 50, 75, 100]},
  "series": [{"name": "decay", "color": "#d62728"}, {"name": "linear", "color": "#1f77b4"}]
}
```

字段别名、对数轴/比例轴写法、分类刻度与缺省行为见 `SKILL.md` 与 `references/`。
