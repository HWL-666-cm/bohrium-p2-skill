---
name: scientific-statistics-auditable
description: 面向科研数据的可复核统计分析与结果解读 Skill。当任务要求对真实数据集（CSV/JSON/SQLite）做描述统计、假设检验、效应量、置信区间、多重比较校正、数据清洗留痕，并交付 result.json 与分析依据时调用。强调先读契约与真实数据、方法匹配前提、数字可复算、不编造结论。
---

# 科研统计分析与结果解读

## 适用场景与边界

把一份带真实字段、单位与缺失/异常情况的科研数据，变成**可复核的统计结论**：不仅给出数字，还要交代数字从哪来、怎么算、前提是否成立、不确定性有多大。

- **适用**：描述统计、组间/组内比较、相关与列联分析、正态性与方差齐性检验、效应量与置信区间、多重比较校正、SQLite/CSV/JSON 数据读取与口径核查。
- **不适用**：实验方案设计、样本量估算、论文写作与投稿、数据库运维与权限治理、用领域标签补造数据。
- **红线**：缺失值不是 0；异常值不能静默删除；不依据题面标签虚构观测值；不写预制备答；不把 `p < 0.05` 表述成「证明有效」。

## 强制五步流程

### 第 1 步：先读契约，再读数据

在 `/input` 下先读 `case.json` 与 `task.md`，逐项确认：

1. `case_id`（或 `id` / `caseId`）——必须原样写入最终 `result.json`。
2. `output_contract`——列出**每一个**输出字段名与含义；最终 `result.json` 必须逐字段真实填充，不得漏字段、不得留空占位。
3. 题目指定的数据文件、变量字典、单位、分组主键、清洗工单与特别限制。
4. 列出 `/input` 全部文件及其 SHA-256，记录真实文件清单；不要把文件名当成内容依据。

> 数据来源以实际文件和原论文为准。若题面标签与文件内容冲突，以文件为准并在 `uncertainty` 中写明冲突。

### 第 2 步：真实载入与清洗留痕

用 `scripts/stats_engine.py` 自动识别 CSV/TSV/JSON/JSONL/SQLite/XLSX，并逐列输出 `dataset_profiles`：

- 每列记录 dtype、非空数、缺失数、缺失率、唯一值数；数值列另记均值、标准差、中位数、四分位、IQR 栅栏与 IQR 异常点个数。
- 整行重复按全部字段哈希检测，记录首次出现行号；**默认只标记、不擅自合并**，除非工单明确给出去重主键。
- SQLite 使用只读 URI 打开，枚举全部表名与字段，明确记录采用了哪张表。
- 缺失与异常的处理原则：保留原始值快照，所有变更写入 `change_records`；不推断总体统计量，不填补无法由字典或工单支持的缺失值。

### 第 3 步：方法匹配前提（决定分数高低的关键）

按数据类型和研究设计选方法，而不是默认套 t 检验：

| 情形 | 首选 | 前提与替代 |
|---|---|---|
| 两组独立、近似正态、方差齐 | Student t | 方差不齐或样本量不等 → **Welch t**（默认优先 Welch） |
| 两组独立、明显偏态/小样本/离群 | Mann–Whitney U | 同时报告秩二列相关效应量 |
| 三组及以上独立 | 单因素 ANOVA | 正态性或方差齐不满足 → Kruskal–Wallis |
| 配对观测 | 配对 t / Wilcoxon 符号秩 | 先检验差值分布 |
| 两个连续变量 | Pearson（线性、近似正态） | 单调非线性或离群 → Spearman |
| 两个分类变量 | 卡方独立性 + Cramér's V | 最小期望频数 < 5 时标注不可用或改 Fisher |
| 正态性 | Shapiro–Wilk（n ≤ 5000）+ 偏度/峰度 | 不以「p ≥ 0.05」单独证明正态，结合 Q-Q 与样本量 |
| 方差齐性 | Levene（中位数中心） | 稳健于非正态 |

每次检验同时报告：**n、统计量、自由度、双侧 p 值、效应量（Cohen's d / Hedges' g / η² / ε² / r / Cramér's V）、95% 置信区间（t 区间 + 4000 次百分位 bootstrap）**。

多组/多指标重复检验时，必须做 **Holm 与 Benjamini–Hochberg FDR** 校正，并把校正前后结论一并给出。

### 第 4 步：运行确定性引擎并自检

```bash
python3 /skills/weekly-skill/scripts/stats_engine.py \
  --case /input/case.json --input-dir /input --out /app/output --seed 20261202
```

若技能安装路径不同，先把 `scripts/stats_engine.py` 复制到 `/app/work/` 再执行。固定随机种子 `20261202`，确保同一输入两次运行得到同一组数字。

引擎完成后逐项自检（任一失败即降级为 `status: partial` 并说明，不伪造）：

- `result.json` 存在且为合法 JSON，`case_id` 与输入一致；
- `output_contract` 的每个字段都在 `result.json` 中出现且非空或有明确 `not_applicable` 理由；
- 描述统计的 n 之和与原始有效记录数一致；均值/标准差与独立复算一致；
- 每个 p 值落在 [0, 1]，置信区间下界 ≤ 上界；
- `sources` 中每个 SHA-256 与 `/input` 实际文件一致；
- `uncertainty`、`change_records` 真实反映缺失、异常、前提违背与口径限制。

### 第 5 步：写成能被人读懂的结论

`/app/output/analysis_summary.md` 用中文写清：

1. 数据来源与口径（文件、行数、单位、分组字段）；
2. 描述统计要点（中心、离散、缺失与异常）；
3. 检验方法与选择理由（前提检验结果）；
4. 效应量与置信区间，而不只是 p 值；
5. 结论边界：样本量、假设是否成立、多重比较后的稳健性、不能推断什么。

表述规范：写「在 α=0.05 下拒绝原假设，效应量 d=0.62（95% CI [0.21, 1.03]），提示存在中等差异」，**不写**「证明有效」「显著即重要」。

## 异常处理矩阵

| 情况 | 处理 |
|---|---|
| 样本量 < 2 或组内方差为 0 | 明确标注 `insufficient_n` / 零方差，不输出伪 p 值 |
| 正态性违背 | 切换 Welch / Mann–Whitney / Kruskal–Wallis，并在报告中说明 |
| 缺失率过高（> 30%） | 报告缺失模式与影响范围，不插补、不据此下结论 |
| 字段单位不明 | 记录原始单位，不做猜测性换算，列入 `uncertainty` |
| SQLite 连接失败或表为空 | 记录错误与只读检查过程，尝试其他数据源，不编造表内容 |
| 引擎依赖缺失 | 纯标准库回退仍可产出描述统计与 t/F/卡方近似；在 `method` 中如实标注 |
| 超时或预算接近上限 | 先落盘一版合法 `result.json` 与 `provenance.json`，再增量改进 |

## 交付清单

`/app/output/` 下至少包含：`result.json`（含全部 `output_contract` 字段与 `case_id`）、`provenance.json`、`descriptive_statistics.json`、`analysis_summary.md`。提交包本身只放文本资源（`SKILL.md`、`scripts/*.py`、`references/*.md`、`examples/*.json`、`SUBMISSION.md`、`GITHUB_URL.txt`），不含运行结果或二进制文件。
