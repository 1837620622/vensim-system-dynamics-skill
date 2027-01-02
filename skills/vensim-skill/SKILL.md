---
name: vensim-skill
description: "Build, lay out, check and simulate Vensim system dynamics models (.mdl). Use when the user wants a stock-and-flow or causal loop diagram in Vensim, needs an existing MDL tidied (overlapping labels, crossing arrows, messy views), wants polarity and R/B loop checks, or needs reproducible simulation, scenario, sensitivity, calibration or policy runs with publication-quality Python plots. Chinese variable names by default; Windows, macOS and Linux."
license: "Source-available; non-commercial free, commercial licence required; see LICENSE"
compatibility: "Python 3.10+ on Windows, macOS and Linux (CI: Ubuntu, macOS, Windows; Python 3.10-3.12). Build, layout, check and the built-in simulation use the standard library only. Optional: PySD for crosscheck, matplotlib for plots, SciPy for calibrate/optimize, networkx for the planarity check. Vensim for native .mdl checks and structure pictures (Windows native, or Wine on Linux: x86_64 measured with Wine 11.23 + Vensim PLE 11.1.0; ARM64 via Hangover+FEX documented, not run on ARM64 here); Vensim DSS for command scripts and Changes (.cin) files (not available in PLE or PLE Plus per Ventana documentation)."
metadata:
  version: "2.12.1"
---

# Vensim 建模、排版与仿真

从模型结构和方程出发生成或整理真实的 `.mdl`，用命令完成排版和检查，再做可复现的仿真和结果图。本工具是独立项目，不是 Ventana 官方产品。

## 运行方式与两层架构

- **沙箱主路径（默认，无需本地电脑/Vensim）**：从目标规格到 MDL 建模、诊断、仿真、全部结果图/相位图/小多图/结构图（PNG/SVG/PDF）与报告都用纯 Python 在无显示环境完成，开箱即用。
- **真机验证/截图层（可选）**：只在需要核对真实 Vensim 计算结果或截取软件界面图时才调用 `vensim-info`、`capture`、`vensim-selftest`、`manual`；没装 Vensim 或驱动失败时不得阻断沙箱主流程，在报告里如实写明未在 Vensim 中核对。

| 场景 | 做什么 | 依赖 |
| --- | --- | --- |
| 日常主路径（AI 沙箱） | 纯 Python 建模、诊断、仿真与全部出图/报告 | Python 3.10+，可选 matplotlib/PySD/SciPy，无显示环境 |
| GitHub Actions | 只负责冒烟测试与跨平台兼容性回归 | 仓库 CI；真机冒烟脚本 `tools/ci_smoke_windows.py` 需 `VENSIM_PLE_SETUP_URL`（缺失时 skipped）；其 workflow 文件未入库，`.github/workflows/` 目前只有 `validate.yml` |
| 验证与真实软件截图 | 仅两种方案：① 本地 Windows / macOS 电脑；② 云 Linux + Wine | 该环境里的 Vensim，按需显式运行 |

## 跨架构运行时（x86_64 / ARM64）与 Personal Agent 调用要点

真实 Vensim 验证/截图（`vensim-info` / `vensim-selftest` / `manual` / `capture`）需要 Windows 窗口。Linux 无头环境按架构选：

- **x86_64（实测）**：系统或便携 **Wine 11.x（wow64/amd64）** + Xvfb + **prefix 里的 Windows Python**（`C:\python-embed\python.exe`，不是 Linux 原生 python）。
- **ARM64（未在 ARM64 实跑）**：**Hangover 12.0-rc3（Debian 12 / Ubuntu 22.04 / 25.10 用 11.16）+ FEX 2612.1**，免 root 解包即用；`HODLL64=libarm64ecfex.dll`、`FEX_TSOENABLED` 保持默认开；4K 页内核优先。回落：同 Wine 换 `box64ec.dll`（`BOX64_DYNAREC_STRONGMEM=1→2`）→ Linux Box64 0.4.6 + x86_64 Wine → qemu-x86_64。16K/64K 页会报警告。
- **Windows**：直接用 `skill.cmd` 与本机 Vensim，不需要 Wine。

黄金提速与底线（实测 48.5 s → 11.9 s，4.1×）：

