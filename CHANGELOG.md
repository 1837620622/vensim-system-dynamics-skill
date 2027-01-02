# 更新记录

## 2.12.1（2027-01-02）

v2.12.0 独立复核查出的 4 项（1 P1 + 2 P2 + 1 P3）全部修复：发布包从干净克隆打包并固化排除仿真产物，`runtime probe` 在便携布局下给出真实 prefix 与 Xvfb，修正部署文档反斜杠丢失与 stderr 口径。

### P1：发布包夹带 gitignored `current.vdfx`、不可复现
- `tools/package_release.py` 明确排除 Vensim 仿真与临时产物 `*.vdfx`、`*.vdf`、`*.3vmfx`、`*.out`、`*.log`、`*.tmp`（以及 `.DS_Store`、`Thumbs.db`、`AGENTS.md`、`build/`、`dist/`）；打包前先验成员列表：出现禁止扩展名、或（git 检出中）出现未跟踪文件即报错退出；写入后再查一次 zip 成员表。
- 本版从干净克隆的提交打包：`vensim-skill-v2.12.1.zip` 共 86 个成员、零 `current.vdfx`；同一份源码连打两次，字节数与 SHA-256 完全一致。
- 成员数口径改如实：`assets/fonts/README.md` 与本文件 86 个文件（v2.12.0 写的 87 是脏工作树数字，仓库为 86）。

### P2-1：`runtime/probe.py` 便携布局路径与 Xvfb 探测
- 设置 `VENSIM_SKILL_WINE_ROOT` 时，`_prefix_info` 默认路径改为 `$VENSIM_SKILL_WINE_ROOT/prefix`（与 `wine-run.sh` 一致），不再落到 wine 版本目录下的 `prefix`；显式 `WINEPREFIX` 仍然优先。
- `_xvfb_path` 在未设 `VENSIM_SKILL_SYSROOT` 时自动采用 `$VENSIM_SKILL_WINE_ROOT/sysroot`，依次查找 `usr/bin/Xvfb-patched` 与 `usr/bin/Xvfb`，与 `wine-run.sh` 对齐。
- 本机 `VENSIM_SKILL_WINE_ROOT=/workspace/tmp/wine-runtime` 实跑 `skill.sh runtime probe`：`prefix.path=/workspace/tmp/wine-runtime/prefix`、`exists:true`、`system_reg:true`、`xvfb=/workspace/tmp/wine-runtime/sysroot/usr/bin/Xvfb-patched`、`warnings:[]`（无「未找到 Xvfb」）、stderr 0 字节。
- `tests/test_release_2120.py` 新增 2 项单测：便携布局（prefix 路径、Xvfb-patched 与普通 Xvfb、`WINEPREFIX` 优先）和发布包排除/拒绝仿真产物。

### P2-2：`docs/DEPLOY_PERSONAL_AGENT.md` 第 65–66 行反斜杠丢失
- 修复为 `skills\vensim-skill\skill.cmd doctor` 与 `skills\vensim-skill\skill.cmd vensim-selftest --output-dir results\selftest --quiet`；全文复查未发现其他反斜杠丢失。

### P3-1：`docs/DEPLOY_PERSONAL_AGENT.md` §4 stderr 口径
- 写清：传 `wine-run.sh --quiet` 时 stderr 为 0 字节（`WINEDEBUG=-all`）；仅给 skill 子命令传 `--quiet` 而 `wine-run.sh` 未加 `--quiet` 时（经 `wine-run.sh` 调用），stderr 仍有 `wine-run.sh` 的 1 行日志（约 135 B）；Windows 主机直接用 `skill.cmd` 不经过 `wine-run.sh`，`--quiet` 下 stderr 为 0 字节。

### 测试与验证
- 本地门禁：`pytest -q`：441 passed, 30 skipped, 2 warnings（30 条 skipped 为未装 PySD/SciPy 等可选依赖的用例，2 条 warnings 是 `test_fonts.py` 故意触发的缺字警告）；`ruff check .` All checks passed；`ruff format --check .` 77 files already formatted；`bandit -r skills/vensim-skill/scripts skills/vensim-skill/runtime -q` 无输出、exit 0；`bash -n` 两个脚本 OK；`tools/package_release.py --check` → `version 2.12.1 consistent (86 files, clean)`。
- 发布可复现：干净克隆连打两次字节数与 SHA-256 一致；tag 全新克隆重建、重新下载的 Release 资产、`SHA256SUMS` 与 GitHub API digest 五方一致（SHA-256 见 `SHA256SUMS` 与 Release 资产说明）。

### 版本
- 版本号升到 2.12.1：`pyproject.toml`、`scripts/version.py`、`SKILL.md`、中英 README 徽章、`tests/test_skill_distribution.py`；`assets/fonts/README.md` 的打包产物名与成员数同步为 `vensim-skill-v2.12.1.zip`（86 个成员、字体 deflate 后 13,733,951 字节、约 14.1 MB）；`docs/DEPLOY_PERSONAL_AGENT.md` 的下载包名同步为 `vensim-skill-v2.12.1.zip`。

### 安装
```bash
npx skills add 1837620622/vensim-system-dynamics-skill --skill vensim-skill
```
本发布提供 `vensim-skill-v2.12.1.zip` 与 `SHA256SUMS`（校验值以 `SHA256SUMS` 为准）；压缩包根目录为 `vensim-skill/`，共 86 个文件，含内置字体 `assets/fonts/SourceHanSansSC-Regular.otf` 与 `assets/fonts/LICENSE.txt`。

### 验证与边界
- 本版为复核项修复：`runtime/probe.py` 修复已在本机便携 Wine 运行时实测 `runtime probe`；未改动 Vensim 驱动/自检逻辑，真机 `vensim-selftest` 结果沿用 v2.12.0（11/11 PASS，11.9 s 墙钟）；ARM64 未在 ARM64 宿主实跑、NTSync 未测、真实 Windows 桌面/Vensim 9/10/DSS 命令脚本未测。

## 2.12.0（2027-01-02）

v2.11.2 只读审计的 6 个 P1 全部修复：真机自检从 48.5 s 降到 11.9 s（4.1×），补上 x86_64 / ARM64 跨架构运行时与 Personal Agent 调用契约，并修正 `dismiss` 假成功与 `doctor` 漏检 `venPLE64.exe`。

### 提速 3×：事件驱动等待替代固定空等（实测 48.5 s → 11.9 s）
- `vensim_driver.WindowsDriver.wait_ready()`：轮询 0.12 s，看到更新检查（No）/ Splash About（Close）/ 自动备份（No）/ 覆盖询问（Yes）就点掉并验证消失，主窗标题含 `Workbench Variable`（给了模型名时还要含模型名）即返回；`launch` 动作在 `wait_window` 后调用它。
- 可选对话框超时收紧：自检过程的 5 个 `dismiss` 步骤 20/20/3/8/8 s → 全部 0.5 s（`assets/procedures/selftest.json` 与 `quickstart_inventory_zh.json` 同步）；`run_simulation` 的 `Question from Vensim` 覆盖询问探测 1.2 s → 0.3 s（`OVERWRITE_PROBE_SECONDS`）。
- `ACTION_SETTLE` 合计 12.1 s → 0.1–0.3 s/步（最大 0.5 s）；驱动层 settle 默认 0.6 → 0.25 s，可用环境变量 `VENSIM_SKILL_DRIVE_SETTLE` 覆盖；`find_window`/`wait_message_dialog`/`dismiss_dialog` 轮询间隔 0.3/0.25/0.4 → 0.15/0.1/0.1 s。
- 截图质量不足（全黑、被模态框遮挡、尚未绘完）自动重试：最多 5 次、间隔 0.2 s；`manual.json` 的截图记录新增 `screenshot_attempts`。
- 截图后端惰性：PrintWindow(PW_RENDERFULLCONTENT) → PrintWindow(0) → BitBlt 逐个尝试，首个可用即停，不再一次渲染 3 个后端。
- 本机实测（x86_64 Wine 11.23 + Vensim PLE 11.1.0，经 `runtime/wine-run.sh`）：墙钟 11.9 s（Python 内 10.49 s），11/11 步 PASS，4 张截图均只用首个后端、零重试；v2.11.2 基线 48.48 s。

### 诚实 dismiss：不再误点主窗口，点完必须验消失
- `dismiss_dialog` 只认对话框（标准对话框类 `#32770`、已知 Vensim 对话框标题、或调用方给出的具体标题正则），严格排除主窗口（含 `Workbench Variable` 或 `Vensim … : …` 冒号标题）；`allow_main=True` 仅显式可用。
- 点击后 0.5 s 内复核窗口确实消失，返回 `dismissed: false` + 原因；`dismiss` 动作与覆盖询问遇此情况直接判该步失败（不再假报 ok/PASS）。
- 实测第 03 步不再出现「对话框「Vensim® PLE 11.1.0 : … : Workbench Variable : Time」点击 Close」：Splash 在 `launch` 阶段由 `wait_ready` 关掉（若有），第 03 步如实写「未出现…（可选步骤，跳过）」。

### `doctor` 漏检 `venPLE64.exe` 修复 + 运行时体检
- `_native_vensim()` 复用 `vensim_editions._windows_candidates()`；Wine 内实测从 `[]` 变为 `C:\Program Files\Vensim PLE x64\venPLE64.exe`（source=program_files）。
- `doctor` 新增 `runtime` 段（委托 `runtime/probe.py`）：架构、页大小、内核、glibc、`/dev/ntsync`、`ulimit -n`、`/tmp` 可用空间与文件系统、`DISPLAY`/Xvfb、Wine 版本/prefix/模拟器 DLL 状态与推荐方案。

