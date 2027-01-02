# 跨架构运行时（x86_64 / ARM64）与 Wine 无头运行

本文件给 Personal Agent、MCP 服务、Claude Code / Codex 包装层照做：在 Linux（x86_64 或 ARM64）无头环境里
用 Wine + Vensim 跑 `vensim-info` / `vensim-selftest` / `manual` / `capture`。日常纯 Python 建模、仿真、出图
不需要本文件（见 [SKILL.md](../SKILL.md) 的「运行方式」）。

**验证边界（先看）**

- 本仓库的实测环境是 **x86_64 Linux 6.12（4 vCPU、4K 页、无 `/dev/ntsync`、`ulimit -n=1024`、`/tmp` 128 MB tmpfs）
  + 便携 Wine 11.23（amd64-wow64）+ 真实 Vensim PLE 11.1.0 x64**。文中标「实测」的数字都来自这里（2027-01-02）。
- **ARM64 未在 ARM64 宿主实跑**：Hangover / FEX / Box64 的选择、环境变量与资产大小/SHA-256 来自 2027-01-02 的官方
  GitHub Release 与文档（记录在 `runtime/manifest.json`），没有 ARM64 耗时或通过率数据。
- 真实 Windows 桌面、Vensim 9/10、Vensim DSS 命令脚本仍未实跑。
- NTSync 需要内核 ≥ 6.14 的 `/dev/ntsync`，本实测环境没有该设备，**未测**其加速。

## 1. 一页矩阵：选哪种运行时

| 场景 | 方案 | 需要什么 | 验证状态 |
| --- | --- | --- | --- |
| 本地 Windows | 原生 Vensim + `WindowsDriver`（ctypes） | Windows 桌面会话、Vensim、Pillow | 驱动与门控有假驱动单测；真实 Windows 桌面未跑 |
| Linux **x86_64** | 系统或便携 **Wine 11.x（wow64/amd64）** + Xvfb + Windows Python | `wine`、`Xvfb`、prefix 内有 Vensim 和 Windows Python | **实测**：selftest 11/11、11.9 s 墙钟（见 §9） |
| Linux **ARM64** | **Hangover（12.0-rc3 优先 / 11.16 稳妥）+ FEX 2612.1**（默认 TSO 开）+ Xvfb + Windows Python | 4K 页内核优先；免 root 解包即可 | Release 资产与文档已核；**未在 ARM64 实跑** |
| ARM64 回落 | 同 Wine 换 Box64EC → Linux Box64 0.4.6 + x86_64 Wine → qemu-x86_64 | 见 §3 回落链 | 仅文档/Runtime 资产核实，未实跑 |
| 纯 Python 沙箱 | 不需要 Vensim / Wine | Python 3.10+，可选 matplotlib/PySD/SciPy | CI 全平台回归 |

不进首选的原因：Proton-ARM64 / umu 面向 Steam 运行时、CrossOver 收费闭源、Winlator/Bannerlator/GameNative 是 Android App、
Firecracker 要求客机与宿主同架构（ARM 宿主不能跑 x86 客机）、Darling 只服务 macOS。

## 2. x86_64 Linux 快速开始

1) 体检与安装清单（只读，不下载）：

```bash
./skill.sh runtime probe          # 架构/页大小/ntsync/显示/Wine/DLL 状态 + 推荐方案与回落链（JSON）
./skill.sh runtime install-plan   # BYO 清单：官方 URL、大小、SHA-256 与校验命令（JSON）
```

2) 环境变量（`runtime/wine-run.sh` 会自动设置以下默认值；手写调用时照抄）：

