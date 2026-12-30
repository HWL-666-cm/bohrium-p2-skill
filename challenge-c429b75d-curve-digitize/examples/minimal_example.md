# 最小示例

```bash
python3 scripts/digitize.py examples/line_log.jpg examples/meta_linear_example.json /tmp/out
```

（示例图片不在提交包内；请用平台提供的测试图片或任意自备的 PNG/JPG 折线图/竖棒图。）

预期终端摘要：

```json
{"status": "ok", "chart_type": "line", "series": ["decay", "linear"], "csv_rows": 48}
```

输出文件：

- `/tmp/out/data.csv`

```csv
series,x,y
decay,0.0196078,84.3421
decay,0.45098,75.5263
...
```

- `/tmp/out/figure.svg`：包含 `<text>` 坐标轴标签/刻度、`<polyline id="series-0-decay">`、`<polyline id="series-1-linear">`、图例与 `<desc>`，不包含 `<image>`。
- `/tmp/out/result.json`：`status`、`chart_type`、`calibration`、`series`、`checks`、`uncertainties`、`limitations`、`method`。

需要让脚本只读检查时：

```bash
python3 - <<'PY'
import json, xml.etree.ElementTree as ET
r = json.load(open('/tmp/out/result.json', encoding='utf-8'))
print(r['status'], r['checks'])
ET.parse('/tmp/out/figure.svg')
PY
```
