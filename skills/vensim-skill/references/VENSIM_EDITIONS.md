# Vensim 版本与功能矩阵

本文件是 `vensim-info`、`manual` 与 `vensim-selftest` 做版本门控的依据。内容逐条取自
Ventana Systems 官方资料，查阅日期 **2027-01-01**（`vensim_editions.py` 中的 `CHECKED`）。
官方页面改版后请以原页面为准。

## 版本

| 键 | 名称 | 说明 |
| --- | --- | --- |
| `ple` | Vensim PLE（Personal Learning Edition） | 免费，个人与教育用途；简化菜单与对话框，固定画具，功能集较小 |
| `ple+` | Vensim PLE Plus | 在 PLE 上增加数据连接、敏感性/Monte Carlo、Gaming、多视图管理、隐藏草图元素等 |
| `pro` | Vensim Professional | 增加下标数组、校准/政策优化、直方图、柱状图、文本编辑器、子模型等 |
| `dss` | Vensim DSS | 在 Professional 上增加命令脚本、多核敏感性/优化、Venapp 构建器、DDE、DLL 配置、网页发布等 |
| `reader` | Vensim Model Reader | 只读运行与查看模型，不带方程编辑器 |
| `unknown` | 未检测到或无法判断 | 门控按“不通过”处理，直到用 `--edition` 显式指定 |

版本顺序（本工具按 PLE < PLE+ < Professional < DSS 递增）：`ple` < `ple+` < `pro` < `dss`。

## 官方功能对照表（摘自 Comparison Chart）

| 功能 | PLE | PLE+ | Pro | DSS | Reader |
| --- | :-: | :-: | :-: | :-: | :-: |
| SyntheSim、草图编辑器、因果回路图、存量流量图、树状图、Document Tool、回路识别、方程编辑器、内置函数、Units Check、Causal Tracing、Reality Check、仿真、图形、表格、两次运行对比、多视图显示、输入/输出草图对象 | ✓ | ✓ | ✓ | ✓ | 部分（无方程编辑器、草图编辑器、Units Check 等） |
| Gaming |  | ✓ | ✓ | ✓ | ✓ |
| 敏感性/Monte Carlo 仿真 |  | ✓ | ✓ | ✓ | ✓ |
| 外部数据导入导出、实时数据连接 |  | ✓ | ✓ | ✓ | ✓ |
| 隐藏草图元素 |  | ✓ | ✓ | ✓ | ✓ |
| 离散事件函数 |  |  | ✓ | ✓ | ✓ |
| 可编辑草图画具 |  |  | ✓ | ✓ |  |
| 下标数组（最多 8 维） |  |  | ✓ | ✓ | ✓ |
| Simulation Control 对话框、部分模型仿真 |  |  | ✓ | ✓ |  |
| 直方图、柱状图、Gantt 图、汇总统计、密码保护 |  |  | ✓ | ✓ | ✓ |
| 模型校准（优化）、政策优化 |  |  | ✓ | ✓ | ✓ |
| Kalman 滤波、子模型、文本编辑器 |  |  | ✓ | ✓ |  |
| 用户宏 |  |  | ✓ | ✓ | ✓ |
| 多核敏感性/优化、运行配置管理器、图形化 Venapp 构建器、动态数据交换 DDE、发布到网页 |  |  |  | ✓ |  |
| Venapp/飞行模拟器、ODBC、外部函数、编译模型、DLL 配置 |  |  |  | ✓ | ✓ |

> 说明：官方对照表把 “Multiple Views (pages or sectors of a model)” 在所有版本下标为 ✓，但同站
> “Using models with Vensim PLE” 页面写明 PLE 有 “single view restriction”（单视图限制），
> 且 “带下标的模型在 PLE 可以打开结构但不能仿真”。两处官方表述并存，本工具按后者提醒 PLE 用户：
> 多视图模型在 PLE 中不便于编辑，带下标的模型在 PLE 中不能仿真。

## 官方专题页面的版本边界（本工具重点门控）

