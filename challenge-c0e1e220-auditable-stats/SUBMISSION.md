# 提交说明：科研统计分析与结果解读 Skill

## 好任务

科研数据分析里，算出一串数字并不难，难的是让数字站得住：缺失值是否被当成 0、异常值是否静默删除、三组数据是否误套两样本 t 检验、只报 p 值不报效应量与置信区间、换台机器跑不出同一组结果。本课题要求把「给出结果」和「保留计算依据」做成Agent可稳定复现的能力，直接对应真实科研流程中的可复核性需求。

## 好作品

交付一个纯文本、可直接安装的 Skill，核心是 `scripts/stats_engine.py` 确定性统计引擎与 `SKILL.md` 五步强制流程：

1. **先读契约再读数据**：从 `/input/case.json` 动态提取 `case_id` 与 `output_contract`，逐字段真实填充 `result.json`；不写预制备答。
2. **真实载入与留痕**：支持 CSV/TSV/JSON/JSONL/SQLite/XLSX，逐列记录缺失、异常、重复与 SHA-256 来源；保留原始值快照，变更写 `change_records`。
3. **方法匹配前提**：正态性（Shapiro–Wilk + 偏度/峰度）、方差齐性（Levene）先行，再在 Welch t / Student t / Mann–Whitney U / ANOVA / Kruskal–Wallis / Pearson / Spearman / 卡方之间选择；默认优先 Welch。
4. **效应量与不确定性**：每次检验同时报告 n、统计量、自由度、双侧 p、Cohen's d / Hedges' g / η² / Cramér's V、t 区间与 4000 次 bootstrap 95% CI；多重比较做 Holm 与 Benjamini–Hochberg 校正。
5. **确定性与自检**：固定种子 20261202，纯标准库回退（无 scipy 时仍可算 t/F/卡方），逐项校验 n、p 值范围、CI 顺序、契约字段与文件哈希，失败即降级为 `partial` 并如实说明。

`references/statistics-rules.md` 提供方法决策树与报告禁忌，`examples/demo_case.json` 给出最小调用示例并标明为示意。

## 好效果

与基础 Agent 的典型差异：

- 基础 Agent 常直接对含缺失/异常的原始列求均值、默认三组套 t 检验、只报 p 值；本 Skill 强制先做列画像与前提检验，再按前提切换稳健/非参数方法。
- 输出从「一段结论文字」变为 `result.json`（契约全字段）+ `provenance.json` + `descriptive_statistics.json` + `analysis_summary.md`，任意数字可沿字段、规则与输入文件哈希回溯。
- 固定种子与标准库回退保证跨环境复跑得到同一组数字；平台可在相同案例、相同权限下用加载/不加载两组输出直接对照验证增益。

## 资源与限制

- 提交包仅含 UTF-8 文本，≤ 50 文件、总计 < 2MB，无二进制、无符号链接、无凭证。
- 不负责实验方案设计、样本量估算、论文写作与投稿；缺失率过高、单位不明或前提严重违背时会明确写入 `uncertainty` 而不强行下结论。
