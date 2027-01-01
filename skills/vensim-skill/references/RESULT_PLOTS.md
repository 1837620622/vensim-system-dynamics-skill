# 仿真结果图

这里只画仿真曲线。模型结构图要从 Vensim 原生导出，不能用本模块重画。需要 Vensim 自己画的结果图时，用 `vensim-script` 生成运行脚本和自定义图，见下文“Vensim DSS 原生结果图”。

## 默认样式

默认样式对齐 Vensim DSS 的输出图和中文系统动力学论文常见插图，同时遵循 Rahmandad 与 Sterman（2012）的建议：图里只放要讨论的内容，不要默认网格线和装饰；同一张图里的曲线在彩色和黑白打印下都能分清。

| 项目 | 默认 |
| --- | --- |
| 尺寸 | 6.3 × 3.8 英寸（约 16 cm 宽，适合单栏论文） |
| 坐标框 | 白底、四边黑色细框，刻度朝内，无网格 |
| 标题 | 无。图题和图号写在正文或题注里，只有明确要求时才用 `--title` |
| 曲线 | 每个情景一条线，颜色和线型（实线、虚线、点划线、点线）同时区分；需要编号时（`default`、`plain`）每条曲线**只标一次**编号（1、2、3 …），从曲线末端向回找不压图例、不压其它曲线、不出坐标区的位置，多条线重合时错开，放不下就只用图例区分 |
| 配色 | 默认色盲安全配色（Okabe–Ito）：`#0072B2 #D55E00 #009E73 #CC79A7 #E69F00 #56B4E9 #000000 #999999`；`plain` 全黑；`--palette` 可换成 `okabe-ito` 或自己的 JSON 颜色列表，同一次运行/目标流程的图共用同一套配色与情景顺序 |
| 图例 | 不超过 6 条曲线时自动选坐标区内不与任何曲线相交的空白角落（右上/左上/右下/左下/上中/下中/右中/左中依次尝试）；都放不下时移到坐标区右侧并把坐标区收紧保证图例在画布内；超过 6 条放图下两列；单条曲线不加图例 |
| 坐标轴 | 横轴 `Time (单位)`，单位取自模型，`x_label` 或 `--xlabel` 可改；纵轴 `变量 (单位)`，`--ylabel` 可改；`--xlim/--ylim` 指定显示范围。默认横轴正好是模型全程，不截断也不外扩；纵轴按数据范围取整（刻度落在整步长上），总留白不超过数据跨度的 40%；时间为整数（年份）时只用整数刻度，纵轴不用偏移量和科学计数 |
| 字体 | 默认内置 **Source Han Sans SC Regular**（思源黑体简体，SIL OFL 1.1，`assets/fonts/SourceHanSansSC-Regular.otf`，中西文同字体同基线）；系统字体只作后备（Windows：Microsoft YaHei、SimHei、SimSun、DengXian；macOS：PingFang SC、Songti SC、STHeiti；Linux：Noto Sans CJK SC、WenQuanYi）。逐字检查字形（含 `--xlabel/--ylabel/--title`），缺字先换回退字体、仍缺就列出缺字并报警，详见下节。默认正文 12 pt、图例/曲线编号 11 pt、刻度 0.9 倍：画布缩到单栏 3.5 in（1/4 页宽）时最小有效字号约 6.0 pt |
| 布局 | `tight_layout` 填满画布：默认输出（不写 `--size`）下，非背景像素包围盒占画布宽 ≥ 90%、高 ≥ 85%、面积 ≥ 75%（小多图 ≥ 78%，相位图 ≥ 75%）；轴标题、刻度、图例、面板编号均不越出画布 |
| 输出 | PNG 默认 300 dpi（`--dpi` 可改为 600），可加 `--formats png,pdf,svg` 同时导出矢量版；`--size 1080p\|2k\|4k\|宽x高` 指定像素尺寸（例如 `--size 4k` = 3840×2160） |
| 像素尺寸与缩放 | `--size` 指定像素后画布 = 像素 ÷ dpi；字号、线宽、标记、刻度随画布宽度相对默认 6.3 in 等比缩放（4K@300dpi 约 2.03 倍），默认尺寸（1890×1140）保持不变 |

不要编号时设 `number_lines: false`（`report` 预设即如此）。曲线超过 8 条时，命名情景请分组出图；蒙特卡洛样本会自动改画 5–95% 和 25–75% 分位带加中位线。分位带描述的是抽样分布，不是置信区间。