- `runtime/wine-run.sh <命令...>` 一键包好：自建 Xvfb 显示号、`wineserver -p` 常驻复用（冷启 4.24 s → 热启 0.064 s/次）、`WINEDEBUG=-all`（stderr 53 KB → 0）、`WINEDLLOVERRIDES=mscoree,mshtml=`、`PYTHONUTF8=1`、每个 `WINEPREFIX` 一把 `flock`；退出只清自己的 PID，**别在共享 prefix 上 `wineserver -k`**（会杀掉别人的任务）。
- `wait_ready()` 事件驱动等主窗（含 `Workbench Variable`）并顺手点掉 Splash/更新检查/自动备份；可选对话框超时 ≤0.5 s；截图惰性后端（首个可用即停）+ 质量不足自动重试（≤5×0.2 s）。
- `dismiss_dialog` 只认对话框（`#32770` 或已知标题或具体标题正则），**绝不点主窗口**，点完验证窗口已消失，否则如实失败。
- 沙箱环境每次 shell 调用都是新 `/tmp`/PID 命名空间：`wineserver -p` 的复用得在**一次调用内**批量跑；长驻容器才能跨调用复用。`/tmp` 只有 128 MB（tmpfs），`ulimit -n=1024`，无 root / binfmt / FUSE。
- **调用契约**：`vensim-info` / `capture` / `manual` / `vensim-selftest` / `runtime probe|check|install-plan` 的 stdout 只有一个 JSON 对象（日志走 stderr）；`--out-json PATH`、`--quiet`、`manual|selftest --timeout`。退出码：`0` 成功，`1` 检查/步骤失败，`2` 用法，`3` 无 Vensim/门控，`4` 运行时不可用，`5` 超时，`130` 中断。判定看 JSON 的 `pass`/`ok`，失败时退出码不会为 0。
- 合规：仓库不带任何闭源二进制/安装器/微软字体/第三方 DLL，`runtime/manifest.json` 只存官方 URL + 大小 + SHA-256；Vensim 安装包 BYO（`innoextract` 解包得到的是占位 vrf，不能直接用，不得伪造登记）。

完整部署、环境变量表、BYO 安装、并发与 golden prefix、MCP / Claude Code / Codex 包装、排障表见 [RUNTIME_WINE.md](references/RUNTIME_WINE.md) 与仓库根的 [docs/DEPLOY_PERSONAL_AGENT.md](../../docs/DEPLOY_PERSONAL_AGENT.md)。

## Vensim 版本兼容（9 / 10 / 11）

- 本技能在 **Vensim PLE 11.1.0（Wine 11.23 真实运行）**实测通过检测、打开中文模型、Check/Units、仿真、截图与结构图预览；**Vensim 9/10 在本环境没有可执行文件，未真机实跑**，输出只用 Vensim 5 起沿用的 `V300` 官方草图字段（文档层面与 9/10 兼容）。
- **Vensim 11 默认草图渲染器**在 Wine 下会把 `shape=1` 单控制点圆弧箭头画成横穿画布的长直线（官方参考模型同样复现）。因此 `build`/`layout` 默认把普通单向/短连接写成官方 `shape=0` 直线，只有反馈回路、双向/平行边、避障与跨区域长连线写等价的官方 `shape=3` Polyline Arrow（4–16 个采样点，沿裁剪后圆弧）；解析时自动归一化为单控制点圆弧。`layout --arrow-encoding arc`（或配置 `"arrow_encoding": "arc"`）保留旧式圆弧写法；`audit` 的 `legacy_arc_arrows` 会警告旧文件里的此类圆弧。打开别人给的旧模型遇飞线，在 Vensim 11 里 View → Compatible graphics（或 `venple.ini [vensim] Renderer=1`）即可。
- 新建模型的草图头写 `zoom=5`（fit to screen）与 `ppix,ppiy=96`；中文 5 字以上标签按字体留宽不折出孤立尾字。
- `vensim-script` 增加 `--vensim-11`（`SPECIAL>CONTINUEONERROR|2`）与 `--headless`（附 `vensim -headless run_all.cmd` 说明）；这些是 DSS 能力，已按官方文档适配并有契约单测，本环境只有 PLE，**未在 DSS 真机执行**。官方 10→11/11.1 变化见 [VENSIM_EDITIONS.md](references/VENSIM_EDITIONS.md)。