| 变量 | 值 | 作用 |
| --- | --- | --- |
| `WINEDEBUG` | `-all` | 关掉 Wine 的 fixme/err 刷屏（实测一次 Vensim 运行 stderr 从 53.6–56.7 KB / 868–909 行降到 0 字节） |
| `WINEDLLOVERRIDES` | `mscoree,mshtml=` | 禁 .NET/Gecko 弹窗（Vensim 是原生 C++/wxWidgets，不用） |
| `PYTHONUTF8` / `PYTHONIOENCODING` | `1` / `utf-8` | Wine 里 Windows Python 的中文输出不乱码 |
| `VENSIM_SKILL_DRIVE_SETTLE` | `0.25` | 驱动动作后的固定等待上限（秒），默认 0.25 |
| `FONTCONFIG_FILE` | 便携包 `etc/fonts/fonts.conf` | 便携运行时的字体缓存路径（系统 Wine 不需要） |
| `XDG_RUNTIME_DIR` | 可写目录 | Xvfb/锁文件运行目录 |
| `DISPLAY` | 例如 `:90` | 无头时由 `wine-run.sh` 自建 Xvfb 并独占该显示号 |

3) 用 `runtime/wine-run.sh` 一次完成 Xvfb + `wineserver -p` + 调用 Windows Python（推荐，免 root、自动 `flock`）：

```bash
# 便携运行时（tar 解包到自选目录）—— 只需 VENSIM_SKILL_WINE_ROOT
export VENSIM_SKILL_WINE_ROOT=/path/to/wine-runtime   # 含 wine/*/bin/wine、prefix/、sysroot/、etc/fonts/fonts.conf
runtime/wine-run.sh --check                            # 冒烟：Xvfb + wineserver + cmd + Windows Python + vensim-info（JSON）
runtime/wine-run.sh vensim-info --quiet
runtime/wine-run.sh vensim-selftest --output-dir 'Z:\out\selftest' --edition ple 
  --vensim-exe 'C:\Program Files\Vensim PLE x64\venPLE64.exe'
runtime/wine-run.sh --winpath /data/out                # 打印 Z:\data\out，方便拼 Windows 路径参数

# 系统 Wine（PATH 里有 wine / wineserver / Xvfb）—— 不用设置 ROOT
export WINEPREFIX="$HOME/.wine-vensim"
runtime/wine-run.sh --check
```

`wine-run.sh` 的约束（实测有效）：免 root；每个 `WINEPREFIX` 一把 `flock`（`$WINEPREFIX/.vensim-skill.lock`）；
自建 Xvfb 显示号（从 `:90` 起找空位），退出只清自己启动的 Xvfb PID 与自建 lock/socket；默认**不**执行
`wineserver -k`（它会杀掉同一前缀上的其他任务，实测 1.016 s 内杀掉正在运行的 Vensim）；需要清前缀时加
`--kill-server`；子进程强制 `9>&-`，避免常驻 `wineserver` 继承锁描述符导致下次调用一直等锁。

4) 不用包装器时，等价的最小手工命令（实测）：

```bash
WINE='C:\python-embed\python.exe'      # prefix 内 Windows Python（含 Pillow）
SKILL='Z:\path\to\vensim-skill\scripts\skill_cli.py'
WINEDEBUG=-all WINEDLLOVERRIDES=mscoree,mshtml= PYTHONUTF8=1 
  wine "$WINE" "$SKILL" vensim-selftest --output-dir 'Z:\out\selftest' --edition ple 
  --vensim-exe 'C:\Program Files\Vensim PLE x64\venPLE64.exe' > selftest.json
```

要点：**必须是 Wine 里的 Windows Python**（Linux 原生 python 的 `WindowsDriver` 直接抛 `DriverUnavailable`→退出码 4）；
参数里的路径用 Windows 形式（`Z:\...`）；`wineserver -p` 常驻让同一容器内后续 `wine` 调用从冷启 4.24 s 降到 0.064 s/次。

## 3. ARM64 部署（Hangover + FEX，未在 ARM64 实跑）

按 `/etc/os-release` 选包（资产名、字节数、SHA-256 全在 `runtime/manifest.json`）：