### CLI / MCP 纯 JSON 契约与统一退出码
- `vensim-selftest` stdout 只输出一个 JSON 对象（可直接 `json.loads`），进度、`[PASS]/[FAIL]` 明细与错误走 stderr；`vensim-info` / `capture` / `manual` 同样单一 JSON。
- 新增 `--out-json PATH`（同一份 JSON 落盘）、`--quiet`（静音 stderr）、`manual|selftest --timeout SECONDS`（整体超时，默认 300；到点 `timed_out: true`、退出码 5）。
- `vensim-selftest` 的 `checks` 覆盖全部 11 步 + 全部截图（之前只列 launch/run/quit），新增 `summary`（`steps_total`/`steps_passed`/`screenshots`/`checks_passed`/`checks_total`）与 `timed_out`。
- 统一退出码：0 成功/通过；1 检查或步骤失败；2 用法/参数/前置条件错误；3 未检测到 Vensim 或门控不满足；4 运行时不可用（非 Windows/Wine、无 DISPLAY、无 Pillow、wine 启动失败）；5 超时；130 被信号中断。

### 跨架构运行时（x86_64 / ARM64）与 Personal Agent 部署
- 新增 `runtime/manifest.json`：只记官方下载 URL、字节数与 SHA-256——Hangover 12.0-rc3 六个资产、Hangover 11.16 七个资产、Box64 v0.4.6 五个资产、FEX-2612.1（Release 无二进制资产，只记 release 链接与版本）；Vensim PLE 11.1.0 安装器 135,615,984 B / `43e2a9b0…` 与 `venPLE64.exe` 参考哈希 47,150,048 B / `5b408f02…`。数值取自 2027-01-02 GitHub Releases API 实时抓取，仓库不含任何二进制。
- 新增 `runtime/probe.py`（纯标准库、只读）：探测 `uname -m`、`getconf PAGESIZE`、glibc、`/etc/os-release`、`/dev/ntsync`、`ulimit -n`、`/tmp` 可用空间/文件系统、`DISPLAY`/Xvfb、Wine 版本/prefix/模拟器 DLL；给出推荐方案与回落链 JSON（x86_64 → 原生 Wine 11.x；aarch64 4K → Hangover+FEX，16K/64K 页风险标记；Windows → windows_native）。
- 新增 `runtime/wine-run.sh`（免 root，POSIX）：自建 Xvfb 显示号（从 :90 找空位）、`wineserver -p` 常驻复用、每个 `WINEPREFIX` 一把 `flock`（子进程关闭锁 fd，避免常驻 wineserver 持锁）、`WINEDEBUG=-all`、`WINEDLLOVERRIDES=mscoree,mshtml=`、`PYTHONUTF8=1`，退出只清自己的 Xvfb PID 与显示号；`--check` 冒烟输出 JSON；ARM64 默认 `HODLL64=libarm64ecfex.dll`（FEX TSO 默认开），崩溃（退出码 ≥128）记录并回落 `box64ec.dll` + `BOX64_DYNAREC_STRONGMEM=1`；默认不执行 `wineserver -k`（加 `--kill-server` 才清）。
- `skill.sh runtime probe|check|install-plan` 接入 CLI（`install-plan` 只打印 curl + sha256sum 校验命令，不下载不安装）。
- 新增 `references/RUNTIME_WINE.md` 与 `docs/DEPLOY_PERSONAL_AGENT.md`（中英 README 与 SKILL.md 均链接）：场景矩阵、x86_64 快速开始、ARM64 Hangover 版本表与回落链、BYO 安装（innoextract 占位 vrf 坑、32 位 Inno 安装器在纯 64 位 wow64 Wine 上 `ShellExecuteEx failed`）、容器约束、并发与 golden prefix、退出码/JSON/MCP/Claude Code/Codex 包装示例、排障表、合规与未验证边界。
- `SKILL.md` 新增精炼「跨架构运行时（x86_64 / ARM64）与 Personal Agent 调用要点」节（决策树、最优方案、回落链、黄金提速底线、契约）。

### 测试与验证
- 新增 `tests/test_release_2120.py`（23 项）：`wait_ready` 事件状态机与超时、`dismiss_dialog` 拒绝主窗/验证消失/`allow_main`、截图惰性后端只渲染 1 次、截图重试、纯 JSON stdout + stderr 日志、`--quiet`/`--out-json`、超时退出码 5、`doctor` 识别 `venPLE64.exe` 与 `runtime` 段、退出码映射、驱动 settle 环境变量、launch 调 `wait_ready`、`runtime/probe.py` 的 x86_64/aarch64/4K/16K/64K/ntsync/发行版匹配矩阵、install-plan、manifest schema 与「runtime 目录无二进制」断言、`wine-run.sh` 契约与语法。
- 真机（Wine 11.23 + Vensim PLE 11.1.0 x64）：`vensim-selftest` 11/11 PASS（11.9 s，stderr 无 Wine fixme/err；`--quiet` 时 stderr 只剩 wine-run 一行日志）、`quickstart` manual 13/13 步 + 6 张截图（13.7 s）、`vensim-info` 识别 PLE、`doctor` 识别 `venPLE64.exe`、`runtime check` ok（1.6–2.1 s）。
- 本地门禁：`pytest -q`：439 passed, 30 skipped, 2 warnings（30 条 skipped 为未装 PySD/SciPy 等可选依赖的用例，2 条 warnings 是 `test_fonts.py` 故意触发的缺字警告）；`ruff check .` All checks passed；`ruff format --check .` 77 files already formatted；`bandit -r skills/vensim-skill/scripts skills/vensim-skill/runtime -q` 无输出、exit 0；`tools/package_release.py --check` → `version 2.12.0 consistent`。

### 版本
- 版本号升到 2.12.0：`pyproject.toml`、`scripts/version.py`、`SKILL.md`、中英 README 徽章、`tests/test_skill_distribution.py`；`assets/fonts/README.md` 的打包产物名与成员数同步为 `vensim-skill-v2.12.0.zip`（87 个成员、字体 deflate 后 13,733,951 字节、约 14.1 MB）。

### 安装
```bash
npx skills add 1837620622/vensim-system-dynamics-skill --skill vensim-skill
```
本发布提供 `vensim-skill-v2.12.0.zip` 与 `SHA256SUMS`（校验值以 `SHA256SUMS` 为准）；压缩包根目录为 `vensim-skill/`，共 87 个文件，含内置字体 `assets/fonts/SourceHanSansSC-Regular.otf` 与 `assets/fonts/LICENSE.txt`。

### 验证与边界
- 已实测：x86_64 Linux 6.12 + 便携 Wine 11.23 + 真实 Vensim PLE 11.1.0 x64；ARM64 未在 ARM64 宿主实跑（Hangover/FEX/Box64 的兼容性与耗时只有官方 Release/文档依据）；NTSync 无 `/dev/ntsync` 未测；真实 Windows 桌面、Vensim 9/10、DSS 命令脚本未测。

## 2.11.2（2027-01-02）

v2.11.1 终轮复核（二）记录的 2 处 P3 文档口径清理，无功能代码改动。

### README 样张说明改如实
- `README.md` / `README.en.md` 字体一节原写「下方 4K 样张全部用内置字体重新渲染，无裁切、无重叠、无大片空白」，与下方 `health_overview_4k.png` 的 Delivery 视图保留约 247 px 空白带的说明矛盾。现改为：结果图（折线、相位图、小多图）4K 样张无裁切、无重叠、无大片空白；结构图 `ev_adoption_zh_4k.png` 同样如此；`health_overview_4k.png` 的 Delivery 视图因断开子组按原坐标保留，仍留约 247 px 空白带（见下方表格说明）。中英文同步。
- 用 `git grep` 复查全文，其余「无大片空白 / 不留大片空白」只出现在 `references/NOTATION.md` 对结果图的验收标准与 `references/RESULT_PLOTS.md` 的留白阈值表中（结构图定尺寸 4K/1080p 的面积阈值另列为 ≥ 55%），未再发现与实际样张矛盾的笼统断言。

### Release 正文与 CHANGELOG 逐字一致
- 本版 Release 正文直接取自本小节原文，与 `CHANGELOG.md` 2.11.2 小节逐字一致，不再另写扩展版。

### 版本
- 版本号升到 2.11.2：`pyproject.toml`、`skills/vensim-skill/scripts/version.py`、`skills/vensim-skill/SKILL.md`、中英 README 徽章、`tests/test_skill_distribution.py`；`skills/vensim-skill/assets/fonts/README.md` 的打包产物名同步为 `vensim-skill-v2.11.2.zip`（82 个成员、字体 deflate 后 13,733,951 字节、约 14.1 MB，不写精确 zip 字节数）；`tools/package_release.py --check` → `version 2.11.2 consistent`。

### 本地门禁
- `pytest -q`：443 passed, 2 skipped, 2 warnings（仅 `tests/test_fonts.py::test_export_warns_and_logs_missing_glyphs` 故意触发的 2 条缺字警告）。
- `ruff check .` All checks passed；`ruff format --check .` 53 files already formatted；`python -m compileall -q skills tools tests` 通过；`bandit -r skills/vensim-skill/scripts` No issues identified、0 WARNING、exit 0。

### 安装
```bash
npx skills add 1837620622/vensim-system-dynamics-skill --skill vensim-skill
```
本发布提供 `vensim-skill-v2.11.2.zip` 与 `SHA256SUMS`（校验值以 `SHA256SUMS` 为准）；压缩包根目录为 `vensim-skill/`，共 82 个文件，含内置字体 `assets/fonts/SourceHanSansSC-Regular.otf` 与 `assets/fonts/LICENSE.txt`。