## 硬性规则

1. **坐标交给命令，不手写。** 新模型用 `build` 从 JSON 生成，已有模型用 `layout`。不要自己算坐标、改草图记录或画示意图代替 MDL。排版规则（间距、弧度、绕行支路、回路标记位置）已经写在代码里，依据见 [APPEARANCE.md](references/APPEARANCE.md)。新模型的 JSON 从 [ev_adoption_zh.json](assets/templates/ev_adoption_zh.json) 复制起步，视图、links、feedback_loops 和命名都照它的写法。
2. **已有模型默认 `auto`。** 作者的版面合格就不动；只有一两处压字时只挪那几个变量；问题多时才重建。用户明确要求重画时才用 `--mode natural`。
3. **交付前 `visual --strict` 和 `check --strict` 必须通过**：`visual` 管几何（零交叉、不压字、文字不重叠、没有过短箭头、`<Time>` 预留区空着），`check` 管 Vensim 打开时的提示（缺单位、没有被使用的变量）。报告里列出的对象 ID 要逐个处理，不能靠删线、隐藏或改方程过关。原图里保留、`auto` 也消不掉的问题（如 Overshoot 的 1 处穿字），要在交付说明里写明对象 ID，不能算通过。
4. **排版不改模型。** 输出写新文件，方程区逐字节不变。唯一的结构改动是 natural 在不可平面处加的影子引用，报告里逐条列出，因果关系不变。
5. **视图划分按默认规则，需求未说明时先确认。** 两种组织方式必须在建模前定下，需求没写清就先问使用者（或按下面的默认给出建议后请对方拍板）：(a) **单视图模式**（全部变量画在一个 View 里）：适合 ≤ ~25–30 个定义变量或单一主题、需要一图看完的模型；(b) **单 MDL 多视图模式**（一个 `.mdl` 里放 3–5 个或更多 Vensim Views，如 `Main`、`Demand`、`Supply`、`Finance`）：适合 > 30 个定义变量或明确 ≥ 3 个子系统的模型，每个视图 6–40 个定义变量（一个子系统通常 10–30 条方程），总览不超过 8 个板块；跨视图引用用灰色影子变量 `<变量名>`（无内侧空格、只出箭头不进箭头、每个变量只在一个视图定义），映射写在建模 JSON 的 `view` 字段里。不做一个变量一个视图、两三个变量的碎视图，也不把上百个变量挤在一个视图。**不把互不耦合的独立模型塞进同一 `.mdl` 的不同视图**：检测到独立连通分量时 `diagnose` 会建议拆成独立 `.mdl`。依据：Ventana *How Views Work* / *Models and Views* / *Defined & Shadow Variables*、Sterman (2000) *Business Dynamics* pp. 97–102（子系统总览 + CLD + 各子系统 SFD）、AnyLogic *The Big Book of Simulation Modeling* Ch. 5 与 Ventana 论坛实践（每子系统 10–30 条方程、板块 < 8）。
5b. **影子变量默认显示，不隐藏。** 常规模型与科研图一律显示影子变量（布局默认 `shadow_visibility: preserve`）；影子变量本身就是为了减少长箭头、同时保留因果透明度而设，拥挤时调整子系统划分或视图布局，而不是隐藏。只有使用者明确要求「逐步展开演示版」时才用隐藏层级（`shadow_visibility: all` 或原生 Hide/unhide 深度），并在交付说明里注明 Vensim PLE 不支持 Hide。`diagnose` 遇到被隐藏的影子变量会给 `hidden_shadow` 警告。依据：Ventana *Defined & Shadow Variables*（22890.html）、*Hide/unhide*（22955.html）、*View Menu*；MIT Sloan 15.871（Sterman, Repenning, Rahmandad）。
6. **图面朴素。** 存量画方框，流量画阀门和双线管道，其余变量只写名字。信息线统一黑色（`monochrome`），或 Vensim 传统纯蓝（`native-blue`）。图内只放变量、极性、延迟标记和核对过的 R/B，不加标题、水印、底色、说明框或装饰。
7. **新模型默认中文变量名。** 用户要求英文时用英文；Vensim 函数和 `INITIAL TIME` 等控制变量保持英文。修改已有模型时不改变量名。
8. **每条箭头都标正负号，这是原则性要求。** SFD 和 CLD 里的每条信息箭头（含常量引出的箭头和存量初值箭头）都要有 `+` 或 `-`，`build` 默认 `polarity: all`。符号按方程判断，不按变量名或曲线涨跌猜；方程推不出的按基准运行数值偏导确定，仍推不出的（时间开关、平滑或延迟时间、分母可正可负的比值等）由建模者按经济或物理含义在 `links` 里写明，并在说明里写成立的取值范围。`build`、`cld` 遇到无极性箭头时退出码为 1（草稿阶段可加 `--allow-unsigned`），`check --strict` 同样失败。已有 MDL 没有 JSON 时用 `fix --apply-polarity` 补写方程或数值偏导推得出的符号，它不改方程，推不出的列在 `unsigned_remaining` 里，由建模者判断后在 Vensim 里补标并在说明里写依据。用 `feedback` 核对回路，未标号箭头的 `suggested` 字段给出建议符号和来源。
9. **参数来自当前资料。** 时间范围、初值、参数、情景幅度、抽样次数和种子都按当前任务确定；示例和参考模型里的数值不能拿来填空。缺资料时列出缺项。
10. **结果图用 Python 出，默认 4K。** 数据图、结果图、相位图、小多图、结构图 PNG 默认按 4K（`--size 4k`，3840×2160）出，科研/报告场景用 `--style report`；`goal` 报告流程默认就是 4K + report。`graph`/`compare`/`plot-data` 的命令行 `--size` 默认值保留兼容旧行为（1890×1140），**Agent 调用这些出图命令时默认传 `--size 4k --style report`**（用户明确要求其它尺寸/风格时除外），需要矢量时加 `--formats png,svg,pdf`；`--size 1080p|2k|4k|WxH` 仍可选。坐标框细线、刻度朝内、无网格；颜色和线型同时区分曲线；超过 8 条曲线分组出图（`max_lines`），蒙特卡洛画分位带；数据不平滑、不删点。样式与验收标准见 [RESULT_PLOTS.md](references/RESULT_PLOTS.md)。
10b. **中文与字体。** Python 出图默认使用内置的 Source Han Sans SC（思源黑体简体 Regular，`assets/fonts/SourceHanSansSC-Regular.otf`，SIL OFL 1.1，中西文同字体同基线）；系统字体只作后备（Windows：Microsoft YaHei、SimHei、SimSun、DengXian；macOS：PingFang SC、Songti SC、STHeiti；Linux：Noto Sans CJK SC、WenQuanYi）。每次出图前逐字检查字形，缺字先换回退字体，仍缺字就列出缺的字符并报警：`audit` 打印缺字警告，`visual --strict` 判不通过，导出清单 `.plot.json` 的 `glyph_coverage` 与 stderr 记录缺字；交付前处理掉 `glyph_missing`。结果图 SVG 文字转路径、PDF 嵌入字体，PNG 保持像素与 DPI；三种样式与 1080p/2k/4k 的字号、字重、行距、边距规范见 [APPEARANCE.md](references/APPEARANCE.md) 与 [RESULT_PLOTS.md](references/RESULT_PLOTS.md)。Vensim 自身字体（草图 `Vensim Sans SC`、图表字体、界面字体）只读诊断见 `vensim-info` 的 `font_diagnostics` 与 [VENSIM_EDITIONS.md](references/VENSIM_EDITIONS.md)；Wine 控件字体替换只属于 Wine 环境，不要改用户注册表。
11. **结构图从 Vensim 导出。** `preview` 生成的 HTML/SVG/PNG 用估算字宽，只用来定位问题和交付前的结构示意（PNG 可出 1080p/2k/4K）。没有 Vensim 时交付 MDL 和检查报告，并写明“未在 Vensim 中核对”。
12. **如实报告。** 几何检查通过（`pass`）和已在 Vensim 中核对是两回事；没做的检查不能写成通过。内置引擎或 PySD 的结果不能说成 Vensim 原生运行。真机操作和截图只来自 `manual`/`vensim-selftest` 在真实 Vensim 上的实际执行（本地 Windows/macOS 或云 Linux + Wine）；没有真机运行时不得输出截图或宣称手册已完成。`manual`/`vensim-selftest` 会硬性核对启动对话框（更新检查 No、About Close、自动备份 No）、Check/Units 结果框文本（`Model is OK.` / `Units are OK`）、运行后模型目录出现新的 `.vdfx`，并要求相邻截图 SHA 不同、黑像素占比 ≤ 50%、尺寸合理不越界；任何一步失败都写进手册标为失败并返回非零退出码，绝不写 OK。`vensim-selftest` 的 stdout 是单一 JSON（`pass`、`summary`、`checks`），退出码 0 才代表通过。
13. **先诊断再结论。** 交付前跑 `diagnose --dt-check`：静态（未定义变量、语法、循环依赖、时间设置）、单位、极性、草图、数值（非有限值/数量级/负存量）问题逐条处理；报告里区分“已在本机验证”和“需要在 Vensim 里核对”。