| 功能键 | 支持版本 | 官方依据 |
| --- | --- | --- |
| `command_script` 命令脚本（`.cmd`） | 仅 `dss` | DSS Supplement：*Command Scripts* 是要求 DSS 许可的高级功能；Ventana 官方论坛答复 “This is not supported in any other configuration.” |
| `cin_changes_file` 变更文件（`.cin`） | `pro`、`dss` | 官方 *Constant Input Files* 标题注明 **Not PLE or PLE Plus**；*Model Menu* 说明 PLE/PLE+ 没有 Simulation Control 对话框，只能从工具栏仿真 |
| `vgd_graphset_load` 独立 `.vgd` 图集载入 | `ple+`、`pro`、`dss` | 官方 *Custom Graph Control Panel*：**Graphset Control (Not PLE or PLE Plus)**；模型自带的 Custom Graph 可在 PLE 的 Graphs 页查看 |
| `simulation_control_dialog` | `pro`、`dss` | 官方 *Model Menu*：PLE/PLE Plus 没有 Simulation Control 对话框 |
| `dll_interface` | `dss`、`reader` | DSS Supplement：Vensim DLL 属于 DSS 功能；Model Reader 可调用打包后的 DLL |
| `sensitivity_monte_carlo`、`calibration`、`policy_optimization`、`subscripts`、`external_data`、`hide_sketch` | 见对照表 | 官方 Comparison Chart |

模型规模：官方 *Using models with Vensim PLE* 写明 “There are no restrictions on model size in any
of the Vensim configurations”，即各版本都没有内置的模型规模上限；PLE 的实际限制是单视图操作不便与不支持下标/数组。

## 键盘快捷键（官方 Keyboard Shortcuts 页面）

| 操作 | 快捷键 |
| --- | --- |
| 打开模型 | Ctrl+O |
| 新建模型 | Ctrl+N |
| 保存 | Ctrl+S |
| 运行仿真（工具栏 Run） | Ctrl+R |
| 进入 Simulation Setup | Ctrl+E |
| SyntheSim 开关 | Ctrl+B |
| Check Model | Ctrl+T |
| Units Check | Ctrl+U |
| 关闭窗口 | Ctrl+W / F4 |
| 退出 Vensim | Ctrl+Q |
| 切换视图 | Page Up / Page Down |
| 菜单字母加速 | Alt + 菜单下划线字母 |

## 检测方式（`vensim-info` 读取的来源）

**Windows（注册表不是必需的）**。2027-01-01 在便携 Wine 11.23 前缀里实测真实 Vensim PLE 11.1.0 x64：
安装器即使没写任何 Vensim/Ventana 注册表项，程序也能正常运行，只靠 `C:\Users\Public\Vensim\PLE\*.vrf`
登记文件与 `%APPDATA%\Vensim\venple.ini`。因此 `vensim-info` 按以下顺序汇总（注册表缺失不报“未安装”）：

1. **卸载注册表键（首选，可缺）**：`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*`、
   `HKLM\SOFTWARE\WOW6432Node\...\Uninstall\*`、`HKCU\SOFTWARE\...\Uninstall\*` 中 `DisplayName` 含 `Vensim` 的项，
   读取 `DisplayName`、`DisplayVersion`、`InstallLocation`、`DisplayIcon`（Inno Setup 安装包会写入；现在会真正采集 `DisplayIcon` 并从其目录找 exe）；
2. **默认安装目录的可执行文件**：`ProgramFiles`、`ProgramFiles(x86)`、`%LOCALAPPDATA%\Programs`、
   `C:\Program Files`、`C:\Program Files (x86)` 下的 `Vensim*` 目录（如 `C:\Program Files\Vensim PLE x64\venPLE64.exe`），
   以及注册表 `InstallLocation` / `DisplayIcon` 所在目录；匹配 `vensim*.exe`、`Vensim*.exe`、`ven*.exe`、`Ven*.exe`（真实 PLE 11.1 的 `venPLE64.exe` 就靠 `ven*.exe` 命中）；
3. **可执行文件版本资源**（仅在 Windows 上）：`version.dll` 的 `GetFileVersionInfoSizeW` / `GetFileVersionInfoW` /
   `VerQueryValueW` 读 `VS_FIXEDFILEINFO` FileVersion 与 `StringFileInfo\040904b0` 的 `ProductName`、`ProductVersion`
   （Wine 11.23 下实测可用：ProductName=`Vensim PLE`，VS_FIXEDFILEINFO 版本 11.1.0.0，字符串 ProductVersion `11,1,0,0` 会规范成 `11.1.0.0`）；