### 验证与边界
- 本版只改文档与版本号，未改动脚本逻辑；本地门禁见上。真机（Wine 11.23 + 真实 Vensim PLE 11.1.0）验证沿用 v2.11.1（`vensim-selftest` 11/11，`current.vdfx` 6,603 字节），本版未重跑。
- 与 2.11.0 相同的验证边界仍然成立：Vensim 9/10 本环境无可执行文件未实跑；真实 Windows 桌面未验证；Vensim DSS 命令脚本未在 DSS 真机执行；草图 `preview` SVG/HTML 与 `manual.html` 依赖查看机器的中文字体（CSS 回退栈，不含嵌入字体）；参考模型 `health_model` 的 Delivery 视图在参考模型自身的布局里就有与主体分离的 `Productivity Ratio` / `Workyear Ratio` 组，预览不重排模型坐标。

## 2.11.1（2027-01-02）

v2.11.0 独立复核（零不一致，无 P0/P1/P2）记录的 P3 小项清理。

### 样张与草图总览
- 三种样式样张改为同一组三情景（基准 / 快速调整 / 提高目标库存，变量 `库存`，`assets/templates/inventory_scenarios.json`）的 4K 实出图：`docs/assets/style_scenarios_default.png`（`default`：Okabe–Ito 配色、1.3 pt 线宽、曲线编号 1/2/3）、`style_scenarios_plain.png`（`plain`：全黑、实线/虚线/点划线 + 编号）、`style_scenarios_report.png`（`report`：Okabe–Ito 配色、1.6 pt 线宽、无曲线编号），差别一眼可见。旧的 `style_plain.png`、`style_report.png` 与 `inventory_scenarios_4k.png`（与 `style_scenarios_report.png` 字节相同）删除，单变量最简示例保留 `style_default.png`；中英文 README 的样式表、图注与正文同步。
- `preview --view all` 总览合成改进：每个视图先按自身几何渲染，再裁到非背景像素的内容包围盒，所有视图共用同一比例尺（px/单位）与统一外边距纵向排列（之前所有视图被缩放到同一宽度，Delivery、GP 视图的图被放大约 1.8–2.0 倍、与 Demographic 字号不一致）。指定 `--size` 时严格按像素尺寸，比例尺取能同时放下最宽视图与全部视图高度的最大值，余量均分到边距与视图间距。`health_overview_4k.png` 按 `preview --view all --size 2160x3840` 重出（2160×3840，150 dpi）：非背景包围盒占画布 90.0%（原 64.9%，宽 2100/2160 px），三视图字号一致，无裁切、无重叠。Delivery 视图左下角 `Productivity Ratio` / `Workyear Ratio` 一组与主体之间的空白带由 304 px 降到 247 px——该组在参考模型里本来就与主体分离（`layout` 把不连接的这一组排在主体下方），预览不改模型坐标，所以留白仍在；README 中英、`references/APPEARANCE.md` 已把这层关系写如实，不再笼统写「无大片空白」。

### 警告清理
- `tests/test_p0_fixes.py` 首行 docstring 改为原始字符串，消除 `SyntaxWarning: invalid escape sequence '\h'`。
- `skills/vensim-skill/scripts/diagnose.py` 与 `vensim_driver.py` 两处 `# nosec` 注释改成 bandit 可解析的 `# nosec B105 # …` / `# nosec B404 # …` 写法，保留具体测试标识与原因、不改屏蔽范围；`bandit -q -r skills/vensim-skill/scripts` 无任何输出、exit 0（原两条 `[manager] WARNING Test in comment …` 消失）。
- `pytest -q`：**443 passed, 2 skipped, 2 warnings**，仅 `tests/test_fonts.py::test_export_warns_and_logs_missing_glyphs` 故意触发的 2 条缺字警告。

### 版本
- 版本号升到 2.11.1：`pyproject.toml`、`scripts/version.py`、`SKILL.md`、中英 README 徽章、`tests/test_skill_distribution.py`；`assets/fonts/README.md` 的打包产物名与统计同步为 v2.11.1（82 个成员、字体 deflate 后 13,733,951 字节、约 14.1 MB）；`tools/package_release.py --check` → `version 2.11.1 consistent`。

## 2.11.0（2027-01-02）

### 新功能：字体工作流（中文不乱码、不缺字）

#### 内置字体
- 随技能内置 **Source Han Sans SC Regular**（思源黑体简体，SIL Open Font License 1.1）：`skills/vensim-skill/assets/fonts/SourceHanSansSC-Regular.otf`（16,529,832 字节 ≈ 15.8 MiB，字体文件 SHA-256 `f1d8611151880c6c336aabeac4640ef434fa13cbfbf1ffe82d0a71b2a5637256`），许可全文 `assets/fonts/LICENSE.txt`（4,463 字节），来源与覆盖清单 `assets/fonts/README.md`。
- 来源：Adobe 官方仓库 `adobe-fonts/source-han-sans` 的 Release **2.005R**（2025-06-18）资产 `09_SourceHanSansSC.zip`（95,177,106 字节，官方 SHA-256 `ef7364f7ac2564be1ae9c1d74276de2653fe38b73449070398c4fc0b7e032ff1`，与 GitHub Releases API 的 asset digest 一致），包内路径 `OTF/SimplifiedChinese/SourceHanSansSC-Regular.otf`。
- 覆盖范围（`tests/test_fonts.py` 断言）：GB2312 全部 **6763 / 6763** 汉字（一级 3755 + 二级 3008）、ASCII 95 / 95、常用中英文标点与符号，以及 `skills/vensim-skill/` 下脚本、模板、过程、模型与参考文档里的全部 CJK 文案（逐字符核对，缺字为 0）。
- 体积代价：仓库工作区 +16,529,832 字节（≈ 15.8 MiB）+ 许可与清单约 5 KB；Release zip 因字体的 deflate 增加约 13.75 MB（zip 约 14.1 MB；字体本体压缩后 13,733,951 字节）。只内置 Regular 一个字重（再内置 Bold 会再加 16,963,428 字节 ≈ 17 MB）；标题与强调用字号（标题 +1 pt）区分。
- `scripts/font_support.py`：用 `matplotlib.font_manager.addfont` 登记内置字体并设为所有文本的默认字体（自带拉丁字形，中西文同一字体、同一基线）；系统字体只作后备，回退链 Windows（Microsoft YaHei、SimHei、SimSun、DengXian）/ macOS（PingFang SC、Songti SC、STHeiti）/ Linux（Noto Sans CJK SC、WenQuanYi Zen Hei / Micro Hei）→ 其它已安装 CJK 字体（排除 Last Resort / Unifont / Symbola / 彩色 emoji 占位字体）。

#### 逐字符字形检查与报警
- 出图前按 matplotlib 字符表逐字核对正文、轴标题、刻度、图例、情景名、标题与图内注释；缺字先换回退字体，仍缺字就明确列出缺的字符：`font_settings` 发 `UserWarning` 并写 stderr，导出清单 `.plot.json` 新增 `glyph_coverage`（`missing_chars`、`warning`、`font_source`、`resolved_font_families`）；草图 PNG/SVG/HTML 与 `manual` 导出同样记录 `glyph_coverage`。
- `audit` 新增缺字警告（`WARNING 字形覆盖: 字体缺少以下字形…`）；`visual --strict` 遇缺字判不通过（各视图 `glyph_missing`、报告 `font_coverage`、`pass: false`）；`doctor` 的 `plot_fonts` 报告内置字体、回退链与缺字。
- Linux CI 用真实缺字模型回归（CJK 扩展 B 字注入示例 → `audit` 警告、`visual --strict` 退出码 1、缺字字符原样列出）；此前 `pytest` 的 71 条 “Glyph … missing from font(s) DejaVu Sans” CJK 警告全部消失，只在故意缺字回归里保留 2 条 matplotlib 警告。
- 顺带修复：`goal` 报告里的 `✗`（U+2717，内置字体没有该字形）改为 `×`（U+00D7，内置字体覆盖）。

#### 导出嵌入与排版规范
- 结果图 SVG 使用 `svg.fonttype='path'`（文字转路径，文件内无 `<text>`），PDF 使用 `pdf.fonttype=42`（嵌入 Type0 / CIDFontType2 字体子集），PNG 保持指定像素与 DPI；`tests/test_fonts.py` 断言。
- 新增 `typography_spec()`：`default` / `plain` / `report` 三种样式与 1080p / 2K / 4K 预设共用字号比例（1080p@300dpi 1.0159×、2K 1.3545×、4K 2.0317×；标题 = 正文 +1 pt 即 13 pt@base、轴标题 12 pt、刻度 10.8 pt、图例/曲线编号 11 pt、面板编号 11.4 pt、图内注释 max(7.0, 7.2×scale)；字重统一 Regular、行距 1.25、`tight_layout` pad 0.4 in、刻度朝内长 3.5×scale pt、刻度间距 4×scale pt、边框 0.8×scale pt、图例净距 6 px、负号用 ASCII hyphen），写入 `.plot.json` 的 `typography`；文档见 `references/APPEARANCE.md`、`references/RESULT_PLOTS.md` 与中英文 README。
- 修复曲线编号裁切：`_place_curve_labels` 改用真实 `Text` 包围盒测量（内置思源黑体的行盒比 `get_text_width_height_descent` 高约 8 px@4K）；曲线终点在坐标区右上角时编号不再压到/越出上边框。
- 草图 `preview` 的 SVG/HTML 与 `manual.html` CSS 字体栈加入 `"Source Han Sans SC"` 与各平台中文字体。
- README 中英 4K 样张全部用内置思源黑体重出（`inventory_zh`、`water_feedback_zh`、`ev_adoption_zh_4k`、`style_default/plain/report`、`phase_report`、`grid_report`、`inventory_scenarios(_4k)`、`inventory_monte_carlo`、`health_overview_4k` 与两张放大图），无裁切、无重叠（`health_overview_4k` 视图内留白来自参考模型布局，2.11.1 已改进总览排版并把表述改如实；`style_plain/report`、`inventory_scenarios_4k` 已在 2.11.1 换成三情景样式样张）。

