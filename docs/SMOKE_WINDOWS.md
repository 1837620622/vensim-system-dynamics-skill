# 冒烟测试与真机验证

日常主路径（AI 沙箱，纯 Python 出图与仿真）不需要本文件；本文件只管两档冒烟与真实 Vensim 验证。

| 场景 | 做什么 | 依赖 |
| --- | --- | --- |
| 日常主路径（AI 沙箱） | 纯 Python 完成建模、诊断、仿真与全部出图/报告，无需桌面软件 | Python 3.10+；可选 matplotlib/PySD/SciPy；无显示环境 |
| GitHub Actions | 只负责冒烟测试与跨平台兼容性回归（`Validate skill` 全平台必跑；真机冒烟脚本 `tools/ci_smoke_windows.py` 需密钥 `VENSIM_PLE_SETUP_URL`，缺失时标记 skipped；该脚本的 workflow 文件尚未入库，`.github/workflows/` 目前只有 `validate.yml`） | 仓库 CI |
| 验证与真实软件截图 | 仅两种方案：① 本地 Windows / macOS 电脑；② 云 Linux + Wine | 该环境里安装的 Vensim；按需显式运行 |

## 两档冒烟测试

| 档位 | 在哪里跑 | 覆盖内容 | 通过标准 |
| --- | --- | --- | --- |
| 沙箱冒烟 | 默认 CI（Ubuntu/macOS/Windows），`tests/test_sandbox_smoke.py` 与 `tests/test_plot_quality.py` | goal → 建模 → diagnose → simulate（JSON + 长表）→ Python 出图（1080p 三风格、4K、相位、小多图、结构图 PNG）；断言空白占比、图例不压线、每条曲线单个编号、相位等比例、配色一致、渲染文本无 `< ` / ` >` | 全部断言通过（无需 Vensim/桌面） |
| 真机/截图冒烟 | 本地 Windows / macOS 或云 Linux + Wine（或在 GitHub Actions Windows 主机上跑 `tools/ci_smoke_windows.py`，需先由维护者在网页添加对应的手动触发 workflow，目前未入库）：`vensim-selftest`/`capture`/`manual` | `vensim-info` 检测（含无注册表时的 vrf/目录回退）、启动弹窗清理（No/Close/No、OK）、capture 截图非全黑且尺寸合理不越界、PNG 被 Pillow 读回、记录截图后端（`backend`/`attempts`） | 各步截图 `usable: true` 且步骤检查全通过；无 `VENSIM_PLE_SETUP_URL` 时明确记 `skipped`（退出 0 但不伪装通过）；无交互桌面的主机上截图全黑会如实失败 |

## 在 Windows 主机上用真实 Vensim 做冒烟（可选，脚本已提供、workflow 未入库）

仓库提供冒烟脚本 `tools/ci_smoke_windows.py`，用**官方 Vensim PLE 安装包**在 Windows 主机上验证 `vensim-info`、`vensim-selftest`（打开示例模型、Check Model、Units Check、仿真、截图）和手册生成。它是可选的：普通 CI（`Validate skill`）不需要 Vensim，也不会下载安装包。

**现状（如实说明）**：仓库 `.github/workflows/` 目前只有 `Validate skill`（`validate.yml`）这一个 workflow，**没有**真机冒烟 workflow 文件（`smoke-vensim-windows.yml` 尚未入库；本仓库的 GitHub App 没有 workflows 写权限，需维护者在 GitHub 网页手动添加）。在添加之前，Actions 页面没有 `Smoke Vensim (Windows)` 可按，`gh workflow run smoke-vensim-windows.yml` 也不存在；脚本本身可以在任意装有 Python 的 Windows 主机上直接运行。

## 需要什么

- 仓库 Actions 密钥 `VENSIM_PLE_SETUP_URL`：官方 Vensim PLE 安装包的下载地址。
  没有配置这个密钥时，脚本打印“跳过”并退出 0——这不是通过，`smoke_report.json` 的
  `status` 为 `skipped`。
- 脚本会校验安装包大小（135,615,984 字节）与 SHA-256
  （`43e2a9b0e3a866fe828f35c411b7f92ca769622619652e269b6c28d3341634b6`，Vensim PLE 11.1.0 x64，
  Inno Setup 打包），不匹配直接失败。
