# Vensim System Dynamics Skill

[![Validate skill](https://github.com/1837620622/vensim-system-dynamics-skill/actions/workflows/validate.yml/badge.svg)](https://github.com/1837620622/vensim-system-dynamics-skill/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/1837620622/vensim-system-dynamics-skill)](https://github.com/1837620622/vensim-system-dynamics-skill/releases/latest)
![Version](https://img.shields.io/badge/version-2.12.0-2f6f9f)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![License](https://img.shields.io/badge/license-source--available%20%7C%20commercial%20paid-8a8a8a)

简体中文 · [English](README.en.md)

给 AI 编程助手（Claude Code、Codex、Cursor、Copilot 等）用的 Vensim 系统动力学 Skill。它直接读写能在 Vensim 里打开的 `.mdl` 文件：按 JSON 生成存量流量图，整理别人画乱的模型，核对箭头极性和回路，跑可复现的仿真、情景、敏感性、校准和政策搜索，再用 Python 出论文用的结果图。

排版规则来自 Vensim 官方文档、Sterman 的绘图建议和对 256 个公开 MDL 的统计，写在代码里由命令执行，不靠大模型临场发挥。换哪个模型调用，画出来的图都是同一套规矩。

> 本项目与 Ventana Systems 无隶属关系。最终结构图请在 Vensim 中打开核对后导出。

## 解决什么问题

别人发来的 `.mdl` 打开就是一团：文字互相压、信息线交叉、箭头短得看不清；箭头上的 `+`/`-` 和回路的 `R`/`B` 只能对着方程一个个推，漏一个整条反馈链就讲错了；想比较几个情景，只能手改界面里的参数再跑一遍，事后说不清当时改了哪个值。模型上到几十个变量，光把版面理顺就要大半天。

这个 Skill 把这几件事变成命令：

- 排版按写死的规则走：存量框尺寸、弧度、行距、绕行支路、R/B 标记位置都有出处，`layout` 默认 `auto`，原图合格就不动，只有一两处压字就只挪那几个变量；
- 极性按方程推（偏导符号），推不出的用基准运行数值偏导，再推不出的列出来交给人写依据，每条未标号箭头都会被点名；
- 仿真、情景、蒙特卡洛、校准、政策搜索每次写一份 `.run.json` 记录模型哈希和全部参数，模型改过就拒绝用旧数据出图；
- 结构图和结果图分开：结构图由 `preview` 渲染估算版面，最终以 Vensim 为准；结果图由 Python 按统一风格出 300 dpi PNG（可选 PDF/SVG）。
- 视图按默认规则划分：≤ ~25–30 个定义变量或单一主题用单视图；> 30 个变量或 ≥ 3 个子系统用单 MDL 多视图（每视图 6–40 个定义变量、总览 ≤ 8 板块），跨视图引用用灰色影子变量 `<变量名>`（无内侧空格、只出不进、默认始终显示），互不耦合的独立模型不塞进同一 `.mdl`；需求没说明时会先向使用者确认。`diagnose` 报告各视图规模、跨视图接口与耦合分量。依据见 [SKILL.md](skills/vensim-skill/SKILL.md) 与 [NOTATION.md](skills/vensim-skill/references/NOTATION.md)。

动手之前先看边界：

- 本 Skill 不动方程区：排版只改草图坐标和连线形状，方程逐字节不变；唯一的结构改动是 `natural` 在不可平面处加的影子引用，报告里逐条列出。
- 几何检查通过（`visual --strict`、`check --strict`）只说明版面几何和 Vensim 的打开提示没问题；有没有在 Vensim 里核对过要另外写明，没跑过的检查不能写成通过。
- 内置引擎只覆盖常见标量函数，数组、宏、外部数据要用 PySD 或 Vensim；两个 Python 后端一致，不代表与 Vensim 逐点相同。

## 运行方式

日常主路径在 AI 沙箱里用纯 Python 跑完（建模、诊断、仿真、全部结果图/相位图/小多图/结构图与报告），不依赖桌面软件；真实 Vensim 只作为可选的验证层，用于核对真实计算结果与截取软件界面图，失败不阻断主流程。

| 场景 | 做什么 | 依赖 |
| --- | --- | --- |
| 日常主路径（AI 沙箱） | 纯 Python 完成建模、诊断、仿真与全部出图/报告（PNG/SVG/PDF，含 4K 与三风格、相位图、小多图、结构图） | Python 3.10+；可选 matplotlib、PySD、SciPy；无需显示环境 |
| GitHub Actions | 只负责冒烟测试与跨平台兼容性回归（Ubuntu/macOS/Windows × Python 3.10–3.12；沙箱冒烟 `tests/test_sandbox_smoke.py` 必跑）。真机冒烟脚本 `tools/ci_smoke_windows.py` 需 `VENSIM_PLE_SETUP_URL`（缺失时 skipped）；仓库 `.github/workflows/` 目前只有 `validate.yml`，该 workflow 文件尚未入库，需维护者在 GitHub 网页手动添加后才能跑 | 仓库 CI |
| 验证与真实软件截图 | 仅两种方案：① 本地 Windows / macOS 电脑；② 云 Linux + Wine。按需显式运行 `vensim-info`、`capture`、`vensim-selftest`、`manual` | 该环境里已安装的 Vensim |

## 字体与中文显示

- **内置字体**：Python 出图默认使用随技能分发的 **Source Han Sans SC（思源黑体简体 Regular）**，位于 `skills/vensim-skill/assets/fonts/SourceHanSansSC-Regular.otf`，SIL OFL 1.1 许可。它自带拉丁字形，中西文同一字体、同一基线。上游为 Adobe 官方 Release `2.005R` 的 `09_SourceHanSansSC.zip`，官方 SHA-256 `ef7364f7…b032ff1` 与字体文件 SHA-256 `f1d86111…a5637256`、许可全文 `LICENSE.txt`、覆盖统计见 [assets/fonts/README.md](skills/vensim-skill/assets/fonts/README.md)。只内置 Regular 一个字重（标题用 +1 pt 区分，不靠粗体）；字体文件 16.5 MB，Release 压缩包因此增加约 13.75 MB（zip 约 14.1 MB）。
- **回退顺序**：内置思源黑体 → 平台字体链（Windows：Microsoft YaHei、SimHei、SimSun、DengXian；macOS：PingFang SC、Songti SC、STHeiti；Linux：Noto Sans CJK SC、WenQuanYi Zen Hei / Micro Hei）→ 其它已安装的 CJK 字体。系统字体只作后备。
- **逐字符字形检查**：每次出图前按 matplotlib 字体字符表逐字核对；缺字先换回退字体，仍缺字就明确列出缺的字符并报警（`warnings` + stderr + `.plot.json` 的 `glyph_coverage`）。`audit` 打印缺字警告，`visual --strict` 遇缺字判不通过；`preview` 与 `manual` 导出同样记录 `glyph_coverage`。测试在 Linux CI 用真实缺字模型回归（`tests/test_fonts.py`），并验证内置字体覆盖 GB2312 全部 6763 个汉字与技能全部内置中文文案。
- **导出不依赖本机字体**：结果图 SVG 用 `svg.fonttype='path'`（文字转路径），PDF 用 `pdf.fonttype=42`（嵌入字体子集），PNG 保持指定像素与 DPI；在没装该字体的机器上打开也不乱码。草图 `preview` 的 SVG/HTML 与 `manual.html` 是浏览器文档，使用 CSS 字体栈（思源黑体优先，接各平台中文字体），不含嵌入字体；`manual` 里的截图直接来自真实 Vensim 窗口。
- **排版规范**：`default` / `plain` / `report` 三种样式与 `1080p` / `2k` / `4k` 预设共用同一套字号比例（随画布宽度缩放：1080p@300dpi 约 1.016 倍、2K 约 1.355 倍、4K 约 2.032 倍；标题 = 正文 +1 pt、轴标题 = 正文 12 pt、刻度 0.9 倍、图例/曲线编号 11 pt、面板编号 0.95 倍、图内注释 7.2×scale；字重统一 Regular，行距 1.25，`tight_layout` 边距 0.4 in，刻度朝内），清单 `typography` 字段逐项记录；完整表格见 [APPEARANCE.md](skills/vensim-skill/references/APPEARANCE.md) 与 [RESULT_PLOTS.md](skills/vensim-skill/references/RESULT_PLOTS.md)。下方结果图（折线、相位图、小多图）4K 样张全部用内置字体重新渲染，无裁切、无重叠、无大片空白；结构图样张中 `ev_adoption_zh_4k.png` 同样无裁切、无重叠、无大片空白，`health_overview_4k.png` 的 Delivery 视图因断开子组按原坐标保留，仍留约 247 px 空白带（见下方表格说明）。
- **Vensim 自己的字体**：`vensim-info` 的 `font_diagnostics` 只读报告 Vensim 自带字体（安装到 `Windows\Fonts` 的 `VensimSansSC-*.otf` 等）、系统 CJK 字体、`venple.ini` 的 `DefaultFonts` / `GraphFonts` / `GraphLegendFonts` / `PrintFonts` / `DefaultVariableFace` 键与 Wine 注册表 `Fonts\Replacements` 状态。MDL 词对象的字体字段由 `build` 写 `Vensim Sans SC|12`（`sketch.font_family` / `font_size` 可改）；Vensim 自定义图没有字体字段，须在 Vensim Tools → Options 的 Fonts / Graphs 页设置（官方帮助）。Wine 下 `Select View` 等控件显示方块时，把 `HKCU\Software\Wine\Fonts\Replacements` 的 `MS Shell Dlg` / `Tahoma` 等映射到 `Vensim Sans SC`——这是 Wine 前缀级配置，真实 Windows 不需要，skill 只读检测、不改注册表。详见 [VENSIM_EDITIONS.md](skills/vensim-skill/references/VENSIM_EDITIONS.md)。

## 版本兼容（Vensim 9 / 10 / 11）

- **实测范围**：Vensim PLE 11.1.0 x64（Build TK-2026-11-20.561，Wine 11.23 + Xvfb 真实运行）实测通过——安装/版本检测、打开中文模型、Check/Units、仿真、Causes Strip 截图、`vensim-selftest`/`manual`/`capture`、结构图预览；三个中文示例在默认渲染器（`Renderer=0`）下打开与 Ctrl+S 另存重开线条正常，`vensim-selftest` 11/11 通过；真实 Windows 桌面尚未验证。**Vensim 9/10 本环境没有可执行文件，未真机实跑**；写出的 `.mdl` 只用 Vensim 5 起沿用的 `V300` 规范字段（官方 `Sketch Format` / `Sketch Object Detail` 文档），按文档与 9/10 兼容。
- **Vensim 11 草图渲染差异**：11.1.0 重写了 Windows 草图绘制，默认渲染器在 Wine 下会把旧式 `shape=1` 单控制点圆弧箭头画成横穿画布的长直线（官方自带 teacup/health 模型同样复现）；直线、管道和 `shape=3` Polyline Arrow 正常。`build`/`layout` 因此把普通单向/短连接画成直线、写官方 `shape=0`，只有反馈回路、双向/平行边、避障和跨区域长连线才画圆弧，写成等价的 `shape=3` 折线（沿裁剪后圆弧取 4–16 个中间点），在 11.1.0 默认与 Compatible graphics 渲染器下均干净显示；解析时自动还原为圆弧参与检查。旧式写法可用 `layout --arrow-encoding arc` 保留；`audit` 会警告旧文件中的 `shape=1` 非共线圆弧。在 Vensim 11 里打开别人给的旧模型如遇飞线，点 View → Compatible graphics（或 `%APPDATA%\Vensim\venple.ini` 的 `[vensim] Renderer=1`）即可恢复正常。
- **新版界面/脚本**：新建模型的草图头写 `zoom=5`（fit to screen）与 `ppix,ppiy=96`，打开即铺满窗口；中文 5 字及以上标签按估算字宽加宽（4 字以内保持原宽），不再折出孤立尾字。相位图只在两轴量纲相同时强制等比例，量纲不同或未标注时自适应铺满画布并在图内标注量纲提示。`vensim-script` 增加 `--vensim-11`（写入 `SPECIAL>CONTINUEONERROR|2`，命令失败即停并返回非零退出码）与 `--headless`（隐含 `--vensim-11`，附 `Vensim 11 DSS` 的 `vensim -headless run_all.cmd` 批处理说明）。DSS 专属脚本能力（`-headless`、命令脚本）已按官方文档适配并用契约单测覆盖，但本环境只有 PLE，**未在 DSS 真机执行**。Vensim 11 / 11.1 的官方功能变化（Runs Compare、XMILE、Synthesim overrides、AI companion、Kalman `:KFVERSION=2` 等）与 9/10/11 兼容边界见 [VENSIM_EDITIONS.md](skills/vensim-skill/references/VENSIM_EDITIONS.md)。

## 工作流程

```mermaid
flowchart TB
    Q["任务：建一个库存补货模型 / 把别人画乱的 .mdl 排好并核对回路"] --> I["读模型或资料<br/>doctor · inspect · audit · check"]
    I --> B["新建：build / cld<br/>建模 JSON → .mdl：存量、流向、方程<br/>natural 排版 + 极性 + R/B 一次完成"]
    I --> L["已有模型：layout<br/>auto 默认：合格不动，少问题只挪几个变量，问题多才重建"]
    B --> V["visual --strict 管几何<br/>零交叉 · 不压字 · 文字不重叠 · 无过短箭头<br/>check --strict 管 Vensim 打开提示"]
    L --> V
    V -->|有不合格项| F["按报告里的对象 ID 处理<br/>fix --apply-polarity · --units-map · --mark-supplementary"]
    F --> V
    V -->|通过| S["simulate · experiment · convergence · crosscheck<br/>内置 Euler · PySD 对照 · dt 收敛"]
    S --> G["graph / compare / plot-data<br/>300 dpi PNG（可选 PDF、SVG），核对 .run.json<br/>或 vensim-script 交给 Vensim DSS 出原生图"]
    G --> D["交付 .mdl · CSV · .run.json · 图件 · 检查报告<br/>在 Vensim 中打开核对并导出结构图"]
```

图里的每一步都是 `./skill.sh` 的子命令（Windows 用 `skill.cmd`）。`build`、`cld` 遇到缺极性的箭头退出码为 1，与 `check --strict` 一致。

## 效果

### 整理已有模型

Duggan 教材的 Student Flows 模型。原图有文字重叠、连线交叉和过短箭头；`layout` 判断问题较多，整体重建，保留了作者“留级存量交替画在主干上下”的结构，拐角阀门的名字放在夹角内侧。

| 原图 | `layout` 之后 |
| --- | --- |
| ![Student Flows 原图](docs/assets/student_flows_original.png) | ![Student Flows 排版后](docs/assets/student_flows_auto.png) |

画得好的原图不会被重画。Overshoot 模型原图有两处文字相压，另有两条箭头穿过变量名。`layout` 挪开 2 个变量后，文字相压全部消除，穿字只剩作者原来的一条弧线（报告中会列出），其余坐标和弧线保持原样。

### 从 JSON 生成中文模型

`build` 从建模 JSON 一次生成并完成 natural 排版：普通信息线默认画直线（`shape=0`），只有反馈回路等才画圆弧（`shape=3` 折线），规则见[排版规则](#排版规则)。下面三张是 Python `preview --size 4k` 预览（3840×2160，字宽为估算值）：

| 库存补货（两个平衡回路，6 直 2 弯） | 水量负反馈（3 直 2 弯） |
| --- | --- |
| ![库存示例 Python 4K 预览](docs/assets/inventory_zh.png) | ![补水示例 Python 4K 预览](docs/assets/water_feedback_zh.png) |

更复杂的完整模板：新能源汽车推广，3 个存量、4 条回路、共 23 个变量（14 直 11 弯），`build` 一次生成，`visual --strict` 与 `check --strict` 都通过。参数放在它直接影响的变量旁边，R/B 回路标记落在各自回路中央，零交叉。建模 JSON 见 [ev_adoption_zh.json](skills/vensim-skill/assets/templates/ev_adoption_zh.json)，写新模型时照这个写法起步。

![新能源汽车推广 Python 4K 预览](docs/assets/ev_adoption_zh_4k.png)

#### Vensim PLE 11.1.0 真机实拍（默认渲染器）

以下为真实 Vensim PLE 11.1.0 x64（Wine 11.23，`Renderer=0` 默认草图渲染器，未开启 Compatible graphics）直接打开示例的截图：没有飞线，中文标签不折字，新建模型的 `zoom=5` 打开即铺满窗口。

| 库存补货（Vensim 实拍） | 水量负反馈（Vensim 实拍） |
| --- | --- |
| ![库存示例 Vensim 11.1.0 实拍](docs/assets/vensim11_default_inventory_zh_model.png) | ![补水示例 Vensim 11.1.0 实拍](docs/assets/vensim11_default_water_feedback_zh_model.png) |

新能源汽车推广（Vensim 实拍）：

![新能源汽车推广 Vensim 11.1.0 实拍](docs/assets/vensim11_default_ev_adoption_zh_model.png)

全窗截图：`Select View` 下拉框中的中文视图名正常显示，模型打开即铺满窗口（`zoom=5`）。

![新能源汽车推广全窗 Vensim 11.1.0 实拍](docs/assets/vensim11_default_ev_adoption_zh_fullwindow.png)

与 2.10.0 早期构建（信息线一律画成圆弧）对比，上为旧版、下为发布版（均为 Vensim PLE 11.1.0 默认渲染器实拍）：

| 库存补货 新旧对比 | 水量负反馈 新旧对比 |
| --- | --- |
| ![库存补货对比](docs/assets/compare_inventory_zh.png) | ![水量负反馈对比](docs/assets/compare_water_feedback_zh.png) |

![新能源汽车推广 新旧对比](docs/assets/compare_ev_adoption_zh.png)

### 仿真结果图

| 命名情景 | 蒙特卡洛（30 次抽样） |
| --- | --- |
| ![情景对比](docs/assets/inventory_scenarios.png) | ![分位带](docs/assets/inventory_monte_carlo.png) |

默认无标题、细边框、刻度朝内、无网格，曲线用颜色和线型同时区分，黑白打印也分得清；样本多时改画 5–95% 和 25–75% 分位带。样式参照 Rahmandad 与 Sterman（2012）的报告规范；符号与布局依据见 [NOTATION.md](skills/vensim-skill/references/NOTATION.md)。

输出尺寸、风格与坐标范围可选（`--size`、`--style`、`--xlabel/--ylabel`、`--xlim/--ylim`、`--palette`、`--panel-labels`，均由仓库自带示例模型实际渲染）。下表是同一组三情景（`基准` / `快速调整` / `提高目标库存`，变量 `库存`）在三种样式下的 4K 样张：

| `--style default`（4K） | `--style plain`（4K） | `--style report`（4K） |
| --- | --- | --- |
| ![default](docs/assets/style_scenarios_default.png) | ![plain](docs/assets/style_scenarios_plain.png) | ![report](docs/assets/style_scenarios_report.png) |

`default` 与 `report` 都用 Okabe–Ito 色盲安全配色：`default` 线宽 1.3 pt，并在每条曲线末端或分离处标一次编号（1、2、3，避让图例、其它曲线与边框）；`report` 线宽 1.6 pt，不标曲线编号、只用图例区分。`plain` 全黑，靠实线/虚线/点划线线型与编号区分，黑白打印也分得清。图例自动选坐标区内不与曲线相交的空白角落，放不下时移到坐标区右侧；纵轴按数据范围取整，横轴为模型全程；非背景像素包围盒占画布约 94%（上限与阈值见 [RESULT_PLOTS.md](skills/vensim-skill/references/RESULT_PLOTS.md#出图质量验收标准测试-teststest_plot_qualitypy-逐条断言)）。单变量最简示例（`--style default`）：[docs/assets/style_default.png](docs/assets/style_default.png)。

以上三张与下方相位图、小多图、结构图样张均已按 4K（`--size 4k`，3840×2160）生成，并用内置思源黑体（Source Han Sans SC Regular）渲染；`goal` 报告流程默认就是 4K + report 风格。

| 相位图（4K，异量纲自适应铺满并标注，起点空心圆 + 方向箭头） | 小多图（4K，`--plot-style grid --panel-labels`） |
| --- | --- |
| ![相位图](docs/assets/phase_report.png) | ![小多图](docs/assets/grid_report.png) |

相位图只在两轴量纲相同时强制等比例；量纲不同（如图中 `件/Month` 对 `件`）时自适应铺满画布，并在图内右上角标注量纲提示，见 [RESULT_PLOTS.md](skills/vensim-skill/references/RESULT_PLOTS.md)。

结构图：`preview` 按 MDL 草图几何渲染 SVG/HTML/PNG，PNG 可出 1080p/2k/4K，`--view 视图名` 按视图导出，`--view all` 导出全部视图一览；阴影变量写 `<名称>`（无内侧空格）。字宽是估算值，与 Vensim 中的显示略有差别。下图左为 `ev_adoption_zh` 的 `preview --size 4k`（3840×2160），右为 `health_model` 三视图按 2.11.0 规则重排后的 `preview --view all --size 2160x3840` 一览（三视图 `visual --strict` 零缺陷）。`--view all` 把每个视图裁到各自的内容包围盒，用同一比例尺（各视图字号一致）与统一边距纵向排列；总览只排版视图，不改模型坐标——右图 Delivery 视图左下角的 `Productivity Ratio` / `Workyear Ratio` 一组在 `health_model` 里本来就与主体分离（`layout` 把不连接的这一组排在主体下方），所以它与主体之间仍留有一段空白。

| ![新能源汽车推广 4K 结构图](docs/assets/ev_adoption_zh_4k.png) | ![health_model 视图一览](docs/assets/health_overview_4k.png) |
| --- | --- |

重排后两处放大：阀门旁的流量名按单行实际字宽让位，箭头不再穿过 `Rate C1 to C2/C3/C4`；`Discrepancy` 两侧入线停在文字外，`+`/`-` 与文字分开。

![health_model 流量名放大](docs/assets/health_rate_labels_crop.png)

![health_model Discrepancy 放大](docs/assets/health_discrepancy_crop.png)

## 安装

需要 Python 3.10+。建模、排版、检查和内置仿真只用标准库。

```bash
# skills CLI（skills.sh）
npx skills add 1837620622/vensim-system-dynamics-skill --skill vensim-skill

# GitHub CLI
gh skill install 1837620622/vensim-system-dynamics-skill vensim-skill --scope user
```

或者直接克隆：

```bash
git clone https://github.com/1837620622/vensim-system-dynamics-skill.git
cd vensim-system-dynamics-skill/skills/vensim-skill
./skill.sh doctor          # Windows: skill.cmd doctor
```

`doctor` 报告解释器、可选依赖、本机 Vensim 和中文绘图字体。可选依赖按需安装（在 `skills/vensim-skill` 目录下）：

| 功能 | 安装 |
| --- | --- |
| 结果图 | `python -m pip install -r requirements/plots.txt` |
| PySD 对照 | `python -m pip install -r requirements/pysd.txt` |
| 校准与政策搜索 | `python -m pip install -r requirements/analysis.txt` |
| 排版平面性检查 | `python -m pip install -r requirements/layout.txt` |

## 快速开始

装好之后直接对助手说需求即可，例如“用 Vensim 建一个库存补货模型，中文变量，跑三个情景出图”。也可以手动运行（在 `skills/vensim-skill` 目录下）：

```bash
./skill.sh build assets/templates/inventory_zh.json --output work/inventory.mdl
./skill.sh visual work/inventory.mdl --strict
./skill.sh check work/inventory.mdl --strict
./skill.sh simulate work/inventory.mdl --var 库存 --output results/base.csv
./skill.sh diagnose work/inventory.mdl --dt-check --output results/diagnose.json
./skill.sh graph work/inventory.mdl --var 库存 --output figures/stock_4k.png --size 4k --style report
./skill.sh experiment work/inventory.mdl --spec assets/templates/inventory_scenarios.json \
  --output-dir results/scenarios --plot figures/scenarios.png

# 整理已有模型：输出新文件，原文件不动
./skill.sh check old.mdl --strict
./skill.sh fix old.mdl --apply-polarity --output old_signed.mdl   # 补写推得出的箭头极性
./skill.sh layout old_signed.mdl --output old_layout.mdl
./skill.sh visual old_layout.mdl --strict
./skill.sh check old_layout.mdl --strict
```

输出文件已存在时命令会拒绝覆盖，重跑请换新文件名。`./skill.sh --version` 显示版本，`./skill.sh --help` 列出全部命令。环境变量：`VENSIM_SKILL_WORKERS` 多视图并行进程数；`VENSIM_SKILL_LAYOUT_SECONDS` 单个视图排版时间上限，默认 180 秒，0 表示不限，到时返回当前最好的版面。

## 命令与能力

| 环节 | 命令 | 说明 |
| --- | --- | --- |
| 建模 | `build` `fix` | 由 JSON 写明存量、流向、方程、单位，生成 MDL 并完成排版和极性核对，每条信息箭头都标 `+/-`（含常量和存量初值箭头），推不出的逐条给出 `links` 条目；按 `feedback_loops` 画出核对过的 R/B 回路标记，没声明时给出可直接粘贴的回路建议；可按子系统分视图，跨视图自动生成影子变量；`fix` 按显式选项补单位、删除断裂的箭头、把没人用的输出指标标为 Supplementary，`fix --apply-polarity` 给已有模型的未标号箭头补写推得出的 `+/-`；有箭头缺极性时 `build`、`cld` 退出码为 1（草稿可加 `--allow-unsigned`） |
| 因果回路图 | `cld` | 用建模 JSON 生成每个子系统一张因果回路图和一张总体图：变量为无框文字，连线标 `+/-`，核对通过的回路画 R/B 标记，排版与 `build` 相同 |
| 检查 | `inspect` `audit` `check` `units` | 草图对象、断裂引用、未定义变量、初值循环、缺失单位；`check --strict` 还要求没有 Vensim 的 USE FLAG（没有被使用的变量），并且每条信息箭头都标了极性，缺一条就失败 |
| 诊断 | `diagnose`（别名 `debug`） | 结构化诊断报告：解析/语法、未定义变量、循环依赖、时间设置、缺失单位与可判定的量纲不一致、未标极性箭头、断裂箭头、非原生云、基准运行失败与非有限值/数量级异常/负存量；`--dt-check` 做步长收敛；每条问题给修复建议与对应命令 |
| 排版 | `layout` `visual` `preview` | 四种模式（见下文）；`visual --strict` 检查交叉、压字、重叠、过短箭头和 `<Time>` 预留区；`preview` 生成草图 SVG/HTML 或按草图几何渲染 PNG（`--size 1080p|2k|4k|宽x高`，多视图用 `--view`），字宽为估算值，只用于定位问题和结构示意 |
| 反馈 | `feedback` | 按方程求偏导符号，核对箭头 `+/-` 和指定回路的 R/B；未标号箭头给出建议符号和来源（方程或数值偏导） |
| 仿真 | `simulate` `crosscheck` `convergence` | 内置 Euler 引擎；`simulate` 导出 CSV 宽表/长表（`--long`）或结构化 JSON（`--format json`，含全部运行参数）；与 PySD 逐点对照；dt、dt/2、dt/4 步长收敛检查 |
| 实验 | `experiment` | 命名情景、单因素扰动、网格、蒙特卡洛 |
| 校准与政策 | `calibrate` `optimize` | SciPy 差分进化，有界参数、约束和仿真次数上限 |
| 出图 | `graph` `compare` `plot-data` `vensim-script` | Vensim DSS 风格 PNG 默认 300 dpi，`--size 1080p\|2k\|4k\|宽x高`、`--style default\|plain\|report`、`--plot-style lines\|band\|phase\|grid`，可同时导出 PDF、SVG；也可生成 Vensim 原生自定义图和运行脚本；清单记录数据哈希、字体、像素尺寸和全部参数 |
| Vensim 真机（Windows） | `vensim-info` `capture` `manual` `vensim-selftest` | 检测本机 Vensim 安装、版本与版本类型并按官方功能矩阵门控；截取 Vensim 窗口为 PNG；按过程 JSON 逐步操作 Vensim、每步截图并生成 Markdown/HTML/JSON 操作手册；一条命令在真机自检（打开示例 → Check Model → Units Check → 仿真 → 截图 → 小手册） |

每次仿真都写一份 `.run.json`，记录模型哈希、后端版本、积分方法和时间设置；出图时会核对它，模型改过就拒绝用旧数据出图。

## 诊断

`diagnose` 给出一份可直接读回的结构化 JSON 报告（`--output`），把静态、单位、极性、草图和数值问题分类列清，并给出建议命令：

```bash
./skill.sh diagnose work/inventory.mdl --output results/diagnose.json --dt-check
```

- 静态：MDL 能否读取与解析、表达式语法/未知函数、未定义变量（包括未执行分支里的名字）、循环依赖、缺失的时间控制变量与时间设置。
- 单位：缺失单位；可判定的量纲矛盾（加减/IF 分支两端单位不同，INTEG 流率×时间 ≠ 存量单位），未知函数不猜。
- 草图：未标极性箭头（列出对象 ID 与指向，指向 `fix --apply-polarity`）、断裂箭头、非原生云。
- 数值：基准运行能否完成；非有限值、数量级异常（\|值\| > 1e12）、存量变负；`--set 常量=数值` 可诊断参数覆盖后的行为；`--dt-check` 用 dt、dt/2、dt/4 检查步长收敛。
- 真机核对（Check Model / Units Check 结果窗口截图）：本命令不代替 Vensim，在装有 Vensim 的 Windows 上运行 `vensim-selftest` 或 `manual` 留存截图。

## 目标驱动：只给目标跑完整条链

把目标写成一份 JSON（模板 [goal_template.json](skills/vensim-skill/assets/templates/goal_template.json)，字段与阶段判据见 [GOAL.md](skills/vensim-skill/references/GOAL.md)），一条命令按固定阶段跑完：建模/模板展开 → 诊断与严格检查 → 校准（可选）→ 情景实验与出图（可含 4K）→ 参数与数据导出 → 报告 → 可选的真机操作手册。

```bash
./skill.sh goal run goal.json --output-dir results/goal [--resume]
```

`goal` 的别名是 `vensim-goal`。

- 模型可以来自已有 MDL、建模 JSON，或 `assets/molecules/` 的标准结构模板（一阶衰减、S 形扩散、库存调节、三阶延迟，出处与参数表见 [molecules/README.md](skills/vensim-skill/assets/molecules/README.md)）。
- 每个阶段有确定性的产物和通过判据（`goal_summary.json` 的 `stages.*.checks`）：失败即停、保留已完成产物；输入未变时 `--resume` 复用已通过阶段。
- 输出目录包含：`stages/model/model.mdl`、`stages/validate/diagnose.json` 等检验证据、`stages/study/` 实验与图件、`stages/export/parameters.json`、`base.csv` 与运行清单、`report.md`、`report.html`。
- AI 代理按 SKILL.md 的协议先把目标、时间范围、数据/参数来源、验收标准和交付物收齐（缺什么只问那一项），再运行并逐阶段核验；没有在 Vensim 中核对过的不写成通过。

## Vensim 真机操作手册与截图（Windows）

需要本机安装 Vensim（任选 PLE/PLE+/Professional/DSS）。`vensim-info` 的检测来源：Windows 卸载注册表键（可选，缺失不报错）、Program Files / Program Files (x86) / %LOCALAPPDATA%\Programs 下 `Vensim*` 目录里的可执行文件（含 `venPLE64.exe`）、`%PUBLIC%\Vensim\PLE\*.vrf` 登记文件（产品代码 0x270f=Academic Use Only / 0x63=Limited Time Evaluation、序列号、用户名、登记名、校验值）与 `%APPDATA%\Vensim\venple.ini`，以及可执行文件版本资源；再用 Ventana 官方功能对照表做门控（官方矩阵、快捷键、检测格式与差异见 [VENSIM_EDITIONS.md](skills/vensim-skill/references/VENSIM_EDITIONS.md)）：

```bash
./skill.sh vensim-info                                        # 列出安装、版本、版本类型与能力/缺失功能
./skill.sh vensim-selftest --output-dir results/selftest      # 真机自检：打开自带示例→Check→Units→仿真→截图→小手册
./skill.sh capture --output figures/vensim_window.png         # 截取当前 Vensim 窗口
./skill.sh manual assets/procedures/quickstart_inventory_zh.json --output-dir results/manual
./skill.sh manual assets/procedures/quickstart_inventory_zh.json --check --edition ple   # 任意平台可做的静态校验与门控
```

- 过程文件（[assets/procedures/README.md](skills/vensim-skill/assets/procedures/README.md)）逐步写明动作（启动并带模型路径打开、`dismiss` 按按钮文字处理启动对话框、快捷键、输入、点击按钮、屏幕坐标点击、等待窗口、Check Model、Units Check、Simulation Setup、运行仿真、切视图、命令脚本、退出）、操作说明和预期结果；每一步后按编号保存 PNG 截图。实测每次启动约 4–8 秒会先弹更新检查提示（点 No）和 About（点 Close），带 `*.3vmfx` 自动备份的模型还会问是否打开备份，过程开头先依次点掉。
- 截图后端可替换：按 PrintWindow(PW_RENDERFULLCONTENT) → PrintWindow(0) → BitBlt 依次尝试并逐张做像素判定，全黑或全同色的图丢弃并换下一个，全部不可用则该步失败（不会把全黑图当成功截图）；`manual.json` 记 `backend` 与 `attempts`。
- `manual` 生成 `manual.md`、`manual.html`、`manual.json` 和 `images/NN_*.png`，并附模型参数表（时间设置、存量初值、数值常量、单位）、模型 SHA-256 与运行环境。失败即停并指出卡在哪一步。
- 版本门控：DSS 专属动作（命令脚本）在 PLE/PLE+/Professional 上直接报错并列出官方依据；`.cin` 变更文件与独立 `.vgd` 图集的版本限制同样按官方文档提示。快速上手与自检过程只用键盘/工具步骤，PLE 可直接用。
- 边界（已核实范围）：已在 Wine 11.23 下的真实 Vensim PLE 11.1.0 x64 验证了 About/登记、命令行打开中文模型、Ctrl+T/U/R、Causes Strip、图窗口 Ctrl+S 存 PNG 与启动对话框；真实 Windows 桌面尚未验证，仓库 CI 用假驱动（FakeDriver）验证编排、门控、截图判定与手册组装。首次在真机使用请先跑 `vensim-selftest`。可选的真机冒烟脚本是 `tools/ci_smoke_windows.py`，见 [docs/SMOKE_WINDOWS.md](docs/SMOKE_WINDOWS.md)；仓库 `.github/workflows/` 目前只有 `validate.yml`，该 workflow 文件尚未入库，需维护者在 GitHub 网页手动添加。

### 跨架构运行时（x86_64 / ARM64）与 Personal Agent 部署

Linux 无头环境跑真机路径：**x86_64 用原生 Wine 11.x**（实测 Wine 11.23 + Vensim PLE 11.1.0：`vensim-selftest` 11/11、墙钟 **11.9 s**，v2.11.2 为 48.5 s，4.1×）；**ARM64 用 Hangover 12.0-rc3（Debian 12 / Ubuntu 22.04 / 25.10 用 11.16）+ FEX 2612.1**，回落链 Box64EC → Linux Box64 0.4.6 → qemu-x86_64（ARM64 未在 ARM64 宿主实跑，如实标注）；Windows 直接用 `skill.cmd`。

```bash
./skill.sh runtime probe            # 架构/页大小/ntsync/显示/Wine/模拟器 DLL + 推荐方案与回落链（JSON）
./skill.sh runtime install-plan     # BYO 安装清单：官方 URL、大小、SHA-256、校验命令（JSON，不下载）
./skill.sh runtime check            # Xvfb + wineserver -p + Wine + Windows Python + vensim-info 冒烟（JSON）
runtime/wine-run.sh vensim-selftest --output-dir 'Z:\out\selftest' --edition ple --quiet
```

- `runtime/wine-run.sh`：免 root，自建 Xvfb 显示号、`wineserver -p` 常驻复用、每 prefix 一把 `flock`、`WINEDEBUG=-all`、`WINEDLLOVERRIDES=mscoree,mshtml=`、`PYTHONUTF8=1`，退出只清自己的 PID；ARM64 默认 FEX，崩溃自动记录并回落 Box64EC。
- `runtime/manifest.json` 只记官方下载 URL、字节数与 SHA-256（Hangover 12.0-rc3 / 11.16、Box64 0.4.6、FEX 2612.1、Vensim PLE 11.1.0 安装器），仓库不带任何闭源二进制/安装器/微软字体/第三方 DLL。
- **调用契约**：`vensim-info` / `capture` / `manual` / `vensim-selftest` / `runtime` 的 stdout 是单一 JSON 对象（日志与 `[PASS]` 明细走 stderr），支持 `--out-json`、`--quiet`、`manual|selftest --timeout`；统一退出码 0 成功 / 1 失败 / 2 用法 / 3 无 Vensim 或门控 / 4 运行时不可用 / 5 超时 / 130 中断。MCP / Claude Code / Codex 包装示例、容器约束、golden prefix、排障表见 [RUNTIME_WINE.md](skills/vensim-skill/references/RUNTIME_WINE.md) 与 [DEPLOY_PERSONAL_AGENT.md](docs/DEPLOY_PERSONAL_AGENT.md)。

## 排版规则

| 模式 | 做什么 |
| --- | --- |
| `auto`（默认） | 原图合格就不动；只有一两处压字时只挪那几个变量，或只重排弧线；问题多时才整体重建 |
| `natural` | 整体重建，`build` 新建模型时使用 |
| `refine` | 只移动辅助变量，存量、阀门、流量名不动 |
| `preserve` | 坐标不动，只重排弧线 |

几条主要规则和依据：

- 存量方框最小 96×48（官方示例中位数约 104×56），中文名 10 个字以内一行写完，更长的折成长度相近的两行；云到阀门 80px，阀门到存量不少于 120px（官方示例中位数 76px、124px）。
- 信息线默认画直线（`shape=0`）；只有反馈回路、双向/平行边、避障（直连会穿字/穿管/交叉）、以及弦长 ≥260px 的跨区域长连线才画三点圆弧（单控制点，回路/避障目标 0.12、长连线轻微弯曲且拱高 ≤26px）。写进 `.mdl` 时直线用官方 `shape=0` 记录，圆弧用等价的 `shape=3` Polyline Arrow（4–16 个采样点），兼容 Vensim 11 默认草图渲染器；`layout --arrow-encoding arc` 可写回旧式 `shape=1` 单控制点圆弧。
- 存量链水平排列，相邻两行中心至少隔 200px（教材模型中位数约 180px）。跳过中间存量的流量画成绕行支路或直角折线管道，两种画法都取自 Duggan 教材原图。
- R/B 回路标记在排版时是占位的节点：被所属回路的中心吸引、落在回路里面，其他变量围绕它排布，圈的方向按回路走向画；隐藏的变量连同进出箭头一起不画（Vensim Hide/unhide 文档）。
- 每条箭头都标正负号，这是原则性要求（2.6.0 起）。方程推不出的用基准运行数值偏导，再推不出的（时间开关、平滑时间、分母可正可负的比值）由建模者在 `links` 里写明并注明成立条件；已有 MDL 用 `fix --apply-polarity` 补写推得出的符号，推不出的会逐条列出。紧密布局里的 `+/-` 符号不得挤在一起或压线（符号中心距 ≥15px），`visual --strict` 与排版会逐条检查修正。规则见 [FEEDBACK.md](skills/vensim-skill/references/FEEDBACK.md)。
- 新建模型自动避开 Vensim 打开时的 USE FLAG 提示：没人用的输出指标标 Supplementary，没人用的常量直接报错（Vensim 文档：未使用变量只是提示、不影响仿真，标 Supplementary 可消除）。
- 零交叉。结构上不可平面时（如 K3,3）用影子变量引出连线，报告逐条列出。
- 大模型按子系统分视图，视图之间用变量或影子变量连接（Vensim *How Views Work*）。每个视图 6–40 个定义变量是本工具的设计取值，不做碎视图。

完整规则见 [APPEARANCE.md](skills/vensim-skill/references/APPEARANCE.md)。

## 参考模型

[reference_models](skills/vensim-skill/assets/reference_models/README.md) 收录了 7 个真实教材模型（Duggan *System Dynamics Modeling with R* 5 个、SDXorg 测试模型 2 个，均为 MIT 许可，与上游逐字节一致），覆盖单链、老化链、绕行支路、多视图和影子变量。它们有两个用途：排版时参考作者的画法，测试时检查排版和仿真没有退化。内置引擎与 PySD 对这 7 个模型的全部标量变量逐点一致，缩放误差不超过 1e-15；图形函数不能单独导出，由调用它的变量间接检验。

## 目录

```text
skills/vensim-skill/
├── SKILL.md              技能入口：硬性规则、工作顺序、命令
├── skill.sh / skill.cmd  macOS、Linux 与 Windows 入口
├── scripts/              解析、排版、检查、仿真、出图
├── references/           按需阅读的规则说明
├── assets/templates/     建模、实验、排版、出图 JSON 模板
├── assets/examples/      三个中文示例 MDL
├── assets/molecules/     标准结构模板库（一阶衰减、S 形扩散、库存调节、三阶延迟）
├── assets/procedures/    真机操作过程 JSON（自检、快速上手）
├── assets/reference_models/  7 个教材模型及其许可证
├── assets/fonts/         内置思源黑体（SIL OFL 1.1）与许可、来源清单
├── runtime/              跨架构运行时：probe.py、manifest.json、wine-run.sh
└── requirements/         可选依赖与版本下限
tests/                    回归测试
docs/                     开发说明、Personal Agent 部署指南与 README 图片
```

## 已知边界

- 内置引擎覆盖常见标量函数；数组、宏、外部数据请用 PySD 或 Vensim。
- 两个 Python 后端一致，不代表与 Vensim 逐点相同。
- PySD 解析不了部分老版本官方示例和带数组的模型。
- 字宽和折行是估算值，最终图面以 Vensim 为准。
- 结果图 SVG/PDF 自带字形；草图预览 SVG/HTML 与 `manual.html` 是浏览器文档，依赖查看机器上的中文字体（CSS 回退栈），不含嵌入字体。
- 没有 Vensim 的环境只能交付 MDL 和检查报告，要写明“未在 Vensim 中核对”；Vensim 原生结果图和 Check Model / Units Check 需要在装有 Vensim 的机器上做。
- `vensim-script` 生成的命令脚本（`.cmd`）只在 Vensim DSS 中执行，`.cin` 变更文件也不支持 PLE / PLE Plus（官方文档）；不支持的版本请用 `graph` / `plot-data` 出图。
- `capture`/`manual`/`vensim-selftest` 的真实 Vensim 窗口驱动是 Windows 实现，本仓库测试环境没有 Vensim，真机行为（窗口响应、截图内容）需要在本机用 `vensim-selftest` 核对；无交互桌面的 CI 主机上截图可能是全黑/全同色，`vensim-selftest` 会如实报告。
- 过程文件里的快捷键按 Vensim 官方 Keyboard Shortcuts 页面编写（Ctrl+O/R/T/U/E、PageUp/PageDown、Alt+F4），不同版本或自定义快捷键设置可能需要调整。

## 开发

```bash
python -m pip install -r skills/vensim-skill/requirements/dev.txt
python -m pytest -q
python -m ruff check . && python -m ruff format --check .
python -m bandit -r skills/vensim-skill/scripts -q
```

CI 配置覆盖 Ubuntu、macOS、Windows 和 Python 3.10–3.12；本地在 macOS 上用 Python 3.12（装齐 PySD、matplotlib、SciPy）跑过全部测试，3.10 和 3.14 跑过不含可选依赖的核心测试。详见 [DEVELOPMENT.md](docs/DEVELOPMENT.md)。规则依据与已知边界见 [REFERENCES.md](skills/vensim-skill/references/REFERENCES.md)。

## 作者与许可

作者：传康KK（万能程序员） · GitHub [1837620622](https://github.com/1837620622)

源代码公开。个人学习、课程作业、学位论文和非商业学术研究可以免费使用；复制、修改和非商业再分发须保留作者署名和许可证。

商业使用须事先购买商业授权，包括收费建模或咨询、为付费客户制作的交付物、收费产品或服务，以及出售本软件的副本。授权请联系邮箱 chuankangkk1@gmail.com，或在 GitHub [1837620622](https://github.com/1837620622) 的仓库提交 issue。完整条款见 [LICENSE](LICENSE)，以前版本的副本继续适用各自随附的许可证。`reference_models` 中的第三方模型保留各自的 MIT 许可。