## 工作顺序

1. 读模型或资料：`doctor` 看环境，`inspect`、`audit`、`check` 看结构和方程。截图只用来定位问题，不能据此猜方程。
2. 先修语义问题（未定义变量、断裂引用、缺初值、缺单位、没有被使用的变量），再排版。
3. 新模型：照模板写建模 JSON（格式见 [SPECIFICATIONS.md](references/SPECIFICATIONS.md)），`build` 生成 MDL，排版、极性和回路核对一起完成（二十几个变量约需 15 秒，上百个变量、多个视图时几分钟，多视图按 CPU 数并行，不要中断）。需要因果回路图时用同一份 JSON 跑 `cld`，得到每个子系统一张 CLD 和一张总体 CLD。输出里的每条“建议”都要处理：名字过长就精简，没声明的回路按给出的条目补进 `feedback_loops`，常量被移到别的视图就改 JSON；改完重新 `build`。
4. 已有模型：先 `check --strict`；缺极性就 `fix --apply-polarity --output 新文件`，缺单位用 `fix --units-map`，没人用的输出指标用 `fix --mark-supplementary`（几个选项可一次写）。然后 `layout` 输出新文件，`visual --strict` 和 `check --strict` 复查；不合格时按报告里的对象 ID 处理，必要时用 `node_positions` 固定个别变量后重跑。单个视图排版默认最多 180 秒（`VENSIM_SKILL_LAYOUT_SECONDS` 可调，0 表示不限），到时返回当前最好的版面。
5. 在 Vensim 中打开每个视图，运行 Check Model 和 Units Check，导出结构图。
6. 仿真和实验：`simulate`、`experiment`、`convergence`；装了 PySD 时用 `crosscheck` 对照。结果图用 `graph` 或 `plot-data`（**默认传 `--size 4k --style report`**；Vensim DSS 观感 + Okabe–Ito 色盲安全配色，`--style default|plain|report`，`--size 1080p|2k|4k|宽x高`，`--plot-style lines|band|phase|grid`，`--xlabel/--ylabel/--title`、`--xlim/--ylim`、`--palette`、`--panel-labels`；布局留白、图例/编号避让、等比例相位图、3.5 in 单栏最小有效字号 6 pt 等验收标准见 [RESULT_PLOTS.md](references/RESULT_PLOTS.md)）；要 Vensim 原生结果图时用 `vensim-script` 生成 `.cin`、`.vgd` 和 `.cmd`，在 Vensim DSS 中运行（PLE/PLE+ 不支持命令脚本与 `.cin`，见 [VENSIM_EDITIONS.md](references/VENSIM_EDITIONS.md)）。
7. 交付 MDL、CSV/JSON（含`.run.json` 完整参数）、4K 图件（PNG；需要时附 SVG/PDF）、诊断报告（`diagnose`）和检查报告；不交付 `preview` 调试图和临时文件。多视图模型的 `diagnose` 报告 `sections.views` 会列出各视图规模、跨视图影子接口（哪个视图定义、哪些视图引用）与耦合分量。需要真实 Vensim 操作手册或核对真实计算结果时，在本地 Windows/macOS 或云 Linux + Wine 的 Vensim 上用过程 JSON（[procedures/README.md](assets/procedures/README.md)）跑 `manual`，或先跑 `vensim-selftest` 自检；这些失败不阻断沙箱主流程，报告里如实写明未在 Vensim 中核对。

