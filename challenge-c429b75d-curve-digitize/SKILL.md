---
name: curve-image-data-recovery-redraw
description: 从 PNG/JPG 曲线图（折线图/竖棒图）与配套 meta.json 恢复可辨认数据并重绘为全可编辑 SVG。覆盖坐标框与刻度检测、线性/对数/比例纵轴标定、按系列颜色分离像素、data.csv 与 result.json 输出，并明确标注估读与局限。不适用：三维曲面、散点云、地图、自然照片或需要找回已丢失原始测量值的场景。
---

# 曲线图片的数据恢复与可编辑重绘

## 1. 任务边界

- **输入**：一张 PNG 或 JPG 的二维折线图或竖棒图，外加一份 `meta.json`（坐标刻度、轴类型、轴名称、系列名称/颜色/图表类型）。
- **输出**：`data.csv`（表头固定 `series,x,y`）、`figure.svg`（文字为真 `<text>`，数据为真 `<polyline>`/`<rect>`，不含 `<image>`）、`result.json`。
- **明确不做**：不把原图位图嵌入 SVG 冒充矢量；不把估读值说成原始测量记录；不扩展到位图矢量化、照片、三维图或地图。
- 恢复值是**从像素估读**的结果。任何不确定都要写进 `result.json.uncertainties` 与 `limitations`，不隐瞒。

## 2. 包内分工

所有运行脚本都直接位于包根目录，与 `SKILL.md` 同级。评测器按 `digitize.py <图片> <meta.json> <输出目录>` 直接调用根目录入口，不需要进入任何子目录，也不需要另写脚本替代。

| 文件 | 作用 |
|---|---|
| `digitize.py` | 唯一入口：`digitize.py <图片> <meta.json> <输出目录>` |
| `imgio.py` | 图像读取：Pillow → 内置纯 Python PNG/JPEG 解码 → 外部命令逐层回退 |
| `png_codec.py` | 纯标准库 PNG 解码（另提供测试用编码） |
| `jpeg_codec.py` | 纯标准库 baseline JPEG 解码（SOF0/SOF1） |
| `meta_norm.py` | 容忍别名/嵌套/多种颜色写法的 meta.json 规范化 |
| `plot_rules.py` | 坐标框、刻度、标定、系列颜色分离、逐列采样与折线/竖棒提取 |
| `svg_writer.py` | 生成可编辑 SVG（坐标轴、刻度文本、图例、曲线/柱） |
| `run_selftest.py` | 合成图端到端自测（5 个用例） |
| `references/` | 标定规则、提取规则、输出契约、失败—对策表 |
| `examples/` | meta 示例与最小运行示例 |

## 3. 运行步骤

```bash
# 1) 在包根目录直接运行（无需预装任何第三方库）
python3 digitize.py <image.png|jpg> <meta.json> <out_dir>

# 2) 检查产出
ls <out_dir>/data.csv <out_dir>/figure.svg <out_dir>/result.json
python3 -c "import json;d=json.load(open('<out_dir>/result.json'));print(d['status'],d['checks'])"
```

终端会打印一行 JSON 摘要（`status` / `chart_type` / `series` / `csv_rows`）。脚本总是写出三件产出；即使解码或检测失败，也会以 `status="partial"` 记录原因，而不是只抛异常退出。

验证自测：

```bash
python3 run_selftest.py          # 期望输出 SELFTEST 5/5 passed
```

## 4. 处理流程与判断规则

1. **读 meta**：`meta_norm.normalize_meta` 把 `x/x_axis/xaxis`、`y/y_axis`、`series/curves/lines/bars`、`color/colour/hex`、`scale/type/log`、`ticks/labels/categories`、`range/limits/min+max` 等写法统一成一套结构；被兼容的假设记入 `notes`。
2. **读图**：`imgio.load_image` 依次尝试 Pillow、内置 PNG/JPEG 解码器、外部解码命令；每层失败原因都记录，不伪装成功。
3. **找坐标框**：在「暗色且低饱和」像素里找长横线/竖线，合并相邻行/列成轴线；`底=最长横线`、`左=最左竖线`，`顶/右`可缺省（L 形坐标轴用左轴的纵向跨度与底轴的横向跨度补齐）。找不到暗色轴线时，退回用「非背景色长线」（浅灰网格/轴线）再找一次。
4. **标定坐标轴**（优先级从高到低，详见 `references/calibration_rules.md`）：
   - `meta_tick_pixels`：meta 同时给了刻度值与像素位置；
   - `tick_matched`：检测底部/左侧刻度短线，数量与 meta 刻度值一致时做最小二乘拟合（x 必须正斜率；y 取负斜率方向，拟合 R²≥0.999 才采用）；
   - `categorical_tick_matched`：x 刻度只有类别标签无数值时，用刻度像素把 x 映射为 0 起类别序号（标签顺序写入 `calibration.x.categories`）；
   - `range_frame`：刻度未匹配时，用轴 range 的首尾对应坐标框边；
   - `normalized_fallback`（仅在无刻度无数值时）：归一化像素比例，`status` 必为 `partial` 并在 `uncertainties` 说明。
   - y 轴 `scale: log` 时在 log10 空间线性拟合/映射；`scale: fraction` 等价于范围 0–1 的高度比例。