4. **登记文件 vrf**（`%PUBLIC%\Vensim\PLE\*.vrf`，文件名如 `en11010000.vrf` → 版本 11.1.0）：
   登记块在偏移 `0x3C` 起 0x64 字节：`0..4` 产品代码 LE32（`0x270f`=9999「Academic Use Only」免费学术 PLE，
   `0x63`=99「Limited Time Evaluation」），`4..0x32` 为用户名、`0x32..0x60` 为登记名（均逐字节 −0x26 编码），
   `0x60..0x64` 为前 0x60 字节的 Fletcher 式校验值（`vensim_editions.vrf_checksum`）；`0xA0` 为产品 magic
   （PLE 为 `0xba4c14c5`），`0xAC` 起 0x32 字节为解锁码区。校验不过（占位文件）判无效。
   版本类型在名称/版本资源判不出时，用 vrf 产品代码回退判为 `ple`（`edition_source: vrf_product_code`），
   版本号可回退到 vrf 文件名（`en11010000.vrf` → `11.1.0`）；候选里另有 `registration`
   （`registered_to`、`user_name`、`serial`、`product_label`、`vrf`、`hash_valid`）；
5. **配置文件 `%APPDATA%\Vensim\venple.ini`**（只读）：首次启动自动创建，实测只有 `[vensim]` 段，
   没有已知的关闭更新检查的键（更新提示每次启动仍会出现，由过程文件里的 `dismiss` 步骤点 No）；
   解析结果放在 `venple_ini` 字段。

版本类型（`edition`）依次从版本资源 `ProductName`、注册表 `DisplayName`、目录名/文件名判断
（含 “Personal Learning”/`ven*ple*`/“PLE” → `ple`，“PLE Plus” → `ple+`，“Professional” → `pro`，“DSS” → `dss`，
“Model Reader” → `reader`），判不出时再用有效 vrf 产品代码判 `ple`。
- **macOS**：`/Applications`、`~/Applications` 下 `*Vensim*.app` 的 `Contents/Info.plist`
  （`CFBundleShortVersionString`），版本类型取自 app 名。
- **Linux**：不提供 Vensim，检测结果为空；可以用 `--edition` 做静态门控检查。
- 显式覆盖：`--edition`、`--vensim-exe` 优先于自动检测。`--vensim-exe` 指向的路径即使不在自动检测列表里也会构造成候选（读版本资源与文件名判版本类型），此时 `selected`/`candidates` 与 note 不再自相矛盾；只给 `--vensim-exe` 而文件名/资源判不出版本类型时会明确要求同时给 `--edition`。
- 输出里的 `observed_on_real_vensim` 字段记录下节实测事实；没有可执行文件但发现 vrf 时 `note` 会写明
  “发现登记文件 … 个（vrf），但没有找到可执行文件”。

## 真机观测（2027-01-01，Wine 11.23 + Xvfb 下真实 Vensim PLE 11.1.0 x64 两次独立实跑）

已验证范围：真实 Windows 桌面环境**尚未验证**；以下是 Wine 下的实测（证据在同任务 `handoffs/` 的两个实跑报告：便携前缀初探与 `…-在真实-vensim-wine-上实跑-skill-的检测-截图-自检并找差/REPORT.md`）。