## 命令

在 skill 目录执行；Windows 把 `./skill.sh` 换成 `skill.cmd`。需要 Python 3.10+。

```bash
./skill.sh doctor
./skill.sh build model.json --output work/model.mdl
./skill.sh cld model.json --output work/model_cld.mdl                    # 子系统 CLD + 总体 CLD
./skill.sh audit work/model.mdl
./skill.sh check work/model.mdl --strict                                 # 缺单位、没人用的变量也算失败
./skill.sh fix work/model.mdl --output work/model_fixed.mdl --mark-supplementary  # 没人用的输出指标标 Supplementary
./skill.sh fix old.mdl --output work/old_signed.mdl --apply-polarity  # 已有模型补写推得出的箭头极性
./skill.sh feedback work/model.mdl --spec model.json --strict
./skill.sh layout work/model.mdl --output work/model_layout.mdl          # 默认 auto
./skill.sh layout work/model.mdl --output work/redrawn.mdl --mode natural
./skill.sh layout old.mdl --output work/old_v10.mdl --arrow-encoding arc   # 保留旧式 shape=1 圆弧（默认 polyline 兼容 Vensim 11）
./skill.sh visual work/model_layout.mdl --strict
./skill.sh simulate work/model_layout.mdl --output results/base.csv     # 不写 --var 导出全部变量；--format json / --long 可选
./skill.sh diagnose work/model_layout.mdl --output results/diagnose.json --dt-check   # 别名 debug
./skill.sh compare work/model_layout.mdl --scenario work/policy.mdl --var 库存 --output figures/compare.png
./skill.sh graph work/model_layout.mdl --var 库存 --output figures/stock_4k.png --size 4k --style report
./skill.sh preview work/model_layout.mdl --output figures/model.png --size 4k   # 结构图 PNG（估算字宽）
./skill.sh preview work/multi.mdl --view all --output figures/overview.png   # 多视图一览（或 --view 视图名）
./skill.sh crosscheck work/model_layout.mdl --var 库存 --output results/crosscheck.json
./skill.sh experiment work/model_layout.mdl --spec experiment.json --output-dir results/runs --plot figures/runs.png
./skill.sh convergence work/model_layout.mdl --var 库存 --output results/convergence.json
./skill.sh calibrate work/model_layout.mdl --spec calibration.json --data observed.csv --output-dir results/fit
./skill.sh optimize work/model_layout.mdl --spec policy.json --output-dir results/policy
./skill.sh vensim-script work/model_layout.mdl --spec experiment.json --output-dir results/dss   # Vensim DSS 原生结果图（--vensim-11 / --headless 适配 11.1）
# Windows 真机（需本机安装 Vensim；其他平台只能 --check）：
./skill.sh vensim-info
./skill.sh vensim-selftest --output-dir results/selftest --quiet --out-json results/selftest.json
./skill.sh capture --output figures/vensim_window.png
./skill.sh manual assets/procedures/quickstart_inventory_zh.json --output-dir results/manual --quiet
# 跨架构运行时（Linux 无头，x86_64 原生 Wine / ARM64 Hangover+FEX）：
./skill.sh runtime probe            # 架构/页大小/ntsync/显示/Wine/DLL + 推荐与回落链（JSON）
./skill.sh runtime install-plan     # BYO 官方 URL + 大小 + SHA-256 与校验命令（JSON，不下载）
./skill.sh runtime check            # Xvfb + wineserver -p + Wine + Windows Python + vensim-info 冒烟（JSON）
./skill.sh goal run goal.json --output-dir results/goal   # 目标驱动：建模型→诊断→校准→情景/图件→导出→报告（别名 vensim-goal）
```

