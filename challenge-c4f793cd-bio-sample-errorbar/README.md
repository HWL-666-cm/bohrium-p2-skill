# bio-sample-errorbar

把生物实验原始测量长表（`raw.csv`）按实验设计（`design.json`）汇总并绘制带个体散点、均值、误差线与样本数的统计图的 Skill 包。

## 快速开始

```bash
python3 make_plot.py <raw.csv> <design.json> <output_dir>
# 输出：output_dir/figure.svg, figure.png, caption.txt, result.json
```

- 入口 `make_plot.py` 位于包根目录，与 `SKILL.md` 同级。
- 运行依赖 Python 3.10+ 与 matplotlib（无 matplotlib 时降级写出 `caption.txt` 与 `result.json`，退出码 1）。
- 环境检查：`python3 scripts/check_environment.py`；最小可运行示例见 `assets/example/`。
- 统计规则见 `references/statistical-rules.md`，图稿契约见 `references/figure-contract.md`，安装说明见 `references/setup-guide.md`。

## example

```bash
python3 make_plot.py assets/example/raw.csv assets/example/design.json <output_dir>
```

`assets/example/design.json` 给出 linear / SEM / 非配对 / 带技术重复的最小配置；`raw.csv` 为对应的 9 行测量表。