## 风格预设（`--style`）

| 预设 | 用途 | 主要差异 |
| --- | --- | --- |
| `default`（默认） | Vensim DSS 观感 | 白底细框、刻度朝内、无网格、Okabe–Ito 色盲安全配色 + 单次数字编号 |
| `plain` | 黑白印刷稿 | 曲线全黑，靠线型（实线/虚线/点划线/点线）与编号区分 |
| `report` | 期刊/报告插图（推荐） | Okabe–Ito 色盲安全配色、线宽 1.6、停用数字编号（`number_lines: false`）、图例字号 11 pt |

`--plot-config` 的字段会叠加在预设之上（用户显式写在 JSON 里的值优先）；`--palette okabe-ito|颜色.json` 再覆盖颜色。

## 视角：坐标范围与相位图

- `--xlim 下限,上限`、`--ylim 下限,上限`（也接受 `下限..上限`）指定显示范围，适用于折线、分位带、相位图和小多图（小多图只接受 `--xlim`）。默认范围见上表“坐标轴”。
- 相位图（`--plot-style phase --x-var X`）：**只有两轴量纲相同**（各情景变量单位元数据一致且相同）时才强制两轴等比例（`aspect=1`）——未指定 `--xlim/--ylim` 时画布按数据长宽比收紧、较窄方向补足范围使坐标区铺满，同时指定上下限时严格按给定范围并自动缩边；**两轴量纲不同或未标注**时改用自适应坐标铺满画布（`aspect="auto"`），在图内右上角标注量纲提示，清单写 `phase_aspect`、`phase_units`、`phase_note`，不再把 `件` 对 `件/Month` 压成一根斜线加一片空白。每条曲线起点画空心圆，沿轨迹加少量方向箭头（默认 2 个，`phase_arrows` 可设 0–4）。
- 小多图（`--plot-style grid`）：每个变量一个子图、最多 2 列；奇数个变量时最后一个子图横跨两列，没有半个空格；各子图共用横轴范围、纵轴各自按数据取整；`--panel-labels` 给每个子图加 `(a)(b)(c)` 面板编号；图例放图下方居中，坐标区自动上移避让。

## 字体、字形检查与排版规范

- **内置字体**：Source Han Sans SC Regular（思源黑体简体，Adobe 官方 Release 2.005R，SIL OFL 1.1），来源、官方 SHA-256、字体文件 SHA-256、许可与覆盖统计见 [assets/fonts/README.md](../assets/fonts/README.md)。`font_support.py` 用 `matplotlib.font_manager.fontManager.addfont()` 登记它并设为所有文本的默认字体（自带拉丁字形，不混用 Times/DejaVu）；系统字体只作后备。
- **回退链**：内置思源黑体 → Windows：Microsoft YaHei、SimHei、SimSun、DengXian；macOS：PingFang SC、Songti SC、STHeiti；Linux：Noto Sans CJK SC、WenQuanYi Zen Hei / Micro Hei → 其它已安装的 CJK 字体（排除 Last Resort / Unifont / Symbola / 彩色 emoji 占位字体）。`--plot-config` 的 `font_family` 非空时排在回退链最前，指定字体未安装直接报错。
- **逐字符缺字检查**：出图前对正文、轴标题、刻度、图例、情景名、标题与图内注释逐字符查 matplotlib 字体字符表；缺字先换回退字体，仍缺字就明确列出缺的字符并报警——`font_settings` 发 `UserWarning` 并写 stderr，导出清单 `.plot.json` 的 `glyph_coverage.missing_chars` / `warning` 留记录（`font_source` 记 `bundled` / `custom` / `system`，`resolved_font_families` 记实际字体列表）。`audit` 对模型文字打印缺字警告，`visual --strict` 遇缺字判不通过；`preview` 的 PNG/SVG/HTML 与 `manual` 导出同样写 `glyph_coverage`。
- **导出嵌入**：SVG 用 `svg.fonttype='path'`（文字转路径，文件内没有 `<text>`），PDF 用 `pdf.fonttype=42`（Type0 / CIDFontType2 嵌入字体子集），PNG 保持指定像素与 DPI（4K@300dpi 为 3840×2160, 300 dpi）。
- **排版规范（`typography_spec`，清单 `typography` 字段）**：三种样式共用一套字号比例，随画布宽度缩放（默认 6.3 in = 1.0；1080p 1.0159；2K 1.3545；4K 2.0317 倍）：标题 = 正文 +1 pt（13 pt@base，4K 25.38 pt）、轴标题 = 正文 12 pt（4K 24.38）、刻度 0.9×（4K 21.94）、图例/曲线编号 11 pt（4K 22.35）、面板编号 0.95×（4K 23.16）、图内注释 max(7.0, 7.2×scale)（4K 14.63）；字重全部 Regular（标题用字号区分，不内置 Bold，省约 17 MB）、多行行距 1.25、`tight_layout` pad 0.4 in、刻度文字间距 4×scale pt、刻度长 3.5×scale pt、边框 0.8×scale pt、图例与坐标区净距 6 px、负号用 ASCII hyphen。完整表与样式差异见 [APPEARANCE.md](APPEARANCE.md)。
- **边界**：结果图 SVG/PDF 自带字形；草图 `preview` 的 SVG/HTML 与 `manual.html` 是浏览器文档，使用 CSS 字体栈（`"Source Han Sans SC","Noto Sans CJK SC","PingFang SC","Microsoft YaHei","SimHei",sans-serif`），不含嵌入字体，依赖查看机器的中文字体。

