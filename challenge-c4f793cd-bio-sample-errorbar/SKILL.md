---
name: bio-sample-errorbar
description: "把生物实验原始测量表（raw.csv）按实验设计（design.json）汇总并绘制带个体散点、均值、误差线和样本数的统计图：先聚合技术重复、按配对规则剔除缺失个体，再按线性或 log10 口径计算每组 n、中心值（算术均值/几何均值）与 SD、SEM 或 95% CI，运行 make_plot.py 生成 figure.svg（Arial、6-8 pt、gid 前缀 pts/mean/err/pair）、600 dpi 的 figure.png、英文 caption.txt 与 result.json。适用于用户要求把小鼠、细胞、患者等实验数据做成带误差线和 n 的 SCI 风格统计图、核对技术重复与独立生物学样本、处理配对数据或输出可编辑矢量图与英文图注的场景，如“把这批小鼠原始数据做成带误差线的图”“先按技术重复算个体均值再画图”“生成带 n 和 SEM 的统计图并写英文图注”。不用于显著性检验、p 值计算或曲线拟合。"
version: 1.0.0
agent_created: true
---

# 生物实验样本计数与误差线作图

按 `design.json` 的实验设计，把 `raw.csv` 长表汇总为每个实验组的有效样本数、中心值与误差线，并输出可编辑矢量图、600 dpi 位图、英文图注和结果记录。

## 何时使用

- 用户给出生物实验的原始测量长表（每组多个独立个体，可能含技术重复）和实验设计说明，要求绘制带个体散点、均值、误差线与 `n` 的统计图。
- 需要区分技术重复与独立生物学个体，按配对或非配对规则处理缺失个体，或按线性 / 对数（log10）口径计算中心值与误差线。
- 需要同时得到 `figure.svg`、`figure.png`、`caption.txt`、`result.json` 四个产物。

不适用：显著性检验或 p 值计算；推断 `design.json` 未给出的统计方法；与实验统计图无关的绘图任务。

## 输入

| 输入 | 说明 |
|---|---|
| `raw.csv` | UTF-8（可带 BOM）长表，列由 `design.columns` 映射；组名两端可能有空格；缺值可能是空、`NA`、`nan`；数值可为科学计数法 |
| `design.json` | `columns`（`group`/`unit`/`technical`/`value`）、`groups`（作图顺序，未列出的组剔除）、`paired`、`error_bar`（`SD`/`SEM`/`CI95`）、`scale`（`linear`/`log`）、`y_label`、`unit_name`、`width_cm` |
| 输出目录 | 由调用方或任务书指定；不存在时脚本自动创建 |

`technical` 为 `null` 表示没有技术重复；`paired=true` 表示同一个体在多个组各有一个值。

## 标准流程

1. 定位三个参数：`raw.csv` 路径、`design.json` 路径、输出目录。路径可以是绝对路径，也可以是相对当前工作目录的路径。
2. 在 Skill 根目录或任意目录执行脚本（三个文件均位于与 `SKILL.md` 同级的根目录，脚本不依赖当前工作目录）：

   ```bash
   python -X utf8 make_plot.py <raw.csv> <design.json> <输出目录>
   ```

   如果需要先确认运行环境：

   ```bash
   python scripts/check_environment.py
   ```

3. 查看退出码与 stderr：
   - `0`：四个输出文件均已写出。若 `result.json` 的 `status` 为 `partial`，把 `limits` 与 `uncertainty` 如实转告用户。
   - `1`：输入无法解析，或绘图失败。失败时 `caption.txt` 与 `result.json` 仍会写出（`status=partial`，原因在 `limits`）；按提示修复后重跑。
   - `2`：参数个数不对、`design.groups` 为空，或缺少必需字段；按标准流程第 2 步修正调用或设计文件。
4. 检查输出目录中四个文件都存在且非空：`figure.svg`、`figure.png`、`caption.txt`、`result.json`。
5. 向用户汇报时直接引用 `result.json` 的 `groups`（每组 `n`、`center`、`lower`、`upper`）与 `status`，不要手工重算或改写数值。

## 必须遵守的规则

