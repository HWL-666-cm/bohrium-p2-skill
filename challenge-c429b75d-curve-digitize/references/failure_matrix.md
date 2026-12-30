# 失败—对策表

| 失败现象 / 风险 | 触发原因 | 处理与证据 |
|---|---|---|
| `ValueError: no frame could be detected` | 图无坐标轴黑线（浅灰网格/无框） | 已实现回退：用非背景色长线检测；仍失败则 `partial` 并写 `limitations` |
| 刻度匹配失败、`mode=range_frame` | 刻度线被文字遮挡/数量不符/无刻度线 | 自动退回 range 对应框边，并写 `uncertainties`；若轴 range 未铺满坐标框会有系统偏差 |
| y 轴方向反了 | 刻度配对顺序错误 | 已修复：y 轴拟合只接受负斜率（值向上增大）；x 轴要求正斜率 |
| 对数轴数值异常 | range 含 0/负值，或刻度值 ≤0 | 检查 `calibration.y.kind`；非法时降级为线性并在 `notes` 说明 |
| 系列取不到点 | 颜色不在 meta、颜色与背景太近、系列被遮挡 | 缺失颜色时走主色聚类；仍为空则写入 `uncertainties` 且 `status=partial` |
| 曲线串到图例/文字 | 图例线条与曲线同色 | 逐列跟踪前一列中心；框内区域已裁剪；仍可能误跟，写入 `uncertainties` |
| JPEG 解码失败 | 渐进式 JPEG（SOF2）、CMYK、12-bit | 内置解码器报明确错误 → Pillow/外部解码器回退 → 仍失败则 `partial` 并记录原因 |
| PNG 读不出 | 交错式 PNG（Adam7）、异常位深 | `imgio` 列出 `builtin_png_failed=...`；可装 Pillow 或转成普通 PNG 后重跑 |
| `data.csv` 折线点很少 | RDP 把直线压成 2 点 | 已修复：点数不足时保底均匀采 24 点 |
| `figure.svg` 不能解析 | `<desc>` 里出现未转义 `<` | 已修复：desc 文本统一 XML 转义；自测用 ElementTree 校验通过 |
| 柱状图多系列坐标错位 | 分类轴被当数值轴 | 识别 `categorical_tick_matched`，x 输出 0 起序号并在 `categories` 列出标签 |
| 提交包含二进制/凭证 | 误放测试图片或令牌 | 提交包只含文本文件；示例 meta 与文档不含任何账号、令牌或密钥 |
