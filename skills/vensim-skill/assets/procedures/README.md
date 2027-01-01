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
| `launch` | `exe?` `args?` `window?` `timeout?` | 启动 Vensim 并等待窗口 | 全部 |
| `open_model` | `path` `window?` `timeout?` | Ctrl+O 打开模型 | 全部 |
| `hotkey` | `keys`（如 `ctrl+o`、`alt+f4`、`pagedown`） | 发送快捷键 | 全部 |
| `type` | `text` | 输入文字（Unicode） | 全部 |
| `click` | `window` `button` | 点击匹配窗口里文字包含 `button` 的按钮 | 全部 |
| `wait_window` | `window` `timeout?` | 等待标题匹配正则的窗口 | 全部 |
| `wait_seconds` | `seconds` | 等待 | 全部 |
| `screenshot` | `window?` | 只截图 | 全部 |
| `check_model` | | Ctrl+T Model > Check Model | 全部（Reader 除外） |
| `units_check` | | Ctrl+U Model > Units Check | 全部（Reader 除外） |
| `simulation_setup` | | Ctrl+E 进入 Simulation Setup | 全部 |
| `run_simulation` | | Ctrl+R 运行仿真 | 全部 |
| `switch_view` | `direction`：`next` / `prev` | PageDown / PageUp 切换视图 | 全部 |
| `command_script` | `path` `window?` `timeout?` | 打开并运行 `.cmd` 命令脚本 | 仅 `dss`（需 `requires: ["command_script"]`） |
| `quit` | | Alt+F4 | 全部 |

快捷键取自 Ventana 官方 Keyboard Shortcuts 页面（Ctrl+O 打开、Ctrl+R 仿真、Ctrl+T Check Model、Ctrl+U Units Check、Ctrl+E 进入 simulation setup、PageUp/PageDown 切换视图）。

## 示例

- [selftest.json](selftest.json)：`vensim-selftest` 使用的自检过程。
- [quickstart_inventory_zh.json](quickstart_inventory_zh.json)：库存补货示例的分步操作手册（只需 PLE 功能）。
