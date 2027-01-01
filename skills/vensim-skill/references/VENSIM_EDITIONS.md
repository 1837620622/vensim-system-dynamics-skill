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
- **中文显示**：安装包自带 `Vensim Sans SC` 装进 Windows\Fonts 后草图变量名/菜单/对话框/轴单位正常；屏幕上图表标题部分中文是方块（Vensim 自身不回退中文字体），但图窗 Ctrl+S 保存出的 PNG 中文标题正常。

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
