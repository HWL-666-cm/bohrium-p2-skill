# 统计口径与边界规则

本文件是 `make_plot.py` 的算法依据，用于核对数值与解释异常结果。所有规则只使用 `design.json` 给出的信息，不引入额外统计方法。

## 1. 单位层级

- 一行 `raw.csv` 是一次测量（可能是某个技术重复）。
- `columns.technical` 非空时，同一个 `(group, unit)` 下的多行是该个体（独立生物学单位）的技术重复；`technical` 为 `null` 时每行即一个个体的一次测量。
- 非配对设计（`paired=false`）：`unit` 编号只在组内唯一，聚合键是 `(group, unit)`，不同组的同名编号互不相关。
- 配对设计（`paired=true`）：`unit` 编号用于跨组匹配，同一个体必须在每个目标组都有有效聚合值。

## 2. 行级清洗顺序

1. 以 `utf-8-sig` 打开 CSV（自动去掉 BOM）；列名去掉两端空白；缺失的字段按空串处理。
2. 取 `columns.group` 列，去掉两端空白；不在 `design.groups` 中的行计入 `rows_group_excluded` 并跳过。
3. 取 `columns.value` 列；空串或 `NA`、`nan`、`N/A`、`null`、`none`、`-`（大小写不敏感）视为缺值，计入 `rows_missing_value`。
4. `float()` 解析失败或结果为 `inf`/`nan` 的行计入 `rows_invalid_value`。
5. 取 `columns.unit` 列并去掉两端空白；为空时用 `row<行号>` 作为临时编号，并计入 `rows_unit_missing`。
6. 有效行按 `(group, unit)` 追加原始测量值，`rows_used` 加一。

`result.json` 的 `inputs` 记录以上计数，`rows_total = rows_used + rows_missing_value + rows_invalid_value + rows_group_excluded`（`rows_invalid_value` 与缺值互斥）。

## 3. 聚合与计算顺序

顺序固定，不可交换：

1. **技术重复聚合**到个体：
   - `scale=linear`：取原始值的算术平均；
   - `scale=log`：对每个原始值取 `log10` 后再取算术平均；≤0 的原始值无法取对数，直接丢弃并计数，写入 `uncertainty`。若某个体所有值都 ≤0，该个体不进入后续步骤。
2. **配对剔除**（仅 `paired=true`）：若某个体在任一目标组没有聚合值，则从所有组剔除；剔除的个体数写入 `uncertainty`。
3. **组内统计**（全部在分析尺度上计算）：
   - `n` = 组内个体数；
   - 中心值 `m` = 组内个体的算术平均（`log` 口径下是 log10 值的算术平均，换回原单位即几何均值）；
   - `SD = sqrt(Σ(x_i - m)^2 / (n - 1))`（`ddof=1`，仅 `n ≥ 2` 时有定义）；
   - `SEM = SD / sqrt(n)`；
   - `CI95 = t(0.975, n - 1) * SD / sqrt(n)`，其中 `t(0.975, n-1)` 为双侧 95% 的 Student t 临界值。
4. **换算到显示尺度**：
   - `linear`：`center = m`，`lower = m - e`，`upper = m + e`；个体点值 `= 聚合值`；
   - `log`：`center = 10^m`，`lower = 10^(m - e)`，`upper = 10^(m + e)`；个体点值 `= 10^聚合值`。
5. **样本量不足**：`n = 1` 时不计算误差线（`lower`/`upper` 为 `null`，图中只有点和中心标记），`limits` 记录原因，`status=partial`；`n = 0` 时不画点与中心标记，仍保留组名与 `n = 0`，`status=partial`。

## 4. t 临界值表

脚本内置双侧 95% t 临界值：df = 1…30、40、60、120、10^9 的精确值（例如 df=1: 12.7062，df=2: 4.3027，df=3: 3.1824，df=4: 2.7764，df=5: 2.5706，df=10: 2.2281，df=20: 2.0860，df=30: 2.0423，df≥10^6: 1.9600）。表外自由度按 `1/df` 线性插值，与常见统计软件差异小于 10^-3。