#### Vensim 字体调查与 `vensim-info` 字体诊断（只读）
- `vensim-info` 新增 `font_diagnostics`：Vensim 自带字体（`Windows\Fonts` 的 `VensimSansSC-Regular/Bold.otf` 等 26 个 `Vensim*` 文件）、系统 CJK 字体、`venple.ini` 的 `DefaultFonts` / `DefaultFont2` / `DefaultVariableFace` / `GraphFonts` / `GraphLegendFonts` / `PrintFonts` 解析、Wine `Fonts\Replacements` 状态与官方依据（`Vensim.chm` 24165 / 24180 / 23010 / 24305 / 20135 / 24555 / 24715）。
- 官方事实：自定义图（`.vgd`）没有字体字段，图表字体须在 Vensim Tools → Options 的 Fonts / Graphs 页设置（24165、24180）；MDL 词对象字体由 `build` 写 `Vensim Sans SC|12`（`sketch.font_family` / `font_size` 可改，24305/23010）；Wine 下 `Select View` 等控件中文需 Wine 注册表 `Fonts\Replacements` 映射 `Vensim Sans SC`（Wine 前缀级配置，真实 Windows 不需要；skill 只读检测，不改注册表）。
- 写入 `references/VENSIM_EDITIONS.md`「字体实测与官方帮助」节，并在 README、SKILL.md、APPEARANCE.md 写清字体策略、来源与许可、回退顺序与缺字报警行为（中英文逐节一致）。

### 修复（2.10.0 发布后复查发现）
- `README.md` 指向 `RESULT_PLOTS.md` 的锚点更正：`#出图质量验收标准测试-tests_test_plot_qualitypy-逐条断言` → `#出图质量验收标准测试-teststest_plot_qualitypy-逐条断言`（GitHub 实际渲染的 heading id，curl 页面 HTML 核实）。
- `docs/SMOKE_WINDOWS.md`、`README.md` / `README.en.md`、`SKILL.md` 如实说明：仓库 `.github/workflows/` 目前只有 `validate.yml`；真机冒烟仅提供脚本 `tools/ci_smoke_windows.py`（需 `VENSIM_PLE_SETUP_URL`，缺失时 skipped），其 workflow 文件尚未入库（GitHub App 无 workflows 写权限，需维护者在 GitHub 网页添加）。删去“在 Actions 页面手动运行 `Smoke Vensim (Windows)`”等把它写成现有 workflow 的表述，给出本地 Windows 运行命令。
- `docs/SMOKE_WINDOWS.md` 里过期的「CHANGELOG 未发布节」引用改为「CHANGELOG 2.10.0 节」。
- 版本号升到 2.11.0：`scripts/version.py`、`pyproject.toml`、`SKILL.md` metadata、中英 README 徽章与测试同步；`tools/package_release.py --check` → `version 2.11.0 consistent`。

### 测试与验证
- `pytest -q`：**443 passed, 2 skipped**（新增 `tests/test_fonts.py` 13 项）；`ruff check .`、`ruff format --check .`、`compileall`、`bandit`、`package_release.py --check` 均通过。
- 真机（Wine 11.23 + 真实 Vensim PLE 11.1.0 x64，`Renderer=0` 默认草图渲染器）：`vensim-selftest` **11/11 PASS**（5 张步骤截图检查全部可用，生成 `current.vdfx`）；三个示例打开与 Ctrl+S 另存重开线条正常；箭头字段（`shape` 0/3/4/100、`pol` 43/45/0、`thick` 0/22、`hasf`=1、`dtype`=64、`res`=0、`color`=0-0-0、`font`、点数 1 或 4–16）与 `Vensim.chm` Sketch Object Detail 对照合法，Vensim 另存保持 `shape`/`pol`/`thick`/`hasf`/`dtype`/`color` 与点数不变（`font` 规范为 `|||0-0-0`、管道控制点按缩放重算；`inventory_zh` 一条直线的 `res` 被 Vensim 写成 1）；`health_model` 重排后三视图在默认渲染器下无飞线、无箭头穿字（其 Delivery 视图沿用上游 `zoom=100`，在 Vensim 11 打开为 6%，用 `zoom=5` 检查副本核对内容）。
- 仍未验证的边界：Vensim 9/10 本环境无可执行文件未实跑；真实 Windows 桌面（Vensim 字体、界面字体、注册表）未验证；Vensim DSS 命令脚本未在 DSS 真机执行；草图 `preview` SVG/HTML 与 `manual.html` 依赖查看机器的中文字体。


## 2.10.0（2027-01-01）

Vensim 11.1.0 草图飞线兼容修复。

### 根因（真 Vensim 11.1.0 实测，2027-01-01）
- **不是模型文件字段非法**：官方 Sketch Object Detail 的箭头记录 `1,id,from,to,shape,hid,pol,thick,hasf,dtype,res,color,font,np|plist` 与示例 `.mdl` 逐字段对得上；Vensim 11.1.0 打开旧示例后 Ctrl+S 另存，写回的箭头几何字段不变（仅 font 规范成 `|||0-0-0`、管道中点重算）。
- **Vensim 11.1.0 默认草图渲染器（Windows 草图绘制重写）** 在 Wine 11.23 下把 `shape=1` 单控制点圆弧箭头续画成横穿整张画布的长直线：官方自带 `reference_models/teacup.mdl`、`health_model.mdl` 与示例 `CUST1.MDL` 同样复现；把控制点改成共线（直线）、或把箭头切成 4–16 点的 `shape=3` Polyline Arrow 就正常。View → Compatible graphics（或 `venple.ini [vensim] Renderer=1`）立即恢复；旧示例在 Vensim 10 的截图无此问题（用户反馈；本环境无 Vensim 10 可执行文件，未复验）。真实 Windows 桌面是否同样表现未验证。
- **示例挤在左上角/中文折字**：示例由 natural 排版生成，坐标本身紧凑；旧草图头 `zoom=100` 在 1920 宽窗口只占一角，且 Vensim 11 对 72 ppi 的官方 teacup.mdl 打开为 Zoom 6%；Vensim 11 中文字形比 0.55em 宽，5–6 字中文名和 `<影子名>` 会被折出一个孤立尾字。Wine 下 wx 界面控件字体缺中文字形，`Select View` 等下拉框显示方块（用 Wine 注册表 Fonts\Replacements 映射到 Vensim Sans SC 可修，真实 Windows 不需要）。