- **版本与登记**：About 显示 `Vensim PLE Version 11.1.0, Build TK-2026-11-20.561`、`Serial Number: 9999`、`Registered To: Academic Use Only`、`Company: Chuankang`；登记文件 `C:\Users\Public\Vensim\PLE\en11010000.vrf`（产品代码 `0x270f`=9999，magic `0xba4c14c5`；另有 cs/en/es/ja/zh 五个语言文件）；首启自动创建 `%APPDATA%\Vensim\venple.ini`（只有 `[vensim]` 段）。前缀里没有任何 Vensim 注册表键；可执行文件是 `C:\Program Files\Vensim PLE x64\venPLE64.exe`（资源 OriginalFilename `Venple.exe`）。
- **About 功能图标与官方矩阵的差异**（`evidence/08_about_icons_zoom.png` 第二次实跑放大图，第一次报告里对 SyntheSim 的判断以这张为准）：
  - 亮起（可用）：SyntheSim、Causal Tracing、Reality Check、AI companion、Sens2All、XMILE；
  - 置灰：Loop analysis、Sim replay、Gaming、Subscripts/Arrays、Sensitivity、External data、Optimisation、MCMC、Heart of the System、Kalman filtering、Multi-core、User interfaces、Publish to web、DLL、External functions、ODBC；
  - **差异**：
    - `Loop Identification`（官方对照表 PLE 可用）与 About 的 `Loop analysis`（PLE 11.1 置灰）是否同一功能未核实：矩阵保留 `loop_identification`（PLE 可用，官方表），另增 `loop_analysis`（PLE 不可用，其它版本未核实），并在 `vensim-info` 的 `observed_on_real_vensim.differences_from_chart` 如实标注。
    - `Sens2All`、`XMILE`、`AI companion` 在 PLE 11.1 About 亮起，但官方对照表未列或把敏感性/Monte Carlo 列为 PLE+ 以上：`sensitivity_monte_carlo` 门控仍按官方表（需要 PLE+），`sens2all`/`xmile`/`ai_companion` 仅如实展示，其它版本归属未核实。
    - `Sim replay`、`Heart of the System`、`User interfaces`、`External functions`、`ODBC`、`Kalman filtering` 在 About 置灰；矩阵补记这些键（除 Kalman 官方列 Pro/DSS 外，其它版本归属未核实，只用于如实展示，不作为官方承诺）。
    - SyntheSim、Causal Tracing、Reality Check、Gaming、Subscripts/Arrays、External data、Optimisation、MCMC、Multi-core、Publish to web、DLL 与官方表一致。
- **启动对话框**：每次启动约 6–9 秒内出现顶层窗口 `Check for updates`（class `#32770`：Static 问题句 + Button `&Yes`/`&No`）、`Vensim Splash`（class `wxWindowNR`，即 About：Button `Check Now`/`Close`/`Check for updates on startup` 复选框）与主窗。`find_window` 默认跳过 Splash/About/消息框和启动初期只叫 `Vensim` 的临时窗，等主窗标题出现 `Workbench Variable`；`dismiss_dialog` 按**按钮文字 + class 含 Button** 的控件匹配（避免像旧版那样把 BM_CLICK 发给 Static `Model is OK.` 而关不掉对话框）；`run_simulation` 在模型目录已有 `current.vdfx` 时自动点掉「Question from Vensim」（覆盖询问）的 Yes，并核对目录里确实出现新的 `.vdfx`。`quit` 发 WM_CLOSE 再结束进程（Wine 下 Alt+F4 与 Ctrl+Q 不可靠）。`simulation_setup`（Ctrl+E）在 PLE 上实测无反应，动作在 PLE/PLE+/Reader 上直接报错（官方 Model Menu：只有 Pro/DSS 有 Simulation Setup）。
- **PLE 上实测可行的操作**：命令行 `venPLE64.exe <model.mdl>` 直接打开模型（标题 `Vensim® PLE 11.1.0 : <model> : Workbench Variable : <var>`）；Ctrl+T → 「Message from Vensim」对话框 Static `Model is OK.`；Ctrl+U → `Units are OK` 或错误计数；Ctrl+R 在模型同目录生成 `current.vdfx`（6,603 B）与 `<model>.3vmfx`（13,466 B）；点草图变量（1920×1080 最大化下「库存」约 (301,258)）后点左侧 Causes Strip（约 (16,395)）出 `Strip | Causes for 库存` 堆叠图；图窗聚焦后 Ctrl+S → `Save Graph` 保存 PNG（中文标题正常）。PLE 不支持 `.cmd`/`.cin`/`.vgd` 脚本，模板不含 `command_script`。
- **窗口与截图**：Wine 下 Windows 侧 `PIL.ImageGrab.grab()` 全黑不可用；`PrintWindow(hwnd, hdc, 2 /*PW_RENDERFULLCONTENT*/)` 实测可用（0.089 s，最大化主窗 GetWindowRect `[-4,-4,1924,1084]` = 1928×1088，裁掉外圈 4px 后与 Linux 整屏抓图逐像素相等；flag 0 与 BitBlt 结果也相同）。截图后端依次尝试 PrintWindow(PW_RENDERFULLCONTENT) → PrintWindow(0) → BitBlt，逐张判定：全同色/近全黑、黑像素占比 > 50%（未画完的半成品窗口或被模态框遮挡的目标窗口，例如 67.7% 黑的启动图）、灰度级 < 8、尺寸异常都丢弃换下一个后端；全部不可用则该步失败。`focus()` 只在 `IsIconic`（最小化）时才 SW_RESTORE，已最大化/正常窗口只 SW_SHOW + BringWindowToTop + SetForegroundWindow（旧版 SW_RESTORE 会把 1928×1088 主窗缩回 800×600）。
- **中文显示**：安装包自带 `Vensim Sans SC` 装进 Windows\Fonts 后草图变量名/菜单/对话框/轴单位正常；屏幕上图表标题部分中文是方块（Vensim 自身不回退中文字体），但图窗 Ctrl+S 保存出的 PNG 中文标题正常。Wine 下 wx 界面控件字体（`MS Shell Dlg`/`Tahoma`）缺中文字形时 `Select View` 等下拉框显示方块：把 `HKCU\Software\Wine\Fonts\Replacements` 中 `MS Shell Dlg`、`MS Shell Dlg 2`、`Tahoma`、`Microsoft Sans Serif`、`Arial`、`Segoe UI` 映射到 `Vensim Sans SC` 后中文正常（真实 Windows 不需要）。