## 出图质量验收标准（测试 `tests/test_plot_quality.py` 逐条断言）

| 项目 | 要求 | 依据 |
| --- | --- | --- |
| 留白 | 单幅结果图/相位图：非背景像素包围盒 ≥ 画布宽 90%、高 85%、面积 75%；小多图：90% / 85% / 78%；结构图定尺寸 4K/1080p 保持真实长宽比、面积 ≥ 55%，默认按内容收紧 | 期刊图版要求图形铺满版心、削去多余白边；阈值为本仓库实测值（当前样张折线/小多图面积约 0.91–0.94，相位图约 0.90） |
| 图例与标签 | 图例包围盒与任一曲线（加密采样点）不相交；每条曲线编号 ≤ 1 个；编号框互不相交、不出坐标区、不压图例；所有文字不越出画布 | Rougier 等（2014）*Ten Simple Rules for Better Figures*（PLOS Comput Biol 10(9):e1003833）；Rahmandad & Sterman（2012） |
| 比例与范围 | 横轴 = 数据全程；纵轴覆盖全部数据、两端取整、总留白 ≤ 数据跨度的 40%；刻度为整步长；相位图同量纲时等比例、异量纲时自适应并标注量纲提示；小多图各子图横轴一致 | Rougier 等（2014）；Rahmandad & Sterman（2012） |
| 配色 | `default`/`report` 使用 Okabe–Ito 色盲安全配色；`plain` 全黑 + 线型 + 编号；同一次实验或目标流程内配色与情景顺序一致 | Okabe & Ito（2008）*Color Universal Design*；Nature/PLOS 图件指南 |
| 字号 | 画布缩到单栏 3.5 in（1/4 页宽）时最小有效字号 ≥ 6.0 pt（默认正文 12 pt、刻度 10.8 pt、图例 11 pt） | 期刊图件指南常见下限 5–7 pt（PLOS、Nature）；脚本 `effective_font_points()` 计算并写入清单 |
| 视角 | 相位图同量纲等比例 / 异量纲自适应 + 量纲提示、起点空心圆、受控方向箭头（≤ 4/曲线）；结构图按视图 `--view` 或 `--view all` 一览导出；流向按 [APPEARANCE.md](APPEARANCE.md) 左→右为主 | 本仓库规范；Vensim 视图约定 |
| 出版输出 | PNG ≥ 300 dpi（含 4K 预设），可同时导出 SVG/PDF 矢量（SVG 文字转路径、PDF 嵌入字体）；清单记录 `labels`、`limits`、`palette`、`effective_font_points`、`resolved_font_families`、`font_source`、`glyph_coverage`、`typography` | 期刊图件指南（矢量 + 300–600 dpi 位图） |
| 字体与字形 | 默认内置 Source Han Sans SC Regular；逐字符检查字形，缺字先回退再列出缺字报警（`audit` 警告、`visual --strict` 失败、清单 `glyph_coverage`）；内置字体覆盖 GB2312 6763 字与全部内置中文文案 | SIL OFL 1.1；见 [assets/fonts/README.md](../assets/fonts/README.md) |

## 绘图类型（`--plot-style`）