| 发行版 | 首选 | 稳妥版（11.16） |
| --- | --- | --- |
| Debian 13 / Ubuntu 24.04 / 26.04 | `hangover-12.0-rc3`（FEX 2612.1 + bundled unixlibs） | 有对应包 |
| Debian 12 / Ubuntu 22.04 | `hangover-12.0-rc3` | `hangover-11.16`（FEX 2608、Box64 v0.4.4） |
| Ubuntu 25.10 | —（12.0-rc3 无此包） | `hangover-11.16`（有 25.10 资产） |
| 其它 | 自行构建，或选 glibc 最接近的包 | 同左 |

免 root 安装：下载 → 校验 SHA-256 → `tar -xf hangover_*.tar`（或 `dpkg -x`）到自选目录，把该目录当
`VENSIM_SKILL_WINE_ROOT`（或把 `bin/wine` 放进 PATH）。**不需要** `binfmt_misc`、FUSE、root；Hangover 是普通
aarch64 Wine，x86_64 PE 走 ARM64EC ABI + FEX，进入 Wine Unix 调用即回原生执行。

环境变量：`HODLL64=libarm64ecfex.dll`（x64 PE，默认）、`HODLL=wowbox64.dll`（32 位）、**`FEX_TSOENABLED` 保持默认开**
（多线程更稳；设 0 会破坏多线程应用，有输出哈希不一致的公开 issue）。`FEXServer -f -p` 可选常驻。

返回链（`runtime probe` 的 JSON 里逐条给出；`wine-run.sh --check` 会在 FEX 冒烟失败时自动记录一次 Box64EC 重试）：

1. Hangover + FEX（默认）；
2. 同一 Wine 换 `HODLL64=box64ec.dll` + `BOX64_DYNAREC_STRONGMEM=1`（仍不稳升 2；Box64 默认 TSO 关）；
3. Linux Box64 0.4.6 直接跑 x86_64 Wine（`box64 wine64 venPLE64.exe`，0.4.6 起 16K/64K 页的「假 4K」大幅改进）；
4. `qemu-x86_64` + x86_64 Wine（慢 5–20×，语义最保守的兜底）。

页大小：**4K 页内核优先**。16K/64K 宿主页时 `runtime probe` 给出 `arm64_hangover_fex_16k_pagesize_risk` 警告——
Wine 11 的 4K 页模拟官方只保证简单应用；先跑 `runtime check` 与 `vensim-selftest`，失败再考虑 4K 页内核、Box64 0.4.6
或 qemu-user。

## 4. Vensim PLE 安装（BYO：使用者自行获取）

- 官方安装器 `VensimPLEx64Setup.exe`（Vensim PLE 11.1.0 x64，Inno Setup 5.5.7，PE32 32 位）：
  **135,615,984 字节**，SHA-256 `43e2a9b0e3a866fe828f35c411b7f92ca769622619652e269b6c28d3341634b6`。
  来源是 Ventana 官方下载，本仓库不下载、不分发；`runtime install-plan` 只打印校验命令。
- 真 Windows 主机：`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /CURRENTUSER /DIR=<目录>` 静默安装后，
  把安装结果/prefix 复制到运行环境（见 `docs/SMOKE_WINDOWS.md`）。
- Linux 无 Windows：`innoextract 1.9` 解包（实测 5.1 s、846 文件、283,944,335 字节、零 stderr、无需 X/Wine/root）。
  **两个坑**：
  1. 本实测的便携 Wine 11.23 是纯 64 位 PE 环境（syswow64 为空），32 位 Inno 安装器一律
     `ShellExecuteEx failed`（rc=1）；带 32 位支持的发行版 Wine/Hangover 才能走静默安装。
  2. `innoextract` 产出的是占位登记文件 `en11010000.vrf`，直接启动会报
     `The Vensim executable is corrupted - please reinstall.`。登记必须合法（官方安装器会写；或在 Windows 上安装后拷贝）；
     本技能**不提供**任何绕过/伪造登记的工具。