## 能力矩阵补充键（About 实测，2027-01-01）

`FEATURES` 在原官方对照表之外补充了以下键（`vensim-info` 会列出），除标注官方依据的外，版本归属未核实，只作如实展示，不作为对其它版本的承诺：

| 键 | 中文 | PLE 11.1 About | 矩阵支持版本 | 说明 |
| --- | --- | --- | --- | --- |
| `xmile` | XMILE 导入导出 | 亮 | 全部（未核实） | 官方表未列，仅按 PLE About 实测 |
| `ai_companion` | AI companion | 亮 | 全部（未核实） | 官方表未列，11.1 新增 |
| `sens2all` | Sens2All | 亮 | 全部（未核实） | 门控仍按官方表，不用它放行敏感性/校准 |
| `loop_analysis` | Loop analysis（About 图标） | 置灰 | pro/dss（未核实） | 与 `loop_identification` 区分，是否同一功能未核实 |
| `sim_replay` | Sim replay | 置灰 | pro/dss（未核实） | |
| `heart_of_system` | Heart of the System | 置灰 | pro/dss（未核实） | |
| `kalman_filtering` | Kalman filtering | 置灰 | pro/dss/reader（官方表 Pro/DSS） | 与官方对照表一致 |
| `user_interfaces` | User interfaces | 置灰 | pro/dss（未核实） | |
| `external_functions` | External functions | 置灰 | dss（未核实） | 文档表把外部函数列为 DSS 能力 |
| `odbc` | ODBC | 置灰 | dss（未核实） | 文档表把 ODBC 列为 DSS 能力 |

## Vensim 10 → 11 / 11.1 官方差异与本技能适配（2027-01-01 核对）

来源：本机安装包自带帮助 `Vensim.chm` 解包后的 `vensim-11.htm`、`vensim-11_1.htm`、`24305.htm`（Sketch Object Detail）、`ref_sketch_format.htm`（Sketch Format）、`special_continueonerror.htm`、`ref_cmd_supported.htm`、`ref_cmd_table.htm`，以及官方更新说明页
<https://vensim.com/documentation/vensim-11.html>。以下按官方原文归类，未在真机验证的条目一律注明。

### Vensim 11（2026-10）→ 11.1.0（2026-11）官方变化

**全版本（PLE 也包含）**
- Runs Compare 工具（11.1 增加精度控制、全精度保存、标注 SyntheSim overrides）；Model > Compare 以表格窗口显示。
- XMILE 导入导出增强（多数模型含图形）；Mac 细节、暗色模式、Cmd-W 修复。
- 跨平台统一 IEEE754 浮点错误行为；Synthesim override 模式（11.0 引入 FREEZE/LIMIT/PERTURB，11.1 增加 OFFSET，PERTURB 改为始终乘性）；Synthesim 遇浮点错误记录位置并保存部分运行。
- 所有版本内置 AI companion（11.1 把当前版本类型告知 AI companion）；注释拼写检查、注释框独立字体；模型保存 Capitalize by type。
- 外部程序改动模型文件时提示重载（可设自动重载）；打开超过 10 个模型时警告。
- **Windows 草图绘制重写（"Sketches draw faster on Windows"）**、底部草图工具条过窄时进溢出菜单；修复导出草图 SVG/WMF/bitmap 失败；修复长行折行拆开多字节字符导致文件非 UTF-8；11.0 移除了负数随机种子选择旧采样器的行为（负种子按绝对值）。
- 11.1：双精度输入方程数字（>7 位有效数字按原值）；`.tab`/`.dat` 与优化报告按最少可读回位数输出；Table 工具新显示；Bar Graph/Stats 更好轴标签并从全部已载入运行取范围；DERIVN 修复；图上有图时热键失效修复；若干崩溃修复。