## 5. 算例

**线性 + SEM + 技术重复（非配对）**

| 组 | 个体 | 原始行 | n | center | lower | upper |
|---|---|---|---:|---:|---:|---:|
| Vehicle | M1–M6 | 每只 2–3 个 well；M6 的 B 孔为 NA | 6 | 109.805556 | 106.167176 | 113.443936 |
| LPS | M1–M6 | 含 `1.2e3`、`1.15e3` 科学计数法 | 6 | 1010.555556 | 923.118100 | 1097.993011 |
| LPS + Dex | M1–M5 | 组名两端有空格；M1–M5 各 2 个 well | 5 | 193.300000 | 179.012243 | 207.587757 |

Vehicle 的 `analysis_error = 3.63838` 即 SEM；`center_analysis` 与 `center` 相同。`Naive` 组不在 `design.groups` 中，其 2 行被排除并写入 `uncertainty`。

**对数 + SD + 配对（无技术重复）**

Before 组个体值 20, 80, 40, 160, 320；After 组 160, 320, 640, 1280, 160；P5 的 After 为 NA。P5 在两组整体剔除后 `n = 5`。

- Before：log10 均值 1.903090 → `center = 80.0`；log10 尺度 SD 0.475970 → 区间 10^(1.427120)…10^(2.379060) = 26.737437…239.364754。
- After：log10 均值 2.565356 → `center = 367.583474`；区间 148.888407…907.509274。

**对数 + CI95 + 配对 + 技术重复**

Day 0 / Day 7 / Day 14 三组，每只患者每时间点 2 个技术重复；P4 的 Day 14 两行均为 NA。剔除 P4 后每组 `n = 4`：Day 0 中心 32686.196370（3608.179234–2.961e+05），Day 7 中心 6817.316199（786.290990–59107.634105），Day 14 中心 950.332449（149.715644–6032.313941）。

## 6. 边界处理

| 情况 | 处理方式 | 记录位置 |
|---|---|---|
| BOM、组名前后空格、表头空格 | 自动清理，不改变分组身份 | 无 |
| 缺值空串 / `NA` / `nan` / `N/A` / `null` / `none` / `-` | 跳过该行 | `inputs.rows_missing_value`、`uncertainty` |
| 非数值或 `inf` | 跳过该行 | `inputs.rows_invalid_value`、`uncertainty` |
| 组不在 `design.groups` | 整行排除，不参与任何组 | `inputs.rows_group_excluded`、`uncertainty` |
| `unit` 为空 | 该行独立成体，编号 `row<行号>` | `inputs.rows_unit_missing` |
| 无 `technical` 列但同个体多行 | 仍按个体聚合（linear 算术平均，log 先取 log10 再平均） | 正常计算 |
| `scale=log` 出现 ≤0 的测量 | 丢弃该测量并计数 | `uncertainty` |
| 配对设计某个体缺任一组 | 所有组一起剔除 | `uncertainty` |
| 某组 `n = 1` | 不画误差线，`lower`/`upper` 为 null | `limits`，`status=partial` |
| 某组 `n = 0` | 只保留组名与 `n = 0` 标注 | `limits`，`status=partial` |
| 组数 ≥5 或最长组名 >14 字符 | x 轴标签旋转 28°，`n = …` 自动移到最低标签下方 | 无 |
| `width_cm` 超出 2–30 | 绘图抛错，降级为只写 `caption.txt` 与 `result.json`（`status=partial`） | `limits`、`stderr` |

## 7. 明确不做

- 不剔除离群值、不做插补、不做数据变换以外的归一化。
- 不做正态性检验、方差齐性检验、显著性检验或 p 值标注，不绘制显著性括号或星号。
- 不添加趋势线、拟合曲线或平滑。
- 不改变 `design.groups` 的顺序，不合并组，不改写 `y_label`。