- 校验本机安装：`venPLE64.exe` 参考 **47,150,048 字节**，SHA-256
  `5b408f024c740dca12cda6d2314ea7e244028c54c8e15b7388c5d25797a057eb`（仅作核对，不随附）。
- 许可证：Vensim PLE 个人学习/教育免费；商业用途 90 天评估后需购买许可。

## 5. 无头与容器约束（实测）

- `/tmp` 是 128 MB tmpfs；`/dev/shm` 64 MB；`/` 只读；无 root（uid 1000）、`/proc/sys/fs/binfmt_misc` 空且不可写、无 FUSE。
- 每次 shell 调用都是全新的 `/tmp` 与 PID 命名空间：**跨工具调用复用 `wineserver` 在本类沙箱做不到**，要在一次调用里批量跑
  （`wine-run.sh ...` 或同一脚本里连续 `wine` 命令）；长驻容器（真实 Personal Agent 常驻）可以跨调用复用。
- `ulimit -n=1024`：esync 每个对象占 fd，不适合；Wine 11.23 便携构建也不含 esync/fsync 配置（实测 `WINEFSYNC/WINEESYNC` 无效）。
- 无窗口管理器：Wine 报告 96 DPI、屏幕 1920×1080，最大化窗口 1928×1088（每边出屏 4 px，技能已容差 4 px）；对话框由 Wine
  自己摆位。驱动只用 Win32 消息/BM_CLICK/SendInput 与 `PrintWindow`，不依赖 `scrot/wmctrl/xrandr`。
- 便携 sysroot 的 `Xvfb-patched` 需要 `LD_LIBRARY_PATH`（缺 `libunwind.so.8` 会失败）与 `/tmp/x/xkbcomp` 垫片，`wine-run.sh` 已处理。
- 本实测环境每次 shell 调用重置 `/tmp`：Xvfb 的 socket/lock 只在本次调用内有效；`wine-run.sh` 自建显示号并在退出时清理。

## 6. 并发与生命周期

- 同一 `WINEPREFIX` 上并发：4 个 `wine cmd` 并发 0.115 s 全部 rc=0（wineserver 串行化）；但两个 Vensim GUI 同 prefix 会抢窗口与
  `venple.ini`，所以用 `flock` 串行（`wine-run.sh` 内置）。
- `wineserver -k` 是**全局杀**：实测 1.016 s 杀掉正在运行的 Vensim（rc=1）；共享 prefix 上会误杀其他任务。要杀只杀自己的 PID
  （`wine-run.sh` 退出只清自己的 Xvfb；`--kill-server` 才 `wineserver -k`）。
- 异常退出：对启动器 `kill -9` 会留下 7 个 `wine-preloader` + `wineserver`，只有 `wineserver -k` 能清；清理顺序：
  `wineserver -k` → 杀自己的 Xvfb → 删 lock/socket。
- **golden prefix**：在完成 `wineboot -i`、字体、`Fonts\Replacements`、Vensim 安装、`venple.ini` 预设
  （`CheckForUpdatesOnStartup=0`、`Renderer=0`）后打包（实测 prefix ~650 MB；`wineboot -i` 12.65 s + `wineserver -w` 8.04 s）；
  损坏时一条命令恢复。**不要把 prefix 或任何安装产物提交进 git / Release**。
- 运行结果 `current.vdfx` 写进模型目录：`vensim-selftest`/`manual` 用模型副本（`output_dir/model/`），不会污染仓库。
- `venple.ini` 被 Vensim 每次运行写 `ModelsOld*`/`LastUpdateCheck`：多任务共享 prefix 有竞态，尽量每任务独立 prefix。

## 7. 跨框架调用契约（CLI / MCP / Claude Code / Codex）