**PLE+/PRO/DSS**
- Structural dominance（loop impact 回路分析，11.1 Loop analysis 进入 PLE+）；Simulation replay（11.1 重放查看器新增 Forces on one stock、Eigen lens、多种模式、清除选择等）；新模型读 `.cin`/`.out` 常量默认用双精度，已有模型保持原设置；11.1 Loop analysis 度量 DERIVN 对 Jacobian 的贡献并警告有状态函数漏项；修复重放查看器空白与旧运行不兼容。

**DSS**
- Heart of the system（11.1 增加 Trajectory 轨迹）；Eigenvalue loop analysis（11.1 分块均衡、等阶段链特征值分组、`_linear_eigen.tab` 新列与 eigenvec_rel 等）；VenAgent AI 支持扩展（AI 菜单启动 Claude 并显示日志/笔记本）；Kalman filtering 大幅增强（`:KFVERSION=2` 可给流量噪声与标准差/方差作为存量比例、`:TEMPLATE`、`:HUBER`、`:JOSEPH`、`:START`，关键字大小写不敏感，协方差在 TIME STEP 小于数据间隔时正确传播）；优化 `.out`/`.cin` 17 位全精度；新 PERT3/PERT4 先验；LOGNORMAL 先验密度修正（原缺换元项，中位数偏大 `exp(sd^2)` 倍，约 sd=0.2 时 4%）；PERT 归一化；先验边界反向自动交换；Simulation Control 增加 Heart of the system / eigenvalue / loop impact 复选框；编译仿真拆成多个 C 文件并在 Windows 并行编译（COMP 目录的 `simext.c`/`vensim.h`/构建脚本须与本版本配套，`MDLDP64.BAT` 模板更名）；外部函数 `VECTOR_ARG` 参数；字符串变量并行崩溃修复；11.1 Sens2All 扰动尺寸进 Simulation Control 高级页（默认 0.1/0.1/1e-6），PRIMM/SURD/EMA 新工具。

**Command Scripts（DSS）**
- `-headless`：无窗口运行命令脚本，隐含 `-log`，会等待用户的提示自动取取消答案；`-venagent` 是 `-log` 的同义词；`-headless` 时关闭崩溃报告。
- `SPECIAL>CONTINUEONERROR|2`：命令失败即停止并以非零退出码退出；命令行直接指定的脚本默认就是 2（双击/界面打开默认 0）。
- 脚本会等待 `SPECIAL>LOADMODEL` 等长命令完成再执行下一条；Runs Compare 与 Synthesim overrides 可脚本化；11.1 `SIMULATE>OVERRIDE` 支持下标元素名、`SYNTHESIM>RESET` 复位常量/lookup/override、`SIMULATE>SENS2ALL_STEP`。
- 这些属 DSS 许可；本环境只有 PLE 11.1.0，**已按官方文档在 `vensim_dss.py` 中适配（`--vensim-11` / `--headless`）并用 mock/契约单测覆盖，但未在 DSS 真机执行**。

**相对 Vensim 10（10.0/10.1/10.3）的主要新增**
- Sensitivity2All（Sens2All，PLE 11.1 About 亮起但官方对照表仍把敏感性列 PLE+ 以上，门控按官方表）、多核并行敏感性/优化、Causal table、Run configuration pre/post 命令、重设计公式编辑器、色觉友好（Okabe–Ito）默认色板、多数据集同时导出（以上来自官方 11 更新页/对照表与既有 VENSIM_EDITIONS 资料；**本环境没有 Vensim 10，未做 10→11 的实机对照**）。

### 草图渲染实测（Vensim PLE 11.1.0，Wine 11.23；Windows 桌面未验证）

