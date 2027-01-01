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