**stdout 只输出一个 JSON 对象**（`vensim-info` / `capture` / `manual` / `vensim-selftest` / `runtime probe|check|install-plan`），
进度、`[PASS]/[FAIL]` 明细、错误说明全走 **stderr**。`--out-json PATH` 把同一份 JSON 落盘，`--quiet` 静音 stderr，
`manual`/`selftest` 的 `--timeout SECONDS`（默认 300）到点判失败。

统一退出码：

| 码 | 含义 |
| --- | --- |
| 0 | 成功 / 通过 |
| 1 | 检查或步骤失败（含 `vensim-selftest` 的 `pass:false`） |
| 2 | 用法 / 参数 / 前置条件错误 |
| 3 | 未检测到 Vensim 或版本门控不满足 |
| 4 | 运行时不可用（非 Windows/Wine、无 DISPLAY、无 Pillow、wine 启动失败） |
| 5 | 超时（`--timeout` / 锁等待 / 窗口等待超时） |
| 130 | 被信号中断（清理后返回） |

示例（`vensim-selftest --quiet` 的 stdout 关键字段）：

```json
{
  "pass": true,
  "error": null,
  "edition": "ple",
  "edition_name": "Vensim PLE",
  "exe": "C:\\Program Files\\Vensim PLE x64\\venPLE64.exe",
  "result_file": "Z:\\out\\selftest\\model\\current.vdfx",
  "timed_out": false,
  "summary": {"steps_total": 11, "steps_passed": 11, "screenshots": 4, "checks_passed": 15, "checks_total": 15},
  "checks": [{"name": "step 01 启动 Vensim 并打开示例模型", "status": "PASS", "detail": "..."}],
  "model": "Z:\\out\\selftest\\model\\inventory_zh.mdl"
}
```

`runtime check` 的 JSON（实测 1.6–2.1 s）：`ok`、`arch`、`pagesize`、`ntsync`、`display`/`display_owned`、`wine.version`、
`wineserver_p`、`prefix`、`lock`、`win_python`/`win_python_version`、`vensim_info{rc,edition}`、`attempts[]`（ARM64 回落逐跳）、`warnings[]`。

MCP 包装（Python，标准库即可）：

```python
import json, subprocess


def run_skill(skill_sh: str, args: list[str], timeout: int = 360) -> dict:
    proc = subprocess.run(
        ["bash", skill_sh, *args], capture_output=True, text=True, timeout=timeout
    )
    payload = json.loads(proc.stdout)  # stdout 恒为单一 JSON 对象
    payload["exit_code"] = proc.returncode  # 0 成功；1 失败；3 无 Vensim；4 运行时不可用；5 超时
    payload["stderr_tail"] = proc.stderr[-2000:]
    return payload


# 推荐顺序：runtime probe → vensim-info → vensim-selftest → manual/capture
```

Claude Code / Codex / 自研 Agent：把金命令写进 shell 工具白名单即可，例如
`bash skills/vensim-skill/skill.sh vensim-selftest --output-dir results/selftest --quiet --out-json results/selftest.json`，
用 `jq -e '.pass == true'` 或 `json.loads(...)["pass"]` 判定；**退出码 0 但 `pass:false` 不算通过**，也没有这种情况（失败时退出码为 1）。
无头容器里优先用 `runtime/wine-run.sh <命令...>` 包一层（自动 Xvfb + `wineserver -p` + 锁 + `WINEDEBUG=-all`）。

## 8. 故障排查