| 值 | 说明 |
| --- | --- |
| `auto`（默认） | 情景数不超过 `max_lines` 时画折线；超过且为蒙特卡洛抽样时自动画分位带 |
| `lines` | 每个情景一条折线 |
| `band` | 5–95% / 25–75% 分位带 + 中位线（要求同一时间网格） |
| `phase` | 相位图：`--x-var X` 为横轴，`--var` 为纵轴，每个情景一条相轨迹；同量纲两轴等比例，异量纲自适应并在图内标注量纲提示；标起点与方向箭头；`--x-var` 不能同时出现在 `--var` 里 |
| `grid` | 小多图：每个变量一个子图（最多 2 列、最多 6 个变量），共用横轴与底部图例，奇数个变量时末图横跨两列，`--panel-labels` 加面板编号；多变量时输出一张图，清单的 `figures[0].variables` 列出全部变量 |

`graph`、`compare`、`plot-data`、`simulate --plot`、`experiment --plot` 都支持 `--size`、`--style`、`--dpi`、`--formats`、`--plot-config`、`--xlabel`、`--ylabel`、`--xlim`、`--ylim`、`--palette`、`--title`（`plot-data` 另有 `--title`）；`graph`、`compare`、`plot-data`、`experiment` 还支持 `--plot-style`（含 `phase`/`grid`）、`--x-var` 与 `--panel-labels`。

## 命令

```bash
./skill.sh graph model.mdl --var 库存 --output figures/stock.png --formats png,pdf,svg
./skill.sh graph model.mdl --var 库存 --output figures/stock_4k.png --size 4k --style report
./skill.sh compare base.mdl --scenario policy.mdl --var 库存 --output figures/compare.png
./skill.sh experiment model.mdl --spec perturb.json --output-dir results/perturb --plot figures/perturb.png
./skill.sh plot-data results/perturb/series.csv --var 库存 --time-unit Month --output figures/perturb.pdf
./skill.sh plot-data results/perturb/series.csv --var 库存 --x-var 补货 --plot-style phase --style report --output figures/phase.png
./skill.sh plot-data results/perturb/series.csv --var 库存 --var 补货 --plot-style grid --panel-labels --size 1080p --style report --output figures/grid.png
./skill.sh graph model.mdl --var 库存 --output figures/stock_zh.png --xlabel "时间（月）" --ylabel "库存（件）" --xlim 0,40 --ylim 90,210
./skill.sh graph model.mdl --var 库存 --output figures/stock_palette.png --palette okabe-ito --title "政策对比"
```

多个 `--var` 时每个变量单独出一张图（`stock_01.png`、`stock_02.png`），对应关系写在同名 `.plot.json` 里，清单还记录每个文件的 SHA-256、使用的字体（`resolved_font_families`、`font_source`）、字形覆盖（`glyph_coverage`）、排版规范（`typography`）、全部运行参数、像素尺寸（`size.width_px/height_px/scale`）、`labels`（x/y/title）、`limits`（xlim/ylim）、`palette`、`effective_font_points`；`grid` 小多图例外，输出一张图并在清单里列出变量列表。PDF 和 SVG 去掉了生成时间，同一份数据重复导出得到相同文件。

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

把 [plot_config.json](../assets/templates/plot_config.json) 里需要改的字段写进自己的 JSON，用 `--plot-config` 传入。可调：`width_inches`、`height_inches`、`font_family`、`font_size`、`legend_font_size`、`line_width`、`line_styles`、`colors`、`max_lines`、`number_lines`、`marker_size`、`marker_repeats`、`show_grid`、`grid_color`、`border_color`、`x_label`、`integer_time_ticks`、`panel_labels`、`phase_arrows`、分位带透明度。未知字段和越界数值会报错。风格、阈值与类型的规范依据见 [NOTATION.md](NOTATION.md) 第四、五节。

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

> 相位图量纲提示（2.9 之后）：`--plot-style phase` 仅在两轴量纲相同（或直接调用 `phase_figure(..., equal_aspect=True)`）时强制 `aspect=1`；量纲不同（例如 `件` 对 `件/Month`）或未标注时自动改用自适应坐标铺满画布，并在图内右上角标注 `Units differ (x: …, y: …); axes not equal-scaled`，清单记 `phase_aspect="auto"`、`phase_units` 与 `phase_note`。这样固定 4K 画布下不再出现一根斜线加一片空白。若确需强制等比例，可把 `variable_units` 元数据改成相同单位后重出，或直接调用 `phase_figure(..., equal_aspect=True)`。
