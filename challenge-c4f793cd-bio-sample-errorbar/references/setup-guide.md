# 环境与依赖配置指南

本 Skill 只依赖本地运行时与本地 Python 库，不需要登录、账号、Token、网络或系统权限。运行 `python scripts/check_environment.py` 可只读检查并输出 `ready` / `needs_setup` / `partial` / `unavailable`；状态为 `ready` 时直接运行 `make_plot.py`，无需阅读本节。

## python-runtime

- 用途：执行 `make_plot.py` 与 `scripts/check_environment.py`，支撑全部功能（`sample-stats`、`figure-export`、`caption-result`）。
- 支持版本：Python 3.10 及以上（Windows、macOS、Linux）。
- 官方主页：https://www.python.org/
- 官方文档：https://docs.python.org/3/
- 下载地址：https://www.python.org/downloads/
- 登录网址：不需要
- Token/Key/OAuth 入口：不需要
- 登录后路径：不适用
- 权限与 scope：不需要额外权限，不访问系统配置或用户凭据。
- 配置步骤：
  1. 运行 `python --version`（或 `python3 --version`）确认版本不低于 3.10。
  2. 未安装或版本过低时，从 https://www.python.org/downloads/ 下载对应系统的官方安装包并按默认选项安装；Windows 安装时勾选加入 PATH。
  3. 重新打开终端，运行 `python scripts/check_environment.py`，确认 `python-runtime` 状态为 `ready`。
- 凭据存储：不适用，本 Skill 不读取、不写入任何凭据。
- 验证方式：`python --version` 输出版本号 ≥ 3.10；环境检查脚本中 `python-version` 检查为 `ready`。
- 过期、权限、额度处理：均不适用；如提示 `version_incompatible`，按上述步骤安装满足版本要求的 Python。
- 轮换和撤销：不适用，无凭据需要轮换或撤销；卸载 Python 前先确认其它项目不依赖它。
- 核验日期：2026-12-30

## matplotlib

- 用途：渲染 `figure.svg` 与 `figure.png`，支撑 `figure-export` 功能；`caption.txt` 与 `result.json` 不依赖它。
- 支持版本：matplotlib 3.5 及以上（随 Python 3.10+ 安装；任务评测环境已预装）。
- 官方主页：https://matplotlib.org/
- 官方文档：https://matplotlib.org/stable/
- 下载地址 / 安装说明：https://matplotlib.org/stable/install/index.html
- 登录网址：不需要
- Token/Key/OAuth 入口：不需要
- 登录后路径：不适用
- 权限与 scope：只写入当前 Python 环境的 site-packages；不需要管理员权限（建议在虚拟环境或用户级安装）。
- 配置步骤：
  1. 运行 `python scripts/check_environment.py`，查看 `matplotlib` 依赖的 `matplotlib-import` 检查项。
  2. 若为 `missing`，运行 `python -m pip install "matplotlib>=3.5"`。
  3. 再次运行 `python scripts/check_environment.py`，确认总体状态为 `ready`。
- 凭据存储：不适用，本 Skill 不读取、不写入任何凭据。
- 验证方式：`python -c "import matplotlib; print(matplotlib.__version__)"`；环境检查脚本中 `matplotlib-import` 为 `ready`。
- 过期、权限、额度处理：不适用；若提示 `version_incompatible`，升级到 3.5 或更高版本；若安装因权限失败，改用用户级安装或虚拟环境。
- 轮换和撤销：不适用，无凭据需要轮换或撤销；需要移除时执行 `python -m pip uninstall matplotlib`。
- 核验日期：2026-12-30

## 检查结果与降级行为

| 检查状态 | 含义 | 下一步 |
|---|---|---|
| `ready` | Python 3.10+ 与 matplotlib 3.5+ 均可用 | 直接运行 `python -X utf8 make_plot.py <raw.csv> <design.json> <输出目录>` |
| `needs_setup` | 缺少 Python 或 matplotlib | 按上方对应依赖的配置步骤安装后重检 |
| `partial` | 必需依赖可用，但存在非必需检查未就绪 | 核心流程可继续；向用户标注受影响功能 |
| `unavailable` | 版本不兼容、检查无法执行或清单异常 | 按提示修复环境后重检；若仍不可用，停止并说明 |

matplotlib 不可用时，`make_plot.py` 仍会写出 `caption.txt` 与 `result.json`（`status=partial`，`limits` 记录 `figure generation failed`，退出码 1），`figure.svg` / `figure.png` 缺失；此时不得向用户声称图稿已生成，应按本指南安装 matplotlib 后重跑。