### 修复
- **直/弯箭头自然路由（`arc_routing.py`）**：不再把所有信息线一律拐成 0.12 弧。默认画直线（写官方 `shape=0`，Vensim 11.1.0 默认渲染器与另存实测干净）；只有**反馈回路**（顺回路方向向外凸成弧，一眼读出 R/B 环）、**双向/平行边**（向两侧对称微弯错开）、**避障**（直连会穿变量框/文字/管道/其它箭头时选弯度最小且不交叉的一侧）和**跨区域长连线**（弦长 ≥260px，目标 k=0.05、拱高封顶 26px）才画圆弧（仍写 `shape=3` 折线）。回路/平行边遇障碍时退回较小弧度或直线，普通箭头不为挤开符号而硬弯；生成验收的短箭头下限与交付 `visual` 对齐为 20px（退火仍偏好 38px 以上）。实测对比了直线三种写法：`shape=0` 与 `shape=1` 共线中点都干净、Vensim Ctrl+S 另存都会写成 `shape=0,1|(0,0)|`；`shape=3` 共线折线则会断在中间点，所以直线直接写 `shape=0`。三个中文示例重建后：`inventory_zh` 6 直 2 弯（仅两条库存回路）、`water_feedback_zh` 3 直 2 弯、`ev_adoption_zh` 14 直 11 弯，均 `visual --strict` 零缺陷。
- **极性符号间距与流量名实际字宽**：新增 `polarity_spot`（按 Vensim 实测位置：箭头末端沿线回 16px、侧偏 9px）与 `polarity_conflicts` 检查（符号中心距 <15px、压文字、压管道、压其它箭头线），纳入 `quality_key`/`quality_pass`/`visual --strict`/`audit` 与排版修复，并在预览与路由共用；`ev_adoption_zh` 的 `购买意愿`、`充电桩缺口` 附近原先 5–10px 的 `+/-` 现已拉开；阀门旁附着的流量名碰撞与裁边改按按字号估算的单行字宽，修复 `health_model` 重排里箭头指进 `Rate C1 to C2/C3/C4` 与 `Discrepancy` 文字中间的问题（三视图重排后仍 `visual --strict` 零缺陷）。
- **`.mdl` 草图输出（Python ↔ Vensim 11 核心对接）**：`build`/`layout` 默认把信息线圆弧写成 `shape=3` Polyline Arrow（沿裁剪到文字框/存量框边界后的可见圆弧等距取 4–16 个中间点，官方上限 16）；在 Vensim 11.1.0 默认与 Compatible graphics 渲染器下都按原路径绘制，双线管道/直线箭头不受影响。解析时把共圆且单调的 `shape=3` 折线归一化回单控制点圆弧继续参与几何检查（`source_shape=3`），用户手绘折线保持原样。`layout --arrow-encoding arc`（配置 `arrow_encoding:"arc"`）保留旧式 `shape=1`。`audit`/`visual` 新增 `legacy_arc_arrows`，对旧文件里的非共线 `shape=1` 圆弧打印 `Vensim 11 渲染风险` 警告。
- **示例与新建模型**：草图头 `zoom` 改 `5`（fit to screen，实测填满窗口），ppix/ppiy 保持 96；中文 ≥5 字变量与流量名按 `text_width` 加宽（≤4 字保持原宽度，不改变既有简明版面），影子尖括号宽度加 12px；三个中文示例用修复后的 `build` 重建（`inventory_zh.mdl`、`water_feedback_zh.mdl`、`ev_adoption_zh.mdl`），全部 `visual --strict` 零问题；真 Vensim 11.1.0 默认渲染器截图线条干净、标签不折字、铺满窗口。
- **相位图**：`phase_figure` 只在两轴量纲相同（或显式 `equal_aspect=True`）时强制 `aspect=1`；量纲不同/未标注时改自适应坐标铺满画布并在图内右上角标注 `Units differ (x: …, y: …); axes not equal-scaled`，清单新增 `phase_aspect`、`phase_units`、`phase_note`，解决 `件` 对 `件/Month` 被压成一根斜线加一片空白的问题。
- **Vensim 11 接口**：`vensim-script` 增加 `--vensim-11`（写入 `SPECIAL>CONTINUEONERROR|2`）与 `--headless`（附 `vensim -headless run_all.cmd` 批处理说明）；`venple.ini` 读取新增 `sketch_renderer`（Renderer=0 默认/1 兼容）；`WINE_OBSERVED.sketch_renderer` 记录渲染器实测。DSS 专属能力按官方文档适配并有契约单测，未在 DSS 真机执行。
- **文档**：README 中英新增「版本兼容（Vensim 9 / 10 / 11）」，替换为新版 4K Python 预览（直/弯箭头、异量纲相位图、health_model 重排与流量名放大）并加入 Vensim PLE 11.1.0 默认渲染器真机实拍、全窗截图与新旧对比图；`VENSIM_EDITIONS.md` 新增 Vensim 10→11/11.1 官方差异（Runs Compare、XMILE、Synthesim overrides、AI companion、PLE+/DSS 新特性、Command Scripts `-headless`/`CONTINUEONERROR|2`、对比 Vensim 10 的 Sens2All/多核/色觉友好色板等）与草图渲染实测节；`APPEARANCE.md`、`RESULT_PLOTS.md`、`SKILL.md`、`layout_config.json` 同步。明确区分「Vensim 11.1.0 真机实测」与「Vensim 9/10 依官方 V300 规范兼容、本环境未实跑」。
- **测试**：新增 `tests/test_sketch_geometry.py`（polyline 编码/归一化/arc 选项/legacy 警告；直/弯路由规则：默认直线、避障弯、双向平行边、长连线拱高封顶、`shape=0` 直线写出、极性符号冲突与流量名实际字宽）、`tests/test_vensim_dss.py`（11 脚本选项）；更新自然排版测试为“默认直线 + 回路线弯曲”并同步预览/示例断言、相位图测试为同量纲等比例、异量纲自动 + 量纲提示。本地 `pytest` 430 passed / 2 skipped，`ruff check`、`ruff format --check`、`compileall`、`bandit`、`package_release.py --check` 均通过。


## 2.9.0

### 真机实跑缺陷修复（P0/P1）、多视图与影子默认、4K 默认（2027-01-01 复核补充）
Wine 真机复测补充（8f073d7 后）：
- Step 04 误报修复：`_find_child_button` 的包含匹配只用于 ≥4 字符的标签，`No`/`OK` 等短标签只做精确匹配，避免把主窗口工具栏的 `Check Now`/`Open` 之类按钮误当成启动对话框的 `No`；可选 `dismiss` 没找到对话框时记 skipped、不截图，也就不触发相邻截图 SHA 相同检查（新增单测：干净目录无 `*.3vmfx` 提示时 selftest 继续跑完全部步骤并生成 `current.vdfx`）。
- `RESULT_PLOTS.md` 增加异量纲相位图等比例提示（固定 4K 画布会扩展较窄轴范围；需要紧凑坐标轴时可不传 `--size` 让画布按数据长宽比收紧，或显式给 `--xlim/--ylim`）。


真实 Vensim PLE 11.1.0（Wine 11.23 + Xvfb）实跑抓出的缺陷全部修复：
- **exe 检测**：`_find_exe_in_dir` 增加 `ven*.exe`/`Ven*.exe`（命中真实 `venPLE64.exe`）；`_windows_registry_entries` 真正读 `DisplayIcon`；`--vensim-exe` 单独给出或不在检测列表时构造 explicit 候选（读版本资源与文件名判版本），不再与 note 自相矛盾，判不出时明确要求同时给 `--edition`；`version.dll` 的逗号版本 `11,1,0,0` 规范成 `11.1.0.0`（新增 `normalize_version_text`）；vrf 解析仍作辅助登记信息。
- **cp1252 管道中文输出**：新增 `console.configure_stdio()`，`skill_cli.main` 与 `vensim-info`/`capture`/`manual`/`vensim-selftest` 入口统一把 stdout/stderr 重配为 UTF-8，Windows/Wine 管道不再 `charmap` 崩溃。
- **selftest/manual 假阳性**：`find_window` 默认跳过 `Vensim Splash`/`Check for updates`/消息框/临时 `Vensim` 窗口；`dismiss_dialog` 与 `click_button` 只在 class 含 `Button` 的控件里按文字匹配（精确优先），不会把 BM_CLICK 发给 Static `Model is OK.`；`check_model`/`units_check` 等待结果对话框、读取 Static 文本并核对 `Model is OK`/`Units are OK`（不符即失败）；`run_simulation` 自动处理覆盖询问 Yes 并核对模型目录出现新的 `.vdfx/.vdf`；`wait_window` 支持 `expect_title`（如 Workbench Variable）；相邻截图 SHA 相同、黑像素占比 > 50%、灰度级 < 8、PNG 读不回、窗口越界都判失败；`run_procedure` 步骤失败如实写入 `manual.json`/`manual.md`（status failed + 原因，后续 skipped，`ok:false`，`manual` 退出码 1）；`vensim-selftest` 在输出目录复制干净模型运行，不污染仓库。
- **focus**：只在 `IsIconic`（最小化）时 SW_RESTORE，已最大化/正常窗口只 SW_SHOW + BringWindowToTop + SetForegroundWindow，不再把 1928×1088 主窗缩回 800×600。
- **PrintWindow**：记录 Wine 实测结论（flag 2 可用，与整屏抓图一致）；黑像素占比/灰度级纳入质量判定。
- **退出与 Ctrl+E**：`quit` 改为 WM_CLOSE + 结束进程（`close_window`）；`simulation_setup` 在 PLE/PLE+/Reader 上直接报错（官方只有 Pro/DSS，PLE 上 Ctrl+E 实测无反应）；自检/快速上手过程重写为实测 PLE 序列（带窗口标题与结果文本断言、运行结果文件断言；快速上手 13 步、自检 11 步）。
- **能力矩阵**：补记 About 实测键 `xmile`、`ai_companion`、`sens2all`、`loop_analysis`、`sim_replay`、`heart_of_system`、`kalman_filtering`、`user_interfaces`、`external_functions`、`odbc`，并更新 `WINE_OBSERVED`（SyntheSim/Causal Tracing/Reality Check/AI companion/Sens2All/XMILE 亮；Loop analysis 置灰，与官方表 Loop Identification 的区别如实标注；未核实项明确写“未核实”）。
- **多视图组织与耦合**：`SKILL.md` 新增两种建模组织方式（单视图 / 单 MDL 多视图，需求未说明先向使用者确认）与量化默认（≤ ~25–30 变量或单一主题单视图；> 30 变量或 ≥3 子系统多视图，每视图 6–40 定义变量、总览 ≤ 8 板块；不塞互不耦合的独立模型）；`NOTATION.md` 增第七、八节并附 Ventana 官方页 / Sterman (2000) / AnyLogic / 论坛来源；`diagnose` 新增 `sections.views`：各视图规模、跨视图影子接口清单（哪个视图定义、哪些视图引用）、耦合分量，新增 issue `disconnected_components`（info，建议拆独立 .mdl）、`single_view_large`、`fragmented_view`、`empty_view`、`view_too_large`、`orphan_shadow`、`shadow_inward_arrow`、`shadow_label_spacing`、`hidden_shadow`（warning）；新增 `tests/test_multiview.py`（3 视图耦合模型构建 → diagnose 接口/无隐藏影子 → 逐视图 4K 预览 + 总览，无 `< ` / ` >`；隐藏影子警告；独立分量提示）。
- **影子变量默认显示**：`shadow_visibility` 默认由 `orphan` 改为 `preserve`（常规模型与科研图一律显示影子变量，拥挤时调整子系统划分而不是隐藏；只有用户明确要求逐步展开演示时才隐藏并注明 PLE 不支持 Hide）；`APPEARANCE.md`、`NOTATION.md`、`SKILL.md` 同步。
- **4K 默认**：`goal` 的 `outputs.sizes` 默认 `["4k"]`、`styles` 默认 `["report"]`；`SKILL.md` 引导 Agent 调用 `graph`/`compare`/`plot-data` 默认传 `--size 4k --style report`（CLI 自身 `--size` 默认保留旧兼容并在测试/文档说明）；沙箱冒烟相位图/小多图改 4K 导出并断言 3840×2160；复核样张全部按 4K 重新生成（default/plain/report 折线、相位、小多图、复杂结构图 3840×2160，3 视图总览 2160×3840）并附 PIL 读回尺寸、留白与 SHA-256。
- **测试**：新增 `tests/test_p0_fixes.py`（cp1252 管道、显式 exe/版本规范化、About 矩阵、focus 不缩小、Button 类匹配、跳过 Splash、黑像素 > 50% 拒绝、连续同图/结果文本不符/无 .vdfx 失败、覆盖询问 Yes、WM_CLOSE 退出、PLE 下 Ctrl+E 门控、goal 默认 4K report）与 `tests/test_multiview.py`；`tests/test_sandbox_smoke.py` 覆盖 4K 相位/小多图；全套本地 4xx 项通过。

