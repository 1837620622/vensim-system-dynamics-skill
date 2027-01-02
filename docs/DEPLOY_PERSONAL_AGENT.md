# Personal Agent 部署指南（x86_64 / ARM64，CLI / MCP / Claude Code / Codex）

把 `vensim-system-dynamics-skill` 部署成任何 Personal Agent（MCP 服务、Claude Code、Codex、OpenClaw 或自研框架）
都能直接调用的工具：沙箱主路径纯 Python、开箱即用；真机验证/截图路径在 Linux 上用 **Wine + Vensim**（x86_64 原生 Wine，
ARM64 用 **Hangover + FEX**）。详细运行时说明与环境变量见
[references/RUNTIME_WINE.md](../skills/vensim-skill/references/RUNTIME_WINE.md)。

## 1. 拿到技能

```bash
# 方式 A：skills CLI
npx skills add 1837620622/vensim-system-dynamics-skill --skill vensim-skill
# 方式 B：直接克隆
git clone https://github.com/1837620622/vensim-system-dynamics-skill.git
# 方式 C：下载 Release 的 vensim-skill-v2.12.1.zip 并解压（根目录 vensim-skill/）
```

入口两个：`skills/vensim-skill/skill.sh`（Linux/macOS）与 `skill.cmd`（Windows）。两者都转发到
`scripts/skill_cli.py`，需要 Python 3.10+。日常建模/诊断/仿真/出图不需要 Vensim，也不需要 Wine。

## 2. 最优方案（先看这张决策树）

```
uname -m
├─ x86_64  ──▶ 原生 Wine 11.x（wow64/amd64，便携或发行版包）+ Xvfb + Windows Python
│              环境：WINEDEBUG=-all、WINEDLLOVERRIDES=mscoree,mshtml=、PYTHONUTF8=1、wineserver -p 常驻
│              （本仓库实测环境：Wine 11.23 + Vensim PLE 11.1.0 → selftest 11/11，墙钟 11.9 s）
├─ aarch64 ──▶ Hangover（12.0-rc3 优先；Debian 12 / Ubuntu 22.04 / 25.10 选 11.16）+ FEX 2612.1
│              HODLL64=libarm64ecfex.dll（默认）；FEX_TSOENABLED 保持默认开；4K 页内核优先
│              回落：同 Wine 换 box64ec.dll（BOX64_DYNAREC_STRONGMEM=1→2）
│                    → Linux Box64 0.4.6 + x86_64 Wine（16K 内核用它）
│                    → qemu-x86_64 + x86_64 Wine（慢但正确）
│              （ARM64 未在 ARM64 宿主实跑；资产 SHA-256 与版本关系已核，见 runtime/manifest.json）
└─ Windows ──▶ 原生 Vensim + WindowsDriver，不需要 Wine；直接用 vensim-selftest 核对
```

不进首选：Proton-ARM64/umu（Steam 运行时、ARM64 无现成包）、CrossOver（收费闭源）、Winlator/Bannerlator/GameNative
（Android App）、Firecracker（客机必须与宿主同架构）、Darling（macOS）。

## 3. 部署四步（每条命令都输出单一 JSON）

```bash
cd skills/vensim-skill

# 1) 体检：架构/页大小/ntsync/显示/Wine/模拟器 DLL + 推荐方案与回落链
./skill.sh runtime probe
# 2) BYO 安装清单：官方下载 URL、字节数、SHA-256、curl + sha256sum 校验命令（只打印，不下载）
./skill.sh runtime install-plan
# 3) 按清单自行下载并校验运行时与 Vensim 安装包（仓库不带任何闭源二进制/安装器/字体）
#    便携运行时解包到自选目录：export VENSIM_SKILL_WINE_ROOT=/path/to/wine-runtime
#    prefix 里要有 Vensim（C:\Program Files\Vensim PLE x64\venPLE64.exe）与 Windows Python（C:\python-embed\python.exe）
# 4) 无头冒烟 + 真机自检
./skill.sh runtime check                         # Xvfb + wineserver -p + cmd + Windows Python + vensim-info
runtime/wine-run.sh vensim-selftest --output-dir 'Z:\out\selftest' --edition ple 
  --vensim-exe 'C:\Program Files\Vensim PLE x64\venPLE64.exe' --quiet --out-json 'Z:\out\selftest.json'
```

`runtime check` 的 JSON 关键字段：`ok`、`arch`、`pagesize`、`ntsync`、`wine.version`、`prefix`、`lock`、
`win_python`/`win_python_version`、`vensim_info{rc,edition}`、`attempts[]`（ARM64 逐跳回落记录）、`warnings[]`。
`ok:false` 时按 `warnings` 处理（例如 ARM64 16K 页警告改走 Box64 0.4.6）。

