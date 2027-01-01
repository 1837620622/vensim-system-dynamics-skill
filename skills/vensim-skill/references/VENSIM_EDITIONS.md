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

- **Windows**：
  1. 卸载注册表键：`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*`、
     `HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*`、
     `HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*` 中 `DisplayName` 含 `Vensim` 的项，
     读取 `DisplayName`、`DisplayVersion`、`InstallLocation`、`DisplayIcon`（Inno Setup 安装包会写入这些值）；
  2. 在 `InstallLocation` 或 `DisplayIcon` 所在目录里查找 `vensim*.exe` / `Vensim*.exe`；
  3. 用 `version.dll`（`GetFileVersionInfoSizeW` / `GetFileVersionInfoW` / `VerQueryValueW`）读取可执行文件的
     版本资源：`VS_FIXEDFILEINFO` 的 FileVersion 与 `StringFileInfo\040904b0\ProductName`、`ProductVersion`；
  4. 备用：`ProgramFiles`、`ProgramFiles(x86)` 下的 `Vensim*` 目录。
  版本类型（`edition`）依次从版本资源 `ProductName`、注册表 `DisplayName`、目录名/文件名判断
  （含 “Personal Learning”/“PLE” → `ple`，“PLE Plus” → `ple+`，“Professional” → `pro`，“DSS” → `dss`，
  “Model Reader” → `reader`）。
- **macOS**：`/Applications`、`~/Applications` 下 `*Vensim*.app` 的 `Contents/Info.plist`
  （`CFBundleShortVersionString`），版本类型取自 app 名。
- **Linux**：不提供 Vensim，检测结果为空；可以用 `--edition` 做静态门控检查。
- 显式覆盖：`--edition`、`--vensim-exe` 优先于自动检测。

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