5. **系列分离**：优先用 meta 里的系列颜色；缺失时从坐标框内统计非中性色的主色簇并按簇生成 `series_1..N`（在 `notes` 标注来源）。每个像素按到最近系列色的距离归类，容差根据与背景/其它系列色的分离度自适应。
6. **提取数据**：
   - 折线：逐像素列取该系列色块的中心 y（多段时按前一列位置跟踪，避免串到图例或重影），再按像素坐标用 RDP（ε=0.75 px）简化；近似直线时保底均匀采样到 24 点，保证 CSV 可供检查。
   - 竖棒：按列连通性切出每根柱，柱中心为 x，柱顶为 y，柱宽不参与数值。
   - `chart_type` 缺省时按「每列色块厚度 ≥4px 的列占比 >0.55 → 竖棒，否则折线」判定并标注。
7. **重绘 SVG**：坐标范围优先取 meta 的 range，其次取数据范围加边距；刻度优先取 meta 刻度，否则 nice ticks（对数轴取十进制幂次）；系列按原色绘制，文本全部 `<text>`，带 `id`（`x-axis-label`、`ytick-label-0`、`series-0-<slug>`、图例 `legend-label-0` 等）便于编辑与机器检查。
8. **写 result.json**：不含任何 `null`（缺省写 `"not_available"` 或 `"not_reported"`），附 `checks`（`svg_contains_image_element=false`、`svg_text_element_count`、`csv_rows`、`series_found`）与 `calibration`、`series`、`notes`、`uncertainties`、`limitations`。

## 5. 契约与硬规则

- `data.csv` 表头必须恰为 `series,x,y`，每行一个数据点；同一系列按 x 升序。
- `figure.svg` 中**不得出现 `<image`**，文本必须是 `<text>`，曲线必须是 `<polyline>`，柱必须是 `<rect>`。
- 任何失败/缺省都必须显式写进 `result.json`（`status=partial` + `limitations`），不得写成空对象或臆造数据。
- 不使用外部网络、不调用生图模型；运行只依赖 Python 3 标准库（有 Pillow 时自动加速 JPEG）。
- 不在任何文件里写入账号、令牌或密钥。

## 6. 常见情形速查（详见 `references/failure_matrix.md`）

| 情形 | 处理 |
|---|---|
| meta 用 `curves/label/colour` 等别名 | 规范化层兼容，并记 `notes` |
| 系列色未给出 | 主色聚类发现，命名 `series_i` |
| 对数 y 轴 | 在 log10 空间拟合，刻度按十次幂重画 |
| 只有左/下轴（L 形） | 用轴线跨度补齐框 |
| 只有浅灰网格、无黑轴线 | 非背景长线回退检测 |
| 柱子分类轴（无数字 x） | x 输出 0 起类别序号，顺序记入 `categories` |
| 曲线被图例/文字遮挡或两色相近 | 按列跟踪 + 最近色归类；写 `uncertainties` |
| 渐进式 JPEG / 不支持的位深 | 内置解码报错 → 外部命令回退；仍失败则 `partial` + 原因 |
| 只有图片没有 meta | 以默认线性轴 + 像素发现颜色运行，`partial` 并说明 |

## 7. 适用与限制

- 适用：单坐标系（或可辨主坐标系）的二维折线图与竖棒图；线性 x 轴；线性/对数/高度比例 y 轴；1–8 个颜色可分的系列；坐标框与刻度可辨认的 PNG/JPG。
- 限制：双 y 轴、堆叠柱、误差线/置信带、散点重叠、子图多面板、曲线颜色与图例文字混排的图不在保证范围；像素估读精度通常为坐标轴范围的 ±0.5–1%，受抗锯齿与线宽影响。
