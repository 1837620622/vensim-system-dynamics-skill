# 仿真结果图

这里只画仿真曲线。模型结构图要从 Vensim 原生导出，不能用本模块重画。需要 Vensim 自己画的结果图时，用 `vensim-script` 生成运行脚本和自定义图，见下文“Vensim DSS 原生结果图”。

## 默认样式

默认样式对齐 Vensim DSS 的输出图和中文系统动力学论文常见插图，同时遵循 Rahmandad 与 Sterman（2012）的建议：图里只放要讨论的内容，不要默认网格线和装饰；同一张图里的曲线在彩色和黑白打印下都能分清。

| 项目 | 默认 |
| --- | --- |
| 尺寸 | 6.3 × 3.8 英寸（约 16 cm 宽，适合单栏论文） |
| 坐标框 | 白底、四边黑色细框，刻度朝内，无网格 |
| 标题 | 无。图题和图号写在正文或题注里，只有明确要求时才用 `--title` |
| 曲线 | 每个情景一条线，Vensim 式数字编号（1、2、3 …）标在真实采样点上并错开位置，颜色和线型（实线、虚线、点划线、点线）同时区分 |
| 配色 | Vensim 默认序列色 `#0000FF #FF0000 #008000 #808080 #C000C0 #000000` |
| 图例 | 不超过 6 条曲线时放在图内空白处，更多时放在图下两列；单条曲线不加图例 |
| 坐标轴 | 横轴 `Time (单位)`，单位取自模型，`x_label` 可改成“时间（年）”之类；纵轴是变量名，有单位时写成 `变量 (单位)`；时间为整数（年份）时只用整数刻度，纵轴不用偏移量和科学计数 |
| 字体 | 西文 Times New Roman，中文宋体（Windows 的 SimSun，macOS 的 Songti SC，Linux 的 Noto CJK，找不到时自动选已装字体中覆盖汉字的那个）；逐字检查字形，缺字时报错 |
| 输出 | PNG 默认 300 dpi（`--dpi` 可改为 600），可加 `--formats png,pdf,svg` 同时导出矢量版；`--size 1080p\|2k\|4k\|宽x高` 指定像素尺寸（例如 `--size 4k` = 3840×2160） |
| 像素尺寸与缩放 | `--size` 指定像素后画布 = 像素 ÷ dpi；字号、线宽、标记、刻度随画布宽度相对默认 6.3 in 等比缩放（4K@300dpi 约 2.03 倍），默认尺寸输出与 2.7.x 相同 |

不要编号时设 `number_lines: false`；要 2.4 以前的色觉友好配色，把 `colors` 写成 `["#0072B2", "#D55E00", "#009E73", "#E69F00", "#CC79A7", "#56B4E9"]`。曲线超过 8 条时，命名情景请分组出图；蒙特卡洛样本会自动改画 5–95% 和 25–75% 分位带加中位线。分位带描述的是抽样分布，不是置信区间。

## 风格预设（`--style`）

| 预设 | 用途 | 主要差异 |
| --- | --- | --- |
| `default`（默认） | Vensim DSS 风格，与 2.7.x 输出一致 | 白底细框、刻度朝内、无网格、Vensim 序列色 + 数字编号 |
| `plain` | 黑白印刷稿 | 曲线全黑，靠线型（实线/虚线/点划线/点线）与编号区分 |
| `report` | 期刊/报告插图 | Okabe–Ito 色盲安全配色、线宽 1.6、停用数字编号（`number_lines: false`）、图例字号 9.5 |

`--plot-config` 的字段会叠加在预设之上（用户显式写在 JSON 里的值优先）。

## 绘图类型（`--plot-style`）

| 值 | 说明 |
| --- | --- |
| `auto`（默认） | 情景数不超过 `max_lines` 时画折线；超过且为蒙特卡洛抽样时自动画分位带 |
| `lines` | 每个情景一条折线 |
| `band` | 5–95% / 25–75% 分位带 + 中位线（要求同一时间网格） |
| `phase` | 相位图：`--x-var X` 为横轴，`--var` 为纵轴，每个情景一条相轨迹；`--x-var` 不能同时出现在 `--var` 里 |
| `grid` | 小多图：每个变量一个子图（最多 2 列、最多 6 个变量），共用横轴与图例；多变量时输出一张图，清单的 `figures[0].variables` 列出全部变量 |

`graph`、`compare`、`plot-data`、`simulate --plot`、`experiment --plot` 都支持 `--size`、`--style`、`--dpi`、`--formats`、`--plot-config`；`graph`、`compare`、`plot-data`、`experiment` 还支持 `--plot-style`（含 `phase`/`grid`）与 `--x-var`。

## 命令

```bash
./skill.sh graph model.mdl --var 库存 --output figures/stock.png --formats png,pdf,svg
./skill.sh graph model.mdl --var 库存 --output figures/stock_4k.png --size 4k --style report
./skill.sh compare base.mdl --scenario policy.mdl --var 库存 --output figures/compare.png
./skill.sh experiment model.mdl --spec perturb.json --output-dir results/perturb --plot figures/perturb.png
./skill.sh plot-data results/perturb/series.csv --var 库存 --time-unit Month --output figures/perturb.pdf
./skill.sh plot-data results/perturb/series.csv --var 存量 --var 流量 --x-var 存量 --plot-style phase --output figures/phase.png
./skill.sh plot-data results/perturb/series.csv --var 库存 --var 流量 --plot-style grid --size 1080p --output figures/grid.png
```