真机实测并入（2027-01-01，Wine 11.23 便携前缀内真实 Vensim PLE 11.1.0 x64）
- `vensim-info` 不再依赖 Windows 卸载注册表键：注册表缺失时继续查 Program Files / Program Files (x86) / %LOCALAPPDATA%\\Programs 下 Vensim* 目录的 `ven*.exe`（含 `venPLE64.exe`），新增登记文件 vrf 解析（偏移 0x3C 产品代码 0x270f=Academic Use Only / 0x63=Limited Time Evaluation、序列号、用户名、登记名、Fletcher 式校验值、PLE magic 0xba4c14c5、文件名版本 11.1.0）、`%APPDATA%\\Vensim\\venple.ini` 只读解析；版判不出时用有效 vrf 产品代码回退判 `ple`（edition_source=vrf_product_code），候选带 `registration`；输出增加 `vrfs`、`venple_ini`、`observed_on_real_vensim`（About 图标实测与官方矩阵差异，如 Sens2All 在 PLE About 亮起但门控仍按官方表）。
- 驱动新增 `dismiss_dialog`（按按钮文字扫描可见顶层窗口用 BM_CLICK 点击，不依赖对话框标题）与 `click_at`（屏幕坐标单击，用于 Causes Strip 等工具栏图标）；`launch.args` 支持 `{model}` 占位符（实测 `venPLE64.exe <model.mdl>` 直接打开模型）。
- 过程文件新增 `dismiss`（button/window/timeout/optional）与 `click_at` 动作；`vensim-selftest` 与 `quickstart_inventory_zh.json` 重写为 PLE 键盘/工具路线：启动带模型路径 → dismiss No（更新检查）→ Close（About）→ No（自动备份，如有）→ Ctrl+T → OK → Ctrl+U → OK → Ctrl+R → Causes Strip（坐标可调）→ 退出，仍不含 DSS 专属的 `command_script`。
- 截图后端：`save_usable_image` 按 PrintWindow(PW_RENDERFULLCONTENT) → PrintWindow(0) → BitBlt 逐个尝试并做像素判定，全黑/全同色丢弃换下一个，全部不可用则抛 DriverError；`manual` 运行中任一步截图判定不可用即 `StepFailed`（全黑不当成功结果），`manual.json` 与 `capture` 输出记 `backend` 与 `attempts`。
- 文档：VENSIM_EDITIONS.md 重写检测来源并新增真机观测节（About 图标与官方矩阵差异、启动对话框时序、PLE 可行操作、中文字体与 PNG 导出观察）；SMOKE_WINDOWS.md、README 中英、procedures/README.md 同步“已在 Wine 下真实 Vensim PLE 11.1.0 验证 / 真实 Windows 桌面尚未验证”。
- 新增 `tests/test_vensim_real.py`（13 项：vrf 解析-有效/占位/过短、venple.ini、无注册表回退与 vrf 版本、启动对话框 dismiss 可选/必需超时、`{model}` 占位符、click_at、全黑截图失败、后端回退、自检过程与实测步骤一致）。

### 双层架构与两档冒烟（复核补充，随 2.9.0 提交）
- 文档（README 中英、SKILL.md、SMOKE_WINDOWS.md）写明双层架构与三行运行方式表：日常主路径（AI 沙箱，纯 Python 建模/诊断/仿真/全部出图与报告，零 GUI 依赖）；GitHub Actions（只做冒烟测试与跨平台兼容性回归）；验证与真实软件截图（仅两种方案：本地 Windows / macOS 电脑；云 Linux + Wine）。真机层失败不阻断主流程。
- 截图强校验：`_screenshot_quality` 新增 PNG 完整性（Pillow verify + 重新打开读回全部像素）、尺寸合理性（32–30000 像素）、全黑/全同色判定；驱动 screenshot 增加窗口矩形是否在虚拟屏幕内的 `within_screen` 与 `screen` 元数据；`manual`/`capture` 遇到截图不可用、PNG 读不回或窗口越界直接失败（不产出成功报告）。
- 新增 `tests/test_sandbox_smoke.py`（沙箱冒烟，默认 CI 必跑）：goal → 建模 → diagnose → simulate（JSON+长表）→ 1080p 三风格/4K/相位/小多图/结构图 PNG，并以像素/几何读回断言留白、图例不压线、每条曲线单个编号、相位等比例、配色一致、渲染文本无 `< ` / ` >`；`tests/test_vensim_real.py` 补截图强校验与越界/黑图失败用例（共 15 项）。

目标驱动流程
- 新命令 `goal run goal.json --output-dir DIR [--resume] [--check]`（别名 `vensim-goal`）：按目标规格顺序执行确定性阶段 plan → model → validate → calibrate（可选）→ study → export → manual（可选）→ report，每阶段有产物与通过判据（`goal_summary.json` 的 `stages.*.checks`），失败即停并保留已完成产物，`--resume` 在目标规格与输入未变时复用已通过阶段。
- `diagnose` 的每个问题新增 `line` 字段（MDL 文件行号）：未定义变量、语法/编译错误、缺失单位、量纲矛盾、USE FLAG、草图中的断裂箭头/未标极性箭头/非原生云、数值异常与步长收敛都精确指向所在方程或草图记录行。
- 目标规格支持三种模型来源：已有 MDL、建模 JSON、`assets/molecules/` 标准结构模板（带参数覆盖与时间覆盖）；新增 4 个标准结构模板与参数表：`first_order_decay`（一阶衰减）、`s_shaped_diffusion`（S 形扩散）、`inventory_control`（库存调节）、`third_order_delay`（三阶延迟），每个模板注明文献/官方出处。
- validate 阶段按 acceptance 验收：diagnose 错误/警告限值、`check --strict`、`visual --strict`、可选 dt 收敛与 PySD crosscheck；calibrate 阶段调用 calibrate 并记录最佳参数；study 阶段按 outputs 的图型/尺寸/风格/格式出图并读回像素尺寸；export 阶段写出参数表（时间设置/存量初值/数值常量）、基准数据与运行清单；report 阶段生成 `report.md` 与 `report.html`；manual 阶段在非 Windows/无 Vensim 时如实记为 blocked（`required: true` 时失败）。
- 新增 `assets/templates/goal_template.json`、`references/GOAL.md`（字段、阶段产物与通过判据、AI 代理协议），SKILL.md 增加“目标驱动：只给目标跑完整条链”一节；README 中英同步。
- 新增 `tests/test_goal_290.py`：两个模型（一阶衰减、S 形扩散）端到端跑通目标流程（含用合成观测数据标注为测试数据的校准、情景对比、1080p/4K 出图、参数与数据导出），并覆盖目标规格校验、模板实例化、失败即停、`--resume`、manual 阶段 blocked。
- 帮助文本与 SKILL.md 命令示例补齐 `compare`、`diagnose` 的别名 `debug` 与 `goal` 的别名 `vensim-goal`。
- 版本号升到 2.9.0。

### 2.8.0 出图修复与质量标准（复核后补丁，随 2.9.0 提交）

- 曲线编号改为每条曲线只标一次（从曲线末端向回找位置，避让图例、其它曲线、已放标签和边框；多条线重合时错开，放不下就只用图例区分），修复 plain 风格编号沿曲线重复、在重合平台段互相挤压的问题；default/report 同步生效。
- 结构图渲染器修复阴影变量标签内侧多空格（`wrap_label` 对尖括号、括号与标点不加空格）：`< 充电桩数量 >` → `<充电桩数量>`。
- 结果图新增 `--xlabel`、`--ylabel`、`--xlim`/`--ylim`、`--palette`（`okabe-ito` 或颜色 JSON）与 `--panel-labels`；`plot-data` 新增 `--title`；清单记录 `labels`、`limits`、`palette`、`effective_font_points`。
- 出图质量标准：`tight_layout` 铺满画布（默认输出像素包围盒：折线/小多图宽 ≥ 90%、高 ≥ 85%、面积 ≥ 75–78%，相位图 ≥ 75%；实测约 0.94）；图例自动选不压曲线的角落（放不下移到坐标区右侧并收紧）；纵轴取整覆盖数据且留白 ≤ 40% 跨度；相位图两轴等比例（未指定范围时自动补足较窄方向使坐标区铺满，默认画布按数据长宽比收紧）、起点空心圆与受控方向箭头（`phase_arrows`）；小多图奇数变量末图横跨两列、共用横轴、图例不压标题；`default`/`report` 改用 Okabe–Ito 色盲安全配色，默认字号 12 pt / 图例 11 pt（3.5 in 单栏最小有效字号 6.0 pt）。
- 结构图 `preview --view all` 导出全部视图一览（纵向排列并标视图名）；`--view` 单视图照旧。
- 新增 `tests/test_plot_quality.py`（25 项：配色与 `--palette`、编号单次/不重叠、图例不压曲线、文字不裁切、留白阈值、轴范围取整、相位等比例/起点/箭头、小多图末图横跨与面板编号、字号可读性、轴标题/范围/配色清单、goal 多图配色一致、阴影标签文本、视图一览）；README 中英、RESULT_PLOTS/NOTATION/APPEARANCE 同步，样张重出。

