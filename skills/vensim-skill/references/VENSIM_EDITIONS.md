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
   读取 `DisplayName`、`DisplayVersion`、`InstallLocation`、`DisplayIcon`（Inno Setup 安装包会写入）；
2. **默认安装目录的可执行文件**：`ProgramFiles`、`ProgramFiles(x86)`、`%LOCALAPPDATA%\Programs`、
   `C:\Program Files`、`C:\Program Files (x86)` 下的 `Vensim*` 目录（如 `C:\Program Files\Vensim PLE x64\venPLE64.exe`），
   以及注册表 `InstallLocation` / `DisplayIcon` 所在目录；匹配 `vensim*.exe`、`Vensim*.exe`、`venPLE*.exe`、`ven*.exe`；
3. **可执行文件版本资源**（仅在 Windows 上）：`version.dll` 的 `GetFileVersionInfoSizeW` / `GetFileVersionInfoW` /
   `VerQueryValueW` 读 `VS_FIXEDFILEINFO` FileVersion 与 `StringFileInfo\040904b0` 的 `ProductName`、`ProductVersion`
   （Wine 下是否可用未在本次纳入验证）；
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
- 显式覆盖：`--edition`、`--vensim-exe` 优先于自动检测。
- 输出里的 `observed_on_real_vensim` 字段记录下节实测事实；没有可执行文件但发现 vrf 时 `note` 会写明
  “发现登记文件 … 个（vrf），但没有找到可执行文件”。

## 真机观测（2027-01-01，Wine 11.23 便携前缀内真实 Vensim PLE 11.1.0 x64）

已验证范围：真实 Windows 桌面环境**尚未验证**；以下是 Wine 下的实测（证据在同任务 `handoffs/…-在便携-wine-里解包安装并真实运行-vensim-ple-逐步截图/evidence/`）。

- **版本与登记**：About 显示 `Vensim PLE Version 11.1.0, Build TK-2026-11-20.561`、`Serial Number: 9999`、
  `Registered To: Academic Use Only`、`Company: Chuankang`；登记文件 `C:\Users\Public\Vensim\PLE\en11010000.vrf`，
  产品代码 `0x270f`（学术用途 PLE），序列号字段 magic `0xba4c14c5`。前缀里没有任何 Vensim 注册表键。
- **About 功能图标与官方矩阵的差异**（逐项核对 `03_about_dialog_accepted.png`）：
  - 亮起（可用）：SyntheSim、Causal Tracing、Sens2All、XMILE；
  - 置灰：MCMC、Heart of the System、Kalman filtering、Multi-core、User interfaces、Publish to web、DLL、
    External functions、ODBC、External data、Optimisation；第一行中间的 R/C 一带被更新提示框遮住，无法辨认；
  - **差异**：官方对照表把敏感性/Monte Carlo 列为 PLE+ 以上，但 PLE 11.1.0 的 About 里 **Sens2All 图标亮起**；
    本工具门控仍按官方对照表保守处理（`sensitivity_monte_carlo` 需要 PLE+），不据此对 PLE 放行敏感性/校准。
    SyntheSim 在官方表 PLE 标可用、About 也亮，一致；其余置灰项与官方表一致。注意任务简报里曾把 SyntheSim
    算作置灰，实测图标是亮的（以截图为准）。
- **启动对话框**：每次启动约 4–8 s 后弹出「Would you like to check for updates every time Vensim starts?」
  （Yes/No，带已勾选的 Check for updates on startup 复选框；点 No 不落盘，下次仍会问）与 About（Close）；
  模型目录有 `*.3vmfx` 自动备份时打开模型前还会问是否打开备份。`vensim_driver.WindowsDriver.dismiss_dialog`
  按按钮文字扫描可见顶层窗口点击（不依赖对话框标题）；`selftest.json` / `quickstart_inventory_zh.json`
  开头依次 `dismiss` No → Close → No，各结果框点 OK（均 `optional: true`，不出现则跳过）。
- **PLE 上实测可行的操作**：命令行 `venPLE64.exe <model.mdl>` 直接打开模型；Ctrl+T → 「Model is OK.」；
  Ctrl+U → 「Units are OK」或错误计数（`teacup.mdl` 报 1 个单位错）；Ctrl+R 运行生成 `current.vdfx`；
  选中变量后点左侧 Causes Strip（实测 1920×1080 下约 (16,395)，随字体/DPI 变化）出堆叠结果图；
  图窗口 Ctrl+S 存 PNG（226×467）。PLE 不支持 `.cmd`/`.cin`/`.vgd` 脚本，过程模板不含 `command_script`。
- **中文显示**：安装包自带的 `Vensim Sans SC` 装进 Windows\Fonts 后，草图变量名/菜单/对话框/轴单位正常；
  屏幕上的图表标题与 Document tool 表格部分中文仍是方块（Vensim 自身不回退中文字体），但图窗口 Ctrl+S
  保存出的 PNG 中文标题正常。
- **截图后端**：Wine 下 Windows 侧 `PIL.ImageGrab.grab()` 得到全黑（不可用），`ctypes` 的窗口枚举/消息可用。
  `capture`/`manual` 截图依次尝试 PrintWindow(`PW_RENDERFULLCONTENT`) → PrintWindow(0) → BitBlt，
  每次做像素判定，全黑/全同色丢弃并换下一个，全部不可用则该步失败；元数据记 `backend` 与 `attempts`。
  PrintWindow 在 Wine 下是否可用由另一任务实测，本模块未把验证结果写死：不可用时会自动落到 BitBlt 或如实报错。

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