多个 `--var` 时每个变量单独出一张图（`stock_01.png`、`stock_02.png`），对应关系写在同名 `.plot.json` 里，清单还记录每个文件的 SHA-256、使用的字体、全部运行参数、像素尺寸（`size.width_px/height_px/scale`）；`grid` 小多图例外，输出一张图并在清单里列出变量列表。PDF 和 SVG 去掉了生成时间，同一份数据重复导出得到相同文件。

## 单因素敏感性示例

```json
{
  "mode": "perturb",
  "variables": ["库存"],
  "parameters": ["调整时间"],
  "changes": [-0.2, -0.1, 0.1, 0.2]
}
```

原始常量乘以 `1 + change`，一次只改一个参数，最后加入基准 `current`。基准为 0 的参数不能按百分比扰动，请用 `scenarios` 给出绝对值。

## 调整样式

把 [plot_config.json](../assets/templates/plot_config.json) 里需要改的字段写进自己的 JSON，用 `--plot-config` 传入。可调：`width_inches`、`height_inches`、`font_family`、`font_size`、`legend_font_size`、`line_width`、`line_styles`、`colors`、`max_lines`、`number_lines`、`marker_size`、`marker_repeats`、`show_grid`、`grid_color`、`border_color`、`x_label`、`integer_time_ticks`、分位带透明度。未知字段和越界数值会报错。风格与类型的规范依据见 [NOTATION.md](NOTATION.md) 第四节。

期刊有明确的图件要求时以期刊为准，例如 Nature 要求矢量线稿和统一字体。

## 数据来源

只画求解器的真实输出或用户提供的 CSV，不平滑、不删点、不改坐标轴来制造结论。CSV 旁边的 `.run.json` 或 `experiment.json` 会被一起读取：哈希不符、诊断结果、时间单位冲突时停止出图。

## Vensim DSS 原生结果图

Python 画的图只是近似 Vensim 的样子。论文要求“Vensim 仿真结果图”时，生成 Vensim 能直接执行的文件，在 Vensim DSS 里出图：

```bash
./skill.sh vensim-script model.mdl --spec assets/templates/inventory_scenarios.json --output-dir results/dss
```

情景沿用 `experiment` 的 JSON（`scenarios`、`perturb`、`grid`；蒙特卡洛请用 Vensim 的 Sensitivity 工具），出图变量取 `--var`，不写时用 JSON 里的 `variables`。输出目录里有：

| 文件 | 内容 |
| --- | --- |
| `scenario_XX.cin` | 每个情景的参数变更，一行一个 `常量 = 数值`；参数为空的情景当作基准，不生成文件 |
| `graphs.vgd` | 自定义图，每个变量一张（G01、G02 …），叠加全部运行，带单位；按官方 Graph Tool Keywords 用 `:VAR 变量` 和 `:DATASET 运行名\|标签` 标注，不用不存在的 `:LABEL` 关键字 |
| `run_all.cmd` | 命令脚本：载入模型、`SPECIAL>CLEARRUNS`，逐个读入 `.cin`、设运行名并运行，最后用官方命令 `SPECIAL>READCUSTOM\|graphs.vgd` 载入图集 |
| `README.txt` | 在 Vensim DSS 中的操作步骤和运行名对照 |

文件使用 CRLF 换行，路径相对输出目录写出；默认 UTF-8 编码，旧版 Vensim 在中文 Windows 上读不出中文名时加 `--encoding gbk`。情景名、标签和变量名不能含英文逗号（`.vgd` 标签以逗号分隔，遇到直接报错）。

版本边界（官方文档）：命令脚本（`.cmd`）只在 **Vensim DSS** 中执行（Ventana DSS Supplement 把 Command Scripts 列为 DSS 许可功能；官方论坛确认其他版本不支持）；`.cin` 变更文件在官方文档里标注 *Not PLE or PLE Plus*；单独的 `.vgd` 图集在 PLE/PLE+ 控制面板不提供 Graphset 载入（*Graphset Control (Not PLE or PLE Plus)*），但模型自带的 Custom Graph 可以在 PLE 的 Graphs 页显示。PLE 用户请直接用 `graph` / `plot-data` 出 Python 结果图。

未在原生 Vensim 中逐版本验证（本仓库的测试环境没有 Vensim）：命令 `SPECIAL>LOADMODEL`、`SPECIAL>CLEARRUNS`、`SIMULATE>READCIN`、`SIMULATE>RUNNAME`、`MENU>RUN|O`、`SPECIAL>READCUSTOM` 和 `.vgd` 的 `:GRAPH`/`:TITLE`/`:X-AXIS`/`:SCALE`/`:VAR`/`:DATASET`/`:UNITS` 写法逐条取自 Vensim 帮助文档（Supported Commands、Command Use Summary、Graph Tool Keywords、File Format），首次使用请在自己的 Vensim 版本里跑一遍，并核对每次运行之前上一情景的参数变更已经清除。