- 静默安装参数：`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /CURRENTUSER /DIR=<用户目录>`。

许可证边界：Vensim PLE 对个人学习与教育用途免费，商业用途有 90 天评估期，之后需购买许可。
配置密钥并把安装包用于冒烟测试的人自行确认用途符合 Ventana 的许可条款；本仓库不分发 Vensim 安装包。

## 怎么跑

1. 在运行脚本的主机准备官方 Vensim PLE 安装包下载地址，写入环境变量（或仓库密钥）`VENSIM_PLE_SETUP_URL`；若要在 GitHub Actions 上跑，还需维护者在仓库 Settings → Secrets and variables → Actions 添加该密钥，并在 GitHub 网页新建一个 `workflow_dispatch` workflow（例如 `smoke-vensim-windows.yml`，`runs-on: windows-latest`，调用 `python tools/ci_smoke_windows.py --output-dir smoke-artifacts` 并上传 `smoke-artifacts`）。该 workflow 文件目前不在仓库里，需要手动添加。
2. 本地 Windows 主机可直接运行：

   ```powershell
   $env:VENSIM_PLE_SETUP_URL = "<官方安装包地址>"
   python tools/ci_smoke_windows.py --output-dir smoke-artifacts
   ```

   在 GitHub Actions 添加 workflow 之后才会出现手动运行的入口（届时可用 `gh workflow run smoke-vensim-windows.yml -R 1837620622/vensim-system-dynamics-skill` 与 `gh run download … -n smoke-artifacts -D smoke-artifacts`）。
3. 产物 `smoke-artifacts/` 包含：`smoke_report.json`、`manual.md`、`manual.html`、`manual.json`、
   `selftest_report.json`、`images/NN_*.png`。

## v2.12.0 起的新接口（无头 Wine / Personal Agent）

- `skill.sh runtime probe|check|install-plan`：体检 JSON、`Xvfb + wineserver -p + Wine + Windows Python + vensim-info` 冒烟 JSON、BYO 安装清单（只打印官方 URL/大小/SHA-256）。
- `runtime/wine-run.sh <skill 命令>`：免 root 包好 Xvfb 显示号、`wineserver -p`、`flock`、`WINEDEBUG=-all`、`WINEDLLOVERRIDES=mscoree,mshtml=`、`PYTHONUTF8=1`（x86_64 实测；ARM64 默认 FEX + Box64EC 回落，未在 ARM64 实跑）。
- `vensim-info` / `capture` / `manual` / `vensim-selftest` 的 stdout 是单一 JSON 对象（进度与 `[PASS]` 明细走 stderr），支持 `--out-json`、`--quiet`、`manual|selftest --timeout`；统一退出码 0/1/2/3/4/5/130（见 `references/RUNTIME_WINE.md` §7）。
- `vensim-selftest` 从事件驱动 `wait_ready()` 起步，可选对话框超时 ≤0.5 s，截图惰性后端 + 质量不足重试：本实测环境（Wine 11.23 + Vensim PLE 11.1.0）从 48.5 s 降到 **11.9 s**，11/11 步 PASS；`dismiss_dialog` 只认对话框不点主窗口，点完复核消失。

## 已核实的真机事实（2027-01-01，Wine 11.23 便携前缀内真实 Vensim PLE 11.1.0 x64）

真实 Windows 桌面环境尚未验证；以下是在 Wine 下实测得到的，写入驱动/过程/文档供对照：

- 安装目录 `C:\Program Files\Vensim PLE x64\venPLE64.exe`（x64）；登记文件 `C:\Users\Public\Vensim\PLE\en11010000.vrf`
  （产品代码 0x270f = Academic Use Only，Serial 9999；序列号字段 magic 0xba4c14c5）；首启自动创建 `%APPDATA%\Vensim\venple.ini`。
  未登记/占位 vrf 会报 `The Vensim executable is corrupted - please reinstall.`；官方安装器正常安装会写登记块，不需要手工处理。
- 每次启动约 4–8 秒后弹「Would you like to check for updates every time Vensim starts?」（点 No）与 About（点 Close）；
  有 `*.3vmfx` 自动备份时打开模型前还会问是否打开备份。`vensim-selftest` 和快速上手过程开头用 `dismiss` 步骤
  按按钮文字（No / Close / OK）依次点掉，全部 `optional: true`（不出现则跳过）。