各命令加 `--help` 查看完整参数，`--version` 显示版本。输出文件已存在时命令会拒绝覆盖，重跑请换新文件名或新目录。

## 目标驱动：只给目标跑完整条链

使用者只给出目标时，写目标规格 JSON 并运行 `goal run`，阶段依次为 plan → model → validate → calibrate（可选）→ study → export → manual（可选）→ report，每阶段有产物与通过判据，失败即停，输入未变时 `--resume` 可复用已通过阶段（详见 [GOAL.md](references/GOAL.md)）：

```bash
./skill.sh goal run goal.json --output-dir results/goal [--resume] [--check]
```

代理执行时先向使用者收齐这些信息，缺什么只问那一项：

1. 目标：研究问题、要比较的情景或政策、预期结论形式。
2. 模型来源：已有 MDL、建模 JSON，还是从 `assets/molecules/` 的标准结构模板（一阶衰减、S 形扩散、库存调节、三阶延迟）起步。
3. 时间范围与粒度：时间单位、初末时间、步长、保存间隔。
4. 数据与参数来源：每个常量/初值的数值出处；校准时观测数据的路径、单位与时间单位。（只有使用者才有的数据必须停下问，不得编造或用示例数值顶替。）
5. 验收标准：诊断错误/警告限值、是否 `check --strict`/`visual --strict`、dt 收敛容差、是否 PySD `crosscheck`。
6. 交付物：输出变量、图件尺寸（默认 4k，可选 1080p/2k/4k）与风格（默认 report，可选 default/plain/report）、图型（lines/band/phase/grid）、格式（png/pdf/svg）、参数与数据表、报告、是否需要 Vensim 真机操作手册。

