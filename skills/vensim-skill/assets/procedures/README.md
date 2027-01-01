# 操作过程文件（procedure JSON）

`manual` 命令按这里的 JSON 逐步驱动真实 Vensim 窗口，并在每步之后截图，最后生成
`manual.md`、`manual.html`、`manual.json` 和 `images/` 下的 PNG。它不能在没有 Vensim
的机器上生成真实截图；`manual --check` 只做格式与版本门控校验。

## 顶层字段

| 字段 | 含义 |
| --- | --- |
| `schema` | 格式版本，目前写 `1` |
| `title` | 手册标题（必填） |
| `subtitle` / `author` / `description` | 可选，写进手册首页 |
| `model` | 模型路径，相对过程文件、skill 根目录或绝对路径 |
| `edition_required` | 最低版本：`ple`、`ple+`、`pro`、`dss`（按官方版本顺序 PLE < PLE+ < Pro < DSS） |
| `requires` | 需要的官方功能键列表，见 [VENSIM_EDITIONS.md](../../references/VENSIM_EDITIONS.md) |
| `steps` | 步骤列表（必填） |

## 步骤字段

| 字段 | 含义 |
| --- | --- |
| `id` | 步骤编号（默认 01、02 …），用于截图文件名 |
| `title` | 步骤标题 |
| `instruction` | 操作说明（手册里“操作”一行：点什么、填什么） |
| `expect` | 预期结果（手册里“预期结果”一行） |
| `action` | 动作对象，`type` 必填，见下表 |
| `requires` | 该步需要的功能键，如 `["command_script"]` |
| `screenshot` | 默认 true（`wait_seconds` 默认 false）；false 时该步不截图 |
| `settle_seconds` | 动作后等待秒数，不写时用动作默认值 |
| `notes` | 可选备注 |

## 动作类型

| `type` | 参数 | 说明 | 版本 |
| --- | --- | --- | --- |
| `launch` | `exe?` `args?` `window?` `timeout?` | 启动 Vensim 并等待窗口；`args` 里可用 `{model}` 占位符传入模型路径（实测 `venPLE64.exe <model.mdl>` 可直接打开模型） | 全部 |
| `dismiss` | `button` `window?` `timeout?` `optional?` | 等待含指定按钮文字的对话框（弹窗标题可为任意，`window` 是标题正则，缺省/`.*` 扫描所有可见窗口）并点击该按钮，返回对话框标题与句柄；`optional: true` 时没出现则该步跳过（用于启动时的更新检查 No、About Close、自动备份 No、各结果框 OK） | 全部 |
| `click_at` | `x` `y` | 在屏幕像素坐标左键单击（工具栏图标如 Causes Strip 没有文字按钮；坐标随字体/DPI 变化，在 `instruction`/`notes` 里写明实测值） | 全部 |
| `open_model` | `path` `window?` `timeout?` | Ctrl+O 打开模型 | 全部 |
| `hotkey` | `keys`（如 `ctrl+o`、`alt+f4`、`pagedown`） | 发送快捷键 | 全部 |
| `type` | `text` | 输入文字（Unicode） | 全部 |
| `click` | `window` `button` | 点击匹配窗口里文字包含 `button` 的按钮 | 全部 |
| `wait_window` | `window` `timeout?` `expect_title?` | 等待标题匹配正则的窗口（默认跳过 Splash/About/消息框），`expect_title` 核对标题片段（如 `Workbench Variable`） | 全部 |
| `wait_seconds` | `seconds` | 等待 | 全部 |
| `screenshot` | `window?` | 只截图 | 全部 |
| `check_model` | `timeout?` `expect_text?` | Ctrl+T Model > Check Model，等待结果对话框并核对文本（默认含 `Model is OK`，不符即失败） | 全部（Reader 除外） |
| `units_check` | `timeout?` `expect_text?` | Ctrl+U Model > Units Check，等待结果框并核对文本（默认含 `Units are OK`） | 全部（Reader 除外） |
| `simulation_setup` | | Ctrl+E 进入 Simulation Setup；PLE/PLE+/Reader 上直接失败（官方 Model Menu：Pro/DSS 才有，PLE 的 Ctrl+E 实测无反应） | 仅 Pro/DSS |
| `run_simulation` | `timeout?` | Ctrl+R 运行仿真；目录已有 `current.vdfx` 时弹「Question from Vensim」自动点 Yes；等待并核对模型目录出现新的 `.vdfx/.vdf`，否则失败 | 全部 |
| `switch_view` | `direction`：`next` / `prev` | PageDown / PageUp 切换视图 | 全部 |
| `command_script` | `path` `window?` `timeout?` | 打开并运行 `.cmd` 命令脚本 | 仅 `dss`（需 `requires: ["command_script"]`） |
| `quit` | | 发送 WM_CLOSE 并结束进程（Wine 下 Alt+F4 不可靠）；报告窗口是否确认关闭 | 全部 |