## 2.8.0

出图与导出
- 结果图新增 `--size 1080p|2k|4k|宽x高`（1080p=1920×1080，2k=2560×1440，4k=3840×2160，自定义 `WxH`，320–8000 像素）；指定像素后画布=像素÷dpi，字号、线宽、标记与刻度随画布宽度相对默认 6.3 in 等比缩放（4K@300dpi 约 2.03 倍）；不写 `--size` 时输出尺寸与 2.7.x 相同。
- 结果图新增 `--style default|plain|report` 风格预设：default 为原 Vensim DSS 风格；plain 黑白印刷（全黑 + 线型 + 编号）；report 为 Okabe–Ito 色盲安全配色、线宽 1.6、关闭数字编号；`--plot-config` 仍可叠加覆盖。
- `--plot-style` 新增 `phase`（相位图，需 `--x-var` 指定横轴变量）与 `grid`（小多图，每个变量一个子图、最多 6 个变量）；`graph`/`compare`/`plot-data`/`simulate --plot`/`experiment --plot` 均支持新选项；`.plot.json` 清单记录 `theme`、像素尺寸与缩放系数。
- `preview` 新增 PNG 输出：`--output 图.png [--size 1080p|2k|4k|宽x高] [--dpi 150] [--view 视图名]`，用 matplotlib 按 MDL 草图几何渲染（方框存量、双线管道与阀门、云、弧线箭头与极性、R/B 环标、`<Time>` 预留区），多视图模型用 `--view` 选视图；需要可选依赖 matplotlib。
- `simulate` 新增 `--format json`（结构化结果：metadata + time + variables）与 `--long`（`Scenario,Time,Variable,Value` 长表，`plot-data` 可直接读回）；`.run.json` 补齐 `model_constants`（全部数值常量与生效值）、`stock_initials`（存量初值表达式）、`skill_version`、`export_format`/`export_layout`。

诊断与质量
- 新命令 `diagnose`（别名 `debug`）：结构化 JSON 诊断报告，覆盖 MDL 解析与表达式语法/未知函数、未定义变量（含未执行分支）、循环依赖、时间设置、缺失单位与可判定的量纲不一致（加减/IF 分支、INTEG 流率×时间 ≠ 存量单位）、未标极性箭头（对象 ID 与方向）、断裂箭头、非原生云、基准运行失败、非有限值、数量级异常（|值| > 1e12）、存量变负；`--set` 参数覆盖、`--dt-check` 步长收敛、`--strict`；每条问题带修复建议与对应命令。

Vensim 真机与操作手册（Windows）
- 新命令 `vensim-info`：检测本机 Vensim 安装（Windows 卸载注册表键 DisplayName/DisplayVersion/InstallLocation + `version.dll` 读可执行文件版本资源 + Program Files 备份；macOS 读 app plist）、版本与版本类型（PLE/PLE+/Professional/DSS/Reader），并按 Ventana 官方功能对照表输出能力与缺失功能。
- 新命令 `capture`：截取指定标题的 Vensim 窗口为无损 PNG（DPI 感知的 PrintWindow/GDI 截图，Pillow 转 PNG；Windows 专用）。
- 新命令 `manual`：按过程文件（JSON，`assets/procedures/`）逐步驱动 Vensim（启动、Ctrl+O 打开模型、快捷键、输入、点击按钮、等待窗口、Ctrl+T Check Model、Ctrl+U Units Check、Ctrl+E Simulation Setup、Ctrl+R 仿真、PageUp/PageDown 切换、命令脚本、保存、退出），每步后截图并验证 PNG 尺寸，生成 `manual.md`、`manual.html`、`manual.json`（含模型参数表：时间设置、存量初值、数值常量、单位，以及环境与模型 SHA-256）；版本门控不通过时拒绝并给出官方依据；`--check` 可在任意平台做静态校验与门控。
- 新命令 `vensim-selftest`：真机自检（打开自带示例→Check Model→Units Check→仿真→截图→小手册），逐步给出 PASS/WARN/FAIL 与截图可用性。
- 新增 `assets/procedures/`（`selftest.json`、`quickstart_inventory_zh.json`、`README.md`）。
- 真实窗口驱动（`vensim_driver.WindowsDriver`）用标准库 ctypes 实现并保留可替换的 `BaseDriver` 接口；本仓库环境无 Vensim，无界面路径用假驱动做契约测试，真机行为请运行 `vensim-selftest` 核对。
- 新增 `tools/ci_smoke_windows.py` 与文档 `docs/SMOKE_WINDOWS.md`：在 GitHub Actions Windows 主机上用官方 Vensim PLE 安装包做可选冒烟测试（secrets 提供 `VENSIM_PLE_SETUP_URL`，缺失时标记 skipped 并退出 0；校验大小 135,615,984 字节与 SHA-256；静默安装；跑 `vensim-info`/`vensim-selftest`；检测截图是否全黑/全同色并如实写入报告）。workflow 文件因仓库 App 无 workflows 权限，随任务交付在网页上传目录。

规范文档与测试
- 新增 `references/NOTATION.md`（SFD/CLD 符号、布局、视图、结果图惯例与官方/文献出处）与 `references/VENSIM_EDITIONS.md`（官方功能矩阵、快捷键、`vensim-info` 检测来源与门控表，查阅日期 2027-01-01）。
- 新增 `tests/test_release_280.py`、`tests/test_smoke_windows.py`；README 中英、SKILL.md、RESULT_PLOTS/SIMULATION/SPECIFICATIONS/APPEARANCE/REFERENCES 同步；README 样张用仓库示例真实渲染（1080p 三种风格、4K 结果图、4K 结构图 PNG）。
- 版本号升到 2.8.0。

## 2.7.4

修复与官方文档核对出的问题
- `result_plotting.font_settings` 的中文字体回退链补充 Linux 常见 CJK 字体（Noto Sans/Serif CJK JP/KR/TC、WenQuanYi Zen Hei/Micro Hei、Source Han Sans SC、STSong、FangSong、Droid Sans Fallback 等），列表未命中时再扫描已安装的常规字体中第一个覆盖所需汉字的字体（只在文本含中文字符时触发）。2.7.3 及以前在只有 Noto CJK KR/JP 或文泉驿的 Linux 上 `doctor` 报缺字、`graph` 等绘图命令直接失败。
- `vensim-script` 生成的 `run_all.cmd`：把官方 Supported Commands 里不存在的 `MENU>VGD|graphs.vgd` 改为官方命令 `SPECIAL>READCUSTOM|graphs.vgd`；载入模型后加 `SPECIAL>CLEARRUNS` 清除旧运行。
- `vensim-script` 生成的 `graphs.vgd`：删去官方 Graph Tool Keywords 没有的 `:LABEL` 关键字，标签按官方写法写在 `:DATASET 运行名|标签`；情景名、标签、变量名含英文逗号时直接报错（官方 File Format：标签以逗号分隔）。
- 按 Ventana 官方文档更正版本边界表述（`SKILL.md`、`RESULT_PLOTS.md`、`README.md`、`README.en.md`、`vensim_dss.py` 的说明与生成的 README.txt）：命令脚本（`.cmd`）只在 Vensim DSS 中执行（DSS Supplement 与官方论坛），不是“DSS 或 Pro”；`.cin` 变更文件官方标注 Not PLE or PLE Plus；独立 `.vgd` 图集的控制面板载入仅 PLE+ 以上。README.txt 的脚本运行步骤改为官方 Command Files 页面给出的方式（File > Open Model 打开 `.cmd`，文本编辑器 File > Run Command，或命令行参数启动 Vensim）。
- 版本号升到 2.7.4：`pyproject.toml`、`SKILL.md`、`skill_cli.py`（`--version`）、README 徽章，版本一致性测试同步。
- 新增 `tools/package_release.py`：从 `skills/vensim-skill/` 生成可复现的 `vensim-skill-v<版本>.zip`（固定时间戳、排序成员）并写出 `SHA256SUMS`，同时校验 `pyproject.toml`、`SKILL.md`、`skill_cli.py` 与两份 README 徽章的版本一致。

## 2.7.3

联系邮箱与 SKILL 规范
- 联系邮箱统一为 chuankangkk1@gmail.com，与 README 一致：`skills/vensim-skill/SKILL.md`、`pyproject.toml`、仓库根目录和 `skills/vensim-skill/` 两份 `LICENSE`、`skill_cli.py`、`docs/DEVELOPMENT.md`、`CHANGELOG.md`；许可条款不变。
- `SKILL.md` frontmatter 补 `compatibility`（Python 3.10+，Windows/macOS/Linux；建模、排版、检查与内置仿真只用标准库；PySD、matplotlib、SciPy、networkx 为可选依赖；Vensim 核对与原生结果图需要 Vensim / Vensim DSS 或 Pro），`license` 精简为一行并指向 LICENSE。
- 版本号升到 2.7.3：`pyproject.toml`、`SKILL.md`、`skill_cli.py`（`--version`）、README 徽章，版本一致性测试同步。

## 2.7.2

预览导出
- `preview` 的 SVG/HTML 里，信息线以前按 0.5px 容差拆成多段短直线（`M … L … L …`），放大后能看到一节一节的折角。现在单控制点圆弧直接写成 SVG 圆弧命令 `A`，圆心、半径取自原生三点圆，起点、终点和箭头落点与原来完全一致；线端和拐角改为圆头（`stroke-linecap`/`stroke-linejoin="round"`）。直线和多控制点箭头仍按原样输出。
- 新增 `arc_svg_data`、`circle_through`；碰撞与长度计算仍用折线，排版结果不变。
- README 里的五张结构图（三个中文示例和 Student Flows 前后对比）用新预览重新导出，版面不变，弧线不再有折角。

