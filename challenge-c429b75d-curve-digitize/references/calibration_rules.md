# 坐标标定规则

标定把像素坐标映射为数据值，优先级从高到低；每级都在 `result.json.calibration.<axis>` 写明 `mode` 与参数。

## 1. 数据模型

| kind | 定义 | 适用 |
|---|---|---|
| `linear` | 值 = a·像素 + b | 线性轴、高度比例轴、类别序号轴 |
| `log10` | log10(值) = a·像素 + b | 对数轴（要求 range 或刻度值全部 > 0） |

- x 像素增大 → 值增大（正常方向）；y 像素增大（向下）→ 值减小（负斜率）。
- 若 y 轴反向（上方为小值）不在默认范围；如遇此类图请在 meta 中给出带像素位置的刻度，或改用自备脚本。

## 2. 标定优先级

1. **`meta_tick_pixels`**：meta 的刻度条目同时含数值与像素位置（`pixel/px/position/pos`）。直接最小二乘拟合。
2. **`tick_matched`**：在坐标框外侧紧邻 4–6 px 的窄带里检测刻度短线（x 轴看框下 2–6 行，y 轴看框左 2–6 列），数量与 meta 刻度值个数一致时按下标配对拟合；拟合需 R² ≥ 0.999，否则进入下一级。
   - y 轴同时尝试正序与逆序配对，优先取斜率为负（值向上增大）的一组。
3. **`categorical_tick_matched`**：x 轴刻度只有标签没有数值时，把第 i 个刻度像素映射为序号 i（0 起），类别顺序写入 `calibration.x.categories`；`x` 列输出即为该序号。
4. **`range_frame`**：刻度匹配失败时，用 meta 的 `range/min+max/limits` 首尾对应坐标框边（y 的 `range[0]` 为框底、`range[1]` 为框顶）。只有确认轴 range 恰好铺满坐标框时才准确，因此同时写入一条 `uncertainties`。
5. **`normalized_fallback`**：既无可用刻度也无 range 时输出归一化比例（x 为 0–1，y 为底 0 顶 1），强制 `status="partial"`。

## 3. 刻度检测细节

- 刻度短线判定：窄带内暗色像素数 ≥ 带高/宽的一半；相邻列/行合并为一个刻度中心（取组中点）。
- 优先使用向外刻度（框下方/框左侧），数量不吻合且向内刻度更接近 meta 个数时改用向内刻度。
- 刻度上若叠有轴标题或图例文字，数量不匹配会自动退回 `range_frame`，不会硬配错误刻度。

## 4. 对数轴

- `scale` 命中 `log/log10/logarithmic/对数`（或 `log: true`）时启用。
- 拟合目标为 log10(刻度值)；range 模式下把 [range0, range1] 取对数后线性映射。
- 如果 range 含 0 或负值，`log10` 不可用，自动降级为线性并记录不确定性。

## 5. 验证建议

- 看 `calibration.x/y.mode` 是否为 `tick_matched` / `meta_tick_pixels` / `categorical_tick_matched`；
- 看 `r2` 与 `max_residual`（刻度匹配模式）；
- 拿 `data.csv` 的 x/y 范围与图中曲线端点核对是否落在轴的 range 内。