- **现象**：Vensim 11.1.0 默认草图渲染器把 `shape=1` 的单控制点圆弧箭头画成横穿画布的长直线（飞线），模型挤在左上角时尤其明显。官方自带的 `reference_models/teacup.mdl`、`health_model.mdl` 与官方示例 `CUST1.MDL` 同样复现；直线箭头、双线管道和 `shape=3` Polyline Arrow 正常。Vensim 10 的截图没有此问题（用户反馈；本环境无 Vensim 10 可执行文件，未复验）。
- **官方格式核对**：按 `Vensim.chm` 的 `24305.htm`，箭头记录是 `1,id,from,to,shape,hid,pol,thick,hasf,dtype,res,color,font,np|plist`。旧示例的 `shape=1, np=1, pol=43/45, hasf=1, color=0-0-0` 字段完全符合官方格式；在 Vensim 11.1.0 里打开后 Ctrl+S 另存，Vensim 自己写回的记录仍是同一格式（仅把 `font` 规范成 `|||0-0-0`、管道中点重算），说明不是文件字段非法。
- **开关**：View 菜单 → `Compatible graphics` 立即恢复正常（会话内有效，不写回 .mdl）；`venple.ini [vensim] Renderer=1` 等效且跨会话生效（0=默认）。Vensim 11 新增的这项开关是官方给新旧图形后端留的退路。
- **本技能修复**：`build`/`layout` 默认把信息线圆弧写成官方 `shape=3` Polyline Arrow，中间点沿裁剪到文字框/存量框边界后的可见圆弧等距取 4–16 个（官方上限 16）。这样的 `.mdl` 在 Vensim 11.1.0 **默认渲染器**与 Compatible graphics 下都干净显示（实测）；解析时自动还原为单控制点圆弧继续参与几何检查（`source_shape=3`）。旧式 `shape=1` 写法可用 `layout --arrow-encoding arc`（或配置 `arrow_encoding:"arc"`）保留；`audit` 对带非共线 `shape=1` 圆弧的旧文件给出 `Vensim 11 渲染风险` 警告（`legacy_arc_arrows`）。
- **缩放与 DPI**：草图头 `$` 行 `ppix,ppiy,zoom,tf` 写 `96,96,5,0`：Vensim 11.1.0 中 zoom=5 表示 fit to screen（实测 inventory 填满窗口 394%），ppix/ppiy=96 对应本机 DPI；官方 `teacup.mdl` 用 72 ppi 在 11.1.0 默认打开 Zoom Level 6%。Vensim 10 是否同样按 96 ppi/zoom=5 处理未在本环境复验（官方 Sketch Format 文档对该字段的说明一致）。
- **兼容边界**：`shape=3` Polyline Arrow 与 `V300` 是 Vensim 5 起就有的官方格式（`24305.htm`），按官方文档 Vensim 9/10 同样解析；**本环境只有 Vensim 11.1.0 真机，Vensim 9/10 未实跑**，文档与报告里不得写成 10 实测通过。

### 字体实测与官方帮助（Vensim PLE 11.1.0，Wine 11.23；真实 Windows 桌面未验证）

**三类字体来源（只读调查，不改 Vensim 程序文件）**

| 用途 | 来源 | 官方帮助 / 实测 |
| --- | --- | --- |
| 草图变量、阀门、注释文字 | MDL 词对象记录 `n,id,name,x,y,w,h,sh,bits,hid,hasf,tpos,bw,nav1,nav2,box,fill,font` 的 `font` 字段（`hasf` 位 1–6 决定是否覆盖框色/字色/填充/字号/字形属性/字体名）；默认字面来自 Vensim 的 Default Fonts / `DefaultVariableFace` | `Vensim.chm` 24305.htm Sketch Object Detail、23010.htm Variable Word Options（右键变量可改 face/size/attributes/color）、20135.htm 底部工具栏 Font/Font size/Bold、20280.htm 注释字体对话框 |
| 图表标题、刻度与图例 | `venple.ini [vensim]` 的 `GraphFonts`（本机实测 `Vensim Sans|48|…, Vensim Sans|16|…, Vensim Sans|12|…`）、`GraphLegendFonts`、`PrintFonts`；自定义图 `.vgd` **没有**字体字段 | 24165.htm Fonts（"Custom Graphs … do not have a direct mechanism for specifying fonts and those must be specified here"）、24180.htm Graphs（Fonts 选择图内默认字体）；`venple.ini` 实测键值 |
| 界面控件（菜单、对话框、`Select View`） | Windows 系统界面字体；Wine 下 wxWidgets 用 `MS Shell Dlg`/`Tahoma`，缺中文字形时显示方块 | Wine 实测：在 Wine 注册表 `HKCU\Software\Wine\Fonts\Replacements` 把 `MS Shell Dlg`、`MS Shell Dlg 2`、`Tahoma`、`Microsoft Sans Serif`、`Arial`、`Segoe UI` 映射到 `Vensim Sans SC` 后 `Select View` 等中文正常；**这是 Wine 前缀级配置，真实 Windows 不需要**，skill 只读检测（`vensim-info` 的 `font_diagnostics.wine_font_replacements`），不改注册表 |