快捷键取自 Ventana 官方 Keyboard Shortcuts 页面（Ctrl+O 打开、Ctrl+R 仿真、Ctrl+T Check Model、Ctrl+U Units Check、Ctrl+E 进入 simulation setup、PageUp/PageDown 切换视图）。

## 真机实测顺序与截图判定（2027-01-01，Wine 下真实 Vensim PLE 11.1.0）

- 每次启动约 6–9 秒内出现顶层窗口 `Check for updates`（#32770，Yes/No 按钮）与 `Vensim Splash`（About，Close 按钮）；模型目录有 `*.3vmfx` 自动备份时还会问是否打开备份；目录已有 `current.vdfx` 时 Ctrl+R 弹覆盖询问。过程开头用 `dismiss` 依次点 No → Close → No（都设 `optional: true`）；`dismiss` 只匹配 class 含 Button 的控件（避免点到 Static 文本 `Model is OK.`）。
- PLE 上的可行操作：命令行带模型路径打开模型、Ctrl+T、Ctrl+U、Ctrl+R、选中变量后点左侧 Causes Strip（本环境坐标约 (16, 395)）、图窗口 Ctrl+S 存 PNG。PLE 不支持命令脚本（`.cmd`）、变更文件（`.cin`）与独立 `.vgd` 图集，过程文件在 PLE 上不要写 `command_script` 步骤（门控也会拒绝）。
- 截图后端按 PrintWindow(PW_RENDERFULLCONTENT) → PrintWindow(0) → BitBlt 依次尝试（Wine 11.23 实测 PrintWindow flag 2 完全可用，1928×1088 与整屏抓取裁 4px 边框逐像素一致），每次对像素做判定：全同色/近全黑、黑像素占比 > 50%（半成品或被模态框遮挡）、灰度级 < 8、尺寸异常都丢弃并换下一个后端，全部不可用则该步失败。`manual` 还要求相邻截图 SHA 不同、PNG 可被 Pillow 重新读回、窗口在虚拟屏幕内；步骤失败会如实写进 `manual.json`/`manual.md`（状态 failed + 原因，后续步骤标 skipped），`manual` 退出码为 1。`manual.json` 每张截图记录 `backend`、`attempts`、`black_fraction` 等。已知事实：Wine 下 Windows 侧 `PIL.ImageGrab.grab()` 得到全黑，所以不用它。
- 屏幕上的图表标题可能是方块（Vensim 在 Wine 下不回退中文字体），同一窗口 Ctrl+S 保存出的 PNG 中文标题正常。

## 示例

- [selftest.json](selftest.json)：`vensim-selftest` 使用的自检过程（11 步，键盘路线，PLE 可用；selftest 会先复制示例模型到输出目录的干净副本再运行，不污染仓库）。
- [quickstart_inventory_zh.json](quickstart_inventory_zh.json)：库存补货示例的 PLE 分步操作手册（13 步，含启动对话框、Check/Units 结果框核对、选中「库存」与 Causes Strip 坐标）。
