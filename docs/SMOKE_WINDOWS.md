# 在 GitHub Actions 的 Windows 主机上做真实 Vensim 冒烟测试（可选）

仓库提供一个手动触发的冒烟脚本 `tools/ci_smoke_windows.py`，用**官方 Vensim PLE 安装包**在
GitHub Actions 的 `windows-latest` 主机上验证 `vensim-info`、`vensim-selftest`（打开示例模型、
Check Model、Units Check、仿真、截图）和手册生成。它是可选的：普通 CI（`Validate skill`）
不需要 Vensim，也不会下载安装包。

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

1. 仓库设置（Settings → Secrets and variables → Actions）添加 `VENSIM_PLE_SETUP_URL`。
2. 在 Actions 页面手动运行 `Smoke Vensim (Windows)`（`workflow_dispatch`），或在本地有
   `gh` 登录时：

   ```bash
   gh workflow run smoke-vensim-windows.yml -R 1837620622/vensim-system-dynamics-skill
   gh run watch -R 1837620622/vensim-system-dynamics-skill
   gh run download -R 1837620622/vensim-system-dynamics-skill -n smoke-artifacts -D smoke-artifacts
   ```

3. 产物 `smoke-artifacts/` 包含：`smoke_report.json`、`manual.md`、`manual.html`、`manual.json`、
   `selftest_report.json`、`images/NN_*.png`。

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
- 截图后端：Windows 侧 `PIL.ImageGrab.grab()` 在 Wine 下是全黑（不用它）；`capture`/`manual` 依次尝试
  PrintWindow(PW_RENDERFULLCONTENT) → PrintWindow(0) → BitBlt，每次做像素判定，全黑/全同色丢弃，全部不可用则该步失败
  （不会把全黑图当成功截图）；元数据记 `backend` 与 `attempts`。
- 因此：GitHub Actions 的 `windows-latest` 主机没有交互桌面时，截图很可能全黑——`vensim-selftest` 会如实失败
  并在 `smoke_report.json` / `selftest_report.json` 里给出原因（这是预期行为，不是脚本误报）。真实桌面上的截图需在
  带桌面的 Windows（或 Wine+Xvfb）上用 `vensim-selftest` / `manual` 核对。
- PLE 不支持 `.cmd`/`.cin`/`.vgd` 脚本（仅 DSS），自检与快速上手过程只用键盘/工具操作。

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