Windows 主机直接用 `skill.cmd`：

```bat
skills\vensim-skill\skill.cmd doctor
skills\vensim-skill\skill.cmd vensim-selftest --output-dir results\selftest --quiet
```

## 4. 调用契约（CLI / MCP 通用）

- **stdout 永远只有一个 JSON 对象**（`vensim-info`、`capture`、`manual`、`vensim-selftest`、`runtime probe|check|install-plan`）。
  进度、`[PASS]/[FAIL]` 明细、错误说明全部走 **stderr**。`--out-json PATH` 落盘同一份 JSON；`--quiet` 静音 stderr；
  `manual`/`vensim-selftest` 的 `--timeout SECONDS`（默认 300）到点失败。
- **统一退出码**：`0` 成功/通过；`1` 检查或步骤失败（含 `pass:false`）；`2` 用法/参数/前置条件错误；`3` 未检测到 Vensim
  或版本门控不满足；`4` 运行时不可用（非 Windows/Wine、无 DISPLAY、无 Pillow、wine 启动失败）；`5` 超时；`130` 被信号中断。
- 别用"退出码 0 就算过"的简化：应同时看 JSON 的 `pass`/`ok`/`compatible` 字段；本技能保证失败时不会返回 0。
- `vensim-selftest` 的 JSON 带 `summary`（`steps_total`/`steps_passed`/`screenshots`/`checks_passed`/`checks_total`）与
  `checks[]`（逐步状态 + 截图）；`manual` 的 JSON 带 `ok`、`failed_step`、`error`、`timed_out`、`manual.md/html/json` 路径。
- 驱动层固定等待可用 `VENSIM_SKILL_DRIVE_SETTLE`（秒，默认 0.25）覆盖；stderr 口径：给 `runtime/wine-run.sh` 自身传 `--quiet`（`runtime/wine-run.sh --quiet <命令> ...`）时 stderr 为 0 字节（`WINEDEBUG=-all`）；仅给 skill 子命令（如 `skill.cmd vensim-selftest --output-dir results\selftest --quiet`，经 `wine-run.sh` 调用时）传 `--quiet` 而没给 `wine-run.sh` 传 `--quiet` 时，stderr 仍会有 `wine-run.sh` 的 1 行日志（约 135 B，形如 `[wine-run] DISPLAY=:90 prefix=... wine=...`）；Windows 主机直接用 `skill.cmd` 不经过 `wine-run.sh`，`--quiet` 下 stderr 为 0 字节。

MCP 工具定义示例（把子进程 stdout 直接当结构化结果）：

```json
{
  "name": "vensim_skill",
  "description": "Vensim system dynamics skill CLI: build/layout/diagnose/simulate/plot or real-Vensim selftest/manual. stdout is a single JSON object.",
  "inputSchema": {
    "type": "object",
    "properties": {
      "args": {"type": "array", "items": {"type": "string"}, "description": "skill.sh 子命令与参数，例如 [\"vensim-selftest\",\"--output-dir\",\"Z:\\out\\selftest\",\"--quiet\"]"}
    },
    "required": ["args"]
  }
}
```

服务端实现（Python 标准库）：

```python
import json, subprocess


def vensim_skill(args: list[str], timeout: int = 360) -> dict:
    proc = subprocess.run(
        ["bash", "/opt/vensim-skill/skill.sh", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    result = json.loads(proc.stdout)  # 纯 JSON；解析失败说明调用到了 --help 或参数错误（看 stderr）
    result["exit_code"] = proc.returncode
    result["stderr"] = proc.stderr[-4000:]
    return result


# 推荐调用顺序
# vensim_skill(["runtime", "probe"])
# vensim_skill(["vensim-info", "--quiet"])
# vensim_skill(["vensim-selftest", "--output-dir", "Z:\\out\\selftest", "--edition", "ple", "--quiet"])
# vensim_skill(["manual", "assets/procedures/quickstart_inventory_zh.json", "--output-dir", "Z:\\out\\manual", "--quiet"])
```

Claude Code / Codex / OpenClaw：允许 shell 工具调用 `bash <repo>/skills/vensim-skill/skill.sh ...`（或
`runtime/wine-run.sh ...` 包一层拿到自动 Xvfb/锁/静音），在提示或 AGENTS.md 里写清「判定用 JSON 的 `pass`/`ok`，
退出码非 0 一律按失败处理并把 `error`/`stderr` 原样上报」。沙箱主路径（`build`/`layout`/`diagnose`/`simulate`/`graph`/
`goal run`）直接调用即可，不需要接口适配。