- 命令行 `venPLE64.exe <model.mdl>` 直接打开模型；Ctrl+T → 「Model is OK.」；Ctrl+U → 「Units are OK」或错误计数；
  Ctrl+R 运行生成 `current.vdfx`；选中变量后点左侧 Causes Strip 出堆叠结果图；图窗口 Ctrl+S 存 PNG。
- 草图渲染（2027-01-01 补充）：Vensim 11.1.0 默认草图渲染器在 Wine 下会把 `shape=1` 单控制点圆弧箭头画成横穿画布的长直线（官方 reference_models 的 teacup/health_model 也复现）；`build`/`layout` 已默认改写为 `shape=3` Polyline Arrow（见 CHANGELOG 2.10.0 节与 VENSIM_EDITIONS.md）。旧模型在 Vensim 11 中可点 View → Compatible graphics 或设置 `%APPDATA%\Vensim\venple.ini` 的 `[vensim] Renderer=1`。Wine 下 `Select View` 等控件中文显示方块时，把 `HKCU\Software\Wine\Fonts\Replacements` 的 MS Shell Dlg/Tahoma 等映射到 Vensim Sans SC（真实 Windows 不需要；skill 的 `vensim-info` 会只读报告该配置状态与 Vensim 自带字体，字体细节见 VENSIM_EDITIONS.md 的「字体实测与官方帮助」节）。
- 截图后端：Windows 侧 `PIL.ImageGrab.grab()` 在 Wine 下是全黑（不用它）；`PrintWindow(hwnd, hdc, 2)` 在 Wine 11.23 实测可用
  （1928×1088，与整屏抓取裁 4px 边框后逐像素相等）。`capture`/`manual` 依次尝试 PrintWindow(PW_RENDERFULLCONTENT) →
  PrintWindow(0) → BitBlt，每次做像素判定：全同色/近全黑、黑像素占比 > 50%、灰度级 < 8、尺寸异常都丢弃，全部不可用则该步失败；
  元数据记 `backend`、`attempts`、`black_fraction`。`manual` 还要求相邻截图 SHA 不同、PNG 可被 Pillow 重新读回、窗口不越界。
- `vensim-selftest` 的硬性校验：主窗标题含 `Workbench Variable`、Check/Units 结果框文本匹配 `Model is OK.`/`Units are OK`、
  Ctrl+R 后模型目录出现新的 `.vdfx`、目录已有结果时自动点掉覆盖询问 Yes、退出用 WM_CLOSE；任何一步失败都记入手册并返回非零。
- 因此：GitHub Actions 的 `windows-latest` 主机没有交互桌面时，截图很可能全黑——`vensim-selftest` 会如实失败
  并在 `smoke_report.json` / `selftest_report.json` 里给出原因（这是预期行为，不是脚本误报）。真实桌面上的截图需在
  带桌面的 Windows（或 Wine+Xvfb）上用 `vensim-selftest` / `manual` 核对。
- PLE 不支持 `.cmd`/`.cin`/`.vgd` 脚本（仅 DSS），也不支持 Ctrl+E（Simulation Setup 只有 Pro/DSS 有），自检与快速上手过程只用键盘/工具操作。

## 结果怎么读

`smoke_report.json` 字段：

| 字段 | 含义 |
| --- | --- |
| `status` | `passed` / `failed` / `skipped` |
| `checks` | 安装包校验、静默安装、`vensim-info` 检测到安装、`vensim-selftest` 退出码 |
| `screenshots` | 每张截图的大小与可用性（`usable`、`reason`） |
| `checks_usable` | 全部截图是否可用 |
| `screenshot_note` | 截图可用 / 不可用的原因 |

GitHub Actions 的 Windows 主机没有交互桌面会话：Vensim 窗口可能无法正常绘制，截图可能全黑或
全同色，Check Model / Units Check 的对话框也可能不出现。脚本会把这种情况如实记为
「截图不可用（原因）」，保留截图作为证据，不会把不可用的截图当成通过。真实桌面上的操作手册
请在本机 Windows + Vensim 上运行：

```bat
skills\vensim-skill\skill.cmd vensim-selftest --output-dir results\selftest
skills\vensim-skill\skill.cmd manual skills\vensim-skill\assets\procedures\quickstart_inventory_zh.json --output-dir results\manual
```