- 严格使用 `design.json` 给出的 `groups` 顺序、`paired`、`error_bar`、`scale`、`y_label`、`unit_name`、`width_cm`；不更改统计口径，不新增显著性检验或 p 值。
- 技术重复先聚合到独立个体：`linear` 对原始值取算术平均，`log` 对原始值取 `log10` 后取算术平均；再按个体计算 `n`、中心值与误差线。
- `paired=true` 时，任一目标组缺少有效数据的个体在全部组中剔除；非配对时个体编号只在组内唯一，不要跨组匹配。
- 误差线：`SD` 为样本标准差（`ddof=1`），`SEM = SD / sqrt(n)`，`CI95 = t(0.975, n-1) * SD / sqrt(n)`；三者都在分析尺度（`log` 时为 log10 尺度）计算，再换回原单位显示。
- 图稿契约（Arial、6–8 pt、`svg.fonttype='none'`、宽 `width_cm` ±0.05 cm、高 ≤8 cm、`gid` 前缀 `pts`/`mean`/`err`/`pair`、图注只出现一种误差线表述）由脚本保证，不要手工改图或改图注来绕过。
- 不要编辑脚本生成的 `figure.svg` 文本节点或 `gid`；需要改设计时改 `design.json` 后重跑。

## 产物与验收

| 文件 | 关键验收点 |
|---|---|
| `figure.svg` | 宽 `width_cm`，高 ≤8 cm；含 `<text>`、无 `<image>`；文字 6–8 pt、Arial；组名按序；每组附近 `n = <整数>`；`pts` 数量等于总 `n`，`mean` 每组一个，`err` 每组一个（n≥2），`pair` 仅配对设计且等于保留个体数 |
| `figure.png` | 600 dpi；宽度像素约为 `width_cm / 2.54 * 600` |
| `caption.txt` | 英文；写明中心度量（`log` 必须含 `geometric mean`）；只含一种误差线表述；含 `unit_name`；有技术重复、配对时写明聚合与剔除规则 |
| `result.json` | `status` 为 `success` 或 `partial`；`groups` 的 `n`/`center`/`lower`/`upper` 与图、图注一致；异常写入 `uncertainty` / `limits` |

完整字段与示例见 `@references/figure-contract.md`；统计口径、边界与算例见 `@references/statistical-rules.md`；环境安装见 `@references/setup-guide.md`。

## 质量自查

- [ ] 退出码为 0（或已按提示修复后重跑），输出目录恰有四个文件且非空。
- [ ] `figure.svg` 的宽度（cm）与 `width_cm` 相差不超过 0.05，高度不超过 8。
- [ ] `caption.txt` 只出现一种误差线名称；`log` 口径包含 `geometric mean`。
- [ ] 所有目标组都出现在图中且顺序与 `design.groups` 一致；每个有数据的组都标了 `n = <整数>`。
- [ ] `result.json` 的 `groups` 与 `caption.txt`、图中 `n` 一致；被剔除的行数、个体数写在 `uncertainty`。
- [ ] 没有把非目标组计入统计，没有把技术重复当成独立个体。

## 停止条件

- 缺少 `raw.csv`、`design.json`，或输出目录不可写：停止并说明缺少的路径，不要猜测数据。
- `design.json` 缺少 `columns.group` 或 `columns.value`，或 `groups` 为空：停止，要求修正设计文件。
- `scale=log` 时某组全部测量值 ≤0，或某组 `n=0`：脚本已标 `partial` 并在 `limits` 说明；如实转告用户，不要用替代数值补画。
- `matplotlib` 不可用且无法安装：只交付 `caption.txt` 与 `result.json`（`status=partial`），明确说明图稿未生成，不得伪造 `figure.svg` / `figure.png`。

## 环境与降级

- 依赖 Python 3.10+ 与 `matplotlib` 3.5+；`scripts/check_environment.py` 输出 `ready` / `needs_setup` / `partial` / `unavailable`。
- 安装、验证与恢复步骤见 `references/setup-guide.md`；不联网、不需要账号或凭据。
- matplotlib 缺失时脚本仍写出 `caption.txt` 与 `result.json`，并在 `limits` 记录原因。