| 现象 | 原因 / 处理 |
| --- | --- |
| `DriverUnavailable`（退出码 4） | 当前解释器不是 Windows/Wine 的 Python。用 `wine C:\python-embed\python.exe skill_cli.py ...` 或 `runtime/wine-run.sh` |
| `未检测到 Vensim`（退出码 3） | prefix 里没装 Vensim，或 `venPLE64.exe` 不在 Program Files\Vensim*；用 `--vensim-exe` / `--edition` 指定，先跑 `vensim-info` |
| `Xvfb failed to start` | `/tmp` 满（128 MB tmpfs）、缺 `libunwind.so.8`（`LD_LIBRARY_PATH`）、`:90` 被占（脚本会试 91..220）、缺 xkb 数据 |
| `ShellExecuteEx failed` | 32 位 PE（Inno 安装器）在纯 64 位 wow64 Wine 上不可执行；改用 `innoextract` 或带 32 位支持的 Wine/Hangover |
| `The Vensim executable is corrupted` | vrf 是占位/未登记；用官方安装器正常安装或在 Windows 上装好拷贝（不要伪造登记） |
| `charmap` / 乱码 | 未设 `PYTHONUTF8=1`（`wine-run.sh` 默认设） |
| 每次 `wine` 慢 ~4 s | `wineserver` 空闲退出（约 3 s）；`wineserver -p` 常驻后 0.064 s/次。本沙箱每次调用重建命名空间，需在一次调用内批量跑 |
| 16K 页 ARM64 崩溃 | 先记 `runtime probe` 的警告 → 试 Box64 0.4.6（假 4K）→ qemu-user → 换 4K 页内核 |
| 空错误：lock 一直等 | 确认没有用旧版本（v2.12.0 起子进程关闭锁 fd；旧残留进程可 `wineserver -k` 或 `--kill-server` 清理） |

## 9. 实测记录（2027-01-02，x86_64 Wine 11.23 + Vensim PLE 11.1.0）

| 项目 | v2.11.2（旧） | v2.12.0（本版） |
| --- | --- | --- |
| `vensim-selftest` 墙钟（wine 进程外计时） | 48.0–49.2 s（warm2 48.48 s） | **11.9 s**（Python 内 10.49 s）；经 `wine-run.sh` 含 Xvfb+wineserver 11.9–12.0 s；**4.1×** |
| 步骤结果 | 11 步全 PASS | 11/11 PASS，`checks` 15/15（11 步 + 4 张截图） |
| 第 03 步 dismiss_about | 误点**主窗口**里的 Close 控件还报 ok（warm2） | 启动阶段由 `wait_ready` 关掉 Splash（若出现）；第 03 步如实「未出现…（可选步骤，跳过）」，不再点主窗口 |
| 可选对话框等待 | 20 s + 20 s + 3 s + 1.2 s 固定等待 | 0.5 s ×5 可选 + 0.3 s 覆盖询问探测；`wait_ready` 事件驱动 |
| 固定 `ACTION_SETTLE` 合计 | 12.1 s | ≤0.3 s/步（合计 <1.5 s） |
| 截图后端 | 每张把 3 个后端全渲染一遍 | 惰性：首个可用即停（实测 4 张均只用 PrintWindow(PW_RENDERFULLCONTENT)，无重试） |
| Wine 调试 stderr | 53.6–56.7 KB / 868–909 行（未设 WINEDEBUG） | 0 字节（`WINEDEBUG=-all`）；`--quiet` 时 stderr 只剩 `wine-run.sh` 一行日志 |
| stdout | JSON + `[PASS]` 文本混排 | 单一纯 JSON（`json.loads` 直接过）；`--out-json` 与 stdout 完全一致 |
| `doctor` 的 `native_vensim` | `[]`（glob 漏掉 `venPLE64.exe`） | `[{"path":"C:\\Program Files\\Vensim PLE x64\\venPLE64.exe","source":"program_files",...}]`；新增 `runtime` 段 |
| `quickstart` manual | — | 13/13 步 ok、6 张截图、13.7 s 墙钟（同一环境跑通） |
| `runtime check` | — | ok=true，1.6–2.1 s：Xvfb + wineserver + cmd + Windows Python 3.12.10 + vensim-info(ple) |

边界复述：ARM64 的各项均未在 ARM64 实跑；NTSync 未测；真实 Windows 桌面 / Vensim 9/10 / DSS 未测。