## 5. 并发、生命周期与清理

- `runtime/wine-run.sh` 每个 `WINEPREFIX` 一把 `flock`（`$WINEPREFIX/.vensim-skill.lock`）；同一前缀上的并发调用排队。
- `wineserver -k` 会杀掉同一前缀上所有 Wine 进程（实测 1.016 s 杀掉正在运行的 Vensim），共享 prefix 时不要用；
  需要清前缀时用 `runtime/wine-run.sh --kill-server` 或自行在独占 prefix 上执行。
- `wine-run.sh` 用自建 Xvfb 显示号（从 `:90` 起找空位），退出只清自己启动的 Xvfb PID 与自建显示号；异常退出同样清理。
- 长驻容器里 `wineserver -p` 跨调用复用（热启 0.064 s/次 vs 冷启 4.24 s）；本仓库的基准沙箱每次调用刷新 `/tmp` 与 PID
  命名空间，所以要在一次调用内批量完成，这一点在部署到真实容器后需按环境复核。
- golden prefix：装好 Vensim、字体替换、`venple.ini` 预设（`CheckForUpdatesOnStartup=0`、`Renderer=0`）后打包备份（约 650 MB），
  损坏时恢复；**prefix 与任何闭源文件都不进 git / Release**。
- 输出目录已存在时命令会拒绝覆盖：重跑请换新目录或用新输出名。

## 6. 排障速查

| 现象 | 处理 |
| --- | --- |
| 退出码 4 / `DriverUnavailable` | 用的是 Linux 原生 Python；改用 `wine C:\python-embed\python.exe skill_cli.py ...` 或 `runtime/wine-run.sh` |
| 退出码 3 / `未检测到 Vensim` | prefix 里没有 Vensim 或不在 Program Files\Vensim*；用 `--vensim-exe` / `--edition` 指定，先 `vensim-info` |
| `Xvfb failed to start` | `/tmp` 满（128 MB tmpfs）、缺 `libunwind.so.8`、显示号冲突、缺 xkb 数据 |
| `ShellExecuteEx failed` | 32 位 Inno 安装器在纯 64 位 wow64 Wine 上不可跑 → `innoextract 1.9` 或带 32 位支持的 Wine/Hangover |
| `The Vensim executable is corrupted` | vrf 占位/未登记 → 用官方安装器安装或从已装机器的 prefix 拷贝；不得伪造登记 |
| 中文乱码 / `charmap` | 设 `PYTHONUTF8=1`（`wine-run.sh` 默认设） |
| 每次 `wine` 慢 ~4 s | `wineserver` 空闲退出；用 `wineserver -p` 常驻或 `runtime/wine-run.sh` |
| ARM64 16K 页崩溃 | `runtime probe` 的警告 → Box64 0.4.6（假 4K）→ qemu-user → 4K 页内核 |
| 等锁超时（退出码 5） | 另一同前缀任务在跑，或旧残留 `wineserver` 持锁（v2.12.0 子进程已关锁 fd；残留用 `--kill-server` 清） |

更细的表（含实测数字）见 [references/RUNTIME_WINE.md](../skills/vensim-skill/references/RUNTIME_WINE.md) §8。

## 7. 合规与诚实边界

- 仓库只内嵌 OFL 1.1 的 Source Han Sans SC 字体；**不含**任何 Vensim 可执行文件/DLL、安装器、微软字体或第三方 DLL。
  `runtime/manifest.json` 只记录官方下载 URL、字节数与 SHA-256；`runtime install-plan` 只打印命令，不下载不安装。
- Vensim PLE 个人学习/教育免费，商业用途 90 天评估后需购买许可；本仓库不提供任何绕过许可/登记的机制。
- 已验证：x86_64 Linux 6.12 + 便携 Wine 11.23 + 真实 Vensim PLE 11.1.0 上 `vensim-selftest` 11/11（11.9 s 墙钟，v2.11.2 为
  48.5 s）、`quickstart` 13/13、`vensim-info`/`doctor`/`runtime check`。
- **未验证**：ARM64 宿主实跑（Hangover/FEX/Box64 的兼容性与耗时）、NTSync（本环境无 `/dev/ntsync`）、真实 Windows 桌面、
  Vensim 9/10、Vensim DSS 命令脚本。报告里请照实写，不要把未跑过的说成通过。