**其他实测事实**

- Vensim 安装包把字体装进 `Windows\Fonts`（本机 Wine 前缀实测 26 个 `Vensim*` 文件）：`VensimSansSC-Regular.otf`（9,142,168 字节）、`VensimSansSC-Bold.otf`（9,401,580 字节）、`VensimSansHK/JP/KR/TC-Regular.otf`（带 Bold）、`VensimSans-Regular.ttf`（+ Italic/Bold/ExtraBold 等）、`VensimSansMono-Regular.otf`、`VensimSerif.otf`（+ Italic/Bold）以及 Arabic/Tamil/Thai/Bengali/Kufi 变体。中文草图默认用的就是 `Vensim Sans SC`。
- `venple.ini` 实测字体键：`DefaultFonts=Courier New|10||0-0-0,Vensim Sans|12||0-0-0,Vensim Serif|7||0-0-0,Vensim Sans|9||0-0-0,`、`DefaultFont2=Vensim Sans|9||0-0-0,Vensim Sans Mono|10||0-0-0,`、`DefaultVariableFace=Vensim Sans,,,`、`GraphFonts=Vensim Sans|48||0-0-0,Vensim Sans|16||0-0-0,Vensim Sans|12||0-0-0,`、`GraphLegendFonts=Vensim Sans|12…`、`PrintFonts=Vensim Sans|8…`。这些由 Vensim 自己读写，skill 只读解析（`read_venple_ini`），不代改。
- 应用界面字体语法 `|font name|font size|font attributes|red-green-blue|`（B/I/U/S 属性）见 24715.htm Font；Venapp 可用 `SCREENFONT` 设默认字体（24555.htm）。
- **skill 能控制与不能控制**：`build` 写 `.mdl` 时词对象默认 `font=Vensim Sans SC|12`（建模 JSON `sketch.font_family` / `font_size` 可改），`layout` 保持原 `font` 字段；图表字体与界面字体不由 `.mdl` 决定，须在 Vensim Tools → Options 的 Fonts / Graphs 页设置（官方帮助）。`vensim-info` 的 `font_diagnostics` 只读输出 Vensim 自带字体、系统 CJK 字体、`venple.ini` 字体键解析、Wine 字体替换状态与官方依据。
- **真实 Windows 上若出现乱码**：按官方帮助在 Vensim Tools → Options 的 Fonts（文本/工具默认字体）与 Graphs（图表字体）页选择含中文字形的字体（Vensim 自带 Vensim Sans SC，或系统的微软雅黑等），草图文字可在变量 Word Options 或底部工具栏改字体；不要照搬 Wine 的注册表做法（真实 Windows 桌面未验证）。

## 来源链接

- Comparison Chart: <https://vensim.com/comparison-chart-for-vensim-configurations/>
- DSS Supplement: <https://vensim.com/documentation/dss_supplement.html>
- Command Files / Supported Commands: <https://www.vensim.com/documentation/25670.html>、<https://www.vensim.com/documentation/ref_cmd_supported.html>
- Constant Input Files: <https://www.vensim.com/documentation/cin_files.html>
- Custom Graph Control Panel: <https://www.vensim.com/documentation/customgraphcontrol.html>
- Model Menu: <https://www.vensim.com/documentation/24070.html>
- Using models with Vensim PLE: <https://www.vensim.com/documentation/usr19_using_models_with_vensim_ple.html>
- Keyboard Shortcuts: <https://vensim.com/documentation/shortcuts.html>
- Command Use Summary: <https://www.vensim.com/documentation/ref_cmd_table.html>