每阶段结束后看 `goal_summary.json` 的 `stages.*.checks`：失败就按 `diagnose.json` 的 `suggestion` 和报错原文修，修好后用新输出目录或 `--resume` 重跑；报告里如实写明哪些在本地验证、哪些需要 Vensim 核对、`manual` 阶段是否 `blocked`。目标驱动中的校准使用 SciPy 差分进化（内置、可复现）；Vensim PLE 没有校准/优化与敏感性工具（见 [VENSIM_EDITIONS.md](references/VENSIM_EDITIONS.md)），需要 Vensim 原生校准/敏感性的任务只能用 DSS/Professional 并在报告里声明。

## 按需阅读

| 文件 | 什么时候读 |
| --- | --- |
| [APPEARANCE.md](references/APPEARANCE.md) | 排版、视图划分、排版模式和配置 |
| [FEEDBACK.md](references/FEEDBACK.md) | 箭头极性、R/B 回路判断与标注位置 |
| [SIMULATION.md](references/SIMULATION.md) | 支持的函数、时间设置、后端对照、批量实验、校准与政策搜索、研究报告要求 |
| [RESULT_PLOTS.md](references/RESULT_PLOTS.md) | 结果图样式、尺寸预设（4K）、风格与绘图类型 |
| [NOTATION.md](references/NOTATION.md) | 符号、布局、结果图规范的官方与文献依据 |
| [GOAL.md](references/GOAL.md) | 目标规格字段、阶段产物与通过判据、AI 代理协议 |
| [VENSIM_EDITIONS.md](references/VENSIM_EDITIONS.md) | PLE/PLE+/Pro/DSS 功能矩阵、快捷键、`vensim-info` 检测来源与门控 |
| [RUNTIME_WINE.md](references/RUNTIME_WINE.md) | 跨架构运行时（x86_64 原生 Wine / ARM64 Hangover+FEX+Box64 回落）、无头容器约束、BYO 安装、统一退出码/JSON/MCP 契约、排障表 |
| [SPECIFICATIONS.md](references/SPECIFICATIONS.md) | 建模、实验、校准 JSON 与过程文件字段 |
| [REFERENCES.md](references/REFERENCES.md) | 规则依据与已知边界 |
| [reference_models](assets/reference_models/README.md) | 7 个真实教材模型；遇到老化链、绕行支路、多视图时先看作者怎么画 |

内置引擎覆盖常见标量函数，数组、宏、外部数据交给 PySD 或 Vensim。`--keep-going` 产生的诊断结果不能出图或写进结论。

源码公开，个人学习和非商业研究免费，商业使用须购买授权（chuankangkk1@gmail.com 或 GitHub 1837620622），作者 传康KK（万能程序员），详见 [LICENSE](LICENSE)。