撤回 2.7.1
- 2.7.1 把信息线弧度目标从 0.12 降到 0.08，是按“Vensim 把圆弧画成折线”的错误判断做的。毛刺实际来自预览导出，弧度恢复为 2.7.0 的 0.12（可选 0.06、0.18），排版与 2.7.0 相同。

## 2.7.1

排版
- 信息线弧度放缓：目标 k 从 0.12 改为 0.08，可选值改为 0.04、0.08、0.12，长箭头矢高限制在 24px 以内（k 最低 0.04）。Vensim 按约 6° 一段把圆弧画成直线段，k=0.12 的弧扫角 54°、约 9 个折点，放大后线条一节一节像毛刺；k=0.08 扫角 36°，长箭头约 18°，折点减到 3 到 6 个。
- 说明：本 Skill 写出的每条信息线只有一个整数控制点，是精确圆弧，从未加入随机抖动；随机数只用于退火摆放变量位置。
- 过短判断和弧长估计改为按 `TARGET_RATIO` 计算，不再写死 0.12。

## 2.7.0

安全
- PySD 后端翻译前清空方程注释字段，方程区含三引号时拒绝翻译。以前恶意 MDL 的注释会被 PySD 写进生成代码的 docstring，可借此执行任意代码。
- `vensim-script` 写进 `.vgd` 和 `run_all.cmd` 的情景名、标题前缀、变量名、单位和模型路径遇到换行等控制字符直接报错，防止注入额外的 Vensim 命令行。
- `skill.cmd` 设置 `NoDefaultCurrentDirectoryInExePath=1`，不再执行当前目录里的同名 `py`/`python`。
- CI：每个作业加 `timeout-minutes`，`actions/checkout` 设 `persist-credentials: false`，动作仍按 SHA 固定。

已有模型补极性
- `fix --apply-polarity` 给已有 MDL 的未标号箭头写入 `+`/`-`：只写方程推导或基准运行数值偏导推得出的符号，推不出的原样保留并列在 `unsigned_remaining`；方程区逐字节不变。随附的 teacup、overshoot 补写后 `check --strict` 通过。
- `feedback` 对未标号箭头给出 `suggested`（建议符号）和 `suggested_source`（`equation` 或 `numeric`）；端点推不出符号的箭头（如 `Time`）列在 `unsigned_unmapped`。
- `check` 的无极性提示同时指向 `links` 和 `fix --apply-polarity`。

检查与极性
- `check` 把整条方程转成语法树逐个核对名字，未执行分支里的未定义变量也会报错。
- `check` 的极性检查按阀门所附流量名核对指向阀门的箭头，隐藏箭头和隐藏对象上的箭头不再误报。
- `SMOOTHI`、`DELAY1I`、`DELAY3I` 等带初值的变体，输出不再被当成输入值参与乘除。
- 数值偏导逐个保存时刻计算，不再抽样漏掉只在部分时刻翻号的作用；标注符号与数值偏导全程相反时记为冲突。
- `DELAY FIXED` 的输入箭头按正向推导，回路核对不再出现符号缺失却记为 verified 的情况。
- `cld` 接受 `S`/`O` 作为 `+`/`-` 的同义写法。

退出码与命令行
- `build`、`cld` 有箭头缺极性时退出码为 1（文件照常写出），与 `check --strict` 一致；草稿阶段可加 `--allow-unsigned`。
- 新增 `--version`。
- 顶层帮助补上 `layout` 的默认 `auto` 模式和 `--config`，`--var` 标为可选；各子命令帮助的 usage 显示 `skill.sh 命令`；`calibrate` 与 `optimize` 帮助分开说明。
- `vensim-script` 帮助与实际输出一致：参数为空的情景就是基准、不出 `.cin`，没有这样的情景时另加名为 `base` 的基准运行；README.txt 文案修正。

排版
- 单个视图排版有时间上限，默认 180 秒，环境变量 `VENSIM_SKILL_LAYOUT_SECONDS` 可调（0 表示不限），到时返回当前最好的版面。
- 草图字段切分改为线性时间，长引号字段不再出现二次方耗时。
- 新增 `requirements/layout.txt`（networkx，平面性检查用）。

许可与打包
- LICENSE 标识改为 `LicenseRef-Vensim-Skill-SourceAvailable`，标题和 README 徽章改为“源码公开，商业使用须付费授权”，条款内容不变。联系方式 chuankangkk1@gmail.com、GitHub 1837620622。
- `pyproject.toml` 改用 PEP 639 许可字段并加 hatchling 构建配置：`pip wheel .` 打出的包含整个技能目录（`vensim_skill`），并提供 `vensim-skill` 命令。

测试
- 新增 `tests/test_release_270.py`，覆盖补极性、退出码、`--version`、帮助、`vensim-script` 输入清洗、发布物检查和 2.6.x 审计补丁的回归。

## 2.6.0

极性（原则性要求）
- 每条信息箭头都要标 `+` 或 `-`。`build` 的 `sketch.polarity` 默认改为 `all`，常量引出的箭头和存量初值箭头也标号；`dynamic`、`declared` 只用于草稿。
- `build` 把方程和数值偏导都推不出的箭头列进报告 `unsigned_arrows`，逐条给出可粘贴的 `links` 条目；`cld` 同样提示必须补写。
- `check` 新增无极性箭头警告，`--strict` 下直接失败。
- 方程推导新增 `IF THEN ELSE`（条件不含来源变量时取两个分支的并集）和 `ZIDZ/XIDZ`（分母为常量）。
- 示例模板 `inventory_zh` 补写 `发货时间 → 销售` 为 `-`，三个随附示例按新规则重新生成。

因果回路图
- 子系统 CLD 里的影子变量只作原因，不再接收箭头。

其他
- 命令行里的许可说明改为与 LICENSE 一致：源码公开，个人学习与非商业研究免费，商业使用须付费授权。

## 2.5.0

- Windows 上模型和输出目录不在同一盘符时，vensim-script 改写绝对路径，不再报 ValueError。

许可证
- 源码继续公开；个人学习、课程作业、学位论文和非商业学术研究免费使用。
- 商业使用（收费建模或咨询、付费客户交付物、收费产品或服务、出售副本）须事先购买商业授权，联系邮箱 chuankangkk1@gmail.com 或在 GitHub 1837620622 的仓库提交 issue。
- 以前版本的副本继续适用各自随附的许可证。

仿真引擎
- 新增 `SAMPLE IF TRUE`、`INITIAL`、`ACTIVE INITIAL`、`SMOOTH N`、`DELAY N`、`TREND`、`FORECAST`、`PULSE TRAIN`、`QUANTUM`、`POWER`、`LOG(x,base)`、`LOOKUP EXTRAPOLATE/FORWARD/BACKWARD`、反三角与双曲函数；与 PySD 3.14 逐点一致。
- 平滑、延迟族可以嵌在表达式里（如 `2 * SMOOTH(x, 3)`），以前会报语法错误。
- `NPV`、`RANDOM` 系列、`GET XLS` 数据函数、数组函数等不支持的函数，报错时写明函数名并提示改用 `crosscheck`（PySD）或 Vensim。
- 每个方程只解析一次，变量名替换的正则按模型缓存，查表改用二分查找。

速度
- `build` 的极性数值求偏导不再为每次求值重新编译全部变量名的正则。
- natural 排版的代价函数先用外接框排除不可能相交的线段和文字框，箭头几何在退火回退时复用；排版结果与 2.4.0 逐字节相同。
- 多视图模型按 CPU 数并行排版（`VENSIM_SKILL_WORKERS` 可指定进程数，设为 1 关闭），结果与顺序排版相同；进程池不可用时自动退回顺序执行。

因果回路图
- 新命令 `cld`：用建模 JSON 生成每个子系统一张 CLD 和一张总体 CLD；变量为无框文字，连线标 `+/-`，核对通过的回路画 R/B 标记。

结果图
- 默认样式改为 Vensim DSS 风格：白底黑框、曲线数字编号、Vensim 序列色、整数年份刻度，PNG 默认 300 dpi；新增 `x_label`、`integer_time_ticks` 配置。
- 新命令 `vensim-script`：生成 `.cin` 情景变更文件、`.vgd` 自定义图和 `.cmd` 命令脚本，在 Vensim DSS 中出原生结果图。

## 2.4.0

排版
- `build` 把核对过的 R/B 回路标记作为排版节点，拉进所属回路；圆圈方向随回路走向，报告 `marker_check` 记录每个标记是否在回路内。
- 存量链行序按连线长度选择，次优行序也参与改进。
- 中文存量名十个字以内排一行，更长的分成长度相近的两行。
- 只被一个视图使用的常量移到那个视图。

极性
- 自动写入箭头极性；方程推不出的（如乘积）用基准运行数值偏导（`sketch.polarity`: `dynamic`、`declared` 或 `all`）。
- `build` 给出可核对的回路建议和可粘贴的条目。

未使用变量
- `build` 遇到未使用的常量直接报错，未使用的输出标 `:SUPPLEMENTARY`，Vensim 不再提示 USE FLAG。
- `check` 报告同样的情况，`--strict` 下警告也算失败；`fix --mark-supplementary` 标记已有模型里的输出指标，不替常量掩盖。

技能
- 新增 `ev_adoption_zh` 模板（3 个存量、4 条回路、23 个变量）及示例 MDL 和 README 图；inventory、water 模板补写回路。
- SPECIFICATIONS 新增“照模板写模型”一节；`tests/test_build_polish.py` 新增 21 个测试。
